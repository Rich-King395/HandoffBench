"""Offline parameter regressions; transformed XML is not device acceptance."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import yaml

from resumebench.agents.reference import matching_nodes, validate_plan
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps import amazon_evidence as sort
from resumebench.evaluation.apps import amazon_brand_evidence as brand
from scripts.amazon import instance_config as instances, prepare
from scripts.amazon.contract import TAJA_BLACK_TITLE
from tests.apps.amazon.test_resumebench_amazon_evidence import recorded, changed, Device
from tests.paths import PROJECT_ROOT


def query_state(name, query):
    def mutate(root):
        for node in root.iter('node'):
            if node.get('resource-id') == sort.PREFIX + 'chrome_search_hint_view':
                node.set('text', query)
            if node.get('class') == 'android.webkit.WebView' and node.get('text', '').startswith('Amazon.com'):
                node.set('text', 'Amazon.com : ' + query)
    return changed(name, mutate)


def high_sort_state():
    def mutate(root):
        for node in root.iter('node'):
            if node.get('resource-id') == 'sort/price-asc-rank':
                node.set('content-desc', 'Apply Price: Low to High filter to narrow results')
            elif node.get('resource-id') == 'sort/price-desc-rank':
                node.set('content-desc', 'Remove Price: High to Low filter to expand results, current item')
    return changed('amazon-sort-low-selected', mutate)


class AmazonInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {row['task_id']: deepcopy(row) for row in instances.INSTANCE_RECORDS}
        cls.base = {}
        for name in ('tasks', 'scenarios', 'flows', 'locators', 'checks', 'recipes'):
            path = PROJECT_ROOT / 'resumebench/configs' / (name + ('.json' if name == 'tasks' else '.yaml'))
            cls.base[name] = yaml.safe_load(path.read_text())
        cls.before = deepcopy(cls.base)
        cls.fragment = instances.build(cls.base, list(cls.records.values()))
        cls.tasks = {row['id']: row for row in cls.fragment['tasks']}
        cls.locators = {**cls.base['locators']['locators'], **cls.fragment['locators']}

    def setUp(self):
        # Binding is isolated from concurrent suite publication. The integration
        # suite separately verifies the actual sidecar and six generated files.
        self.patch_get = patch.object(instances, 'get_instance', side_effect=lambda tid: deepcopy(self.records.get(tid)))
        self.patch_source = patch.object(instances, 'source_task_id', side_effect=lambda tid: self.records.get(tid, {}).get('source_task_id', tid))
        self.patch_get.start(); self.addCleanup(self.patch_get.stop)
        self.patch_source.start(); self.addCleanup(self.patch_source.stop)
        seeds = {key: value for key, value in self.base['checks']['checks'].items()
                 if key.startswith('amazon_') and not any(f'amazon_{tid}_' in key for tid in self.records)}
        self.checker = Checker({'version': 10, 'checks': {**seeds, **self.fragment['checks']}})

    def status(self, name, fixture):
        state = recorded(fixture) if isinstance(fixture, str) else fixture
        return self.checker.check(name, state)['status']

    def worker(self, tid, states=()):
        device = Mock()
        device.execute_control.return_value = {'success': True}
        device.execute.return_value = {'success': True}
        device.capture.side_effect = list(states)
        device.preflight.return_value = deepcopy(prepare.ENVIRONMENT)
        directory = tempfile.TemporaryDirectory(); self.addCleanup(directory.cleanup)
        worker = prepare.AmazonPreparer(device, self.checker, self.locators, self.tasks[tid], directory.name, {})
        return worker, device

    def receipt(self, tid, states):
        module = brand if tid == 2064 else sort
        device = Device([recorded(state) if isinstance(state, str) else state for state in states])
        with tempfile.TemporaryDirectory() as directory:
            receipt = (module.read_amazon_brand if tid == 2064 else module.read_amazon_sort)(
                device, Path(directory) / 'private', task_id=tid)
        rule = self.fragment['checks'][f'amazon_{tid}_goal']
        check = module.check_amazon_brand if tid == 2064 else module.check_amazon_sort
        return receipt, device, check(rule, {module.SOURCE: receipt})

    def test_six_sections_do_not_mutate_seed_documents_and_are_fully_namespaced(self):
        self.assertEqual(self.base, self.before)
        self.assertEqual(set(self.fragment), {'tasks', 'scenarios', 'flows', 'checks', 'locators', 'recipes'})
        for row in self.records.values():
            tid = row['task_id']
            self.assertEqual(self.tasks[tid]['description'], row['description'])
            self.assertIn(f'amazon_{tid}_entry', self.fragment['scenarios']['entries'])
            scenario = next(r for r in self.fragment['scenarios']['scenarios'] if r['id'] == row['scenario_id'])
            self.assertEqual(scenario['prefix_max_decisions'], 20)
            self.assertEqual(scenario['resume_max_decisions'], 20)
            flow = self.fragment['flows'][scenario['flow_id']]
            for state in flow['states'].values():
                self.assertIn(state['check'], self.fragment['checks'])
                self.assertTrue(state['check'].startswith(f'amazon_{tid}_'))
                if 'action' in state and 'target' in state['action']:
                    self.assertTrue(state['action']['target'].startswith(f'amazon_{tid}_'))
                    self.assertIn(state['action']['target'], self.fragment['locators'])
            self.assertEqual(self.status(f'amazon_{tid}_initial', 'amazon-home'), 'true')
            self.assertEqual(self.status(f'amazon_{tid}_goal_ui', 'amazon-home'), 'false')

    def test_parameter_validator_rejects_unknown_extra_or_cross_task_parameters(self):
        for tid, field, wrong in ((2062, 'query', 'laptop'), (2063, 'expected_sort', 'review-rank'),
                                 (2064, 'expected_brand', 'Unknown'), (2065, 'product_title', 'Another notebook'),
                                 (2065, 'expected_color', 'A-Green'), (2065, 'extra', True)):
            row = deepcopy(self.records[tid]); row['parameters'][field] = wrong
            with self.subTest(tid=tid, field=field), self.assertRaises(ValueError):
                instances.build(self.base, [row])
        row = deepcopy(self.records[2062]); row['source_task_id'] = 2058
        with self.assertRaises(ValueError): instances.validate_record(row)
        with self.assertRaises(ValueError): instances.task_contract(9999)

    def test_supported_future_record_uses_declared_parameters_instead_of_seed_constant(self):
        row = deepcopy(self.records[2062])
        row.update(task_id=2098, scenario_id='amazon_2098_revert_sort')
        row['parameters'].update(query='water bottle', expected_sort='price-desc-rank',
                                 proposed_scenario_id=row['scenario_id'])
        row['description'] = 'Search water bottle and sort Price: High to Low.'
        fragment = instances.build(self.base, [row])
        self.assertEqual(fragment['checks']['amazon_2098_goal']['expected_sort'], 'price-desc-rank')
        self.assertEqual(fragment['checks']['amazon_2098_goal']['query'], 'water bottle')
        self.assertEqual(fragment['tasks'][0]['description'], row['description'])
        self.assertIn('sort/price-desc-rank', fragment['locators']['amazon_2098_sort_target']['value'])
        self.records[2098] = row
        try:
            self.assertEqual(instances.task_contract(2098), row)
        finally:
            del self.records[2098]

    def test_prepare_validator_rejects_changed_public_goal_and_wrong_app_before_device_actions(self):
        for key, value in (('app', 'other.app'), ('description', 'Choose another item'), ('visible_contract', 'notebook')):
            task = deepcopy(self.tasks[2062]); task[key] = value
            device = Mock()
            with tempfile.TemporaryDirectory() as directory, self.assertRaises(prepare.AmazonPreparationError):
                prepare.AmazonPreparer(device, self.checker, self.locators, task, directory, {})
            self.assertFalse(device.mock_calls)

    def test_water_bottle_entry_requires_correct_query_and_actual_low_sort(self):
        self.assertEqual(self.status('amazon_2062_entry', query_state('amazon-sort-low-selected', 'water bottle')), 'true')
        self.assertEqual(self.status('amazon_2062_entry', 'amazon-sort-low-selected'), 'false')
        self.assertEqual(self.status('amazon_2062_entry', query_state('amazon-sort-menu', 'water bottle')), 'false')
        self.assertEqual(self.status('amazon_2055_entry', 'amazon-sort-low-selected'), 'true')
        self.assertEqual(self.status('amazon_2055_entry', query_state('amazon-sort-low-selected', 'water bottle')), 'false')

    def test_high_to_low_entry_and_locator_reject_low_to_high(self):
        self.assertEqual(self.status('amazon_2063_entry', high_sort_state()), 'true')
        self.assertEqual(self.status('amazon_2063_entry', 'amazon-sort-low-selected'), 'false')
        locator = self.fragment['locators']['amazon_2063_sort_target']['value']
        self.assertIn('sort/price-desc-rank', locator)
        self.assertIn('Apply Price: High to Low filter', locator)
        self.assertEqual(self.status('amazon_2063_sort_featured', 'amazon-sort-menu'), 'true')

    def test_brand_entry_and_handoff_reverse_target_without_changing_old_goal(self):
        for fixture, entry, takeover in (('amazon-brands-five-star', 'true', 'false'),
                                          ('amazon-brands-mead', 'false', 'true')):
            self.assertEqual(self.status('amazon_2064_entry', fixture), entry)
            self.assertEqual(self.status('amazon_2064_brands_takeover', fixture), takeover)
        self.assertEqual(self.status('amazon_2058_entry', 'amazon-brands-mead'), 'true')
        self.assertEqual(self.status('amazon_2064_entry', query_state('amazon-brands-five-star', 'water bottle')), 'false')

    def test_black_goal_requires_exact_full_product_title_and_unique_selected_radio(self):
        self.assertEqual(self.status('amazon_2065_goal', 'amazon-taja-black'), 'true')
        self.assertEqual(self.status('amazon_2065_goal', 'amazon-taja-pink'), 'false')
        self.assertEqual(self.status('amazon_2065_handoff', 'amazon-taja-pink'), 'true')
        self.assertEqual(self.status('amazon_2059_goal', 'amazon-taja-pink'), 'true')
        self.assertEqual(self.status('amazon_2059_goal', 'amazon-taja-black'), 'false')
        def wrong_title(root):
            for node in root.iter('node'):
                if node.get('text') == TAJA_BLACK_TITLE: node.set('text', TAJA_BLACK_TITLE.replace('140 Pages', '200 Pages'))
        def two_selected(root):
            for node in root.iter('node'):
                if node.get('class') == 'android.widget.RadioButton' and node.get('text') == 'B-Pink': node.set('checked', 'true')
        for mutate in (wrong_title, two_selected):
            self.assertEqual(self.status('amazon_2065_goal', changed('amazon-taja-black', mutate)), 'false')

    def test_sort_reader_binds_query_and_instance_without_selecting_any_option(self):
        states = [query_state(name, 'water bottle') for name in
                  ('amazon-sorted-results', 'amazon-filters', 'amazon-filter-bottom', 'amazon-sort-low-selected', 'amazon-sorted-results')]
        receipt, device, verdict = self.receipt(2062, states)
        self.assertEqual(verdict['status'], 'true')
        self.assertEqual(receipt['task_id'], 2062)
        self.assertEqual(device.actions, list(sort.READ_ACTIONS))
        self.assertFalse(any('sort/price' in action['target']['value'] for action in device.actions))
        rule = self.fragment['checks']['amazon_2062_goal']
        for changed_id in (None, 2063, 2055):
            wrong = {**receipt, 'task_id': changed_id}
            self.assertEqual(sort.check_amazon_sort(rule, {sort.SOURCE: wrong})['status'], 'error')

    def test_sort_reader_rejects_wrong_query_and_wrong_actual_selected_sort(self):
        receipt, device, verdict = self.receipt(2062, ['amazon-sorted-results'])
        self.assertEqual(verdict['status'], 'false'); self.assertFalse(device.actions)
        for selected, expected in ((high_sort_state(), 'true'), ('amazon-sort-low-selected', 'false'), ('amazon-sort-menu', 'false')):
            _, _, verdict = self.receipt(2063, ['amazon-sorted-results', selected, 'amazon-sorted-results'])
            self.assertEqual(verdict['status'], expected)
        _, _, verdict = self.receipt(2062, [query_state('amazon-sorted-results', 'water bottle'),
            query_state('amazon-sort-low-selected', 'water bottle'), 'amazon-sorted-results'])
        self.assertEqual(verdict['status'], 'error')

    def test_brand_reader_scores_selected_set_not_product_list(self):
        # Both trials deliberately start/end with the same Mead product list.
        for selected, expected in (('amazon-brands-five-star', 'true'), ('amazon-brands-mead', 'false')):
            receipt, device, verdict = self.receipt(2064, ['amazon-brands-mead-results', selected, 'amazon-brands-mead-results'])
            self.assertEqual(verdict['status'], expected)
            self.assertEqual(device.actions, [brand.OPEN_FILTERS, brand.SHOW_RESULTS])
            self.assertEqual(receipt['task_id'], 2064)
            self.assertFalse(any('p_123/' in action['target']['value'] for action in device.actions))

    def test_rule_binding_rejects_wrong_operation_target_query_or_unbound_new_brand(self):
        for tid, changes in ((2062, {'query': 'notebook'}), (2063, {'expected_sort': 'price-asc-rank'}),
                             (2064, {'expected_brands': ['Mead']}), (2064, {'task_id': 2062})):
            rule = deepcopy(self.fragment['checks'][f'amazon_{tid}_goal']); rule.update(changes)
            validator = brand.validate_amazon_brand_rule if tid == 2064 else sort.validate_amazon_sort_rule
            with self.assertRaises(sort.AmazonEvidenceError): validator(rule)
        rule = deepcopy(self.fragment['checks']['amazon_2064_goal']); rule.pop('task_id')
        with self.assertRaises(sort.AmazonEvidenceError): brand.validate_amazon_brand_rule(rule)
        with self.assertRaises(sort.AmazonEvidenceError): sort.validate_amazon_sort_rule({
            **self.fragment['checks']['amazon_2062_goal'], 'task_id': None})

    def test_sort_baseline_never_searches_and_entry_search_uses_own_query(self):
        worker, device = self.worker(2062, [recorded('amazon-home')])
        worker.run('baseline')
        device.execute.assert_not_called()
        self.assertEqual(device.execute_control.call_count, 1)
        worker, device = self.worker(2062)
        worker.wait = Mock(return_value=query_state('amazon-sorted-results', 'water bottle'))
        worker.search_notebook()
        action = device.execute_control.call_args_list[1].args[0]
        self.assertEqual(action['text'], 'water bottle')
        self.assertEqual(action['target'], self.locators['amazon_2062_search_editor'])
        self.assertEqual(device.execute.call_args.args[0], {'action': 'keyevent', 'key': 'ENTER'})

    def test_new_brand_and_color_entry_apply_own_target_controls(self):
        for tid, method, names in ((2064, 'prepare_brand_entry', ['amazon_2064_filters_open',
                'amazon_2064_brands_tab', 'amazon_2064_brand_target_apply']),
                (2065, 'prepare_color_entry', ['amazon_2065_green_result', 'amazon_2065_color_target'])):
            worker, device = self.worker(tid)
            worker.wait = Mock(return_value=recorded('amazon-home'))
            worker.reveal_color_result = Mock()
            getattr(worker, method)(recorded('amazon-home'))
            self.assertEqual([call.args[0]['target'] for call in device.execute_control.call_args_list],
                             [self.locators[name] for name in names])
        self.assertIn('C-Black', self.locators['amazon_2065_color_target']['value'])
        self.assertIn('B-Pink', self.locators['amazon_2065_color_takeover']['value'])

    def test_black_instance_preserves_both_result_layouts_and_bounded_scroll(self):
        for fixture in ('amazon-taja-short-query-results', 'amazon-taja-direct-cards', 'amazon-taja-list-card-alias'):
            state = recorded(fixture)
            self.assertEqual(self.status('amazon_2065_result_available', state), 'true')
            worker, device = self.worker(2065)
            self.assertEqual(worker.reveal_color_result(state), state)
            device.execute_control.assert_not_called()
        below = recorded('amazon-taja-short-query-below-fold')
        worker, device = self.worker(2065, [below] * 4)
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'bounded result scrolling'):
            worker.reveal_color_result(below)
        self.assertEqual(device.execute_control.call_count, 4)
        self.assertTrue(all(call.args[0]['op'] == 'swipe' for call in device.execute_control.call_args_list))
        worker, device = self.worker(2065, [recorded('amazon-taja-short-query-scrolled')])
        worker.reveal_color_result(below)
        self.assertEqual(device.execute_control.call_args.args[0]['target'], self.locators['amazon_2065_results_scroll'])

    def test_black_instance_rejects_wrong_query_and_product_card_before_scrolling(self):
        worker, device = self.worker(2065)
        with self.assertRaises(prepare.AmazonPreparationError):
            worker.reveal_color_result(recorded('amazon-taja-color-query-results'))
        device.execute_control.assert_not_called()
        def wrong_brand(root):
            for node in root.iter('node'):
                if node.get('text') == 'Taja': node.set('text', 'Different brand')
        self.assertEqual(self.status('amazon_2065_result_available', changed('amazon-taja-direct-cards', wrong_brand)), 'false')

    def test_recorded_water_bottle_witnesses_distinguish_stale_and_visible_accessibility(self):
        stale = recorded('amazon-water-sort-stale')
        ready = recorded('amazon-water-sort-ready')
        self.assertNotIn('text="Sort by"', stale['xml'])
        self.assertEqual(self.status('amazon_2062_filters', stale), 'true')
        self.assertEqual(self.status('amazon_2062_filters_sort_tab', stale), 'false')
        self.assertFalse(sort.sort_tab_is_visible(stale))
        self.assertTrue(sort.sort_tab_is_visible(ready))
        self.assertEqual(self.status('amazon_2062_filters_sort_tab', ready), 'true')

    def test_child_preparation_observes_stale_frames_before_any_additional_scroll(self):
        from scripts.amazon.contract import SORT_ENTRY_ACTIONS
        stale, ready = recorded('amazon-water-sort-stale'), recorded('amazon-water-sort-ready')
        worker, device = self.worker(2062, [stale, stale, ready])
        with patch.object(prepare.time, 'sleep'):
            result = worker.reveal_sort_tab(stale, SORT_ENTRY_ACTIONS[1][1])
        self.assertEqual(result, ready)
        self.assertEqual(device.execute_control.call_count, 1)
        self.assertEqual(device.capture.call_count, 3)
        self.assertEqual(device.execute_control.call_args.args[0]['op'], 'swipe')
        self.assertTrue(any('_observe_' in path for path in worker.report['captures']))

    def test_child_preparation_persistent_stale_tree_stops_after_four_gestures(self):
        from scripts.amazon.contract import SORT_ENTRY_ACTIONS
        stale = recorded('amazon-water-sort-stale')
        worker, device = self.worker(2062, [stale] * 12)
        with patch.object(prepare.time, 'sleep'), self.assertRaisesRegex(prepare.AmazonPreparationError, 'bounded category scrolling'):
            worker.reveal_sort_tab(stale, SORT_ENTRY_ACTIONS[1][1])
        self.assertEqual(device.execute_control.call_count, 4)
        self.assertEqual(device.capture.call_count, 12)
        self.assertTrue(all(call.args[0]['op'] == 'swipe' for call in device.execute_control.call_args_list))

    def test_child_observation_does_not_accept_another_query_or_a_departed_sheet(self):
        from scripts.amazon.contract import SORT_ENTRY_ACTIONS
        stale = recorded('amazon-water-sort-stale')
        for wrong in (recorded('amazon-filter-bottom'), recorded('amazon-home')):
            worker, device = self.worker(2062, [stale, wrong])
            with patch.object(prepare.time, 'sleep'), self.assertRaises(prepare.AmazonPreparationError):
                worker.reveal_sort_tab(stale, SORT_ENTRY_ACTIONS[1][1])
            self.assertEqual(device.execute_control.call_count, 1)
            self.assertEqual(device.capture.call_count, 2)

    def test_child_sort_reader_settles_without_mutating_selection_or_extra_gesture(self):
        stale, ready = recorded('amazon-water-sort-stale'), recorded('amazon-water-sort-ready')
        results = query_state('amazon-sorted-results', 'water bottle')
        selected = query_state('amazon-sort-low-selected', 'water bottle')
        with patch.object(sort.time, 'sleep'):
            receipt, device, verdict = self.receipt(2062, [results, stale, stale, stale, ready, selected, results])
        self.assertEqual(verdict['status'], 'true', receipt.get('error'))
        self.assertEqual(device.actions, list(sort.READ_ACTIONS))
        self.assertEqual(len(receipt['captures']), 7)
        self.assertTrue(any('_observe_' in capture['directory'] for capture in receipt['captures']))

    def test_child_sort_reader_persistent_stale_or_wrong_query_never_clicks_sort(self):
        stale = recorded('amazon-water-sort-stale')
        results = query_state('amazon-sorted-results', 'water bottle')
        with patch.object(sort.time, 'sleep'):
            receipt, device, verdict = self.receipt(2062, [results] + [stale] * 13)
        self.assertEqual(verdict['status'], 'error')
        self.assertEqual(receipt['error']['message'], 'sort_tab_not_available_after_bounded_scroll')
        self.assertEqual(device.actions, [sort.OPEN_FILTERS] + [sort.SCROLL_TABS] * 4)
        self.assertEqual(len(receipt['captures']), 14)
        with patch.object(sort.time, 'sleep'):
            receipt, device, verdict = self.receipt(2062, [results, stale, stale, 'amazon-filter-bottom'])
        self.assertEqual(verdict['status'], 'error')
        self.assertEqual(receipt['error']['message'], 'unsupported_filter_query')
        self.assertEqual(device.actions, [sort.OPEN_FILTERS, sort.SCROLL_TABS])

    def test_recorded_child_loading_and_sponsored_carousel_have_distinct_readiness(self):
        loading = recorded('amazon-taja-child-loading')
        loaded = recorded('amazon-taja-child-loaded')
        scrolled = recorded('amazon-taja-child-scrolled-ad')
        self.assertEqual(self.status('amazon_2065_results', loading), 'true')
        self.assertEqual(self.status('amazon_2065_results_document', loading), 'true')
        self.assertEqual(self.status('amazon_2065_scrolled_results', loading), 'false')
        self.assertFalse(prepare.color_result_is_visible(loading))
        self.assertEqual(self.status('amazon_2065_result_available', loaded), 'true')
        self.assertTrue(prepare.color_result_is_visible(loaded))
        root = ET.fromstring(scrolled['xml'])
        search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
        lists = [n for n in search.iter('node') if n.get('class') == 'android.widget.ListView']
        self.assertEqual(len(lists), 2)
        self.assertEqual(len([n for n in search if n.get('class') == 'android.widget.ListView']), 1)
        self.assertEqual(self.status('amazon_2065_scrolled_results', scrolled), 'true')
        # The Green link is already above the viewport. The visible Black card
        # and ad must never substitute for the exact Green entry product.
        self.assertEqual(self.status('amazon_2065_scrolled_result_available', scrolled), 'false')
        self.assertFalse(prepare.color_result_is_visible(scrolled))
        self.assertEqual(self.status('amazon_2059_scrolled_results', scrolled), 'false')

    def test_child_waits_for_first_loaded_green_card_without_scrolling_it_away(self):
        loading = recorded('amazon-taja-child-loading')
        ready = recorded('amazon-taja-child-loaded')
        worker, device = self.worker(2065, [loading, ready])
        with patch.object(prepare.time, 'sleep'):
            self.assertEqual(worker.reveal_color_result(loading), ready)
        self.assertEqual(device.capture.call_count, 2)
        device.execute_control.assert_not_called()
        device.execute.assert_not_called()
        self.assertTrue(all('color_result_loading_observe' in path for path in worker.report['captures']))

    def test_child_loading_wait_is_bounded_by_remaining_prepare_deadline(self):
        loading = recorded('amazon-taja-child-loading')
        worker, device = self.worker(2065, [loading, loading])
        clock = [0.0]
        worker.deadline = 10.0
        def elapse(_seconds):
            clock[0] += 5.0
        with patch.object(prepare.time, 'monotonic', side_effect=lambda: clock[0]), \
                patch.object(prepare.time, 'sleep', side_effect=elapse), \
                self.assertRaisesRegex(prepare.AmazonPreparationError, 'bounded observation'):
            worker.reveal_color_result(loading)
        self.assertEqual(clock[0], worker.deadline)
        self.assertEqual(device.capture.call_count, 1)
        device.execute_control.assert_not_called()
        device.execute.assert_not_called()

    def test_child_observes_known_empty_search_but_rejects_malformed_empty_viewport(self):
        def empty_search(root):
            search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
            for node in list(search):
                if len(node.get('resource-id', '')) == 36 or node.get('class') == 'android.widget.ListView':
                    search.remove(node)
        empty = changed('amazon-taja-child-loading', empty_search)
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'actual product cards'):
            prepare.color_result_is_visible(empty)
        ready = recorded('amazon-taja-child-loaded')
        worker, device = self.worker(2065, [ready])
        with patch.object(prepare.time, 'sleep'):
            self.assertEqual(worker.reveal_color_result(empty), ready)
        self.assertEqual(device.capture.call_count, 1)
        device.execute_control.assert_not_called()
        root = ET.fromstring(empty['xml'])
        next(n for n in root.iter('node') if n.get('resource-id') == 'search').set('bounds', '[0,0][0,0]')
        malformed = {**empty, 'xml': ET.tostring(root, encoding='unicode')}
        worker, device = self.worker(2065)
        with self.assertRaisesRegex(prepare.AmazonPreparationError, 'control bounds'):
            worker.reveal_color_result(malformed)
        device.capture.assert_not_called()
        device.execute_control.assert_not_called()

    def test_child_loading_wait_rejects_wrong_query_or_departed_document_before_action(self):
        loading = recorded('amazon-taja-child-loading')
        def dialog(root):
            ET.SubElement(root[0], 'node', {'package': prepare.PACKAGE, 'class': 'android.app.Dialog'})
        for wrong in (query_state('amazon-taja-child-loaded', 'notebook'),
                      recorded('amazon-home'), changed('amazon-taja-child-loaded', dialog)):
            worker, device = self.worker(2065, [wrong])
            with patch.object(prepare.time, 'sleep'), self.assertRaises(prepare.AmazonPreparationError):
                worker.reveal_color_result(loading)
            self.assertEqual(device.capture.call_count, 1)
            device.execute_control.assert_not_called()
            device.execute.assert_not_called()

    def test_child_ignores_nested_ad_list_but_rejects_two_direct_lists_even_when_empty(self):
        ad_root = ET.fromstring(recorded('amazon-taja-child-scrolled-ad')['xml'])
        ad_search = next(n for n in ad_root.iter('node') if n.get('resource-id') == 'search')
        nested = next(n for n in ad_search.iter('node')
                      if n.get('class') == 'android.widget.ListView' and n not in list(ad_search))
        def add_ad(root):
            search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
            wrapper = ET.SubElement(search, 'node', {'package': prepare.PACKAGE,
                'class': 'android.view.View', 'resource-id': 'CardInstanceSponsored',
                'displayed': 'true', 'enabled': 'true', 'bounds': '[7,1300][1073,2000]'})
            wrapper.append(deepcopy(nested))
        ad_state = changed('amazon-taja-child-loaded', add_ad)
        self.assertEqual(self.status('amazon_2065_result_available', ad_state), 'true')
        self.assertEqual(self.status('amazon_2065_scrolled_results', ad_state), 'true')
        worker, device = self.worker(2065)
        self.assertEqual(worker.reveal_color_result(ad_state), ad_state)
        device.execute_control.assert_not_called()
        for empty in (False, True):
            def duplicate_list(root):
                search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
                duplicate = deepcopy(next(n for n in search if n.get('class') == 'android.widget.ListView'))
                if empty:
                    for child in list(duplicate):
                        duplicate.remove(child)
                search.append(duplicate)
            state = changed('amazon-taja-list-card-alias', duplicate_list)
            for check in ('result_available', 'scrolled_results', 'scrolled_result_available'):
                self.assertEqual(self.status('amazon_2065_' + check, state), 'false')
            worker, device = self.worker(2065)
            with self.assertRaisesRegex(prepare.AmazonPreparationError, 'actual product list'):
                worker.reveal_color_result(state)
            device.capture.assert_not_called()
            device.execute_control.assert_not_called()

    def test_child_nested_uuid_card_cannot_supply_actual_result_identity(self):
        from scripts.amazon.contract import TAJA_GREEN_RESULT_SPEC
        for fixture in ('amazon-taja-direct-cards', 'amazon-taja-list-card-alias'):
            def wrap_green_card(root):
                search = next(n for n in root.iter('node') if n.get('resource-id') == 'search')
                lists = [n for n in search if n.get('class') == 'android.widget.ListView']
                container = lists[0] if lists else search
                card = next(n for n in container if len(n.get('resource-id', '')) == 36
                            and any(c.get('content-desc') == TAJA_GREEN_RESULT_SPEC for c in n.iter('node')))
                container.remove(card)
                wrapper = ET.SubElement(container, 'node', {'package': prepare.PACKAGE,
                    'class': 'android.view.View', 'resource-id': 'CardInstanceUnrecognized',
                    'displayed': 'true', 'enabled': 'true', 'bounds': card.get('bounds')})
                wrapper.append(card)
            state = changed(fixture, wrap_green_card)
            self.assertEqual(self.status('amazon_2065_result_available', state), 'false')
            self.assertEqual(self.status('amazon_2065_scrolled_result_available', state), 'false')

    def test_references_have_correct_guards_targets_and_original_decision_budget(self):
        for row in self.records.values():
            for mode in ('no_takeover', 'takeover'):
                plan = json.loads((PROJECT_ROOT / f'scripts/amazon/reference/{row["task_id"]}-{mode}.json').read_text())
                validate_plan(plan)
                self.assertEqual(plan, instances.reference_plan(row, mode))
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertEqual(plan['steps'][1]['action']['input_text'], row['parameters']['query'])
                self.assertEqual(plan['steps'][2]['guards'][0]['selector']['equals']['text'], row['parameters']['query'])
                if mode == 'takeover': self.assertEqual(plan['scenario_id'], row['scenario_id'])
        plan = instances.reference_plan(self.records[2065], 'no_takeover')
        done = plan['steps'][-1]
        self.assertTrue(all(len(matching_nodes(recorded('amazon-taja-black')['xml'], g['selector'])) == g['count'] for g in done['guards']))
        self.assertFalse(all(len(matching_nodes(recorded('amazon-taja-pink')['xml'], g['selector'])) == g['count'] for g in done['guards']))


if __name__ == '__main__':
    unittest.main()
