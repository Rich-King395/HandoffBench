"""Private, reversible UI observation of Amazon's applied search sorting.

This reader runs only in terminal evaluation. It opens the measured filter
panel, reads the explicit ``current item`` accessibility state, and restores
the same query's results. It never selects a sort option or uses product prices
as a proxy for sort order. Dynamic internet results/pixels are not frozen.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET

PACKAGE = "com.amazon.mShop.android.shopping"
PREFIX = PACKAGE + ":id/"
ACTIVITY = PACKAGE + "/com.amazon.mShop.navigation.MainActivity"
SOURCE = "android_amazon_sort"
CALIBRATION = "amazon-32.17.0.100-en-US-notebook-sort-v1"
SORTS = {"relevanceblender": "Featured", "price-asc-rank": "Price: Low to High",
         "price-desc-rank": "Price: High to Low", "review-rank": "Avg. Customer Review",
         "date-desc-rank": "Newest Arrivals", "exact-aware-popularity-rank": "Best Sellers"}
OPEN_FILTERS = {"op": "click", "target": {"by": "xpath", "value": '//*[@resource-id="s-all-filters-announce" and @clickable="true"]'}}
SCROLL_TABS = {"op": "swipe", "target": {"by": "xpath", "value": '//android.widget.TabWidget[@scrollable="true"]'},
               "direction": "up", "percent": 0.85, "duration_ms": 600}
OPEN_SORT = {"op": "click", "target": {"by": "xpath", "value": '//android.view.View[@text="Sort by" and @clickable="true"]'}}
SHOW_RESULTS = {"op": "click", "target": {"by": "xpath", "value": '//android.view.View[@clickable="true" and starts-with(@content-desc,"Show ") and contains(@content-desc," results")]'}}
READ_ACTIONS = (OPEN_FILTERS, SCROLL_TABS, OPEN_SORT, SHOW_RESULTS)
MAX_SORT_TAB_SCROLLS = 4


class AmazonEvidenceError(ValueError):
    pass


def _tree(state):
    if not isinstance(state, dict) or state.get("activity") != [ACTIVITY]:
        raise AmazonEvidenceError("unsupported_amazon_activity")
    try:
        root = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError) as exc:
        raise AmazonEvidenceError("missing_amazon_xml") from exc
    nodes = list(root.iter("node"))
    if root.tag != "hierarchy" or not nodes:
        raise AmazonEvidenceError("normalized_amazon_xml_required")
    allowed = {PACKAGE, "com.android.systemui", "com.google.android.inputmethod.latin"}
    packages = {n.get("package") for n in nodes if n.get("package")}
    if PACKAGE not in packages or packages - allowed:
        raise AmazonEvidenceError("foreign_application_window")
    return root


def _nodes(root, **attrs):
    return [n for n in root.iter("node") if n.get("package") == PACKAGE
            and all(n.get(k) == v for k, v in attrs.items())]


def _single(root, **attrs):
    rows = _nodes(root, **attrs)
    if len(rows) != 1:
        raise AmazonEvidenceError("missing_or_ambiguous_amazon_control")
    return rows[0]


def _bounds(node):
    match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
    if not match:
        raise AmazonEvidenceError("invalid_amazon_control_bounds")
    x1, y1, x2, y2 = map(int, match.groups())
    if x1 >= x2 or y1 >= y2:
        raise AmazonEvidenceError("invalid_amazon_control_bounds")
    return x1, y1, x2, y2


def _sort_tab_visible(root, state):
    """AX displayed=true does not prove a tab is inside its scroll viewport."""
    screen = []
    for key in ("width", "height"):
        if key in state:
            value = state[key]
        else:
            raw = root.get(key, "")
            value = int(raw) if re.fullmatch(r"[1-9]\d*", raw) else None
        if type(value) is not int or value <= 0:
            raise AmazonEvidenceError("invalid_amazon_screen_dimensions")
        screen.append(value)
    width, height = screen
    tabs = _single(root, **{"class": "android.widget.TabWidget", "scrollable": "true"})
    tx1, ty1, tx2, ty2 = _bounds(tabs)
    if not (0 <= tx1 < tx2 <= width and 0 <= ty1 < ty2 <= height):
        raise AmazonEvidenceError("amazon_filter_viewport_outside_screen")
    candidates = _nodes(root, **{"class": "android.view.View", "text": "Sort by", "clickable": "true"})
    if not candidates:
        return False
    if len(candidates) != 1:
        raise AmazonEvidenceError("ambiguous_amazon_sort_tab")
    target = candidates[0]
    if not any(node is target for node in tabs.iter("node")):
        raise AmazonEvidenceError("amazon_sort_tab_outside_category_tree")
    x1, y1, x2, y2 = _bounds(target)
    return (target.get("enabled") == "true" and target.get("displayed") == "true"
            and tabs.get("displayed") == "true"
            and 0 <= x1 < x2 <= width and 0 <= y1 < y2 <= height
            and tx1 <= x1 < x2 <= tx2 and ty1 <= y1 < y2 <= ty2)


def sort_tab_is_visible(state):
    """Shared App-specific visibility check for preparation and private reading."""
    return _sort_tab_visible(_tree(state), state)


def sort_selection(root):
    """Require six measured options and exactly one explicit applied selection."""
    panel = _single(root, **{"resource-id": "sorts", "text": "Sort by"})
    options, selected = {}, []
    for key, label in SORTS.items():
        node = _single(panel, **{"resource-id": "sort/" + key, "clickable": "true"})
        desc = node.get("content-desc")
        if desc == f"Remove {label} filter to expand results, current item":
            current = True
            selected.append(key)
        elif desc == f"Apply {label} filter to narrow results":
            current = False
        else:
            raise AmazonEvidenceError("unknown_amazon_sort_option_state")
        _single(node, **{"text": label, "class": "android.widget.TextView"})
        options[key] = current
    extra = [n for n in panel.iter("node") if n.get("resource-id", "").startswith("sort/")]
    if len(selected) != 1 or len(extra) != len(SORTS):
        raise AmazonEvidenceError("ambiguous_amazon_sort_selection")
    return {"selected_sort": selected[0], "options": options}


def classify_amazon(state, *, expected_query="notebook"):
    root = _tree(state)
    query_rows = _nodes(root, **{"resource-id": PREFIX + "chrome_search_hint_view"})
    query = query_rows[0].get("text") if len(query_rows) == 1 else None
    filters = _nodes(root, **{"class": "android.view.View", "text": "Filters"})
    if filters:
        if len(filters) != 1 or query != expected_query:
            raise AmazonEvidenceError("unsupported_filter_query")
        _single(root, **{"class": "android.widget.TabWidget", "scrollable": "true"})
        if _nodes(root, **{"resource-id": "sorts"}):
            return {"page": "sort_panel", "query": query, **sort_selection(root)}
        return {"page": "filters", "query": query, "sort_tab_visible": _sort_tab_visible(root, state)}
    all_filters = _nodes(root, **{"resource-id": "s-all-filters-announce", "clickable": "true"})
    if all_filters:
        if len(all_filters) != 1 or not query or query == "Search Amazon":
            raise AmazonEvidenceError("ambiguous_results_query")
        web = [n for n in _nodes(root, **{"class": "android.webkit.WebView"})
               if n.get("text", "").startswith("Amazon.com")]
        if len(web) != 1:
            raise AmazonEvidenceError("results_page_not_loaded")
        return {"page": "results", "query": query}
    if _nodes(root, **{"resource-id": PREFIX + "rs_search_src_text", "class": "android.widget.EditText"}):
        return {"page": "search_editor", "query": None}
    if (_nodes(root, **{"resource-id": "title_feature_div"})
            and _nodes(root, **{"resource-id": "image-block"})):
        return {"page": "detail", "query": None}
    if (_nodes(root, **{"class": "android.webkit.WebView", "text": "Amazon.com. Spend less. Smile more."})
            and query == "Search Amazon"):
        return {"page": "home", "query": None}
    raise AmazonEvidenceError("unsupported_or_unloaded_amazon_page")


def _instance_parameters(task_id, source):
    if task_id is None:
        return None
    from scripts.amazon.instance_config import task_contract
    try:
        record = task_contract(task_id)
        if record is None or record["source_task_id"] != source:
            raise ValueError("Wrong Amazon evidence operation")
        return record["parameters"]
    except (ValueError, TypeError) as exc:
        raise AmazonEvidenceError("invalid_amazon_evidence_instance") from exc


def read_amazon_sort(device, directory, *, deadline=None, task_id=None):
    params = _instance_parameters(task_id, 2055)
    query = params["query"] if params else "notebook"
    directory = Path(directory).resolve()
    report = {"schema_version": 1, "source": SOURCE, "package": PACKAGE, "calibration": CALIBRATION,
              "status": "error", "restored": False, "applicable": False, "captures": [], "actions": []}
    if params is not None:
        report["task_id"] = task_id
    limit = time.monotonic() + 120 if deadline is None else deadline

    def capture(label):
        if time.monotonic() >= limit:
            raise AmazonEvidenceError("amazon_sort_read_deadline")
        path = directory / f'{len(report["captures"]):03d}_{label}'
        state = device.capture(path, deadline=limit)
        details = classify_amazon(state, expected_query=query)
        report["captures"].append({"directory": str(path), "xml_sha256": hashlib.sha256(state["xml"].encode()).hexdigest(),
                                   "status": "ok", **details})
        return details

    def act(action):
        if action not in READ_ACTIONS:
            raise AmazonEvidenceError("sort_read_cannot_change_sorting")
        record = {"action": deepcopy(action), "status": "attempted"}
        report["actions"].append(record)
        result = device.execute_control(deepcopy(action), deadline=limit)
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise AmazonEvidenceError("private_sort_navigation_failed")
        record["status"] = "completed"

    def wait(pages, label):
        end = min(limit, time.monotonic() + 25)
        while time.monotonic() < end:
            details = capture(label)
            if details["page"] in pages:
                return details
            time.sleep(min(.3, max(0, end - time.monotonic())))
        raise AmazonEvidenceError("private_sort_navigation_timeout")

    try:
        directory.mkdir(parents=True, exist_ok=False)
        original = capture("original")
        report["original"] = original
        if original["page"] != "results" or original["query"] != query:
            # A known different task page is a definite unmet results goal.
            # No private navigation is performed from such a page.
            report.update(status="ok", restored=True, restored_page=original["page"])
        else:
            act(OPEN_FILTERS)
            details = wait({"filters", "sort_panel"}, "filters")
            if details["page"] != "sort_panel":
                for attempt in range(MAX_SORT_TAB_SCROLLS):
                    if details["sort_tab_visible"]:
                        break
                    act(SCROLL_TABS)
                    details = capture(f"tabs_scrolled_{attempt + 1}")
                    if details["page"] != "filters":
                        raise AmazonEvidenceError("left_amazon_filter_page_during_scroll")
                    if params is not None:
                        # New sort instances preserve the same four gestures,
                        # but allow AX to catch up through observation alone.
                        from scripts.amazon.contract import MAX_SORT_TAB_OBSERVATIONS, SORT_TAB_OBSERVATION_INTERVAL
                        for observation in range(MAX_SORT_TAB_OBSERVATIONS - 1):
                            if details["sort_tab_visible"]:
                                break
                            time.sleep(min(SORT_TAB_OBSERVATION_INTERVAL, max(0, limit - time.monotonic())))
                            details = capture(f"tabs_scrolled_{attempt + 1}_observe_{observation + 1}")
                            if details["page"] != "filters" or details["query"] != query:
                                raise AmazonEvidenceError("left_amazon_filter_page_during_observation")
                if not details["sort_tab_visible"]:
                    raise AmazonEvidenceError("sort_tab_not_available_after_bounded_scroll")
                act(OPEN_SORT)
                details = wait({"sort_panel"}, "selected_sort")
            report["selection"] = details
            act(SHOW_RESULTS)
            restored = wait({"results"}, "restored_results")
            if restored != original:
                raise AmazonEvidenceError("same_amazon_query_not_restored")
            report.update(status="ok", applicable=True, restored=True, restored_page="results")
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    if directory.is_dir() and not (directory / "receipt.json").exists():
        (directory / "receipt.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report


def validate_amazon_sort_rule(rule):
    required = {"source", "package", "query", "expected_sort"}
    if (not isinstance(rule, dict) or required - rule.keys() or rule.keys() - required - {"ui_check", "task_id"}
            or rule.get("source") != SOURCE or rule.get("package") != PACKAGE
            or rule.get("expected_sort") not in SORTS):
        raise AmazonEvidenceError("invalid_amazon_sort_rule")
    params = _instance_parameters(rule.get("task_id"), 2055)
    if ("task_id" in rule and params is None
            or rule.get("query") != (params["query"] if params else "notebook")
            or params and rule.get("expected_sort") != params["expected_sort"]):
        raise AmazonEvidenceError("invalid_amazon_sort_rule_parameters")
    if "ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()):
        raise AmazonEvidenceError("amazon_ui_check_requires_name")


def check_amazon_sort(rule, state):
    validate_amazon_sort_rule(rule)
    result = {"source": SOURCE, "status": "error"}
    snap = state.get(SOURCE) if isinstance(state, dict) else None
    try:
        if (not isinstance(snap, dict) or snap.get("status") != "ok" or snap.get("schema_version") != 1
                or snap.get("source") != SOURCE or snap.get("package") != PACKAGE
                or snap.get("calibration") != CALIBRATION or snap.get("restored") is not True
                or snap.get("task_id") != rule.get("task_id")):
            raise AmazonEvidenceError("missing_or_unrestored_amazon_sort_evidence")
        captures, actions = snap.get("captures"), snap.get("actions")
        if (not isinstance(captures, list) or not captures or not isinstance(actions, list)
                or any(c.get("status") != "ok" or not re.fullmatch(r"[0-9a-f]{64}", c.get("xml_sha256", "")) for c in captures)):
            raise AmazonEvidenceError("invalid_amazon_sort_capture_receipts")
        original = snap["original"]
        if captures[0].get("page") != original["page"] or captures[0].get("query") != original["query"]:
            raise AmazonEvidenceError("original_amazon_page_not_bound")
        if snap.get("applicable") is False:
            if (actions or len(captures) != 1 or original["page"] not in {"home", "detail", "search_editor", "results", "filters", "sort_panel"}
                    or original == {"page": "results", "query": rule["query"]}):
                raise AmazonEvidenceError("unsupported_nonapplicable_amazon_receipt")
            return {**result, "status": "false", "reason": "not_the_requested_results_page"}
        if (snap.get("applicable") is not True or original != {"page": "results", "query": rule["query"]}
                or snap.get("restored_page") != "results" or captures[-1].get("query") != rule["query"]
                or captures[-1].get("page") != "results"):
            raise AmazonEvidenceError("amazon_query_restore_not_proven")
        done = [a.get("action") for a in actions]
        allowed = [[OPEN_FILTERS, SHOW_RESULTS]] + [
            [OPEN_FILTERS, *([SCROLL_TABS] * count), OPEN_SORT, SHOW_RESULTS]
            for count in range(MAX_SORT_TAB_SCROLLS + 1)]
        if (any(a.get("status") != "completed" for a in actions)
                or done not in allowed):
            raise AmazonEvidenceError("amazon_reader_used_undeclared_action")
        selection = snap["selection"]
        key, options = selection["selected_sort"], selection["options"]
        if (selection.get("page") != "sort_panel" or selection.get("query") != rule["query"]
                or key not in SORTS or set(options) != set(SORTS) or any(type(v) is not bool for v in options.values())
                or sum(options.values()) != 1 or not options[key]
                or not any(all(c.get(k) == v for k, v in selection.items()) for c in captures)):
            raise AmazonEvidenceError("amazon_sort_selection_not_proven")
        return {**result, "status": "true" if key == rule["expected_sort"] else "false",
                "observed_sort": key, "expected_sort": rule["expected_sort"], "restored": True}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return {**result, "reason": str(exc)}
