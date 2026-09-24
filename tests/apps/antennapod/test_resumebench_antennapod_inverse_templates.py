"""Inverse operations have distinct initial states and verified takeover effects."""
from copy import deepcopy
import json
import sqlite3
import unittest

from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance
from resumebench.schemas.antennapod import (
    EXTENSION_TASKS, SCHEMA, SCHEMA_VERSION, contract, contract_sha256,
    operation_task_id, scenario_id, task_ids, validate_record,
)
from resumebench.evaluation.apps.antennapod import evaluate_antennapod, AntennaPodEvidenceError
from scripts.antennapod.extension_config import fragment, reference
from scripts.antennapod.configuration import fragment as original_fragment, reference as unified_reference
from scripts.antennapod.fixture import restore_operations, seed_operations, transaction_sql, FixtureError
from tests.apps.antennapod.test_resumebench_antennapod_evidence import empty, seeded, verdict


def removed(initial, table):
    current = deepcopy(initial)
    target = current['tables']['FeedItems'][0]['id']
    current['tables'][table] = [row for row in current['tables'][table] if row['feeditem'] != target]
    return current


def complete(initial):
    return removed(initial, 'Favorites' if operation_task_id(initial['task_id']) == 2092 else 'Queue')


class AntennaPodInverseTemplateTests(unittest.TestCase):
    def test_new_templates_are_explicit_roots_and_cannot_be_adopted_as_instances(self):
        for tid, titles in ((2092, ('Daily Briefing', 'Weekend Stories')),
                            (2093, ('Evening Review', 'Morning Notes'))):
            spec = contract(tid)
            self.assertEqual((spec['target_title'], spec['protected_title']), titles)
            self.assertEqual(operation_task_id(tid), tid)
            self.assertEqual(spec['feed_url'], f'http://127.0.0.1:8765/antennapod/{tid}/feed.xml')
            self.assertEqual(spec['target_guid'], f'resumebench-{tid}-target-v1')
            self.assertIn(tid, task_ids())
            self.assertIsNone(get_instance(tid))
            bad = get_instance(2088); bad['task_id'] = tid
            with self.assertRaises(ValueError):
                validate_record(bad)
        for tid in (2090, 2091, 2094, True, '2092'):
            with self.assertRaises(ValueError):
                contract(tid)

    def test_new_initials_are_incomplete_and_exact_inverse_operations_complete_them(self):
        for tid in EXTENSION_TASKS:
            _, _, initial = seeded(tid)
            self.assertEqual(verdict(initial, initial, 'initial'), 'true')
            self.assertEqual(verdict(initial, initial), 'false')
            final = complete(initial)
            self.assertEqual(verdict(final, initial), 'true')
            self.assertEqual(verdict(final, final, 'initial'), 'false')

    def test_unfavorite_handoff_requires_persisted_completion_not_only_navigation(self):
        _, _, initial = seeded(2092)
        self.assertEqual(verdict(initial, initial, 'handoff'), 'false')
        self.assertEqual(verdict(complete(initial), initial, 'handoff'), 'true')
        bad = complete(initial); bad['tables']['Favorites'] = []
        self.assertEqual(verdict(bad, initial, 'handoff'), 'false')
        bad = complete(initial); bad['tables']['Queue'] = []
        self.assertEqual(verdict(bad, initial), 'false')

    def test_remove_queue_checkpoint_is_opposite_to_enqueue_checkpoint_and_initial(self):
        _, _, initial = seeded(2093)
        checkpoint = complete(initial)
        rule = {'source': 'android_antennapod', 'package': 'de.danoeh.antennapod',
                'task_id': 2093, 'kind': 'checkpoint'}
        self.assertEqual(evaluate_antennapod(rule, {'antennapod_snapshot': checkpoint})['status'], 'true')
        self.assertEqual(verdict(initial, initial, 'checkpoint'), 'false')
        self.assertEqual(verdict(checkpoint, initial, 'checkpoint'), 'true')
        self.assertEqual(verdict(checkpoint, checkpoint, 'initial'), 'false')
        # Replay may begin here, but it is already completed and cannot stand
        # in for the normal two-mode baseline.
        self.assertEqual(verdict(checkpoint, checkpoint), 'true')
        self.assertEqual(verdict(checkpoint, initial, 'handoff'), 'false')
        self.assertEqual(verdict(initial, initial, 'handoff'), 'true')
        self.assertEqual(verdict(initial, checkpoint, 'handoff'), 'true')

    def test_queue_readdition_must_be_unique_correct_and_preserve_order(self):
        _, _, initial = seeded(2093)
        duplicate = deepcopy(initial)
        duplicate['tables']['Queue'].append({**duplicate['tables']['Queue'][-1], 'id': 2})
        self.assertEqual(verdict(duplicate, initial, 'handoff'), 'false')
        wrong_order = deepcopy(initial)
        wrong_order['tables']['Queue'] = [{**r, 'id': i} for i, r in enumerate(reversed(initial['tables']['Queue']))]
        self.assertEqual(verdict(wrong_order, initial, 'handoff'), 'false')
        self.assertEqual(verdict(complete(initial), initial), 'true')
        removed_all = complete(initial); removed_all['tables']['Queue'] = []
        self.assertEqual(verdict(removed_all, initial), 'false')
        renamed_ordinals = complete(initial); renamed_ordinals['tables']['Queue'][0]['id'] = 123
        self.assertEqual(verdict(renamed_ordinals, initial), 'true')

    def test_wrong_episode_preserved_title_and_recreated_identity_do_not_pass(self):
        for tid in EXTENSION_TASKS:
            _, _, initial = seeded(tid)
            wrong = deepcopy(initial)
            table = 'Favorites' if tid == 2092 else 'Queue'
            keep = initial['tables']['FeedItems'][1]['id']
            wrong['tables'][table] = [r for r in wrong['tables'][table] if r['feeditem'] != keep]
            self.assertEqual(verdict(wrong, initial), 'false')
            for table, field, value in (('FeedItems', 'item_identifier', 'wrong-guid'),
                                        ('Feeds', 'download_url', 'http://different.invalid/feed.xml')):
                wrong = complete(initial); wrong['tables'][table][0][field] = value
                self.assertEqual(verdict(wrong, initial), 'false')
            wrong = complete(initial)
            # Consistent ID rewrites remain invalid, even with the same title.
            target = wrong['tables']['FeedItems'][0]['id']
            wrong['tables']['FeedItems'][0]['id'] = 999
            wrong['tables']['FeedItems'].sort(key=lambda row: row['id'])
            for row in wrong['tables']['FeedMedia']:
                if row['feeditem'] == target:
                    row['feeditem'] = 999
            self.assertEqual(verdict(wrong, initial), 'false')

    def test_playback_download_read_and_unrelated_membership_mutations_fail(self):
        for tid in EXTENSION_TASKS:
            _, _, initial = seeded(tid)
            for table, field in (('FeedMedia', 'position'), ('FeedMedia', 'downloaded'),
                                 ('FeedMedia', 'last_played_time'), ('FeedItems', 'read')):
                bad = complete(initial); bad['tables'][table][0][field] = 1
                self.assertEqual(verdict(bad, initial), 'false')
            for active in (3, 6, 8):
                bad = complete(initial); bad['playback_after'] = [active]
                self.assertEqual(verdict(bad, initial), 'false')
            bad = complete(initial)
            bad['tables']['Favorites'].append({**bad['tables']['Favorites'][0], 'id': 900})
            self.assertEqual(verdict(bad, initial), 'false')

    def test_cross_task_missing_and_invalid_private_evidence_are_errors(self):
        for tid in EXTENSION_TASKS:
            _, _, initial = seeded(tid)
            final = complete(initial)
            _, _, other = seeded(2084)
            with self.assertRaises(AntennaPodEvidenceError):
                verdict(final, other)
            for field in ('playback_before', 'playback_after', 'tables'):
                bad = deepcopy(final); bad.pop(field)
                with self.assertRaises(AntennaPodEvidenceError):
                    verdict(bad, initial)
            bad = deepcopy(final); bad['status'] = 'error'
            with self.assertRaises(AntennaPodEvidenceError):
                verdict(bad, initial)

    def test_reset_and_cleanup_only_owned_rows_with_bound_manifest(self):
        for tid in EXTENSION_TASKS:
            manifest, _, initial = seeded(tid)
            self.assertEqual(manifest['contract_sha256'], contract_sha256(tid))
            _, reset = restore_operations(complete(initial), manifest)
            self.assertEqual(reset['tables'], initial['tables'])
            _, clean = restore_operations(complete(initial), manifest, cleanup=True)
            self.assertEqual(clean['tables'], empty(tid)['tables'])
            for field, value in (('contract_sha256', None), ('task_id', 2084),
                                 ('item_ids', [1]), ('media_ids', [999]), ('feed_id', 999)):
                bad = deepcopy(manifest); bad[field] = value
                with self.assertRaises(FixtureError):
                    restore_operations(complete(initial), bad)
            bad = deepcopy(manifest)
            bad['baseline_snapshot']['tables']['FeedItems'][0]['read'] = 1
            with self.assertRaises(FixtureError):
                restore_operations(complete(initial), bad)

    def test_new_unowned_existing_episode_data_is_not_adopted_or_reset(self):
        manifest, _, initial = seeded(2092)
        with self.assertRaises(FixtureError):
            seed_operations(initial, 2092, 1790150400000)
        changed = complete(initial); changed['tables']['FeedMedia'][0]['position'] = 100
        with self.assertRaises(FixtureError):
            restore_operations(changed, manifest)
        _, _, other = seeded(2093)
        with self.assertRaises(FixtureError):
            restore_operations(other, manifest)

    def test_new_seed_sql_and_owned_cleanup_match_a_real_sqlite_transaction(self):
        additional = {'Feeds': {'downloaded': 'INTEGER', 'description': 'TEXT', 'language': 'TEXT',
                               'hide': 'TEXT', 'tags': 'TEXT', 'new_episodes_action': 'INTEGER', 'image_url': 'TEXT'},
                      'FeedItems': {'pubDate': 'INTEGER', 'description': 'TEXT', 'has_simple_chapters': 'INTEGER', 'auto_download': 'INTEGER'},
                      'FeedMedia': {'duration': 'INTEGER', 'filesize': 'INTEGER', 'mime_type': 'TEXT', 'has_embedded_picture': 'INTEGER'}}
        for tid in EXTENSION_TASKS:
            with self.subTest(task=tid), sqlite3.connect(':memory:') as connection:
                for table, fields in SCHEMA.items():
                    columns = {key: 'INTEGER' if typ is int else 'TEXT' for key, typ in fields.items()}
                    columns.update(additional.get(table, {})); columns['id'] = 'INTEGER PRIMARY KEY'
                    connection.execute('CREATE TABLE "'+table+'" ('+','.join('"'+k+'" '+v for k,v in columns.items())+')')
                connection.execute(f'PRAGMA user_version={SCHEMA_VERSION}')
                manifest, operations, expected = seeded(tid)
                connection.executescript(transaction_sql(empty(tid), operations).replace('.bail on\n', ''))
                for table, fields in SCHEMA.items():
                    rows = connection.execute('SELECT '+','.join('"'+k+'"' for k in fields)+' FROM "'+table+'" ORDER BY id')
                    self.assertEqual([dict(zip(fields, row)) for row in rows], expected['tables'][table])
                operations, expected = restore_operations(expected, manifest, cleanup=True)
                connection.executescript(transaction_sql(manifest['baseline_snapshot'], operations).replace('.bail on\n', ''))
                for table in SCHEMA:
                    self.assertEqual(connection.execute('SELECT COUNT(*) FROM "'+table+'"').fetchone()[0], 0)

    def test_unified_reference_dispatches_inverse_operations_and_rejects_instance_override(self):
        for tid in EXTENSION_TASKS:
            for mode in ('no_takeover', 'takeover'):
                plan = unified_reference(tid, mode)
                self.assertEqual(plan, reference(tid, mode))
                self.assertNotIn('Add to queue', json.dumps(plan))
                with self.assertRaises(ValueError):
                    unified_reference(tid, mode, record=get_instance(2088))

    def test_reference_and_flow_boundaries_are_explicit_and_budgeted(self):
        data = fragment()
        self.assertEqual({t['id'] for t in data['tasks']}, set(EXTENSION_TASKS))
        self.assertEqual(len(original_fragment()['tasks']), 2)
        for tid in EXTENSION_TASKS:
            scene = next(row for row in data['scenarios'] if row['id'] == scenario_id(tid))
            flow = data['flows'][scene['flow_id']]
            for key in ('before_check', 'after_check'):
                check = data['checks'][flow[key]]
                self.assertEqual(check['task_id'], tid)
                self.assertEqual(check['source'], 'android_antennapod')
                self.assertIn(check['ui_check'], data['checks'])
            for state_name, state in flow['states'].items():
                if state_name not in (flow['initial_state'], 'handoff'):
                    self.assertNotIn('source', data['checks'][state['check']])
            self.assertEqual(data['checks'][flow['before_check']]['kind'], 'initial' if tid == 2092 else 'checkpoint')
            if tid == 2093:
                self.assertEqual(scene['replay_initial_check'], 'antennapod_2093_checkpoint')
            for mode in ('no_takeover', 'takeover'):
                plan = reference(tid, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertEqual(plan, data['references'][f'{tid}-{mode}'])
                self.assertNotIn('"source":', json.dumps(plan))
                if tid == 2092 and mode == 'takeover':
                    self.assertEqual(plan['steps'][-1]['action'], {'action': 'done'})
                    self.assertIn('Add to favorites', json.dumps(plan['steps'][-1]['guards']))


if __name__ == '__main__':
    unittest.main()
