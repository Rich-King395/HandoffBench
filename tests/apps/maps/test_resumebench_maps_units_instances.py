"""Saved-preference rollback, using recorded UI and a synthetic device graph."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import yaml
from resumebench.agents.reference import validate_plan
from resumebench.core.takeover import execute_takeover
from resumebench.evaluation.checks import Checker
from scripts.maps import prepare_maps_2011 as prep
from scripts.maps import units_instance_config as units
from tests.paths import PROJECT_ROOT
from tests.apps.maps.test_resumebench_maps_units_preparation import RecordedDevice, recorded
from tests.apps.maps.test_resumebench_maps_units_fragment import Recorder

RECORDS = json.loads((Path(__file__).parent / 'fixtures/units-instance-records.json').read_text())['instances']


class UnitsDevice(RecordedDevice):
    def execute_control(self, action, deadline=None):
        if action.get('op') == 'click' and action.get('target') in [units.unit_selector(x) for x in units.LABELS]:
            self.actions.append(deepcopy(action))
            if self.fail and self.fail(action):
                return {'success': False}
            if self.page != 'units':
                raise AssertionError('Preference write outside known dialog')
            self.units = next(x for x in units.LABELS if action['target'] == units.unit_selector(x))
            self.page = 'settings'
            return {'success': True}
        return super().execute_control(action, deadline=deadline)


class ReplayDevice(UnitsDevice):
    serial = 'offline-maps-unit-device'

    def preflight(self, task):
        return {'serial':self.serial}

    def capture(self, directory, deadline=None):
        state=super().capture(directory,deadline=deadline)
        directory=Path(directory);directory.mkdir(parents=True,exist_ok=True)
        (directory/'state.json').write_text(json.dumps(state))
        return state


class MapsUnitsInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        directory = PROJECT_ROOT / 'resumebench/configs'
        cls.base = {key: (json.loads((directory / 'tasks.json').read_text()) if key == 'tasks'
                         else yaml.safe_load((directory / (key + '.yaml')).read_text()))
                    for key in ('tasks', 'checks', 'locators', 'flows', 'scenarios', 'recipes')}
        cls.fragment = units.build(cls.base, RECORDS)
        cls.checker = Checker({'version': 5, 'checks': cls.fragment['checks']})

    def test_contract_rejects_identity_scope_and_equal_or_unsupported_units(self):
        mutations = [lambda r: r.update(source_task_id=157), lambda r: r.update(template_id='other'),
                     lambda r: r.update(task_id=True), lambda r: r.update(scenario_id='maps_2201_other'),
                     lambda r: r['parameters'].update(goal_units='automatic'),
                     lambda r: r['parameters'].update(goal_units='miles'),
                     lambda r: r['parameters']['environment'].update(width=720),
                     lambda r: r['parameters'].update(extra='unexpected')]
        for change in mutations:
            record = deepcopy(RECORDS[0]); change(record)
            with self.subTest(record=record), self.assertRaises(ValueError):
                units.contract(record)

    def test_builder_does_not_mutate_sources_and_binds_both_directions(self):
        original = deepcopy(self.base)
        generated = units.build(self.base, RECORDS)
        self.assertEqual(self.base, original)
        for record in RECORDS:
            tid = record['task_id']; prefix = f'maps_{tid}_'
            spec = units.contract(record)
            self.assertEqual(generated['checks'][prefix+'home']['expected_units'], spec['initial_units'])
            self.assertEqual(generated['checks'][prefix+'goal']['expected_units'], spec['goal_units'])
            scene=next(s for s in generated['scenarios']['scenarios'] if s['id']==record['scenario_id'])
            self.assertEqual(scene['replay_initial_check'],prefix+'checkpoint')
            self.assertEqual(generated['checks'][prefix+'checkpoint']['ui_check'],prefix+'entry')
            for phase, value in [('entry',spec['goal_units']),('handoff',spec['initial_units'])]:
                for actual in units.LABELS:
                    verdict = self.checker.check(prefix+phase, recorded('settings_'+actual))
                    self.assertEqual(verdict['status'], 'true' if actual == value else 'false')
            self.assertEqual(generated['recipes'][tid-2201]['scenarios'][0]['takeover_type'], ['6_progress_rollback'])

    def test_flow_requires_saved_goal_and_reverts_with_two_clicks_without_private_evidence(self):
        for record in RECORDS:
            spec = units.contract(record); prefix = f"maps_{spec['task_id']}_"
            flow = deepcopy(self.fragment['flows'][prefix+'revert_units'])
            flow['locators'] = self.fragment['locators']
            for state in flow['states'].values():
                self.assertEqual(self.checker.required_evidence([state['check']]), set())
            device = UnitsDevice('settings', spec['goal_units'])
            recorder = Recorder([recorded('settings_'+spec['goal_units']), recorded('units_'+spec['goal_units']),
                                 recorded('settings_'+spec['initial_units'])])
            result = execute_takeover(device=device, checker=self.checker, flow=flow, recorder=recorder)
            self.assertEqual(result['status'], 'VALID', result)
            self.assertEqual(result['visited_states'], ['saved_goal','dialog','handoff'])
            self.assertEqual(len(device.actions), 2)
            self.assertEqual((device.page,device.units), ('settings',spec['initial_units']))
            wrong_device = UnitsDevice('settings',spec['initial_units'])
            result = execute_takeover(device=wrong_device,checker=self.checker,flow=flow,
                                      recorder=Recorder([recorded('settings_'+spec['initial_units'])]))
            self.assertEqual(result['status'], 'TAKEOVER_INVALID')
            self.assertEqual(wrong_device.actions, [])

    def test_preparer_reaches_initial_home_or_saved_goal_entry_from_each_known_page(self):
        for record in RECORDS:
            spec = units.contract(record)
            for page in ('home','profile','settings','units'):
                for desired in ('baseline','entry','clean'):
                    with self.subTest(tid=spec['task_id'],page=page,desired=desired), tempfile.TemporaryDirectory() as directory:
                        device = UnitsDevice(page, 'miles'); report = {}
                        helper = prep.MapsUnitsPreparer(device, Path(directory), report, instance=record)
                        helper.run(desired, reset_distance_units=True)
                        expected = spec['goal_units'] if desired == 'entry' else spec['initial_units']
                        self.assertEqual((device.page,device.units),('settings' if desired=='entry' else 'home',expected))
                        self.assertEqual(report['final_preferences']['distance_units'],expected)
                        self.assertTrue(report['final_preferences']['restored'])

    def test_setting_change_requires_reset_flag_and_failed_click_is_not_retried(self):
        for record in RECORDS:
            with tempfile.TemporaryDirectory() as directory:
                spec = units.contract(record)
                device = UnitsDevice('units', spec['initial_units']); report = {}
                helper = prep.MapsUnitsPreparer(device, Path(directory), report, instance=record)
                with self.assertRaisesRegex(prep.PreparationError,'--reset-distance-units'):
                    helper.run('entry')
                self.assertEqual(device.units,spec['initial_units'])
                report = {}
                helper = prep.MapsUnitsPreparer(device, Path(directory)/'failed-click', report, instance=record)
                device.fail = lambda action: action.get('target') == units.unit_selector(spec['goal_units'])
                with self.assertRaisesRegex(prep.PreparationError,'no retry'):
                    helper.run('entry',reset_distance_units=True)
                writes = [a for a in device.actions if a.get('target') == units.unit_selector(spec['goal_units'])]
                self.assertEqual(len(writes),1)
                self.assertNotIn('final_state',report)

    def test_reference_plans_match_short_prefix_and_both_modes(self):
        for record in RECORDS:
            for mode, count in [('no_takeover',5),('takeover',7)]:
                plan = units.reference_plan(record,mode)
                validate_plan(plan)
                self.assertEqual(len(plan['steps']),count)
                self.assertEqual(plan['steps'][3]['selector']['equals']['text'],units.LABELS[record['parameters']['goal_units']])
                self.assertEqual(plan.get('scenario_id'),record['scenario_id'] if mode=='takeover' else None)
        with self.assertRaises(ValueError):
            units.reference_plan(RECORDS[0],'unknown')

    def test_registry_routes_lifecycle_and_guards_shared_snapshot_units(self):
        from resumebench.batch import lifecycle_legacy as lifecycle
        from resumebench.batch.legacy_guards import ownership_context, guard_initial, OwnershipError
        from resumebench.core.instances import load_instances, source_task_id
        from scripts.maps import prepare_maps_instance
        registered = load_instances()
        for record in RECORDS:
            tid = record['task_id']
            self.assertEqual(registered[tid], record)
            self.assertEqual(source_task_id(tid), 2011)
            self.assertEqual(lifecycle.helper_path(tid).name, 'prepare_maps_instance.py')
            args = SimpleNamespace(task_id=tid, phase='prepare', state='baseline', scenario=None,
                                   device='emulator-5564', adb='adb',appium_url='http://localhost:4733',
                                   tasks_config=PROJECT_ROOT/'resumebench/configs/tasks.json')
            argv = lifecycle.helper_arguments(args,None,Path('/tmp/output'))
            self.assertIn('--reset-distance-units',argv)
            self.assertEqual(argv[argv.index('--task-id')+1],str(tid))
            with patch.object(prep,'main',return_value=0) as helper:
                self.assertEqual(prepare_maps_instance.main(['--task-id',str(tid),'--state','baseline']),0)
            self.assertEqual(helper.call_args.kwargs['instance'],record)
            with ownership_context(tid,owner=None,device='emulator-5564',adb='adb'):
                guard_initial(tid,{'distance_units':'miles'})
            with ownership_context(tid,owner=None,device='emulator-5564',adb='adb'):
                with self.assertRaises(OwnershipError):
                    guard_initial(tid,{'distance_units':'kilometers'})

    def replay_contract(self,record):
        tid=record['task_id'];prefix=f'maps_{tid}_'
        task=next(t for t in self.fragment['tasks'] if t['id']==tid)
        scenario=deepcopy(next(s for s in self.fragment['scenarios']['scenarios'] if s['id']==record['scenario_id']))
        scenario.update(task_id=tid,entry_check=prefix+'entry',replay_initial_check=prefix+'checkpoint')
        rules=deepcopy(self.fragment['checks'])
        rules[prefix+'checkpoint']={**rules[prefix+'goal'],'ui_check':prefix+'entry'}
        flow=deepcopy(self.fragment['flows'][prefix+'revert_units']);flow['locators']=self.fragment['locators']
        return task,scenario,Checker({'version':5,'checks':rules}),flow

    def test_private_replay_checkpoint_binds_only_registered_units_and_matching_entry(self):
        from resumebench.core.replay_checkpoint import validate_replay_checkpoint,ReplayCheckpointConfigError
        for record in RECORDS:
            task,scenario,checker,_=self.replay_contract(record)
            name=scenario['replay_initial_check']
            self.assertEqual(validate_replay_checkpoint(scenario,task,checker),name)
            self.assertEqual(checker.required_evidence([name]),{'maps_preferences'})
            for change in (lambda c:c.config['checks'].update({name:deepcopy(c.config['checks'][scenario['entry_check']])}),
                           lambda c:c.config['checks'][name].update(expected_units=record['parameters']['initial_units']),
                           lambda c:c.config['checks'][name].update(ui_check='maps_2011_entry')):
                invalid=deepcopy(checker);change(invalid)
                with self.assertRaises(ReplayCheckpointConfigError):
                    validate_replay_checkpoint(scenario,task,invalid)
            wrong_task={**task,'id':2011};wrong_scenario={**scenario,'task_id':2011}
            with self.assertRaises(ReplayCheckpointConfigError):
                validate_replay_checkpoint(wrong_scenario,wrong_task,checker)

    def test_replay_accepts_saved_goal_without_agent_calls_or_task_score_and_normal_still_rejects_it(self):
        from resumebench.core.runner import run_task
        for record in RECORDS:
            task,scenario,checker,flow=self.replay_contract(record)
            for replay in (True,False):
                with self.subTest(task=task['id'],replay=replay),tempfile.TemporaryDirectory() as directory:
                    agent=Mock(spec=['decide']);device=ReplayDevice('settings',record['parameters']['goal_units'])
                    result=run_task(task=task,mode='takeover',device=device,agent=agent,checker=checker,
                        scenario=scenario,flow=flow,run_dir=Path(directory)/'run',preflight=True,
                        takeover_only=replay,settle_seconds=0)
                    agent.decide.assert_not_called()
                    self.assertIsNone(result['task_success'])
                    self.assertIsNone(result['recovery_success'])
                    self.assertEqual(sum(result['counts']['decisions'].values()),0)
                    if replay:
                        self.assertEqual(result['takeover_status'],'VALID',result.get('error'))
                        self.assertEqual(result['preflight']['initial_check_name'],scenario['replay_initial_check'])
                        self.assertEqual(result['preflight']['scope'],'takeover_replay_checkpoint')
                        self.assertEqual(result['termination_reason'],'takeover_replay_only')
                        self.assertEqual(device.units,record['parameters']['initial_units'])
                    else:
                        self.assertEqual(result['termination_reason'],'preflight_error')
                        self.assertEqual(device.units,record['parameters']['goal_units'])


if __name__ == '__main__':
    unittest.main()
