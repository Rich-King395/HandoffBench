"""Exact creation, saved-prefix handoff and isolated fixture identity."""
from copy import deepcopy
import unittest
from pathlib import Path
import yaml
from resumebench.core.instances import get_instance
from resumebench.evaluation.checks import Checker
from resumebench.agents.reference import validate_plan
from scripts.file_fixture import instance_file_spec, FixtureError
from scripts.markor.create_instance_config import build, reference_plan
from tests.apps.markor.test_resumebench_markor_preparation import snapshot, page
from tests.paths import PROJECT_ROOT


class CreateInstancesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = [get_instance(t) for t in (2122, 2123)]
        base = {name: yaml.safe_load((PROJECT_ROOT / 'resumebench/configs' /
            (name + ('.json' if name == 'tasks' else '.yaml'))).read_text())
            for name in ('tasks', 'scenarios', 'flows', 'locators', 'checks', 'recipes')}
        cls.fragment = build(base, cls.records)
        cls.checker = Checker({'version': base['checks']['version'], 'checks': {**base['checks']['checks'], **cls.fragment['checks']}})

    def verdict(self, record, files, root=None, initial=True):
        tid, p = record['task_id'], record['parameters']
        state = {'xml': '<hierarchy/>', 'activity': [], 'android_files': snapshot(root or tid, files=files)}
        if initial:
            state['initial_android_files'] = snapshot(tid, files=p['initial_files'])
        return self.checker.check(f'markor_{tid}_goal', state)['status']

    def test_goal_rejects_partial_unsaved_duplicate_extra_and_damaged_protected(self):
        for record in self.records:
            p = record['parameters']
            self.assertEqual(self.verdict(record, p['goal_files']), 'true')
            wrong = [p['initial_files'], {**p['goal_files'], p['target_filename']: p['partial_text']},
                {**p['goal_files'], p['target_filename']: p['final_text'] + ' ' + p['remaining_text']},
                {**p['goal_files'], 'copy.txt': p['final_text']},
                {**p['goal_files'], p['protected_filename']: 'Changed'}]
            for files in wrong:
                with self.subTest(task=record['task_id'], files=files):
                    self.assertEqual(self.verdict(record, files), 'false')

    def test_wrong_root_and_missing_initial_evidence_rejected(self):
        for record in self.records:
            self.assertEqual(self.verdict(record, record['parameters']['goal_files'], root=2012), 'error')
            self.assertEqual(self.verdict(record, record['parameters']['goal_files'], initial=False), 'error')

    def test_contract_rejects_other_root_and_already_created_initial_state(self):
        for key, value in [('root', '/sdcard/ResumeBench/2012'), ('initial_files', {'shopping.txt': 'Buy milk.'}),
                           ('final_text', 'Wrong'), ('takeover_max_transitions', 5)]:
            record = deepcopy(self.records[0]);record['parameters'][key] = value
            with self.subTest(key=key), self.assertRaises(FixtureError):
                instance_file_spec(record, source_task_id=2012)

    def test_fixed_entry_bound_to_own_directory_and_missing_target(self):
        for record in self.records:
            tid,p=record['task_id'],record['parameters']
            self.assertEqual(self.checker.check(f'markor_{tid}_entry', page(tid, files=list(p['initial_files'])))['status'], 'true')
            self.assertEqual(self.checker.check(f'markor_{tid}_entry', page(tid, files=list(p['goal_files'])))['status'], 'false')
            self.assertEqual(self.checker.check(f'markor_{tid}_entry', page(2012, files=list(p['initial_files'])))['status'], 'false')

    def test_plain_text_dropdown_is_public_and_sets_exact_txt_extension(self):
        from resumebench.agents.reference import matching_nodes
        from xml.etree import ElementTree
        fixtures = Path(__file__).parent / 'fixtures'
        options = (fixtures / 'create-file-type-options.xml').read_text()
        selected = (fixtures / 'create-plain-text-dialog.xml').read_text()
        for record in self.records:
            plan = reference_plan(record, 'no_takeover')
            choice = next(step for step in plan['steps'] if step['name'] == 'choose_plain_text')
            self.assertEqual(len(matching_nodes(options, choice['selector'])), 1)
        ext = [n for n in ElementTree.fromstring(selected).iter()
               if n.get('resource-id') == 'net.gsantner.markor:id/new_file_dialog__ext']
        self.assertEqual(len(ext), 1)
        self.assertEqual(ext[0].get('text'), '.txt')

    def test_reference_paths_valid_shared_budget_and_only_missing_suffix_after_handoff(self):
        for record in self.records:
            for mode in ('no_takeover','takeover'):
                plan=reference_plan(record,mode);validate_plan(plan)
                self.assertLessEqual(len(plan['steps']),20)
                body=next(s for s in plan['steps'] if s['name']=='complete_body')
                self.assertEqual(body['action']['input_text'], record['parameters']['final_text'] if mode=='no_takeover' else ' '+record['parameters']['remaining_text'])

if __name__ == '__main__':
    unittest.main()
