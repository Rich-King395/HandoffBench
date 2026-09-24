"""Explicit inverse-operation instances preserve real identity and replay semantics."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import yaml

from resumebench.core.instances import get_instance
from resumebench.schemas.antennapod import (
    contract, contract_sha256, instance_contract, operation_task_id, task_ids, validate_record,
)
from resumebench.evaluation.apps.antennapod import evaluate_antennapod, AntennaPodEvidenceError
from resumebench.agents.reference import validate_plan
from scripts.antennapod.configuration import reference as unified_reference
from scripts.antennapod.extension_config import reference as inverse_reference
from scripts.antennapod.instance_config import build, reference_plan
from scripts.antennapod.fixture import restore_operations, FixtureError
from tests.apps.antennapod.test_resumebench_antennapod_evidence import empty, seeded, verdict
from tests.apps.antennapod.test_resumebench_antennapod_inverse_templates import complete

ROOT = Path(__file__).resolve().parents[3]


class AntennaPodInverseInstanceTests(unittest.TestCase):
    def test_explicit_source_and_independent_namespaces(self):
        for tid, source, target, protected in ((2096, 2092, 'Lunch Break', 'Evening Reading'),
                                                (2097, 2093, 'Weekend Review', 'Morning Walk')):
            record = get_instance(tid)
            validate_record(record)
            self.assertEqual(operation_task_id(tid), source)
            self.assertIn(tid, task_ids())
            spec = contract(tid)
            self.assertEqual(spec, instance_contract(record))
            self.assertEqual((spec['target_title'], spec['protected_title']), (target, protected))
            self.assertEqual(spec['feed_title'], f'ResumeBench {tid} Daily Audio')
            self.assertEqual(spec['feed_url'], f'http://127.0.0.1:8765/antennapod/{tid}/feed.xml')
            self.assertEqual(spec['target_guid'], f'resumebench-{tid}-target-v1')
            self.assertNotEqual(contract_sha256(tid), contract_sha256(source))
            with patch('resumebench.schemas.antennapod.get_instance', return_value=None):
                with self.assertRaises(ValueError):
                    contract(tid)
        for tid in (2095, 2098, True, '2096'):
            with self.assertRaises(ValueError):
                contract(tid)

    def test_roots_wrong_source_and_ambiguous_title_cannot_be_instances(self):
        for tid in (2096, 2097):
            good = get_instance(tid)
            for field, value in (('task_id', 2092), ('source_task_id', 2085),
                                 ('source_task_id', 2099), ('scenario_id', 'antennapod_9999_unrelated')):
                bad = deepcopy(good); bad[field] = value
                with self.assertRaises(ValueError):
                    validate_record(bad)
            bad = deepcopy(good); bad['parameters']['target_title'] = bad['parameters']['protected_title']
            with self.assertRaises(ValueError):
                validate_record(bad)
            bad = deepcopy(good); bad['parameters']['feed_url'] = contract(good['source_task_id'])['feed_url']
            with self.assertRaises(ValueError):
                validate_record(bad)

    def test_both_new_initials_are_incomplete_and_correct_goal_preserves_protection(self):
        for tid in (2096, 2097):
            _, _, initial = seeded(tid)
            self.assertEqual(verdict(initial, initial, 'initial'), 'true')
            self.assertEqual(verdict(initial, initial), 'false')
            final = complete(initial)
            self.assertEqual(verdict(final, initial), 'true')
            self.assertEqual(verdict(final, final, 'initial'), 'false')
            protected_lost = deepcopy(final); protected_lost['tables']['Favorites'] = []
            self.assertEqual(verdict(protected_lost, initial), 'false')
            queued_lost = deepcopy(final); queued_lost['tables']['Queue'] = []
            self.assertEqual(verdict(queued_lost, initial), 'false')

    def test_completion_and_rollback_require_opposite_private_states(self):
        _, _, initial = seeded(2096)
        self.assertEqual(verdict(initial, initial, 'handoff'), 'false')
        self.assertEqual(verdict(complete(initial), initial, 'handoff'), 'true')
        _, _, initial = seeded(2097)
        checkpoint = complete(initial)
        rule = {'source': 'android_antennapod', 'package': 'de.danoeh.antennapod', 'task_id': 2097, 'kind': 'checkpoint'}
        self.assertEqual(evaluate_antennapod(rule, {'antennapod_snapshot': checkpoint})['status'], 'true')
        self.assertEqual(verdict(initial, initial, 'checkpoint'), 'false')
        self.assertEqual(verdict(checkpoint, checkpoint, 'initial'), 'false')
        self.assertEqual(verdict(checkpoint, initial, 'handoff'), 'false')
        self.assertEqual(verdict(initial, checkpoint, 'handoff'), 'true')
        duplicate = deepcopy(initial)
        duplicate['tables']['Queue'].append({**duplicate['tables']['Queue'][-1], 'id': 2})
        self.assertEqual(verdict(duplicate, initial, 'handoff'), 'false')
        reversed_queue = deepcopy(initial)
        reversed_queue['tables']['Queue'] = [{**r, 'id': i} for i, r in enumerate(reversed(initial['tables']['Queue']))]
        self.assertEqual(verdict(reversed_queue, initial, 'handoff'), 'false')

    def test_wrong_private_identity_missing_evidence_and_media_mutation_do_not_pass(self):
        for tid, source in ((2096, 2092), (2097, 2093)):
            _, _, initial = seeded(tid); final = complete(initial)
            _, _, source_initial = seeded(source)
            with self.assertRaises(AntennaPodEvidenceError):
                verdict(final, source_initial)
            invalid = deepcopy(final); invalid.pop('playback_after')
            with self.assertRaises(AntennaPodEvidenceError):
                verdict(invalid, initial)
            invalid = deepcopy(final); invalid['tables']['FeedItems'][0]['item_identifier'] = contract(source)['target_guid']
            self.assertEqual(verdict(invalid, initial), 'false')
            for field in ('position', 'downloaded', 'played_duration'):
                invalid = deepcopy(final); invalid['tables']['FeedMedia'][0][field] = 1
                self.assertEqual(verdict(invalid, initial), 'false')
            invalid = deepcopy(final); invalid['playback_after'] = [3]
            self.assertEqual(verdict(invalid, initial), 'false')

    def test_manifest_binds_parameters_and_owned_identity_not_source_template(self):
        for tid, source in ((2096, 2092), (2097, 2093)):
            manifest, _, initial = seeded(tid); final = complete(initial)
            self.assertEqual(manifest['contract_sha256'], contract_sha256(tid))
            _, restored = restore_operations(final, manifest)
            self.assertEqual(restored['tables'], initial['tables'])
            _, cleaned = restore_operations(final, manifest, cleanup=True)
            self.assertEqual(cleaned['tables'], empty(tid)['tables'])
            source_manifest, _, _ = seeded(source)
            with self.assertRaises(FixtureError):
                restore_operations(final, source_manifest)
            for field, value in (('contract_sha256', None), ('item_ids', [1]), ('media_ids', [999]), ('feed_id', 999)):
                bad = deepcopy(manifest); bad[field] = value
                with self.assertRaises(FixtureError):
                    restore_operations(final, bad)
            bad = get_instance(tid); bad['parameters']['target_title'] = 'Changed Episode'
            with patch('resumebench.schemas.antennapod.get_instance', return_value=bad):
                with self.assertRaises(FixtureError):
                    restore_operations(final, manifest)

    def test_renderer_rebinds_every_private_boundary_and_exposes_only_ui_navigation(self):
        base = {}
        for name in ('tasks', 'scenarios', 'flows', 'locators', 'checks', 'recipes'):
            path = ROOT/'resumebench/configs'/(name+('.json' if name=='tasks' else '.yaml'))
            base[name] = json.loads(path.read_text()) if name=='tasks' else yaml.safe_load(path.read_text())
        result = build(base, [get_instance(2096), get_instance(2097)])
        self.assertEqual({t['id'] for t in result['tasks']}, {2096, 2097})
        serialized = json.dumps(result)
        for token in ('antennapod_2092_', 'antennapod_2093_', 'ResumeBench 2092', 'ResumeBench 2093', 'Daily Briefing', 'Evening Review'):
            self.assertNotIn(token, serialized)
        for tid in (2096, 2097):
            prefix = f'antennapod_{tid}_'
            scene = next(s for s in result['scenarios']['scenarios'] if s['entry_id']==prefix+'entry')
            flow = result['flows'][scene['flow_id']]
            for key in (flow['before_check'], flow['after_check']):
                check = result['checks'][key]
                self.assertEqual(check['task_id'], tid)
                self.assertEqual(check['source'], 'android_antennapod')
                self.assertIn(check['ui_check'], result['checks'])
            for state_name, state in flow['states'].items():
                if state_name not in (flow['initial_state'], 'handoff'):
                    self.assertNotIn('source', result['checks'][state['check']])
            self.assertEqual(result['checks'][flow['before_check']]['kind'], 'initial' if tid==2096 else 'checkpoint')
            if tid==2097:
                self.assertEqual(scene['replay_initial_check'], prefix+'checkpoint')
            else:
                self.assertNotIn('replay_initial_check', scene)

    def test_all_reference_entrypoints_select_the_inverse_operation_with_real_identity(self):
        for tid in (2096, 2097):
            for mode in ('no_takeover', 'takeover'):
                record = get_instance(tid)
                plan = reference_plan(record, mode)
                self.assertEqual(plan, unified_reference(tid, mode))
                self.assertEqual(plan, inverse_reference(tid, mode))
                self.assertEqual(plan, inverse_reference(tid, mode, record=record))
                validate_plan(plan)
                self.assertEqual(plan['task_id'], tid)
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertNotIn('Add to queue', json.dumps(plan))
                self.assertNotIn('"source":', json.dumps(plan))
                with self.assertRaises(ValueError):
                    unified_reference(2092, mode, record=record)
                if mode=='takeover':
                    self.assertEqual(plan['scenario_id'], record['scenario_id'])
        for tid in (2084, 2085, 2088, 2089, 2092, 2093):
            for mode in ('no_takeover', 'takeover'):
                path = ROOT/f'scripts/antennapod/reference/{tid}-{mode}.json'
                self.assertEqual(unified_reference(tid, mode), json.loads(path.read_text()))


if __name__ == '__main__':
    unittest.main()
