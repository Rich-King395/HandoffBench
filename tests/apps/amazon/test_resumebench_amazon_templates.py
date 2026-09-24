"""New Amazon templates preserve identity, actual selection and preparation scope."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import yaml

from resumebench.agents.reference import validate_plan
from resumebench.core.config import load_suite
from scripts.amazon import prepare
from scripts.amazon.contract import TAJA_PINK_TITLE, TAJA_COLOR_QUERY, TAJA_GREEN_RESULT_SPEC
from tests.apps.amazon.test_resumebench_amazon_evidence import recorded, changed
from tests.paths import PROJECT_ROOT


class AmazonTemplateContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(PROJECT_ROOT / 'resumebench/configs/tasks.json', mode='no_takeover')
        cls.checker = suite['checks']
        cls.tasks = {t['id']:t for t in suite['tasks'] if t['id'] in (2058,2059)}
        cls.locators = yaml.safe_load((PROJECT_ROOT/'resumebench/configs/locators.yaml').read_text())['locators']

    def status(self, name, fixture):
        return self.checker.check(name, recorded(fixture) if isinstance(fixture,str) else fixture)['status']

    def test_templates_are_registered_with_same_home_and_twenty_step_paths(self):
        self.assertEqual(set(self.tasks), {2058,2059})
        for task in self.tasks:
            self.assertEqual(self.status(f'amazon_{task}_initial','amazon-home'),'true')
            self.assertEqual(self.status(f'amazon_{task}_entry','amazon-home'),'false')
            for mode in ('no_takeover','takeover'):
                plan=json.loads((PROJECT_ROOT/f'scripts/amazon/reference/{task}-{mode}.json').read_text())
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']),20)

    def test_brand_entry_requires_exact_single_applied_mead(self):
        for fixture, status in [('amazon-brands-mead','true'),('amazon-brands-five-star','false'),
                                ('amazon-brands-unselected','false'),('amazon-brands-mead-results','false')]:
            self.assertEqual(self.status('amazon_2058_entry',fixture),status)

    def test_brand_handoff_intermediate_proves_five_star(self):
        self.assertEqual(self.status('amazon_brands_five_star','amazon-brands-five-star'),'true')
        self.assertEqual(self.status('amazon_brands_five_star','amazon-brands-mead'),'false')

    def test_color_checks_use_title_and_radio_not_stale_accessibility_summary(self):
        self.assertIn('Selected Color is A-Green.',recorded('amazon-taja-pink')['xml'])
        for fixture, status in [('amazon-taja-pink','true'),('amazon-taja-pink-restored','true'),
                                ('amazon-taja-black','false'),('amazon-alternate-taja','false'),
                                ('amazon-taja-pink-updating','false'),('amazon-taja-short-query-pink-updating','false')]:
            self.assertEqual(self.status('amazon_2059_goal',fixture),status)

    def test_pink_option_on_wrong_product_is_not_success(self):
        def wrong_product(root):
            for node in root.iter('node'):
                if node.get('text')==TAJA_PINK_TITLE:node.set('text','A different notebook')
        self.assertEqual(self.status('amazon_2059_goal',changed('amazon-taja-pink',wrong_product)),'false')

    def test_two_selected_color_radios_are_rejected(self):
        def two(root):
            for node in root.iter('node'):
                if node.get('class')=='android.widget.RadioButton' and node.get('text')=='C-Black':node.set('checked','true')
        self.assertEqual(self.status('amazon_2059_goal',changed('amazon-taja-pink',two)),'false')

    def test_delivery_normalization_only_dismisses_known_notice_then_returns_home(self):
        with tempfile.TemporaryDirectory() as directory:
            device=Mock();device.execute_control.return_value={'success':True}
            report={}; worker=prepare.AmazonPreparer(device,self.checker,self.locators,self.tasks[2059],directory,report)
            worker.search_taja_color_product=Mock(return_value=recorded('amazon-taja-short-query-results'))
            worker.reveal_color_result=Mock(return_value=recorded('amazon-taja-short-query-results'))
            worker.wait=Mock(side_effect=[recorded('amazon-taja-delivery-notice'),
                                         recorded('amazon-alternate-taja'),recorded('amazon-home')])
            result=worker.normalize_color_delivery_notice()
        self.assertEqual(self.status('amazon_2059_initial',result),'true')
        self.assertEqual([a['action']['op'] for a in report['actions']],['click','click','click'])
        targets=[a['action']['target'] for a in report['actions']]
        self.assertEqual(targets,[self.locators['amazon_2059_green_result'],self.locators['amazon_delivery_dismiss'],self.locators['amazon_home_tab']])
        self.assertFalse(report['delivery_notice_normalization']['target_color_selected'])
        device.close.assert_not_called()

    def test_unrecognized_delivery_message_is_not_dismissed(self):
        def unknown(root):
            for node in root.iter('node'):
                if node.get('resource-id')==prepare.PREFIX+'glow_toaster_text':node.set('text','Unknown regional prompt')
        with tempfile.TemporaryDirectory() as directory:
            device=Mock();device.execute_control.return_value={'success':True}
            report={};worker=prepare.AmazonPreparer(device,self.checker,self.locators,self.tasks[2059],directory,report)
            worker.search_taja_color_product=Mock(return_value=recorded('amazon-taja-short-query-results'))
            worker.reveal_color_result=Mock(return_value=recorded('amazon-taja-short-query-results'))
            worker.wait=Mock(side_effect=[changed('amazon-taja-delivery-notice',unknown)])
            with self.assertRaisesRegex(prepare.AmazonPreparationError,'Unrecognized delivery'):
                worker.normalize_color_delivery_notice()
        self.assertEqual(len(report['actions']),1)
        self.assertEqual(report['actions'][0]['action']['target'],self.locators['amazon_2059_green_result'])

    def test_color_query_selects_exact_green_card_not_unrelated_sponsored_results(self):
        self.assertEqual(self.status('amazon_2059_result_available','amazon-taja-short-query-results'),'true')
        self.assertEqual(self.status('amazon_2059_result_available','amazon-notebook-sponsored-no-taja'),'false')
        self.assertIn(TAJA_COLOR_QUERY,self.tasks[2059]['description'])
        for mode in ('no_takeover','takeover'):
            plan=json.loads((PROJECT_ROOT/f'scripts/amazon/reference/2059-{mode}.json').read_text())
            self.assertEqual(plan['steps'][1]['action']['input_text'],TAJA_COLOR_QUERY)
            self.assertEqual(next(step for step in plan['steps'] if step['name']=='open_exact_taja_product')['selector']['equals']['content-desc'],TAJA_GREEN_RESULT_SPEC)

    def test_query_guards_keep_exact_input_and_reject_incomplete_or_old_queries(self):
        self.assertEqual(self.status('amazon_2059_editor','amazon-taja-short-query-editor'),'true')
        self.assertEqual(self.status('amazon_2059_editor','amazon-taja-long-query-incomplete'),'false')
        self.assertEqual(self.status('amazon_2059_results','amazon-taja-color-query-results'),'false')
        for mode in ('no_takeover','takeover'):
            plan=json.loads((PROJECT_ROOT/f'scripts/amazon/reference/2059-{mode}.json').read_text())
            self.assertEqual(len(plan['steps']),10 if mode=='no_takeover' else 11)
            self.assertEqual(plan['steps'][2]['guards'][0]['selector']['equals']['text'],TAJA_COLOR_QUERY)

    def test_color_result_identity_is_bound_to_the_same_product_card(self):
        def wrong_brand(root):
            card=next(n for n in root.iter('node') if len(n.get('resource-id',''))==36
                      and any(c.get('text')==TAJA_GREEN_RESULT_SPEC for c in n.iter('node')))
            for node in card.iter('node'):
                if node.get('text')=='Taja':node.set('text','Different brand')
        self.assertEqual(self.status('amazon_2059_result_available',changed('amazon-taja-short-query-results',wrong_brand)),'false')


if __name__=='__main__':
    unittest.main()
