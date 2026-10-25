"""Loop/Breezy source isolation, fixed replay binding and batch routing."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.batch import lifecycle_apps
from resumebench.core.config import ConfigError, _private_app_evidence_binding, _ui_check_reference
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.core.runner import RunRecorder, run_task
from resumebench.evaluation.checks import Checker, CheckConfigError
from scripts.loop.configuration import fragment as loop_fragment
from scripts.breezy.configuration import fragment as breezy_fragment
from tests.core.test_resumebench_runner import FakeAgent, FakeChecker, FakeDevice

APPS = {
    'loop': ('org.isoron.uhabits', (2102, 2103, 2110, 2111), loop_fragment),
    'breezy': ('org.breezyweather', (2104, 2105, 2112, 2113), breezy_fragment),
}


def documents(app, task_id):
    data = APPS[app][2]()
    task = next(row for row in data['tasks'] if row['id'] == task_id)
    declaration = next(row for row in data['scenarios'] if data['entries'][row['entry_id']]['task_id'] == task_id)
    entry = data['entries'][declaration['entry_id']]
    scenario = {**declaration, 'task_id': task_id, 'entry_check': entry['check']}
    return task, scenario, Checker({'version': 11, 'checks': data['checks']})


class HabitWeatherConfigurationTests(unittest.TestCase):
    def test_exact_task_source_package_environment_and_goal_kinds_are_bound(self):
        for app, (package, task_ids, _) in APPS.items():
            for tid in task_ids:
                task, scenario, checker = documents(app, tid)
                names = [task['preparation']['initial_check'], task['rule_key'], scenario['entry_check']]
                _private_app_evidence_binding(task, checker, names)
                for name in names:
                    altered = deepcopy(checker.config)
                    altered['checks'][name]['task_id'] = next(t for t in task_ids if t != tid)
                    with self.subTest(task=tid, check=name), self.assertRaises(ConfigError):
                        _private_app_evidence_binding(task, Checker(altered), names)
                bad_task = deepcopy(task)
                bad_task['environment']['app_version'] = 'unmeasured'
                with self.assertRaises(ConfigError):
                    _private_app_evidence_binding(bad_task, checker, names)
                altered = deepcopy(checker.config)
                altered['checks'][task['rule_key']]['kind'] = 'initial'
                with self.assertRaises(ConfigError):
                    _private_app_evidence_binding(task, Checker(altered), names)
                with self.assertRaises(ConfigError):
                    _private_app_evidence_binding(task, checker, [scenario['entry_check']], resume=True)
                altered = deepcopy(checker.config)
                altered['checks'][task['rule_key']]['source'] = 'android_breezy' if app == 'loop' else 'android_loop'
                with self.assertRaises(CheckConfigError):
                    Checker(altered)
                altered = deepcopy(checker.config)
                altered['checks'][task['rule_key']]['package'] = 'wrong.application'
                with self.assertRaises(CheckConfigError):
                    Checker(altered)

    def test_checkpoint_requires_exact_private_entry_and_never_recovery_kind(self):
        for app, (_, task_ids, _) in APPS.items():
            for tid in task_ids:
                task, scenario, checker = documents(app, tid)
                name = scenario['replay_initial_check']
                self.assertEqual(validate_replay_checkpoint(scenario, task, checker), name)
                _ui_check_reference(name, checker, 'entry')
                bad = deepcopy(scenario); bad['resume_checks'] = [name]
                with self.assertRaises(ValueError):
                    validate_replay_checkpoint(bad, task, checker)
                altered = deepcopy(checker.config)
                altered['checks'][name]['task_id'] = next(t for t in task_ids if t != tid)
                with self.assertRaises(ValueError):
                    validate_replay_checkpoint(scenario, task, Checker(altered))
                bad = deepcopy(scenario); bad['entry_check'] = task['preparation']['initial_check']
                with self.assertRaises(ValueError):
                    validate_replay_checkpoint(bad, task, checker)

    def test_sources_require_private_schema_version_eleven(self):
        for app, (_, task_ids, _) in APPS.items():
            _, _, checker = documents(app, task_ids[0])
            with self.assertRaises(CheckConfigError):
                Checker({**checker.config, 'version': 10})


class HabitWeatherRunnerTests(unittest.TestCase):
    def test_private_rows_and_takeover_never_enter_agent_requests_or_extend_budget(self):
        for app, (package, task_ids, _) in APPS.items():
            for tid in task_ids:
                for exhaust in (False, True):
                    task = {'id': tid, 'app': package, 'description': 'Public habit/weather goal',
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
                    device.adb_path, device.serial = 'fake-adb', 'emulator-test'
                    agent = FakeAgent([{'action': 'back', 'reason': 'public_action'}] +
                                      ([{'action': 'back'}] * 19 + [{'action': 'done'}] if exhaust else [{'action': 'done'}]))
                    checker = FakeChecker({('entry', 'entry'): 'true', ('handoff', 'handoff'): 'true',
                                           ('goal', 'handoff'): 'true', ('resume', 'handoff'): 'true'})
                    with tempfile.TemporaryDirectory() as tmp, patch(
                            f'resumebench.evaluation.apps.{app}.read_{app}_snapshot',
                            return_value={'status': 'ok', 'secret': 'PRIVATE_BUSINESS_ROWS'}) as reader:
                        directory = Path(tmp) / 'run'
                        result = run_task(task=task, mode='takeover', device=device, agent=agent, checker=checker,
                                          scenario=scenario, flow=flow, run_dir=directory, settle_seconds=0,
                                          max_decisions=20)
                        self.assertTrue(reader.called)
                        self.assertTrue(all(call.args[2] == tid for call in reader.call_args_list))
                        self.assertTrue(list(directory.glob(f'private/*/{app}_snapshot.json')))
                        self.assertFalse(list(directory.glob(f'observations/*/{app}_snapshot.json')))
                        trace = (directory / 'agent_trace.jsonl').read_text()
                        self.assertNotIn('PRIVATE_', trace)
                        self.assertNotIn('PRIVATE_', repr(agent.requests))
                    self.assertEqual(result['takeover_status'], 'VALID')
                    self.assertEqual(result['task_success'], not exhaust)
                    self.assertEqual(len(agent.requests), 20 if exhaust else 2)
                    self.assertIn('public_action', repr(agent.requests[1]['history']))
                    self.assertEqual(set(agent.requests[1]['observation']), {'xml', 'screenshot', 'width', 'height'})
                    if exhaust:
                        self.assertEqual(result['termination_reason'], 'budget_exhausted')
                        self.assertEqual(result['counts']['decisions'], {'task': 0, 'prefix': 1, 'resume': 19})

    def test_verification_refuses_mixed_or_inactive_identity_without_reading(self):
        for app, (package, task_ids, _) in APPS.items():
            task, _, checker = documents(app, task_ids[0])
            key = app + '_snapshot'
            device = FakeDevice(); device.adb_path, device.serial = 'fake-adb', 'emulator-test'
            first, second = [f'{app}_{tid}_goal' for tid in task_ids[:2]]
            for names, active_task, active_package in (([first, second], task_ids[0], package),
                                                       ([second], task_ids[0], package),
                                                       ([first], task_ids[0], 'wrong.application')):
                with tempfile.TemporaryDirectory() as tmp, patch(f'resumebench.evaluation.apps.{app}.read_{app}_snapshot') as reader:
                    recorder = RunRecorder(Path(tmp) / 'run', task_app=active_package, task_id=active_task)
                    state = recorder.verification_evidence(device, checker, names, {}, phase='terminal')
                    self.assertEqual(state[key]['status'], 'error')
                    reader.assert_not_called()

    def test_reader_failure_is_an_error_not_success_or_empty_inventory(self):
        for app, (package, task_ids, _) in APPS.items():
            task, _, checker = documents(app, task_ids[0])
            device = FakeDevice(); device.adb_path, device.serial = 'fake-adb', 'emulator-test'
            with tempfile.TemporaryDirectory() as tmp, patch(f'resumebench.evaluation.apps.{app}.read_{app}_snapshot',
                                                            side_effect=RuntimeError('PRIVATE_STORAGE_FAILURE')):
                recorder = RunRecorder(Path(tmp) / 'run', task_app=package, task_id=task_ids[0])
                state = recorder.verification_evidence(device, checker, [task['rule_key']], {}, phase='terminal')
                self.assertEqual(checker.check(task['rule_key'], state)['status'], 'error')
                self.assertNotIn('PRIVATE_STORAGE_FAILURE', repr(state))


class HabitWeatherLifecycleTests(unittest.TestCase):
    def test_helper_preserves_explicit_task_state_serial_manifest_and_seed_flag(self):
        for app, (_, task_ids, _) in APPS.items():
            for tid in task_ids:
                for state in ('baseline', 'entry', 'checkpoint'):
                    args, actual = lifecycle_apps.helper_command(tid, state=state, scenario_id='owned_scenario',
                        manifest=None, initialize=True, device='emulator-5558', adb='adb',
                        appium_url='http://127.0.0.1:4727', tasks_config='tasks.json',
                        output=Path('/tmp/habit-weather-test') / str(tid) / 'prepare', python='python3')
                    self.assertTrue(args[1].endswith(f'scripts/{app}/prepare.py'))
                    for flag, value in (('--task-id', str(tid)), ('--state', state), ('--device', 'emulator-5558'),
                                        ('--tasks-config', 'tasks.json')):
                        self.assertEqual(args[args.index(flag) + 1], value)
                    self.assertEqual(actual, state)
                    self.assertIn('--seed-owned-habits' if app == 'loop' else '--seed-owned-settings', args)
                    self.assertEqual(Path(args[args.index('--manifest') + 1]).parent.name, str(tid))
                    self.assertNotIn('--reset-owned-files', args)
                    with self.assertRaises(lifecycle_apps.LifecycleError):
                        lifecycle_apps.build_stage(tid, 'cleanup', state='clean', manifest='/tmp/ownership.json',
                                                   output=Path('/tmp/cleanup'), python='python3')

    def test_provenance_contains_all_new_preparation_modules(self):
        paths = {str(path) for path in lifecycle_apps.source_paths()}
        for app in APPS:
            for filename in ('prepare.py', 'configuration.py'):
                self.assertTrue(any(path.endswith(f'scripts/{app}/{filename}') for path in paths))

    def test_manifest_reuse_never_adds_seed_authorization_or_reset(self):
        for app, (_, task_ids, _) in APPS.items():
            for tid in task_ids:
                args, actual = lifecycle_apps.helper_command(tid, state='baseline', scenario_id=None,
                    manifest='/tmp/original-owned.json', initialize=False, device='emulator-5558',
                    adb='adb', appium_url='http://127.0.0.1:4727', tasks_config='tasks.json',
                    output=Path('/tmp/habit-weather-test') / str(tid) / 'prepare', python='python3')
                self.assertEqual(args[args.index('--manifest') + 1], '/tmp/original-owned.json')
                self.assertFalse(any(arg.startswith('--seed-') for arg in args))
                self.assertNotIn('--reset-owned-files', args)
                self.assertEqual(actual, 'baseline')


if __name__ == '__main__':
    unittest.main()
