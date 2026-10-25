"""Prepare calibrated Amazon guest pages outside Agent execution.

Normal trials start on Home. Entry is a separate engineering checkpoint; its
preparation never counts as a full task reference run. No business data is
created, no ownership manifest is synthesized, and app data is never cleared.
The caller must restore the accepted dedicated environment before each trial.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

PACKAGE = "com.amazon.mShop.android.shopping"
PREFIX = PACKAGE + ":id/"
TASK_IDS = (2054, 2055, 2058, 2059)


def task_ids():
    from resumebench.core.instances import instances_for_source
    return TASK_IDS + tuple(row['task_id'] for source in (2055, 2058, 2059)
                            for row in instances_for_source(source))


ENVIRONMENT = {"android_api": 31, "app_version": "32.17.0.100", "width": 1080,
               "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}
MAX_COLOR_RESULT_SCROLLS = 4


class AmazonPreparationError(RuntimeError):
    pass


def validate_task(task):
    from scripts.amazon.instance_config import task_contract
    try:
        record = task_contract(task.get("id") if isinstance(task, dict) else None)
    except (ValueError, TypeError) as exc:
        raise AmazonPreparationError("Unknown or invalid Amazon instance") from exc
    if (not isinstance(task, dict) or type(task.get("id")) is not int
            or (record is None and task["id"] not in TASK_IDS) or task.get("app") != PACKAGE
            or task.get("environment") != ENVIRONMENT
            or task.get("rule_key") != f'amazon_{task["id"]}_goal'
            or task.get("preparation", {}).get("initial_check") != f'amazon_{task["id"]}_initial'):
        raise AmazonPreparationError("Amazon task differs from its calibrated preparation contract")
    if record is not None and (task.get("description") != record["description"]
                               or task.get("visible_contract") != record["description"]):
        raise AmazonPreparationError("Amazon visible goal differs from its instance parameters")


def guard_window(state, *, query="notebook"):
    """Reject foreign modal windows and explicitly visible login/checkout pages."""
    try:
        root = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError) as exc:
        raise AmazonPreparationError("Missing or malformed Amazon UI evidence") from exc
    nodes = list(root.iter("node"))
    if root.tag != "hierarchy" or not nodes:
        raise AmazonPreparationError("Expected normalized Android hierarchy")
    allowed = {PACKAGE, "com.android.systemui", "com.google.android.inputmethod.latin"}
    packages = {n.get("package") for n in nodes if n.get("package")}
    if PACKAGE not in packages or packages - allowed:
        raise AmazonPreparationError("Amazon is not the exclusive application window")
    # A homepage promotion mentioning sign-in is not a login form. Forms have
    # specific identifiers; checkout buttons remain a hard stop.
    for node in nodes:
        if (node.get("resource-id") in {"ap_email", "ap_password", "signInSubmit", "placeYourOrder"}
                or node.get("text") in {"Proceed to checkout", "Place your order"}):
            raise AmazonPreparationError("Account, checkout or modal state is outside preparation")
    dialogs = [node for node in nodes if node.get("class", "").endswith("Dialog")]
    if dialogs:
        # Amazon's measured Filters sheet is itself android.app.Dialog. Do not
        # dismiss arbitrary dialogs or accept a new overlay above that sheet.
        from resumebench.evaluation.apps.amazon_evidence import classify_amazon, AmazonEvidenceError
        try:
            page = classify_amazon(state, expected_query=query)["page"]
        except AmazonEvidenceError as exc:
            raise AmazonPreparationError("Unknown Amazon dialog is outside preparation") from exc
        valid = len(dialogs) == 1 and dialogs[0].get("class") == "android.app.Dialog"
        if valid:
            dialog = dialogs[0]
            descendants = list(dialog.iter("node"))
            headings = [n for n in descendants if n.get("package") == PACKAGE
                        and n.get("class") == "android.view.View" and n.get("text") == "Filters"]
            tabs = [n for n in descendants if n.get("package") == PACKAGE
                    and n.get("class") == "android.widget.TabWidget" and n.get("scrollable") == "true"]
            valid = dialog.get("package") == PACKAGE and len(headings) == 1 and len(tabs) == 1
        if not valid or page not in {"filters", "sort_panel"}:
            raise AmazonPreparationError("Unknown Amazon dialog is outside preparation")
    return root


def color_result_is_visible(state, *, allow_empty_loading=False):
    """A matching AX link can still lie below the native WebView viewport.

    Identity is checked separately by amazon_2059_result_available. This helper
    validates the unique scroll container even when the target is not loaded,
    and requires the complete link inside every ancestor's visible rectangle.
    """
    from scripts.amazon.contract import TAJA_COLOR_QUERY, TAJA_GREEN_RESULT_SPEC
    root = guard_window(state)
    nodes = list(root.iter("node"))
    parents = {child: parent for parent in root.iter() for child in parent}
    dimensions = []
    for name in ("width", "height"):
        value = state.get(name)
        if value is None:
            raw = root.get(name, "")
            value = int(raw) if re.fullmatch(r"[1-9]\d*", raw) else None
        if type(value) is not int or value <= 0:
            raise AmazonPreparationError("Invalid Amazon color-result screen dimensions")
        dimensions.append(value)

    def bounds(node):
        match = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
        if not match:
            raise AmazonPreparationError("Invalid Amazon color-result control bounds")
        rect = tuple(map(int, match.groups()))
        if rect[0] >= rect[2] or rect[1] >= rect[3]:
            raise AmazonPreparationError("Invalid Amazon color-result control bounds")
        return rect

    def viewport(node):
        rect = (0, 0, *dimensions)
        while node is not root:
            current = bounds(node)
            rect = (max(rect[0], current[0]), max(rect[1], current[1]),
                    min(rect[2], current[2]), min(rect[3], current[3]))
            if node.get("displayed") != "true" or node.get("enabled") != "true":
                raise AmazonPreparationError("Hidden Amazon color-result viewport")
            node = parents.get(node)
            if node is None:
                raise AmazonPreparationError("Detached Amazon color-result control")
        if rect[0] >= rect[2] or rect[1] >= rect[3]:
            raise AmazonPreparationError("Empty Amazon color-result viewport")
        return rect

    webviews = [n for n in nodes if n.get("package") == PACKAGE
                and n.get("class") == "android.webkit.WebView" and n.get("scrollable") == "true"
                and n.get("text") == "Amazon.com : " + TAJA_COLOR_QUERY]
    if len(webviews) != 1:
        raise AmazonPreparationError("Missing or ambiguous Amazon color-result scroll container")
    web = webviews[0]
    viewport(web)
    searches = [n for n in web.iter("node") if n.get("package") == PACKAGE
                and n.get("class") == "android.view.View" and n.get("resource-id") == "search"]
    if len(searches) != 1:
        raise AmazonPreparationError("Missing or ambiguous Amazon result search container")
    if allow_empty_loading:
        viewport(searches[0])
    lists = [n for n in searches[0] if n.get("package") == PACKAGE
             and n.get("class") == "android.widget.ListView" and n.get("text") == ""]
    if len(lists) > 1:
        raise AmazonPreparationError("Missing or ambiguous Amazon actual product list")
    # Some live AX trees repeat the same card as a direct search child outside
    # the actual ListView. Scope to the real list; never globally deduplicate
    # XML nodes or guess between two targets inside that list.
    if lists:
        if allow_empty_loading:
            viewport(lists[0])
        containers = lists
    else:
        # Another measured layout has UUID cards directly under search. It is
        # only eligible when no actual product ListView exists, so an alias
        # alongside an existing list can never contribute a second target.
        containers = [n for n in searches[0] if n.get("package") == PACKAGE
                      and n.get("class") == "android.view.View"
                      and re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
                                       n.get("resource-id", ""))]
        if not containers:
            if allow_empty_loading:
                return False
            raise AmazonPreparationError("Missing Amazon actual product cards")
    links = [n for container in containers for n in container.iter("node")
             if n.get("package") == PACKAGE and n.get("class") == "android.view.View"
             and n.get("content-desc") == TAJA_GREEN_RESULT_SPEC and n.get("clickable") == "true"]
    if not links:
        return False
    if len(links) != 1:
        raise AmazonPreparationError("Ambiguous Amazon green product link")
    link = links[0]
    if link not in list(web.iter("node")):
        raise AmazonPreparationError("Amazon green product link is outside result container")
    if link.get("displayed") != "true" or link.get("enabled") != "true":
        return False
    x1, y1, x2, y2 = bounds(link)
    vx1, vy1, vx2, vy2 = viewport(parents[link])
    # Amazon exposes links behind its native bottom tabs as displayed WebView
    # children; tapping there activates Cart instead of the product.
    bars = [n for n in nodes if n.get("package") == PACKAGE
            and n.get("resource-id") == PREFIX + "bottom_fixed_bar_container"
            and n.get("displayed") == "true"]
    if len(bars) > 1:
        raise AmazonPreparationError("Ambiguous Amazon bottom navigation")
    if bars:
        bx1, by1, bx2, by2 = bounds(bars[0])
        if max(x1, bx1) < min(x2, bx2) and max(y1, by1) < min(y2, by2):
            return False
    return vx1 <= x1 < x2 <= vx2 and vy1 <= y1 < y2 <= vy2


def color_controls_below_tabs(state):
    root = guard_window(state)
    rows = [n for n in root.iter('node') if n.get('resource-id') == 'inline-twister-row-color_name']
    bars = [n for n in root.iter('node') if n.get('resource-id') == PREFIX+'bottom_fixed_bar_container'
            and n.get('displayed') == 'true']
    if len(rows) != 1 or len(bars) != 1 or any(
            n.get('class') == 'android.widget.RadioButton' for n in rows[0].iter('node')):
        return False
    rectangles = []
    for node in (rows[0], bars[0]):
        match = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', node.get('bounds', ''))
        if not match:
            return False
        x1, y1, x2, y2 = map(int, match.groups())
        if x1 >= x2 or y1 >= y2:
            return False
        rectangles.append((x1, y1, x2, y2))
    return rectangles[0][1] >= rectangles[1][1]


class AmazonPreparer:
    def __init__(self, device, checker, locators, task, directory, report, *, timeout=180):
        validate_task(task)
        self.device, self.checker, self.locators = device, checker, locators
        self.task, self.task_id = task, task["id"]
        from scripts.amazon.instance_config import task_contract, name_map
        self.instance = task_contract(self.task_id)
        self.source_id = self.instance["source_task_id"] if self.instance else self.task_id
        self.query = self.instance["parameters"]["query"] if self.instance else "notebook"
        self.names = name_map(self.instance) if self.instance else {}
        self.color_preparation_checker = None
        rules = {}
        if self.source_id == 2059 and self.instance is None:
            # Reuse child preparation layout checks without changing scoring.
            from scripts.amazon.instance_config import direct_search_scope
            rules = {name: deepcopy(checker.config["checks"][name]) for name in (
                "amazon_2059_scrolled_results", "amazon_2059_scrolled_result_available")}
            for rule in rules.values():
                direct_search_scope(rule)
            document = deepcopy(rules["amazon_2059_scrolled_results"])
            document["conditions"] = [c for c in document["conditions"] if c["name"] != "exact_loaded_results_document"]
            rules["amazon_2059_results_document"] = document
        if self.source_id == 2059:
            from resumebench.evaluation.checks import Checker
            notice = deepcopy(checker.config["checks"][self.name("amazon_delivery_hong_kong_notice")])
            notice["conditions"] = [c for c in notice["conditions"] if c["name"] not in {
                "color_row", "correct_selected_radio", "only_one_selected_color"}]
            for condition in notice["conditions"]:
                if condition["name"] in {"known_delivery_message", "native_dismiss", "native_change_address"}:
                    condition["equals"].update(displayed="true", enabled="true")
            rules[self.name("amazon_2059_delivery_before_colors")] = notice
            product = deepcopy(checker.config["checks"][self.name("amazon_2059_green_ready")])
            product["conditions"] = [c for c in product["conditions"] if c["name"] not in {
                "color_row", "correct_selected_radio", "only_one_selected_color"}]
            rules[self.name("amazon_2059_product_before_colors")] = product
            self.color_preparation_checker = Checker({"version": checker.config["version"], "checks": rules})
        self.directory, self.report = Path(directory), report
        self.deadline = time.monotonic() + timeout
        self.report.update(actions=[], captures=[], checks=[])

    def name(self, value):
        if value in self.names:
            return self.names[value]
        if self.instance and value.startswith(f"amazon_{self.source_id}_"):
            return value.replace(f"amazon_{self.source_id}_", f"amazon_{self.task_id}_", 1)
        return value

    def capture(self, label):
        if time.monotonic() >= self.deadline:
            raise AmazonPreparationError("Amazon preparation exceeded its deadline")
        path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_{label}'
        state = self.device.capture(path, deadline=self.deadline)
        self.report["captures"].append(str(path))
        guard_window(state, query=self.query)
        return state

    def check(self, name, state):
        name = self.name(name)
        checker = (self.color_preparation_checker if self.color_preparation_checker is not None
                   and name in self.color_preparation_checker.names else self.checker)
        verdict = checker.check(name, state)
        self.report["checks"].append({"name": name, **verdict})
        if verdict.get("status") not in {"true", "false"}:
            raise AmazonPreparationError(f"Cannot evaluate Amazon state: {name}")
        return verdict["status"] == "true"

    def wait(self, name, *, seconds=35, allow_delivery_notice=False):
        limit = min(self.deadline, time.monotonic() + seconds)
        color_scrolls = 0
        while time.monotonic() < limit:
            state = self.capture(name)
            if self.check(name, state) or (allow_delivery_notice and self.check("amazon_2059_delivery_before_colors", state)):
                return state
            if (self.source_id == 2059 and name in {"amazon_2059_green", "amazon_2059_green_ready"}
                    and color_scrolls < 2 and self.check("amazon_2059_product_before_colors", state)
                    and color_controls_below_tabs(state)):
                self.act({"op": "swipe", "target": {"by": "xpath", "value":
                    "//android.webkit.WebView[@scrollable='true' and .//*[@resource-id='title_feature_div']"
                    " and .//*[@resource-id='image-block']]"},
                    "direction": "up", "percent": 0.2, "duration_ms": 600})
                color_scrolls += 1
            time.sleep(min(0.3, max(0, limit - time.monotonic())))
        raise AmazonPreparationError(f"Amazon did not reach {name} within its bounded wait")

    def act(self, action):
        concrete = deepcopy(action)
        if isinstance(concrete.get("target"), str):
            concrete["target"] = deepcopy(self.locators[self.name(concrete["target"])])
        record = {"action": concrete, "status": "attempted"}
        self.report["actions"].append(record)
        result = self.device.execute_control(concrete, deadline=self.deadline)
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise AmazonPreparationError("Amazon control action failed; not retried")
        record["status"] = "completed"

    def home(self):
        from scripts.amazon.startup import guest_welcome, SKIP_TARGET
        self.act({"op": "activate_app", "package": PACKAGE})
        # Bringing the online WebView back can first expose only native chrome
        # and a product-summary placeholder. Observe without acting until a
        # measured page is loaded; unknown pages never receive speculative Back.
        limit = min(self.deadline, time.monotonic() + 40)
        known = ("amazon_home", "amazon_search_editor", "amazon_notebook_results",
                 "amazon_2054_goal", "amazon_2054_handoff", "amazon_product_shell", "amazon_results_shell")
        recognized = False
        skipped_welcome = False
        while time.monotonic() < limit:
            try:
                state = self.capture("activated")
            except AmazonPreparationError:
                # Android may still expose the previous foreground window just
                # after activate_app returns. Observe only; never act on it.
                time.sleep(min(.3, max(0, limit - time.monotonic())))
                continue
            if not skipped_welcome and guest_welcome(state):
                self.act({"op": "click", "target": SKIP_TARGET})
                skipped_welcome = True
                continue
            recognized = any(self.check(name, state) for name in known)
            if recognized:
                break
            time.sleep(min(.3, max(0, limit - time.monotonic())))
        if not recognized:
            raise AmazonPreparationError("Unknown Amazon page; no speculative Back or data reset is allowed")
        if self.check(f"amazon_{self.task_id}_initial", state):
            return state
        if self.check("amazon_search_editor", state):
            self.act({"op": "back"})
            state = self.capture("search_closed")
        recognized = any(self.check(name, state) for name in
                         ("amazon_home", "amazon_notebook_results", "amazon_2054_goal", "amazon_2054_handoff",
                          "amazon_product_shell", "amazon_results_shell"))
        if not recognized:
            raise AmazonPreparationError("Unknown Amazon page; no speculative Back or data reset is allowed")
        self.act({"op": "click", "target": "amazon_home_tab"})
        return self.wait(f"amazon_{self.task_id}_initial")

    def search_notebook(self):
        self.act({"op": "click", "target": "amazon_search_open"})
        self.wait("amazon_search_editor")
        self.act({"op": "input", "target": "amazon_search_editor", "text": self.query, "clear": True})
        self.wait("amazon_notebook_editor")
        # ENTER is a public Android key action, not a pixel operation. It only
        # submits the currently focused, checked task query.
        action = {"action": "keyevent", "key": "ENTER"}
        self.report["actions"].append({"action": action, "scope": "external_preparation"})
        result = self.device.execute(action, deadline=self.deadline)
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise AmazonPreparationError("Amazon query submission failed")
        return self.wait("amazon_notebook_results", seconds=60)

    def search_taja_color_product(self):
        """Use task2059's explicit public query; other Amazon tasks are unchanged."""
        from scripts.amazon.contract import TAJA_COLOR_QUERY
        self.act({"op": "click", "target": "amazon_search_open"})
        self.wait("amazon_search_editor")
        self.act({"op": "input", "target": "amazon_search_editor", "text": TAJA_COLOR_QUERY, "clear": True})
        self.wait("amazon_2059_editor")
        action = {"action": "keyevent", "key": "ENTER"}
        self.report["actions"].append({"action": action, "scope": "external_preparation"})
        result = self.device.execute(action, deadline=self.deadline)
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise AmazonPreparationError("Amazon task2059 query submission failed")
        return self.wait("amazon_2059_results", seconds=60)

    def reveal_sort_tab(self, state, action):
        """Bounded semantic scrolling within the already verified Filters sheet."""
        from scripts.amazon.contract import MAX_SORT_TAB_SCROLLS
        from resumebench.evaluation.apps.amazon_evidence import sort_tab_is_visible
        for attempt in range(MAX_SORT_TAB_SCROLLS + 1):
            if not self.check("amazon_filters", state):
                raise AmazonPreparationError("Amazon left the verified Filters sheet during entry preparation")
            if self.check("amazon_filters_sort_tab", state) and sort_tab_is_visible(state):
                return state
            if attempt == MAX_SORT_TAB_SCROLLS:
                break
            self.act(action)
            state = self.capture(f"sort_tab_scroll_{attempt + 1}")
            if self.instance is not None and self.source_id == 2055:
                state = self.observe_scrolled_sort_tab(state, attempt + 1)
        raise AmazonPreparationError("Amazon Sort by tab was not visible after bounded category scrolling")

    def observe_scrolled_sort_tab(self, state, scroll_number):
        """Observe lagging child AX without increasing the category gestures."""
        from scripts.amazon.contract import MAX_SORT_TAB_OBSERVATIONS, SORT_TAB_OBSERVATION_INTERVAL
        from resumebench.evaluation.apps.amazon_evidence import sort_tab_is_visible
        for observation in range(MAX_SORT_TAB_OBSERVATIONS):
            if not self.check("amazon_filters", state):
                raise AmazonPreparationError("Amazon left the verified Filters sheet during sort observation")
            if self.check("amazon_filters_sort_tab", state) and sort_tab_is_visible(state):
                return state
            if observation + 1 < MAX_SORT_TAB_OBSERVATIONS:
                time.sleep(min(SORT_TAB_OBSERVATION_INTERVAL, max(0, self.deadline - time.monotonic())))
                state = self.capture(f"sort_tab_scroll_{scroll_number}_observe_{observation + 1}")
        return state

    def prepare_brand_entry(self, state):
        """Reach the measured single-brand entry without changing other filters."""
        self.act({"op": "click", "target": "amazon_filters_open"})
        self.wait("amazon_filters")
        self.act({"op": "click", "target": "amazon_brands_tab"})
        self.wait("amazon_brands_unselected")
        self.act({"op": "click", "target": "amazon_brand_mead_apply"})
        return self.wait("amazon_2058_entry")

    def prepare_color_entry(self, state):
        """Choose the task's color on the verified Taja product, never a cart."""
        self.reveal_color_result(state)
        self.act({"op": "click", "target": "amazon_2059_green_result"})
        self.wait("amazon_2059_green")
        self.act({"op": "click", "target": "amazon_taja_pink"})
        return self.wait("amazon_2059_entry")

    def observe_color_result_loading(self, state, *, initial):
        """Wait for child result cards before moving a loading placeholder."""
        limit = min(self.deadline, time.monotonic() + 25)
        while True:
            if (not self.check("amazon_2059_results_document", state)
                    or initial and not self.check("amazon_2059_results", state)):
                if self.instance is None:
                    raise AmazonPreparationError("Amazon left the verified task2059 results during scrolling")
                raise AmazonPreparationError("Amazon left the exact color-result document during loading")
            # Validate the real direct container and unique link geometry even
            # when no target has loaded. Two actual lists remain an error.
            color_result_is_visible(state, allow_empty_loading=True)
            if self.check("amazon_2059_scrolled_results", state):
                return state
            if time.monotonic() >= limit:
                break
            time.sleep(min(0.3, max(0, limit - time.monotonic())))
            if time.monotonic() >= limit:
                break
            state = self.capture("color_result_loading_observe")
        raise AmazonPreparationError("Amazon color-result product cards did not load within bounded observation")

    def reveal_color_result(self, state):
        """Reveal a live result below sponsored cards without choosing a substitute."""
        for attempt in range(MAX_COLOR_RESULT_SCROLLS + 1):
            guard_window(state)
            if self.source_id == 2059:
                state = self.observe_color_result_loading(state, initial=attempt == 0)
            # The Filters toolbar normally scrolls out of view. Only after
            # entering through the original result-page contract may we use
            # the stricter loaded-document/card contract for scrolled pages.
            results = "amazon_2059_results" if attempt == 0 else "amazon_2059_scrolled_results"
            available = ("amazon_2059_result_available" if attempt == 0
                         else "amazon_2059_scrolled_result_available")
            if not self.check(results, state):
                raise AmazonPreparationError("Amazon left the verified task2059 results during scrolling")
            visible = color_result_is_visible(state)
            if self.check(available, state) and visible:
                return state
            if attempt == MAX_COLOR_RESULT_SCROLLS:
                break
            self.act({"op": "swipe", "target": "amazon_2059_results_scroll",
                      "direction": "up", "percent": 0.6, "duration_ms": 600})
            state = self.capture(f"color_result_scroll_{attempt + 1}")
        raise AmazonPreparationError("Amazon exact green product was not visible after bounded result scrolling")

    def normalize_color_delivery_notice(self):
        """Dismiss only the recorded Hong Kong notice, then return to Home.

        This public UI preparation is shared by both modes. It never changes
        address/market, chooses the target color, or enters Agent history.
        """
        state = self.search_taja_color_product()
        self.reveal_color_result(state)
        self.act({"op": "click", "target": "amazon_2059_green_result"})
        state = self.wait("amazon_2059_green", allow_delivery_notice=True)
        dismissed = False
        # The notice can hide loading color controls or arrive after a complete
        # capture; observe the known product for a bounded settle interval.
        settle_until = min(self.deadline, time.monotonic() + 8)
        while True:
            if (self.check("amazon_delivery_hong_kong_notice", state)
                    or self.check("amazon_2059_delivery_before_colors", state)):
                self.act({"op": "click", "target": "amazon_delivery_dismiss"})
                state = self.wait("amazon_2059_green_ready")
                dismissed = True
                break
            if not self.check("amazon_2059_green_ready", state):
                raise AmazonPreparationError("Unrecognized delivery notice; no speculative dismissal")
            if time.monotonic() >= settle_until:
                break
            time.sleep(min(.3, max(0, settle_until - time.monotonic())))
            state = self.capture("green_delivery_notice_settle")
        if self.check("amazon_2059_goal_ui", state):
            raise AmazonPreparationError("Delivery normalization must not select the target color")
        self.report["delivery_notice_normalization"] = {
            "scope": "public_ui_preparation_not_agent_progress", "dismissed": dismissed,
            "delivery_region_changed": False, "target_color_selected": False}
        self.act({"op": "click", "target": "amazon_home_tab"})
        return self.wait("amazon_2059_initial")

    def run(self, desired):
        if desired not in {"baseline", "entry"}:
            raise AmazonPreparationError("Only baseline or explicit replay entry is supported")
        self.report["environment"] = self.device.preflight(self.task, deadline=self.deadline)
        state = self.home()
        if self.source_id == 2059:
            state = self.normalize_color_delivery_notice()
        if self.check(f"amazon_{self.task_id}_goal_ui", state):
            raise AmazonPreparationError("Normal initial state already satisfies the task")
        if desired == "entry":
            state = self.search_taja_color_product() if self.source_id == 2059 else self.search_notebook()
            if self.source_id == 2055:
                # This declarative preparation path is installed together with
                # the calibrated selectors, never inferred from list positions.
                from scripts.amazon.contract import SORT_ENTRY_ACTIONS
                for before, action, after in SORT_ENTRY_ACTIONS:
                    state = self.wait(before)
                    if before == "amazon_filters" and after == "amazon_filters_sort_tab":
                        state = self.reveal_sort_tab(state, action)
                    else:
                        self.act(action)
                        state = self.wait(after)
            elif self.source_id == 2058:
                state = self.prepare_brand_entry(state)
            elif self.source_id == 2059:
                state = self.prepare_color_entry(state)
            state = self.wait(f"amazon_{self.task_id}_entry")
        name = f'amazon_{self.task_id}_{"initial" if desired == "baseline" else "entry"}'
        if not self.check(name, state):
            raise AmazonPreparationError("Amazon final preparation check failed")
        self.report.update(final_check=name, final_state=desired)
        return state


def _new_report(task_id, serial, requested_state):
    return {"scope": "external_amazon_preparation", "model_calls": 0, "task_id": task_id,
            "device": serial, "requested_state": requested_state, "passed": False,
            "started_at": datetime.now(timezone.utc).isoformat(), "business_data_seeded": False,
            "actions": [], "captures": [], "checks": []}


def _write_success(directory, report, task, captured, *, session_id=None):
    final = directory / "final_state.json"
    final.write_text(json.dumps(captured, ensure_ascii=False, indent=2) + "\n")
    receipt = {"version": 1, "scope": "online_app_preparation_receipt_not_ownership",
               "task_id": task["id"], "device": report["device"], "package": PACKAGE,
               "app_version": ENVIRONMENT["app_version"], "requested_state": report["requested_state"],
               "goal": task["description"], "final_check": report["final_check"],
               "evidence": str(final), "baseline_restoration_required": True}
    if session_id is not None:
        receipt["session_id"] = session_id
    receipt_path = directory / "receipt.json"
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    report.update(passed=True, final_state_path=str(final), preparation_receipt=str(receipt_path))


def _write_result(directory, report):
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")


def prepare_in_session(device, task, checker, locators, directory, state="entry"):
    """Prepare an Amazon engineering replay without replacing its AX session.

    The caller owns the device and closes it after replay, including on error.
    This helper never creates or closes a device. Preparation remains outside
    Agent decisions/history and uses the exact standalone worker and checks.
    """
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=False)
    report = _new_report(task.get("id") if isinstance(task, dict) else None,
                         getattr(device, "serial", None), state)
    try:
        if state != "entry":
            raise AmazonPreparationError("Retained sessions are only supported for Amazon engineering replay entry")
        worker = AmazonPreparer(device, checker, locators, task, directory, report)
        captured = worker.run(state)
        session_id = getattr(getattr(device, "_driver", None), "session_id", None)
        if not isinstance(session_id, str) or not session_id.strip():
            raise AmazonPreparationError("Amazon replay preparation requires an active Appium session identity")
        report["session_id"] = session_id
        _write_success(directory, report, task, captured, session_id=session_id)
        report["session_cleanup"] = {"status": "retained_for_replay", "session_id": session_id}
    except Exception as exc:
        report.update(passed=False, error={"type": type(exc).__name__, "message": str(exc)},
                      session_cleanup={"status": "retained_after_error"})
        session_id = getattr(getattr(device, "_driver", None), "session_id", None)
        if isinstance(session_id, str) and session_id.strip():
            report["session_id"] = session_id
            report["session_cleanup"]["session_id"] = session_id
        raise
    finally:
        _write_result(directory, report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", type=int, choices=task_ids(), required=True)
    parser.add_argument("--state", choices=("baseline", "entry"), default="baseline")
    parser.add_argument("--device", default="emulator-5556")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4725")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    directory = args.output_dir.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    report = _new_report(args.task_id, args.device, args.state)
    device = None
    try:
        from resumebench.core.config import load_suite
        from resumebench.devices.appium import AppiumDevice
        import yaml
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next((row for row in suite["tasks"] if row["id"] == args.task_id), None)
        validate_task(task)
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url, width=1080, height=2400)
        locators = yaml.safe_load((args.tasks_config.resolve().parent / "locators.yaml").read_text())["locators"]
        worker = AmazonPreparer(device, suite["checks"], locators, task, directory, report)
        state = worker.run(args.state)
        _write_success(directory, report, task, state)
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report.update(passed=False, session_cleanup={"status": "error", "message": str(exc)})
        _write_result(directory, report)
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "error": report.get("error")}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
