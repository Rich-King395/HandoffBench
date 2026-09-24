"""Meaningful outcome counterexamples and incomplete-evidence failures."""
from copy import deepcopy
import json
import sqlite3
import unittest
from unittest.mock import patch

from resumebench.schemas.breezy import (
    PACKAGE, SOURCE, SCHEMA, SCHEMA_VERSION, LONDON, PARIS, contract_sha256,
)
from resumebench.evaluation.apps.breezy import (
    SCOPE, CONSISTENCY, BreezyEvidenceError, evaluate_breezy, validate_breezy_snapshot,
    parse_inventory, parse_preferences, inventory_sql, read_breezy_snapshot,
    protected_inventory, business_projection,
)
from scripts.breezy.fixture import manifest_for, verify_prepared, FixtureError


def city(identity, *, order=1, source='metno'):
    row = {key: None for key in SCHEMA['locations']}
    row.update(identity)
    row.update(formatted_id=f'{identity["latitude"]:.6f}&{identity["longitude"]:.6f}&{source}',
               list_order=order, weather_source=source, current_position=0)
    return row


def initial(task_id=2104):
    london = city(LONDON)
    return {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
        'schema_version': SCHEMA_VERSION, 'scope': SCOPE, 'consistency': CONSISTENCY,
        'contract_sha256': contract_sha256(task_id),
        'tables': {'locations': [london], 'location_parameters': [{'_id': 1,
            'location_formatted_id': london['formatted_id'], 'source': 'accu',
            'parameter': 'locationKey', 'value': '2532685'}]},
        'preferences': {'temperature_unit': {'type': 'string', 'value': 'f'},
                        'last_version_code': {'type': 'int', 'value': 60202}}}


def complete(before):
    result = deepcopy(before)
    if before['task_id'] == 2104:
        result['tables']['locations'].append(city(PARIS, order=2))
        result['tables']['locations'].sort(key=lambda row: row['formatted_id'])
    else:
        result['preferences']['temperature_unit']['value'] = 'c'
    return result


def verdict(now, before=None, kind='goal'):
    state = {'breezy_snapshot': now}
    if before is not None:
        state['initial_breezy_snapshot'] = before
    return evaluate_breezy({'source': SOURCE, 'package': PACKAGE,
        'task_id': now['task_id'], 'kind': kind}, state)['status']


def raw(snapshot):
    def encode(value):
        if value is None:
            return 'N'
        if type(value) is int:
            return 'I'+str(value)
        if type(value) is float:
            return 'R'+repr(value)
        return 'T'+value.encode().hex().upper()
    lines = ['VERSION|'+str(SCHEMA_VERSION)]
    for name, fields in SCHEMA.items():
        rows = snapshot['tables'][name]
        lines.append('TABLE|'+name+'|'+str(len(rows)))
        lines.extend('|'.join(encode(row[key]) for key in fields) for row in rows)
    return '\n'.join(lines + ['END|BREEZY'])


PREFS = '<map><string name="temperature_unit">f</string><int name="last_version_code" value="60202"/></map>'


class BreezyOutcomeTests(unittest.TestCase):
    def test_normal_initial_is_not_goal_and_correct_result_passes(self):
        for task_id in (2104, 2105):
            before = initial(task_id)
            self.assertEqual(verdict(before, kind='initial'), 'true')
            self.assertEqual(verdict(before, before), 'false')
            self.assertEqual(verdict(complete(before), before), 'true')
            self.assertEqual(verdict(complete(before), kind='initial'), 'false')

    def test_context_handoff_and_temperature_rollback_are_distinct(self):
        first, second = initial(), initial(2105)
        self.assertEqual(verdict(first, first, 'checkpoint'), 'true')
        self.assertEqual(verdict(first, first, 'handoff'), 'true')
        self.assertEqual(verdict(complete(first), first, 'handoff'), 'false')
        self.assertEqual(verdict(second, second, 'checkpoint'), 'false')
        self.assertEqual(verdict(complete(second), second, 'checkpoint'), 'true')
        self.assertEqual(verdict(second, second, 'handoff'), 'true')
        self.assertEqual(verdict(complete(second), second, 'handoff'), 'false')

    def test_french_identity_requires_country_geo_id_and_coordinates(self):
        before = initial()
        for key, wrong_value in [('country_code', 'US'), ('country', 'United States'),
                                 ('city_id', '999'), ('latitude', 33.66), ('timezone', 'America/Chicago')]:
            now = complete(before)
            row = next(row for row in now['tables']['locations'] if row['city'] == 'Paris')
            row[key] = wrong_value
            self.assertEqual(verdict(now, before), 'false', key)

    def test_same_name_duplicate_or_unrelated_extra_city_does_not_pass(self):
        before = initial()
        for extra in (city(PARIS, order=3, source='openmeteo'),
                      {**city(PARIS, order=3, source='other'), 'city': 'Lyon', 'city_id': '2996944'}):
            now = complete(before)
            now['tables']['locations'].append(extra)
            now['tables']['locations'].sort(key=lambda row: row['formatted_id'])
            self.assertEqual(verdict(now, before), 'false')

    def test_existing_city_identity_sources_order_and_parameters_protected(self):
        before = initial()
        for table, field, value in [('locations', 'weather_source', 'openmeteo'),
                                     ('locations', 'custom_name', 'Changed'),
                                     ('location_parameters', 'value', 'wrong')]:
            now = complete(before)
            row = next(row for row in now['tables'][table]
                if table == 'location_parameters' or row['city'] == 'London')
            row[field] = value
            self.assertEqual(verdict(now, before), 'false')
        now = complete(before)
        now['tables']['locations'] = [row for row in now['tables']['locations'] if row['city'] != 'London']
        now['tables']['location_parameters'] = []
        self.assertEqual(verdict(now, before), 'false')

    def test_relative_order_allows_insertion_but_not_existing_city_reordering(self):
        before = initial()
        extra = {**city(LONDON, order=2, source='other'), 'city': 'Oxford', 'city_id': '2640729'}
        before['tables']['locations'].append(extra)
        before['tables']['locations'].sort(key=lambda row: row['formatted_id'])
        now = complete(before)
        next(row for row in now['tables']['locations'] if row['city'] == 'Paris')['list_order'] = 3
        self.assertEqual(verdict(now, before), 'true')
        for row in now['tables']['locations']:
            if row['city'] in ('London', 'Oxford'):
                row['list_order'] = 3-row['list_order']
        self.assertEqual(verdict(now, before), 'false')

    def test_unit_requires_explicit_celsius_and_other_units_are_protected(self):
        before = initial(2105)
        for value in ('', 'regional', 'f', 'k'):
            now = complete(before)
            now['preferences']['temperature_unit']['value'] = value
            self.assertEqual(verdict(now, before), 'false')
        now = complete(before)
        now['preferences']['speed_unit'] = {'type': 'string', 'value': 'kmph'}
        self.assertEqual(verdict(now, before), 'false')

    def test_missing_private_evidence_is_error_not_false(self):
        with self.assertRaises(BreezyEvidenceError):
            evaluate_breezy({'source': SOURCE, 'package': PACKAGE, 'task_id': 2104, 'kind': 'goal'}, {})
        with self.assertRaises(BreezyEvidenceError):
            verdict(complete(initial()))

    def test_contract_or_task_binding_tampering_is_error(self):
        for key, value in [('contract_sha256', '0'*64), ('task_id', 2105)]:
            now = complete(initial())
            now[key] = value
            with self.assertRaises(BreezyEvidenceError):
                validate_breezy_snapshot(now)


class BreezyReaderTests(unittest.TestCase):
    def test_inventory_sql_reads_real_sqlite_unicode_and_preserves_business_fields(self):
        before = complete(initial())
        before['tables']['locations'][0]['custom_name'] = "Paris | l'été\n☀"
        with sqlite3.connect(':memory:') as database:
            database.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
            for table, fields in SCHEMA.items():
                declarations = ','.join('"'+name+'" '+{str: 'TEXT', int: 'INTEGER', float: 'REAL'}[kind]
                                        for name, kind in fields.items())
                database.execute(f'CREATE TABLE "{table}" ({declarations})')
                markers = ','.join('?' for _ in fields)
                database.executemany(f'INSERT INTO "{table}" VALUES ({markers})',
                    [tuple(row[name] for name in fields) for row in before['tables'][table]])
            database.commit()
            output = []
            for statement in inventory_sql().splitlines():
                if not statement or statement.startswith('.'):
                    continue
                cursor = database.execute(statement)
                if cursor.description:
                    output.extend(str(row[0]) for row in cursor.fetchall())
            parsed = parse_inventory('\n'.join(output), PREFS, 2104)
            self.assertEqual(business_projection(parsed), business_projection(before))
            with self.assertRaises(sqlite3.OperationalError):
                database.execute('DELETE FROM locations')

    def test_typed_inventory_and_preferences_round_trip(self):
        before = initial()
        parsed = parse_inventory(raw(before), PREFS, 2104)
        self.assertEqual(business_projection(parsed), business_projection(before))

    def test_missing_table_truncated_rows_schema_or_extra_output_error(self):
        good = raw(initial())
        for bad in (good.replace('VERSION|26', 'VERSION|25'), good.replace('TABLE|locations|1', 'TABLE|locations|2'),
                    good.removesuffix('END|BREEZY'), good+'\nextra', good.replace('TABLE|location_parameters|1', '')):
            with self.assertRaises(BreezyEvidenceError):
                parse_inventory(bad, PREFS, 2104)

    def test_cache_preferences_ignored_unknown_business_settings_preserved(self):
        value = parse_preferences(PREFS.replace('</map>', '<long name="weather_manual_update_last_timestamp" value="999"/>'
            '<string name="weather_manual_update_last_location_id">anything</string>'
            '<boolean name="another_setting" value="true"/></map>'))
        self.assertNotIn('weather_manual_update_last_timestamp', value)
        self.assertEqual(value['another_setting'], {'type': 'boolean', 'value': True})

    def test_only_known_refresh_bookkeeping_is_ignored_and_units_remain_protected(self):
        baseline = parse_preferences(PREFS)
        refreshed = PREFS.replace('</map>', '<long name="weather_update_last_timestamp" value="1790168969085"/>'
            '<long name="weather_manual_update_last_timestamp" value="1790168969086"/>'
            '<string name="weather_manual_update_last_location_id">London</string></map>')
        self.assertEqual(parse_preferences(refreshed), baseline)
        changed_unit = refreshed.replace('>f</string>', '>c</string>')
        self.assertNotEqual(parse_preferences(changed_unit), baseline)
        changed_policy = refreshed.replace('</map>', '<int name="weather_update_interval" value="60"/></map>')
        self.assertIn('weather_update_interval', parse_preferences(changed_policy))
        self.assertNotEqual(parse_preferences(changed_policy), baseline)
        for task_id in (2104, 2105):
            before = initial(task_id)
            after = complete(before)
            after['preferences']['weather_update_interval'] = {'type': 'int', 'value': 60}
            self.assertEqual(verdict(after, before), 'false')

    def test_xml_corruption_duplicates_nan_and_unknown_tags_error(self):
        for xml in ('<map>', '<map><string name="x"/><string name="x"/></map>',
                    '<map><float name="x" value="NaN"/></map>', '<map><blob name="x" value="1"/></map>'):
            with self.assertRaises(BreezyEvidenceError):
                parse_preferences(xml)

    def test_orphan_duplicate_city_id_or_invalid_coordinate_error(self):
        for change in ('orphan', 'duplicate', 'nan'):
            snapshot = initial()
            if change == 'orphan':
                snapshot['tables']['location_parameters'][0]['location_formatted_id'] = 'missing'
            elif change == 'duplicate':
                snapshot['tables']['locations'].append(deepcopy(snapshot['tables']['locations'][0]))
            else:
                snapshot['tables']['locations'][0]['latitude'] = float('nan')
            with self.assertRaises(BreezyEvidenceError):
                validate_breezy_snapshot(snapshot)

    def test_reader_requires_two_equal_combined_projections_and_never_writes(self):
        outputs = [raw(initial()), PREFS, raw(initial()), PREFS]
        calls = []
        def run(args, **kwargs):
            calls.append((args, kwargs))
            return type('Result', (), {'returncode': 0, 'stderr': '', 'stdout': outputs.pop(0)})()
        with patch('resumebench.evaluation.apps.breezy.subprocess.run', side_effect=run):
            result = read_breezy_snapshot('adb', 'emulator-test', 2104)
        self.assertEqual(result['tables'], initial()['tables'])
        self.assertEqual(len(calls), 4)
        self.assertTrue(all('-readonly' in args[-1] or ' cat ' in args[-1] for args, _ in calls))
        self.assertIn('PRAGMA query_only=ON', calls[0][1]['input'])

    def test_changing_business_settings_and_read_errors_raise(self):
        outputs = []
        for number in range(4):
            outputs += [raw(initial()), PREFS.replace('</map>', f'<int name="changed" value="{number}"/></map>')]
        def run(*args, **kwargs):
            return type('Result', (), {'returncode': 0, 'stderr': '', 'stdout': outputs.pop(0)})()
        with patch('resumebench.evaluation.apps.breezy.subprocess.run', side_effect=run):
            with self.assertRaisesRegex(BreezyEvidenceError, 'changed_during_read'):
                read_breezy_snapshot('adb', 'emulator-test', 2104)

    def test_command_failure_and_stderr_are_errors_not_empty_inventories(self):
        for returncode, stderr in ((1, ''), (0, 'permission denied')):
            result = type('Result', (), {'returncode': returncode, 'stderr': stderr, 'stdout': ''})()
            with self.subTest(returncode=returncode, stderr=stderr):
                with patch('resumebench.evaluation.apps.breezy.subprocess.run', return_value=result):
                    with self.assertRaisesRegex(BreezyEvidenceError, 'read_failed_or_oversized'):
                        read_breezy_snapshot('adb', 'emulator-test', 2104)


class BreezyFixtureTests(unittest.TestCase):
    def test_task_bound_manifest_reuse_and_ui_only_unit_normalization(self):
        before = initial(2105)
        manifest = manifest_for(before, 2105)
        changed = complete(before)
        self.assertEqual(manifest_for(changed, 2105, manifest)['owned'], manifest['owned'])
        self.assertTrue(verify_prepared(changed, before, 2105))
        self.assertTrue(verify_prepared(before, changed, 2105, checkpoint=True))

    def test_existing_target_requires_snapshot_not_unowned_deletion(self):
        with self.assertRaisesRegex(FixtureError, 'restore_snapshot'):
            manifest_for(complete(initial()), 2104)

    def test_manifest_other_task_and_protected_preference_change_rejected(self):
        before = initial()
        manifest = manifest_for(before, 2104)
        wrong = deepcopy(manifest)
        wrong['task_id'] = 2105
        with self.assertRaises(FixtureError):
            manifest_for(before, 2104, wrong)
        wrong = deepcopy(before)
        wrong['preferences']['distance_unit'] = {'type': 'string', 'value': 'km'}
        with self.assertRaises(FixtureError):
            manifest_for(wrong, 2104, manifest)


if __name__ == '__main__':
    unittest.main()
