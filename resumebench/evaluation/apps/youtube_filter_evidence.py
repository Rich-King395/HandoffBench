"""Observe applied YouTube search Type via reversible public UI navigation.

Only the declared search-Type template's calibrated query/version is supported. The reader opens the
filter dialog and Type dropdown, reads the real checked choice, then dismisses
the dropdown and Cancels. It never selects a choice or presses Apply.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps.youtube_evidence import PACKAGE, PREFIX, ACTIVITY, QUERY, VERSION, visible_nodes

SOURCE = "android_youtube_search_filter"
CALIBRATION = "youtube-20.10.41-en-US-search-type-v1"
TYPES = ("All", "Videos", "Shorts", "Channels", "Playlists", "Movies")
OPEN_MORE = {"op": "click", "target": {"by": "accessibility_id", "value": "More options"}}
OPEN_FILTERS = {"op": "click", "target": {"by": "xpath", "value": "//*[@package='" + PACKAGE + "' and @resource-id='" + PREFIX + "title' and @text='Search filters']"}}
OPEN_TYPE = {"op": "click", "target": {"by": "id", "value": PREFIX + "spinner_0"}}
CLOSE_TYPE = {"op": "back"}
CANCEL = {"op": "click", "target": {"by": "id", "value": PREFIX + "cancel"}}
READ_ACTIONS = [OPEN_MORE, OPEN_FILTERS, OPEN_TYPE, CLOSE_TYPE, CANCEL]


class YoutubeFilterEvidenceError(ValueError):
    pass


def classify_youtube_filter(state):
    if not isinstance(state, dict) or state.get("activity") != [ACTIVITY]:
        return {"page": "other", "query": None}
    nodes = visible_nodes(state.get("xml"))
    def match(resource=None, **attrs):
        if resource:
            attrs["resource-id"] = PREFIX + resource
        return [n for n in nodes if all(n.get(k) == v for k, v in attrs.items())]
    choices = match("spinner_dropdown_item", clickable="true")
    if choices:
        values = [n.get("text") for n in choices]
        selected = [n.get("text") for n in choices if n.get("checked") == "true"]
        if (len(choices) != len(TYPES) or set(values) != set(TYPES) or len(selected) != 1
                or any(n.get("checkable") != "true" for n in choices)):
            raise YoutubeFilterEvidenceError("ambiguous_youtube_type_selection")
        return {"page": "type_choices", "query": None, "selected_type": selected[0],
                "choices": {n.get("text"): n.get("checked") == "true" for n in choices}}
    if match("apply"):
        root = ET.fromstring(state["xml"])
        rows = [n for n in root.iter("node") if n.get("resource-id") == PREFIX + "spinner_0"]
        if len(rows) != 1:
            raise YoutubeFilterEvidenceError("ambiguous_youtube_type_spinner")
        values = [n.get("text") for n in rows[0].iter("node") if n.get("resource-id") == PREFIX + "spinner_dropdown_item"]
        if len(values) != 1 or values[0] not in TYPES or len(match("cancel")) != 1:
            raise YoutubeFilterEvidenceError("invalid_youtube_filter_dialog")
        return {"page": "filters", "query": None, "type": values[0]}
    if match("title", text="Search filters"):
        return {"page": "more", "query": None}
    query = match("search_query")
    if len(query) == 1 and not match("watch_player") and not match("search_edit_text"):
        return {"page": "results", "query": query[0].get("text")}
    return {"page": "other", "query": None}


def filter_contract(task_id):
    from scripts.youtube.instance_config import task_contract
    if type(task_id) is not int or task_id <= 2061:
        raise YoutubeFilterEvidenceError("unsupported_youtube_filter_instance")
    try:
        source, parameters = task_contract(task_id)
    except ValueError as exc:
        raise YoutubeFilterEvidenceError("invalid_youtube_filter_instance") from exc
    if source != 2060:
        raise YoutubeFilterEvidenceError("invalid_youtube_filter_source")
    return parameters


def read_youtube_filter_snapshot(device, directory, *, deadline=None, task_id=None):
    directory = Path(directory).resolve()
    limit = time.monotonic() + 90 if deadline is None else deadline
    report = {"source": SOURCE, "schema_version": 1, "package": PACKAGE, "app_version": VERSION,
              "calibration": CALIBRATION, "status": "error", "restored": False,
              "applicable": False, "model_calls": 0, "captures": [], "actions": []}
    def capture(label):
        path = directory / f'{len(report["captures"]):03d}-{label}'
        state = device.capture(path, deadline=limit)
        details = classify_youtube_filter(state)
        report["captures"].append({**details, "xml_sha256": hashlib.sha256(state["xml"].encode()).hexdigest(), "directory": str(path)})
        return details
    def wait(page, label):
        end = min(limit, time.monotonic() + 15)
        while time.monotonic() < end:
            data = capture(label)
            if data["page"] == page:
                return data
            time.sleep(min(.25, max(0, end - time.monotonic())))
        raise YoutubeFilterEvidenceError("youtube_filter_navigation_timeout")
    def act(action):
        if action not in READ_ACTIONS:
            raise YoutubeFilterEvidenceError("reader_cannot_change_youtube_filters")
        item = {"action": deepcopy(action), "status": "attempted"}
        report["actions"].append(item)
        result = device.execute_control(deepcopy(action), deadline=limit)
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise YoutubeFilterEvidenceError("youtube_filter_navigation_failed")
        item["status"] = "completed"
    try:
        if task_id is not None:
            filter_contract(task_id)
            report["task_id"] = task_id
        directory.mkdir(parents=True, exist_ok=False)
        original = capture("original")
        report["original"] = original
        if original != {"page": "results", "query": QUERY}:
            report.update(status="ok", restored=True)
        else:
            act(OPEN_MORE); wait("more", "more")
            act(OPEN_FILTERS); dialog = wait("filters", "applied_type")
            act(OPEN_TYPE); selected = wait("type_choices", "checked_choice")
            if dialog["type"] != selected["selected_type"]:
                raise YoutubeFilterEvidenceError("youtube_filter_dialog_and_checked_choice_disagree")
            report["selection"] = selected
            act(CLOSE_TYPE); restored_dialog = wait("filters", "restored_dialog")
            if dialog != restored_dialog:
                raise YoutubeFilterEvidenceError("youtube_filter_selection_changed_during_read")
            act(CANCEL); restored = wait("results", "restored_results")
            if original != restored:
                raise YoutubeFilterEvidenceError("youtube_filter_query_not_restored")
            report.update(status="ok", applicable=True, restored=True)
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    if directory.is_dir() and not (directory / "receipt.json").exists():
        (directory / "receipt.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def validate_youtube_filter_rule(rule):
    required = {"source", "package", "query", "expected_type"}
    if (not isinstance(rule, dict) or required - rule.keys() or rule.keys() - required - {"ui_check", "task_id"}
            or rule.get("source") != SOURCE or rule.get("package") != PACKAGE
            or rule.get("query") != QUERY or rule.get("expected_type") not in TYPES
            or ("ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()))):
        raise YoutubeFilterEvidenceError("invalid_youtube_filter_rule")
    if "task_id" in rule:
        parameters = filter_contract(rule["task_id"])
        if (rule["query"] != parameters["query"] or rule["expected_type"] not in
                {parameters["initial_type"], parameters["target_type"], parameters["takeover_type"]}):
            raise YoutubeFilterEvidenceError("youtube_filter_parameters_differ")


def check_youtube_filter(rule, state):
    validate_youtube_filter_rule(rule)
    snap = state.get(SOURCE) if isinstance(state, dict) else None
    error = {"source": SOURCE, "status": "error"}
    try:
        if (not isinstance(snap, dict) or snap.get("source") != SOURCE or snap.get("status") != "ok"
                or snap.get("schema_version") != 1 or snap.get("package") != PACKAGE or snap.get("app_version") != VERSION
                or snap.get("calibration") != CALIBRATION or snap.get("restored") is not True or snap.get("model_calls") != 0):
            raise YoutubeFilterEvidenceError("missing_or_unrestored_youtube_filter_evidence")
        if "task_id" in rule and (type(snap.get("task_id")) is not int or snap["task_id"] != rule["task_id"]):
            raise YoutubeFilterEvidenceError("youtube_filter_evidence_task_mismatch")
        original, captures, actions = snap["original"], snap["captures"], snap["actions"]
        if (not isinstance(captures, list) or not captures or not isinstance(actions, list)
                or any(not re.fullmatch(r"[0-9a-f]{64}", c.get("xml_sha256", "")) for c in captures)
                or any(captures[0].get(k) != v for k, v in original.items())):
            raise YoutubeFilterEvidenceError("invalid_youtube_filter_capture_receipt")
        if snap.get("applicable") is False:
            if actions or len(captures) != 1 or original == {"page": "results", "query": QUERY}:
                raise YoutubeFilterEvidenceError("invalid_youtube_filter_nonapplicable_receipt")
            return {"source": SOURCE, "status": "false", "reason": "not_requested_youtube_results"}
        if (snap.get("applicable") is not True or original != {"page": "results", "query": QUERY}
                or captures[-1].get("page") != "results" or captures[-1].get("query") != QUERY
                or [a.get("action") for a in actions] != READ_ACTIONS
                or any(a.get("status") != "completed" for a in actions)):
            raise YoutubeFilterEvidenceError("youtube_filter_read_or_restore_not_proven")
        selected = snap["selection"]
        key, choices = selected["selected_type"], selected["choices"]
        if (selected.get("page") != "type_choices" or key not in TYPES or set(choices) != set(TYPES)
                or any(type(v) is not bool for v in choices.values()) or sum(choices.values()) != 1 or not choices[key]
                or not any(all(c.get(k) == v for k, v in selected.items()) for c in captures)):
            raise YoutubeFilterEvidenceError("youtube_checked_filter_not_proven")
        return {"source": SOURCE, "status": "true" if key == rule["expected_type"] else "false",
                "observed_type": key, "expected_type": rule["expected_type"], "restored": True}
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        return {**error, "reason": str(exc)}
