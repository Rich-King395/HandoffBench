"""Independent clipboard and local-history goals preserve complete inventories."""
from copy import deepcopy
import unittest

from resumebench.schemas.translate import TARGET, PROTECTED, CLIPBOARD_PLACEHOLDER, contract_sha256
from resumebench.evaluation.apps.translate import TranslateEvidenceError
from tests.apps.translate.test_resumebench_translate_evidence import initial, row, verdict


def round2_initial(task_id=2109):
    result = initial(2101)
    result['task_id'] = task_id
    result['contract_sha256'] = contract_sha256(task_id)
    if task_id == 2108:
        result['clipboard'] = clipboard(CLIPBOARD_PLACEHOLDER)
    return result


def clipboard(text):
    from tests.devices.test_resumebench_clipboard import snapshot
    return snapshot(text)


def history_deleted(before):
    value = deepcopy(before)
    value['tables']['history'] = [r for r in value['tables']['history'] if r['id'] != '*target-history']
    return value


class LocalHistoryOutcomeTests(unittest.TestCase):
    def test_independent_goal_initial_incomplete_delete_succeeds(self):
        before = round2_initial()
        self.assertEqual(verdict(before, kind='initial'), 'true')
        self.assertEqual(verdict(before, before), 'false')
        self.assertEqual(verdict(before, before, 'checkpoint'), 'true')
        after = history_deleted(before)
        self.assertEqual(verdict(after, before, 'handoff'), 'true')
        self.assertEqual(verdict(after, before), 'true')
        self.assertEqual(after['tables']['saved'], before['tables']['saved'])

    def test_completed_history_not_valid_initial_or_replay_entry(self):
        done = history_deleted(round2_initial())
        self.assertEqual(verdict(done, kind='initial'), 'false')
        self.assertEqual(verdict(done, kind='checkpoint'), 'false')
        with self.assertRaises(TranslateEvidenceError):
            verdict(done, done)

    def test_saved_removal_is_wrong_goal(self):
        before = round2_initial()
        saved_removed = deepcopy(before)
        saved_removed['tables']['saved'].pop()
        self.assertEqual(verdict(saved_removed, before), 'false')
        saved_removed['tables']['history'].pop()
        self.assertEqual(verdict(saved_removed, before), 'false')

    def test_whole_history_clear_fails(self):
        before = round2_initial(); after = history_deleted(before)
        after['tables']['history'] = []
        self.assertEqual(verdict(after, before), 'false')

    def test_protected_history_identity_or_payload_changed_fails(self):
        before = round2_initial()
        for key, value in [('id', '*different'), ('input', 'Other sentence.'), ('sl', 'fr'),
                           ('tl', 'es'), ('translation', 'Wrong.'), ('created', 1), ('output', '{}')]:
            after = history_deleted(before)
            after['tables']['history'][0][key] = value
            self.assertEqual(verdict(after, before), 'false', key)

    def test_every_saved_identity_and_payload_preserved(self):
        before = round2_initial()
        for index in range(2):
            for key, value in [('id', '*different'), ('translation', 'Wrong.'), ('created', 1)]:
                after = history_deleted(before)
                after['tables']['saved'][index][key] = value
                after['tables']['saved'].sort(key=lambda row: row['id'])
                self.assertEqual(verdict(after, before), 'false', (index, key))

    def test_other_history_rows_are_protected_too(self):
        before = round2_initial()
        item = {'sl': 'en', 'tl': 'es', 'input': 'Good morning.', 'output': 'Buenos días.'}
        before['tables']['history'].insert(0, row(item, '*another-history'))
        after = history_deleted(before)
        self.assertEqual(verdict(after, before), 'true')
        after['tables']['history'].pop(0)
        self.assertEqual(verdict(after, before), 'false')

    def test_wrong_language_or_changed_payload_does_not_satisfy_absence(self):
        before = round2_initial()
        for key, value in [('sl', 'fr'), ('tl', 'zh-CN'), ('input', TARGET['input']+' ')]:
            after = deepcopy(before)
            after['tables']['history'][-1][key] = value
            self.assertEqual(verdict(after, before), 'false')

    def test_duplicate_target_or_wrong_phrase_invalid_initial(self):
        before = round2_initial()
        before['tables']['history'].append(row(TARGET, '*target-history2'))
        self.assertEqual(verdict(before, kind='initial'), 'false')
        before = round2_initial()
        before['tables']['history'][-1]['translation'] = 'Wrong.'
        self.assertEqual(verdict(before, kind='initial'), 'false')

    def test_only_access_time_is_ignored(self):
        before = round2_initial(); after = history_deleted(before)
        for name in ('saved', 'history'):
            for item in after['tables'][name]:
                item['accessed'] += 1000
        self.assertEqual(verdict(after, before), 'true')

    def test_checkpoint_requires_same_target_identity(self):
        before = round2_initial(); current = deepcopy(before)
        current['tables']['history'][-1]['id'] = '*target-history-new'
        self.assertEqual(verdict(current, before, 'checkpoint'), 'false')

    def test_legacy_contract_digest_and_operation_unchanged(self):
        from resumebench.schemas.translate import contract
        self.assertEqual(contract(2100)['operation'], 'save')
        self.assertEqual(contract(2101)['operation'], 'remove')
        self.assertEqual(contract(2108)['operation'], 'copy_translation')
        self.assertEqual(contract(2109)['operation'], 'delete_history')


class CopyTranslationOutcomeTests(unittest.TestCase):
    def test_copy_exact_output_is_new_goal(self):
        before = round2_initial(2108)
        self.assertEqual(verdict(before, kind='initial'), 'true')
        self.assertEqual(verdict(before, before, 'checkpoint'), 'true')
        self.assertEqual(verdict(before, before), 'false')
        after = deepcopy(before); after['clipboard'] = clipboard(TARGET['output'])
        self.assertEqual(verdict(after, before), 'true')
        self.assertEqual(verdict(after, before, 'checkpoint'), 'false')

    def test_protected_copy_handoff_requires_actual_clipboard(self):
        before = round2_initial(2108); handoff = deepcopy(before)
        handoff['clipboard'] = clipboard(PROTECTED['output'])
        self.assertEqual(verdict(handoff, before, 'handoff'), 'true')
        self.assertEqual(verdict(handoff, before), 'false')
        self.assertEqual(verdict(before, before, 'handoff'), 'false')

    def test_source_other_translation_empty_and_toast_never_succeed(self):
        before = round2_initial(2108)
        for value in (TARGET['input'], PROTECTED['output'], '', None, 'Copied', TARGET['output']+' '):
            after = deepcopy(before); after['clipboard'] = clipboard(value)
            self.assertEqual(verdict(after, before), 'false', value)

    def test_wrong_initial_placeholder_rejected(self):
        wrong = round2_initial(2108); wrong['clipboard'] = clipboard(TARGET['output'])
        self.assertEqual(verdict(wrong, kind='initial'), 'false')
        self.assertEqual(verdict(wrong, kind='checkpoint'), 'false')
        with self.assertRaises(TranslateEvidenceError):
            verdict(wrong, wrong)

    def test_any_saved_or_history_change_invalidates_copy(self):
        before = round2_initial(2108)
        for table in ('saved', 'history'):
            for change in (('delete', 'recreate', 'modify', 'add') if table == 'saved' else ('delete', 'payload', 'add')):
                after = deepcopy(before); after['clipboard'] = clipboard(TARGET['output'])
                if change == 'delete': after['tables'][table].pop()
                elif change == 'recreate': after['tables'][table][-1]['id'] += '-new'
                elif change == 'modify': after['tables'][table][-1]['created'] += 1
                elif change == 'payload': after['tables'][table][-1]['translation'] = 'Wrong.'
                else: after['tables'][table].append(row(TARGET, '*target-duplicate'))
                after['tables'][table].sort(key=lambda record: record['id'])
                self.assertEqual(verdict(after, before), 'false', (table, change))

    def test_only_two_viewed_phrases_can_regenerate_history_metadata(self):
        before = round2_initial(2108); after = deepcopy(before)
        after['clipboard'] = clipboard(TARGET['output'])
        for item in after['tables']['history']:
            item['id'] += '-reopened'
            item['created'] += 1000
            item['accessed'] += 1000
        after['tables']['history'].sort(key=lambda row: row['id'])
        self.assertEqual(verdict(after, before), 'true')
        other = {'sl': 'en', 'tl': 'es', 'input': 'Good morning.', 'output': 'Buenos días.'}
        before['tables']['history'].insert(0, row(other, '*another'))
        after['tables']['history'].insert(0, row(other, '*another'))
        self.assertEqual(verdict(after, before), 'true')
        for key, value in [('id', '*another-reopened'), ('created', 1)]:
            changed = deepcopy(after); changed['tables']['history'][0][key] = value
            self.assertEqual(verdict(changed, before), 'false')

    def test_access_time_only_can_change(self):
        before = round2_initial(2108); after = deepcopy(before)
        after['clipboard'] = clipboard(TARGET['output'])
        for table in ('saved', 'history'):
            for item in after['tables'][table]: item['accessed'] += 1
        self.assertEqual(verdict(after, before), 'true')

    def test_clipboard_wrong_device_or_binary_fails(self):
        before = round2_initial(2108)
        for key, value in [('device_serial', 'emulator-5556'), ('helper_jar_sha256', 'e'*64)]:
            after = deepcopy(before); after['clipboard'] = clipboard(TARGET['output'])
            after['clipboard'][key] = value
            self.assertEqual(verdict(after, before), 'false')

    def test_clipboard_missing_failed_or_incomplete_is_error(self):
        from resumebench.evaluation.clipboard import ClipboardEvidenceError
        before = round2_initial(2108)
        for value in (None, {}, {'status': 'error'}, {'text': TARGET['output']}):
            after = deepcopy(before); after['clipboard'] = value
            with self.assertRaises(ClipboardEvidenceError): verdict(after, before)

    def test_uri_or_intent_and_multiple_items_never_succeed(self):
        before = round2_initial(2108)
        for key in ('has_uri', 'has_intent'):
            after = deepcopy(before); after['clipboard'] = clipboard(TARGET['output'])
            after['clipboard']['items'][0][key] = True
            self.assertEqual(verdict(after, before), 'false')
        after = deepcopy(before); after['clipboard'] = clipboard(TARGET['output'])
        after['clipboard']['items'] *= 2
        self.assertEqual(verdict(after, before), 'false')

    def test_missing_target_or_protection_history_invalidates_initial(self):
        for index in (0, 1):
            value = round2_initial(2108); value['tables']['history'].pop(index)
            self.assertEqual(verdict(value, kind='initial'), 'false')


class MeasuredRound2ProjectionTests(unittest.TestCase):
    def load(self, name, task_id):
        from pathlib import Path
        import json
        result = json.loads((Path(__file__).parent/'fixtures'/(name+'.json')).read_text())
        # Reuse only measured business inventory, under this unit-test contract.
        result['task_id'] = task_id
        result['contract_sha256'] = contract_sha256(task_id)
        if task_id == 2108: result['clipboard'] = clipboard(CLIPBOARD_PLACEHOLDER)
        return result

    def test_measured_swipe_deletes_history_and_preserves_all_saved_and_other_history(self):
        before = self.load('translate-before-history-delete', 2109)
        after = self.load('translate-after-history-delete', 2109)
        self.assertEqual(verdict(before, kind='initial'), 'true')
        self.assertEqual(verdict(after, before, 'handoff'), 'true')
        self.assertEqual(verdict(after, before), 'true')

    def test_measured_saved_reopen_metadata_is_allowed_for_only_copy_task(self):
        before = self.load('translate-before-history-delete', 2108)
        after = self.load('translate-after-saved-open', 2108)
        after['clipboard'] = clipboard(TARGET['output'])
        self.assertNotEqual(before['tables']['history'], after['tables']['history'])
        self.assertEqual(verdict(after, before), 'true')
        before = self.load('translate-before-history-delete', 2109)
        after = self.load('translate-after-saved-open', 2109)
        self.assertEqual(verdict(after, before, 'checkpoint'), 'false')


if __name__ == '__main__':
    unittest.main()
