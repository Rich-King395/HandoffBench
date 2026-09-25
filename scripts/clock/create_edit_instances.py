"""Owned Clock creation/edit parameter fixtures using measured UI controls.

Instances retain complete visible inventory checks and the two protected alarms.
This module never imports parameter values from a different task or modifies
legacy 2001/2005 defaults. Clock identities are UI records, not database IDs.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import tempfile

from resumebench.batch.legacy_guards import guard_initial
from scripts.clock.prepare_clock_2001 import (
    ROOT, ClockPreparer, PACKAGE, PREFIX, PreparationError, _clock_foreground,
    _no_dialog, _nodes, _one, _tree,
)
from scripts.clock.prepare_clock_2005 import BASELINE, DAYS, WEEKDAYS, ENVIRONMENT, _checked, _days
from scripts.clock.prepare_clock_2008 import _label, target_row


def instance_contract(instance):
    if (not isinstance(instance, dict) or instance.get("source_task_id") not in (2001, 2005)
            or instance.get("app") != PACKAGE or type(instance.get("task_id")) is not int
            or instance["task_id"] in (2001, 2005)):
        raise PreparationError("Not an explicit Clock create/edit parameter instance")
    source, params = instance["source_task_id"], instance.get("parameters", {})
    expected = {"environment", "clock_time_format", "target_alarm", "proposed_scenario_id",
                "user_added_label" if source == 2001 else "initial_alarm"}
    if (set(params) != expected or params.get("environment") != ENVIRONMENT
            or params.get("clock_time_format") != "12-hour"
            or params.get("proposed_scenario_id") != instance.get("scenario_id")):
        raise PreparationError("Clock instance parameter shape/environment differs")
    target = deepcopy(params.get("target_alarm", {}))
    initial = deepcopy(params.get("initial_alarm", target))
    for alarm, days in ((target, WEEKDAYS), (initial, DAYS if source == 2005 else WEEKDAYS)):
        if set(alarm) != {"hour_24", "minute", "meridiem", "normalized_ui_time", "enabled", "repeat_days", "label"}:
            raise PreparationError("Clock alarm fields differ from the parameter contract")
        hour, minute, label = alarm["hour_24"], alarm["minute"], alarm["label"]
        if (type(hour) is not int or not 1 <= hour <= 11 or type(minute) is not int or not 0 <= minute <= 59
                or alarm["meridiem"] != "AM" or alarm["enabled"] is not True
                or alarm["repeat_days"] != list(days) or not isinstance(label, str)
                or re.fullmatch(r"[A-Za-z0-9 ]{0,80}", label) is None
                or alarm["normalized_ui_time"] != f"{hour}:{minute:02d}AM"
                or alarm["normalized_ui_time"] in BASELINE):
            raise PreparationError("Clock alarm is outside the calibrated morning weekday contract")
    if source == 2001:
        label = params["user_added_label"]
        if target["label"] or not isinstance(label, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ]{0,79}", label):
            raise PreparationError("Creation goal is unlabelled; user adds a distinct nonempty label")
    elif (not target["label"] or target["label"] != initial["label"]
          or target["normalized_ui_time"] == initial["normalized_ui_time"]):
        raise PreparationError("Edit must preserve a nonempty label while changing time")
    return instance["task_id"], source, initial, target


def fixture_task(registered=None, *, instance):
    tid, _, _, _ = instance_contract(instance)
    task = {"id": tid, "app": PACKAGE, "environment": deepcopy(ENVIRONMENT),
            "rule_key": f"clock_{tid}_goal", "preparation": {"initial_check": f"clock_{tid}_home"}}
    if registered is not None:
        if (any(registered.get(k) != task[k] for k in ("id", "app", "environment", "rule_key"))
                or registered.get("preparation", {}).get("initial_check") != task["preparation"]["initial_check"]):
            raise PreparationError("Registered Clock instance differs from fixture contract")
        return registered
    return task


def inspect_alarm_list(state, *, instance, allow_created_unlabelled=False):
    """Prove full visible inventory before any mutation; never adopt another task."""
    _, source, initial, target = instance_contract(instance)
    if not _clock_foreground(state):
        raise PreparationError("Clock is not foreground")
    _no_dialog(state)
    root = _tree(state)
    selected = [n for n in root.iter() if n.get("content-desc") == "Alarm" and n.get("selected") == "true"]
    if len(selected) != 1:
        raise PreparationError("The Alarm tab is not selected")
    listing = _one(root, PREFIX + "alarm_recycler_view")
    if listing.get("scrollable") != "false" or len(listing) not in (2, 3):
        raise PreparationError("Expected complete non-scrollable two-original/one-target inventory")
    allowed = {initial["normalized_ui_time"], target["normalized_ui_time"]}
    owned_label = instance["parameters"]["user_added_label"] if source == 2001 else target["label"]
    inventory = {}
    for row in listing:
        clock = _one(row, PREFIX + "digital_clock")
        value = re.sub(r"\s+", "", clock.get("text", ""))
        if value in inventory or value not in set(BASELINE) | allowed:
            raise PreparationError("Unknown or duplicate alarm time")
        deletes = _nodes(row, PREFIX + "delete")
        expanded = bool(deletes)
        if len(deletes) > 1 or _one(row, PREFIX + "arrow").get("content-desc") != (
                "Collapse alarm" if expanded else "Expand alarm"):
            raise PreparationError("Alarm expansion evidence disagrees")
        label = _label(row, expanded, owned_label)
        enabled, days = _checked(_one(row, PREFIX + "onoff")), _days(row, expanded)
        if value in BASELINE:
            if enabled or label or days != BASELINE[value]:
                raise PreparationError("Protected original alarm differs from baseline")
        elif not enabled:
            raise PreparationError("Owned alarm is unexpectedly disabled")
        elif source == 2005 and label != owned_label:
            if not (allow_created_unlabelled and value == initial["normalized_ui_time"] and not label and expanded):
                raise PreparationError("Target is not this instance's labelled fixture")
        inventory[value] = {"enabled": enabled, "label": label, "days": list(days), "expanded": expanded}
    if not set(BASELINE) <= inventory.keys():
        raise PreparationError("Protected original alarm is missing")
    return inventory


def target_item(inventory):
    return next((row for key, row in inventory.items() if key not in BASELINE), None)


class ClockInstancePreparer(ClockPreparer):
    def __init__(self, device, checker, directory, report, *, instance, timeout=300):
        super().__init__(device, checker, directory, report, timeout)
        self.instance = deepcopy(instance)
        self.task_id, self.source, self.initial, self.target = instance_contract(instance)
        self.new_row = target_row(self.initial["normalized_ui_time"])
        self.row = target_row(self.target["normalized_ui_time"]) if self.source == 2001 else {
            "by": "xpath", "value": f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
            f'[.//*[@resource-id="{PREFIX}label" or @resource-id="{PREFIX}edit_label"]'
            f'[@text="{self.target["label"]}" and @content-desc="Label {self.target["label"]}"]]'}

    def inventory(self, state, **kwargs):
        return inspect_alarm_list(state, instance=self.instance, **kwargs)

    def wait_inventory(self, name, predicate, *, allow_new=False):
        return self.wait(name, lambda state: predicate(self.inventory(state, allow_created_unlabelled=allow_new)))

    def is_initial(self, inventory):
        if self.source == 2001:
            return set(inventory) == set(BASELINE)
        target = inventory.get(self.initial["normalized_ui_time"])
        return len(inventory) == 3 and bool(target) and target["label"] == self.initial["label"] and target["days"] == list(DAYS)

    def create_time(self):
        self.click(PREFIX + "fab")
        state = self.wait("time_picker", lambda s: bool(_nodes(_tree(s), "android:id/timePicker")))
        if not _nodes(_tree(state), "android:id/input_hour"):
            self.click("android:id/toggle_mode")
            self.wait("time_fields", lambda s: bool(_nodes(_tree(s), "android:id/input_hour")))
        for rid, value in (("android:id/input_hour", str(self.initial["hour_24"])),
                           ("android:id/input_minute", f'{self.initial["minute"]:02d}')):
            self.act({"op": "input", "target": {"by": "id", "value": rid}, "text": value, "clear": True})
            self.wait("entered_" + rid.rsplit("/", 1)[-1], lambda s, key=rid, text=value:
                      _one(_tree(s), key).get("text") == text)
        self.click("android:id/am_pm_spinner")
        self.wait("am_option", lambda s: any(n.get("text") == "AM" and n.get("class") ==
                  "android.widget.CheckedTextView" for n in _tree(s).iter()))
        self.act({"op": "click", "target": {"by": "xpath", "value": '//android.widget.CheckedTextView[@text="AM"]'}})
        self.wait("time_confirmed", lambda s: any(n.get("text") == "AM" for n in
                  _one(_tree(s), "android:id/am_pm_spinner").iter()) and
                  _one(_tree(s), "android:id/input_hour").get("text") == str(self.initial["hour_24"]) and
                  _one(_tree(s), "android:id/input_minute").get("text") == f'{self.initial["minute"]:02d}')
        self.click("android:id/button1")
        return self.wait_inventory("new_owned_alarm", lambda inv: len(inv) == 3 and
                   target_item(inv)["expanded"] and not target_item(inv)["label"], allow_new=True)

    def create_edit_fixture(self):
        self.create_time()
        self.report["created_during_this_preparation"] = True
        self.click(PREFIX + "edit_label", within=self.new_row)
        self.wait("label_dialog", lambda s: len(_nodes(_tree(s), PREFIX + "label_input_field")) == 1)
        self.act({"op": "input", "target": {"by": "id", "value": PREFIX + "label_input_field"},
                  "text": self.initial["label"], "clear": True})
        self.wait("label_entered", lambda s: _one(_tree(s), PREFIX + "label_input_field").get("text") == self.initial["label"])
        self.click("android:id/button1")
        state = self.wait_inventory("label_saved", lambda inv: target_item(inv)["label"] == self.initial["label"])
        if not target_item(self.inventory(state))["days"]:
            self.click(PREFIX + "repeat_onoff", within=self.row)
            state = self.wait_inventory("repeat_enabled", lambda inv: bool(target_item(inv)["days"]))
        for day in DAYS:
            if day in target_item(self.inventory(state))["days"]:
                continue
            self.act({"op": "click", "target": {"by": "xpath", "value":
                      f'.//*[@resource-id="{PREFIX}day_button_box" and @content-desc="{day}"]', "within": self.row}})
            state = self.wait_inventory("selected_" + day, lambda inv, value=day: value in target_item(inv)["days"])
        return self.wait_inventory("all_days_initial", self.is_initial)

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
            raise PreparationError("Cannot identify Alarm tab")
        if tabs[0].get("selected") != "true":
            self.act({"op": "click", "target": {"by": "accessibility_id", "value": "Alarm"}})
            state = self.wait("alarm_list", lambda s: bool(_nodes(_tree(s), PREFIX + "alarm_recycler_view")))
        inventory = self.inventory(state)
        self.report["initial_inventory"] = inventory
        guard_initial(self.task_id, inventory)
        item = target_item(inventory)
        if item and (desired == "clean" or self.source == 2001 or not self.is_initial(inventory)):
            if not reset_test_alarm:
                raise PreparationError("Owned fixture requires explicit --reset-test-alarm")
            if not item["expanded"]:
                self.click(PREFIX + "arrow", within=self.row)
                state = self.wait_inventory("owned_expanded", lambda inv: target_item(inv)["expanded"])
            self.inventory(state)
            self.click(PREFIX + "delete", within=self.row)
            state = self.wait_inventory("owned_removed", lambda inv: len(inv) == 2)
            inventory = self.inventory(state)
        if desired != "clean":
            if self.source == 2005:
                if target_item(inventory) is None:
                    state = self.create_edit_fixture()
                if not self.is_initial(self.inventory(state)):
                    raise PreparationError("Prepared target differs from initial contract")
                expanded = desired == "entry"
                if target_item(self.inventory(state))["expanded"] != expanded:
                    self.click(PREFIX + "arrow", within=self.row)
                    state = self.wait_inventory("requested_expansion", lambda inv: target_item(inv)["expanded"] == expanded)
            elif desired == "entry":
                state = self.create_time()
        for clock in BASELINE:
            if self.inventory(state)[clock]["expanded"]:
                self.click(PREFIX + "arrow", within=target_row(clock))
                state = self.wait_inventory("original_collapsed", lambda inv, key=clock: not inv[key]["expanded"])
        self.report["final_inventory"] = self.inventory(state)
        self.report["baseline_inventory"] = self.report["final_inventory"]
        self.report["inventory_scope"] = "complete_non_scrollable_alarm_ui_not_database_identity"
        if desired == "clean":
            if set(self.inventory(state)) != set(BASELINE):
                raise PreparationError("Clean did not restore the two protected originals")
            self.report["final_check"] = "verified_empty_owned_fixture"
        else:
            check = f'clock_{self.task_id}_{"home" if desired == "baseline" else "entry"}'
            self.wait_check(check)
            self.report["final_check"] = check


def main(argv=None, *, instance):
    tid, _, _, _ = instance_contract(instance)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    parser.add_argument("--reset-test-alarm", "--remove-test-alarm", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / f"artifacts/clock-{tid}-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "task_id": tid, "model_calls": 0,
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
        registered = next((row for row in suite["tasks"] if row["id"] == tid), None)
        if registered is None:
            raise PreparationError("Clock instance is absent from the supplied suite")
        task = fixture_task(registered, instance=instance)
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        helper = ClockInstancePreparer(device, suite["checks"], directory, report, instance=instance)
        report["environment"] = device.preflight(task, deadline=helper.deadline)
        helper.run(args.state, args.reset_test_alarm)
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
