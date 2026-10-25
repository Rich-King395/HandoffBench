"""Prepare the calibrated Clock fixture outside any Agent evaluation.

Preserves the two original disabled alarms. Removing the single known 7:30 AM
test alarm requires --remove-test-alarm; unknown or incomplete lists are refused.
No model, credentials, app-data reset, or coordinate actions are used.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

PACKAGE = "com.google.android.deskclock"
PREFIX = PACKAGE + ":id/"
BASELINE = {"8:30AM": "Mon, Tue, Wed, Thu, Fri", "9:00AM": "Sun, Sat"}
ROW = {"by": "xpath", "value":
       f'//*[@resource-id="{PREFIX}alarm_recycler_view"]/*'
       f'[.//*[@resource-id="{PREFIX}digital_clock" and '
       'translate(@text, "\u200a\u202f ", "")="7:30AM"]]'}


class PreparationError(RuntimeError):
    pass


def _tree(state):
    return ET.fromstring(state["xml"])


def _nodes(root, resource_id):
    return [n for n in root.iter() if n.get("resource-id") == resource_id]


def _one(root, resource_id):
    found = _nodes(root, resource_id)
    if len(found) != 1:
        raise PreparationError(f"Expected exactly one {resource_id}; found {len(found)}")
    return found[0]


def _clock_foreground(state):
    return any(value.startswith(PACKAGE + "/") for value in state.get("activity", []))


def _alarm_list_ready(state):
    """Wait for the Clock RecyclerView to contain the baseline rows."""
    if not _clock_foreground(state):
        return False
    try:
        listing = _one(_tree(state), PREFIX + "alarm_recycler_view")
    except (ET.ParseError, PreparationError):
        return False
    return len(list(listing)) >= 2


def _no_dialog(state):
    root = _tree(state)
    if _nodes(root, "android:id/parentPanel") or _nodes(root, "android:id/timePicker"):
        raise PreparationError("Clock has an open dialog; return manually to its alarm list before preparation")


def _alarm_label(row, expanded):
    """Decode only the measured empty placeholder or the known fixture label."""
    labels = _nodes(row, PREFIX + "edit_label") + _nodes(row, PREFIX + "label")
    if not labels and not expanded:
        return ""
    if len(labels) != 1:
        raise PreparationError("Alarm label evidence is missing or ambiguous")
    node = labels[0]
    expected_id = PREFIX + ("edit_label" if expanded else "label")
    if node.get("resource-id") != expected_id:
        raise PreparationError("Alarm label control does not match its expanded/collapsed state")
    text, description = node.get("text"), node.get("content-desc")
    if expanded and text == "Label" and description == "No label specified":
        return ""
    if text == "Morning commute" and description == "Label Morning commute":
        return text
    raise PreparationError("Alarm has an unknown label or inconsistent label evidence; refusing mutation")


def inspect_alarm_list(state):
    """Prove the whole list is visible and contains only the calibrated fixture."""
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
        raise PreparationError("The full non-scrollable alarm list is required; hidden alarms cannot be verified")
    rows = list(listing)
    if not 2 <= len(rows) <= 3:
        raise PreparationError("Expected the two original alarms and at most one test alarm")
    found = {}
    for row in rows:
        clock = _one(row, PREFIX + "digital_clock")
        alarm_time = re.sub(r"\s+", "", clock.get("text", ""))
        if alarm_time not in {*BASELINE, "7:30AM"} or alarm_time in found:
            raise PreparationError("Unknown or duplicate alarm: refusing to change the list")
        switch = _one(row, PREFIX + "onoff")
        if switch.get("checked") not in {"true", "false"}:
            raise PreparationError("Alarm enabled state is unavailable")
        expanded = bool(_nodes(row, PREFIX + "delete"))
        label = _alarm_label(row, expanded)
        if alarm_time in BASELINE:
            days = _one(row, PREFIX + "days_of_week").get("text")
            if switch.get("checked") != "false" or days != BASELINE[alarm_time] or label:
                raise PreparationError("An original alarm differs from the calibrated disabled baseline; refusing mutation")
        found[alarm_time] = {"enabled": switch.get("checked") == "true", "label": label,
                             "expanded": expanded}
    if not set(BASELINE) <= found.keys():
        raise PreparationError("An original alarm is missing; refusing mutation")
    return found


class ClockPreparer:
    def __init__(self, device, checker, directory, report, timeout=180):
        self.device, self.checker, self.directory, self.report = device, checker, directory, report
        self.deadline = time.monotonic() + timeout
        self.report.update(actions=[], captures=[], checks=[])

    def capture(self, label):
        path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_{label}'
        self.report["captures"].append(str(path))
        return self.device.capture(path, deadline=self.deadline)

    def act(self, action):
        record = {"action": action, "status": "attempted"}
        self.report["actions"].append(record)
        self.device.execute_control(action, deadline=self.deadline)
        record["status"] = "completed"

    def click(self, resource_id, *, within=None):
        target = {"by": "id", "value": resource_id}
        if within:
            target["within"] = within
        self.act({"op": "click", "target": target})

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

    def run(self, desired, remove_test_alarm=False):
        state = self.capture("initial")
        if _clock_foreground(state):
            _no_dialog(state)
        else:
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("alarm_list_ready", _alarm_list_ready)
            _no_dialog(state)
        tabs = [n for n in _tree(state).iter() if n.get("content-desc") == "Alarm"]
        if len(tabs) != 1:
            raise PreparationError("Cannot identify the Alarm tab; dismiss overlays manually")
        if tabs[0].get("selected") != "true":
            self.act({"op": "click", "target": {"by": "accessibility_id", "value": "Alarm"}})
            state = self.wait("alarm_list_ready", _alarm_list_ready)
        inventory = inspect_alarm_list(state)
        self.report["initial_inventory"] = inventory
        guard_initial(2001, inventory)
        if "7:30AM" in inventory:
            if not remove_test_alarm:
                raise PreparationError("The test alarm exists; pass --remove-test-alarm only to remove this known fixture")
            if not inventory["7:30AM"]["expanded"]:
                self.click(PREFIX + "arrow", within=ROW)
                state = self.wait("test_alarm_expanded", lambda s:
                                  inspect_alarm_list(s).get("7:30AM", {}).get("expanded", False))
            inspect_alarm_list(state)
            self.click(PREFIX + "delete", within=ROW)
            state = self.wait_check("clock_2001_home")
        else:
            state = self.wait_check("clock_2001_home")
        self.report["baseline_inventory"] = inspect_alarm_list(state)
        if desired == "baseline":
            self.report["final_check"] = "clock_2001_home"
            return
        self.click(PREFIX + "fab")
        state = self.wait("time_picker", lambda s: bool(_nodes(_tree(s), "android:id/timePicker")))
        if not _nodes(_tree(state), "android:id/input_hour"):
            self.click("android:id/toggle_mode")
            self.wait("time_fields", lambda s: bool(_nodes(_tree(s), "android:id/input_hour")))
        for resource_id, text in (("android:id/input_hour", "7"), ("android:id/input_minute", "30")):
            self.act({"op": "input", "target": {"by": "id", "value": resource_id}, "text": text, "clear": True})
            self.wait("entered_" + resource_id.rsplit("/", 1)[-1], lambda s, rid=resource_id, value=text:
                      len(_nodes(_tree(s), rid)) == 1 and _one(_tree(s), rid).get("text") == value)
        self.click("android:id/am_pm_spinner")
        self.wait("am_option", lambda s: any(n.get("text") == "AM" and
                  n.get("class") == "android.widget.CheckedTextView" for n in _tree(s).iter()))
        self.act({"op": "click", "target": {"by": "xpath", "value":
                  '//android.widget.CheckedTextView[@text="AM"]'}})
        self.wait("time_confirmed", lambda s: any(n.get("text") == "AM" for n in
                  _one(_tree(s), "android:id/am_pm_spinner").iter()) and
                  _one(_tree(s), "android:id/input_hour").get("text") == "7" and
                  _one(_tree(s), "android:id/input_minute").get("text") == "30")
        self.click("android:id/button1")
        state = self.wait_check("clock_2001_entry")
        self.report["final_inventory"] = inspect_alarm_list(state)
        self.report["final_check"] = "clock_2001_entry"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry"), default="baseline")
    parser.add_argument("--remove-test-alarm", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/clock-2001-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "remove_test_alarm_authorized": args.remove_test_alarm, "passed": False}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next(task for task in suite["tasks"] if task["id"] == 2001)
        expected = {"android_api": 31, "app_version": "6.2.1", "width": 1080,
                    "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}
        if task["app"] != PACKAGE or any(task["environment"].get(k) != v for k, v in expected.items()):
            raise PreparationError("Task 2001 no longer matches this calibrated preparer's environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        preparer = ClockPreparer(device, suite["checks"], directory, report)
        report["environment"] = device.preflight(task, deadline=preparer.deadline)
        preparer.run(args.state, args.remove_test_alarm)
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
