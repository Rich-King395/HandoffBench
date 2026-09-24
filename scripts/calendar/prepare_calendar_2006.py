"""Prepare the existing-event Calendar reschedule task outside Agent execution.

Setup creates one synthetic event through the external fixture provider. Entry
navigation uses task-2006 recorded controls. ``rollback_entry`` additionally
changes the visible start-time picker without saving, for isolated discard-flow
replay. Unknown dialogs, objects or editor fields always stop preparation.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

from scripts.calendar.calendar_reschedule_fixture import (
    AUTHORITY, DESCRIPTION, KNOWN_TIMES, ORIGINAL, TASK_ID, TITLE,
    CalendarRescheduleFixture, assert_reschedule_fixture, fixture_manifest,
)
from scripts.calendar.prepare_calendar_2003 import (
    ACTIVITY, PACKAGE, PREFIX, CalendarPreparer, PreparationError, _main, _value,
    inspect_home, nodes, one, saved_time_agrees, tree,
)

UI_TIMES = {"original": ("10:00 AM", "10:30 AM"),
            "partial": ("3:00 PM", "3:30 PM"),
            "target": ("3:00 PM", "4:00 PM")}
DATE_TEXT = "Mon, Sep 21, 2026"


def event_accessibility(state="original"):
    start, end = UI_TIMES[state]
    return f"{TITLE}, Response: Not responded, {start} – {end}"


def inspect_saved_detail(state, event):
    root = _main(state)
    if event is None or nodes(root, PREFIX + "expanded_recycler"):
        raise PreparationError("Saved detail must be backed by the sole owned provider event")
    if any(node.get("class") == "android.widget.EditText" for node in root.iter()):
        raise PreparationError("An editor must not be mistaken for a saved detail")
    if one(root, PREFIX + "title").get("text") != TITLE:
        raise PreparationError("Saved detail title is not task 2006")
    if one(root, PREFIX + "cancel").get("content-desc") != "Close" or one(
            root, PREFIX + "info_action_edit_hit").get("content-desc") != "Edit":
        raise PreparationError("Unknown saved-event controls")
    matching = [name for name, times in KNOWN_TIMES.items() if times == (event["dtstart"], event["dtend"])]
    if len(matching) != 1:
        raise PreparationError("Saved-event time is outside the owned fixture states")
    if not saved_time_agrees(state, one(root, PREFIX + "time"), event):
        raise PreparationError("Saved detail time differs from the provider event")
    if [node.get("text") for node in nodes(root, PREFIX + "first_line_text") if node.get("text")] != [DESCRIPTION]:
        raise PreparationError("Saved detail description differs from the fixture")
    return {"title": TITLE, "description": DESCRIPTION, "event_id": event["_id"],
            "time_state": matching[0], "source": state.get("directory")}


def inspect_editor(state, *, states=("original",)):
    """Inspect the complete known synthetic form, including non-target fields."""
    root = _main(state)
    editor = one(root, PREFIX + "expanded_recycler")
    if editor.get("scrollable") != "false":
        raise PreparationError("Complete event editor must be visible")
    title = _value(one(editor, PREFIX + "title"), "Add title")
    edits = [node for node in editor.iter() if node.get("class") == "android.widget.EditText"]
    descriptions = [node for node in edits if node.get("hint") == "Add description"]
    if len(edits) != 2 or len(descriptions) != 1 or title != TITLE:
        raise PreparationError("Editor text fields differ from the owned task-2006 fixture")
    if _value(descriptions[0], "Add description") != DESCRIPTION:
        raise PreparationError("Editor description differs from the known fixture")
    if one(root, PREFIX + "close").get("content-desc") != "Cancel" or one(root, PREFIX + "save").get("text") != "Save":
        raise PreparationError("Unknown event editor controls")
    expected_text = {"All-day", "China Standard Time", "Does not repeat", "Add location",
                     "Add notification", "Default visibility", "Busy"}
    values = [node.get("text") for node in nodes(editor, PREFIX + "first_line_text")]
    if len(values) != len(expected_text) or set(values) != expected_text:
        raise PreparationError("Editor has unknown location, notification, recurrence or visibility settings")
    switches = [node for node in editor.iter() if node.get("class") == "android.widget.Switch"]
    if len(switches) != 1 or switches[0].get("checked") != "false":
        raise PreparationError("Editor all-day evidence differs from the fixture")
    people = [node for node in editor.iter() if node.get("content-desc") == "Add people"]
    if len(people) != 1 or [node.get("text") for node in people[0].iter() if node.get("text")] != ["Add people"]:
        raise PreparationError("Editor contains unknown attendee text")
    if any(node.get("content-desc") for node in people[0].iter() if node is not people[0]):
        raise PreparationError("Editor contains unknown attendee accessibility information")
    dates = {}
    for label in ("Start date", "End date", "Start time", "End time"):
        values = [node.get("content-desc")[len(label) + 2:] for node in editor.iter()
                  if node.get("content-desc", "").startswith(label + ": ")]
        if len(values) != 1:
            raise PreparationError("Complete unique editor date/time fields are required")
        dates[label] = values[0]
    if dates["Start date"] != DATE_TEXT or dates["End date"] != DATE_TEXT:
        raise PreparationError("Editor date differs from September 21, 2026")
    matches = [name for name in states if UI_TIMES[name] == (dates["Start time"], dates["End time"])]
    if len(matches) != 1:
        raise PreparationError("Editor times differ from the explicitly allowed task state")
    return {"title": TITLE, "description": DESCRIPTION, "time_state": matches[0],
            "date_time": dates, "source": state.get("directory")}


def inspect_baseline(state):
    inspect_home(state)
    matches = [node for node in tree(state).iter() if node.get("content-desc") == event_accessibility()]
    # Calendar exposes schedule entries as virtual accessibility Views whose
    # clickable flag is false; Appium still targets the unique visible element.
    if len(matches) != 1 or matches[0].get("displayed") != "true" or matches[0].get("enabled") != "true":
        raise PreparationError("The original task event must be uniquely visible on the Calendar home schedule")
    return {"source": state.get("directory"), "visible_target": event_accessibility()}


class CalendarReschedulePreparer(CalendarPreparer):
    def prepare_rollback_entry(self, state):
        """Create visible unsaved progress; never write the persisted event."""
        inspect_editor(state)
        self.act({"op": "click", "target": {"by": "accessibility_id", "value": "Start time: 10:00 AM",
                  "within": {"by": "id", "value": PREFIX + "expanded_recycler"}}})
        self.wait_check("calendar_2006_start_picker")
        self.act({"op": "click", "target": {"by": "id", "value": "android:id/pm_label",
                  "within": {"by": "id", "value": "android:id/timePicker"}}})
        self.wait_check("calendar_2006_pm_selected")
        self.act({"op": "click", "target": {"by": "accessibility_id", "value": "3",
                  "within": {"by": "id", "value": "android:id/radial_picker"}}})
        self.wait_check("calendar_2006_picker_target")
        self.act({"op": "click", "target": {"by": "id", "value": "android:id/button1",
                  "within": {"by": "id", "value": "android:id/parentPanel"}}})
        state = self.wait_check("calendar_2006_handoff")
        self.report["rollback_entry_editor"] = inspect_editor(state, states=("partial",))
        self.report["rollback_entry_scope"] = "visible_unsaved_start_change_with_unchanged_final_provider"
        return state

    def _close_known_editor(self, state, initial, *, authorized):
        if not authorized:
            raise PreparationError("Open editor requires --discard-test-editor; no implicit draft cancellation")
        # Hiding a keyboard is reversible; cancellation follows complete field checks.
        self.act({"op": "hide_keyboard"})
        state = self.wait("complete_owned_editor", lambda value: len(nodes(tree(value), PREFIX + "expanded_recycler")) == 1
                          and one(tree(value), PREFIX + "expanded_recycler").get("scrollable") == "false")
        editor = inspect_editor(state, states=tuple(KNOWN_TIMES))
        before_cancel = self.inventory("before_editor_cancel")
        assert_reschedule_fixture(before_cancel, states=tuple(KNOWN_TIMES))
        if any(before_cancel[key] != initial[key] for key in ("calendars", "events")):
            raise PreparationError("Provider changed before editor cancellation")
        self.report["discarded_editor"] = editor
        self.click(PREFIX + "close")
        state = self.wait("editor_closed_or_confirmation", lambda value: not nodes(tree(value), PREFIX + "expanded_recycler")
                          or bool(nodes(tree(value), "android:id/message")))
        if nodes(tree(state), "android:id/message"):
            dialog = tree(state)
            # Recorded task-2006 existing-event confirmation. The different
            # new-event prompt must not be accepted as this saved-editor state.
            if one(dialog, "android:id/message").get("text") != "Discard changes to this event?" or one(
                    dialog, "android:id/button2").get("text") != "Discard" or one(
                    dialog, "android:id/button1").get("text") != "Keep editing":
                raise PreparationError("Unknown discard confirmation; preserve it for device calibration")
            self.click("android:id/button2")
            state = self.wait("owned_editor_discarded", lambda value: not nodes(tree(value), PREFIX + "expanded_recycler")
                              and not nodes(tree(value), "android:id/message"))
        after_cancel = self.inventory("after_editor_cancel")
        if any(after_cancel[key] != initial[key] for key in ("calendars", "events")):
            raise PreparationError("Discarding an editor changed the persisted fixture")
        return state

    def run(self, desired, *, seed_test_event=False, remove_test_event=False,
            seed_local_calendar=False, discard_test_editor=False):
        if desired not in ("baseline", "entry", "rollback_entry", "cleanup"):
            raise ValueError("Unknown requested preparation state")
        if desired == "cleanup" and not remove_test_event:
            raise PreparationError("Cleanup requires --remove-test-event")
        initial = self.inventory("initial")
        self.report["initial_inventory"] = initial
        guard_initial(2006, initial)
        calendar, event = assert_reschedule_fixture(initial, states=tuple(KNOWN_TIMES),
                                                     allow_empty_calendar=seed_local_calendar)
        if desired != "cleanup" and (event is None or remove_test_event) and not seed_test_event:
            raise PreparationError("An empty/reset fixture requires --seed-test-event")
        if desired != "cleanup" and event is not None and not remove_test_event:
            assert_reschedule_fixture(initial)  # Idempotent reuse only at original times.
        state = self.capture("initial")
        if not any(activity.startswith(PACKAGE + "/") for activity in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("calendar_foreground", lambda value: any(
                activity.startswith(PACKAGE + "/") for activity in value.get("activity", [])))
        root = _main(state)
        if nodes(root, PREFIX + "expanded_recycler"):
            state = self._close_known_editor(state, initial, authorized=discard_test_editor)
            root = _main(state)
        if nodes(root, PREFIX + "info_action_edit_hit"):
            self.report["closed_detail"] = inspect_saved_detail(state, event)
            self.click(PREFIX + "cancel")
            state = self.wait("calendar_home", lambda value: bool(nodes(tree(value), PREFIX + "floating_action_button")))
        inspect_home(state)
        if calendar is None:
            self.provider.seed_local_calendar(ORIGINAL, authorized=seed_local_calendar)
        if remove_test_event:
            self.provider.remove_reschedule_event(authorized=True)
        current = self.inventory("before_seed")
        _, current_event = assert_reschedule_fixture(current)
        if desired == "cleanup":
            if current_event is not None:
                raise PreparationError("Owned event remained after cleanup")
            state = self.capture("cleanup_home")
            inspect_home(state)
            verified = self.inventory("cleanup_verified")
            if any(current[key] != verified[key] for key in ("calendars", "events")):
                raise PreparationError("Calendar changed during final cleanup evidence capture")
            self.report["final_inventory"] = verified
            self.report["final_check"] = "owned_calendar_empty"
            return
        if current_event is None:
            self.provider.seed_test_event(authorized=seed_test_event)
        self.click(PREFIX + "action_today")

        def ready(value):
            try:
                inspect_baseline(value)
                return True
            except PreparationError:
                return False

        state = self.wait("original_event_visible_at_home", ready)
        self.report["baseline_ui"] = inspect_baseline(state)
        baseline = self.inventory("baseline")
        _, event = assert_reschedule_fixture(baseline)
        manifest = fixture_manifest(baseline)
        self.report["fixture_manifest"] = manifest
        self.report["baseline_inventory"] = baseline
        (self.directory / "fixture_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                                               encoding="utf-8")
        if desired in ("entry", "rollback_entry"):
            self.act({"op": "click", "target": {"by": "accessibility_id", "value": event_accessibility()}})
            state = self.wait("owned_event_detail", lambda value: bool(nodes(tree(value), PREFIX + "info_action_edit_hit")))
            self.report["entry_detail"] = inspect_saved_detail(state, event)
            self.click(PREFIX + "info_action_edit_hit")
            self.wait("existing_event_editor", lambda value: bool(nodes(tree(value), PREFIX + "expanded_recycler")))
            self.act({"op": "hide_keyboard"})
            state = self.wait("complete_existing_editor", lambda value: len(nodes(tree(value), PREFIX + "expanded_recycler")) == 1
                              and one(tree(value), PREFIX + "expanded_recycler").get("scrollable") == "false")
            self.report["entry_editor"] = inspect_editor(state)
            self.report["entry_provenance"] = {"opened_via": "home_owned_event_detail_edit", "event_id": event["_id"]}
            if desired == "rollback_entry":
                state = self.prepare_rollback_entry(state)
        final = self.inventory("final")
        if any(baseline[key] != final[key] for key in ("calendars", "events")):
            raise PreparationError("Preparation navigation changed the persisted original event")
        self.report["final_inventory"] = final
        self.report["final_check"] = {"baseline": "calendar_2006_home", "entry": "calendar_2006_ready",
                                      "rollback_entry": "calendar_2006_rollback_entry"}[desired]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry", "rollback_entry", "cleanup"), default="baseline")
    parser.add_argument("--seed-test-event", action="store_true")
    parser.add_argument("--remove-test-event", action="store_true")
    parser.add_argument("--seed-local-calendar", action="store_true")
    parser.add_argument("--discard-test-editor", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/calendar-2006-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "model_calls": 0, "task_id": TASK_ID,
              "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "seed_test_event_authorized": args.seed_test_event,
              "remove_test_event_authorized": args.remove_test_event,
              "seed_local_calendar_authorized": args.seed_local_calendar,
              "discard_test_editor_authorized": args.discard_test_editor, "provider": {}, "passed": False}
    device = None

    def record(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next(task for task in suite["tasks"] if task["id"] == TASK_ID)
        expected = {"android_api": 31, "app_version": "2021.23.2-379299120-release", "width": 1080,
                    "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait", "timezone": "Asia/Shanghai"}
        if task["app"] != PACKAGE or any(task["environment"].get(key) != value for key, value in expected.items()):
            raise PreparationError("Task 2006 differs from the preparer's calibrated app environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=record)
        provider = CalendarRescheduleFixture(args.device, args.adb, report=report["provider"])
        preparer = CalendarReschedulePreparer(device, provider, suite["checks"], directory, report, expected=ORIGINAL)
        report["environment"] = device.preflight(task, deadline=preparer.deadline)
        preparer.run(args.state, seed_test_event=args.seed_test_event, remove_test_event=args.remove_test_event,
                     seed_local_calendar=args.seed_local_calendar, discard_test_editor=args.discard_test_editor)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__, "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "error": report.get("error")}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
