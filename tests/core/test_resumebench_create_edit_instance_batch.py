"""Creation/edit parameter release keeps identity, scope and takeover boundaries."""
import argparse
from pathlib import Path
import unittest
from resumebench.core.instances import get_instance, instance_metadata
from resumebench.environments.baseline import profile_contract
from resumebench.batch import lifecycle_apps, lifecycle_legacy
from tests.paths import PROJECT_ROOT
import json

SOURCES = {2122: 2012, 2123: 2012, 2124: 2002, 2125: 2004,
           2126: 2001, 2127: 2005, 2128: 2003, 2129: 2006}


class CreateEditBatchIntegrationTests(unittest.TestCase):
    def test_explicit_seven_template_inheritance_and_legacy_report_identity(self):
        for tid, source in SOURCES.items():
            record = get_instance(tid)
            self.assertEqual(record['source_task_id'], source)
            self.assertEqual(record['template_id'], f'task_{source}.v1')
            self.assertEqual(instance_metadata(source), {'template_id': f'task_{source}.v1',
                'source_task_id': source, 'parameters_sha256': None})
            self.assertNotEqual(instance_metadata(tid)['parameters_sha256'], None)

    def test_new_instances_require_new_baseline_scope(self):
        old = set(profile_contract('catalog_v5')['allowed_task_ids'])
        new = set(profile_contract('catalog_v6')['allowed_task_ids'])
        self.assertEqual(new - old, set(SOURCES))
        self.assertTrue(old.isdisjoint(SOURCES))

    def test_batch_routes_and_preparation_flags_use_real_identity(self):
        for tid, source in SOURCES.items():
            module = lifecycle_apps if source == 2012 else lifecycle_legacy
            self.assertTrue(module.helper_path(tid).is_file())
            if module is lifecycle_legacy:
                args = argparse.Namespace(task_id=tid, phase='prepare', state='baseline', scenario=None,
                    device='emulator-test', adb='adb', appium_url='http://localhost', tasks_config='tasks.json')
                argv = module.helper_arguments(args, None, Path('out'))
                self.assertEqual(argv[argv.index('--task-id')+1], str(tid))
                if source == 2004:
                    self.assertIn('--seed-test-contact', argv)
                if source in (2003, 2006):
                    self.assertIn('--seed-local-calendar', argv)

    def test_all_reference_paths_fit_shared_budget_and_bind_correct_scenario(self):
        from resumebench.agents.reference import validate_plan
        for tid, source in SOURCES.items():
            module = lifecycle_apps if source == 2012 else lifecycle_legacy
            for mode in ('no_takeover','takeover'):
                path = module.helper_path(tid).parent / 'reference' / f'{tid}-{mode}.json'
                plan = json.loads(path.read_text()); validate_plan(plan)
                self.assertEqual(plan['task_id'], tid)
                self.assertLessEqual(len(plan['steps']),20)
                self.assertEqual(plan.get('scenario_id'), get_instance(tid)['scenario_id'] if mode=='takeover' else None)

if __name__ == '__main__':
    unittest.main()
