"""New task preparation creates data, never the clipboard/history goal itself."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.schemas.translate import TARGET, CLIPBOARD_PLACEHOLDER
from scripts.translate.prepare import TranslatePreparer
from scripts.translate.fixture import FixtureError, validate_ownership, manifest_for
from tests.apps.translate.test_resumebench_translate_round2_evidence import round2_initial


def unprepared(task_id):
    snapshot = round2_initial(task_id)
    for name in ('saved', 'history'):
        snapshot['tables'][name] = snapshot['tables'][name][:1]
    return snapshot


class Round2PrepareTests(unittest.TestCase):
    def worker(self, task_id, directory, *, entry=False):
        device = Mock(serial='emulator-5558')
        report = {}
        worker = TranslatePreparer(device, task_id, directory, report)
        before, initial = unprepared(task_id), round2_initial(task_id)
        worker.snapshot = Mock(side_effect=[before, initial, initial] if entry else [before, initial])
        for method in ('reset_owned', 'home', 'set_language', 'save_phrase', 'click',
                       'reconnect_saved_entry_session'):
            setattr(worker, method, Mock())
        worker.wait = Mock(return_value={'directory': 'public-ui'})
        worker.open_saved_entry = Mock(return_value={'directory': 'saved-ui'})
        worker.open_history_entry = Mock(return_value={'directory': 'history-ui'})
        return worker, report

    def test_copy_prepares_saved_data_but_only_writes_synthetic_placeholder(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch('resumebench.evaluation.clipboard.ensure_clipboard_helper', return_value={}) as ensure, \
             patch('resumebench.evaluation.clipboard.set_fixture_clipboard') as setter:
            worker, report = self.worker(2108, directory)
            worker.run('baseline', manifest_path=Path(directory)/'manifest.json', seed_owned_phrases=True)
            self.assertEqual(worker.save_phrase.call_args.args, (TARGET,))
            self.assertEqual(worker.save_phrase.call_count, 1)
            ensure.assert_called_once()
            self.assertEqual(setter.call_args.args[2], CLIPBOARD_PLACEHOLDER)
            setter.assert_called_once()
            worker.click.assert_not_called()
            worker.open_saved_entry.assert_not_called()
            self.assertEqual(report['persisted_check']['status'], 'true')

    def test_copy_replay_opens_target_but_never_copies_it(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch('resumebench.evaluation.clipboard.ensure_clipboard_helper', return_value={}), \
             patch('resumebench.evaluation.clipboard.set_fixture_clipboard'):
            worker, report = self.worker(2108, directory, entry=True)
            worker.run('entry', manifest_path=Path(directory)/'manifest.json', seed_owned_phrases=True)
            self.assertEqual(worker.click.call_count, 1)
            self.assertEqual(worker.click.call_args.args[0]['text'], TARGET['input'])
            self.assertEqual(report['persisted_check']['status'], 'true')

    def test_delete_history_prepares_target_then_only_opens_history_for_replay(self):
        for entry in (False, True):
            with tempfile.TemporaryDirectory() as directory, \
                 patch('resumebench.evaluation.clipboard.ensure_clipboard_helper') as ensure, \
                 patch('resumebench.evaluation.clipboard.set_fixture_clipboard') as setter:
                worker, report = self.worker(2109, directory, entry=entry)
                worker.run('entry' if entry else 'baseline', manifest_path=Path(directory)/'manifest.json',
                           seed_owned_phrases=True)
                self.assertEqual(worker.save_phrase.call_args.args, (TARGET,))
                self.assertEqual(worker.open_history_entry.call_count, int(entry))
                ensure.assert_not_called(); setter.assert_not_called()
                self.assertEqual(report['persisted_check']['status'], 'true')

    def test_manifest_reuse_refuses_other_history_damage(self):
        original, baseline = unprepared(2109), round2_initial(2109)
        manifest = manifest_for(2109, 'emulator-5558', original, baseline)
        valid = deepcopy(baseline)
        validate_ownership(valid, 2109, 'emulator-5558', manifest)
        valid['tables']['history'][0]['created'] += 1
        with self.assertRaisesRegex(FixtureError, 'unowned_history'):
            validate_ownership(valid, 2109, 'emulator-5558', manifest)


if __name__ == '__main__':
    unittest.main()
