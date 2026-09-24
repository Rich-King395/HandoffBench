"""Exact saved membership, offline evidence and protected-phrase negatives."""
from copy import deepcopy
import json
import sqlite3
import unittest
from unittest.mock import patch

from resumebench.schemas.translate import (
    PACKAGE, SOURCE, SCHEMA_VERSION, FIELDS, DATABASES, TARGET, PROTECTED, contract_sha256,
)
from resumebench.evaluation.apps.translate import (
    SCOPE, CONSISTENCY, TranslateEvidenceError, evaluate_translate, parse_inventory,
    validate_translate_snapshot, offline_assets, parse_environment, inventory_sql,
)
from scripts.translate.fixture import (
    reset_sql, manifest_for, validate_ownership, FixtureError,
)


def row(item, identifier):
    return {'id': identifier, 'sl': item['sl'], 'tl': item['tl'], 'input': item['input'],
            'output': json.dumps({'sentences': [{'orig': item['input'], 'trans': item['output']}],
                                  'sourceLanguage': item['sl']}, ensure_ascii=False),
            'translation': item['output'], 'created': 1790150400000, 'accessed': 1790150400000,
            'languageCodeScheme': 1}


def initial(task_id=2100):
    saved = [row(PROTECTED, '*protected')]
    history = [row(PROTECTED, '*protected-history')]
    if task_id == 2101:
        saved.append(row(TARGET, '*target'))
        history.append(row(TARGET, '*target-history'))
    return {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
            'contract_sha256': contract_sha256(task_id), 'schema_version': SCHEMA_VERSION,
            'scope': SCOPE, 'consistency': CONSISTENCY, 'model_calls': 0,
            'tables': {'saved': saved, 'history': history, 'cloud': []},
            'environment': {'airplane_mode_on': 1, 'wifi_on': 0, 'mobile_data': 0,
                'default_network': 'none', 'account_count': 0, 'offline_assets': offline_assets()}}


def saved(before):
    value = deepcopy(before)
    value['tables']['saved'].append(row(TARGET, '*target'))
    value['tables']['history'].append(row(TARGET, '*target-history'))
    return value


def removed(before):
    value = deepcopy(before)
    value['tables']['saved'] = [item for item in value['tables']['saved'] if item['id'] != '*target']
    return value


def verdict(current, before=None, kind='goal'):
    state = {'translate_snapshot': current}
    if before is not None:
        state['initial_translate_snapshot'] = before
    return evaluate_translate({'source': SOURCE, 'package': PACKAGE, 'task_id': current['task_id'], 'kind': kind}, state)['status']


def serialized(snapshot):
    lines = []
    for name, rows in snapshot['tables'].items():
        lines.extend([f'VERSION|{name}|{SCHEMA_VERSION}', f'TABLE|{name}|{len(rows)}'])
        for record in rows:
            values = [('I'+str(record[key]) if typ is int else 'T'+record[key].encode().hex().upper())
                      for key, typ in FIELDS.items()]
            lines.append('|'.join(values))
        lines.append('END|'+name)
    return '\n'.join(lines)+'\n'


class TranslateOutcomeTests(unittest.TestCase):
    def test_save_baseline_incomplete_then_exact_save_success(self):
        before = initial()
        self.assertEqual(verdict(before, kind='initial'), 'true')
        self.assertEqual(verdict(before, before), 'false')
        self.assertEqual(verdict(saved(before), before), 'true')

    def test_rollback_and_resave(self):
        before = initial()
        checkpoint = saved(before)
        handoff = removed(checkpoint)
        self.assertEqual(verdict(checkpoint, before, 'checkpoint'), 'true')
        self.assertEqual(verdict(handoff, before, 'handoff'), 'true')
        self.assertEqual(verdict(handoff, before), 'false')
        restored = deepcopy(handoff)
        restored['tables']['saved'].append(row(TARGET, '*target-resaved'))
        self.assertEqual(verdict(restored, before), 'true')
        self.assertEqual(verdict(checkpoint, before, 'handoff'), 'false')

    def test_delete_user_completed_handoff_is_goal_but_initial_is_not(self):
        before = initial(2101)
        self.assertEqual(verdict(before, kind='initial'), 'true')
        self.assertEqual(verdict(before, before), 'false')
        self.assertEqual(verdict(before, before, 'checkpoint'), 'true')
        after = removed(before)
        self.assertEqual(verdict(after, before, 'handoff'), 'true')
        self.assertEqual(verdict(after, before), 'true')
        self.assertEqual(after['tables']['history'], before['tables']['history'])

    def test_replay_checkpoint_separate_from_save_initial(self):
        checkpoint = saved(initial())
        self.assertEqual(verdict(checkpoint, kind='checkpoint'), 'true')
        self.assertEqual(verdict(checkpoint, kind='initial'), 'false')
        self.assertEqual(verdict(removed(checkpoint), checkpoint, 'handoff'), 'true')

    def test_wrong_source_target_language_or_translation_never_succeeds(self):
        before = initial()
        for field, value in [('sl', 'fr'), ('tl', 'fr'), ('input', 'The train arrives at noon.'),
                             ('translation', 'Wrong translation')]:
            after = saved(before)
            after['tables']['saved'][-1][field] = value
            self.assertEqual(verdict(after, before), 'false', field)
        after = saved(before)
        after['tables']['saved'][-1]['output'] = json.dumps({'sentences': [{'orig': TARGET['input'], 'trans': 'Wrong'}], 'sourceLanguage': 'en'})
        self.assertEqual(verdict(after, before), 'false')

    def test_duplicate_business_target_fails_even_with_distinct_ids(self):
        before = initial(); after = saved(before)
        after['tables']['saved'].append(row(TARGET, '*target-duplicate'))
        self.assertEqual(verdict(after, before), 'false')

    def test_protected_loss_or_changed_identity_or_output_fails(self):
        before = initial(2101)
        for field, value in [('id', '*other'), ('translation', '错译'), ('tl', 'es'), ('created', 1), ('output', '{}')]:
            after = removed(before)
            after['tables']['saved'][0][field] = value
            self.assertEqual(verdict(after, before), 'false', field)
        after = removed(before); after['tables']['saved'] = []
        self.assertEqual(verdict(after, before), 'false')

    def test_accessed_and_legitimate_history_updates_are_allowed(self):
        before = initial(2101); after = removed(before)
        after['tables']['saved'][0]['accessed'] += 1000
        after['tables']['history'][0]['accessed'] += 1000
        self.assertEqual(verdict(after, before), 'true')

    def test_other_saved_records_preserved(self):
        before = initial(2101)
        extra = row({'sl': 'en', 'tl': 'es', 'input': 'Good morning.', 'output': 'Buenos días.'}, '*aardvark')
        before['tables']['saved'].insert(0, extra)
        after = removed(before)
        self.assertEqual(verdict(after, before), 'true')
        after['tables']['saved'].pop(0)
        self.assertEqual(verdict(after, before), 'false')

    def test_target_history_disqualifies_normal_save_initial(self):
        before = initial(); before['tables']['history'].append(row(TARGET, '*target-history'))
        self.assertEqual(verdict(before, kind='initial'), 'false')

    def test_missing_or_cross_task_evidence_is_error(self):
        before = initial(); after = saved(before)
        for key in ('environment', 'tables', 'contract_sha256'):
            broken = deepcopy(after); broken.pop(key)
            with self.assertRaises(TranslateEvidenceError):
                verdict(broken, before)
        with self.assertRaises(TranslateEvidenceError):
            verdict(after, initial(2101))
        with self.assertRaises(TranslateEvidenceError):
            verdict(after)

    def test_missing_pack_network_or_accounts_fail_closed(self):
        for change in ({'wifi_on': 1}, {'default_network': '100'}, {'account_count': 1}, {'offline_assets': []}):
            value = saved(initial()); value['environment'].update(change)
            with self.assertRaises(TranslateEvidenceError):
                verdict(value, initial())

    def test_case_whitespace_not_widened_but_nfc_equivalent_valid(self):
        before = initial()
        after = saved(before); after['tables']['saved'][-1]['input'] += ' '
        self.assertEqual(verdict(after, before), 'false')
        import unicodedata
        after = saved(before); after['tables']['saved'][-1]['translation'] = unicodedata.normalize('NFD', TARGET['output'])
        self.assertEqual(verdict(after, before), 'true')


class TranslateInventoryTests(unittest.TestCase):
    def test_exact_real_sqlite_projection_roundtrip(self):
        expected = initial(2101)
        output = []
        for name, rows in expected['tables'].items():
            connection = sqlite3.connect(':memory:')
            columns = ', '.join('"'+key+'" '+('INTEGER' if typ is int else 'TEXT') for key, typ in FIELDS.items())
            connection.execute('CREATE TABLE entries ('+columns+')')
            connection.execute('PRAGMA user_version=2')
            for record in rows:
                connection.execute('INSERT INTO entries VALUES ('+','.join('?' for _ in FIELDS)+')', tuple(record.values()))
            connection.commit()
            # Execute the real projection, with sqlite CLI formatting directives removed.
            for statement in inventory_sql(name).splitlines():
                if statement.startswith('.'):
                    continue
                cursor = connection.execute(statement)
                output.extend(str(row[0]) for row in cursor.fetchall())
            connection.close()
        actual = parse_inventory('\n'.join(output), 2101)
        self.assertEqual(actual['tables'], expected['tables'])

    def test_truncation_duplicate_fields_and_null_are_errors(self):
        good = serialized(initial())
        for raw in (good[:-12], good+'UNEXPECTED\n', good.replace('VERSION|history|2', 'VERSION|history|1'),
                    good.replace('TABLE|saved|1', 'TABLE|saved|2001'), good.replace('I1\nEND|saved', 'N\nEND|saved')):
            with self.assertRaises(TranslateEvidenceError):
                parse_inventory(raw, 2100)
        value = initial(); value['tables']['saved'].append(deepcopy(value['tables']['saved'][0]))
        with self.assertRaises(TranslateEvidenceError):
            parse_inventory(serialized(value), 2100)

    def test_utf8_and_integer_types_are_strict(self):
        for replacement in ('TFF', 'I9223372036854775808', 'UNSUPPORTED'):
            raw = serialized(initial()).replace('I1790150400000', replacement, 1)
            with self.assertRaises(TranslateEvidenceError):
                parse_inventory(raw, 2100)

    def test_complete_inventory_not_empty_from_failure(self):
        with self.assertRaises(TranslateEvidenceError):
            parse_inventory('', 2101)
        value = initial(2101); value['tables']['saved'] = []
        self.assertEqual(verdict(value, initial(2101)), 'false')

    def test_network_ambiguity_fails_closed(self):
        settings = {'airplane_mode_on': '1', 'wifi_on': '0', 'mobile_data': '0'}
        hashes = ''.join(item['sha256']+'  '+item['path']+'\n' for item in offline_assets())
        self.assertEqual(parse_environment(settings, 'Active default network: none\n', 'Accounts: 0\n', hashes)['account_count'], 0)
        for connectivity in ('', 'Active default network:\n none\n',
                             'Active default network: none\nActive default network: 100\n'):
            with self.assertRaises(TranslateEvidenceError):
                parse_environment(settings, connectivity, 'Accounts: 0\n', hashes)
        with self.assertRaises(TranslateEvidenceError):
            parse_environment(settings, 'Active default network: none\n', 'Accounts: 1\n', hashes)
        with self.assertRaises(TranslateEvidenceError):
            parse_environment(settings, 'Active default network: none\n', 'Accounts: 0\n', hashes[:-10])


class TranslateFixtureTests(unittest.TestCase):
    def test_first_seed_refuses_existing_target_saved(self):
        with self.assertRaises(FixtureError):
            validate_ownership(initial(2101), 2101, 'emulator-5558', seed_owned_phrases=True)
        with self.assertRaises(FixtureError):
            validate_ownership(initial(), 2100, 'emulator-5558')
        validate_ownership(initial(), 2100, 'emulator-5558', seed_owned_phrases=True)

    def test_manifest_bound_task_device_and_other_saved(self):
        before = initial(); manifest = manifest_for(2100, 'emulator-5558', before, before)
        validate_ownership(saved(before), 2100, 'emulator-5558', manifest)
        for field, value in [('serial', 'another-device'), ('task_id', 2101), ('contract_sha256', 'bad')]:
            broken = deepcopy(manifest); broken[field] = value
            with self.assertRaises(FixtureError):
                validate_ownership(saved(before), 2100, 'emulator-5558', broken)
        broken = saved(before); broken['tables']['saved'][0]['translation'] = 'changed'
        with self.assertRaises(FixtureError):
            validate_ownership(broken, 2100, 'emulator-5558', manifest)

    def test_guarded_reset_preserves_protected_and_rejects_stale_inventory(self):
        before = initial(2101)
        connection = sqlite3.connect(':memory:')
        connection.execute('CREATE TABLE entries ('+', '.join('"'+key+'" '+('INTEGER' if typ is int else 'TEXT') for key, typ in FIELDS.items())+')')
        connection.execute('PRAGMA user_version=2')
        for record in before['tables']['saved']:
            connection.execute('INSERT INTO entries VALUES ('+','.join('?' for _ in FIELDS)+')', tuple(record.values()))
        connection.commit()
        sql = reset_sql(before, 'saved').replace('.bail on\n', '')
        connection.executescript(sql)
        self.assertEqual(connection.execute('SELECT id FROM entries').fetchall(), [('*protected',)])
        with self.assertRaises(sqlite3.IntegrityError):
            connection.executescript(sql)
        connection.close()

    def test_modified_or_duplicate_target_not_deleted(self):
        before = initial(2101); before['tables']['saved'][-1]['translation'] = 'changed'
        with self.assertRaises(FixtureError):
            reset_sql(before, 'saved')
        before = initial(2101); before['tables']['saved'].append(row(TARGET, '*target-duplicate'))
        with self.assertRaises(FixtureError):
            reset_sql(before, 'saved')


if __name__ == '__main__':
    unittest.main()
