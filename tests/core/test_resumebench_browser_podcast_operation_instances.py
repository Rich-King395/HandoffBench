"""Operation-template children retain their own evidence, checkpoint and budget."""
from copy import deepcopy
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.batch import lifecycle_apps
from resumebench.core import instances
from resumebench.core.config import ConfigError, _private_app_evidence_binding, _ui_check_reference
from resumebench.core.replay_checkpoint import ReplayCheckpointConfigError, validate_replay_checkpoint
from resumebench.evaluation.checks import Checker
from tests.core import test_resumebench_browser_podcast_operations as seeds
from tests.integration import test_resumebench_browser_podcast_boundaries as boundaries

FIXTURE = Path(__file__).parent / 'fixtures/browser_podcast_operation_instances.json'
SOURCES = {2094: 2090, 2095: 2091, 2096: 2092, 2097: 2093}


def contract(task_id, checkpoint=False):
    task, scenario, checker = seeds.contract(SOURCES[task_id], checkpoint)
    task['id'] = scenario['task_id'] = task_id
    rules = deepcopy(checker.config)
    for rule in rules['checks'].values():
        if 'task_id' in rule:
            rule['task_id'] = task_id
    return task, scenario, Checker(rules)


class OperationInstanceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / 'instances.json'
        self.path.write_bytes(FIXTURE.read_bytes())
        self.sidecar = patch.object(instances, 'INSTANCE_PATH', self.path)
        self.sidecar.start()
        importlib.reload(lifecycle_apps)
        self.addCleanup(self.restore_sidecar)

    def restore_sidecar(self):
        self.sidecar.stop()
        importlib.reload(lifecycle_apps)

    def test_children_inherit_only_the_declared_operation_not_identity_or_parameters(self):
        digests = set()
        for tid, source in SOURCES.items():
            row = instances.get_instance(tid)
            metadata = instances.instance_metadata(tid)
            self.assertEqual(instances.source_task_id(tid), source)
            self.assertEqual(metadata['template_id'], instances.SEED_TEMPLATE_IDS[source])
            self.assertEqual(metadata['parameters_sha256'], instances.semantic_digest(row['parameters']))
            self.assertEqual(row['task_id'], tid)
            self.assertNotEqual(row['scenario_id'], row['source_scenario_id'])
            self.assertIsNone(instances.get_instance(source))
            self.assertIsNone(instances.instance_metadata(source)['parameters_sha256'])
            digests.add(metadata['parameters_sha256'])
        self.assertEqual(len(digests), 4)

    def test_seed_alias_chained_source_and_wrong_operation_cannot_be_declared(self):
        original = json.loads(FIXTURE.read_text())
        mutations = (
            lambda row: row.update(task_id=2090),
            lambda row: row.update(task_id=2082),
            lambda row: row.update(source_task_id=2094),
            lambda row: row.update(source_task_id=2091),
            lambda row: row.update(template_id='chrome.save_bookmark.v1'),
            lambda row: row.update(app='de.danoeh.antennapod'),
            lambda row: row.update(source_scenario_id='chrome_2082_inspect_other_tab'),
        )
        for mutate in mutations:
            altered = deepcopy(original)
            row = altered['instances'][0]
            mutate(row)
            if row['task_id'] != 2094:
                row['scenario_id'] = row['scenario_id'].replace('2094', str(row['task_id']))
                row['parameters']['proposed_scenario_id'] = row['scenario_id']
            self.path.write_text(json.dumps(altered))
            with self.subTest(row=row), self.assertRaises(instances.InstanceError):
                instances.load_instances()
        self.path.write_text(json.dumps(original))

    def test_private_guards_require_child_identity_and_do_not_borrow_source_evidence(self):
        for tid, source in SOURCES.items():
            task, _, checker = contract(tid)
            _private_app_evidence_binding(task, checker, ['initial', 'goal', 'boundary'])
            _ui_check_reference('boundary', checker, 'child boundary')
            for foreign in (source, next(other for other in SOURCES if other != tid)):
                altered = deepcopy(checker.config)
                altered['checks']['boundary']['task_id'] = foreign
                with self.subTest(tid=tid, foreign=foreign), self.assertRaises((ConfigError, ValueError)):
                    _private_app_evidence_binding(task, Checker(altered), ['boundary'])

    def test_inverse_progress_checkpoints_are_valid_only_for_their_declared_child_operations(self):
        for tid, kind in ((2095, 'archived_checkpoint'), (2097, 'checkpoint')):
            task, scenario, checker = contract(tid, checkpoint=True)
            self.assertEqual(checker.config['checks']['checkpoint']['kind'], kind)
            self.assertEqual(validate_replay_checkpoint(scenario, task, checker), 'checkpoint')
            _ui_check_reference('checkpoint', checker, 'child replay entry')
            for foreign in (SOURCES[tid], 2094 if tid == 2095 else 2096):
                for name in ('initial', 'goal', 'boundary', 'checkpoint'):
                    altered = deepcopy(checker.config)
                    altered['checks'][name]['task_id'] = foreign
                    with self.subTest(tid=tid, foreign=foreign, check=name), self.assertRaises((ReplayCheckpointConfigError, ValueError)):
                        validate_replay_checkpoint(scenario, task, Checker(altered))

    def test_replay_progress_cannot_replace_an_initial_or_a_success_rule(self):
        for tid in (2095, 2097):
            task, scenario, checker = contract(tid, checkpoint=True)
            for name in ('initial', 'goal'):
                altered = deepcopy(checker.config)
                altered['checks'][name]['kind'] = altered['checks']['checkpoint']['kind']
                with self.subTest(tid=tid, check=name), self.assertRaises(ConfigError):
                    _private_app_evidence_binding(task, Checker(altered), ['initial', 'goal'])
            scenario['resume_checks'] = ['checkpoint']
            with self.assertRaises(ReplayCheckpointConfigError):
                validate_replay_checkpoint(scenario, task, checker)
            with self.assertRaises(ConfigError):
                _private_app_evidence_binding(task, checker, ['checkpoint'], resume=True)

    def test_ui_only_or_mismatched_visible_entry_cannot_impersonate_checkpoint(self):
        for tid in (2095, 2097):
            task, scenario, checker = contract(tid, checkpoint=True)
            for mutation in (lambda rules: rules.update(checkpoint=deepcopy(rules['entry_ui'])),
                             lambda rules: rules['boundary'].update(ui_check='other_ui'),
                             lambda rules: rules['entry_ui'].update(package='wrong.app')):
                altered = deepcopy(checker.config)
                mutation(altered['checks'])
                with self.subTest(tid=tid), self.assertRaises((ReplayCheckpointConfigError, ValueError)):
                    validate_replay_checkpoint(scenario, task, Checker(altered))

    def test_child_private_rows_and_takeover_do_not_leak_or_grant_an_extra_decision(self):
        for tid in SOURCES:
            for exhausted in (False, True):
                result, agent = boundaries.NewAppObservationBoundaryTests.run_with_takeover(self, tid, exhaust=exhausted)
                with self.subTest(tid=tid, exhausted=exhausted):
                    self.assertEqual(result['task_success'], not exhausted)
                    self.assertEqual(len(agent.requests), 20 if exhausted else 2)
                    if exhausted:
                        self.assertEqual(result['termination_reason'], 'budget_exhausted')
                        self.assertEqual(result['counts']['decisions'], {'task': 0, 'prefix': 1, 'resume': 19})

    def test_child_lifecycle_preserves_real_id_manifest_and_requested_start(self):
        for tid in SOURCES:
            app = 'chrome' if tid in (2094, 2095) else 'antennapod'
            for state in ('baseline', 'entry', 'checkpoint'):
                args, actual = lifecycle_apps.helper_command(tid, state=state, scenario_id='owned_scenario',
                    manifest=None, initialize=True, device='emulator-5998', adb='adb',
                    appium_url='http://localhost:1', tasks_config='tasks.json', output=Path('/tmp/child-instance'), python='python')
                self.assertIn(f'scripts/{app}/prepare.py', args[1])
                self.assertEqual(args[args.index('--task-id') + 1], str(tid))
                self.assertEqual(args[args.index('--state') + 1], state)
                self.assertEqual(actual, state)
                self.assertIn('--manifest', args)
                self.assertIn('--seed-owned-bookmarks' if app == 'chrome' else '--seed-owned-feed', args)
                self.assertNotIn('--reset-owned-files', args)
        with self.assertRaises(lifecycle_apps.LifecycleError):
            lifecycle_apps.helper_path(9999)


if __name__ == '__main__':
    unittest.main()
