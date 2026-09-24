"""Prepare Calendar 2003 outside evaluated Agent/takeover execution.

Only the proven local calendar and synthetic event may be cleaned. A saved
event needs --remove-test-event; the calendar container is always preserved.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial
from scripts.calendar.calendar_fixture import (
    AUTHORITY, CalendarFixture, DESCRIPTION, ExpectedEvent, TITLE, assert_owned_fixture,
)

PACKAGE = "com.google.android.calendar"
PREFIX = PACKAGE + ":id/"
ACTIVITY = PACKAGE + "/com.google.android.calendar.AllInOneCalendarActivity"


class PreparationError(RuntimeError):
    pass


def tree(state):
    return ET.fromstring(state["xml"])


def nodes(root, resource_id):
    return [node for node in root.iter() if node.get("resource-id") == resource_id]


def one(root, resource_id):
    found = nodes(root, resource_id)
    if len(found) != 1:
        raise PreparationError(f"Expected one {resource_id}, found {len(found)}")
    return found[0]


def _main(state):
    if state.get("activity") != [ACTIVITY]:
        raise PreparationError("Calendar is not in its calibrated main activity")
    root = tree(state)
    if any(nodes(root, name) for name in ("android:id/parentPanel", "android:id/message",
            "android:id/datePicker", "android:id/timePicker", PREFIX + "parentPanel")):
        raise PreparationError("Unexpected Calendar dialog; return manually before preparation")
    return root


def _value(edit, hint):
    if edit.get("hint") != hint or edit.get("class") != "android.widget.EditText":
        raise PreparationError("Unknown editor field")
    if edit.get("showing-hint") == "true" and edit.get("text") == hint:
        return ""
    if edit.get("showing-hint") == "false":
        return edit.get("text", "")
    raise PreparationError("Editor placeholder evidence is inconsistent")


def inspect_draft(state):
    """Check visible fixture fields; the UI does not prove new versus saved."""
    root = _main(state)
    editor = one(root, PREFIX + "expanded_recycler")
    if editor.get("scrollable") != "false":
        raise PreparationError("Complete event form must be visible before discarding it")
    title = _value(one(editor, PREFIX + "title"), "Add title")
    descriptions = [n for n in editor.iter() if n.get("class") == "android.widget.EditText"
                    and n.get("hint") == "Add description"]
    edits = [n for n in editor.iter() if n.get("class") == "android.widget.EditText"]
    if len(descriptions) != 1 or len(edits) != 2:
        raise PreparationError("Unknown or missing event text fields")
    description = _value(descriptions[0], "Add description")
    if title not in ("", TITLE) or description not in ("", DESCRIPTION) or (not title and description):
        raise PreparationError("Draft content is not the known synthetic fixture")
    if one(root, PREFIX + "close").get("content-desc") != "Cancel" or one(root, PREFIX + "save").get("text") != "Save":
        raise PreparationError("Unknown draft controls")
    expected_text = {"All-day", "China Standard Time", "Does not repeat", "Add location",
                     "Add notification", "Default visibility", "Busy"}
    values = [n.get("text") for n in nodes(editor, PREFIX + "first_line_text")]
    if len(values) != len(expected_text) or set(values) != expected_text:
        raise PreparationError("Draft contains unknown location, recurrence, notification, or visibility settings")
    switches = [n for n in editor.iter() if n.get("class") == "android.widget.Switch"]
    if len(switches) != 1 or switches[0].get("checked") != "false":
        raise PreparationError("Unexpected all-day setting")
    people = [n for n in editor.iter() if n.get("content-desc") == "Add people"]
    if len(people) != 1:
        raise PreparationError("Unknown attendee data")
    people_text = [n.get("text") for n in people[0].iter() if n.get("text")]
    people_descriptions = [n.get("content-desc") for n in people[0].iter()
                           if n is not people[0] and n.get("content-desc")]
    if people_text != ["Add people"] or people_descriptions:
        raise PreparationError("Draft attendees differ from the empty calibrated fixture")
    date_time = {}
    for label in ("Start date", "Start time", "End date", "End time"):
        found = [n.get("content-desc") for n in editor.iter() if n.get("content-desc", "").startswith(label + ": ")]
        if len(found) != 1:
            raise PreparationError("Complete draft date/time evidence is required")
        text = found[0][len(label) + 2:]
        try:
            datetime.strptime(text, "%a, %b %d, %Y" if label.endswith("date") else "%I:%M %p")
        except ValueError as exc:
            raise PreparationError("Unrecognized draft date/time") from exc
        date_time[label] = text
    return {"kind": "blank" if not title else "known_target_form", "title": title,
            "description": description, "date_time": date_time, "source": state.get("directory")}


def saved_time_agrees(state, node, event):
    """Bind relative labels to captured device time and the owned provider row."""
    from resumebench.evaluation.apps.calendar_ui_time import saved_time_matches, saved_time_spec_from_event
    try:
        return saved_time_matches(node.get("content-desc", ""), state, saved_time_spec_from_event(event))
    except ValueError as exc:
        raise PreparationError("Saved-event date evidence is unavailable or inconsistent") from exc


def inspect_detail(state, event):
    root = _main(state)
    if event is None:
        raise PreparationError("Saved detail is not backed by the unique known provider event")
    if nodes(root, PREFIX + "expanded_recycler") or any(n.get("class") == "android.widget.EditText" for n in root.iter()):
        raise PreparationError("A saved event editor must not be closed automatically")
    if one(root, PREFIX + "title").get("text") != TITLE or one(root, PREFIX + "cancel").get("content-desc") != "Close":
        raise PreparationError("Unknown saved event detail")
    if one(root, PREFIX + "info_action_edit_hit").get("content-desc") != "Edit":
        raise PreparationError("Saved-event controls are unavailable")
    if not saved_time_agrees(state, one(root, PREFIX + "time"), event):
        raise PreparationError("Saved-event visible time differs from the fixture")
    descriptions = [n.get("text") for n in nodes(root, PREFIX + "first_line_text") if n.get("text")]
    if descriptions != ([DESCRIPTION] if event["description"] else []):
        raise PreparationError("Visible saved-event content differs from provider evidence")
    return {"title": TITLE, "provider_event_id": event["_id"], "description": event["description"],
            "source": state.get("directory")}


def inspect_home(state):
    root = _main(state)
    if nodes(root, PREFIX + "expanded_recycler") or nodes(root, PREFIX + "save") or nodes(root, PREFIX + "info_action_edit_hit"):
        raise PreparationError("Calendar still has an event sheet open")
    if one(root, PREFIX + "floating_action_button").get("content-desc") != "Create new event":
        raise PreparationError("Unknown Calendar homepage")
    if one(root, PREFIX + "action_today").get("content-desc") != "Jump to Today":
        raise PreparationError("Calendar Today control is unavailable")
    if len([n for n in root.iter() if n.get("content-desc") == "Show Calendar List and Settings drawer"]) != 1:
        raise PreparationError("Calendar navigation drawer must be closed")
    return {"source": state.get("directory")}


class CalendarPreparer:
    def __init__(self, device, provider, checker, directory, report, expected=None, timeout=180):
        self.device, self.provider, self.checker = device, provider, checker
        self.directory, self.report = directory, report
        self.expected = expected or ExpectedEvent.from_local()
        self.deadline = time.monotonic() + timeout
        self.provider.deadline = self.deadline
        self.report.update(actions=[], captures=[], checks=[], inventories=[])

    def capture(self, label):
        path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_{label}'
        self.report["captures"].append(str(path))
        from resumebench.evaluation.apps.calendar_capture import capture_calendar_state
        return capture_calendar_state(self.device, path, deadline=self.deadline)

    def act(self, action):
        item = {"action": action, "status": "attempted"}
        self.report["actions"].append(item)
        self.device.execute_control(action, deadline=self.deadline)
        item["status"] = "completed"
        return self.capture("after_action")

    def click(self, value):
        return self.act({"op": "click", "target": {"by": "id", "value": value}})

    def wait(self, label, predicate):
        deadline = min(self.deadline, time.monotonic() + 15)
        while time.monotonic() < deadline:
            state = self.capture(label)
            if predicate(state):
                return state
            time.sleep(min(0.3, max(0, deadline - time.monotonic())))
        raise PreparationError(f"Timed out waiting for {label}; inspect retained captures")

    def wait_check(self, name):
        def predicate(state):
            verdict = self.checker.check(name, state)
            self.report["checks"].append({"name": name, "result": verdict})
            return verdict["status"] == "true"
        return self.wait(name, predicate)

    def inventory(self, label):
        result = self.provider.inventory()
        self.report["inventories"].append({"label": label, "inventory": deepcopy(result)})
        return result

    def run(self, desired, *, remove_test_event=False, seed_local_calendar=False):
        initial = self.inventory("initial")
        self.report["initial_inventory"] = initial
        guard_initial(2003, initial)
        calendar, event = assert_owned_fixture(initial, self.expected, allow_empty_calendar=seed_local_calendar)
        if event is not None and not remove_test_event:
            raise PreparationError("Saved fixture exists; --remove-test-event is required before preparation")
        state = self.capture("initial")
        if not any(a.startswith(PACKAGE + "/") for a in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("calendar_foreground", lambda s: any(
                a.startswith(PACKAGE + "/") for a in s.get("activity", [])))
        root = _main(state)
        if nodes(root, PREFIX + "expanded_recycler"):
            if event is not None or calendar is None:
                raise PreparationError("An open editor can only be cancelled with a known local calendar and an empty event inventory")
            self.act({"op": "hide_keyboard"})
            state = self.wait("complete_draft", lambda s: len(nodes(tree(s), PREFIX + "expanded_recycler")) == 1
                              and one(tree(s), PREFIX + "expanded_recycler").get("scrollable") == "false")
            draft = inspect_draft(state)
            before_cancel = self.inventory("before_draft_cancel")
            _, saved_event = assert_owned_fixture(before_cancel, self.expected)
            if saved_event is not None or before_cancel["calendars"] != initial["calendars"]:
                raise PreparationError("Calendar inventory changed before draft cancellation; refusing to discard")
            self.report["discarded_draft"] = {**draft, "unsaved_evidence": "initial_and_before_cancel_event_inventories_empty"}
            self.click(PREFIX + "close")
            state = self.wait("draft_closed_or_confirmation", lambda s:
                bool(nodes(tree(s), PREFIX + "floating_action_button")) or bool(nodes(tree(s), "android:id/message")))
            if nodes(tree(state), "android:id/message"):
                dialog = tree(state)
                if one(dialog, "android:id/message").get("text") != "Discard this event?" or one(
                        dialog, "android:id/button2").get("text") != "Discard" or one(
                        dialog, "android:id/button1").get("text") != "Keep editing":
                    raise PreparationError("Unknown discard confirmation; refusing to confirm")
                self.click("android:id/button2")
                state = self.wait("discarded_to_home", lambda s:
                    bool(nodes(tree(s), PREFIX + "floating_action_button")) and not nodes(tree(s), "android:id/message"))
        elif nodes(root, PREFIX + "info_action_edit_hit"):
            self.report["closed_detail"] = inspect_detail(state, event)
            self.click(PREFIX + "cancel")
            state = self.wait("calendar_home", lambda s: bool(nodes(tree(s), PREFIX + "floating_action_button")))
        inspect_home(state)
        if calendar is None:
            self.provider.seed_local_calendar(self.expected, authorized=seed_local_calendar)
        if event is not None:
            self.provider.remove_test_event(self.expected, authorized=remove_test_event)
        empty = self.inventory("after_cleanup")
        _, leftover = assert_owned_fixture(empty, self.expected)
        if leftover is not None:
            raise PreparationError("Provider is not empty after preparation cleanup")
        self.click(PREFIX + "action_today")
        state = self.wait_check("calendar_2003_home_ui")
        inspect_home(state)
        baseline = self.inventory("baseline")
        _, leftover = assert_owned_fixture(baseline, self.expected)
        if leftover is not None:
            raise PreparationError("An event appeared while preparing the baseline")
        combined = {**state, "calendar_provider": {**baseline, "status": "ok", "source_authority": AUTHORITY}}
        verdict = self.checker.check("calendar_2003_home", combined)
        self.report["checks"].append({"name": "calendar_2003_home", "result": verdict})
        if verdict["status"] != "true":
            raise PreparationError("Combined Calendar baseline check failed")
        self.report["baseline_inventory"] = baseline
        if desired == "baseline":
            self.report["final_check"] = "calendar_2003_home"
            return
        self.click(PREFIX + "floating_action_button")
        self.wait("new_event_editor", lambda s: bool(nodes(tree(s), PREFIX + "expanded_recycler")))
        self.act({"op": "hide_keyboard"})
        state = self.wait("blank_full_editor", lambda s: len(nodes(tree(s), PREFIX + "expanded_recycler")) == 1
                          and one(tree(s), PREFIX + "expanded_recycler").get("scrollable") == "false")
        if inspect_draft(state)["kind"] != "blank":
            raise PreparationError("New event sheet is not blank")
        self.act({"op": "input", "target": {"by": "id", "value": PREFIX + "title"}, "text": TITLE, "clear": True})
        self.act({"op": "hide_keyboard"})
        state = self.wait_check("calendar_2003_ready")
        self.report["final_draft"] = inspect_draft(state)
        final = self.inventory("entry")
        _, leftover = assert_owned_fixture(final, self.expected)
        if leftover is not None:
            raise PreparationError("Preparing an unsaved entry must not create a persisted event")
        self.report["final_inventory"] = final
        self.report["entry_provenance"] = {"opened_via": "home_create_new_event",
                                            "baseline_event_count": baseline["event_count"],
                                            "entry_event_count": final["event_count"]}
        self.report["final_check"] = "calendar_2003_ready"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry"), default="baseline")
    parser.add_argument("--remove-test-event", action="store_true")
    parser.add_argument("--seed-local-calendar", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/calendar-2003-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "remove_test_event_authorized": args.remove_test_event,
              "seed_local_calendar_authorized": args.seed_local_calendar, "provider": {}, "passed": False}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next(task for task in suite["tasks"] if task["id"] == 2003)
        expected_environment = {"android_api": 31, "app_version": "2021.23.2-379299120-release", "width": 1080,
                    "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait", "timezone": "Asia/Shanghai"}
        if task["app"] != PACKAGE or any(task["environment"].get(k) != v for k, v in expected_environment.items()):
            raise PreparationError("Task 2003 no longer matches the calibrated preparer's environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        provider = CalendarFixture(args.device, args.adb, report=report["provider"])
        preparer = CalendarPreparer(device, provider, suite["checks"], directory, report)
        report["environment"] = device.preflight(task, deadline=preparer.deadline)
        preparer.run(args.state, remove_test_event=args.remove_test_event, seed_local_calendar=args.seed_local_calendar)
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
