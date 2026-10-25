"""Published online instances keep task identity across planning and execution.

All I/O is temporary host data and public fixture XML. These tests exercise
shared boundaries; they are not device acceptance or model runs.
"""
from collections import Counter
from copy import deepcopy
import importlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.core.config import ConfigError, _evidence_environment, load_suite
from resumebench.core.instances import get_instance
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.core.runner import run_task
from resumebench.evaluation.apps import youtube_evidence as youtube
from scripts import run_resumebench_acceptance as acceptance
from scripts import run_resumebench_batch as batch
from tests.apps.amazon.test_resumebench_amazon_evidence import recorded
from tests.apps.youtube.test_resumebench_youtube_evidence import snapshot
from tests.apps.youtube.test_resumebench_youtube_templates import page
from tests.cli.environment_fixtures import baseline_file
from tests.paths import PROJECT_ROOT

TASKS_CONFIG = PROJECT_ROOT / 'resumebench/configs/tasks.json'
CHILDREN = tuple(range(2062, 2070))
FILTER_READERS = (
    (2062, 'android_amazon_sort', 'amazon_evidence', 'read_amazon_sort'),
    (2063, 'android_amazon_sort', 'amazon_evidence', 'read_amazon_sort'),
    (2064, 'android_amazon_brand', 'amazon_brand_evidence', 'read_amazon_brand'),
    (2068, 'android_youtube_search_filter', 'youtube_filter_evidence', 'read_youtube_filter_snapshot'),
)


class FixtureDevice:
    adb_path, serial = 'host-only-adb', 'host-only-device'
    event_callback = None

    def __init__(self, state):
        self.state = deepcopy(state)

    def preflight(self, task):
        return {'serial': self.serial}

    def capture(self, directory, deadline=None):
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=False)
        state = {**deepcopy(self.state), 'width': 1080, 'height': 2400,
                 'screenshot': str(directory / 'public.png')}
        (directory / 'state.json').write_text(json.dumps(state))
        return state

    def execute(self, action, deadline=None):
        raise AssertionError('Integration fixture permits no device actions')


def speed_page(target):
    """Public selected-speed UI, independent of the generated check objects."""
    root = ET.Element('hierarchy')
    def node(resource=None, **attrs):
        attrs = {'package': youtube.PACKAGE, 'bounds': '[0,0][500,100]',
                 'enabled': 'true', 'displayed': 'true', **attrs}
        if resource is not None:
            attrs['resource-id'] = youtube.PREFIX + resource
        ET.SubElement(root, 'node', attrs)
    node('design_bottom_sheet')
    node('slider_seek_bar', **{'content-desc': f'{target:.2f}x'})
    node(**{'content-desc': '1.0, Normal, ', 'clickable': 'true'})
    node(**{'content-desc': str(target) + ', ', 'clickable': 'true'})
    return {'xml': ET.tostring(root, encoding='unicode'), 'activity': [youtube.ACTIVITY]}


class OnlineInstanceExecutionIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.normal = load_suite(TASKS_CONFIG, mode='no_takeover')
        cls.tasks = {task['id']: task for task in cls.normal['tasks']}
        missing = set(CHILDREN) - cls.tasks.keys()
        if missing:
            raise AssertionError(f'Formal online instance publication is missing: {sorted(missing)}')
        cls.speed_suites = {tid: load_suite(TASKS_CONFIG, mode='takeover',
            scenario_id=get_instance(tid)['scenario_id']) for tid in (2066, 2067)}

    def test_terminal_filter_readers_receive_child_id_and_never_feed_agent_input(self):
        for tid, source, module_name, reader_name in FILTER_READERS:
            with self.subTest(task_id=tid), tempfile.TemporaryDirectory() as temp:
                state = page('results') if tid == 2068 else recorded('amazon-sorted-results')
                device = FixtureDevice(state)
                agent = Mock(spec=["decide"])
                agent.decide.return_value = {'action': 'done'}
                marker = f'PRIVATE_INSTANCE_RECEIPT_{tid}'
                # A deliberate unavailable witness checks that the runner does
                # not infer success from visible results or the Agent's done.
                proof = {'status': 'error', 'reason': 'offline_witness_unavailable',
                         'task_id': tid, 'private_marker': marker}
                module = importlib.import_module('resumebench.evaluation.apps.' + module_name)
                with patch.object(module, reader_name, return_value=proof) as read:
                    result = run_task(task=self.tasks[tid], mode='no_takeover', device=device,
                        agent=agent, checker=self.normal['checks'], run_dir=Path(temp) / 'run',
                        settle_seconds=0)
                read.assert_called_once()
                self.assertIs(read.call_args.args[0], device)
                self.assertEqual(read.call_args.kwargs['task_id'], tid)
                self.assertTrue(Path(read.call_args.args[1]).is_relative_to(Path(temp) / 'run/private'))
                agent.decide.assert_called_once()
                visible, goal, history = agent.decide.call_args.args
                self.assertNotIn(source, visible)
                self.assertNotIn(marker, json.dumps((visible, goal, history)))
                self.assertEqual(result['termination_reason'], 'agent_done')
                self.assertEqual(result['evaluation_status'], 'error')
                self.assertIsNone(result['task_success'])
                self.assertEqual(sum(result['counts']['decisions'].values()), 1)
                run = Path(temp) / 'run'
                private_paths = list((run / 'private').rglob(source + '.json'))
                self.assertEqual(len(private_paths), 1)
                self.assertEqual(json.loads(private_paths[0].read_text()), proof)
                self.assertNotIn(marker, (run / 'agent_trace.jsonl').read_text())
                for public in (run / 'observations').rglob('*.json'):
                    self.assertNotIn(marker, public.read_text())

    def test_rule_bindings_reject_source_or_sibling_identity_even_with_same_app_and_environment(self):
        for tid, sibling in ((2062, 2063), (2063, 2062), (2064, 2062),
                             (2066, 2067), (2067, 2066), (2068, 2066)):
            task = self.tasks[tid]
            name = task['rule_key']
            _evidence_environment(task, self.normal['checks'], [name])
            original = self.normal['checks'].config['checks'][name]
            source_id = get_instance(tid)['source_task_id']
            for wrong_id in (source_id, sibling, None):
                rule = deepcopy(original)
                if wrong_id is None:
                    rule.pop('task_id')
                else:
                    rule['task_id'] = wrong_id
                checker = SimpleNamespace(config={'checks': {name: rule}})
                with self.subTest(task=tid, rule_task=wrong_id), self.assertRaises(ConfigError):
                    _evidence_environment(task, checker, [name])
            with self.subTest(task=tid, direction='child_rule_on_source'), self.assertRaises(ConfigError):
                _evidence_environment(self.tasks[source_id], self.normal['checks'], [name])

    def test_speed_replay_checkpoint_preserves_child_identity_and_is_not_a_task_score(self):
        for tid, target in ((2066, 1.25), (2067, 2.0)):
            suite = self.speed_suites[tid]
            task, scenario, checker = self.tasks[tid], suite['scenario'], suite['checks']
            checkpoint = validate_replay_checkpoint(scenario, task, checker)
            self.assertEqual(checkpoint, f'youtube_{tid}_checkpoint')
            self.assertNotEqual(checkpoint, task['preparation']['initial_check'])
            self.assertNotIn(checkpoint, scenario['resume_checks'])
            proof = snapshot(tid)
            proof['session']['reported_speed'] = target
            with self.subTest(task=tid), tempfile.TemporaryDirectory() as temp:
                agent = Mock()
                with patch.object(youtube, 'read_youtube_snapshot', return_value=proof) as read, \
                     patch('resumebench.core.runner.execute_takeover', return_value={'status': 'VALID', 'actions': []}) as takeover:
                    result = run_task(task=task, mode='takeover', device=FixtureDevice(speed_page(target)),
                        agent=agent, checker=checker, scenario=scenario, flow=suite['flow'],
                        run_dir=Path(temp) / 'replay', preflight=True, takeover_only=True, settle_seconds=0)
                self.assertEqual(result['termination_reason'], 'takeover_replay_only', result.get('error'))
                self.assertEqual(result['preflight']['initial_check_name'], checkpoint)
                self.assertEqual(result['preflight']['scope'], 'takeover_replay_checkpoint')
                self.assertTrue(result['preflight']['passed'])
                self.assertIsNone(result['task_success'])
                self.assertIsNone(result['recovery_success'])
                self.assertEqual(sum(result['counts']['decisions'].values()), 0)
                agent.decide.assert_not_called()
                takeover.assert_called_once()
                self.assertTrue(read.call_args_list)
                self.assertTrue(all(call.args[2] == tid for call in read.call_args_list))

    def test_speed_replay_rejects_sibling_checkpoint_before_any_device_or_agent_access(self):
        for tid, sibling in ((2066, 2067), (2067, 2066)):
            suite = self.speed_suites[tid]
            scenario = {**suite['scenario'], 'replay_initial_check': f'youtube_{sibling}_checkpoint'}
            with self.subTest(task=tid), tempfile.TemporaryDirectory() as temp:
                device, agent = Mock(), Mock()
                directory = Path(temp) / 'rejected'
                with patch.object(youtube, 'read_youtube_snapshot') as read, self.assertRaises(ValueError):
                    run_task(task=self.tasks[tid], mode='takeover', device=device, agent=agent,
                        checker=suite['checks'], scenario=scenario, flow=suite['flow'], run_dir=directory,
                        preflight=True, takeover_only=True, settle_seconds=0)
                self.assertFalse(directory.exists())
                self.assertFalse(device.mock_calls)
                self.assertFalse(agent.mock_calls)
                read.assert_not_called()

    def test_speed_replay_rejects_sibling_evidence_even_when_visible_speed_matches(self):
        for tid, target, sibling in ((2066, 1.25, 2067), (2067, 2.0, 2066)):
            suite = self.speed_suites[tid]
            proof = snapshot(sibling)
            proof['session']['reported_speed'] = target
            with self.subTest(task=tid), tempfile.TemporaryDirectory() as temp:
                agent = Mock()
                with patch.object(youtube, 'read_youtube_snapshot', return_value=proof), \
                     patch('resumebench.core.runner.execute_takeover') as takeover:
                    result = run_task(task=self.tasks[tid], mode='takeover', device=FixtureDevice(speed_page(target)),
                        agent=agent, checker=suite['checks'], scenario=suite['scenario'], flow=suite['flow'],
                        run_dir=Path(temp) / 'replay', preflight=True, takeover_only=True, settle_seconds=0)
                self.assertEqual(result['termination_reason'], 'preflight_error')
                self.assertFalse(result['preflight']['passed'])
                self.assertEqual(result['preflight']['initial_check']['status'], 'error')
                self.assertEqual(sum(result['counts']['decisions'].values()), 0)
                takeover.assert_not_called()
                agent.decide.assert_not_called()


class OnlineInstanceAcceptancePlanningTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def args(self, manifest):
        return acceptance.parser().parse_args(['--task-id-space', 'legacy', '--baseline', str(manifest), '--tasks', *map(str, CHILDREN),
            '--device', 'emulator-5998', '--output', str(self.directory / 'planned-only'), '--validate-only'])

    def test_eight_children_plan_sixteen_public_references_and_twenty_four_independent_replays(self):
        manifest = baseline_file(self.directory, profile='online_v3')
        plan, contexts = acceptance.build_plan(self.args(manifest))
        self.assertEqual(plan['model_calls'], 0)
        self.assertEqual(plan['scope'], 'reference_validation_not_model_evaluation')
        self.assertEqual(set(plan['task_ids']), set(CHILDREN))
        self.assertEqual(Counter(trial['kind'] for trial in plan['trials']), {'reference': 16, 'replay': 24})
        self.assertEqual(plan['environment']['reset_policy'], 'before_each_trial')
        self.assertEqual(plan['environment']['baseline']['profile'], 'online_v3')
        for tid in CHILDREN:
            trials = [trial for trial in plan['trials'] if trial['task_id'] == tid]
            self.assertEqual(Counter(trial['mode'] for trial in trials), {'no_takeover': 1, 'takeover': 1, 'replay': 3})
            self.assertEqual({trial['repetition'] for trial in trials if trial['mode'] == 'replay'}, {1, 2, 3})
            self.assertEqual(contexts[tid]['task']['id'], tid)
        for trial in plan['trials']:
            self.assertEqual(trial['budgets']['task'], 30)
            self.assertEqual(trial['environment']['reset_policy'], 'before_each_trial')
            self.assertEqual(set(trial['stages']), {'environment_restore_before', 'prepare', 'run'})
            self.assertEqual(trial['stages']['prepare']['manifest_binding'], 'fresh_environment_generation')
            prepare_argv = trial['stages']['prepare']['argv']
            self.assertEqual(prepare_argv[prepare_argv.index('--task-id') + 1], str(trial['task_id']))
            for forbidden in ('--reset-owned-files', '--initialize', '--manifest'):
                self.assertNotIn(forbidden, prepare_argv)
            run_argv = trial['stages']['run']['argv']
            self.assertNotIn('--agent', run_argv)
            if trial['mode'] == 'replay':
                self.assertIn('--replay-takeover', run_argv)
                retained = trial['task_id'] <= 2065
                self.assertEqual('--prepare-replay-entry' in run_argv, retained)
                self.assertEqual(trial['prepare_state'], 'baseline' if retained else 'entry')
            else:
                reference = json.loads(Path(trial['reference_plan']).read_text())
                self.assertEqual(reference['task_id'], trial['task_id'])
                self.assertEqual(reference['mode'], trial['mode'])
                self.assertEqual(reference.get('scenario_id'), trial['scenario_id'])
                self.assertLessEqual(len(reference['steps']), 20)
                self.assertIn('--plan', run_argv)
        self.assertFalse((self.directory / 'planned-only').exists())

    def test_old_online_profile_cannot_silently_restore_a_child_trial(self):
        manifest = baseline_file(self.directory, profile='online_v2')
        with self.assertRaisesRegex(batch.BatchError, 'outside.*baseline'):
            acceptance.build_plan(self.args(manifest))
        self.assertFalse((self.directory / 'planned-only').exists())


if __name__ == '__main__':
    unittest.main()
