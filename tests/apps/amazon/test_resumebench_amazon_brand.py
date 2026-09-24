from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import itertools
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import amazon_brand_evidence as evidence
from tests.apps.amazon.test_resumebench_amazon_evidence import Device, recorded, changed

RULE = {"source": evidence.SOURCE, "package": evidence.PACKAGE,
        "query": "notebook", "expected_brands": ["Mead"]}


class AmazonBrandEvidenceTests(unittest.TestCase):
    def collect(self, names):
        device = Device([recorded(n) if isinstance(n, str) else n for n in names])
        with tempfile.TemporaryDirectory() as directory:
            receipt = evidence.read_amazon_brand(device, Path(directory) / "private")
        return receipt, device

    def status(self, receipt):
        return evidence.check_amazon_brand(RULE, {evidence.SOURCE: receipt})["status"]

    def test_recorded_panels_prove_actual_selected_set(self):
        for name, expected in [("amazon-brands-unselected", []), ("amazon-brands-mead", ["Mead"]),
                               ("amazon-brands-five-star", ["Five Star"])]:
            details = evidence.classify_amazon_brand(recorded(name))
            self.assertEqual(details["selected_brands"], expected)
            self.assertEqual(details["selection_count"], len(expected))

    def test_reader_restores_results_without_ever_selecting_brand(self):
        receipt, device = self.collect(["amazon-brands-mead-results", "amazon-filters",
                                       "amazon-brands-mead", "amazon-brands-mead-results"])
        self.assertEqual(self.status(receipt), "true")
        self.assertEqual(device.actions, [evidence.OPEN_FILTERS, evidence.OPEN_BRANDS, evidence.SHOW_RESULTS])
        self.assertFalse(any("p_123/" in action["target"]["value"] for action in device.actions))

    def test_remembered_brand_panel_needs_no_extra_navigation(self):
        receipt, device = self.collect(["amazon-brands-mead-results", "amazon-brands-mead-reopened",
                                       "amazon-brands-mead-results"])
        self.assertEqual(self.status(receipt), "true")
        self.assertEqual(device.actions, [evidence.OPEN_FILTERS, evidence.SHOW_RESULTS])

    def test_unselected_and_other_brand_are_failures_even_with_mead_products(self):
        for name in ("amazon-brands-unselected", "amazon-brands-five-star"):
            receipt, _ = self.collect(["amazon-brands-mead-results", name, "amazon-brands-mead-results"])
            self.assertEqual(self.status(receipt), "false")

    def test_selected_count_must_cover_every_selected_brand(self):
        def extra_count(root):
            for node in root.iter("node"):
                if node.get("text") == "Brands 1":
                    node.set("text", "Brands 2")
        with self.assertRaisesRegex(evidence.AmazonEvidenceError, "not_fully_observed"):
            evidence.classify_amazon_brand(changed("amazon-brands-mead", extra_count))

    def test_mead_label_presence_without_current_item_is_not_selection(self):
        def remove_current(root):
            for node in root.iter("node"):
                if node.get("resource-id") == "p_123/232802":
                    node.set("content-desc", "Apply Mead filter to narrow results")
        with self.assertRaises(evidence.AmazonEvidenceError):
            evidence.classify_amazon_brand(changed("amazon-brands-mead", remove_current))

    def test_duplicate_or_wrong_brand_identity_is_rejected(self):
        def duplicate(root):
            container = next(n for n in root.iter("node") if n.get("resource-id") == "filter-p_123")
            node = next(n for n in container.iter("node") if n.get("resource-id") == "p_123/232802")
            container.append(deepcopy(node))
        def wrong_id(root):
            for node in root.iter("node"):
                if node.get("resource-id") == "p_123/232802":
                    node.set("resource-id", "p_123/999999")
        for mutate in (duplicate, wrong_id):
            with self.assertRaises(evidence.AmazonEvidenceError):
                evidence.classify_amazon_brand(changed("amazon-brands-mead", mutate))

    def test_unknown_overlay_account_and_foreign_window_fail_closed(self):
        for attrs in ({"package": evidence.PACKAGE, "class": "android.app.Dialog"},
                      {"package": evidence.PACKAGE, "resource-id": "ap_email"},
                      {"package": "other.app", "class": "android.app.Dialog"}):
            state = changed("amazon-brands-mead", lambda root: ET.SubElement(root, "node", attrs))
            with self.assertRaises(evidence.AmazonEvidenceError):
                evidence.classify_amazon_brand(state)

    def test_unknown_count_and_two_current_items_cannot_pass_single_brand_goal(self):
        def second(root):
            for node in root.iter("node"):
                if node.get("resource-id") == "p_123/232801":
                    node.set("content-desc", "Remove Five Star filter to expand results, current item")
        receipt, device = self.collect(["amazon-brands-mead-results", changed("amazon-brands-mead", second)])
        self.assertEqual(self.status(receipt), "error")
        self.assertEqual(device.actions, [evidence.OPEN_FILTERS])

    def test_non_results_pages_are_false_without_navigation(self):
        for name in ("amazon-home", "amazon-taja-pink", "amazon-brands-mead"):
            receipt, device = self.collect([name])
            self.assertEqual(self.status(receipt), "false")
            self.assertFalse(device.actions)

    def test_failed_restore_and_missing_capture_receipts_are_errors(self):
        receipt, _ = self.collect(["amazon-brands-mead-results", "amazon-brands-mead", "amazon-brands-mead-results"])
        for key, value in (("restored", False), ("captures", [])):
            altered = deepcopy(receipt); altered[key] = value
            self.assertEqual(self.status(altered), "error")

    def test_receipt_rejects_selection_action_even_when_final_selection_is_correct(self):
        receipt, _ = self.collect(["amazon-brands-mead-results", "amazon-brands-mead", "amazon-brands-mead-results"])
        receipt["actions"].insert(1, {"status": "completed", "action": {
            "op": "click", "target": {"by": "xpath", "value": '//*[@resource-id="p_123/232802"]'}}})
        self.assertEqual(self.status(receipt), "error")

    def test_rule_is_scoped_to_calibrated_task_goal(self):
        for patch in ({"query": "laptop"}, {"expected_brands": ["Five Star"]},
                      {"expected_brands": ["Mead", "Five Star"]}, {"package": "other.app"}):
            with self.assertRaises(evidence.AmazonEvidenceError):
                evidence.validate_amazon_brand_rule({**RULE, **patch})

    def test_reader_scrolls_only_until_brand_tab_is_actually_in_view(self):
        def hidden(root):
            for node in root.iter("node"):
                if node.get("text") == "Brands" and node.get("clickable") == "true":
                    node.set("bounds", "[0,100][315,240]")
        clipped = changed("amazon-filters", hidden)
        for count in (2, 3, 4):
            receipt, device = self.collect(["amazon-brands-mead-results", clipped,
                *([clipped] * (count - 1)), "amazon-filters", "amazon-brands-mead", "amazon-brands-mead-results"])
            self.assertEqual(self.status(receipt), "true")
            self.assertEqual(device.actions.count(evidence.SCROLL_CATEGORIES), count)

    def test_reader_never_clicks_off_viewport_tab_after_scroll_bound(self):
        def hidden(root):
            for node in root.iter("node"):
                if node.get("text") == "Brands" and node.get("clickable") == "true":
                    node.set("bounds", "[0,100][315,240]")
        clipped = changed("amazon-filters", hidden)
        receipt, device = self.collect(["amazon-brands-mead-results"] + [clipped] * 5)
        self.assertEqual(self.status(receipt), "error")
        self.assertEqual(device.actions.count(evidence.SCROLL_CATEGORIES), 4)
        self.assertNotIn(evidence.OPEN_BRANDS, device.actions)

    def test_real_reopened_dialog_without_filters_heading_is_complete(self):
        state = recorded('amazon-brands-reopened-without-heading')
        self.assertNotIn('text="Filters"', state['xml'])
        self.assertEqual(evidence.classify_amazon_brand(state)['selected_brands'], ['Mead'])
        receipt, device = self.collect(['amazon-brands-mead-results', state, 'amazon-brands-mead-results'])
        self.assertEqual(self.status(receipt), 'true')
        self.assertEqual(device.actions, [evidence.OPEN_FILTERS, evidence.SHOW_RESULTS])

    @staticmethod
    def empty_shell():
        def empty(root):
            container = next(n for n in root.iter('node')
                             if n.get('resource-id') == 'dropdown-content-s-all-filters')
            for child in list(container):
                container.remove(child)
        return changed('amazon-brands-reopened-without-heading', empty)

    def test_verified_empty_container_is_observed_without_an_extra_click(self):
        shell = self.empty_shell()
        self.assertEqual(evidence.classify_amazon_brand(shell)['page'], 'filter_loading')
        receipt, device = self.collect(['amazon-brands-mead-results', shell,
            'amazon-brands-reopened-without-heading', 'amazon-brands-mead-results'])
        self.assertEqual(self.status(receipt), 'true')
        self.assertEqual(receipt['captures'][1]['status'], 'loading')
        self.assertEqual(device.actions, [evidence.OPEN_FILTERS, evidence.SHOW_RESULTS])

    def test_persistent_verified_loading_is_bounded_and_retains_evidence(self):
        device = Device([recorded('amazon-brands-mead-results')])
        original_capture = device.capture
        def capture(path, deadline=None):
            return original_capture(path, deadline) if device.states else deepcopy(self.empty_shell())
        device.capture = capture
        clock = itertools.count(0, 1)
        with tempfile.TemporaryDirectory() as directory, patch.object(evidence.time, 'monotonic', side_effect=lambda: next(clock)), patch.object(evidence.time, 'sleep'):
            receipt = evidence.read_amazon_brand(device, Path(directory)/'private')
        self.assertEqual(receipt['status'], 'error')
        self.assertEqual(receipt['error']['message'], 'private_brand_navigation_timeout')
        self.assertTrue(1 < len(receipt['captures']) < 30)
        self.assertTrue(all(c['status']=='loading' for c in receipt['captures'][1:]))
        self.assertEqual(device.actions, [evidence.OPEN_FILTERS])

    def test_full_dialog_ambiguity_and_errors_are_not_retried_as_loading(self):
        def duplicate_panel(root):
            dialog=next(n for n in root.iter('node') if n.get('class')=='android.app.Dialog')
            panel=next(n for n in root.iter('node') if n.get('resource-id')=='brandsRefinements')
            dialog.append(deepcopy(panel))
        state=changed('amazon-brands-reopened-without-heading',duplicate_panel)
        receipt,device=self.collect(['amazon-brands-mead-results',state])
        self.assertEqual(receipt['status'],'error')
        self.assertEqual(len(receipt['captures']),2)
        self.assertEqual(receipt['captures'][-1]['status'],'error')
        self.assertIn('error',receipt['captures'][-1])
        self.assertEqual(device.actions,[evidence.OPEN_FILTERS])


if __name__ == "__main__":
    unittest.main()
