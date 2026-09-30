"""Swapped document roles preserve exact identities and operation-only inheritance."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from resumebench.schemas.readera import spec_from_record, contract, task_ids, MATERIALS
from resumebench.evaluation.apps.readera import validate_readera_snapshot, ReadEraEvidenceError
from scripts.readera.fixture import prepare_operations, FixtureError
from scripts.readera.instance_config import fragment_from_records, reference_plan_from_record
from resumebench.agents.reference import validate_plan, matching_nodes
from resumebench.evaluation.checks import Checker
from tests.apps.readera.test_resumebench_readera import imported, verdict, completed

ROOT = Path(__file__).resolve().parents[3]
RECORDS = {r['task_id']: r for r in json.loads((ROOT / 'scripts/readera/instances.json').read_text())['instances']}
VARIANTS = ROOT / 'tests/fixtures/pruning_parameter_variants'
RECORDS.update({r['task_id']: r for r in json.loads((VARIANTS / 'records.json').read_text())['instances']
                if r['app'] == 'org.readera'})


class ReadEraInstanceTests(unittest.TestCase):
    def setUp(self):
        self.mock_records = patch('resumebench.schemas.readera.get_instance', side_effect=lambda tid: deepcopy(RECORDS.get(tid)))
        self.mock_records.start()
        self.addCleanup(self.mock_records.stop)

    def initial(self, tid):
        snapshot = imported(tid)
        snapshot['parameters_sha256'] = spec_from_record(RECORDS[tid])['parameters_sha256']
        return prepare_operations(snapshot, tid)[2]

    def test_targets_swap_but_source_operations_and_exact_assets_do_not(self):
        for tid, source, material in ((2114, 2098, 'epub'), (2115, 2099, 'pdf'),
                                      (2130, 2106, 'epub'), (92131, 2107, 'pdf')):
            spec = contract(tid)
            self.assertEqual(spec['source_task_id'], source)
            self.assertEqual(spec['target'], MATERIALS[material])
            self.assertEqual(spec['operation_field'], contract(source)['operation_field'])
            self.assertNotEqual(spec['target']['uri'], contract(source)['target']['uri'])
        with patch('resumebench.schemas.readera.instances_for_source', side_effect=lambda source: [r for r in RECORDS.values() if r['source_task_id'] == source]):
            self.assertEqual(task_ids(), (2098, 2099, 2106, 2107, 2114, 2115, 2130, 92131))

    def test_unknown_id_or_foreign_record_never_inherits_by_range(self):
        with self.assertRaises(ValueError):
            contract(2118)
        for field, value in [('source_task_id', 2106), ('task_id', True), ('app', 'other.app'), ('scenario_id', 'readera_2098_view_weekend')]:
            changed = deepcopy(RECORDS[2114]); changed[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                spec_from_record(changed)
        for field, value in [('target_material', 'unknown'), ('protected_material', 'epub'), ('environment', {})]:
            changed = deepcopy(RECORDS[2114]); changed['parameters'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                spec_from_record(changed)

    def test_membership_completion_and_handoff_follow_source_operation(self):
        for tid in RECORDS:
            initial = self.initial(tid)
            self.assertEqual(verdict(initial, kind='initial'), 'true')
            self.assertEqual(verdict(initial, initial), 'false')
            self.assertEqual(verdict(completed(initial), initial), 'true')
            self.assertEqual(verdict(initial, initial, 'handoff'), 'false' if contract(tid)['source_task_id'] == 2099 else 'true')
            self.assertEqual(verdict(completed(initial), initial, 'handoff'), 'true' if contract(tid)['source_task_id'] == 2099 else 'false')

    def test_unfavorite_instance_keeps_completed_checkpoint_distinct_from_initial(self):
        initial = self.initial(2130)
        checkpoint = completed(initial)
        self.assertEqual(verdict(initial, kind='checkpoint'), 'false')
        self.assertEqual(verdict(checkpoint, kind='initial'), 'false')
        self.assertEqual(verdict(checkpoint, kind='checkpoint'), 'true')
        self.assertEqual(verdict(checkpoint, initial, 'checkpoint'), 'true')
        self.assertEqual(verdict(initial, initial, 'checkpoint'), 'false')
        self.assertEqual(verdict(initial, checkpoint, 'handoff'), 'true')
        self.assertEqual(verdict(initial, checkpoint), 'false')
        self.assertEqual(verdict(checkpoint, checkpoint), 'true')
        manifest, _, _ = prepare_operations(initial, 2130)
        restored = prepare_operations(checkpoint, 2130, manifest=manifest)[2]
        self.assertEqual(restored['tables'], initial['tables'])

    def test_wrong_book_target_duplicate_and_protected_change_fail(self):
        for tid in RECORDS:
            initial = self.initial(tid)
            spec = contract(tid)
            wrong = deepcopy(initial)
            next(row for row in wrong['tables']['docs'] if row['doc_uri'] == spec['protected']['uri'])[spec['operation_field']] = 10
            self.assertEqual(verdict(wrong, initial), 'false')
            for field, value in [('doc_favorites_time', 0), ('doc_to_read_time', 4), ('doc_bookmarks', '[8]')]:
                altered = completed(initial)
                next(row for row in altered['tables']['docs'] if row['doc_uri'] == spec['protected']['uri'])[field] = value
                self.assertEqual(verdict(altered, initial), 'false')
            altered = completed(initial)
            next(row for row in altered['tables']['docs'] if row['doc_uri'] == spec['target']['uri'])['doc_sha1'] = '0' * 40
            self.assertEqual(verdict(altered, initial), 'false')
            altered = completed(initial)
            altered['tables']['colls'].append({'coll_id': 1, 'coll_uri': 'new', 'coll_title': 'unexpected', 'coll_child': 0, 'coll_active_time': 1})
            self.assertEqual(verdict(altered, initial), 'false')

    def test_receipts_and_manifests_reject_other_instance_or_parameters(self):
        initial = self.initial(2114)
        manifest, _, _ = prepare_operations(initial, 2114)
        for digest in (None, 'f' * 64):
            altered = deepcopy(initial); altered['parameters_sha256'] = digest
            with self.assertRaises(ReadEraEvidenceError):
                validate_readera_snapshot(altered)
            altered = deepcopy(manifest); altered['parameters_sha256'] = digest
            with self.assertRaises(FixtureError):
                prepare_operations(initial, 2114, manifest=altered)
        with self.assertRaises(FixtureError):
            prepare_operations(self.initial(2115), 2115, manifest=manifest)
        restored = prepare_operations(completed(initial), 2114, manifest=manifest)[2]
        self.assertEqual(restored['tables'], initial['tables'])

    def test_rendered_controls_bind_swapped_titles_without_cascading_replacement(self):
        fragment = fragment_from_records(list(RECORDS.values()))
        self.assertEqual([task['id'] for task in fragment['tasks']], [2114, 2115, 2130, 92131])
        text = json.dumps(fragment)
        for old in ('readera_2098_', 'readera_2099_', 'readera_2106_', 'readera_2107_'):
            self.assertNotIn(old, text)
        favorite = fragment['locators']['readera_2114_protected_book']['value']
        self.assertIn('Read ResumeBench Reading Sample', favorite)
        pending = fragment['locators']['readera_2115_target_to_read']['value']
        self.assertIn("@text='ResumeBench Reading Sample'", pending)
        checks = fragment['checks']
        checker = Checker({'version': 2, 'checks': {name: rule for name, rule in checks.items() if 'source' not in rule}})
        fixture_root = Path(__file__).parent / 'fixtures'
        pdf = json.loads((fixture_root / 'readera-pdf-settled.json').read_text())
        epub = json.loads((fixture_root / 'loaded_reader.json').read_text())
        self.assertEqual(checker.check('readera_2114_hidden_controls', pdf)['status'], 'true')
        self.assertEqual(checker.check('readera_2114_hidden_controls', epub)['status'], 'false')
        self.assertEqual(checker.check('readera_92131_hidden_controls', epub)['status'], 'true')
        self.assertEqual(checker.check('readera_92131_hidden_controls', pdf)['status'], 'false')
        epub_toolbar = json.loads((fixture_root / 'reader_toolbar.json').read_text())
        pdf_toolbar = json.loads((fixture_root / 'readera-pdf-toolbar.json').read_text())
        self.assertEqual(checker.check('readera_92131_handoff_ui', epub_toolbar)['status'], 'true')
        self.assertEqual(checker.check('readera_92131_handoff_ui', pdf_toolbar)['status'], 'false')
        for record in RECORDS.values():
            for mode in ('no_takeover', 'takeover'):
                plan = reference_plan_from_record(record, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']), 5)
                reference_root = VARIANTS if record['task_id'] == 92131 else ROOT / 'scripts/readera'
                self.assertEqual(plan, json.loads((reference_root / f'reference/{record["task_id"]}-{mode}.json').read_text()))
                self.assertEqual(plan['task_id'], record['task_id'])
                guards = plan['steps'][-1]['guards']
                self.assertEqual(guards[0]['selector']['ancestor']['descendant']['equals']['text'], contract(record['task_id'])['target']['title'])


if __name__ == '__main__':
    unittest.main()
