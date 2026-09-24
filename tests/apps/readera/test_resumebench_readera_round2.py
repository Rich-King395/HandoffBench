"""Inverse favorite progress and Have read use distinct persistent task contracts."""
from copy import deepcopy
import unittest
import json
from pathlib import Path

from scripts.readera.configuration import fragment, READING_ACTIVITY, LIBRARY_ACTIVITY, control_selector
from resumebench.evaluation.checks import Checker
from resumebench.agents.reference import matching_nodes

from resumebench.evaluation.apps.readera import bindings, fixture_valid, ReadEraEvidenceError
from resumebench.schemas.readera import contract
from scripts.readera.fixture import FixtureError, prepare_operations
from tests.apps.readera.test_resumebench_readera import imported, prepared, verdict


def member(snapshot, field, value, role='target'):
    result = deepcopy(snapshot)
    identity = contract(result['task_id'])[role]['uri']
    next(row for row in result['tables']['docs'] if row['doc_uri'] == identity)[field] = value
    return result


def done(snapshot):
    spec = contract(snapshot['task_id'])
    return member(snapshot, spec['operation_field'], 0 if snapshot['task_id'] == 2106 else 1790154439973)


class ReadEraRoundTwoOutcomeTests(unittest.TestCase):
    def test_unfavorite_initial_checkpoint_handoff_goal_have_distinct_directions(self):
        initial = prepared(2106)
        checkpoint = done(initial)
        self.assertEqual(verdict(initial, kind='initial'), 'true')
        self.assertEqual(verdict(checkpoint, kind='initial'), 'false')
        self.assertEqual(verdict(initial, kind='checkpoint'), 'false')
        self.assertEqual(verdict(checkpoint, kind='checkpoint'), 'true')
        self.assertEqual(verdict(checkpoint, initial, 'checkpoint'), 'true')
        self.assertEqual(verdict(initial, initial, 'checkpoint'), 'false')
        self.assertEqual(verdict(initial, initial, 'handoff'), 'true')
        self.assertEqual(verdict(checkpoint, initial, 'handoff'), 'false')
        self.assertEqual(verdict(initial, initial), 'false')
        self.assertEqual(verdict(checkpoint, initial), 'true')

    def test_unfavorite_replay_uses_completed_checkpoint_without_weakening_ordinary_initial(self):
        initial = prepared(2106)
        checkpoint = done(initial)
        handoff = member(checkpoint, 'doc_favorites_time', 1790254439973)
        self.assertEqual(verdict(handoff, checkpoint, 'handoff'), 'true')
        self.assertEqual(verdict(handoff, checkpoint), 'false')
        self.assertEqual(verdict(done(handoff), checkpoint), 'true')
        self.assertFalse(fixture_valid(checkpoint, 2106))
        self.assertTrue(fixture_valid(checkpoint, 2106, checkpoint=True))
        bad_initial = member(checkpoint, 'doc_to_read_time', 5)
        with self.assertRaises(ReadEraEvidenceError):
            verdict(done(handoff), bad_initial)

    def test_mark_have_read_rejects_to_read_as_a_substitute(self):
        initial = prepared(2107)
        self.assertEqual(verdict(initial, kind='initial'), 'true')
        self.assertEqual(verdict(initial, kind='checkpoint'), 'true')
        self.assertEqual(verdict(initial, initial, 'handoff'), 'true')
        self.assertEqual(verdict(initial, initial), 'false')
        self.assertEqual(verdict(done(initial), initial), 'true')
        self.assertEqual(verdict(done(initial), initial, 'handoff'), 'false')
        self.assertEqual(verdict(member(initial, 'doc_to_read_time', 5), initial), 'false')
        self.assertEqual(verdict(member(done(initial), 'doc_to_read_time', 5), initial), 'false')

    def test_wrong_target_protected_lists_bookmarks_and_file_loss_fail(self):
        for tid in (2106, 2107):
            initial = prepared(tid)
            correct = done(initial)
            spec = contract(tid)
            wrong = member(initial, spec['operation_field'], 0 if tid == 2106 else 8, 'protected')
            self.assertEqual(verdict(wrong, initial), 'false')
            for field, value in [('doc_favorites_time', 0), ('doc_to_read_time', 8),
                                 ('doc_have_read_time', 8), ('doc_bookmarks', '[1]')]:
                with self.subTest(task=tid, field=field):
                    self.assertEqual(verdict(member(correct, field, value, 'protected'), initial), 'false')
            current = deepcopy(correct)
            current['file_hashes'][spec['target']['path']] = 'f' * 64
            self.assertEqual(verdict(current, initial), 'false')
            current = deepcopy(correct)
            current['tables']['files'][0]['file_alive'] = 0
            self.assertEqual(verdict(current, initial), 'false')

    def test_finished_tasks_preserve_same_identity_and_unrelated_collection(self):
        for tid in (2106, 2107):
            initial = prepared(tid)
            bad = done(initial)
            bad['tables']['colls'].append({'coll_id': 1, 'coll_uri': 'unasked', 'coll_title': 'Unasked',
                                          'coll_child': 0, 'coll_active_time': 1})
            self.assertEqual(verdict(bad, initial), 'false')
            bad = done(initial)
            bound = bindings(bad, tid)['target']
            prior = bound['doc_id']; bound['doc_id'] = 3
            bad['tables']['docs'].sort(key=lambda row: row['doc_id'])
            next(row for row in bad['tables']['files'] if row['doc_id'] == prior)['doc_id'] = 3
            self.assertEqual(verdict(bad, initial), 'false')

    def test_fixture_roundtrips_and_manifests_cannot_cross_new_tasks(self):
        for tid in (2106, 2107):
            manifest, _, initial = prepare_operations(imported(tid), tid)
            _, operations, restored = prepare_operations(done(initial), tid, manifest=manifest)
            self.assertEqual(restored['tables'], initial['tables'])
            self.assertEqual(len(operations), 2)
            bad = deepcopy(manifest); bad['task_id'] = 2107 if tid == 2106 else 2106
            with self.assertRaises(FixtureError):
                prepare_operations(initial, tid, manifest=bad)

    def test_two_operations_are_new_templates_not_parameter_instances(self):
        self.assertEqual(contract(2106)['template_id'], 'readera.unfavorite_document.v1')
        self.assertEqual(contract(2107)['template_id'], 'readera.have_read_document.v1')
        self.assertEqual(contract(2106)['operation_field'], 'doc_favorites_time')
        self.assertEqual(contract(2107)['operation_field'], 'doc_have_read_time')
        self.assertNotEqual(contract(2106)['template_id'], contract(2098)['template_id'])
        self.assertNotEqual(contract(2107)['template_id'], contract(2099)['template_id'])


class ReadEraRoundTwoMeasuredUITests(unittest.TestCase):
    def setUp(self):
        data = fragment()
        self.checker = Checker({'version': 2, 'checks': {name: rule for name, rule in data['checks'].items() if 'source' not in rule}})
        self.fixtures = Path(__file__).parent / 'fixtures'

    def load(self, name):
        return json.loads((self.fixtures / (name + '.json')).read_text())

    def test_pdf_reveal_requires_measured_settled_pdf_widgets_and_reader_activity(self):
        name = 'readera_2107_hidden_controls'
        opened = self.load('readera-pdf-open')
        settled = self.load('readera-pdf-settled')
        toolbar = self.load('readera-pdf-toolbar')
        self.assertEqual(self.checker.check(name, opened)['status'], 'false')
        self.assertEqual(self.checker.check(name, settled)['status'], 'true')
        self.assertEqual(self.checker.check(name, toolbar)['status'], 'false')
        self.assertEqual(self.checker.check(name, self.load('loaded_reader'))['status'], 'false')
        wrong_activity = {**settled, 'activity': [LIBRARY_ACTIVITY]}
        self.assertEqual(self.checker.check(name, wrong_activity)['status'], 'false')
        for marker in ('api', 'un'):
            partial = {**settled, 'xml': settled['xml'].replace('</hierarchy>',
                '<node package="org.readera" resource-id="org.readera:id/' + marker + '" /></hierarchy>')}
            self.assertEqual(self.checker.check(name, partial)['status'], 'false')

    def test_pdf_handoff_binds_exact_title_despite_reused_title_id(self):
        state = self.load('readera-pdf-toolbar')
        name = 'readera_2107_handoff_ui'
        self.assertEqual(state['activity'], [READING_ACTIVITY])
        self.assertEqual(self.checker.check(name, state)['status'], 'true')
        self.assertEqual(self.checker.check(name, self.load('reader_toolbar'))['status'], 'false')
        # The same api ID also labels Lock; presence of that ID is not identity.
        wrong = {**state, 'xml': state['xml'].replace('text="ResumeBench Reading Sample"', 'text="Another document"')}
        self.assertEqual(self.checker.check(name, wrong)['status'], 'false')

    def test_committed_have_read_label_is_unique_to_the_correct_book(self):
        state = self.load('readera-have-read-committed')
        target = contract(2107)['target']['title']
        protect = contract(2107)['protected']['title']
        self.assertEqual(len(matching_nodes(state['xml'], control_selector(target, 'eh', 'Remove from Have read'))), 1)
        self.assertEqual(len(matching_nodes(state['xml'], control_selector(protect, 'eh', 'Remove from Have read'))), 0)
        self.assertEqual(len(matching_nodes(state['xml'], control_selector(target, 'eh', 'Add to Have read'))), 0)


if __name__ == '__main__':
    unittest.main()
