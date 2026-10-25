"""Live sponsored placements must not turn a below-fold product into absence."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET
import yaml

from resumebench.core.config import load_suite
from scripts.amazon import prepare
from scripts.amazon.contract import TAJA_GREEN_RESULT_SPEC
from tests.apps.amazon.test_resumebench_amazon_evidence import recorded, changed
from tests.paths import PROJECT_ROOT


class ColorResultScrollingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(PROJECT_ROOT / 'resumebench/configs/tasks.json', mode='no_takeover')
        cls.checker = suite['checks']
        cls.task = next(t for t in suite['tasks'] if t['id'] == 2059)
        cls.locators = yaml.safe_load((PROJECT_ROOT / 'resumebench/configs/locators.yaml').read_text())['locators']

    def worker(self, states):
        device = Mock()
        device.execute_control.return_value = {'success': True}
        device.capture.side_effect = states
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        worker = prepare.AmazonPreparer(device, self.checker, self.locators, self.task, directory.name, {})
        return worker, device

    def test_recorded_advertisements_leave_exact_product_below_fold(self):
        state = recorded('amazon-taja-short-query-below-fold')
        self.assertEqual(self.checker.check('amazon_2059_results', state)['status'], 'true')
        self.assertEqual(self.checker.check('amazon_2059_result_available', state)['status'], 'false')
        self.assertFalse(prepare.color_result_is_visible(state))
        self.assertTrue(prepare.color_result_is_visible(recorded('amazon-taja-short-query-results')))

    def test_already_visible_product_needs_no_action(self):
        worker, device = self.worker([])
        state = recorded('amazon-taja-short-query-results')
        self.assertEqual(worker.reveal_color_result(state), state)
        device.execute_control.assert_not_called()
        device.capture.assert_not_called()

    def test_native_bottom_navigation_occludes_an_otherwise_visible_green_link(self):
        def cover_link(root):
            link = next(n for n in root.iter('node') if n.get('content-desc') == TAJA_GREEN_RESULT_SPEC
                        and n.get('clickable') == 'true')
            bar = next(n for n in root.iter('node') if n.get('resource-id') == prepare.PREFIX+'bottom_fixed_bar_container')
            bar.set('bounds', link.get('bounds'))
        hidden = changed('amazon-taja-short-query-results', cover_link)
        self.assertFalse(prepare.color_result_is_visible(hidden))
        visible = recorded('amazon-taja-short-query-scrolled')
        worker, device = self.worker([visible])
        self.assertEqual(worker.reveal_color_result(hidden), visible)
        self.assertEqual(device.execute_control.call_count, 1)

    def test_base_preparation_observes_partial_cards_after_scroll_without_another_action(self):
        loading = recorded('amazon-taja-child-loading')
        ready = recorded('amazon-taja-child-loaded')
        worker, device = self.worker([loading, ready])
        with patch.object(prepare.time, 'sleep'):
            self.assertEqual(worker.reveal_color_result(recorded('amazon-taja-short-query-below-fold')), ready)
        self.assertEqual(device.execute_control.call_count, 1)
        self.assertEqual(device.capture.call_count, 2)

    def test_base_preparation_observes_empty_loading_document_after_scroll_without_another_action(self):
        def empty_search(root):
            search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
            for child in list(search):
                search.remove(child)
        loading = changed('amazon-taja-child-loading', empty_search)
        ready = recorded('amazon-taja-child-loaded')
        worker, device = self.worker([loading, ready])
        with patch.object(prepare.time, 'sleep'):
            self.assertEqual(worker.reveal_color_result(recorded('amazon-taja-short-query-below-fold')), ready)
        self.assertEqual(device.execute_control.call_count, 1)
        self.assertEqual(device.capture.call_count, 2)

    def test_base_preparation_accepts_loaded_sponsored_carousel_without_changing_scoring_rules(self):
        state = recorded('amazon-taja-child-scrolled-ad')
        worker, device = self.worker([])
        self.assertFalse(worker.checker.check('amazon_2059_scrolled_results', state)['status'] == 'true')
        self.assertTrue(worker.check('amazon_2059_scrolled_results', state))
        self.assertFalse(worker.check('amazon_2059_scrolled_result_available', state))

    def test_duplicate_or_malformed_bottom_navigation_is_rejected(self):
        for count, rect in ((2, '[0,2100][1080,2274]'), (1, 'invalid')):
            def add_bar(root):
                for parent in root.iter('node'):
                    for node in list(parent):
                        if node.get('resource-id') == prepare.PREFIX+'bottom_fixed_bar_container':
                            parent.remove(node)
                for _ in range(count):
                    ET.SubElement(root[0], 'node', {'package': prepare.PACKAGE,
                        'resource-id': prepare.PREFIX+'bottom_fixed_bar_container',
                        'displayed': 'true', 'bounds': rect})
            with self.subTest(count=count, rect=rect), self.assertRaises(prepare.AmazonPreparationError):
                prepare.color_result_is_visible(changed('amazon-taja-short-query-results', add_bar))

    def test_real_scroll_can_remove_filters_toolbar_without_losing_product_identity(self):
        scrolled = recorded('amazon-taja-short-query-scrolled')
        self.assertEqual(self.checker.check('amazon_2059_results', scrolled)['status'], 'false')
        self.assertEqual(self.checker.check('amazon_2059_scrolled_results', scrolled)['status'], 'true')
        self.assertEqual(self.checker.check('amazon_2059_scrolled_result_available', scrolled)['status'], 'true')
        self.assertTrue(prepare.color_result_is_visible(scrolled))
        worker, device = self.worker([scrolled])
        self.assertEqual(worker.reveal_color_result(recorded('amazon-taja-short-query-below-fold')), scrolled)
        self.assertEqual(device.execute_control.call_count, 1)

    @staticmethod
    def actual_list(root):
        search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
        return next(n for n in search if n.get('class') == 'android.widget.ListView')

    def test_real_bypass_alias_is_excluded_without_deduplicating_xml(self):
        state = recorded('amazon-taja-list-card-alias')
        root = ET.fromstring(state['xml'])
        links = [n for n in root.iter('node') if n.get('content-desc') == TAJA_GREEN_RESULT_SPEC
                 and n.get('clickable') == 'true']
        self.assertEqual(len(links), 2)
        self.assertEqual(links[0].get('bounds'), links[1].get('bounds'))
        for check in ('amazon_2059_result_available', 'amazon_2059_scrolled_result_available'):
            self.assertEqual(self.checker.check(check, state)['status'], 'true')
        self.assertTrue(prepare.color_result_is_visible(state))
        worker, device = self.worker([])
        self.assertEqual(worker.reveal_color_result(state), state)
        device.execute_control.assert_not_called()

    def test_real_direct_card_layout_is_supported_without_fabricating_a_list(self):
        state = recorded('amazon-taja-direct-cards')
        for check in ('amazon_2059_result_available', 'amazon_2059_scrolled_results',
                      'amazon_2059_scrolled_result_available'):
            self.assertEqual(self.checker.check(check, state)['status'], 'true')
        self.assertTrue(prepare.color_result_is_visible(state))
        worker, device = self.worker([])
        self.assertEqual(worker.reveal_color_result(state), state)
        device.execute_control.assert_not_called()

    def test_two_real_direct_green_cards_are_rejected(self):
        def duplicate_direct(root):
            search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
            card = next(n for n in search if len(n.get('resource-id', '')) == 36
                        and any(c.get('content-desc') == TAJA_GREEN_RESULT_SPEC for c in n.iter('node')))
            second = deepcopy(card)
            second.set('resource-id', '00000000-0000-4000-8000-000000000002')
            search.append(second)
        state = changed('amazon-taja-direct-cards', duplicate_direct)
        for check in ('amazon_2059_result_available', 'amazon_2059_scrolled_result_available'):
            self.assertEqual(self.checker.check(check, state)['status'], 'false')
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'Ambiguous Amazon green'):
            prepare.color_result_is_visible(state)

    def test_direct_cards_require_uuid_identity_and_same_card_brand(self):
        def wrong_brand(root):
            for node in root.iter('node'):
                if node.get('text') == 'Taja':
                    node.set('text', 'Different brand')
        state = changed('amazon-taja-direct-cards', wrong_brand)
        self.assertEqual(self.checker.check('amazon_2059_result_available', state)['status'], 'false')
        def remove_uuid(root):
            search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
            for card in search:
                if len(card.get('resource-id', '')) == 36:
                    card.set('resource-id', 'unrecognized-card')
        state = changed('amazon-taja-direct-cards', remove_uuid)
        self.assertEqual(self.checker.check('amazon_2059_result_available', state)['status'], 'false')
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'actual product cards'):
            prepare.color_result_is_visible(state)

    def test_green_alias_outside_actual_list_cannot_supply_missing_target(self):
        def remove_actual_green(root):
            products = self.actual_list(root)
            for card in list(products):
                if any(n.get('content-desc') == TAJA_GREEN_RESULT_SPEC for n in card.iter('node')):
                    products.remove(card)
        state = changed('amazon-taja-list-card-alias', remove_actual_green)
        self.assertEqual(self.checker.check('amazon_2059_result_available', state)['status'], 'false')
        self.assertEqual(self.checker.check('amazon_2059_scrolled_result_available', state)['status'], 'false')
        self.assertFalse(prepare.color_result_is_visible(state))

    def test_outside_alias_cannot_repair_wrong_brand_inside_actual_list(self):
        def wrong_actual_brand(root):
            for node in self.actual_list(root).iter('node'):
                if node.get('text') == 'Taja':
                    node.set('text', 'Different brand')
        state = changed('amazon-taja-list-card-alias', wrong_actual_brand)
        for check in ('amazon_2059_result_available', 'amazon_2059_scrolled_result_available'):
            self.assertEqual(self.checker.check(check, state)['status'], 'false')

    def test_two_real_product_lists_are_rejected_even_if_second_list_is_empty(self):
        for empty in (False, True):
            def second_list(root):
                search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
                duplicate = deepcopy(self.actual_list(root))
                if empty:
                    for node in list(duplicate):
                        duplicate.remove(node)
                search.append(duplicate)
            state = changed('amazon-taja-list-card-alias', second_list)
            with self.subTest(empty=empty):
                for check in ('amazon_2059_result_available', 'amazon_2059_scrolled_results',
                              'amazon_2059_scrolled_result_available'):
                    self.assertEqual(self.checker.check(check, state)['status'], 'false')
                with self.assertRaisesRegex(prepare.AmazonPreparationError, 'actual product list'):
                    prepare.color_result_is_visible(state)

    def test_two_real_green_cards_inside_list_are_not_collapsed_by_same_text_or_bounds(self):
        def second_card(root):
            products = self.actual_list(root)
            card = next(n for n in list(products) if any(c.get('content-desc') == TAJA_GREEN_RESULT_SPEC
                                                        for c in n.iter('node')))
            duplicate = deepcopy(card)
            duplicate.set('resource-id', '00000000-0000-4000-8000-000000000001')
            products.append(duplicate)
        state = changed('amazon-taja-list-card-alias', second_card)
        for check in ('amazon_2059_result_available', 'amazon_2059_scrolled_result_available'):
            self.assertEqual(self.checker.check(check, state)['status'], 'false')
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'Ambiguous Amazon green'):
            prepare.color_result_is_visible(state)

    def test_scrolled_contract_cannot_replace_original_entry_gate(self):
        worker, device = self.worker([])
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'left the verified'):
            worker.reveal_color_result(recorded('amazon-taja-short-query-scrolled'))
        device.execute_control.assert_not_called()

    def test_scrolled_results_reject_wrong_query_empty_document_and_foreign_app(self):
        def wrong_query(root):
            for node in root.iter('node'):
                if node.get('resource-id') == prepare.PREFIX + 'chrome_search_hint_view':
                    node.set('text', 'different query')
        def wrong_document(root):
            for node in root.iter('node'):
                if node.get('class') == 'android.webkit.WebView' and node.get('scrollable') == 'true':
                    node.set('text', 'Amazon.com : another query')
        def empty_document(root):
            for node in root.iter('node'):
                if node.get('resource-id') == 'search':
                    for child in list(node):
                        node.remove(child)
        def empty_cards(root):
            for node in root.iter('node'):
                if node.get('class') == 'android.widget.ListView':
                    for child in list(node):
                        node.remove(child)
        def foreign_app(root):
            for node in root.iter('node'):
                if node.get('package') == prepare.PACKAGE:
                    node.set('package', 'other.app')
        for mutate in (wrong_query, wrong_document, empty_document, empty_cards, foreign_app):
            state = changed('amazon-taja-short-query-scrolled', mutate)
            with self.subTest(case=mutate.__name__):
                self.assertNotEqual(self.checker.check('amazon_2059_scrolled_results', state)['status'], 'true')
                worker, device = self.worker([state])
                # A valid empty document may load, but never pass at the deadline.
                clock = [0.0]; worker.deadline = 1.0
                def elapse(_):
                    clock[0] += 1.0
                with patch.object(prepare.time, 'monotonic', side_effect=lambda:clock[0]), \
                        patch.object(prepare.time, 'sleep', side_effect=elapse), \
                        self.assertRaises(prepare.AmazonPreparationError):
                    worker.reveal_color_result(recorded('amazon-taja-short-query-below-fold'))
                self.assertEqual(device.execute_control.call_count, 1)

    def test_scrolled_results_reject_product_detail_and_filter_dialog(self):
        for attrs in ({'resource-id': 'title_feature_div', 'class': 'android.view.View'},
                      {'text': 'Filters', 'class': 'android.view.View'},
                      {'class': 'android.app.Dialog'}):
            def overlay(root):
                ET.SubElement(root[0], 'node', {'package': prepare.PACKAGE, **attrs})
            state = changed('amazon-taja-short-query-scrolled', overlay)
            self.assertEqual(self.checker.check('amazon_2059_scrolled_results', state)['status'], 'false')

    def test_scrolled_available_still_requires_same_card_brand_model_and_green(self):
        def wrong_target_brand(root):
            card = next(n for n in root.iter('node') if len(n.get('resource-id', '')) == 36
                        and any(c.get('text') == TAJA_GREEN_RESULT_SPEC for c in n.iter('node')))
            for node in card.iter('node'):
                if node.get('text') == 'Taja':
                    node.set('text', 'Different brand')
        state = changed('amazon-taja-short-query-scrolled', wrong_target_brand)
        self.assertEqual(self.checker.check('amazon_2059_scrolled_results', state)['status'], 'true')
        self.assertEqual(self.checker.check('amazon_2059_scrolled_result_available', state)['status'], 'false')

    def test_one_two_three_or_four_scrolls_stop_at_first_strict_visible_match(self):
        below = recorded('amazon-taja-short-query-below-fold')
        visible = recorded('amazon-taja-short-query-results')
        for count in (1, 2, 3, 4):
            with self.subTest(scrolls=count):
                worker, device = self.worker([deepcopy(below)] * (count - 1) + [visible])
                self.assertEqual(worker.reveal_color_result(below), visible)
                self.assertEqual(device.execute_control.call_count, count)
                for call in device.execute_control.call_args_list:
                    self.assertEqual(call.args[0], {'op': 'swipe', 'target': self.locators['amazon_2059_results_scroll'],
                                                  'direction': 'up', 'percent': 0.6, 'duration_ms': 600})
                self.assertEqual(len(worker.report['captures']), count)

    def test_four_scroll_limit_does_not_retry_or_select_another_product(self):
        below = recorded('amazon-taja-short-query-below-fold')
        worker, device = self.worker([deepcopy(below)] * 4)
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'bounded result scrolling'):
            worker.reveal_color_result(below)
        self.assertEqual(device.execute_control.call_count, 4)
        self.assertEqual(device.capture.call_count, 4)
        self.assertTrue(all(c.args[0]['op'] == 'swipe' for c in device.execute_control.call_args_list))

    def test_wrong_query_or_foreign_window_never_receives_a_scroll(self):
        def foreign(root):
            ET.SubElement(root, 'node', {'package': 'other.app', 'class': 'android.app.Dialog'})
        for state in (recorded('amazon-taja-color-query-results'),
                      changed('amazon-taja-short-query-below-fold', foreign)):
            worker, device = self.worker([])
            with self.assertRaises(prepare.AmazonPreparationError):
                worker.reveal_color_result(state)
            device.execute_control.assert_not_called()

    def test_changed_page_after_scroll_stops_before_another_action(self):
        worker, device = self.worker([recorded('amazon-home')])
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'left the verified'):
            worker.reveal_color_result(recorded('amazon-taja-short-query-below-fold'))
        self.assertEqual(device.execute_control.call_count, 1)

    def test_link_inside_inner_webview_but_below_native_viewport_is_not_visible(self):
        def clipped(root):
            for node in root.iter('node'):
                if node.get('resource-id') == prepare.PREFIX + 'mash_web_fragment':
                    node.set('bounds', '[0,337][1080,740]')
        state = changed('amazon-taja-short-query-results', clipped)
        self.assertEqual(self.checker.check('amazon_2059_result_available', state)['status'], 'true')
        self.assertFalse(prepare.color_result_is_visible(state))

    def test_invalid_geometry_or_screen_dimensions_fail_closed(self):
        for value in ('malformed', '[464,717][464,772]', '[-1,717][1044,772]'):
            def invalid(root):
                next(n for n in root.iter('node') if n.get('content-desc') == TAJA_GREEN_RESULT_SPEC
                     and n.get('clickable') == 'true').set('bounds', value)
            with self.subTest(bounds=value), self.assertRaises(prepare.AmazonPreparationError):
                prepare.color_result_is_visible(changed('amazon-taja-short-query-results', invalid))
        for value in (True, 0, -1, '1080'):
            with self.subTest(width=value), self.assertRaises(prepare.AmazonPreparationError):
                prepare.color_result_is_visible({**recorded('amazon-taja-short-query-results'), 'width': value})

    def test_ambiguous_product_or_scroll_container_is_an_error(self):
        def duplicate_link(root):
            node = next(n for n in root.iter('node') if n.get('content-desc') == TAJA_GREEN_RESULT_SPEC
                        and n.get('clickable') == 'true')
            self.actual_list(root).append(deepcopy(node))
        def duplicate_web(root):
            node = next(n for n in root.iter('node') if n.get('class') == 'android.webkit.WebView'
                        and n.get('scrollable') == 'true')
            root.append(deepcopy(node))
        for mutate in (duplicate_link, duplicate_web):
            state = changed('amazon-taja-short-query-results', mutate)
            with self.assertRaisesRegex(prepare.AmazonPreparationError, '[Aa]mbiguous'):
                prepare.color_result_is_visible(state)
            worker, device = self.worker([])
            with self.assertRaises(prepare.AmazonPreparationError):
                worker.reveal_color_result(state)
            device.execute_control.assert_not_called()


if __name__ == '__main__':
    unittest.main()
