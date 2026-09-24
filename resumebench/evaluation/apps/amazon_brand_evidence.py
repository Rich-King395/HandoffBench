"""Private reversible reading of the applied Amazon notebook brand filter.

Only filter-panel navigation is permitted. The reader never applies/removes a
brand and proves the complete selected set using the panel's selection count.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
import time

from .amazon_evidence import (PACKAGE, ACTIVITY, AmazonEvidenceError, _tree,
                             _nodes, _single, _bounds, classify_amazon,
                             OPEN_FILTERS, SHOW_RESULTS, _instance_parameters)

SOURCE = "android_amazon_brand"
CALIBRATION = "amazon-32.17.0.100-en-US-notebook-brand-v1"
OPEN_BRANDS = {"op": "click", "target": {"by": "xpath", "value":
    '//android.view.View[@clickable="true" and (@text="Brands" or starts-with(@text,"Brands "))]'}}
SCROLL_CATEGORIES = {"op": "swipe", "target": {"by": "xpath", "value":
    '//android.widget.TabWidget[@scrollable="true"]'}, "direction": "down",
    "percent": .85, "duration_ms": 600}
MAX_CATEGORY_SCROLLS = 4
READ_ACTIONS = (OPEN_FILTERS, SCROLL_CATEGORIES, OPEN_BRANDS, SHOW_RESULTS)
KNOWN_BRANDS = {"p_123/232802": "Mead", "p_123/232801": "Five Star"}


def _selected_count(value):
    if value == "Brands":
        return 0
    match = re.fullmatch(r"Brands ([1-9]\d*)", value or "")
    if not match:
        raise AmazonEvidenceError("unknown_brand_selection_count")
    return int(match.group(1))


def brand_selection(root):
    panel = _single(root, **{"resource-id": "brandsRefinements"})
    count = _selected_count(panel.get("text"))
    tabs = _single(root, **{"class": "android.widget.TabWidget", "scrollable": "true"})
    tab = _single(tabs, **{"class": "android.view.View", "text": panel.get("text"),
                           "clickable": "true", "selected": "true"})
    if _selected_count(tab.get("text")) != count:
        raise AmazonEvidenceError("brand_panel_count_mismatch")
    options_root = _single(panel, **{"resource-id": "filter-p_123"})
    options, labels = {}, set()
    for node in options_root.iter("node"):
        key = node.get("resource-id", "")
        if not key.startswith("p_123/"):
            continue
        if (not re.fullmatch(r"p_123/\d+", key) or key in options
                or node.get("package") != PACKAGE or node.get("clickable") != "true"):
            raise AmazonEvidenceError("ambiguous_brand_option")
        desc = node.get("content-desc", "")
        applied = re.fullmatch(r"Remove (.+) filter to expand results, current item", desc)
        available = re.fullmatch(r"Apply (.+) filter to narrow results", desc)
        if not (applied or available):
            raise AmazonEvidenceError("unknown_brand_option_state")
        label = (applied or available).group(1)
        if label in labels:
            raise AmazonEvidenceError("duplicate_brand_label")
        labels.add(label)
        _single(node, **{"class": "android.widget.TextView", "text": label})
        options[key] = {"label": label, "selected": applied is not None}
    for key, label in KNOWN_BRANDS.items():
        if options.get(key, {}).get("label") != label:
            raise AmazonEvidenceError("task_brand_options_not_present")
    selected = sorted(value["label"] for value in options.values() if value["selected"])
    if len(selected) != count:
        raise AmazonEvidenceError("selected_brand_count_not_fully_observed")
    return {"selected_brands": selected, "selection_count": count, "options": options}


def _brand_tab_visible(root, state):
    width, height = (state.get(k) for k in ("width", "height"))
    if width is None and height is None:
        raw = [root.get(k, "") for k in ("width", "height")]
        if all(re.fullmatch(r"[1-9]\d*", x) for x in raw):
            width, height = map(int, raw)
    if any(type(v) is not int or v <= 0 for v in (width, height)):
        raise AmazonEvidenceError("invalid_amazon_screen_dimensions")
    tabs = _single(root, **{"class": "android.widget.TabWidget", "scrollable": "true"})
    tx1, ty1, tx2, ty2 = _bounds(tabs)
    if not (0 <= tx1 < tx2 <= width and 0 <= ty1 < ty2 <= height):
        raise AmazonEvidenceError("amazon_filter_viewport_outside_screen")
    nodes = [n for n in tabs.iter("node") if n.get("package") == PACKAGE
             and n.get("class") == "android.view.View" and n.get("clickable") == "true"
             and re.fullmatch(r"Brands(?: [1-9]\d*)?", n.get("text", ""))]
    if not nodes:
        return False
    if len(nodes) != 1:
        raise AmazonEvidenceError("ambiguous_amazon_brands_tab")
    node = nodes[0]
    x1, y1, x2, y2 = _bounds(node)
    return (node.get("enabled") == "true" and node.get("displayed") == "true"
            and tabs.get("displayed") == "true"
            and tx1 <= x1 < x2 <= tx2 and ty1 <= y1 < y2 <= ty2)


def classify_amazon_brand(state):
    root = _tree(state)
    for node in root.iter("node"):
        if (node.get("resource-id") in {"ap_email", "ap_password", "signInSubmit", "placeYourOrder"}
                or node.get("text") in {"Proceed to checkout", "Place your order"}):
            raise AmazonEvidenceError("unsupported_account_or_checkout_state")
    dialogs = [n for n in root.iter("node") if n.get("class", "").endswith("Dialog")]
    if dialogs and (len(dialogs) != 1 or dialogs[0].get("package") != PACKAGE
                    or dialogs[0].get("class") != "android.app.Dialog"):
        raise AmazonEvidenceError("unknown_amazon_dialog")
    brand_panels = _nodes(root, **{"resource-id": "brandsRefinements"})
    if brand_panels:
        # Reopening applied filters can expose a full Brands 1 dialog while its
        # sticky Filters heading is absent from AX. Recognize the complete
        # measured dialog structure directly; do not infer readiness from that
        # heading or retry an ambiguous brand selection.
        if len(dialogs) != 1:
            raise AmazonEvidenceError("brand_panel_outside_verified_dialog")
        dialog = dialogs[0]
        container = _single(dialog, **{"resource-id": "dropdown-content-s-all-filters"})
        panel = _single(container, **{"resource-id": "brandsRefinements"})
        if len(brand_panels) != 1 or brand_panels[0] is not panel:
            raise AmazonEvidenceError("ambiguous_amazon_brands_panel")
        _single(container, **{"class": "android.widget.TabWidget", "scrollable": "true"})
        query = _single(root, **{"resource-id": PACKAGE + ":id/chrome_search_hint_view"})
        if query.get("text") != "notebook":
            raise AmazonEvidenceError("unsupported_brand_query")
        return {"page": "brands_panel", "query": "notebook", **brand_selection(root)}
    if dialogs:
        dialog = dialogs[0]
        containers = _nodes(dialog, **{"resource-id": "dropdown-content-s-all-filters"})
        if len(containers) == 1:
            container = containers[0]
            children = list(dialog.iter("node"))[1:]
            # Only an empty measured filter container is retryable. Real
            # controls, labels, login forms or incomplete selection evidence
            # are not reclassified as loading.
            empty = not dialog.get("text") and not dialog.get("content-desc") and not any(n.get("text") or n.get("content-desc")
                            or n.get("clickable") == "true" for n in children)
            query = _single(root, **{"resource-id": PACKAGE + ":id/chrome_search_hint_view"})
            if empty and query.get("text") == "notebook":
                return {"page": "filter_loading", "query": "notebook",
                        "reason": "empty_verified_filter_container"}
    original = classify_amazon(state)
    if dialogs and (original["page"] not in {"filters", "sort_panel"}
                    or not _nodes(dialogs[0], **{"class": "android.view.View", "text": "Filters"})):
        raise AmazonEvidenceError("unknown_amazon_dialog")
    if original["page"] in {"filters", "sort_panel"}:
        if _nodes(root, **{"resource-id": "brandsRefinements"}):
            return {"page": "brands_panel", "query": original["query"], **brand_selection(root)}
        return {"page": original["page"], "query": original["query"],
                "brand_tab_visible": _brand_tab_visible(root, state)}
    return original


def read_amazon_brand(device, directory, *, deadline=None, task_id=None):
    params = _instance_parameters(task_id, 2058)
    query = params["query"] if params else "notebook"
    directory = Path(directory).resolve()
    report = {"schema_version": 1, "source": SOURCE, "package": PACKAGE,
              "calibration": CALIBRATION, "status": "error", "restored": False,
              "applicable": False, "captures": [], "actions": []}
    if params is not None:
        report["task_id"] = task_id
    limit = time.monotonic() + 120 if deadline is None else deadline

    def capture(label):
        if time.monotonic() >= limit:
            raise AmazonEvidenceError("amazon_brand_read_deadline")
        path = directory / f'{len(report["captures"]):03d}_{label}'
        state = device.capture(path, deadline=limit)
        record = {"directory": str(path), "status": "error",
                  "xml_sha256": hashlib.sha256(state["xml"].encode()).hexdigest()}
        report["captures"].append(record)
        try:
            details = classify_amazon_brand(state)
        except Exception as exc:
            record["error"] = {"type": type(exc).__name__, "message": str(exc)}
            raise
        record.update(status="loading" if details["page"] == "filter_loading" else "ok", **details)
        return details

    def act(action):
        if action not in READ_ACTIONS:
            raise AmazonEvidenceError("brand_reader_cannot_change_selection")
        record = {"action": deepcopy(action), "status": "attempted"}
        report["actions"].append(record)
        result = device.execute_control(deepcopy(action), deadline=limit)
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise AmazonEvidenceError("private_brand_navigation_failed")
        record["status"] = "completed"

    def wait(pages, label):
        end = min(limit, time.monotonic() + 25)
        while time.monotonic() < end:
            details = capture(label)
            if details["page"] in pages:
                return details
            time.sleep(min(.3, max(0, end - time.monotonic())))
        raise AmazonEvidenceError("private_brand_navigation_timeout")

    try:
        directory.mkdir(parents=True, exist_ok=False)
        original = capture("original")
        report["original"] = original
        if original["page"] == "filter_loading":
            raise AmazonEvidenceError("brand_read_requires_ready_initial_page")
        if original != {"page": "results", "query": query}:
            report.update(status="ok", restored=True, restored_page=original["page"])
        else:
            act(OPEN_FILTERS)
            details = wait({"filters", "sort_panel", "brands_panel"}, "filters")
            if details["page"] != "brands_panel":
                for attempt in range(MAX_CATEGORY_SCROLLS):
                    if details["brand_tab_visible"]:
                        break
                    act(SCROLL_CATEGORIES)
                    details = capture(f"categories_scrolled_{attempt + 1}")
                    if details["page"] not in {"filters", "sort_panel"}:
                        raise AmazonEvidenceError("left_filters_during_brand_navigation")
                if not details["brand_tab_visible"]:
                    raise AmazonEvidenceError("brands_tab_not_available_after_bounded_scroll")
                act(OPEN_BRANDS)
                details = wait({"brands_panel"}, "selected_brands")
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


def validate_amazon_brand_rule(rule):
    required = {"source", "package", "query", "expected_brands"}
    if (not isinstance(rule, dict) or required - rule.keys() or rule.keys() - required - {"ui_check", "task_id"}
            or rule.get("source") != SOURCE or rule.get("package") != PACKAGE
            or rule.get("query") != "notebook"):
        raise AmazonEvidenceError("invalid_amazon_brand_rule")
    params = _instance_parameters(rule.get("task_id"), 2058)
    if ("task_id" in rule and params is None
            or rule.get("query") != (params["query"] if params else "notebook")
            or rule.get("expected_brands") != [params["expected_brand"] if params else "Mead"]):
        raise AmazonEvidenceError("invalid_amazon_brand_rule_parameters")
    if "ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()):
        raise AmazonEvidenceError("amazon_ui_check_requires_name")


def check_amazon_brand(rule, state):
    validate_amazon_brand_rule(rule)
    result = {"source": SOURCE, "status": "error"}
    snap = state.get(SOURCE) if isinstance(state, dict) else None
    try:
        if (not isinstance(snap, dict) or snap.get("status") != "ok" or snap.get("schema_version") != 1
                or snap.get("source") != SOURCE or snap.get("package") != PACKAGE
                or snap.get("calibration") != CALIBRATION or snap.get("restored") is not True
                or snap.get("task_id") != rule.get("task_id")):
            raise AmazonEvidenceError("missing_or_unrestored_amazon_brand_evidence")
        captures, actions = snap.get("captures"), snap.get("actions")
        if (not isinstance(captures, list) or not captures or not isinstance(actions, list)
                or captures[0].get("status") != "ok" or captures[-1].get("status") != "ok"
                or any(c.get("status") not in {"ok", "loading"}
                       or not re.fullmatch(r"[0-9a-f]{64}", c.get("xml_sha256", ""))
                       or c.get("status") == "loading" and (c.get("page") != "filter_loading"
                           or c.get("query") != rule["query"]
                           or c.get("reason") != "empty_verified_filter_container") for c in captures)):
            raise AmazonEvidenceError("invalid_amazon_brand_capture_receipts")
        original = snap["original"]
        if not all(captures[0].get(k) == v for k, v in original.items()):
            raise AmazonEvidenceError("original_amazon_page_not_bound")
        requested = {"page": "results", "query": rule["query"]}
        if snap.get("applicable") is False:
            if (actions or len(captures) != 1 or original["page"] not in
                    {"home", "detail", "search_editor", "results", "filters", "sort_panel", "brands_panel"}
                    or original == requested):
                raise AmazonEvidenceError("unsupported_nonapplicable_amazon_receipt")
            return {**result, "status": "false", "reason": "not_the_requested_results_page"}
        if (snap.get("applicable") is not True or original != requested
                or snap.get("restored_page") != "results"
                or any(captures[-1].get(k) != v for k, v in requested.items())):
            raise AmazonEvidenceError("amazon_query_restore_not_proven")
        allowed = [[OPEN_FILTERS, SHOW_RESULTS]] + [[OPEN_FILTERS,
            *([SCROLL_CATEGORIES] * n), OPEN_BRANDS, SHOW_RESULTS] for n in range(MAX_CATEGORY_SCROLLS + 1)]
        if any(a.get("status") != "completed" for a in actions) or [a.get("action") for a in actions] not in allowed:
            raise AmazonEvidenceError("amazon_reader_used_undeclared_action")
        selection = snap["selection"]
        count, selected, options = selection["selection_count"], selection["selected_brands"], selection["options"]
        if (selection.get("page") != "brands_panel" or selection.get("query") != rule["query"]
                or type(count) is not int or count < 0 or not isinstance(selected, list)
                or not isinstance(options, dict) or len(selected) != count
                or any(not re.fullmatch(r"p_123/\d+", k) or not isinstance(v, dict)
                       or set(v) != {"label", "selected"} or type(v["selected"]) is not bool
                       or not isinstance(v["label"], str) or not v["label"] for k, v in options.items())
                or any(options.get(k, {}).get("label") != v for k, v in KNOWN_BRANDS.items())
                or len({v["label"] for v in options.values()}) != len(options)
                or selected != sorted(v["label"] for v in options.values() if v["selected"])
                or not any(all(c.get(k) == v for k, v in selection.items()) for c in captures)):
            raise AmazonEvidenceError("amazon_brand_selection_not_proven")
        return {**result, "status": "true" if selected == rule["expected_brands"] else "false",
                "observed_brands": selected, "expected_brands": rule["expected_brands"], "restored": True}
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        return {**result, "reason": str(exc)}
