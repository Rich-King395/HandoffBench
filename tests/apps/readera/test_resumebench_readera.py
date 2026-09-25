"""ReadEra exact identities, protection, persistent evidence and fixture ownership."""
from copy import deepcopy
from pathlib import Path
import sqlite3
import json
import tempfile
import unittest
from unittest.mock import patch

from resumebench.schemas.readera import PACKAGE, SOURCE, SCHEMA, SCHEMA_VERSION, MATERIALS, contract
from resumebench.evaluation.apps.readera import (
    SCOPE, CONSISTENCY, ReadEraEvidenceError, evaluate_readera, validate_readera_snapshot,
    parse_inventory, inventory_sql, read_readera_snapshot,
)
from scripts.readera.fixture import prepare_operations, transaction_sql, FixtureError, validate_assets
from scripts.readera.configuration import fragment, control_selector
from scripts.readera.generate_fixtures import build
from resumebench.agents.reference import validate_plan, matching_nodes
from resumebench.evaluation.checks import Checker


def imported(task=2098):
    tables = {name: [] for name in SCHEMA}
    for index, item in enumerate(MATERIALS.values(), start=1):
        doc = {field: None for field in SCHEMA['docs']}
        doc.update(doc_id=index, doc_uri=item['uri'], doc_sha1=item['sha1'], doc_active=1,
                   doc_format=item['format'], doc_file_name_title=item['title'], doc_file_size=item['bytes'],
                   doc_title=item['title'] if item['format'] == 'EPUB' else None, doc_authors='ResumeBench',
                   doc_delete_time=0, doc_favorites_time=0, doc_to_read_time=0, doc_have_read_time=0,
                   doc_bookmarks='[]')
        tables['docs'].append(doc)
        file = {field: None for field in SCHEMA['files']}
        file.update(file_id=index, doc_id=index, file_uri='file://' + item['path'], file_path=item['path'],
                    file_file_name_title=item['title'], file_file_size=item['bytes'], file_alive=1)
        tables['files'].append(file)
    return {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task,
            'schema_version': SCHEMA_VERSION, 'scope': SCOPE, 'consistency': CONSISTENCY,
            'tables': tables, 'file_hashes': {item['path']: item['sha256'] for item in MATERIALS.values()}}


def prepared(task=2098):
    return prepare_operations(imported(task), task)[2]


def completed(initial):
    current = deepcopy(initial)
    spec = contract(initial['task_id'])
    target = next(row for row in current['tables']['docs'] if row['doc_uri'] == spec['target']['uri'])
    target[spec['operation_field']] = 0 if spec.get('source_task_id', initial['task_id']) == 2106 else 1790154439973
    return current


def verdict(current, initial=None, kind='goal'):
    state = {'readera_snapshot': current}
    if initial is not None:
        state['initial_readera_snapshot'] = initial
    return evaluate_readera({'source': SOURCE, 'package': PACKAGE, 'task_id': current['task_id'], 'kind': kind}, state)['status']


class ReadEraOutcomeTests(unittest.TestCase):
    def test_both_normal_initials_are_incomplete_and_correct_operation_passes(self):
        for task in (2098, 2099):
            initial = prepared(task)
            self.assertEqual(verdict(initial, kind='initial'), 'true')
            self.assertEqual(verdict(initial, initial), 'false')
            self.assertEqual(verdict(completed(initial), initial), 'true')
            self.assertEqual(verdict(completed(initial), kind='initial'), 'false')

    def test_handoff_distinguishes_context_switch_from_user_completion(self):
        first, second = prepared(2098), prepared(2099)
        self.assertEqual(verdict(first, first, 'handoff'), 'true')
        self.assertEqual(verdict(completed(first), first, 'handoff'), 'false')
        self.assertEqual(verdict(second, second, 'handoff'), 'false')
        self.assertEqual(verdict(completed(second), second, 'handoff'), 'true')
        self.assertEqual(verdict(second, kind='checkpoint'), 'true')

    def test_wrong_document_and_membership_do_not_complete(self):
        initial = prepared(2098)
        wrong = deepcopy(initial)
        wrong['tables']['docs'][1]['doc_to_read_time'] = 5
        self.assertEqual(verdict(wrong, initial), 'false')
        second = prepared(2099)
        wrong = deepcopy(second)
        wrong['tables']['docs'][1]['doc_favorites_time'] = 5
        self.assertEqual(verdict(wrong, second), 'false')

    def test_protected_favorite_to_read_have_read_and_content_fail(self):
        for task in (2098, 2099):
            initial = prepared(task)
            protect = 1 if task == 2098 else 0
            for field, value in [('doc_favorites_time', 0), ('doc_to_read_time', 8),
                                 ('doc_have_read_time', 8), ('doc_bookmarks', '[1]')]:
                current = completed(initial)
                current['tables']['docs'][protect][field] = value
                self.assertEqual(verdict(current, initial), 'false')
            current = completed(initial)
            current['file_hashes'][contract(task)['protected']['path']] = '0' * 64
            self.assertEqual(verdict(current, initial), 'false')

    def test_replaced_id_title_only_match_and_duplicate_file_fail(self):
        initial = prepared()
        current = completed(initial)
        current['tables']['docs'][0]['doc_sha1'] = '0' * 40
        self.assertEqual(verdict(current, initial), 'false')
        current = completed(initial)
        current['tables']['docs'][0]['doc_id'] = 3
        current['tables']['docs'].sort(key=lambda row: row['doc_id'])
        current['tables']['files'][0]['doc_id'] = 3
        self.assertEqual(verdict(current, initial), 'false')
        current = completed(initial)
        current['tables']['files'].append({**current['tables']['files'][0], 'file_id': 3,
                                           'file_path': '/storage/emulated/0/Download/copy.pdf',
                                           'file_uri': 'file:///storage/emulated/0/Download/copy.pdf'})
        self.assertEqual(verdict(current, initial), 'false')

    def test_other_collections_and_documents_are_protected(self):
        initial = prepared()
        current = completed(initial)
        current['tables']['colls'].append({'coll_id': 1, 'coll_uri': 'one', 'coll_title': 'Unrequested',
                                           'coll_child': 0, 'coll_active_time': 1})
        self.assertEqual(verdict(current, initial), 'false')
        current = completed(initial)
        current['tables']['docs'].append({**current['tables']['docs'][1], 'doc_id': 3, 'doc_uri': 'different'})
        self.assertEqual(verdict(current, initial), 'false')

    def test_normal_reading_fields_are_outside_projection_and_membership_time_is_not_identity(self):
        self.assertFalse({'doc_position', 'doc_last_read_time', 'doc_activity_time'} & set(SCHEMA['docs']))
        initial = prepared()
        current = completed(initial)
        current['tables']['docs'][1]['doc_favorites_time'] += 900
        self.assertEqual(verdict(current, initial), 'true')

    def test_missing_evidence_schema_task_binding_or_foreign_keys_are_errors(self):
        initial = prepared()
        for modify in [lambda s: s.pop('file_hashes'), lambda s: s.update(schema_version=111),
                       lambda s: s['tables']['files'][0].update(doc_id=999)]:
            current = completed(initial); modify(current)
            with self.assertRaises(ReadEraEvidenceError):
                verdict(current, initial)
        current = completed(initial); current['task_id'] = 2099
        with self.assertRaises(ReadEraEvidenceError):
            verdict(current, initial)
        with self.assertRaises(ReadEraEvidenceError):
            verdict(completed(initial))


class ReadEraFixtureTests(unittest.TestCase):
    def test_assets_regenerate_identically_and_validate(self):
        validate_assets()
        with tempfile.TemporaryDirectory() as directory:
            manifest = build(Path(directory), validate=False)
            self.assertEqual({r['filename']: r['sha256'] for r in manifest['files']},
                             {item['filename']: item['sha256'] for item in MATERIALS.values()})

    def test_reset_requires_exact_manifest_task_and_identities(self):
        before = imported()
        manifest, operations, initial = prepare_operations(before, 2098)
        _, _, reset = prepare_operations(completed(initial), 2098, manifest=manifest)
        self.assertEqual(reset['tables'], initial['tables'])
        self.assertEqual(len(operations), 2)
        other = deepcopy(manifest); other['task_id'] = 2099
        with self.assertRaises(FixtureError):
            prepare_operations(initial, 2098, manifest=other)
        broken = deepcopy(initial); broken['file_hashes'][MATERIALS['pdf']['path']] = 'f' * 64
        with self.assertRaises(FixtureError):
            prepare_operations(broken, 2098)

    def test_guarded_transaction_updates_only_owned_rows_and_rejects_stale_read(self):
        before = imported()
        _, operations, expected = prepare_operations(before, 2098)
        connection = sqlite3.connect(':memory:')
        for table, fields in SCHEMA.items():
            declarations = ['"' + key + '" ' + ('INTEGER' if typ is int else 'TEXT') for key, typ in fields.items()]
            if table == 'docs':
                declarations += ['doc_activity_time INTEGER', 'doc_last_read_time INTEGER']
            connection.execute('CREATE TABLE "' + table + '" (' + ','.join(declarations) + ')')
            for row in before['tables'][table]:
                connection.execute('INSERT INTO "' + table + '" (' + ','.join(row) + ') VALUES (' + ','.join('?' for _ in row) + ')', list(row.values()))
        connection.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
        sql = transaction_sql(before, operations).replace('.bail on\n', '')
        connection.executescript(sql)
        for table, fields in SCHEMA.items():
            actual = [dict(zip(fields, row)) for row in connection.execute('SELECT ' + ','.join(fields) + ' FROM "' + table + '"')]
            self.assertEqual(actual, expected['tables'][table])
        with self.assertRaises(sqlite3.IntegrityError):
            connection.executescript(sql)
        connection.close()


class ReadEraParserAndConfigurationTests(unittest.TestCase):
    def test_bounded_typed_parser_rejects_missing_trailer_and_wrong_version(self):
        lines = [f'VERSION|{SCHEMA_VERSION}'] + [f'TABLE|{table}|0' for table in SCHEMA] + ['END|READERA']
        self.assertEqual(parse_inventory('\n'.join(lines), 2098)['tables'], {name: [] for name in SCHEMA})
        for raw in ('\n'.join(lines[:-1]), '\n'.join(lines) + '\nEXTRA', '\n'.join(lines).replace('VERSION|110', 'VERSION|111')):
            with self.assertRaises(ReadEraEvidenceError):
                parse_inventory(raw, 2098)
        self.assertIn('PRAGMA query_only=ON;', inventory_sql())
        self.assertIn('BEGIN;', inventory_sql())

    def test_serial_and_expired_deadline_rejected_before_running_command(self):
        with patch('resumebench.evaluation.apps.readera.subprocess.run') as run:
            for serial, deadline in (('', None), ('emulator-5558', 0)):
                with self.assertRaises(ReadEraEvidenceError):
                    read_readera_snapshot('adb', serial, 2098, deadline=deadline)
            run.assert_not_called()

    def test_references_budget_and_ui_checks_are_valid(self):
        data = fragment()
        self.assertEqual(len(data['tasks']), 4)
        self.assertEqual(len(data['scenarios']), 4)
        for plan in data['references'].values():
            validate_plan(plan)
            self.assertLessEqual(len(plan['steps']), 5)
        Checker({'version': 2, 'checks': {name: rule for name, rule in data['checks'].items() if 'source' not in rule}})
        for flow in data['flows'].values():
            for boundary in ('before_check', 'after_check'):
                self.assertEqual(data['checks'][flow[boundary]]['source'], SOURCE)

    def test_measured_library_and_reader_activities_are_not_interchangeable(self):
        from scripts.readera.configuration import LIBRARY_ACTIVITY, READING_ACTIVITY
        data = fragment()
        checker = Checker({'version': 2, 'checks': {name: rule for name, rule in data['checks'].items() if 'source' not in rule}})
        fixtures = Path(__file__).parent / 'fixtures'
        for name, check, activity, wrong in (
                ('library', 'readera_2098_initial_ui', LIBRARY_ACTIVITY, READING_ACTIVITY),
                ('hidden_reader', 'readera_2098_hidden_controls', READING_ACTIVITY, LIBRARY_ACTIVITY),
                ('reader_toolbar', 'readera_2098_handoff_ui', READING_ACTIVITY, LIBRARY_ACTIVITY)):
            with self.subTest(fixture=name):
                state = json.loads((fixtures / (name + '.json')).read_text())
                self.assertEqual(state['activity'], [activity])
                self.assertEqual(checker.check(check, state)['status'], 'true')
                mismatched = {**state, 'activity': [wrong]}
                self.assertEqual(checker.check(check, mismatched)['status'], 'false')
        reader_checks = {name for name, rule in data['checks'].items() if rule.get('activity') == READING_ACTIVITY}
        self.assertEqual(reader_checks, {'readera_2098_handoff_ui', 'readera_2098_hidden_controls',
                                         'readera_2107_handoff_ui', 'readera_2107_hidden_controls'})

    def test_reader_reveal_waits_for_loaded_controls_and_never_matches_visible_toolbar(self):
        data = fragment()
        checker = Checker({'version': 2, 'checks': {name: rule for name, rule in data['checks'].items() if 'source' not in rule}})
        fixtures = Path(__file__).parent / 'fixtures'
        name = 'readera_2098_hidden_controls'
        transition = json.loads((fixtures / 'opening_transition.json').read_text())
        loaded = json.loads((fixtures / 'loaded_reader.json').read_text())
        toolbar = json.loads((fixtures / 'reader_toolbar.json').read_text())
        self.assertEqual(checker.check(name, transition)['status'], 'false')
        self.assertEqual(checker.check(name, loaded)['status'], 'true')
        self.assertEqual(checker.check(name, toolbar)['status'], 'false')
        # Either toolbar marker is sufficient to forbid the toggle, including
        # a partial toolbar frame where the title and Exit have not coappeared.
        for marker in ('api', 'un'):
            partial = {**loaded, 'xml': loaded['xml'].replace('</hierarchy>',
                '<node package="org.readera" resource-id="org.readera:id/' + marker + '" /></hierarchy>')}
            self.assertEqual(checker.check(name, partial)['status'], 'false')
        flow = data['flows']['readera_2098_view_weekend']
        self.assertEqual(flow['max_transitions'], 2)
        self.assertEqual(flow['states']['hidden_controls']['next'], 'handoff')
        self.assertEqual(flow['states']['hidden_controls']['action'],
                         {'op': 'click', 'target': 'readera_2098_reader_canvas'})
        self.assertTrue(flow['states']['handoff']['terminal'])

    def test_reference_control_is_bound_to_book_row(self):
        xml = '''<hierarchy><node package="org.readera" resource-id="org.readera:id/rz"><node package="org.readera" resource-id="org.readera:id/uk" text="ResumeBench Reading Sample"/><node package="org.readera" resource-id="org.readera:id/ed" content-desc="Add to Favorites"/></node><node package="org.readera" resource-id="org.readera:id/rz"><node package="org.readera" resource-id="org.readera:id/uk" text="ResumeBench Weekend Guide"/><node package="org.readera" resource-id="org.readera:id/ed" content-desc="Add to Favorites"/></node></hierarchy>'''
        matches = matching_nodes(xml, control_selector(MATERIALS['pdf']['title'], 'ed', 'Add to Favorites'))
        self.assertEqual(len(matches), 1)
        self.assertEqual(len(matching_nodes(xml, control_selector('Unknown', 'ed', 'Add to Favorites'))), 0)


if __name__ == '__main__':
    unittest.main()
