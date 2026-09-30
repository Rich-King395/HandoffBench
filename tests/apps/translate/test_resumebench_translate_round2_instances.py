"""Parameter binding for copy evidence and history-only deletion instances."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.evaluation.apps.translate import read_translate_snapshot
from resumebench.evaluation.clipboard import ClipboardEvidenceError
from resumebench.schemas.translate import (
    CLIPBOARD_PLACEHOLDER, TARGET, PROTECTED, contract, task_ids,
)
from scripts.translate.configuration import fragment
from scripts.translate.fixture import (
    FixtureError, manifest_for, validate_ownership, validate_protected_history_rebuild,
)
from scripts.translate.instance_config import build, instance_records, reference_plan_from_record
from scripts.translate.prepare import TranslatePreparer
from tests.apps.translate.test_resumebench_translate_evidence import initial, row, serialized, verdict
from tests.apps.translate.test_resumebench_translate_round2_evidence import clipboard
from tests.apps.translate.test_resumebench_translate_history_navigation import state


class TranslateRound2InstanceTests(unittest.TestCase):
    def setUp(self):
        self.records = {item['task_id']: item for item in instance_records()}
        variants = Path(__file__).resolve().parents[3] / 'tests/fixtures/pruning_parameter_variants/records.json'
        self.records.update({r['task_id']: r for r in json.loads(variants.read_text())['instances']
                             if r['app'] == 'com.google.android.apps.translate'})
        lookup = patch('resumebench.core.instances.get_instance',
                       side_effect=lambda tid: deepcopy(self.records.get(tid)))
        lookup.start()
        self.addCleanup(lookup.stop)

    def start(self, tid, *, prepared=True):
        value = initial(tid)
        if prepared:
            value['tables']['saved'].append(row(contract(tid)['target'], '*target'))
            value['tables']['history'].append(row(contract(tid)['target'], '*target-history'))
        if contract(tid)['operation'] == 'copy_translation':
            value['clipboard'] = clipboard(CLIPBOARD_PLACEHOLDER)
        return value

    def test_round2_contract_inherits_operation_policy_and_is_discoverable(self):
        self.assertEqual(contract(92132)['operation'], 'copy_translation')
        self.assertEqual(contract(92132)['history_view_policy'], contract(2108)['history_view_policy'])
        self.assertEqual(contract(2133)['operation'], 'delete_history')
        self.assertNotIn('history_view_policy', contract(2133))
        with patch('resumebench.core.instances.instances_for_source', side_effect=lambda source:
                   [record for record in self.records.values() if record['source_task_id'] == source]):
            self.assertEqual(set(task_ids()), {2100, 2101, 2108, 2109, 2116, 2117, 92132, 2133})

    def test_copy_requires_bound_translation_in_actual_clipboard_and_other_phrase_handoff(self):
        before = self.start(92132)
        self.assertEqual(verdict(before, kind='initial'), 'true')
        self.assertEqual(verdict(before, before), 'false')
        after = deepcopy(before)
        after['clipboard'] = clipboard(PROTECTED['output'])
        self.assertEqual(verdict(after, before, 'handoff'), 'true')
        self.assertEqual(verdict(after, before), 'false')
        target = contract(92132)['target']
        for text, expected in ((target['output'], 'true'), (TARGET['output'], 'false'),
                               (target['input'], 'false'), ('Copied', 'false')):
            after['clipboard'] = clipboard(text)
            self.assertEqual(verdict(after, before), expected)
        del after['clipboard']
        with self.assertRaises(ClipboardEvidenceError):
            verdict(after, before)

    def test_copy_revisit_permission_follows_instance_target_not_seed_phrase(self):
        before = self.start(92132)
        before['tables']['history'].append(row(TARGET, '*z-seed-history'))
        after = deepcopy(before)
        after['clipboard'] = clipboard(contract(92132)['target']['output'])
        for item in after['tables']['history'][:2]:
            item['id'] += '-reopened'
            item['created'] += 1000
        self.assertEqual(verdict(after, before), 'true')
        for key, value in (('id', '*z-seed-history-reopened'), ('created', 1)):
            wrong = deepcopy(after)
            wrong['tables']['history'][-1][key] = value
            self.assertEqual(verdict(wrong, before), 'false')

    def test_history_completion_deletes_only_bound_target_preserving_saved_and_seed(self):
        before = self.start(2133)
        for name in ('saved', 'history'):
            before['tables'][name].append(row(TARGET, '*z-seed-'+name))
        self.assertEqual(verdict(before, kind='initial'), 'true')
        self.assertEqual(verdict(before, before), 'false')
        after = deepcopy(before)
        after['tables']['history'].pop(1)
        self.assertEqual(verdict(after, before, 'handoff'), 'true')
        self.assertEqual(verdict(after, before), 'true')
        self.assertEqual(verdict(after, kind='initial'), 'false')
        self.assertEqual(after['tables']['saved'], before['tables']['saved'])
        wrong = deepcopy(before)
        wrong['tables']['history'].pop()
        self.assertEqual(verdict(wrong, before), 'false')
        for name, index in (('saved', 1), ('history', 0), ('history', 1)):
            wrong = deepcopy(after)
            wrong['tables'][name].pop(index)
            self.assertEqual(verdict(wrong, before), 'false')

    def test_readonly_reader_collects_clipboard_only_for_copy_instance(self):
        for tid in (92132, 2133):
            expected = self.start(tid)
            chunks = [serialized({'tables': {name: rows}})
                      for name, rows in expected['tables'].items()]
            with patch('resumebench.evaluation.apps.translate.verify_offline_environment',
                       return_value=expected['environment']), \
                 patch('resumebench.evaluation.apps.translate._run', side_effect=chunks*2), \
                 patch('resumebench.evaluation.clipboard.read_clipboard_snapshot',
                       return_value=clipboard(CLIPBOARD_PLACEHOLDER)) as reader:
                actual = read_translate_snapshot('adb', 'emulator-5558', tid)
            self.assertEqual(actual['tables'], expected['tables'])
            self.assertEqual(reader.call_count, int(tid == 92132))
            self.assertEqual('clipboard' in actual, tid == 92132)

    def test_manifest_and_missing_protected_history_checks_apply_to_instances(self):
        for tid in (92132, 2133):
            original, baseline = self.start(tid, prepared=False), self.start(tid)
            manifest = manifest_for(tid, 'emulator-5558', original, baseline)
            validate_ownership(baseline, tid, 'emulator-5558', manifest)
            wrong = deepcopy(baseline)
            wrong['tables']['history'][0]['created'] += 1
            with self.assertRaisesRegex(FixtureError, 'unowned_history'):
                validate_ownership(wrong, tid, 'emulator-5558', manifest)
            missing = deepcopy(original)
            missing['tables']['history'].clear()
            validate_protected_history_rebuild(missing, original)

    def test_prepare_binds_target_and_keeps_copy_and_history_goals_incomplete(self):
        for tid in (92132, 2133):
            for entry in (False, True):
                with self.subTest(task_id=tid, entry=entry), tempfile.TemporaryDirectory() as directory, \
                     patch('resumebench.evaluation.clipboard.ensure_clipboard_helper', return_value={}) as helper, \
                     patch('resumebench.evaluation.clipboard.set_fixture_clipboard') as setter:
                    device = Mock(serial='emulator-5558')
                    worker = TranslatePreparer(device, tid, directory, {})
                    before, baseline = self.start(tid, prepared=False), self.start(tid)
                    worker.snapshot = Mock(side_effect=[before, baseline, baseline] if entry else [before, baseline])
                    for method in ('reset_owned', 'home', 'set_language', 'save_phrase', 'click',
                                   'reconnect_saved_entry_session'):
                        setattr(worker, method, Mock())
                    for method in ('wait', 'open_saved_entry', 'open_history_entry'):
                        setattr(worker, method, Mock(return_value={'directory': 'public-ui'}))
                    worker.run('entry' if entry else 'baseline', manifest_path=Path(directory)/'ownership.json',
                               seed_owned_phrases=True)
                    worker.save_phrase.assert_called_once_with(contract(tid)['target'])
                    self.assertEqual(helper.call_count, int(tid == 92132))
                    self.assertEqual(setter.call_count, int(tid == 92132))
                    if tid == 92132:
                        self.assertEqual(setter.call_args.args[2], CLIPBOARD_PLACEHOLDER)
                        self.assertEqual(worker.click.call_count, int(entry))
                        if entry:
                            self.assertEqual(worker.click.call_args.args[0]['text'], contract(tid)['target']['input'])
                    else:
                        worker.click.assert_not_called()
                    self.assertEqual(worker.open_history_entry.call_count, int(entry and tid == 2133))
                    self.assertEqual(verdict(baseline, baseline), 'false')

    def test_history_navigation_requires_the_instance_phrase(self):
        seed = state('translate-history-two.xml')
        bound = deepcopy(seed)
        target = contract(2133)['target']
        bound['xml'] = bound['xml'].replace(TARGET['input'], target['input']).replace(TARGET['output'], target['output'])
        with tempfile.TemporaryDirectory() as directory, patch('scripts.translate.prepare.time.sleep'):
            worker = TranslatePreparer(Mock(), 2133, directory, {})
            worker.home = Mock()
            worker.capture = Mock(side_effect=[seed, bound])
            worker.click = Mock()
            self.assertEqual(worker.open_history_entry(), bound)
            self.assertEqual(worker.capture.call_count, 2)
            worker.click.assert_not_called()

    def test_render_and_checked_in_references_reuse_round2_operations(self):
        seed = fragment()
        base = {name: {name: seed[name]} for name in ('tasks', 'checks', 'flows', 'locators', 'recipes')}
        base['scenarios'] = {'entries': seed['entries'], 'scenarios': seed['scenarios']}
        selected = [self.records[tid] for tid in (92132, 2133)]
        rendered = build(base, selected)
        encoded = json.dumps(rendered, ensure_ascii=False)
        self.assertNotIn(TARGET['input'], encoded)
        self.assertNotIn(TARGET['output'], encoded)
        self.assertNotIn('the train', encoded)
        references = Path(__file__).resolve().parents[3]/'scripts/translate/reference'
        for record in selected:
            tid = record['task_id']
            self.assertEqual(rendered['checks'][f'translate_{tid}_goal']['task_id'], tid)
            for mode in ('no_takeover', 'takeover'):
                expected = reference_plan_from_record(record, mode)
                reference_root = (Path(__file__).resolve().parents[3] /
                                  'tests/fixtures/pruning_parameter_variants/reference' if tid == 92132 else references)
                self.assertEqual(json.loads((reference_root/f'{tid}-{mode}.json').read_text()), expected)
                actions = [step['action']['action'] for step in expected['steps']]
                self.assertLessEqual(len(actions), 20)
                self.assertNotIn('text', actions)
                self.assertEqual(actions[-1], 'done')
                if tid == 2133 and mode == 'takeover':
                    self.assertEqual(actions, ['tap', 'tap', 'done'])


if __name__ == '__main__':
    unittest.main()
