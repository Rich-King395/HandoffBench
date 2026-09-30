"""Prepare the exclusively owned Clock 2008 deletion fixture outside evaluation.

Create/reuse one disabled nonrepeating 7:30 AM 'ResumeBench old alarm' while
preserving the two unlabelled disabled original alarms. Unknown or incomplete
inventories are refused. Cleanup requires --reset-test-alarm when a target
exists. This helper never invokes an Agent, resets app data or uses coordinates.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

from scripts.clock.prepare_clock_2001 import (
    ClockPreparer, PACKAGE, PREFIX, PreparationError, _clock_foreground,
    _no_dialog, _nodes, _one, _tree,
)
from scripts.clock.prepare_clock_2005 import BASELINE, ENVIRONMENT, _checked, _days

LABEL = "ResumeBench old alarm"
TARGET_TIME = "7:30AM"
ROW = {"by": "xpath", "value":
       f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
       f'[.//*[@resource-id="{PREFIX}label" or @resource-id="{PREFIX}edit_label"]'
       f'[@text="{LABEL}" and @content-desc="Label {LABEL}"]]'
       f'[.//*[@resource-id="{PREFIX}digital_clock" and '
       f'translate(@text, "\u200a\u202f ", "")="{TARGET_TIME}"]]'}
NEW_ROW = {"by": "xpath", "value":
           f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
           f'[.//*[@resource-id="{PREFIX}digital_clock" and '
           f'translate(@text, "\u200a\u202f ", "")="{TARGET_TIME}"]]'}


def instance_contract(instance=None):
    if instance is None:
        return 2008, {"hour_24": 7, "minute": 30, "meridiem": "AM", "label": LABEL,
                      "normalized_ui_time": TARGET_TIME, "enabled": False, "repeat_days": []}
    if (not isinstance(instance, dict) or instance.get("source_task_id") != 2008
            or instance.get("app") != PACKAGE or type(instance.get("task_id")) is not int
            or instance["task_id"] == 2008):
        raise PreparationError("Not an explicit Clock delete parameter instance")
    params = instance.get("parameters", {})
    target = deepcopy(params.get("target_alarm", {}))
    hour, minute, label = target.get("hour_24"), target.get("minute"), target.get("label")
    if (params.get("environment") != ENVIRONMENT or params.get("clock_time_format") != "12-hour"
            or type(hour) is not int or not 1 <= hour <= 11 or type(minute) is not int or not 0 <= minute <= 59
            or target.get("meridiem") != "AM" or target.get("enabled") is not False or target.get("repeat_days") != []
            or not isinstance(label, str) or not label.strip() or any(c in label for c in ('"', "'", "\n", "\r"))
            or target.get("normalized_ui_time") != f"{hour}:{minute:02d}AM"
            or target["normalized_ui_time"] in BASELINE):
        raise PreparationError("Clock instance is outside the calibrated disabled once-alarm contract")
    return instance["task_id"], target


def target_row(target_time, label=None):
    value = f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
    if label is not None:
        value += (f'[.//*[@resource-id="{PREFIX}label" or @resource-id="{PREFIX}edit_label"]'
                  f'[@text="{label}" and @content-desc="Label {label}"]]')
    value += (f'[.//*[@resource-id="{PREFIX}digital_clock" and '
              f'translate(@text, "\u200a\u202f ", "")="{target_time}"]]')
    return {"by": "xpath", "value": value}


def fixture_task(registered=None, *, instance=None):
    """Allow pre-registration calibration with the same immutable environment."""
    task_id, _ = instance_contract(instance)
    task = {"id": task_id, "app": PACKAGE, "environment": deepcopy(ENVIRONMENT),
            "rule_key": f"clock_{task_id}_goal", "preparation": {"initial_check": f"clock_{task_id}_home"}}
    if registered is not None:
        if (registered.get("id") != task["id"] or registered.get("app") != PACKAGE
                or registered.get("environment") != ENVIRONMENT
                or registered.get("rule_key") != task["rule_key"]
                or registered.get("preparation", {}).get("initial_check") != task["preparation"]["initial_check"]):
            raise PreparationError("Registered Clock 2008 task differs from this fixture contract")
        return registered
    return task


def _label(row, expanded, target_label=LABEL):
    labels = _nodes(row, PREFIX + "label") + _nodes(row, PREFIX + "edit_label")
    if not labels and not expanded:
        return ""
    if len(labels) != 1 or labels[0].get("resource-id") != PREFIX + ("edit_label" if expanded else "label"):
        raise PreparationError("Alarm label evidence is missing or ambiguous")
    text, description = labels[0].get("text"), labels[0].get("content-desc")
    if expanded and text == "Label" and description == "No label specified":
        return ""
    if text == target_label and description == "Label " + target_label:
        return target_label
    raise PreparationError("Unknown alarm label; refusing mutation")


def inspect_alarm_list(state, *, allow_created_unlabelled=False, allow_created_enabled=False,
                       target_time=TARGET_TIME, target_label=LABEL):
    """Prove complete visible records, not Clock database identities.

    The two flags are exclusively for creation by this process after proving
    only the two protected originals existed. Initial/reset inspections never
    use them and cannot adopt an anonymous task-2001 alarm at the same time.
    """
    if not _clock_foreground(state):
        raise PreparationError("Clock is not foreground")
    _no_dialog(state)
    root = _tree(state)
    if root.tag != "hierarchy" or not any(n.get("package") == PACKAGE for n in root.iter()):
        raise PreparationError("Normalized Clock UI evidence is required")
    allowed = {PACKAGE, "com.android.systemui", "com.google.android.inputmethod.latin"}
    if any(n.get("package") and n.get("package") not in allowed for n in root.iter()):
        raise PreparationError("Foreign UI window prevents fixture inspection")
    selected = [n for n in root.iter() if n.get("package") == PACKAGE and n.get("content-desc") == "Alarm"
                and n.get("selected") == "true"]
    if len(selected) != 1:
        raise PreparationError("The Alarm tab is not selected")
    listing = _one(root, PREFIX + "alarm_recycler_view")
    if listing.get("scrollable") != "false" or len(listing) not in (2, 3):
        raise PreparationError("Expected a complete non-scrollable list of two originals and at most one owned alarm")
    if any(n.get("package") != PACKAGE for n in listing.iter()):
        raise PreparationError("Alarm inventory contains foreign or unbound UI nodes")
    inventory = {}
    for row in listing:
        alarm_time = re.sub(r"\s+", "", _one(row, PREFIX + "digital_clock").get("text", ""))
        if alarm_time in inventory or alarm_time not in {*BASELINE, target_time}:
            raise PreparationError("Unknown or duplicate alarm time")
        deletes = _nodes(row, PREFIX + "delete")
        if len(deletes) > 1:
            raise PreparationError("Ambiguous alarm expansion evidence")
        expanded = bool(deletes)
        if _one(row, PREFIX + "arrow").get("content-desc") != ("Collapse alarm" if expanded else "Expand alarm"):
            raise PreparationError("Alarm expansion controls disagree")
        enabled = _checked(_one(row, PREFIX + "onoff"))
        label, days = _label(row, expanded, target_label), _days(row, expanded)
        if alarm_time in BASELINE:
            if enabled or label or days != BASELINE[alarm_time]:
                raise PreparationError("An original alarm differs from its protected disabled baseline")
        else:
            if label != target_label and not (allow_created_unlabelled and not label and expanded):
                raise PreparationError("Target is not the labelled owned Clock 2008 fixture")
            if enabled and not allow_created_enabled:
                raise PreparationError("Owned Clock 2008 target is unexpectedly enabled")
            if days:
                raise PreparationError("Owned Clock 2008 target must be nonrepeating")
        inventory[alarm_time] = {"enabled": enabled, "label": label, "days": list(days), "expanded": expanded}
    if not set(BASELINE) <= inventory.keys():
        raise PreparationError("An original alarm is missing")
    return inventory


def _empty_initial_alarm_list(state):
    """Recognize only the measured Alarm shell before its rows have loaded."""
    if state.get("activity") != [PACKAGE + "/com.android.deskclock.DeskClock"]:
        return False
    root = _tree(state)
    if (root.tag != "hierarchy" or len(root) != 1
            or root[0].get("class") != "android.widget.FrameLayout"
            or any(node.get("package") != PACKAGE for node in root.iter() if node is not root)
            or any("Dialog" in node.get("class", "") for node in root.iter())):
        return False
    try:
        _no_dialog(state)
        tabs = _one(root, PREFIX + "tabs")
        selected = [node for node in tabs.iter() if node.get("content-desc") == "Alarm"]
        listing = _one(root, PREFIX + "alarm_recycler_view")
        add = _one(root, PREFIX + "fab")
    except PreparationError:
        return False
    return (len(selected) == 1
            and all(selected[0].get(key) == value for key, value in {
                "selected": "true", "displayed": "true", "enabled": "true"}.items())
            and len(listing) == 0
            and all(listing.get(key) == value for key, value in {
                "class": "android.support.v7.widget.RecyclerView", "displayed": "true",
                "enabled": "true", "scrollable": "false"}.items())
            and all(add.get(key) == value for key, value in {
                "class": "android.widget.ImageButton", "content-desc": "Add alarm",
                "displayed": "true", "enabled": "true", "clickable": "true"}.items()))


class ClockDeletePreparer(ClockPreparer):
    def __init__(self, device, checker, directory, report, timeout=180, *, instance=None):
        self.task_id, self.target = instance_contract(instance)
        self.instance = deepcopy(instance)
        self.target_time, self.label = self.target["normalized_ui_time"], self.target["label"]
        self.row, self.new_row = target_row(self.target_time, self.label), target_row(self.target_time)
        super().__init__(device, checker, directory, report, timeout)

    def inventory(self, state, **kwargs):
        return inspect_alarm_list(state, target_time=self.target_time, target_label=self.label, **kwargs)

    def act(self, action):
        record = {"action": deepcopy(action), "status": "attempted"}
        self.report["actions"].append(record)
        result = self.device.execute_control(action, deadline=self.deadline)
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise PreparationError("Clock preparation action failed; no retry")
        record["status"] = "completed"

    def wait_initial_inventory(self, state):
        """Wait at most five seconds for the known empty startup list, read-only."""
        deadline = min(self.deadline, time.monotonic() + 5)
        while True:
            try:
                self.inventory(state)
                return state
            except PreparationError:
                if not _empty_initial_alarm_list(state):
                    raise
            self.report.setdefault("inventory_recaptures", []).append({
                "wait": "initial_alarm_inventory", "reason": "known_empty_alarm_startup_list",
                "capture": self.report["captures"][-1]})
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise PreparationError("Timed out waiting for initial alarm inventory; inspect retained captures")
            time.sleep(min(.2, remaining))
            if time.monotonic() >= deadline:
                raise PreparationError("Timed out waiting for initial alarm inventory; inspect retained captures")
            path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_initial_alarm_inventory'
            self.report["captures"].append(str(path))
            state = self.device.capture(path, deadline=deadline)
            if time.monotonic() >= deadline:
                raise PreparationError("Timed out waiting for initial alarm inventory; inspect retained captures")

    def create_time(self):
        """Create this instance's time without running the fixed 2001 task."""
        if set(self.inventory(self.capture("before_create_time"))) != set(BASELINE):
            raise PreparationError("Clock creation requires exactly the protected original pair")
        self.click(PREFIX + "fab")
        state = self.wait("time_picker", lambda s: bool(_nodes(_tree(s), "android:id/timePicker")))
        if not _nodes(_tree(state), "android:id/input_hour"):
            self.click("android:id/toggle_mode")
            self.wait("time_fields", lambda s: bool(_nodes(_tree(s), "android:id/input_hour")))
        for resource_id, value in (("android:id/input_hour", str(self.target["hour_24"])),
                                   ("android:id/input_minute", str(self.target["minute"]))):
            self.act({"op": "input", "target": {"by": "id", "value": resource_id}, "text": value, "clear": True})
            self.wait("entered_" + resource_id.rsplit("/", 1)[-1], lambda s, rid=resource_id, text=value:
                      _one(_tree(s), rid).get("text") == text)
        self.click("android:id/am_pm_spinner")
        self.wait("am_option", lambda s: any(n.get("text") == "AM" and n.get("class") == "android.widget.CheckedTextView"
                                            for n in _tree(s).iter()))
        self.act({"op": "click", "target": {"by": "xpath", "value": '//android.widget.CheckedTextView[@text="AM"]'}})
        self.wait("time_confirmed", lambda s: any(n.get("text") == "AM" for n in
                  _one(_tree(s), "android:id/am_pm_spinner").iter()) and
                  _one(_tree(s), "android:id/input_hour").get("text") == str(self.target["hour_24"]) and
                  _one(_tree(s), "android:id/input_minute").get("text") == str(self.target["minute"]))
        self.click("android:id/button1")

    def wait_inventory(self, label, predicate, **kwargs):
        def complete_inventory(state):
            try:
                inventory = self.inventory(state, **kwargs)
            except PreparationError as exc:
                # The first frame after saving a newly created alarm's label
                # can race dialog/IME dismissal and omit its lower controls.
                # Recapture only this measured incomplete evidence; no action
                # is retried and a complete strict inventory remains mandatory.
                if (label != "label_saved" or self.report.get("created_during_this_preparation") is not True
                        or str(exc) != f"Expected exactly one {PREFIX}arrow; found 0"):
                    raise
                self.report.setdefault("inventory_recaptures", []).append({
                    "wait": label, "reason": str(exc), "capture": self.report["captures"][-1]})
                return False
            return predicate(inventory)
        return self.wait(label, complete_inventory)

    def create(self):
        # Preserve the original 2008 path. Parameter instances use a separate
        # measured-control path so neither a 7:30 value nor a 2001 check leaks
        # into the new alarm's preparation.
        if self.instance is None:
            ClockPreparer.run(self, "entry")
        else:
            self.create_time()
        self.wait_inventory("created_unlabelled", lambda inv: self.target_time in inv,
                            allow_created_unlabelled=True, allow_created_enabled=True)
        self.report["created_during_this_preparation"] = True
        self.click(PREFIX + "edit_label", within=self.new_row)
        self.wait("label_editor", lambda state: len(_nodes(_tree(state), PREFIX + "label_input_field")) == 1)
        self.act({"op": "input", "target": {"by": "id", "value": PREFIX + "label_input_field"},
                  "text": self.label, "clear": True})
        self.wait("label_entered", lambda state: _one(_tree(state), PREFIX + "label_input_field").get("text") == self.label)
        self.click("android:id/button1")
        state = self.wait_inventory("label_saved", lambda inv: inv[self.target_time]["label"] == self.label,
                                    allow_created_enabled=True)
        # Read enabled state, rather than assuming a toggle count.
        if self.inventory(state, allow_created_enabled=True)[self.target_time]["enabled"]:
            self.click(PREFIX + "onoff", within=self.row)
            state = self.wait_inventory("owned_alarm_disabled", lambda inv: not inv[self.target_time]["enabled"])
        return state

    def run(self, desired, reset_test_alarm=False):
        if desired not in {"baseline", "entry", "clean"}:
            raise PreparationError("Unknown Clock 2008 fixture state")
        state = self.capture("initial")
        if not _clock_foreground(state):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("clock_foreground", _clock_foreground)
        _no_dialog(state)
        tabs = [n for n in _tree(state).iter() if n.get("package") == PACKAGE and n.get("content-desc") == "Alarm"]
        if len(tabs) != 1:
            raise PreparationError("Cannot identify the Alarm tab")
        if tabs[0].get("selected") != "true":
            self.act({"op": "click", "target": {"by": "accessibility_id", "value": "Alarm"}})
            state = self.wait("alarm_list", lambda s: bool(_nodes(_tree(s), PREFIX + "alarm_recycler_view")))
        state = self.wait_initial_inventory(state)
        initial = self.inventory(state)
        self.report["initial_inventory"] = deepcopy(initial)
        guard_initial(self.task_id, initial)
        if desired == "clean" and self.target_time in initial:
            if not reset_test_alarm:
                raise PreparationError("Removing the owned alarm requires --reset-test-alarm")
            if not initial[self.target_time]["expanded"]:
                self.click(PREFIX + "arrow", within=self.row)
                state = self.wait_inventory("owned_alarm_expanded", lambda inv: inv[self.target_time]["expanded"])
            self.inventory(state)
            self.click(PREFIX + "delete", within=self.row)
            state = self.wait_inventory("owned_alarm_removed", lambda inv: set(inv) == set(BASELINE))
        elif desired != "clean":
            if self.target_time not in initial:
                state = self.create()
                # The inherited creation routine also records an inventory;
                # retain the true external preparation initial observation.
                self.report["initial_inventory"] = deepcopy(initial)
            should_expand = desired == "entry"
            if self.inventory(state)[self.target_time]["expanded"] != should_expand:
                self.click(PREFIX + "arrow", within=self.row)
                state = self.wait_inventory("requested_expansion", lambda inv: inv[self.target_time]["expanded"] == should_expand)
        for alarm_time in BASELINE:
            if not self.inventory(state)[alarm_time]["expanded"]:
                continue
            row = {"by": "xpath", "value": f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
                   f'[.//*[@resource-id="{PREFIX}digital_clock" and translate(@text, "\u200a\u202f ", "")="{alarm_time}"]]'}
            self.click(PREFIX + "arrow", within=row)
            state = self.wait_inventory("collapsed_original", lambda inv, key=alarm_time: not inv[key]["expanded"])
        final = self.inventory(state)
        if len(final) != (2 if desired == "clean" else 3):
            raise PreparationError("Final complete inventory differs from requested fixture")
        self.report.update(final_inventory=final, final_check=f"clock_{self.task_id}_" + ("home" if desired == "baseline" else desired),
                           inventory_scope="complete_non_scrollable_alarm_ui_not_database_identity")
        return state


def main(argv=None, *, instance=None):
    task_id, _ = instance_contract(instance)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    parser.add_argument("--reset-test-alarm", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / f"artifacts/clock-{task_id}-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "task_id": task_id, "fixture_version": "clock-delete-v1",
              "model_calls": 0, "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "reset_test_alarm_authorized": args.reset_test_alarm, "passed": False}
    if instance is not None:
        report["instance"] = deepcopy(instance)
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        registered = next((task for task in suite["tasks"] if task["id"] == task_id), None)
        task = fixture_task(registered, instance=instance)
        report["configuration_scope"] = "registered_task" if registered else "pre_registration_fixture_calibration"
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        preparer = ClockDeletePreparer(device, suite["checks"], directory, report, timeout=240, instance=instance)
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
