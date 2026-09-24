"""Inverse-setting parameters, ownership and no-weaker outcome contracts."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from resumebench.schemas.breezy import contract, contract_sha256, validate_record, instance_contract
from resumebench.evaluation.apps.breezy import (
    BreezyEvidenceError, fixture_valid, instance_protected_inventory,
    validate_breezy_snapshot, business_projection)
from resumebench.evaluation.checks import Checker
from scripts.breezy.configuration import fragment
from scripts.breezy.instance_config import instance_records, fragment_from_records, reference_plan_from_record
from scripts.breezy.fixture import FixtureError, manifest_for, verify_prepared
from scripts.breezy.prepare import BreezyPreparer
from tests.apps.breezy.test_resumebench_breezy import initial as seed_initial, verdict, complete
from tests.apps.breezy.test_resumebench_breezy_round2_configuration import screen


def initial(task_id):
    result = seed_initial(task_id)
    spec = contract(task_id)
    if 'parameters_sha256' in spec:
        result['parameters_sha256'] = spec['parameters_sha256']
    return result


def prepared(task_id):
    value = initial(task_id)
    value['preferences']['dark_mode'] = {'type': 'string', 'value': 'dark'}
    if task_id == 2120:
        value['preferences']['temperature_unit']['value'] = 'c'
    return value


def goal(snapshot):
    value = deepcopy(snapshot)
    key, setting = ('temperature_unit', 'f') if snapshot['task_id'] == 2120 else ('dark_mode', 'light')
    value['preferences'][key]['value'] = setting
    return value


class BreezyInstanceTests(unittest.TestCase):
    def setUp(self):
        self.records = instance_records()
        self.patcher = patch('resumebench.core.instances.get_instance',
            side_effect=lambda tid: deepcopy(next((r for r in self.records if r['task_id'] == tid), None)))
        self.patcher.start()
        self.addCleanup(self.patcher.stop)

    def test_parameter_hash_and_real_task_identity_are_isolated(self):
        for record in self.records:
            tid, source = record['task_id'], record['source_task_id']
            spec = contract(tid)
            self.assertEqual(spec['source_task_id'], source)
            self.assertEqual(spec['task_id'], tid)
            self.assertEqual(spec['template_id'], contract(source)['template_id'])
            self.assertNotEqual(contract_sha256(tid), contract_sha256(source))
            stale = prepared(tid)
            stale['contract_sha256'] = contract_sha256(source)
            with self.assertRaises(BreezyEvidenceError):
                validate_breezy_snapshot(stale)
            for wrong in (None, 'other'):
                stale = prepared(tid)
                stale['parameters_sha256'] = wrong
                with self.assertRaisesRegex(BreezyEvidenceError, 'parameters_binding'):
                    validate_breezy_snapshot(stale)

    def test_invalid_records_and_wrong_direction_are_rejected(self):
        for record in self.records:
            for change in ('source', 'template', 'scenario', 'value', 'extra'):
                row = deepcopy(record)
                if change == 'source':
                    row['source_task_id'] = 2104
                elif change == 'template':
                    row['template_id'] = 'breezy.remove_city.v1'
                elif change == 'scenario':
                    row['scenario_id'] = 'breezy_999_revert'
                elif change == 'extra':
                    row['parameters']['other'] = 'unowned'
                else:
                    field = 'goal_temperature_unit' if row['source_task_id'] == 2105 else 'goal_dark_mode'
                    row['parameters'][field] = 'c' if row['source_task_id'] == 2105 else 'dark'
                with self.assertRaises(ValueError, msg=change):
                    validate_record(row)

    def test_initial_goal_handoff_and_checkpoint_are_inverse_of_seed(self):
        for tid in (2120, 2121):
            before = prepared(tid)
            finished = goal(before)
            self.assertEqual(verdict(before, kind='initial'), 'true')
            self.assertEqual(verdict(finished, kind='initial'), 'false')
            self.assertEqual(verdict(before, before), 'false')
            self.assertEqual(verdict(finished, before), 'true')
            self.assertEqual(verdict(before, before, 'checkpoint'), 'false')
            self.assertEqual(verdict(finished, before, 'checkpoint'), 'true')
            self.assertEqual(verdict(before, before, 'handoff'), 'true')
            self.assertEqual(verdict(finished, before, 'handoff'), 'false')
            self.assertEqual(verdict(before, finished, 'handoff'), 'true')

    def test_wrong_initial_values_and_follow_system_cannot_pass(self):
        for tid, key, bad_values in ((2120, 'temperature_unit', ('f', 'system', '', 'C')),
                                     (2121, 'dark_mode', ('light', 'system', '', 'Dark'))):
            for bad in bad_values:
                value = prepared(tid)
                value['preferences'][key]['value'] = bad
                self.assertFalse(fixture_valid(value, tid))
            value = goal(prepared(tid))
            value['preferences'][key]['value'] = 'system'
            self.assertEqual(verdict(value, prepared(tid)), 'false')
        value = prepared(2121)
        value['preferences']['temperature_unit']['value'] = 'c'
        self.assertFalse(fixture_valid(value, 2121))

    def test_unrelated_preferences_cities_parameters_and_order_remain_protected(self):
        for tid in (2120, 2121):
            before = prepared(tid)
            for change in ('source', 'city', 'order', 'parameter', 'extra', 'missing', 'other_setting'):
                now = goal(before)
                if change == 'source':
                    now['tables']['locations'][0]['weather_source'] = 'other'
                elif change == 'city':
                    now['tables']['locations'][0]['city'] = 'Lyon'
                elif change == 'order':
                    now['tables']['locations'][0]['list_order'] += 1
                elif change == 'parameter':
                    now['tables']['location_parameters'][0]['value'] = 'other'
                elif change == 'extra':
                    row = deepcopy(now['tables']['location_parameters'][0])
                    row.update(_id=2, parameter='other')
                    now['tables']['location_parameters'].append(row)
                elif change == 'missing':
                    now['tables']['location_parameters'].clear()
                else:
                    now['preferences']['unrelated'] = {'type': 'boolean', 'value': True}
                self.assertEqual(verdict(now, before), 'false', (tid, change))

    def test_only_parameter_storage_id_is_ignored_and_raw_evidence_retained(self):
        for tid in (2120, 2121):
            before, changed = prepared(tid), goal(prepared(tid))
            changed['tables']['location_parameters'][0]['_id'] = 70
            self.assertEqual(verdict(changed, before), 'true')
            original = deepcopy(changed)
            instance_protected_inventory(changed)
            self.assertEqual(changed, original)
            self.assertEqual(changed['tables']['location_parameters'][0]['_id'], 70)
            changed['tables']['location_parameters'][0]['source'] = 'other'
            self.assertEqual(verdict(changed, before), 'false')
        before = initial(2105)
        changed = complete(before)
        changed['tables']['location_parameters'][0]['_id'] = 70
        self.assertEqual(verdict(changed, before), 'false')
        with self.assertRaises(BreezyEvidenceError):
            instance_protected_inventory(before)

    def test_malformed_or_duplicate_parameter_rows_are_not_hidden_by_projection(self):
        for change in ('invalid_id', 'missing_id', 'duplicate', 'orphan'):
            value = goal(prepared(2120))
            rows = value['tables']['location_parameters']
            if change == 'invalid_id':
                rows[0]['_id'] = 0
            elif change == 'missing_id':
                rows[0].pop('_id')
            elif change == 'duplicate':
                duplicate = deepcopy(rows[0]); duplicate['_id'] = 2; rows.append(duplicate)
            else:
                rows[0]['location_formatted_id'] = 'missing'
            with self.assertRaises(BreezyEvidenceError):
                instance_protected_inventory(value)

    def test_fixture_manifest_protects_unowned_state_and_contract_binding(self):
        for tid in (2120, 2121):
            restored = initial(tid)
            restored['preferences']['dark_mode'] = {'type': 'string', 'value': 'dark'}
            before = prepared(tid)
            self.assertTrue(verify_prepared(restored, before, tid))
            self.assertTrue(verify_prepared(restored, goal(before), tid, checkpoint=True))
            manifest = manifest_for(restored, tid)
            self.assertEqual(manifest_for(restored, tid, manifest)['owned'], manifest['owned'])
            changed = deepcopy(before)
            changed['preferences']['unowned'] = {'type': 'boolean', 'value': True}
            with self.assertRaises(FixtureError):
                verify_prepared(restored, changed, tid)
            wrong = deepcopy(manifest); wrong['task_id'] += 1
            with self.assertRaises(FixtureError):
                manifest_for(restored, tid, wrong)
            for field in ('contract_sha256', 'parameters_sha256', 'initial_contract'):
                wrong = deepcopy(manifest); wrong.pop(field)
                with self.assertRaises(FixtureError):
                    manifest_for(restored, tid, wrong)

    def test_manifest_revalidation_accepts_new_parameter_ids_but_not_changes(self):
        for tid in (2120, 2121):
            before = prepared(tid)
            manifest = manifest_for(before, tid)
            replay = deepcopy(before)
            replay['tables']['location_parameters'][0]['_id'] += 100
            self.assertEqual(manifest_for(replay, tid, manifest)['owned'], manifest['owned'])
            replay['tables']['location_parameters'][0]['value'] = 'wrong'
            with self.assertRaises(FixtureError):
                manifest_for(replay, tid, manifest)

    def test_configuration_has_real_ids_without_mutating_seed_objects(self):
        before = fragment()
        produced = fragment_from_records(self.records)
        self.assertEqual(fragment(), before)
        self.assertEqual([t['id'] for t in produced['tasks']], [2120, 2121])
        self.assertEqual(produced['checks']['breezy_2120_checkpoint']['ui_check'], 'breezy_2120_fahrenheit_ui')
        self.assertEqual(produced['checks']['breezy_2121_checkpoint']['ui_check'], 'breezy_2121_light_ui')
        for record in self.records:
            tid = record['task_id']
            for name, check in produced['checks'].items():
                if name.startswith(f'breezy_{tid}_') and check.get('source'):
                    self.assertEqual(check['task_id'], tid)
            flow = produced['flows'][record['scenario_id']]
            reset = flow['states']['picker']['action']['target']
            self.assertIn('Celsius' if tid == 2120 else 'Dark', produced['locators'][reset]['value'])

    def test_physical_ui_check_names_do_not_swap_with_goal_direction(self):
        checks = fragment_from_records(self.records)['checks']
        checker = Checker({'version': 11, 'checks': checks})
        celsius = screen('units-celsius')
        self.assertEqual(checker.check('breezy_2120_celsius_ui', celsius)['status'], 'true')
        self.assertEqual(checker.check('breezy_2120_fahrenheit_ui', celsius)['status'], 'false')
        for label in ('dark', 'light'):
            state = screen('appearance-'+label)
            self.assertEqual(checker.check('breezy_2121_'+label+'_ui', state)['status'], 'true')
            self.assertEqual(checker.check('breezy_2121_'+('light' if label == 'dark' else 'dark')+'_ui', state)['status'], 'false')

    def test_references_select_actual_inverse_target_and_keep_within_budget(self):
        for record in self.records:
            for mode in ('no_takeover', 'takeover'):
                plan = reference_plan_from_record(record, mode)
                self.assertEqual(plan['task_id'], record['task_id'])
                self.assertLessEqual(len(plan['steps']), 20)
                taps = [s.get('selector', {}).get('equals', {}).get('text') for s in plan['steps']]
                label = 'degrees Fahrenheit' if record['task_id'] == 2120 else 'Light'
                self.assertEqual(taps.count(label), 1 if mode == 'no_takeover' else 2)
                if mode == 'takeover':
                    self.assertEqual(plan['scenario_id'], record['scenario_id'])

    def test_prepare_uses_gui_for_initial_and_checkpoint_and_never_repairs_other_unit(self):
        for tid in (2120, 2121):
            for state in ('baseline', 'entry'):
                before = prepared(tid)
                if tid == 2120:
                    before['preferences']['temperature_unit']['value'] = 'f'
                else:
                    before['preferences']['dark_mode']['value'] = 'system'
                baseline = prepared(tid)
                if tid == 2120:
                    baseline['preferences']['dark_mode'] = deepcopy(before['preferences']['dark_mode'])
                final = goal(baseline) if state == 'entry' else baseline
                with tempfile.TemporaryDirectory() as directory:
                    device = MagicMock(adb_path='adb', serial='emulator-test')
                    worker = BreezyPreparer(device, tid, directory, {})
                    for name in ('wait_check', 'units', 'set_unit', 'appearance', 'set_app_theme', 'instance_home'):
                        setattr(worker, name, MagicMock(return_value={}))
                    with patch('scripts.breezy.prepare.read_breezy_snapshot', side_effect=[before, baseline, final]):
                        worker.run(state, manifest_path=Path(directory)/'manifest.json', seed_owned_settings=True)
                    if tid == 2120:
                        self.assertEqual([call.args[0] for call in worker.set_unit.call_args_list],
                                         ['degrees Celsius', 'degrees Fahrenheit'] if state == 'entry' else ['degrees Celsius'])
                        worker.set_app_theme.assert_not_called()
                    else:
                        self.assertEqual([call.args[0] for call in worker.set_app_theme.call_args_list],
                                         ['Dark', 'Light'] if state == 'entry' else ['Dark'])
                        worker.set_unit.assert_not_called()
        with tempfile.TemporaryDirectory() as directory:
            before = prepared(2121); before['preferences']['temperature_unit']['value'] = 'c'
            worker = BreezyPreparer(MagicMock(adb_path='adb', serial='emulator-test'), 2121, directory, {})
            worker.wait_check = MagicMock(return_value={})
            worker.set_unit = MagicMock()
            worker.appearance = MagicMock()
            with patch('scripts.breezy.prepare.read_breezy_snapshot', return_value=before):
                with self.assertRaisesRegex(FixtureError, 'unowned_temperature'):
                    worker.run('baseline', manifest_path=Path(directory)/'manifest.json', seed_owned_settings=True)
            worker.set_unit.assert_not_called()
            worker.appearance.assert_not_called()
            self.assertFalse((Path(directory)/'manifest.json').exists())


if __name__ == '__main__':
    unittest.main()
