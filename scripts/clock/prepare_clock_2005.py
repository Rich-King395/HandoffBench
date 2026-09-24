"""Prepare/reset the owned Clock 2005 edit fixture, outside Agent evaluation.

Baseline: one enabled 'ResumeBench commute' alarm at 6:45 AM every day and the
two original disabled alarms. Entry expands that same alarm. ``clean`` removes
only the verified owned alarm and requires --reset-test-alarm. Unknown records,
open editors, incomplete lists, and changed original alarms are never repaired.
No model calls, coordinates, application-data reset, or credentials are used.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

from scripts.clock.prepare_clock_2001 import (  # noqa: E402
    ClockPreparer, PACKAGE, PREFIX, PreparationError, _clock_foreground,
    _no_dialog, _nodes, _one, _tree,
)

LABEL = "ResumeBench commute"
DAYS = ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")
WEEKDAYS = DAYS[1:6]
BASELINE = {"8:30AM": WEEKDAYS, "9:00AM": ("Sunday", "Saturday")}
ENVIRONMENT = {"android_api": 31, "app_version": "6.2.1", "width": 1080,
               "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}
ROW = {"by": "xpath", "value":
       f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
       f'[.//*[@resource-id="{PREFIX}label" or @resource-id="{PREFIX}edit_label"]'
       f'[@text="{LABEL}" and @content-desc="Label {LABEL}"]]'}
NEW_ROW = {"by": "xpath", "value":
           f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
           f'[.//*[@resource-id="{PREFIX}digital_clock" and '
           'translate(@text, "\u200a\u202f ", "")="6:45AM"]]'}


def _checked(node):
    value = node.get("checked")
    if value not in {"true", "false"}:
        raise PreparationError("Missing or ambiguous checked state")
    return value == "true"


def _label(row, expanded):
    labels = _nodes(row, PREFIX + "label") + _nodes(row, PREFIX + "edit_label")
    if not labels and not expanded:
        return ""
    if len(labels) != 1 or labels[0].get("resource-id") != PREFIX + (
            "edit_label" if expanded else "label"):
        raise PreparationError("Alarm label evidence is missing or ambiguous")
    text, description = labels[0].get("text"), labels[0].get("content-desc")
    if expanded and text == "Label" and description == "No label specified":
        return ""
    if text == LABEL and description == "Label " + LABEL:
        return LABEL
    raise PreparationError("Unknown alarm label: refusing mutation")


def _days(row, expanded):
    if expanded:
        repeat = _checked(_one(row, PREFIX + "repeat_onoff"))
        buttons = _nodes(row, PREFIX + "day_button_box")
        if not repeat:
            if buttons:
                raise PreparationError("Repeat is off but day controls remain visible")
            return ()
        if len(buttons) != 7 or {n.get("content-desc") for n in buttons} != set(DAYS):
            raise PreparationError("Cannot prove seven distinct day controls")
        checked = {n.get("content-desc"): _checked(n) for n in buttons}
        selected = tuple(day for day in DAYS if checked[day])
        if not selected:
            raise PreparationError("Repeat is on with no selected days")
        return selected
    summaries = _nodes(row, PREFIX + "days_of_week")
    if not summaries:
        return ()
    summary = _one(row, PREFIX + "days_of_week")
    text, description = summary.get("text", ""), summary.get("content-desc", "")
    if text == description == "Every day":
        return DAYS
    selected = tuple(description.split(", "))
    if not selected or len(set(selected)) != len(selected) or any(day not in DAYS for day in selected):
        raise PreparationError("Unknown collapsed repeat summary")
    if selected != tuple(day for day in DAYS if day in selected) or text != ", ".join(day[:3] for day in selected):
        raise PreparationError("Inconsistent collapsed repeat evidence")
    return selected


def inspect_alarm_list(state, *, allow_new_unlabelled=False):
    """Return a complete UI inventory; this is not a database identity claim.

    The temporary unlabelled 6:45 record is allowed only within creation after
    this process has proved an empty fixture slot and pressed the time picker.
    It is never accepted by initial inspection or deletion/reset.
    """
    if not _clock_foreground(state):
        raise PreparationError("Clock is not foreground")
    _no_dialog(state)
    root = _tree(state)
    selected = [n for n in root.iter() if n.get("content-desc") == "Alarm"
                and n.get("selected") == "true"]
    if len(selected) != 1:
        raise PreparationError("The Alarm tab is not selected")
    listing = _one(root, PREFIX + "alarm_recycler_view")
    if listing.get("scrollable") != "false":
        raise PreparationError("The full non-scrollable alarm list is required")
    if len(listing) not in (2, 3):
        raise PreparationError("Expected two originals and at most one owned alarm")
    inventory = {}
    for row in listing:
        alarm_time = re.sub(r"\s+", "", _one(row, PREFIX + "digital_clock").get("text", ""))
        if alarm_time in inventory or alarm_time not in {*BASELINE, "6:45AM", "7:00AM"}:
            raise PreparationError("Unknown or duplicate alarm time")
        deletes = _nodes(row, PREFIX + "delete")
        if len(deletes) > 1:
            raise PreparationError("Ambiguous alarm expansion evidence")
        expanded = bool(deletes)
        if _one(row, PREFIX + "arrow").get("content-desc") != (
                "Collapse alarm" if expanded else "Expand alarm"):
            raise PreparationError("Alarm expansion controls disagree")
        enabled = _checked(_one(row, PREFIX + "onoff"))
        label, days = _label(row, expanded), _days(row, expanded)
        if alarm_time in BASELINE:
            if enabled or label or days != BASELINE[alarm_time]:
                raise PreparationError("An original alarm differs from the disabled baseline")
        elif label != LABEL:
            if not (allow_new_unlabelled and alarm_time == "6:45AM" and label == "" and expanded):
                raise PreparationError("Target is not the labelled owned fixture")
        if alarm_time not in BASELINE and not enabled:
            raise PreparationError("Owned target is unexpectedly disabled; refusing repair")
        inventory[alarm_time] = {"enabled": enabled, "label": label,
                                 "days": list(days), "expanded": expanded}
    if not set(BASELINE) <= inventory.keys():
        raise PreparationError("An original alarm is missing")
    if len([key for key in inventory if key not in BASELINE]) > 1:
        raise PreparationError("More than one possible owned target")
    return inventory


def target_item(inventory):
    return next((value for key, value in inventory.items() if key not in BASELINE), None)


def is_initial(inventory):
    target = inventory.get("6:45AM")
    return len(inventory) == 3 and bool(target) and target["label"] == LABEL and target["days"] == list(DAYS)


class ClockEditPreparer(ClockPreparer):
    """Reuse bounded Appium operations and artifact capture from task 2001."""

    def inventory(self, state, **kwargs):
        return inspect_alarm_list(state, **kwargs)

    def _wait_inventory(self, label, predicate, *, allow_new=False):
        return self.wait(label, lambda state: predicate(self.inventory(
            state, allow_new_unlabelled=allow_new)))

    def _time_picker(self):
        state = self.wait("time_picker", lambda s: bool(_nodes(_tree(s), "android:id/timePicker")))
        if not _nodes(_tree(state), "android:id/input_hour"):
            self.click("android:id/toggle_mode")
            self.wait("time_fields", lambda s: bool(_nodes(_tree(s), "android:id/input_hour")))
        for rid, value in (("android:id/input_hour", "6"), ("android:id/input_minute", "45")):
            self.act({"op": "input", "target": {"by": "id", "value": rid}, "text": value, "clear": True})
            self.wait("entered_" + rid.rsplit("/", 1)[-1], lambda s, key=rid, text=value:
                      _one(_tree(s), key).get("text") == text)
        self.click("android:id/am_pm_spinner")
        self.wait("am_option", lambda s: any(n.get("text") == "AM" and n.get("class") ==
                  "android.widget.CheckedTextView" for n in _tree(s).iter()))
        self.act({"op": "click", "target": {"by": "xpath", "value": '//android.widget.CheckedTextView[@text="AM"]'}})
        self.wait("initial_time_confirmed", lambda s: any(n.get("text") == "AM" for n in
                  _one(_tree(s), "android:id/am_pm_spinner").iter()) and
                  _one(_tree(s), "android:id/input_hour").get("text") == "6" and
                  _one(_tree(s), "android:id/input_minute").get("text") == "45")
        self.click("android:id/button1")

    def _create(self):
        self.click(PREFIX + "fab")
        self._time_picker()
        self._wait_inventory("new_owned_alarm", lambda inv: len(inv) == 3 and
                             inv["6:45AM"]["label"] == "" and inv["6:45AM"]["expanded"], allow_new=True)
        self.report["created_during_this_preparation"] = True
        self.click(PREFIX + "edit_label", within=NEW_ROW)
        self.wait("label_dialog", lambda s: len(_nodes(_tree(s), PREFIX + "label_input_field")) == 1)
        self.act({"op": "input", "target": {"by": "id", "value": PREFIX + "label_input_field"},
                  "text": LABEL, "clear": True})
        self.wait("label_entered", lambda s: _one(_tree(s), PREFIX + "label_input_field").get("text") == LABEL)
        self.click("android:id/button1")
        state = self._wait_inventory("label_saved", lambda inv: inv["6:45AM"]["label"] == LABEL)
        if not target_item(self.inventory(state))["days"]:
            self.click(PREFIX + "repeat_onoff", within=ROW)
            state = self._wait_inventory("repeat_enabled", lambda inv: bool(inv["6:45AM"]["days"]))
        for day in DAYS:
            if day in target_item(self.inventory(state))["days"]:
                continue
            self.act({"op": "click", "target": {"by": "xpath", "value":
                      f'.//*[@resource-id="{PREFIX}day_button_box" and @content-desc="{day}"]',
                      "within": ROW}})
            state = self._wait_inventory("selected_" + day.lower(), lambda inv, value=day:
                                         value in inv["6:45AM"]["days"])
        return self._wait_inventory("all_days_initial", is_initial)

    def run(self, desired, reset_test_alarm=False):
        if desired not in {"baseline", "entry", "clean"}:
            raise PreparationError("Unknown fixture state")
        state = self.capture("initial")
        if not _clock_foreground(state):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("clock_foreground", _clock_foreground)
        _no_dialog(state)
        tabs = [n for n in _tree(state).iter() if n.get("content-desc") == "Alarm"]
        if len(tabs) != 1:
            raise PreparationError("Cannot identify the Alarm tab")
        if tabs[0].get("selected") != "true":
            self.act({"op": "click", "target": {"by": "accessibility_id", "value": "Alarm"}})
            state = self.wait("alarm_list", lambda s: bool(_nodes(_tree(s), PREFIX + "alarm_recycler_view")))
        inventory = self.inventory(state)
        self.report["initial_inventory"] = inventory
        guard_initial(2005, inventory)
        target = target_item(inventory)
        if target and (desired == "clean" or not is_initial(inventory)):
            if not reset_test_alarm:
                raise PreparationError("Owned fixture needs reset/removal; pass --reset-test-alarm")
            if not target["expanded"]:
                self.click(PREFIX + "arrow", within=ROW)
                state = self._wait_inventory("owned_alarm_expanded", lambda inv: target_item(inv)["expanded"])
            # Re-prove the entire list immediately before the only destructive operation.
            self.inventory(state)
            self.click(PREFIX + "delete", within=ROW)
            state = self._wait_inventory("owned_alarm_removed", lambda inv: len(inv) == 2)
            inventory = self.inventory(state)
        if desired != "clean":
            if target_item(inventory) is None:
                state = self._create()
            inventory = self.inventory(state)
            if not is_initial(inventory):
                raise PreparationError("Created fixture does not match the initial contract")
            should_expand = desired == "entry"
            if target_item(inventory)["expanded"] != should_expand:
                self.click(PREFIX + "arrow", within=ROW)
                state = self._wait_inventory("requested_expansion", lambda inv:
                                             is_initial(inv) and target_item(inv)["expanded"] == should_expand)
        # Preserve business values while returning both protected originals to
        # the calibrated collapsed list layout.
        for alarm_time in BASELINE:
            if not self.inventory(state)[alarm_time]["expanded"]:
                continue
            original_row = {"by": "xpath", "value":
                            f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
                            f'[.//*[@resource-id="{PREFIX}digital_clock" and '
                            f'translate(@text, "\u200a\u202f ", "")="{alarm_time}"]]'}
            self.click(PREFIX + "arrow", within=original_row)
            state = self._wait_inventory("collapsed_original_" + alarm_time.replace(":", ""),
                                         lambda inv, key=alarm_time: not inv[key]["expanded"])
        final = self.inventory(state)
        self.report["final_inventory"] = final
        self.report["final_check"] = "clock_2005_" + desired
        self.report["inventory_scope"] = "complete_non_scrollable_alarm_ui_not_database_identity"
        if desired == "clean" and len(final) != 2:
            raise PreparationError("Owned alarm removal could not be verified")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    parser.add_argument("--reset-test-alarm", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/clock-2005-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "task_id": 2005,
              "fixture_version": "clock-edit-v1", "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "reset_test_alarm_authorized": args.reset_test_alarm, "passed": False}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next((item for item in suite["tasks"] if item["id"] == 2005), None)
        if task is None or task["app"] != PACKAGE or any(
                task["environment"].get(key) != value for key, value in ENVIRONMENT.items()):
            raise PreparationError("Task 2005 is absent or differs from the fixture environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        preparer = ClockEditPreparer(device, suite["checks"], directory, report, timeout=240)
        report["environment"] = device.preflight(task, deadline=preparer.deadline)
        preparer.run(args.state, args.reset_test_alarm)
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
    print(json.dumps({"directory": str(directory), **report}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
