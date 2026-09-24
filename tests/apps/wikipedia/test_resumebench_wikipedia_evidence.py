"""Offline regression coverage for schema-35 membership and owned restoration."""
from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import wikipedia_evidence as evidence
from scripts.wikipedia import fixture


# Independent schema copied from the device's PRAGMA user_version=35 evidence.
DDL = '''
PRAGMA user_version=35;
CREATE TABLE ReadingList (listTitle TEXT NOT NULL, description TEXT, mtime INTEGER NOT NULL,
atime INTEGER NOT NULL, id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, sizeBytes INTEGER NOT NULL,
dirty INTEGER NOT NULL, remoteId INTEGER NOT NULL);
CREATE TABLE ReadingListPage (wiki TEXT NOT NULL, namespace INTEGER NOT NULL, displayTitle TEXT NOT NULL,
apiTitle TEXT NOT NULL, description TEXT, thumbUrl TEXT, listId INTEGER NOT NULL,
id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL, mtime INTEGER NOT NULL, atime INTEGER NOT NULL,
offline INTEGER NOT NULL, status INTEGER NOT NULL, sizeBytes INTEGER NOT NULL, lang TEXT NOT NULL,
revId INTEGER NOT NULL, remoteId INTEGER NOT NULL);
'''


def connection():
    db = sqlite3.connect(':memory:')
    db.executescript(DDL)
    db.execute("INSERT INTO ReadingList VALUES ('',NULL,10,10,1,500,1,-1)")
    db.execute("INSERT INTO ReadingListPage VALUES ('en.wikipedia.org',0,'Android (operating system)',"
               "'Android_(operating_system)',NULL,NULL,1,1,10,10,1,1,500,'en',1,-1)")
    db.commit()
    return db


def output(db):
    rows = []
    for line in evidence.inventory_sql().splitlines():
        if not line or line.startswith('.'):
            continue
        cursor = db.execute(line)
        if cursor.description:
            rows.extend(str(row[0]) for row in cursor.fetchall())
    db.execute('PRAGMA query_only=OFF')
    return '\n'.join(rows) + '\n'


def snapshot(db, task=2026):
    return evidence.parse_inventory(output(db), task)


def execute(db, script):
    db.executescript('\n'.join(line for line in script.splitlines() if not line.startswith('.')))


def seed(db, task):
    before = snapshot(db, task)
    manifest, operations, expected = fixture.seed_operations(before, task, timestamp_ms=100000)
    execute(db, fixture.transaction_sql(before, operations))
    assert snapshot(db, task)['tables'] == expected['tables']
    return manifest, snapshot(db, task)


def rule(task, kind='goal'):
    return {'source': evidence.SOURCE, 'package': evidence.PACKAGE, 'task_id': task, 'kind': kind}


def score(initial, current=None, kind='goal'):
    return evidence.evaluate_wikipedia(rule(initial['task_id'], kind),
                                      {'wikipedia_snapshot': current or initial, 'initial_wikipedia_snapshot': initial})['status']


def add_target(db, task, *, delete_source=False):
    rows = snapshot(db, task)['tables']
    bound = evidence.bindings(rows, task)
    identity = max(row['id'] for row in rows['ReadingListPage']) + 1
    db.execute(fixture.insert_sql('ReadingListPage', fixture.fresh_page(identity, bound['destination']['id'], evidence.TARGET, 30)))
    if delete_source:
        db.execute("UPDATE ReadingListPage SET status=2 WHERE listId=? AND apiTitle='Golden_Gate_Bridge'", (bound['source']['id'],))
    db.commit()


class WikipediaEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.db = connection()
        self.addCleanup(self.db.close)

    def test_save_requires_target_in_original_destination(self):
        manifest, initial = seed(self.db, 2026)
        # No second task is prepared: 2026 must own its entire required state.
        self.assertEqual({r['listTitle'] for r in initial['tables']['ReadingList']},
                         {'', 'ResumeBench 2026 Trip', 'ResumeBench 2026 Keep'})
        self.assertEqual(manifest['initial_contract'], fixture.SOURCE_SAVE_INITIAL_CONTRACT)
        protected_id = evidence.bindings(initial['tables'], 2026)['protected']['id']
        self.assertEqual({evidence.article_key(r) for r in initial['tables']['ReadingListPage']
                          if r['listId'] == protected_id}, {evidence.TARGET, evidence.KEEPER})
        self.assertEqual(score(initial, kind='initial'), 'true')
        self.assertEqual(score(initial), 'false')
        add_target(self.db, 2026)
        self.assertEqual(score(initial, snapshot(self.db)), 'true')

    def test_source_save_preserves_both_original_keep_memberships(self):
        _, initial = seed(self.db, 2026)
        bound = evidence.bindings(initial['tables'], 2026)
        protected = [row for row in initial['tables']['ReadingListPage']
                     if row['listId'] == bound['protected']['id']]
        add_target(self.db, 2026)
        current = snapshot(self.db)
        for member in protected:
            for change in ('delete', 'recreate', 'move_to_destination'):
                bad = deepcopy(current)
                pages = bad['tables']['ReadingListPage']
                changed = next(row for row in pages if row['id'] == member['id'])
                if change == 'delete':
                    pages.remove(changed)
                elif change == 'recreate':
                    changed['id'] = max(row['id'] for row in pages) + 1
                else:
                    pages[:] = [row for row in pages if row['listId'] != bound['destination']['id']]
                    changed['listId'] = bound['destination']['id']
                pages.sort(key=lambda row: row['id'])
                with self.subTest(article=member['apiTitle'], change=change):
                    self.assertEqual(score(initial, bad), 'false')

    def test_source_save_still_rejects_extra_default_saved_membership(self):
        _, initial = seed(self.db, 2026)
        add_target(self.db, 2026)
        current = snapshot(self.db)
        target = deepcopy(current['tables']['ReadingListPage'][-1])
        target.update(id=target['id'] + 1, listId=1)
        current['tables']['ReadingListPage'].append(target)
        self.assertEqual(score(initial, current), 'false')

    def test_legacy_single_member_initial_is_not_reinterpreted_as_current_contract(self):
        _, initial = seed(self.db, 2026)
        initial['tables']['ReadingListPage'] = [row for row in initial['tables']['ReadingListPage']
                                              if evidence.article_key(row) != evidence.TARGET]
        self.assertEqual(score(initial, kind='initial'), 'false')
        with self.assertRaisesRegex(evidence.WikipediaEvidenceError, 'invalid_wikipedia_initial_binding'):
            score(initial)

    def test_move_copy_only_is_not_success_and_tombstone_or_purge_is(self):
        _, initial = seed(self.db, 2027)
        add_target(self.db, 2027)
        self.assertEqual(score(initial, snapshot(self.db, 2027)), 'false')
        source = evidence.bindings(initial['tables'], 2027)['source']['id']
        self.db.execute("UPDATE ReadingListPage SET status=2 WHERE listId=? AND apiTitle='Golden_Gate_Bridge'", (source,))
        self.db.commit()
        self.assertEqual(score(initial, snapshot(self.db, 2027)), 'true')
        self.db.execute('DELETE FROM ReadingListPage WHERE status=2'); self.db.commit()
        self.assertEqual(score(initial, snapshot(self.db, 2027)), 'true')

    def test_move_may_reuse_source_membership_identity(self):
        _, initial = seed(self.db, 2027)
        dest = evidence.bindings(initial['tables'], 2027)['destination']['id']
        self.db.execute("UPDATE ReadingListPage SET listId=? WHERE apiTitle='Golden_Gate_Bridge'", (dest,))
        self.db.commit()
        self.assertEqual(score(initial, snapshot(self.db, 2027)), 'true')

    def test_queued_saved_forced_status_and_background_cache_changes(self):
        _, initial = seed(self.db, 2026); add_target(self.db, 2026)
        for status in (0, 1, 3):
            with self.subTest(status=status):
                self.db.execute('UPDATE ReadingListPage SET status=?,offline=0,atime=99,mtime=100,sizeBytes=123,revId=44,remoteId=7,description=?,thumbUrl=?,displayTitle=?',
                                (status, 'refreshed', 'https://upload.wikimedia.org/test.png', 'refreshed display'))
                self.db.execute('UPDATE ReadingList SET atime=99,mtime=100,sizeBytes=123,dirty=0,remoteId=99')
                self.db.commit()
                self.assertEqual(score(initial, snapshot(self.db)), 'true')

    def test_deleted_destination_is_not_saved(self):
        _, initial = seed(self.db, 2026); add_target(self.db, 2026)
        self.db.execute("UPDATE ReadingListPage SET status=2 WHERE apiTitle='Golden_Gate_Bridge'"); self.db.commit()
        self.assertEqual(score(initial, snapshot(self.db)), 'false')

    def test_exact_article_identity_not_display_text(self):
        _, initial = seed(self.db, 2026); add_target(self.db, 2026)
        good = snapshot(self.db)
        for key, value in [('wiki', 'de.wikipedia.org'), ('lang', 'de'), ('namespace', 1), ('apiTitle', 'San_Francisco')]:
            changed = deepcopy(good); changed['tables']['ReadingListPage'][-1][key] = value
            with self.subTest(key=key):
                self.assertEqual(score(initial, changed), 'false')

    def test_duplicate_target_and_wrong_list_fail(self):
        _, initial = seed(self.db, 2026); add_target(self.db, 2026)
        good = snapshot(self.db)
        changed = deepcopy(good); row = deepcopy(changed['tables']['ReadingListPage'][-1]); row['id'] += 1
        changed['tables']['ReadingListPage'].append(row)
        self.assertEqual(score(initial, changed), 'false')
        changed = deepcopy(good); changed['tables']['ReadingListPage'][-1]['listId'] = 1
        self.assertEqual(score(initial, changed), 'false')

    def test_existing_default_list_and_android_member_are_protected(self):
        _, initial = seed(self.db, 2026); add_target(self.db, 2026)
        good = snapshot(self.db)
        for table, field, value in [('ReadingList', 'description', 'changed'), ('ReadingList', 'listTitle', 'renamed'),
                                    ('ReadingListPage', 'apiTitle', 'Android'), ('ReadingListPage', 'status', 2),
                                    ('ReadingListPage', 'listId', 2)]:
            changed = deepcopy(good); changed['tables'][table][0][field] = value
            with self.subTest(field=field):
                self.assertEqual(score(initial, changed), 'false')

    def test_same_title_recreated_list_or_protected_member_fails(self):
        _, initial = seed(self.db, 2026); add_target(self.db, 2026)
        good = snapshot(self.db)
        changed = deepcopy(good)
        changed['tables']['ReadingList'][-1]['id'] = 100
        changed['tables']['ReadingListPage'][1]['listId'] = 100
        self.assertEqual(score(initial, changed), 'false')
        changed = deepcopy(good); changed['tables']['ReadingListPage'][1]['id'] = 100
        changed['tables']['ReadingListPage'].sort(key=lambda row: row['id'])
        self.assertEqual(score(initial, changed), 'false')

    def test_move_preserves_keeper_in_inbox(self):
        _, initial = seed(self.db, 2027); add_target(self.db, 2027, delete_source=True)
        self.db.execute("UPDATE ReadingListPage SET status=2 WHERE apiTitle='San_Francisco'"); self.db.commit()
        self.assertEqual(score(initial, snapshot(self.db, 2027)), 'false')

    def test_missing_or_other_task_initial_binding_is_error(self):
        _, initial = seed(self.db, 2026)
        with self.assertRaises(evidence.WikipediaEvidenceError):
            evidence.evaluate_wikipedia(rule(2026), {'wikipedia_snapshot': initial})
        changed = deepcopy(initial); changed['task_id'] = 2027
        with self.assertRaises(evidence.WikipediaEvidenceError):
            score(initial, changed)
        changed = deepcopy(initial); changed['tables']['ReadingListPage'].pop()
        with self.assertRaises(evidence.WikipediaEvidenceError):
            score(changed)

    def test_initial_rejects_duplicate_names_memberships_and_orphans(self):
        _, initial = seed(self.db, 2026)
        for table in ('ReadingList', 'ReadingListPage'):
            changed = deepcopy(initial); row = deepcopy(changed['tables'][table][-1]); row['id'] = 100
            changed['tables'][table].append(row)
            self.assertEqual(score(changed, kind='initial'), 'false')
        changed = deepcopy(initial); changed['tables']['ReadingListPage'][0]['listId'] = 99
        self.assertEqual(score(changed, kind='initial'), 'false')

    def test_snapshot_types_and_schema_fail_closed(self):
        initial = snapshot(self.db)
        cases = [('schema_version', 36), ('task_id', True), ('status', 'error'), ('package', 'other')]
        for field, value in cases:
            changed = deepcopy(initial); changed[field] = value
            with self.subTest(field=field), self.assertRaises(evidence.WikipediaEvidenceError):
                evidence.validate_wikipedia_snapshot(changed)
        for field, value in [('id', True), ('listId', '1'), ('status', 4), ('offline', 5), ('apiTitle', None)]:
            changed = deepcopy(initial); changed['tables']['ReadingListPage'][0][field] = value
            with self.subTest(field=field), self.assertRaises(evidence.WikipediaEvidenceError):
                evidence.validate_wikipedia_snapshot(changed)

    def test_rule_rejects_unknown_predicates_and_dynamic_sql(self):
        for changes in ({'kind': 'checkpoint'}, {'task_id': 2028}, {'query': 'DROP TABLE ReadingList'}, {'ui_check': ''}):
            with self.assertRaises(evidence.WikipediaEvidenceError):
                evidence.validate_wikipedia_rule({**rule(2026), **changes})

    def test_typed_read_preserves_null_empty_unicode_and_delimiters(self):
        self.db.execute('UPDATE ReadingList SET listTitle=?,description=?', ('\n汉字|\r', ''))
        self.db.commit()
        actual = snapshot(self.db)['tables']
        self.assertEqual(actual['ReadingList'][0]['listTitle'], '\n汉字|\r')
        self.assertEqual(actual['ReadingList'][0]['description'], '')
        self.assertIsNone(actual['ReadingListPage'][0]['description'])

    def test_inventory_is_readonly_and_only_two_tables(self):
        before = self.db.total_changes
        snapshot(self.db)
        self.assertEqual(self.db.total_changes, before)
        sql = evidence.inventory_sql()
        self.assertIn('PRAGMA query_only=ON;', sql)
        self.assertEqual(sql.count('BEGIN;'), 1)
        for forbidden in ('HistoryEntry', 'Notification', 'password', 'INSERT', 'DELETE', 'UPDATE'):
            self.assertNotIn(forbidden, sql)

    def test_truncation_wrong_version_limits_and_trailing_data(self):
        valid = output(self.db)
        for bad in (valid.replace('VERSION|35', 'VERSION|34'), valid[:-15], valid+'extra\n',
                    valid.replace('TABLE|ReadingList|1', 'TABLE|ReadingList|1001'),
                    valid.replace('I1|I500', 'UNSUPPORTED|I500')):
            with self.subTest(data=bad[:40]), self.assertRaises(evidence.WikipediaReadError):
                evidence.parse_inventory(bad, 2026)

    def test_reader_has_serial_readonly_fixed_sql_and_bounded_deadline(self):
        with patch.object(evidence.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stderr='', stdout=output(self.db))) as run:
            result = evidence.read_wikipedia_snapshot('adb-test', 'emulator-test', 2026, deadline=time.monotonic()+10)
        args, kwargs = run.call_args
        self.assertEqual(args[0][:4], ['adb-test', '-s', 'emulator-test', 'shell'])
        self.assertIn('-readonly', args[0][-1])
        self.assertEqual(kwargs['input'], evidence.inventory_sql())
        self.assertLessEqual(kwargs['timeout'], 10)
        self.assertEqual(result['model_calls'], 0)

    def test_reader_errors_are_not_false_business_results(self):
        for result in (SimpleNamespace(returncode=1, stderr='', stdout=''), SimpleNamespace(returncode=0, stderr='warning', stdout='')):
            with patch.object(evidence.subprocess, 'run', return_value=result), self.assertRaises(evidence.WikipediaReadError):
                evidence.read_wikipedia_snapshot('adb', 'test', 2026)
        with patch.object(evidence.subprocess, 'run', side_effect=subprocess.TimeoutExpired('adb', 1)), self.assertRaises(evidence.WikipediaReadError):
            evidence.read_wikipedia_snapshot('adb', 'test', 2026)
        with patch.object(evidence.subprocess, 'run') as run, self.assertRaises(evidence.WikipediaReadError):
            evidence.read_wikipedia_snapshot('adb', 'test', 2026, deadline=time.monotonic()-1)
        run.assert_not_called()

    def test_evaluation_does_not_mutate_evidence(self):
        _, initial = seed(self.db, 2026); add_target(self.db, 2026)
        current = snapshot(self.db); saved = deepcopy((initial, current))
        score(initial, current)
        self.assertEqual((initial, current), saved)


class WikipediaFixtureTests(unittest.TestCase):
    def setUp(self):
        self.db = connection(); self.addCleanup(self.db.close)

    def test_seed_reset_cleanup_each_task_preserves_default_data(self):
        for task in (2026, 2027):
            with self.subTest(task=task):
                db = connection()
                try:
                    original = snapshot(db, task)
                    manifest, initial = seed(db, task)
                    add_target(db, task, delete_source=task == 2027)
                    before = snapshot(db, task)
                    operations, expected = fixture.restore_operations(before, manifest)
                    execute(db, fixture.transaction_sql(before, operations))
                    restored = snapshot(db, task)
                    self.assertEqual(restored['tables'], expected['tables'])
                    self.assertEqual(score(restored, kind='initial'), 'true')
                    operations, expected = fixture.restore_operations(restored, manifest, cleanup=True)
                    execute(db, fixture.transaction_sql(restored, operations))
                    self.assertEqual(snapshot(db, task)['tables'], original['tables'])
                finally:
                    db.close()

    def test_old_source_manifest_is_rejected_with_fresh_restore_instruction(self):
        manifest, initial = seed(self.db, 2026)
        for marker in (None, 'wikipedia_2026_legacy_v1'):
            stale = deepcopy(manifest)
            if marker is None:
                stale.pop('initial_contract')
            else:
                stale['initial_contract'] = marker
            for cleanup in (False, True):
                with self.subTest(marker=marker, cleanup=cleanup), self.assertRaisesRegex(
                        fixture.FixtureError, 'initial_contract_changed.*clean shared snapshot.*fresh ownership manifest'):
                    fixture.restore_operations(initial, stale, cleanup=cleanup)

    def test_stale_manifest_wrapper_fails_before_device_read_or_write(self):
        manifest, _ = seed(self.db, 2026)
        manifest.pop('initial_contract')
        manifest.update(serial='test-device', stage='applied')
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'old-ownership.json'
            original = json.dumps(manifest)
            path.write_text(original)
            with patch.object(fixture, 'read_wikipedia_snapshot') as read, \
                 patch.object(fixture.subprocess, 'run') as run, \
                 self.assertRaisesRegex(fixture.FixtureError, 'initial_contract_changed'):
                fixture.prepare_wikipedia_fixture('adb', 'test-device', 2026, directory,
                                                  manifest_path=path, reset=True)
            read.assert_not_called(); run.assert_not_called()
            self.assertEqual(path.read_text(), original)

    def test_contract_marker_cannot_adopt_legacy_single_member_shape(self):
        manifest, initial = seed(self.db, 2026)
        manifest['pages'] = [row for row in manifest['pages'] if evidence.article_key(row) != evidence.TARGET]
        manifest['baseline_snapshot']['tables']['ReadingListPage'] = [
            row for row in manifest['baseline_snapshot']['tables']['ReadingListPage']
            if evidence.article_key(row) != evidence.TARGET]
        with self.assertRaisesRegex(fixture.FixtureError, 'invalid_manifest_row_count'):
            fixture.restore_operations(initial, manifest)

    def test_same_name_unowned_list_is_never_adopted(self):
        self.db.execute("INSERT INTO ReadingList VALUES ('ResumeBench 2026 Trip','old',10,10,2,0,1,-1)")
        self.db.commit()
        with self.assertRaises(fixture.FixtureError):
            fixture.seed_operations(snapshot(self.db), 2026, timestamp_ms=100000)

    def test_later_independent_fixture_survives_reset_and_cleanup(self):
        manifest, initial = seed(self.db, 2026)
        seed(self.db, 2027)
        before = snapshot(self.db, 2026)
        operations, expected = fixture.restore_operations(before, manifest, cleanup=True)
        execute(self.db, fixture.transaction_sql(before, operations))
        self.assertEqual(snapshot(self.db, 2026)['tables'], expected['tables'])
        self.assertTrue(evidence.fixture_valid(snapshot(self.db, 2027)['tables'], 2027))

    def test_reset_refuses_modified_unowned_default_data(self):
        manifest, initial = seed(self.db, 2026)
        changed = deepcopy(initial); changed['tables']['ReadingListPage'][0]['status'] = 2
        with self.assertRaises(fixture.FixtureError):
            fixture.restore_operations(changed, manifest)

    def test_reset_refuses_unknown_member_even_with_owned_list(self):
        manifest, initial = seed(self.db, 2026)
        dest = evidence.bindings(initial['tables'], 2026)['destination']['id']
        self.db.execute(fixture.insert_sql('ReadingListPage', fixture.fresh_page(99, dest, ('en.wikipedia.org', 'en', 0, 'Unexpected'), 30)))
        self.db.commit()
        with self.assertRaises(fixture.FixtureError):
            fixture.restore_operations(snapshot(self.db), manifest)

    def test_existing_article_moved_into_owned_list_is_not_adopted(self):
        manifest, initial = seed(self.db, 2026)
        dest = evidence.bindings(initial['tables'], 2026)['destination']['id']
        self.db.execute('UPDATE ReadingListPage SET listId=? WHERE id=1', (dest,)); self.db.commit()
        with self.assertRaises(fixture.FixtureError):
            fixture.restore_operations(snapshot(self.db), manifest)

    def test_later_external_list_target_cannot_be_silently_adopted(self):
        manifest, initial = seed(self.db, 2026)
        dest = evidence.bindings(initial['tables'], 2026)['destination']['id']
        self.db.execute(fixture.insert_sql('ReadingList', fixture.fresh_list(99, 'External later list', 30)))
        self.db.execute(fixture.insert_sql('ReadingListPage', fixture.fresh_page(99, 99, evidence.TARGET, 30)))
        self.db.execute('UPDATE ReadingListPage SET listId=? WHERE id=99', (dest,)); self.db.commit()
        for cleanup in (False, True):
            with self.assertRaises(fixture.FixtureError):
                fixture.restore_operations(snapshot(self.db), manifest, cleanup=cleanup)

    def test_latest_preparation_protects_later_external_member_ids(self):
        manifest, initial = seed(self.db, 2026)
        self.db.execute(fixture.insert_sql('ReadingListPage', fixture.fresh_page(99, 1, evidence.TARGET, 30)))
        self.db.commit()
        manifest['baseline_snapshot'] = snapshot(self.db)
        dest = evidence.bindings(initial['tables'], 2026)['destination']['id']
        self.db.execute('UPDATE ReadingListPage SET listId=? WHERE id=99', (dest,)); self.db.commit()
        with self.assertRaises(fixture.FixtureError):
            fixture.restore_operations(snapshot(self.db), manifest)

    def test_cleanup_refuses_owned_member_moved_outside_namespace(self):
        manifest, initial = seed(self.db, 2026)
        self.db.execute("UPDATE ReadingListPage SET listId=1 WHERE apiTitle='San_Francisco'"); self.db.commit()
        with self.assertRaises(fixture.FixtureError):
            fixture.restore_operations(snapshot(self.db), manifest, cleanup=True)

    def test_manifest_cannot_claim_preexisting_ids_or_modified_seed_shape(self):
        manifest, initial = seed(self.db, 2026)
        for field, value in [('id', 1), ('listTitle', 'another')]:
            bad = deepcopy(manifest); bad['lists'][0][field] = value
            with self.assertRaises(fixture.FixtureError):
                fixture.restore_operations(initial, bad)

    def test_transaction_guard_aborts_concurrent_edit_before_owned_write(self):
        before = snapshot(self.db)
        _, operations, _ = fixture.seed_operations(before, 2026, timestamp_ms=100000)
        self.db.execute("UPDATE ReadingList SET description='concurrent'"); self.db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            execute(self.db, fixture.transaction_sql(before, operations))
        self.db.rollback()
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM ReadingList').fetchone()[0], 1)
        self.assertEqual(self.db.execute('SELECT description FROM ReadingList').fetchone()[0], 'concurrent')

    def test_wrapper_persists_ownership_before_mutation_and_exact_after(self):
        before = snapshot(self.db)
        _, _, expected = fixture.seed_operations(before, 2026, timestamp_ms=100000)
        with tempfile.TemporaryDirectory() as directory:
            manifest_path = Path(directory) / 'owned.json'
            def write(command, **kwargs):
                if command == ['adb', '-s', 'test-device', 'shell', 'date', '+%s']:
                    self.assertFalse(manifest_path.exists())
                    return SimpleNamespace(returncode=0, stderr='', stdout='100\n')
                self.assertEqual(json.loads(manifest_path.read_text())['stage'], 'planned')
                self.assertNotIn('force-stop', str(command))
                return SimpleNamespace(returncode=0, stderr='', stdout='')
            with patch.object(fixture, 'read_wikipedia_snapshot', side_effect=[before, expected]), \
                    patch.object(fixture.subprocess, 'run', side_effect=write), \
                    patch('time.time', return_value=9999999999):
                result = fixture.prepare_wikipedia_fixture('adb', 'test-device', 2026, directory, manifest_path=manifest_path)
            self.assertTrue(result['baseline_valid'])
            manifest = json.loads(manifest_path.read_text())
            self.assertEqual(manifest['stage'], 'applied')
            self.assertEqual({row[field] for key in ('lists', 'pages') for row in manifest[key]
                              for field in ('mtime', 'atime')}, {100000})
            clock = json.loads((Path(directory) / 'device-clock.json').read_text())
            self.assertEqual(clock['serial'], 'test-device')
            self.assertEqual(clock['timestamp_ms'], 100000)
            with patch.object(fixture, 'read_wikipedia_snapshot') as read, self.assertRaises(fixture.FixtureError):
                fixture.prepare_wikipedia_fixture('adb', 'test-device', 2026, directory, manifest_path=manifest_path)
            read.assert_not_called()

    def test_device_clock_errors_never_fall_back_or_write_app_data(self):
        invalid_results = [SimpleNamespace(returncode=code, stderr=stderr, stdout=stdout)
                           for code, stderr, stdout in ((1, '', ''), (0, 'warning', '100'),
                               (0, '', 'invalid'), (0, '', '0'), (0, '', '-1'),
                               (0, '', '100.5'), (0, '', '100\n101'), (0, '', '9999999999999999'))]
        for result in [*invalid_results, subprocess.TimeoutExpired('adb', 30), OSError('offline')]:
            with self.subTest(result=result), tempfile.TemporaryDirectory() as directory:
                with patch.object(fixture, 'read_wikipedia_snapshot', return_value=snapshot(self.db)), \
                        patch.object(fixture.subprocess, 'run', side_effect=(result if isinstance(result, Exception) else [result])) as run, \
                        self.assertRaises(fixture.FixtureError):
                    fixture.prepare_wikipedia_fixture('adb', 'test-device', 2026, directory)
                self.assertEqual(run.call_count, 1)
                self.assertEqual(run.call_args.args[0], ['adb', '-s', 'test-device', 'shell', 'date', '+%s'])
                self.assertLessEqual(run.call_args.kwargs['timeout'], 30)
                self.assertFalse((Path(directory) / 'wikipedia-2026-ownership.json').exists())
                self.assertFalse((Path(directory) / 'device-clock.json').exists())

    def test_restore_retains_manifest_clock_without_reading_current_clock(self):
        manifest, initial = seed(self.db, 2026)
        manifest.update(serial='test-device', stage='applied')
        with tempfile.TemporaryDirectory() as directory:
            manifest_path = Path(directory) / 'owned.json'
            manifest_path.write_text(json.dumps(manifest))
            with patch.object(fixture, 'device_timestamp_ms', side_effect=AssertionError('reset must use original clock')), \
                    patch.object(fixture, 'read_wikipedia_snapshot', side_effect=[initial, initial]), \
                    patch.object(fixture.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stderr='', stdout='')) as run:
                fixture.prepare_wikipedia_fixture('adb', 'test-device', 2026, directory,
                                                  manifest_path=manifest_path, reset=True)
            self.assertEqual(run.call_count, 1)
            self.assertIn('/system/bin/sqlite3', run.call_args.args[0][-1])
            stored = json.loads(manifest_path.read_text())
            self.assertEqual(stored['pages'], manifest['pages'])
            self.assertEqual(stored['lists'], manifest['lists'])

    def test_seed_timestamp_must_be_explicit_valid_sqlite_integer(self):
        for timestamp in (None, True, 1.5, '100000', 0, -1, 2**63):
            with self.subTest(timestamp=timestamp), self.assertRaises(fixture.FixtureError):
                fixture.seed_operations(snapshot(self.db), 2026, timestamp_ms=timestamp)

    def test_missing_manifest_reset_and_symlink_refuse_before_device_read(self):
        with tempfile.TemporaryDirectory() as directory:
            for cleanup in (False, True):
                with patch.object(fixture, 'read_wikipedia_snapshot') as read, self.assertRaises(fixture.FixtureError):
                    fixture.prepare_wikipedia_fixture('adb', 'test', 2026, directory, reset=not cleanup, cleanup=cleanup)
                read.assert_not_called()
            path = Path(directory) / 'owned.json'; path.symlink_to(Path(directory) / 'missing')
            with patch.object(fixture, 'read_wikipedia_snapshot') as read, self.assertRaises(fixture.FixtureError):
                fixture.prepare_wikipedia_fixture('adb', 'test', 2026, directory, manifest_path=path)
            read.assert_not_called()


if __name__ == '__main__':
    unittest.main()
