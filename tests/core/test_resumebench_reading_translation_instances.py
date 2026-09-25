"""Reading/translation children keep real identities across suite and runner boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
import yaml
from unittest.mock import patch

from resumebench.batch import lifecycle_apps
from resumebench.core import instances
from resumebench.core.config import ConfigError, load_suite, _private_app_evidence_binding
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.core.runner import RunRecorder, run_task
from resumebench.paths import CONFIG_DIR
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice

SOURCES = {2114: 2098, 2115: 2099, 2116: 2100, 2117: 2101,
           2130: 2106, 2131: 2107, 2132: 2108, 2133: 2109}


def app_for(task_id):
    return ('readera', 'org.readera') if SOURCES[task_id] in (2098, 2099, 2106, 2107) else ('translate', 'com.google.android.apps.translate')


class ReadingTranslationInstanceIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = {tid: instances.get_instance(tid) for tid in SOURCES}
        if any(record is None for record in cls.records.values()):
            raise AssertionError('Selected reading/translation parameter instances must be formally registered')
        cls.normal = load_suite(CONFIG_DIR / 'tasks.json', mode='no_takeover')
        cls.takeover = load_suite(CONFIG_DIR / 'tasks.json', mode='takeover',
            scenario_id=cls.records[2114]['scenario_id'], include_all_scenarios=True)

    def test_formal_suite_loads_both_modes_and_checkpoint_keeps_real_child_identity(self):
        for tid, source in SOURCES.items():
            normal = next(row for row in self.normal['tasks'] if row['id'] == tid)
            task = next(row for row in self.takeover['tasks'] if row['id'] == tid)
            scenario = self.takeover['all_scenarios'][self.records[tid]['scenario_id']]
            checker = self.takeover['checks']
            self.assertEqual(normal, task)
            self.assertEqual(instances.source_task_id(tid), source)
            self.assertEqual(scenario['task_id'], tid)
            self.assertEqual(validate_replay_checkpoint(scenario, task, checker), scenario['replay_initial_check'])
            names = [task['preparation']['initial_check'], task['rule_key'], scenario['entry_check']]
            _private_app_evidence_binding(task, checker, names)
            for name in names:
                self.assertEqual(checker.config['checks'][name]['task_id'], tid)
            _private_app_evidence_binding(task, checker, scenario['resume_checks'], resume=True)

    def test_prepare_route_keeps_child_id_state_and_independent_manifest(self):
        for tid in SOURCES:
            app, _ = app_for(tid)
            self.assertEqual(lifecycle_apps.helper_path(tid).parent.name, app)
            for state in ('baseline', 'entry', 'checkpoint'):
                argv, actual = lifecycle_apps.helper_command(tid, state=state,
                    scenario_id=self.records[tid]['scenario_id'], manifest=None, initialize=True,
                    device='emulator-test', adb='adb', appium_url='http://localhost:1',
                    tasks_config='tasks.json', output=Path('/tmp/reading-instance-test') / str(tid) / 'prepare', python='python')
                self.assertEqual(argv[argv.index('--task-id') + 1], str(tid))
                self.assertEqual(argv[argv.index('--state') + 1], state)
                self.assertEqual(actual, state)
                self.assertIn('--seed-owned-documents' if app == 'readera' else '--seed-owned-phrases', argv)
                manifest = Path(argv[argv.index('--manifest') + 1])
                self.assertEqual(manifest.parent.name, str(tid))
                self.assertNotIn('--reset-owned-files', argv)

    def test_changed_sidecar_or_derived_task_rejected_before_device_use(self):
        filenames = ('tasks.json', 'checks.yaml', 'instances.json', 'suite_bindings.json')
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for filename in filenames:
                shutil.copyfile(CONFIG_DIR / filename, folder / filename)
            # Keep the negative fixture small: each instance binding seals only
            # its own namespace, so unrelated catalog entries are unnecessary.
            tasks = json.loads((folder / 'tasks.json').read_text())
            tasks['tasks'] = [row for row in tasks['tasks'] if row['id'] in SOURCES]
            (folder / 'tasks.json').write_text(json.dumps(tasks))
            checks = yaml.safe_load((folder / 'checks.yaml').read_text())
            checks['checks'] = {key: value for key, value in checks['checks'].items()
                if any(key.startswith(f'{app_for(tid)[0]}_{tid}_') for tid in SOURCES)}
            (folder / 'checks.yaml').write_text(yaml.safe_dump(checks))
            original_sidecar = json.loads((folder / 'instances.json').read_text())
            for tid in SOURCES:
                changed = deepcopy(original_sidecar)
                record = next(row for row in changed['instances'] if row['task_id'] == tid)
                record['parameters']['regression_unrendered_parameter'] = True
                (folder / 'instances.json').write_text(json.dumps(changed))
                with self.subTest(tid=tid), self.assertRaises(ConfigError):
                    load_suite(folder / 'tasks.json', mode='no_takeover')
            (folder / 'instances.json').write_text(json.dumps(original_sidecar))
            original_tasks = json.loads((folder / 'tasks.json').read_text())
            for tid in SOURCES:
                changed = deepcopy(original_tasks)
                next(row for row in changed['tasks'] if row['id'] == tid)['description'] += ' stale derived text'
                (folder / 'tasks.json').write_text(json.dumps(changed))
                with self.subTest(tid=tid), self.assertRaises(ConfigError):
                    load_suite(folder / 'tasks.json', mode='no_takeover')

    def test_non_agent_captures_collect_real_task_but_agent_observation_stays_public(self):
        for tid in SOURCES:
            app, package = app_for(tid)
            key = app + '_snapshot'
            device = FakeDevice(); device.adb_path, device.serial = 'adb', 'emulator-test'
            with tempfile.TemporaryDirectory() as tmp, patch(
                    f'resumebench.evaluation.apps.{app}.read_{app}_snapshot',
                    return_value={'status': 'ok', 'task_id': tid, 'secret': 'PRIVATE_INSTANCE_INVENTORY'}) as reader:
                folder = Path(tmp) / 'run'
                recorder = RunRecorder(folder, task_app=package, task_id=tid)
                for actor in ('evaluator', 'user'):
                    state = recorder.capture(device, actor=actor, phase='boundary')
                    self.assertEqual(state[key]['task_id'], tid)
                    self.assertEqual(reader.call_args.args[2], tid)
                count = reader.call_count
                agent_state = recorder.capture(device, actor='agent', phase='resume')
                self.assertEqual(reader.call_count, count)
                self.assertNotIn(key, agent_state)
                self.assertEqual(len(list(folder.glob(f'private/*/{key}.json'))), 2)
                self.assertFalse(list(folder.glob(f'observations/*/{key}.json')))
                task = next(row for row in self.normal['tasks'] if row['id'] == tid)
                state = recorder.verification_evidence(device, self.normal['checks'], [task['rule_key']], {}, phase='terminal')
                self.assertEqual(state[key]['task_id'], tid)
                self.assertEqual(reader.call_args.args[2], tid)

    def test_takeover_trace_keeps_agent_history_without_private_rows_or_script_actions(self):
        for tid in SOURCES:
            app, package = app_for(tid)
            task = {'id': tid, 'app': package, 'description': 'Public instance goal',
                    'rule_key': 'goal', 'environment': {'width': 1080, 'height': 2400},
                    'preparation': {'initial_check': 'initial'}}
            scenario = {'id': 'PRIVATE_SCENARIO', 'task_id': tid, 'entry_check': 'entry',
                        'flow_id': 'PRIVATE_FLOW', 'resume_checks': ['resume'],
                        'prefix_max_decisions': 20, 'resume_max_decisions': 20}
            flow = {'timeout_seconds': 10, 'before_check': 'entry', 'after_check': 'handoff',
                    'initial_state': 'entry', 'max_transitions': 1,
                    'locators': {'PRIVATE_CONTROL': {'by': 'id', 'value': 'PRIVATE_BUTTON'}},
                    'states': {'entry': {'check': 'entry', 'action': {'op': 'click', 'target': 'PRIVATE_CONTROL'}, 'next': 'handoff'},
                               'handoff': {'check': 'handoff', 'terminal': True}}}
            device = FakeDevice('start', ['entry', 'handoff'])
            device.adb_path, device.serial = 'adb', 'emulator-test'
            agent = FakeAgent([{'action': 'back', 'reason': 'public_before_takeover'}, {'action': 'done'}])
            checker = FakeChecker({('entry', 'entry'): 'true', ('handoff', 'handoff'): 'true',
                                   ('goal', 'handoff'): 'true', ('resume', 'handoff'): 'true'})
            with tempfile.TemporaryDirectory() as tmp, patch(
                    f'resumebench.evaluation.apps.{app}.read_{app}_snapshot',
                    return_value={'status': 'ok', 'secret': 'PRIVATE_INSTANCE_INVENTORY'}) as reader:
                directory = Path(tmp) / 'run'
                result = run_task(task=task, mode='takeover', device=device, agent=agent,
                    checker=checker, scenario=scenario, flow=flow, run_dir=directory, settle_seconds=0)
                self.assertTrue(reader.called)
                self.assertTrue(all(call.args[2] == tid for call in reader.call_args_list))
                self.assertTrue(result['task_success'])
                self.assertEqual(result['takeover_status'], 'VALID')
                self.assertNotIn('PRIVATE_', (directory / 'agent_trace.jsonl').read_text())
                self.assertNotIn('PRIVATE_', repr(agent.requests))
                self.assertIn('public_before_takeover', repr(agent.requests[1]['history']))
                self.assertEqual(set(agent.requests[1]['observation']), {'xml', 'screenshot', 'width', 'height'})
                self.assertEqual(len(agent.requests), 2)


if __name__ == '__main__':
    unittest.main()
