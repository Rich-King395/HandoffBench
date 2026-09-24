"""Save-article instances keep canonical roles, original IDs and source semantics."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import yaml
from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance
from resumebench.evaluation.apps import wikipedia_evidence as evidence
from scripts.wikipedia import fixture, prepare, instance_config
from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import (
    connection, execute, seed, snapshot, score,
)
from tests.apps.wikipedia.test_resumebench_wikipedia_prepare import PROFILE, captured, xml
from tests.paths import PROJECT_ROOT


class WikipediaInstanceTests(unittest.TestCase):
    def add_article(self, db, task, *, article=None, destination=None):
        rows = snapshot(db, task)['tables']
        bound = evidence.bindings(rows, task)
        identity = max(row['id'] for row in rows['ReadingListPage']) + 1
        db.execute(fixture.insert_sql('ReadingListPage', fixture.fresh_page(
            identity, destination or bound['destination']['id'],
            article or evidence.task_article(task), 200000)))
        db.commit()

    def test_parameter_roles_are_independent_and_source_constants_stay_unchanged(self):
        self.assertEqual(evidence.TARGET[-1], 'Golden_Gate_Bridge')
        self.assertEqual(evidence.KEEPER[-1], 'San_Francisco')
        self.assertEqual(evidence.task_article(2052)[-1], 'San_Francisco')
        self.assertEqual(evidence.task_article(2053)[-1], 'Golden_Gate_Bridge')
        self.assertEqual(evidence.task_article(2052, 'protected')[-1], 'Golden_Gate_Bridge')
        for tid in (2052, 2053):
            self.assertNotEqual(evidence.task_article(tid), evidence.task_article(tid, 'related'))
            self.assertNotEqual(evidence.task_article(tid), evidence.task_article(tid, 'protected'))

    def test_initial_is_not_goal_then_exact_target_succeeds_in_original_list(self):
        for tid in (2052, 2053):
            with self.subTest(task=tid), connection() as db:
                manifest, initial = seed(db, tid)
                self.assertEqual(score(initial, kind='initial'), 'true')
                self.assertEqual(score(initial), 'false')
                self.assertEqual(manifest['task_id'], tid)
                self.assertEqual(manifest['instance_parameters_sha256'], evidence.instance_parameters_sha256(tid))
                bound = evidence.bindings(initial['tables'], tid)
                protected = [row for row in initial['tables']['ReadingListPage']
                             if row['listId'] == bound['protected']['id']]
                self.assertEqual(len(protected), 2)
                self.assertEqual({evidence.article_key(row) for row in protected},
                                 {evidence.task_article(tid), evidence.task_article(tid, 'protected')})
                self.assertEqual([row for row in initial['tables']['ReadingListPage']
                                  if row['listId'] == bound['destination']['id']], [])
                self.add_article(db, tid)
                self.assertEqual(score(initial, snapshot(db, tid)), 'true')

    def test_pre_saved_target_is_required_initially_and_its_membership_stays_protected(self):
        for tid in (2052, 2053):
            with self.subTest(task=tid), connection() as db:
                _, initial = seed(db, tid)
                bound = evidence.bindings(initial['tables'], tid)
                original_target = next(row for row in initial['tables']['ReadingListPage']
                                       if row['listId'] == bound['protected']['id']
                                       and evidence.article_key(row) == evidence.task_article(tid))
                missing = deepcopy(initial)
                missing['tables']['ReadingListPage'] = [row for row in missing['tables']['ReadingListPage']
                                                       if row['id'] != original_target['id']]
                self.assertEqual(score(missing, kind='initial'), 'false')
                self.add_article(db, tid)
                final = snapshot(db, tid)
                for change in ('delete', 'recreate', 'reuse_in_destination', 'extra_default_membership'):
                    bad = deepcopy(final)
                    pages = bad['tables']['ReadingListPage']
                    original = next(row for row in pages if row['id'] == original_target['id'])
                    if change == 'delete':
                        pages.remove(original)
                    elif change == 'recreate':
                        original['id'] = max(row['id'] for row in pages)+1
                    elif change == 'reuse_in_destination':
                        pages[:] = [row for row in pages if row['listId'] != bound['destination']['id']]
                        original['listId'] = bound['destination']['id']
                    else:
                        duplicate = deepcopy(original)
                        duplicate.update(id=max(row['id'] for row in pages)+1, listId=1)
                        pages.append(duplicate)
                    pages.sort(key=lambda row: row['id'])
                    with self.subTest(change=change):
                        self.assertEqual(score(initial, bad), 'false')

    def test_explicit_pre_saved_parameter_is_required_and_source_has_self_contained_protection(self):
        for value in (None, False, 1, 'true'):
            params = deepcopy(get_instance(2052)['parameters'])
            if value is None:
                params.pop('target_pre_saved_in_protected_list')
            else:
                params['target_pre_saved_in_protected_list'] = value
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'explicit_pre_saved_target'):
                evidence.validate_save_parameters(params)
        self.assertEqual(evidence.fixture_articles(2026, 'protected'), [evidence.KEEPER, evidence.TARGET])

    def test_related_article_or_wrong_language_is_not_the_goal(self):
        for tid in (2052, 2053):
            for wrong in (evidence.task_article(tid, 'related'), ('de.wikipedia.org', 'de', 0, evidence.task_article(tid)[3])):
                with self.subTest(task=tid, wrong=wrong), connection() as db:
                    _, initial = seed(db, tid)
                    self.add_article(db, tid, article=wrong)
                    self.assertEqual(score(initial, snapshot(db, tid)), 'false')

    def test_wrong_destination_duplicate_and_recreated_protected_identity_fail(self):
        for tid in (2052, 2053):
            with self.subTest(task=tid), connection() as db:
                _, initial = seed(db, tid)
                self.add_article(db, tid)
                current = snapshot(db, tid)
                for change in ('wrong_list', 'duplicate', 'protected_recreated', 'wrong_task'):
                    bad = deepcopy(current)
                    if change == 'wrong_list':
                        bad['tables']['ReadingListPage'][-1]['listId'] = 1
                    elif change == 'duplicate':
                        row = deepcopy(bad['tables']['ReadingListPage'][-1]); row['id'] += 1
                        bad['tables']['ReadingListPage'].append(row)
                    elif change == 'protected_recreated':
                        bad['tables']['ReadingListPage'][1]['id'] = 999
                        bad['tables']['ReadingListPage'].sort(key=lambda row: row['id'])
                    else:
                        bad['task_id'] = 2026
                    with self.subTest(change=change):
                        if change == 'wrong_task':
                            with self.assertRaises(evidence.WikipediaEvidenceError):
                                score(initial, bad)
                        else:
                            self.assertEqual(score(initial, bad), 'false')

    def test_restore_and_cleanup_preserve_original_lists_and_members(self):
        for tid in (2052, 2053):
            with self.subTest(task=tid), connection() as db:
                original = snapshot(db, tid)
                manifest, initial = seed(db, tid)
                self.add_article(db, tid)
                current = snapshot(db, tid)
                operations, expected = fixture.restore_operations(current, manifest)
                execute(db, fixture.transaction_sql(current, operations))
                self.assertEqual(snapshot(db, tid)['tables'], expected['tables'])
                self.assertEqual(evidence.business_inventory(expected['tables']), evidence.business_inventory(initial['tables']))
                operations, expected = fixture.restore_operations(snapshot(db, tid), manifest, cleanup=True)
                execute(db, fixture.transaction_sql(snapshot(db, tid), operations))
                self.assertEqual(snapshot(db, tid)['tables'], original['tables'])

    def test_manifest_parameter_change_or_cross_instance_identity_refuses_restore(self):
        with connection() as db:
            manifest, initial = seed(db, 2052)
            for change in ('digest', 'task', 'original'):
                bad = deepcopy(manifest)
                if change == 'digest':
                    bad['instance_parameters_sha256'] = '0' * 64
                elif change == 'task':
                    bad['task_id'] = 2053
                else:
                    bad['original_snapshot']['task_id'] = 2053
                with self.subTest(change=change), self.assertRaises(fixture.FixtureError):
                    fixture.restore_operations(initial, bad)
            old_manifest, old_initial = seed(db, 2026)
            self.assertNotIn('instance_parameters_sha256', old_manifest)
            fixture.restore_operations(old_initial, old_manifest)

    def test_browsed_article_cannot_be_adopted_during_owned_restore(self):
        for tid in (2052, 2053):
            with self.subTest(task=tid), connection() as db:
                manifest, initial = seed(db, tid)
                self.add_article(db, tid, article=evidence.task_article(tid, 'related'))
                with self.assertRaisesRegex(fixture.FixtureError, 'unrecognized_member'):
                    fixture.restore_operations(snapshot(db, tid), manifest)

    def test_seed_refuses_preexisting_names_and_uses_supplied_device_timestamp(self):
        with connection() as db:
            manifest, initial = seed(db, 2052)
            self.assertEqual({row[key] for name in ('lists', 'pages') for row in manifest[name]
                              for key in ('mtime', 'atime')}, {100000})
            with self.assertRaisesRegex(fixture.FixtureError, 'without_ownership_manifest'):
                fixture.seed_operations(initial, 2052, timestamp_ms=200000)

    def test_preparation_uses_instance_target_and_original_id_for_both_states(self):
        for tid in (2052, 2053):
            for state in ('baseline', 'entry'):
                with self.subTest(task=tid, state=state), tempfile.TemporaryDirectory() as directory, connection() as db:
                    _, initial = seed(db, tid)
                    device = Mock(adb_path='test-adb', serial='test-serial'); device._shell.return_value = b''
                    report = {}; worker = prepare.WikipediaPreparer(device, tid, Path(directory), report, selectors=PROFILE)
                    with patch.object(prepare, 'prepare_wikipedia_fixture', return_value={'manifest_path': 'owned', 'after': initial}) as fixture_mock, \
                         patch.object(prepare, 'read_wikipedia_snapshot', return_value=initial), patch.object(worker, 'open_home'), \
                         patch.object(worker, 'prepare_search_widget') as warmup, \
                         patch.object(worker, 'open_explore', return_value={'directory': 'home'}) as explore, \
                         patch.object(worker, 'open_inbox') as inbox, \
                         patch.object(worker, 'open_article_search', return_value={'directory': 'article'}) as search:
                        worker.run(state, manifest_path=Path(directory)/'manifest.json', seed_owned_list=True)
                    self.assertEqual(fixture_mock.call_args.args[2], tid)
                    explore.assert_called_once(); inbox.assert_not_called()
                    warmup.assert_called_once()
                    self.assertEqual(search.call_count, state == 'entry')
                    self.assertTrue(report['navigation_preserved_business_inventory'])

    def test_target_search_and_article_guards_reject_the_other_role(self):
        for tid in (2052, 2053):
            with self.subTest(task=tid), tempfile.TemporaryDirectory() as directory:
                device = Mock(); worker = prepare.WikipediaPreparer(device, tid, directory, {}, selectors=PROFILE)
                title = evidence.task_article_title(tid)
                device.capture.side_effect = [captured(('search_open', {}), activity=prepare.HOME_ACTIVITY),
                    captured(('search_input', {}), activity=prepare.SEARCH_ACTIVITY),
                    captured(('search_result_title', {'text': title}), activity=prepare.SEARCH_ACTIVITY),
                    captured(('article_search', {}), ('article_save', {}), ('article_body', {'text': title}))]
                worker.open_article_search()
                self.assertEqual(device.execute_control.call_args_list[2].args[0]['text'], title)
                wrong = xml(('article_search', {}), ('article_save', {}),
                            ('article_body', {'text': evidence.task_article_title(tid, 'related')}))
                self.assertFalse(worker.is_article(ET.fromstring(wrong)))

    def test_builder_is_pure_and_preserves_swapped_roles_shared_controls_and_environment(self):
        base = {}
        for name in ('tasks', 'scenarios', 'flows', 'locators', 'checks', 'recipes'):
            path = PROJECT_ROOT / 'resumebench/configs' / (name + ('.json' if name == 'tasks' else '.yaml'))
            base[name] = json.loads(path.read_text()) if name == 'tasks' else yaml.safe_load(path.read_text())
        before = deepcopy(base)
        for tid in (2052, 2053):
            record = get_instance(tid)
            built = instance_config.build(base, [record])
            title, related = evidence.task_article_title(tid), evidence.task_article_title(tid, 'related')
            self.assertEqual(built['tasks'][0]['environment']['app_version'], '50608-r-2026-09-15')
            self.assertIn('already saved', built['tasks'][0]['visible_contract'])
            self.assertIn('Keep both original articles', built['tasks'][0]['visible_contract'])
            self.assertIn('must be empty', built['tasks'][0]['preparation']['instructions'])
            self.assertEqual(built['checks'][f'wikipedia_{tid}_entry']['conditions'][0]['equals']['text'], title)
            self.assertEqual(built['checks'][f'wikipedia_{tid}_handoff']['conditions'][0]['equals']['text'], related)
            flow = built['flows'][record['scenario_id']]
            for state in flow['states'].values():
                action = state.get('action')
                if action:
                    self.assertIn(action['target'], built['locators'])
            self.assertEqual(flow['states']['search']['action']['text'], related)
            self.assertIn(related, built['locators'][f'wikipedia_{tid}_san_francisco_result']['value'])
            self.assertEqual(built['recipes'][0]['task_id'], tid)
        self.assertEqual(base, before)

    def test_reference_plans_reproduce_with_correct_goal_and_handoff_roles(self):
        for tid in (2052, 2053):
            for mode, count in (('no_takeover', 8), ('takeover', 9)):
                with self.subTest(task=tid, mode=mode):
                    expected = instance_config.reference_plan(get_instance(tid), mode)
                    actual = json.loads((PROJECT_ROOT / 'scripts/wikipedia/reference' / f'{tid}-{mode}.json').read_text())
                    self.assertEqual(actual, expected); validate_plan(actual)
                    self.assertEqual(len(actual['steps']), count)
                    self.assertEqual(actual['steps'][2]['action']['input_text'], evidence.task_article_title(tid))
                    if mode == 'takeover':
                        self.assertEqual(actual['steps'][4]['guards'][0]['selector']['equals']['text'],
                                         evidence.task_article_title(tid, 'related'))

    def test_invalid_article_alias_or_same_target_related_role_is_rejected(self):
        original = get_instance(2052)['parameters']
        for change in ('same_related', 'same_protected', 'bad_api_title', 'same_list'):
            params = deepcopy(original)
            if change.startswith('same_') and change != 'same_list':
                params[change.removeprefix('same_') + '_article'] = deepcopy(params['target_article'])
            elif change == 'bad_api_title':
                params['target_article']['api_title'] = 'Golden_Gate_Bridge'
            else:
                params['lists']['protected'] = params['lists']['destination']
            with self.subTest(change=change), self.assertRaises(ValueError):
                evidence.validate_save_parameters(params)


if __name__ == '__main__':
    unittest.main()
