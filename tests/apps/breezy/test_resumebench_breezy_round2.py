"""Counterexamples for deletion identity/parameter protection and explicit theme."""
from copy import deepcopy
import unittest

from resumebench.schemas.breezy import PARIS, contract_sha256
from resumebench.evaluation.apps.breezy import (BreezyEvidenceError, app_dark_mode,
    validate_breezy_snapshot, fixture_valid, business_projection, round2_business_projection)
from scripts.breezy.fixture import FixtureError, manifest_for, verify_prepared
from tests.apps.breezy.test_resumebench_breezy import initial, city, verdict, complete


def restored(task_id):
    value = initial(task_id)
    value['preferences']['dark_mode'] = {'type': 'string', 'value': 'system'}
    return value


def prepared(task_id):
    value = restored(task_id)
    if task_id == 2112:
        paris = city(PARIS, order=2)
        value['tables']['locations'].append(paris)
        value['tables']['locations'].sort(key=lambda row: row['formatted_id'])
        value['tables']['location_parameters'].append({'_id': 2,
            'location_formatted_id': paris['formatted_id'], 'source': 'accu',
            'parameter': 'locationKey', 'value': '623'})
    else:
        value['preferences']['dark_mode']['value'] = 'light'
    return value


def goal(before):
    value = deepcopy(before)
    if before['task_id'] == 2112:
        value['tables']['locations'] = [row for row in value['tables']['locations'] if row['city'] != 'Paris']
        value['tables']['location_parameters'] = [row for row in value['tables']['location_parameters'] if row['_id'] != 2]
    else:
        value['preferences']['dark_mode']['value'] = 'dark'
    return value


class BreezyRound2OutcomeTests(unittest.TestCase):
    def test_initial_checkpoint_handoff_and_goal_have_distinct_meanings(self):
        for task_id in (2112, 2113):
            before = prepared(task_id)
            self.assertEqual(verdict(before, kind='initial'), 'true')
            self.assertEqual(verdict(before, before), 'false')
            self.assertEqual(verdict(goal(before), before), 'true')
            self.assertEqual(verdict(before, before, 'handoff'), 'true')
            self.assertEqual(verdict(goal(before), before, 'handoff'), 'false')
        self.assertEqual(verdict(prepared(2112), kind='checkpoint'), 'true')
        self.assertEqual(verdict(prepared(2113), kind='checkpoint'), 'false')
        self.assertEqual(verdict(goal(prepared(2113)), kind='checkpoint'), 'true')

    def test_theme_requires_explicit_dark_not_system_or_other_location_setting(self):
        before = prepared(2113)
        for value in ('light', 'system', '', 'Dark'):
            now = goal(before)
            now['preferences']['dark_mode']['value'] = value
            self.assertEqual(verdict(now, before), 'false')
        now = deepcopy(before)
        now['preferences']['location_dark_mode'] = {'type': 'string', 'value': 'dark'}
        self.assertEqual(verdict(now, before), 'false')

    def test_only_app_dark_mode_can_change(self):
        before = prepared(2113)
        for change in ('temperature', 'other_setting', 'city_source', 'parameter', 'order'):
            now = goal(before)
            if change == 'temperature':
                now['preferences']['temperature_unit']['value'] = 'c'
            elif change == 'other_setting':
                now['preferences']['changed'] = {'type': 'boolean', 'value': True}
            elif change == 'city_source':
                now['tables']['locations'][0]['weather_source'] = 'openmeteo'
            elif change == 'parameter':
                now['tables']['location_parameters'][0]['value'] = 'bad'
            else:
                now['tables']['locations'][0]['list_order'] = 90
            self.assertEqual(verdict(now, before), 'false', change)

    def test_remove_wrong_or_renamed_city_does_not_pass(self):
        before = prepared(2112)
        for changed_key, changed_value in [('city', 'Lyon'), ('country_code', 'US'), ('city_id', 'other')]:
            now = deepcopy(before)
            next(row for row in now['tables']['locations'] if row['city'] == 'Paris')[changed_key] = changed_value
            self.assertEqual(verdict(now, before), 'false')
        now = deepcopy(before)
        now['tables']['locations'] = [row for row in now['tables']['locations'] if row['city'] == 'Paris']
        now['tables']['location_parameters'] = [row for row in now['tables']['location_parameters'] if row['_id'] == 2]
        self.assertEqual(verdict(now, before), 'false')

    def test_recreated_target_with_new_source_identity_does_not_pass(self):
        before = prepared(2112)
        now = goal(before)
        now['tables']['locations'].append(city(PARIS, order=2, source='openmeteo'))
        now['tables']['locations'].sort(key=lambda row: row['formatted_id'])
        self.assertEqual(verdict(now, before), 'false')

    def test_remaining_inventory_requires_exact_fields_parameters_and_order(self):
        before = prepared(2112)
        for change in ('rename', 'parameter_value', 'order', 'theme', 'temperature'):
            now = goal(before)
            if change == 'rename':
                now['tables']['locations'][0]['custom_name'] = 'Home'
            elif change == 'parameter_value':
                now['tables']['location_parameters'][0]['value'] = 'other'
            elif change == 'order':
                now['tables']['locations'][0]['list_order'] = 90
            elif change == 'theme':
                now['preferences']['dark_mode']['value'] = 'dark'
            else:
                now['preferences']['temperature_unit']['value'] = 'c'
            self.assertEqual(verdict(now, before), 'false', change)


    def test_reinserted_parameter_ids_do_not_change_new_task_outcomes(self):
        for task_id in (2112, 2113):
            before = prepared(task_id)
            for kind in ('checkpoint', 'handoff', 'goal'):
                now = (deepcopy(before) if task_id == 2112 and kind != 'goal'
                       or task_id == 2113 and kind == 'handoff' else goal(before))
                for row in now['tables']['location_parameters']:
                    row['_id'] += 100
                self.assertEqual(verdict(now, before, kind), 'true', (task_id, kind))

    def test_projection_sorts_business_keys_without_mutating_raw_evidence(self):
        before = prepared(2113)
        extra = deepcopy(before['tables']['location_parameters'][0])
        extra.update(_id=2, source='metno', parameter='different', value='kept')
        before['tables']['location_parameters'].append(extra)
        after = deepcopy(before)
        after['tables']['location_parameters'][0]['_id'] = 20
        after['tables']['location_parameters'][1]['_id'] = 10
        after['tables']['location_parameters'].sort(key=lambda row: row['_id'])
        original = deepcopy(after)
        self.assertEqual(round2_business_projection(before), round2_business_projection(after))
        self.assertNotEqual(business_projection(before), business_projection(after))
        self.assertEqual(after, original)
        self.assertEqual(len(round2_business_projection(after)['tables']['location_parameters']), 2)

    def test_reinserted_ids_are_accepted_during_preparation_and_manifest_revalidation(self):
        for task_id in (2112, 2113):
            before, after = restored(task_id), prepared(task_id)
            for row in after['tables']['location_parameters']:
                row['_id'] += 100
            self.assertTrue(verify_prepared(before, after, task_id))
            reloaded = deepcopy(before)
            reloaded['tables']['location_parameters'][0]['_id'] += 100
            manifest = manifest_for(before, task_id)
            self.assertEqual(manifest_for(reloaded, task_id, manifest)['owned'], manifest['owned'])

    def test_new_projection_still_protects_parameter_keys_values_and_counts(self):
        for task_id in (2112, 2113):
            before = prepared(task_id)
            for change in ('source', 'parameter', 'value', 'missing', 'extra'):
                now = goal(before)
                rows = now['tables']['location_parameters']
                rows[0]['_id'] += 100
                if change == 'missing':
                    rows.pop(0)
                elif change == 'extra':
                    added = deepcopy(rows[0])
                    added.update(_id=rows[0]['_id'] + 1, parameter='extra')
                    rows.append(added)
                else:
                    rows[0][change] = 'changed'
                self.assertEqual(verdict(now, before), 'false', (task_id, change))

    def test_new_projection_rejects_duplicate_orphan_and_malformed_rows_before_filtering(self):
        for change in ('duplicate', 'orphan', 'missing_id', 'extra_field', 'invalid_id'):
            now = prepared(2112)
            rows = now['tables']['location_parameters']
            if change == 'duplicate':
                added = deepcopy(rows[0])
                added['_id'] = 3
                rows.append(added)
            elif change == 'orphan':
                rows[0]['location_formatted_id'] = 'missing-location'
            elif change == 'missing_id':
                rows[0].pop('_id')
            elif change == 'extra_field':
                rows[0]['extra'] = 'unexpected'
            else:
                rows[0]['_id'] = 0
            with self.assertRaises(BreezyEvidenceError, msg=change):
                round2_business_projection(now)

    def test_old_tasks_retain_raw_id_protection_and_cannot_use_new_projection(self):
        for task_id in (2104, 2105):
            before = initial(task_id)
            now = complete(before)
            self.assertEqual(verdict(now, before), 'true')
            now['tables']['location_parameters'][0]['_id'] += 100
            self.assertEqual(verdict(now, before), 'false')
            with self.assertRaisesRegex(BreezyEvidenceError, 'requires_round2_task'):
                round2_business_projection(now)

    def test_orphaned_target_parameters_are_invalid_evidence(self):
        before = prepared(2112)
        now = goal(before)
        now['tables']['location_parameters'] = before['tables']['location_parameters']
        with self.assertRaisesRegex(BreezyEvidenceError, 'orphan'):
            verdict(now, before)

    def test_invalid_removal_initial_identity_is_not_an_accepted_fixture(self):
        for field, value in [('country_code', 'US'), ('city_id', 'wrong'), ('latitude', 33.66)]:
            before = prepared(2112)
            next(row for row in before['tables']['locations'] if row['city'] == 'Paris')[field] = value
            self.assertFalse(fixture_valid(before, 2112))
            with self.assertRaises(BreezyEvidenceError):
                verdict(goal(before), before)

    def test_theme_checkpoint_based_replay_keeps_original_other_settings(self):
        checkpoint = goal(prepared(2113))
        self.assertEqual(verdict(checkpoint, checkpoint, 'checkpoint'), 'true')
        handed_back = deepcopy(checkpoint)
        handed_back['preferences']['dark_mode']['value'] = 'light'
        self.assertEqual(verdict(handed_back, checkpoint, 'handoff'), 'true')
        handed_back['preferences']['temperature_unit']['value'] = 'c'
        self.assertEqual(verdict(handed_back, checkpoint, 'handoff'), 'false')

    def test_missing_private_or_initial_evidence_remains_an_error(self):
        for task_id in (2112, 2113):
            with self.assertRaises(BreezyEvidenceError):
                verdict(goal(prepared(task_id)))
            with self.assertRaises(BreezyEvidenceError):
                validate_breezy_snapshot(None)

    def test_manifest_contract_and_prepared_city_are_bound_to_new_task(self):
        for task_id in (2112, 2113):
            before, after = restored(task_id), prepared(task_id)
            manifest = manifest_for(before, task_id)
            self.assertTrue(verify_prepared(before, after, task_id))
            self.assertEqual(manifest_for(before, task_id, manifest)['owned'], manifest['owned'])
            wrong = deepcopy(manifest)
            wrong['task_id'] = 2104
            with self.assertRaises(FixtureError):
                manifest_for(before, task_id, wrong)
        with self.assertRaisesRegex(FixtureError, 'restore_snapshot'):
            manifest_for(prepared(2112), 2112)

    def test_preparation_cannot_change_unowned_business_fields(self):
        for task_id in (2112, 2113):
            before, after = restored(task_id), prepared(task_id)
            after['preferences']['distance_unit'] = {'type': 'string', 'value': 'km'}
            with self.assertRaises(FixtureError):
                verify_prepared(before, after, task_id)
        with self.assertRaises(FixtureError):
            verify_prepared(restored(2113), prepared(2113), 2112)


if __name__ == '__main__':
    unittest.main()
