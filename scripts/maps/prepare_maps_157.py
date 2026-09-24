"""Prepare calibrated Maps 157 home/entry outside Agent evaluation.

No model calls, app-data reset, location mutation, or route execution. Back is
allowed only from recognized 157 screens, after rejecting dialogs/navigation.
The helper cannot recover arbitrary Maps pages or prepare the 2007 route.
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

PACKAGE = "com.google.android.apps.maps"
PREFIX = PACKAGE + ":id/"
ACTIVITY = PACKAGE + "/com.google.android.maps.MapsActivity"
NAME = "Golden Gate Bridge"
ADDRESS = "Golden Gate Bridge, San Francisco, CA"
ENVIRONMENT = {"android_api": 31, "app_version": "11.129.0103", "width": 1080, "height": 2400,
               "density": 420, "locale": "en-US", "orientation": "portrait",
               "location": {"latitude": 37.7749, "longitude": -122.4194, "tolerance_m": 100}}
KNOWN_CHECKS = ("maps_home", "maps_entry", "maps_expanded", "maps_gallery", "maps_route")
SUGGESTION_XPATH = ('//android.widget.LinearLayout[@clickable="true" and @package="' + PACKAGE +
                    '" and .//*[@text="' + NAME + '"] and .//*[@text="' + ADDRESS + '"]]')
LEGACY_CONTRACT = {"task_id": 157, "place_name": NAME, "search_query": NAME,
                   "suggestion_address": ADDRESS, "suggestion_xpath": SUGGESTION_XPATH,
                   "exclude_transit_suggestion": False,
                   "environment": ENVIRONMENT,
                   "checks": {kind: "maps_" + kind for kind in ("home", "entry", "expanded", "gallery", "route")}}


class MapsPreparationError(RuntimeError):
    pass


def validate_task(task, contract=None):
    contract = LEGACY_CONTRACT if contract is None else contract
    if (not isinstance(task, dict) or task.get("id") != contract['task_id'] or task.get("app") != PACKAGE
            or task.get("environment") != contract['environment'] or task.get("rule_key") != contract['checks']['route']
            or task.get("preparation", {}).get("initial_check") != contract['checks']['home']):
        raise MapsPreparationError(f"Maps {contract['task_id']} configuration differs from the calibrated helper contract")


def guarded_tree(state):
    """Reject foreign activities, modal/dialog evidence and navigation controls."""
    if not isinstance(state, dict) or state.get("activity") != [ACTIVITY]:
        raise MapsPreparationError("Only the calibrated MapsActivity is supported")
    try:
        tree = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError) as exc:
        raise MapsPreparationError("Maps XML evidence is unavailable") from exc
    nodes = list(tree.iter("node"))
    if tree.tag != "hierarchy" or not nodes or not any(node.get("package") == PACKAGE for node in nodes):
        raise MapsPreparationError("Maps XML does not contain the normalized app hierarchy")
    allowed = {PACKAGE, "com.android.systemui", "com.google.android.inputmethod.latin"}
    if any(node.get("package") not in allowed for node in nodes if node.get("package")):
        raise MapsPreparationError("A foreign window or permission/account dialog is visible")
    app_roots = [node for node in tree if node.get("package") == PACKAGE]
    if len(app_roots) != 1:
        raise MapsPreparationError("Maps has multiple or unrecognized top-level windows")
    modal_ids = {"android:id/alertTitle", "android:id/message", "android:id/button1", "android:id/button2",
                 "android:id/button3", "android:id/parentPanel", "android:id/contentPanel"}
    for node in nodes:
        cls, rid, desc = node.get("class", ""), node.get("resource-id", ""), node.get("content-desc", "")
        if (rid in modal_ids or "Dialog" in cls or "PopupWindow" in cls
                or cls in {"android.widget.ListView", "android.widget.CheckedTextView", "android.widget.RadioButton"}):
            raise MapsPreparationError("Dialog, popup, or option-list state is outside known Maps preparation pages")
        if (desc in {"Exit navigation", "Close navigation", "Navigation settings", "End navigation"}
                or any(token in rid.lower() for token in ("navigation_cancel", "navigation_stop", "exit_navigation"))):
            raise MapsPreparationError("Active navigation is never automatically dismissed")
    return tree


def known_search(tree, contract=None):
    """The measured task search page, not a generic blank route/address editor."""
    contract = LEGACY_CONTRACT if contract is None else contract
    app_nodes = [node for node in tree.iter("node") if node.get("package") == PACKAGE]
    fields = [node for node in app_nodes if node.get("resource-id") == PREFIX + "search_omnibox_edit_text"]
    buttons = [node for node in app_nodes if node.get("resource-id") == PREFIX + "search_omnibox_menu_button"
               and node.get("content-desc") == "Navigate up" and node.get("clickable") == "true"]
    return (len(fields) == 1 and fields[0].get("class") == "android.widget.EditText"
            and fields[0].get("text") in ("", "Search here", contract['search_query']) and len(buttons) == 1
            and not any(node.get("resource-id") == PREFIX + "directions_mode_tabs" for node in app_nodes))


def classify(state, checker, contract=None):
    contract = LEGACY_CONTRACT if contract is None else contract
    tree = guarded_tree(state)
    matches = []
    for name in contract['checks'].values():
        verdict = checker.check(name, state)
        if not isinstance(verdict, dict) or verdict.get("status") not in {"true", "false", "error"}:
            raise MapsPreparationError("Maps page checker returned an invalid verdict")
        if verdict["status"] == "true":
            matches.append(name)
    if known_search(tree, contract):
        matches.append("maps_task_search" if contract['task_id'] == 157 else f"maps_{contract['task_id']}_task_search")
    if len(matches) != 1:
        raise MapsPreparationError("Current Maps page is unknown or ambiguous; no automatic Back is allowed")
    return matches[0]


def exact_suggestion(tree, contract=None):
    contract = LEGACY_CONTRACT if contract is None else contract
    candidates = []
    for node in tree.iter("node"):
        if (node.get("package") != PACKAGE or node.get("class") != "android.widget.LinearLayout"
                or node.get("clickable") != "true" or node.get("enabled") != "true"):
            continue
        texts = [child.get("text") for child in node.iter("node") if child.get("package") == PACKAGE]
        if (contract.get('exclude_transit_suggestion') and any(child.get('content-desc') == 'Transit station'
                                                              for child in node.iter('node'))):
            continue
        if texts.count(contract['place_name']) == 1 and texts.count(contract['suggestion_address']) == 1:
            candidates.append(node)
    if len(candidates) > 1:
        raise MapsPreparationError("Exact place suggestion is ambiguous")
    return len(candidates) == 1


class MapsPreparer:
    def __init__(self, device, checker, directory, report, *, timeout=180, contract=None):
        self.device, self.checker = device, checker
        self.directory, self.report = Path(directory), report
        self.contract = deepcopy(LEGACY_CONTRACT if contract is None else contract)
        self.deadline = time.monotonic() + timeout
        self.report.update(actions=[], captures=[], checks=[])

    def _time(self):
        if time.monotonic() >= self.deadline:
            raise MapsPreparationError("Maps preparation exceeded its deadline")

    def capture(self, label, *, deadline=None):
        self._time()
        path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_{label}'
        self.report["captures"].append(str(path))
        limit = self.deadline if deadline is None else min(self.deadline, deadline)
        state = self.device.capture(path, deadline=limit)
        self._time()
        return state

    def act(self, action):
        self._time()
        record = {"action": deepcopy(action), "status": "attempted"}
        self.report["actions"].append(record)
        outcome = self.device.execute_control(action, deadline=self.deadline)
        self._time()
        if outcome is False or (isinstance(outcome, dict) and outcome.get("success") is False):
            raise MapsPreparationError("Maps preparation action failed; it will not be retried")
        record["status"] = "completed"

    def wait(self, predicate, label, *, seconds=25):
        limit = min(self.deadline, time.monotonic() + seconds)
        while time.monotonic() < limit:
            state = self.capture(label)
            tree = guarded_tree(state)
            if predicate(state, tree):
                return state
            time.sleep(min(0.25, max(0, limit - time.monotonic())))
        raise MapsPreparationError(f"Maps did not reach {label} within its bounded wait")

    def wait_activated(self, *, seconds=25):
        """Wait for two consecutive Maps-owned observations without UI actions.

        Appium may report MapsActivity while page_source still contains the
        previous app. Only window ownership is stabilized here; the existing
        guard and page classifier remain responsible for accepting any page.
        """
        limit = min(self.deadline, time.monotonic() + seconds)
        consecutive = 0
        while time.monotonic() < limit:
            state = self.capture("activated", deadline=limit)
            if time.monotonic() >= limit:
                break
            try:
                tree = ET.fromstring(state["xml"])
            except (KeyError, TypeError, ET.ParseError) as exc:
                raise MapsPreparationError("Activation XML evidence is unavailable") from exc
            if tree.tag != "hierarchy":
                raise MapsPreparationError("Activation XML is not a normalized hierarchy")
            roots = [node.get("package") for node in tree if node.tag == "node"]
            agrees = state.get("activity") == [ACTIVITY] and PACKAGE in roots
            if agrees:
                # Reject overlays/dialogs immediately rather than waiting for
                # them to disappear or trying to dismiss them.
                guarded_tree(state)
                consecutive += 1
            else:
                consecutive = 0
            self.report["checks"].append({
                "name": "activation_window_consistency", "status": "true" if agrees else "false",
                "activity": state.get("activity"), "xml_root_packages": roots,
                "consecutive": consecutive,
            })
            if consecutive >= 2:
                return state
            time.sleep(min(0.25, max(0, limit - time.monotonic())))
        raise MapsPreparationError("Maps activity and XML did not agree within the bounded activation wait")

    def check(self, name, state):
        verdict = self.checker.check(name, state)
        self.report["checks"].append({"name": name, **verdict})
        if verdict.get("status") == "error":
            raise MapsPreparationError(f"Maps check {name} could not be verified")
        return verdict.get("status") == "true"

    def home(self, initial):
        state = initial
        for back_count in range(9):
            kind = classify(state, self.checker, self.contract)
            self.report["checks"].append({"name": "recognized_page", "kind": kind, "status": "true"})
            if kind == self.contract['checks']['home']:
                return state
            if back_count == 8:
                raise MapsPreparationError("Known Maps pages did not return home within eight Back actions")
            self.act({"op": "back"})
            state = self.capture("after_back")
        raise AssertionError("Unreachable Maps preparation state")

    def run(self, desired, task):
        if desired not in {"baseline", "entry"}:
            raise MapsPreparationError("Maps preparation supports baseline or entry only")
        validate_task(task, self.contract)
        # This inherited preflight reads the exact app/display/locale and both
        # available GPS/fused last-location records. It never changes location.
        self.report["environment"] = self.device.preflight(task, deadline=self.deadline)
        self.act({"op": "activate_app", "package": PACKAGE})
        self.home(self.wait_activated())
        self.act({"op": "click", "target": {"by": "id", "value": PREFIX + "mylocation_button"}})
        state = self.wait(lambda s, t: self.check(self.contract['checks']['home'], s), "home_recentered")
        if desired == "entry":
            self.act({"op": "click", "target": {"by": "id", "value": PREFIX + "search_omnibox_text_box"}})
            self.wait(lambda s, t: known_search(t, self.contract), "task_search")
            self.act({"op": "input", "target": {"by": "id", "value": PREFIX + "search_omnibox_edit_text"},
                      "text": self.contract['search_query'], "clear": True})
            self.wait(lambda s, t: known_search(t, self.contract) and exact_suggestion(t, self.contract), "exact_place_suggestion")
            self.act({"op": "click", "target": {"by": "xpath", "value": self.contract['suggestion_xpath']}})
            state = self.wait(lambda s, t: self.check(self.contract['checks']['entry'], s), "task_entry")
        final_check = self.contract['checks']['home' if desired == 'baseline' else 'entry']
        if not self.check(final_check, state):
            raise MapsPreparationError("Final Maps preparation state is not valid")
        self.report["final_check"] = final_check
        self.report["final_state"] = desired
        return state


def main(argv=None, *, instance=None):
    if instance is None:
        contract = deepcopy(LEGACY_CONTRACT)
    else:
        from scripts.maps.instance_config import preparation_contract
        contract = preparation_contract(instance)
    task_id = contract['task_id']
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry"), default="baseline")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / f"artifacts/maps-{task_id}-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": f"external_maps_{task_id}_preparation", "fixture_version": f"maps-{task_id}-v1", "model_calls": 0,
              "requested_state": args.state, "started_at": datetime.now(timezone.utc).isoformat(), "passed": False}
    if instance is not None:
        from resumebench.core.instances import semantic_digest
        report.update(task_id=task_id, source_task_id=157, instance_parameters_sha256=semantic_digest(instance['parameters']))
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next((item for item in suite["tasks"] if item["id"] == task_id), None)
        validate_task(task, contract)
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        MapsPreparer(device, suite["checks"], directory, report, contract=contract).run(args.state, task)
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
