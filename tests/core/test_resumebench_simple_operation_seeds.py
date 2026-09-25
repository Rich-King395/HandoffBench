"""New operation seeds retain their own identity across batch and reference APIs."""
import json
from pathlib import Path
import tempfile
import unittest

from resumebench.agents.reference import validate_plan
from resumebench.batch import lifecycle_apps
from resumebench.core.instances import get_instance, instance_metadata, load_instances, InstanceError
from resumebench.environments.baseline import profile_contract
from tests.paths import PROJECT_ROOT

SEEDS = {
    2142: ('markor', 'markor.rename_note.v1'),
    2143: ('filemanager', 'filemanager.create_directory.v1'),
    2144: ('filemanager', 'filemanager.copy_file.v1'),
    2145: ('gallery', 'gallery.trash_image.v1'),
}


class SimpleOperationSeedTests(unittest.TestCase):
    def test_new_operations_are_seeds_not_parameter_aliases(self):
        for tid, (_, template) in SEEDS.items():
            with self.subTest(task_id=tid):
                self.assertIsNone(get_instance(tid))
                self.assertEqual(instance_metadata(tid), {
                    'template_id': template, 'source_task_id': tid, 'parameters_sha256': None})
                row = get_instance(2036)
                row['task_id'] = tid
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / 'instances.json'
                    path.write_text(json.dumps({'version': 1, 'instances': [row]}))
                    with self.assertRaises(InstanceError):
                        load_instances(path)

    def test_normal_and_entry_routes_prepare_real_task_identity(self):
        for tid, (app, _) in SEEDS.items():
            reference = json.loads((PROJECT_ROOT / f'scripts/{app}/reference/{tid}-takeover.json').read_text())
            for state in ('baseline', 'entry'):
                with self.subTest(task_id=tid, state=state):
                    path = lifecycle_apps.helper_path(tid, reference['scenario_id'], state)
                    self.assertEqual(path, PROJECT_ROOT / f'scripts/{app}/prepare.py')
                    self.assertTrue(path.is_file())
                    argv, prepared_state = lifecycle_apps.helper_command(tid,
                        state=state, scenario_id=reference['scenario_id'], manifest=None,
                        initialize=True, device='emulator-test', adb='adb', appium_url='http://localhost',
                        tasks_config='tasks.json', output='out', python='python')
                    self.assertEqual(argv[argv.index('--task-id') + 1], str(tid))
                    self.assertEqual(argv[argv.index('--state') + 1], state)
                    self.assertEqual(prepared_state, state)
                    self.assertEqual(argv[argv.index('--tasks-config') + 1], 'tasks.json')
                    self.assertNotIn('--reset-owned-files', argv)

    def test_reference_modes_bind_same_task_and_fit_shared_twenty_decisions(self):
        for tid, (app, _) in SEEDS.items():
            for mode in ('no_takeover', 'takeover'):
                with self.subTest(task_id=tid, mode=mode):
                    plan = json.loads((PROJECT_ROOT / f'scripts/{app}/reference/{tid}-{mode}.json').read_text())
                    validate_plan(plan)
                    self.assertEqual((plan['task_id'], plan['mode']), (tid, mode))
                    self.assertLessEqual(len(plan['steps']), 20)
                    self.assertEqual(bool(plan.get('scenario_id')), mode == 'takeover')
                    self.assertEqual(plan['steps'][-1]['action']['action'], 'done')

    def test_new_seeds_only_enter_new_catalog_version(self):
        old = set(profile_contract('catalog_v7')['allowed_task_ids'])
        new = set(profile_contract('catalog_v8')['allowed_task_ids'])
        self.assertEqual(new - old, set(SEEDS))
        self.assertTrue(old.isdisjoint(SEEDS))


if __name__ == '__main__':
    unittest.main()
