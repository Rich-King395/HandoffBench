from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import amazon_evidence as evidence

FIXTURES = Path(__file__).parent / "fixtures"
RULE = {"source": evidence.SOURCE, "package": evidence.PACKAGE,
        "query": "notebook", "expected_sort": "price-asc-rank"}


def recorded(name):
    return {"xml": (FIXTURES / (name + ".xml")).read_text(), "activity": [evidence.ACTIVITY]}


def changed(name, callback):
    state = recorded(name)
    root = ET.fromstring(state["xml"])
    callback(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


class Device:
    def __init__(self, states):
        self.states = list(states)
        self.actions = []

    def capture(self, path, deadline=None):
        return deepcopy(self.states.pop(0))

    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        return {"success": True}


class AmazonEvidenceTests(unittest.TestCase):
    def collect(self, names):
        device = Device([recorded(n) if isinstance(n, str) else n for n in names])
        with tempfile.TemporaryDirectory() as directory:
            receipt = evidence.read_amazon_sort(device, Path(directory) / "private")
        return receipt, device

    def test_recorded_fixture_checksums(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        for name, values in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(),
                             values["normalized_sha256"])

    def test_distinguishes_loaded_pages_and_explicit_sort_selection(self):
        cases = {"amazon-home": "home", "amazon-search-edit": "search_editor", "amazon-detail-entry": "results",
                 "amazon-sort-menu": "sort_panel", "amazon-sort-low-selected": "sort_panel",
                 "amazon-mead-detail": "detail", "amazon-alternate-taja": "detail"}
        for name, page in cases.items():
            self.assertEqual(evidence.classify_amazon(recorded(name))["page"], page)
        self.assertEqual(evidence.classify_amazon(recorded("amazon-sort-menu"))["selected_sort"], "relevanceblender")
        self.assertEqual(evidence.classify_amazon(recorded("amazon-sort-low-selected"))["selected_sort"], "price-asc-rank")

    def test_label_presence_without_actual_selection_is_not_proof(self):
        def erase_current(root):
            for node in root.iter("node"):
                if node.get("resource-id") == "sort/price-asc-rank":
                    node.set("content-desc", "Apply Price: Low to High filter to narrow results")
        with self.assertRaisesRegex(evidence.AmazonEvidenceError, "ambiguous"):
            evidence.classify_amazon(changed("amazon-sort-low-selected", erase_current))

    def test_two_current_items_are_rejected(self):
        def also_featured(root):
            for node in root.iter("node"):
                if node.get("resource-id") == "sort/relevanceblender":
                    node.set("content-desc", "Remove Featured filter to expand results, current item")
        with self.assertRaisesRegex(evidence.AmazonEvidenceError, "ambiguous"):
            evidence.classify_amazon(changed("amazon-sort-low-selected", also_featured))

    def test_reader_observes_sort_without_selecting_it_and_restores_query(self):
        receipt, device = self.collect(["amazon-sorted-results", "amazon-filters", "amazon-filter-bottom",
                                        "amazon-sort-low-selected", "amazon-sorted-results"])
        self.assertEqual(receipt["status"], "ok")
        self.assertTrue(receipt["restored"])
        self.assertEqual(device.actions, list(evidence.READ_ACTIONS))
        self.assertEqual(evidence.check_amazon_sort(RULE, {evidence.SOURCE: receipt})["status"], "true")
        self.assertFalse(any("sort/price" in a.get("target", {}).get("value", "") for a in device.actions))

    def test_featured_state_is_definite_failure_not_error(self):
        receipt, _ = self.collect(["amazon-detail-entry", "amazon-sort-menu", "amazon-detail-entry"])
        self.assertEqual(receipt["status"], "ok")
        self.assertEqual(evidence.check_amazon_sort(RULE, {evidence.SOURCE: receipt})["status"], "false")

    def test_home_and_product_detail_are_unmet_goals_without_navigation(self):
        for name in ("amazon-home", "amazon-mead-detail", "amazon-sort-low-selected"):
            receipt, device = self.collect([name])
            self.assertEqual(device.actions, [])
            self.assertEqual(evidence.check_amazon_sort(RULE, {evidence.SOURCE: receipt})["status"], "false")

    def test_reader_must_restore_same_query(self):
        def different(root):
            for node in root.iter("node"):
                if node.get("resource-id") == evidence.PREFIX + "chrome_search_hint_view":
                    node.set("text", "water bottle")
        receipt, _ = self.collect(["amazon-sorted-results", "amazon-sort-low-selected",
                                   changed("amazon-sorted-results", different)])
        self.assertEqual(receipt["status"], "error")
        self.assertFalse(receipt["restored"])

    def test_missing_private_evidence_is_error_even_when_results_are_visible(self):
        self.assertEqual(evidence.check_amazon_sort(RULE, recorded("amazon-sorted-results"))["status"], "error")

    def test_injected_sort_action_invalidates_receipt(self):
        receipt, _ = self.collect(["amazon-sorted-results", "amazon-sort-low-selected", "amazon-sorted-results"])
        receipt["actions"].insert(1, {"action": {"op": "click", "target": {"by": "id", "value": "sort/price-asc-rank"}}, "status": "completed"})
        self.assertEqual(evidence.check_amazon_sort(RULE, {evidence.SOURCE: receipt})["status"], "error")

    def test_missing_or_inconsistent_selection_capture_invalidates_receipt(self):
        receipt, _ = self.collect(["amazon-sorted-results", "amazon-sort-low-selected", "amazon-sorted-results"])
        receipt["captures"][1]["selected_sort"] = "relevanceblender"
        self.assertEqual(evidence.check_amazon_sort(RULE, {evidence.SOURCE: receipt})["status"], "error")

    def test_unknown_or_foreign_window_fails_without_ui_navigation(self):
        state = recorded("amazon-home")
        state["activity"] = ["other.app/other.app.Main"]
        receipt, device = self.collect([state])
        self.assertEqual(receipt["status"], "error")
        self.assertFalse(device.actions)

    def test_recorded_clipped_sort_tab_is_not_visible_despite_displayed_true(self):
        state = recorded("amazon-sort-tab-clipped")
        tabs = [n for n in ET.fromstring(state["xml"]).iter("node")
                if n.get("text") == "Sort by" and n.get("clickable") == "true"]
        self.assertEqual(len(tabs), 1)
        self.assertEqual(tabs[0].get("displayed"), "true")
        self.assertFalse(evidence.classify_amazon(state)["sort_tab_visible"])
        self.assertTrue(evidence.sort_tab_is_visible(recorded("amazon-filter-bottom")))
        def partly_clipped(root):
            for n in root.iter("node"):
                if n.get("text") == "Sort by" and n.get("clickable") == "true":
                    n.set("bounds", "[0,2074][315,2150]")
        self.assertFalse(evidence.sort_tab_is_visible(changed("amazon-filter-bottom", partly_clipped)))

    def test_sort_tab_geometry_rejects_bad_bounds_screen_and_ambiguous_nodes(self):
        for bounds in ("missing", "[315,2000][0,2100]", "[-1,2000][315,2100]", "[0,2100][315,2100]"):
            def mutate(root):
                for n in root.iter("node"):
                    if n.get("text") == "Sort by" and n.get("clickable") == "true":
                        n.set("bounds", bounds)
            with self.subTest(bounds=bounds), self.assertRaises(evidence.AmazonEvidenceError):
                evidence.sort_tab_is_visible(changed("amazon-filter-bottom", mutate))
        for key, value in (("width", 0), ("height", True), ("width", "1080"), ("height", 2000)):
            state = {**recorded("amazon-filter-bottom"), key: value}
            with self.subTest(key=key, value=value), self.assertRaises(evidence.AmazonEvidenceError):
                evidence.sort_tab_is_visible(state)
        def duplicate(root):
            tab = next(n for n in root.iter("node") if n.get("text") == "Sort by" and n.get("clickable") == "true")
            root.append(deepcopy(tab))
        with self.assertRaisesRegex(evidence.AmazonEvidenceError, "ambiguous"):
            evidence.sort_tab_is_visible(changed("amazon-filter-bottom", duplicate))
        def detach(root):
            parents = {c:p for p in root.iter() for c in p}
            tab = next(n for n in root.iter("node") if n.get("text") == "Sort by" and n.get("clickable") == "true")
            parents[tab].remove(tab); root.append(tab)
        with self.assertRaisesRegex(evidence.AmazonEvidenceError, "category_tree"):
            evidence.sort_tab_is_visible(changed("amazon-filter-bottom", detach))

    def test_reader_allows_zero_two_three_or_four_scrolls_without_selecting_sort_options(self):
        for count in (0, 2, 3, 4):
            frames = (["amazon-filter-bottom"] if count == 0 else
                      ["amazon-sort-tab-clipped"] * count + ["amazon-filter-bottom"])
            with self.subTest(scrolls=count):
                receipt, device = self.collect(["amazon-sorted-results", *frames,
                                               "amazon-sort-low-selected", "amazon-sorted-results"])
                self.assertEqual(receipt["status"], "ok")
                self.assertEqual(device.actions, [evidence.OPEN_FILTERS, *([evidence.SCROLL_TABS] * count),
                                                  evidence.OPEN_SORT, evidence.SHOW_RESULTS])
                self.assertEqual(evidence.check_amazon_sort(RULE, {evidence.SOURCE: receipt})["status"], "true")
                self.assertTrue(all(a in evidence.READ_ACTIONS for a in device.actions))
                self.assertFalse(any("sort/" in a.get("target", {}).get("value", "") for a in device.actions))

    def test_reader_stops_at_four_invisible_scrolls_and_rejects_fifth_in_receipt(self):
        receipt, device = self.collect(["amazon-sorted-results", *(["amazon-sort-tab-clipped"] * 5)])
        self.assertEqual(receipt["status"], "error")
        self.assertEqual(device.actions, [evidence.OPEN_FILTERS, *([evidence.SCROLL_TABS] * 4)])
        self.assertNotIn(evidence.OPEN_SORT, device.actions)
        valid, _ = self.collect(["amazon-sorted-results", "amazon-filter-bottom", "amazon-sort-low-selected",
                                 "amazon-sorted-results"])
        valid["actions"][1:1] = [{"action": deepcopy(evidence.SCROLL_TABS), "status": "completed"} for _ in range(5)]
        self.assertEqual(evidence.check_amazon_sort(RULE, {evidence.SOURCE: valid})["status"], "error")


if __name__ == "__main__":
    unittest.main()
