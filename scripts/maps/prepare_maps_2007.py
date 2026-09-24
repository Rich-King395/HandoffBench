"""Prepare Maps 2007's exact two-stop route outside Agent evaluation.

Uses the calibrated Maps 157 capture, action, and activation-wait primitives.
Every preparation returns through a recognized home page and rebuilds the two
stops; an old three-stop result is never reused as the next initial state.
No model, coordinates, navigation, data reset, or location writes are used.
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

from scripts.maps import prepare_maps_157 as base

MapsPreparationError = base.MapsPreparationError
PACKAGE, PREFIX, ACTIVITY, ENVIRONMENT = base.PACKAGE, base.PREFIX, base.ACTIVITY, base.ENVIRONMENT
PALACE = "Palace of Fine Arts"
PALACE_QUERY = "Palace of Fine Arts San Francisco"
PALACE_ADDRESS = "Lyon Street, San Francisco, CA"
FERRY = "Ferry Building"
FERRY_QUERY = "Ferry Building San Francisco"
FERRY_ADDRESS = "San Francisco, CA"
PALACE_DIRECTIONS = "Directions to Palace of Fine Arts, 3301 Lyon St"
PALACE_CARDS = ("Palace of Fine Arts, Lyon Street, San Francisco, CA",
                "Palace of Fine Arts, 3301 Lyon St, San Francisco, CA 94123, United States")
MENU_TITLES = ["Options", "Add stop", "Search along route", "Set depart or arrive time",
               "Add route to Home screen", "Share directions", "Share your location", "About these results"]
KNOWN_CHECKS = ("maps_home", "maps_entry", "maps_expanded", "maps_gallery", "maps_route",
                "maps_2007_home", "maps_2007_entry", "maps_2007_handoff", "maps_2007_goal")
SEARCH_QUERIES = {"", "Search here", "Choose start location", "Choose destination",
                  PALACE_QUERY, FERRY_QUERY, "Golden Gate Bridge"}
START_XPATH = ('//android.widget.LinearLayout[@package="' + PACKAGE + '" and @clickable="true"'
               ' and .//android.widget.TextView[@content-desc="Start location, Your location"]]')


def suggestion_xpath(name, address, *, exclude_transit=False):
    # Only helper-owned string constants enter these selectors.
    transit = ' and not(.//*[@content-desc="Transit station"])' if exclude_transit else ""
    return ('//android.widget.LinearLayout[@package="' + PACKAGE + '" and @clickable="true"'
            ' and .//*[@text="' + name + '"] and .//*[@text="' + address + '"]' + transit + ']')


PALACE_SUGGESTION = suggestion_xpath(PALACE, PALACE_ADDRESS)
FERRY_SUGGESTION = suggestion_xpath(FERRY, FERRY_ADDRESS, exclude_transit=True)


def validate_task(task):
    if (not isinstance(task, dict) or task.get("id") != 2007 or task.get("app") != PACKAGE
            or task.get("environment") != ENVIRONMENT
            or task.get("rule_key") != "maps_2007_goal"
            or task.get("preparation", {}).get("initial_check") != "maps_2007_home"):
        raise MapsPreparationError("Maps 2007 configuration differs from the calibrated helper contract")


def app_nodes(tree):
    return [node for node in tree.iter("node") if node.get("package") == PACKAGE]


def exact_suggestion(tree, name, address, *, exclude_transit=False):
    candidates = []
    for node in app_nodes(tree):
        if (node.get("class") != "android.widget.LinearLayout" or node.get("clickable") != "true"
                or node.get("enabled") != "true"):
            continue
        children = app_nodes(node)
        texts = [child.get("text") for child in children]
        if (texts.count(name) == 1 and texts.count(address) == 1
                and not (exclude_transit and any(child.get("content-desc") == "Transit station" for child in children))):
            candidates.append(node)
    if len(candidates) > 1:
        raise MapsPreparationError("Exact place suggestion is ambiguous")
    return len(candidates) == 1


def known_search(tree, query=None):
    nodes = app_nodes(tree)
    fields = [n for n in nodes if n.get("resource-id") == PREFIX + "search_omnibox_edit_text"]
    up = [n for n in nodes if n.get("resource-id") == PREFIX + "search_omnibox_menu_button"
          and n.get("content-desc") == "Navigate up" and n.get("clickable") == "true"]
    return (len(fields) == 1 and fields[0].get("class") == "android.widget.EditText"
            and fields[0].get("text") in (SEARCH_QUERIES if query is None else {query})
            and len(up) == 1 and not any(n.get("resource-id") in {
                PREFIX + "directions_mode_tabs", PREFIX + "edit_waypoints_list"} for n in nodes))


def palace_card(tree):
    nodes = app_nodes(tree)
    return (sum(n.get("class") == "android.widget.Button" and n.get("content-desc") == PALACE_DIRECTIONS
                and n.get("clickable") == "true" for n in nodes) == 1
            and sum(n.get("text") == PALACE and n.get("content-desc") == PALACE for n in nodes) == 1
            and sum(n.get("resource-id") == PREFIX + "search_omnibox_text_box"
                    and n.get("content-desc") in PALACE_CARDS for n in nodes) == 1
            and not any(n.get("resource-id") in {PREFIX + "directions_mode_tabs", PREFIX + "edit_waypoints_list"}
                        for n in nodes))


def known_two_stop_route(tree, *, origin=None):
    """Recognize only the measured Palace route, including its loading variant."""
    nodes = app_nodes(tree)
    starts = [n for n in nodes if n.get("content-desc", "").startswith("Start location, ")]
    ends = [n for n in nodes if n.get("content-desc", "").startswith("Destination, ")]
    allowed = {"Your location", FERRY, "Ferry Building, San Francisco, CA"} if origin is None else {origin}
    if (len(starts) != 1 or len(ends) != 1 or starts[0].get("text") not in allowed
            or starts[0].get("content-desc") != "Start location, " + starts[0].get("text", "")
            or ends[0].get("text") != PALACE or ends[0].get("content-desc") != "Destination, " + PALACE):
        return False
    parents = {child: parent for parent in tree.iter() for child in parent}
    first, last = parents.get(starts[0]), parents.get(ends[0])
    if first is None or last is None or parents.get(first) is not parents.get(last):
        return False
    container = parents.get(first)
    rows = [n for n in container if n.get("class") == "android.widget.LinearLayout" and n.get("clickable") == "true"]
    return (rows == [first, last] and first.get("index") == "0" and last.get("index") == "2"
            and sum(n.get("content-desc", "").startswith("Driving mode:") and n.get("selected") == "true"
                    for n in nodes) == 1
            and sum(n.get("content-desc") == "Overflow menu" and n.get("clickable") == "true" for n in nodes) == 1
            and not any(n.get("resource-id") == PREFIX + "edit_waypoints_list" or n.get("text") == "Done" for n in nodes))


def exact_overflow_tree(state):
    """Allow this menu only after our own click from a verified two-stop route."""
    try:
        tree = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError) as exc:
        raise MapsPreparationError("Overflow XML evidence is unavailable") from exc
    nodes = list(tree.iter("node"))
    lists = [n for n in nodes if n.get("class") == "android.widget.ListView"]
    if not lists:
        return None
    titles = [n.get("text") for n in nodes if n.get("resource-id") == "android:id/title"]
    if (state.get("activity") != [ACTIVITY] or tree.tag != "hierarchy" or len(tree) != 1
            or len(lists) != 1 or len(list(lists[0])) != len(MENU_TITLES) or titles != MENU_TITLES
            or any(n.get("package") != PACKAGE for n in nodes)
            or any(n.get("text") and n.get("resource-id") != "android:id/title" for n in nodes)
            or any(n.get("content-desc") for n in nodes)
            or any("Dialog" in n.get("class", "") for n in nodes)):
        raise MapsPreparationError("The Maps route overflow menu differs from the measured menu")
    # Reuse the general modal/window guard after replacing only the one
    # explicitly validated ListView class in a private copy.
    sanitized = deepcopy(tree)
    next(n for n in sanitized.iter("node") if n.get("class") == "android.widget.ListView").set("class", "android.widget.LinearLayout")
    base.guarded_tree({**state, "xml": ET.tostring(sanitized, encoding="unicode")})
    return tree


def classify(state, checker):
    tree = base.guarded_tree(state)
    matches = []
    for name in KNOWN_CHECKS:
        verdict = checker.check(name, state)
        if verdict.get("status") == "error" and verdict.get("reason") == "unsupported_terminal_view":
            continue
        if verdict.get("status") not in {"true", "false"}:
            raise MapsPreparationError(f"Maps page check {name} is unavailable")
        if verdict["status"] == "true":
            matches.append(name)
    # A measured route may be loading and therefore fail the submitted-home
    # check. Classify it once rather than making that intentional overlap an
    # ambiguity. Extra route rows cannot satisfy the structural guard.
    if known_two_stop_route(tree) and not any(n in matches for n in ("maps_2007_home", "maps_2007_goal")):
        matches.append("maps_2007_two_stop_route")
    if known_search(tree):
        matches.append("maps_2007_task_search")
    if palace_card(tree):
        matches.append("maps_2007_palace_card")
    if len(matches) != 1:
        raise MapsPreparationError("Current Maps page is unknown or ambiguous; no automatic Back is allowed")
    return matches[0]


class Maps2007Preparer(base.MapsPreparer):
    def home(self, initial):
        state = initial
        for back_count in range(9):
            kind = classify(state, self.checker)
            self.report["checks"].append({"name": "recognized_page", "kind": kind, "status": "true"})
            if kind == "maps_home":
                return state
            if back_count == 8:
                raise MapsPreparationError("Known Maps pages did not return home within eight Back actions")
            self.act({"op": "back"})
            state = self.capture("after_back")
        raise AssertionError("Unreachable Maps preparation state")

    def wait_overflow(self):
        limit = min(self.deadline, time.monotonic() + 15)
        while time.monotonic() < limit:
            state = self.capture("route_overflow", deadline=limit)
            tree = exact_overflow_tree(state)
            if tree is not None:
                return state
            # A short stale capture of the exact source page is safe to wait
            # through; other states are not treated as a generic popup.
            base.guarded_tree(state)
            if not self.check("maps_2007_home", state):
                raise MapsPreparationError("Unexpected page while opening route overflow")
            time.sleep(min(0.25, max(0, limit - time.monotonic())))
        raise MapsPreparationError("Maps route overflow did not appear within its bounded wait")

    def run(self, desired, task):
        if desired not in {"baseline", "entry"}:
            raise MapsPreparationError("Maps preparation supports baseline or entry only")
        validate_task(task)
        self.report["environment"] = self.device.preflight(task, deadline=self.deadline)
        self.act({"op": "activate_app", "package": PACKAGE})
        self.home(self.wait_activated())
        self.act({"op": "click", "target": {"by": "id", "value": PREFIX + "mylocation_button"}})
        self.wait(lambda s, t: self.check("maps_home", s), "home_recentered")
        self.act({"op": "click", "target": {"by": "id", "value": PREFIX + "search_omnibox_text_box"}})
        self.wait(lambda s, t: known_search(t), "palace_search")
        self.act({"op": "input", "target": {"by": "id", "value": PREFIX + "search_omnibox_edit_text"},
                  "text": PALACE_QUERY, "clear": True})
        self.wait(lambda s, t: known_search(t, PALACE_QUERY) and exact_suggestion(t, PALACE, PALACE_ADDRESS), "palace_suggestion")
        self.act({"op": "click", "target": {"by": "xpath", "value": PALACE_SUGGESTION}})
        self.wait(lambda s, t: palace_card(t), "palace_card")
        self.act({"op": "click", "target": {"by": "xpath", "value": '//android.widget.Button[@package="' + PACKAGE + '" and @content-desc="' + PALACE_DIRECTIONS + '"]'}})
        self.wait(lambda s, t: known_two_stop_route(t, origin="Your location"), "palace_directions")
        self.act({"op": "click", "target": {"by": "xpath", "value": START_XPATH}})
        self.wait(lambda s, t: known_search(t, "Choose start location"), "origin_search")
        self.act({"op": "input", "target": {"by": "id", "value": PREFIX + "search_omnibox_edit_text"},
                  "text": FERRY_QUERY, "clear": True})
        self.wait(lambda s, t: known_search(t, FERRY_QUERY) and exact_suggestion(t, FERRY, FERRY_ADDRESS, exclude_transit=True), "ferry_suggestion")
        self.act({"op": "click", "target": {"by": "xpath", "value": FERRY_SUGGESTION}})
        state = self.wait(lambda s, t: self.check("maps_2007_home", s), "two_stop_route", seconds=40)
        if desired == "entry":
            self.act({"op": "click", "target": {"by": "accessibility_id", "value": "Overflow menu"}})
            self.wait_overflow()
            self.act({"op": "click", "target": {"by": "xpath", "value": '//*[@package="' + PACKAGE + '" and @resource-id="android:id/title" and @text="Add stop"]'}})
            state = self.wait(lambda s, t: self.check("maps_2007_entry", s), "add_stop_entry")
        name = "maps_2007_home" if desired == "baseline" else "maps_2007_entry"
        if not self.check(name, state):
            raise MapsPreparationError("Final Maps 2007 preparation state is not valid")
        self.report.update(final_check=name, final_state=desired, rebuilt_two_stop_route=True)
        return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry"), default="baseline")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/maps-2007-preparation")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "external_maps_2007_preparation", "fixture_version": "maps-2007-v1", "model_calls": 0,
              "requested_state": args.state, "started_at": datetime.now(timezone.utc).isoformat(), "passed": False}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next((item for item in suite["tasks"] if item["id"] == 2007), None)
        validate_task(task)
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        Maps2007Preparer(device, suite["checks"], directory, report).run(args.state, task)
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
