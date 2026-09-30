"""Narrow private UI evidence for Maps distance-unit preferences.

Calibrated on Maps 11.129.0103, API 31, en-US, signed out, 1080x2400.
The caller must enforce that task environment and invoke this only during
preflight/terminal verification, never while the Agent is acting. This is UI
evidence using the measured immediate-save semantics, not a database reader.
Only home, signed-out profile, the measured Settings viewport, and the Distance
units dialog are supported. Navigation returns to the original *page kind*,
not a claim that dynamic map tiles or weather pixels are identical.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.google.android.apps.maps"
PREFIX = PACKAGE + ":id/"
ACTIVITY = PACKAGE + "/com.google.android.maps.MapsActivity"
SOURCE = "maps_preferences"
CALIBRATION = "maps-11.129.0103-distance-units-en-US-v1"
CALIBRATED_ENVIRONMENT = {"android_api": 31, "app_version": "11.129.0103", "width": 1080,
                          "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}
UNITS = {"Automatic": "automatic", "Kilometers": "kilometers", "Miles": "miles"}
PAGES = {"home", "profile", "settings", "units"}

HOME_PROFILE_SELECTOR = {"by": "id", "value": PREFIX + "selected_account_disc"}
PROFILE_SETTINGS_SELECTOR = {
    "by": "xpath", "value": '//*[@package="' + PACKAGE + '" and @resource-id="' + PREFIX +
    'og_card" and @clickable="true" and .//*[@resource-id="' + PREFIX + 'og_text_card_title" and @text="Settings"]]'}
SETTINGS_UNITS_SELECTOR = {
    "by": "xpath", "value": '//android.widget.LinearLayout[@package="' + PACKAGE +
    '" and @clickable="true" and .//*[@resource-id="android:id/title" and @text="Distance units"]]'}
PROFILE_TITLES = ["Your profile", "Location sharing", "Offline maps", "Settings", "Help & feedback"]
SETTINGS_TITLES = ["Offline maps settings", "Wi\u2011Fi\u00a0only", "Video settings", "Google location settings",
                   "Accessibility settings", "Location accuracy tips", "Notifications", "Distance units",
                   "Save recent searches on this device", "Start maps in satellite view", "Show scale on map",
                   "Navigation settings", "Shake to send feedback", "About, terms & privacy"]
READ_ONLY_ACTIONS = [{"op": "click", "target": selector} for selector in (
    HOME_PROFILE_SELECTOR, PROFILE_SETTINGS_SELECTOR, SETTINGS_UNITS_SELECTOR)] + [{"op": "back"}]


class MapsPreferencesError(ValueError):
    pass


def _tree(state):
    if not isinstance(state, dict) or state.get("activity") != [ACTIVITY]:
        raise MapsPreferencesError("unsupported_maps_activity")
    try:
        tree = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError) as exc:
        raise MapsPreferencesError("missing_or_malformed_maps_xml") from exc
    nodes = list(tree.iter("node"))
    if tree.tag != "hierarchy" or not nodes:
        raise MapsPreferencesError("normalized_maps_hierarchy_required")
    if any(n.get("package") != PACKAGE for n in nodes):
        raise MapsPreferencesError("foreign_or_unbound_window")
    if len([n for n in tree if n.get("package") == PACKAGE]) != 1:
        raise MapsPreferencesError("ambiguous_maps_windows")
    if any("Dialog" in n.get("class", "") or "PopupWindow" in n.get("class", "")
           or n.get("content-desc") in {"Exit navigation", "End navigation", "Navigation settings"}
           for n in nodes):
        raise MapsPreferencesError("unsupported_overlay_or_navigation")
    return tree


def _nodes(tree, **attrs):
    return [n for n in tree.iter("node") if n.get("package") == PACKAGE
            and all(n.get(key) == value for key, value in attrs.items())]


def _one(tree, **attrs):
    found = _nodes(tree, **attrs)
    if len(found) != 1:
        raise MapsPreferencesError("missing_or_ambiguous_control: " + repr(attrs))
    return found[0]


def _has_one(tree, **attrs):
    return len(_nodes(tree, **attrs)) == 1


def _unit_details(tree):
    _one(tree, **{"resource-id": PREFIX + "alertTitle", "text": "Distance units"})
    panel = _one(tree, **{"resource-id": PREFIX + "parentPanel"})
    listing = _one(panel, **{"resource-id": PREFIX + "select_dialog_listview", "class": "android.widget.ListView",
                            "scrollable": "false"})
    options = list(listing)
    if len(options) != 3 or [n.get("text") for n in options] != list(UNITS):
        raise MapsPreferencesError("distance_unit_options_missing_duplicate_or_unknown")
    checked = {}
    for node in options:
        if (node.get("package") != PACKAGE or node.get("class") != "android.widget.CheckedTextView"
                or node.get("resource-id") != "android:id/text1" or node.get("checkable") != "true"
                or node.get("clickable") != "true" or node.get("enabled") != "true"
                or node.get("checked") not in {"true", "false"}):
            raise MapsPreferencesError("distance_unit_option_state_unavailable")
        checked[UNITS[node.get("text")]] = node.get("checked") == "true"
    if sum(checked.values()) != 1:
        raise MapsPreferencesError("distance_unit_selection_ambiguous")
    cancel = _one(panel, **{"resource-id": "android:id/button2", "text": "Cancel", "clickable": "true"})
    if len(_nodes(tree, **{"class": "android.widget.CheckedTextView"})) != 3:
        raise MapsPreferencesError("extra_distance_unit_option")
    if set(_nodes(tree, clickable="true")) != {*options, cancel}:
        raise MapsPreferencesError("unexpected_distance_units_dialog_control")
    selected = next(key for key, value in checked.items() if value)
    return {"selected": selected, "checked": checked}


def _settings_details(tree):
    _one(tree, **{"content-desc": "Settings page"})
    _one(tree, **{"resource-id": PREFIX + "title", "text": "Settings"})
    _one(tree, **{"resource-id": PREFIX + "nav_button", "content-desc": "Navigate up", "clickable": "true"})
    listing = _one(tree, **{"resource-id": PREFIX + "recycler_view", "class": "android.support.v7.widget.RecyclerView"})
    titles = _nodes(listing, **{"resource-id": "android:id/title"})
    if ([n.get("text") for n in titles] != SETTINGS_TITLES
            or _nodes(tree, **{"resource-id": "android:id/title"}) != titles):
        raise MapsPreferencesError("unsupported_settings_viewport")
    rows = [n for n in listing.iter("node") if n.get("package") == PACKAGE
            and n.get("class") == "android.widget.LinearLayout" and n.get("clickable") == "true"
            and _nodes(n, **{"resource-id": "android:id/title", "text": "Distance units"})]
    if len(rows) != 1:
        raise MapsPreferencesError("distance_units_row_missing_or_ambiguous")
    summary = _one(rows[0], **{"resource-id": "android:id/summary"}).get("text")
    if summary not in UNITS:
        raise MapsPreferencesError("distance_units_summary_unknown")
    # Compare visible settings values before/after private read navigation.
    fingerprint = [(n.get("resource-id"), n.get("text"), n.get("checked")) for n in listing.iter("node")
                   if n.get("resource-id") in {"android:id/title", "android:id/summary", PREFIX + "switchWidget"}]
    return {"distance_units": UNITS[summary],
            "fingerprint": hashlib.sha256(json.dumps(fingerprint, ensure_ascii=False).encode()).hexdigest()}


def classify_maps_page(state):
    """Return page and normalized unit, or raise on unsupported/ambiguous UI."""
    tree = _tree(state)
    matches = []
    units = None
    if _nodes(tree, **{"resource-id": PREFIX + "alertTitle"}):
        units = _unit_details(tree)["selected"]
        matches.append("units")
    if _nodes(tree, **{"content-desc": "Settings page"}):
        units = _settings_details(tree)["distance_units"]
        matches.append("settings")
    if _nodes(tree, **{"resource-id": PREFIX + "og_header_close_button"}):
        _one(tree, **{"resource-id": PREFIX + "og_header_close_button", "content-desc": "Close", "clickable": "true"})
        _one(tree, **{"resource-id": PREFIX + "sign_in_button", "text": "Sign In", "clickable": "true"})
        if [n.get("text") for n in _nodes(tree, **{"resource-id": PREFIX + "og_text_card_title"})] != PROFILE_TITLES:
            raise MapsPreferencesError("unsupported_signed_out_profile")
        settings = [n for n in _nodes(tree, **{"resource-id": PREFIX + "og_card", "clickable": "true"})
                    if _nodes(n, **{"resource-id": PREFIX + "og_text_card_title", "text": "Settings"})]
        if len(settings) != 1:
            raise MapsPreferencesError("profile_settings_card_ambiguous")
        matches.append("profile")
    # Maps 11.129.0103 uses the same homepage button for an off-center map
    # (5554 calibration) and an already-centered map (5556 calibration).
    # The accessible label changes without changing the page or saved units.
    location_buttons = _nodes(tree, **{"resource-id": PREFIX + "mylocation_button"})
    # The same pinned Maps build also shows this recorded Explore suggestion.
    # Keep the measured labels and all home/window guards: arbitrary nonempty
    # text could instead be a place query on a search-result or detail page.
    search_boxes = _nodes(tree, **{"resource-id": PREFIX + "search_omnibox_text_box"})
    if (len(search_boxes) == 1 and search_boxes[0].get("content-desc") in {
                "Search here", "Try gas stations, ATMs"}
            and _has_one(tree, **{"resource-id": PREFIX + "selected_account_disc", "content-desc": "Sign in", "clickable": "true"})
            and _has_one(tree, **{"resource-id": PREFIX + "explore_tab_strip_button", "selected": "true"})
            and len(location_buttons) == 1 and location_buttons[0].get("content-desc") in {
                "Re-center map to your location", "Enter compass mode"}):
        matches.append("home")
    if len(matches) != 1:
        raise MapsPreferencesError("unsupported_or_ambiguous_maps_page")
    page = matches[0]
    if page != "units" and any(n.get("resource-id") in {
            PREFIX + "parentPanel", "android:id/parentPanel", "android:id/button1", "android:id/button2"}
            or n.get("class") in {"android.widget.ListView", "android.widget.CheckedTextView"}
            for n in tree.iter("node")):
        raise MapsPreferencesError("unsupported_maps_modal")
    if any(_nodes(tree, **{"resource-id": PREFIX + suffix}) for suffix in ("directions_mode_tabs", "edit_waypoints_list")):
        raise MapsPreferencesError("route_ui_is_not_supported_for_private_preferences_read")
    return {"page": page, "distance_units": units if page in {"settings", "units"} else None}


class _Reader:
    def __init__(self, device, directory, deadline, report):
        self.device, self.directory, self.deadline, self.report = device, directory, deadline, report

    def remaining(self):
        if time.monotonic() >= self.deadline:
            raise MapsPreferencesError("maps_preferences_deadline_exceeded")

    def capture(self, label, deadline=None):
        self.remaining()
        path = self.directory / f'{len(self.report["captures"]):03d}_{label}'
        record = {"label": label, "directory": str(path), "status": "attempted"}
        self.report["captures"].append(record)
        state = self.device.capture(path, deadline=min(self.deadline, deadline or self.deadline))
        self.remaining()
        details = classify_maps_page(state)
        record.update(status="ok", xml_sha256=hashlib.sha256(state["xml"].encode()).hexdigest(), **details)
        return state, details

    def go(self, action, source, destination):
        if action not in READ_ONLY_ACTIONS:
            raise MapsPreferencesError("action_outside_read_only_preferences_whitelist")
        self.remaining()
        record = {"action": deepcopy(action), "from": source, "to": destination, "status": "attempted"}
        self.report["actions"].append(record)
        result = self.device.execute_control(deepcopy(action), deadline=self.deadline)
        self.remaining()
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise MapsPreferencesError("private_navigation_action_failed")
        record["status"] = "completed"
        limit = min(self.deadline, time.monotonic() + 12)
        while time.monotonic() < limit:
            state, details = self.capture("to_" + destination, deadline=limit)
            if details["page"] == destination:
                return state, details
            if details["page"] != source:
                raise MapsPreferencesError("unexpected_page_during_private_navigation")
            time.sleep(min(0.2, max(0, limit - time.monotonic())))
        raise MapsPreferencesError("private_navigation_transition_timeout")


def read_maps_preferences(device, directory, *, deadline=None):
    """Collect private unit evidence, returning error if original page is not restored.

    The device must already have passed the calibrated task preflight. It is
    never activated, scrolled, or given a unit-option/other-setting action.
    On an unknown state the reader stops instead of guessing a corrective Back.
    All capture and action evidence stays under the supplied private directory.
    """
    directory = Path(directory).resolve()
    report = {"schema_version": 1, "source": SOURCE, "package": PACKAGE, "calibration": CALIBRATION,
              "status": "error", "distance_units": None, "original_page": None,
              "restored_page": None, "restored": False, "captures": [], "actions": [], "evidence": {}}
    try:
        directory.mkdir(parents=True, exist_ok=False)
        limit = time.monotonic() + 120 if deadline is None else deadline
        reader = _Reader(device, directory, limit, report)
        state, details = reader.capture("original")
        original = report["original_page"] = details["page"]
        if original != "units":
            if details["page"] == "home":
                state, details = reader.go({"op": "click", "target": HOME_PROFILE_SELECTOR}, "home", "profile")
            if details["page"] == "profile":
                state, details = reader.go({"op": "click", "target": PROFILE_SETTINGS_SELECTOR}, "profile", "settings")
            report["evidence"]["settings_before"] = _settings_details(_tree(state))
            state, details = reader.go({"op": "click", "target": SETTINGS_UNITS_SELECTOR}, "settings", "units")
        unit_evidence = _unit_details(_tree(state))
        report["evidence"]["units_dialog"] = unit_evidence
        report["distance_units"] = unit_evidence["selected"]
        if original != "units":
            state, details = reader.go({"op": "back"}, "units", "settings")
            after = _settings_details(_tree(state))
            report["evidence"]["settings_after"] = after
            before = report["evidence"]["settings_before"]
            if before != after or after["distance_units"] != unit_evidence["selected"]:
                raise MapsPreferencesError("settings_summary_or_visible_preferences_changed_during_read")
            if original in {"home", "profile"}:
                state, details = reader.go({"op": "back"}, "settings", "home")
            if original == "profile":
                state, details = reader.go({"op": "click", "target": HOME_PROFILE_SELECTOR}, "home", "profile")
        report["restored_page"] = details["page"]
        report["restored"] = original == details["page"]
        if not report["restored"]:
            raise MapsPreferencesError("original_maps_page_not_restored")
        report["status"] = "ok"
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    # Never overwrite a receipt from an earlier read if the caller reused its
    # directory. The caller still receives the current failure in memory.
    if directory.is_dir() and not (directory / "receipt.json").exists():
        try:
            (directory / "receipt.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            report.update(status="error", error={"type": type(exc).__name__, "message": str(exc)})
    return report


def validate_maps_preferences_rule(rule):
    required = {"source", "package", "expected_units"}
    if (not isinstance(rule, dict) or set(rule) - (required | {"ui_check"}) or required - set(rule)
            or rule.get("source") != SOURCE or rule.get("package") != PACKAGE
            or rule.get("expected_units") not in UNITS.values()):
        raise MapsPreferencesError("invalid_maps_preferences_rule")
    if "ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()):
        raise MapsPreferencesError("ui_check_must_be_a_nonempty_name")


def _expected_route(original):
    home = ("home", "profile", {"op": "click", "target": HOME_PROFILE_SELECTOR})
    settings = ("profile", "settings", {"op": "click", "target": PROFILE_SETTINGS_SELECTOR})
    units = ("settings", "units", {"op": "click", "target": SETTINGS_UNITS_SELECTOR})
    back_settings = ("units", "settings", {"op": "back"})
    back_home = ("settings", "home", {"op": "back"})
    return {"home": [home, settings, units, back_settings, back_home],
            "profile": [settings, units, back_settings, back_home, home],
            "settings": [units, back_settings], "units": []}[original]


def check_maps_preferences(rule, state):
    """Pure source check. Checker may separately combine the optional UI rule.

    A compatibility provider_status field added by a caller still describes
    this private UI collection; it must not be presented as database evidence.
    """
    validate_maps_preferences_rule(rule)
    result = {"source": SOURCE, "status": "error", "conditions": []}
    snapshot = state.get(SOURCE) if isinstance(state, dict) else None
    if not isinstance(snapshot, dict) or snapshot.get("status") != "ok":
        return {**result, "reason": "maps_preferences_evidence_unavailable"}
    try:
        if (snapshot.get("schema_version") != 1 or snapshot.get("source") != SOURCE
                or snapshot.get("package") != PACKAGE or snapshot.get("calibration") != CALIBRATION
                or snapshot.get("original_page") not in PAGES or snapshot.get("restored") is not True
                or snapshot.get("restored_page") != snapshot["original_page"]):
            raise MapsPreferencesError("invalid_or_unrestored_preferences_evidence")
        value = snapshot.get("distance_units")
        evidence = snapshot.get("evidence", {})
        units = evidence["units_dialog"]
        checked = units["checked"]
        if (value not in UNITS.values() or units["selected"] != value or set(checked) != set(UNITS.values())
                or any(type(v) is not bool for v in checked.values()) or sum(checked.values()) != 1
                or not checked[value]):
            raise MapsPreferencesError("incomplete_or_ambiguous_unit_selection_evidence")
        captures, actions = snapshot.get("captures"), snapshot.get("actions")
        if not isinstance(captures, list) or not captures or not isinstance(actions, list):
            raise MapsPreferencesError("missing_private_capture_or_action_receipts")
        if (captures[0].get("page") != snapshot["original_page"] or captures[-1].get("page") != snapshot["restored_page"]
                or any(c.get("status") != "ok" or c.get("page") not in PAGES
                       or not isinstance(c.get("xml_sha256"), str) or len(c["xml_sha256"]) != 64
                       or not isinstance(c.get("directory"), str) or not c["directory"] for c in captures)
                or any(a.get("status") != "completed" or a.get("action") not in READ_ONLY_ACTIONS for a in actions)):
            raise MapsPreferencesError("invalid_private_navigation_receipts")
        route = _expected_route(snapshot["original_page"])
        if actions != [{"from": source, "to": target, "action": action, "status": "completed"}
                       for source, target, action in route]:
            raise MapsPreferencesError("private_navigation_route_not_proven")
        observed_pages = []
        for capture in captures:
            if not observed_pages or capture["page"] != observed_pages[-1]:
                observed_pages.append(capture["page"])
            expected_value = value if capture["page"] in {"settings", "units"} else None
            if capture.get("distance_units") != expected_value:
                raise MapsPreferencesError("private_unit_observations_disagree")
        if observed_pages != [snapshot["original_page"]] + [target for _, target, _ in route]:
            raise MapsPreferencesError("private_page_sequence_not_proven")
        if snapshot["original_page"] == "units":
            if actions:
                raise MapsPreferencesError("dialog_origin_requires_no_navigation")
        else:
            before, after = evidence["settings_before"], evidence["settings_after"]
            if (before != after or before.get("distance_units") != value
                    or not isinstance(before.get("fingerprint"), str) or len(before["fingerprint"]) != 64):
                raise MapsPreferencesError("settings_summary_or_read_preservation_not_proven")
        passed = value == rule["expected_units"]
        result.update(status="true" if passed else "false", conditions=[
            {"name": "distance_units", "status": "true" if passed else "false", "observed": value,
             "expected": rule["expected_units"]},
            {"name": "original_page_restored", "status": "true", "page": snapshot["restored_page"]}])
        return result
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return {**result, "reason": str(exc)}
