"""A baseline with Saved protection but absent History can be prepared safely."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.schemas.translate import PROTECTED, TARGET
from tests.apps.translate.test_resumebench_translate_round2_prepare import unprepared
from tests.apps.translate.test_resumebench_translate_round2_evidence import round2_initial
from tests.apps.translate.test_resumebench_translate_evidence import initial, row
from scripts.translate import fixture, prepare


def missing(task_id=2109):
    before = unprepared(task_id)
    before['tables']['history'] = []
    return before


def rebuilt(before):
    after = deepcopy(before)
    after['tables']['history'] = [row(PROTECTED, '*protection-rebuilt')]
    return after


class ProtectedHistoryPreparationTests(unittest.TestCase):
    def test_exact_missing_history_creation_preserves_saved(self):
        before = missing(); after = rebuilt(before)
        fixture.validate_protected_history_rebuild(before, after)
        self.assertEqual(before['tables']['saved'], after['tables']['saved'])

    def test_legacy_task_not_granted_rebuild(self):
        before = initial(); before['tables']['history'] = []
        after = rebuilt(before)
        with self.assertRaises(fixture.FixtureError): fixture.validate_protected_history_rebuild(before, after)

    def test_saved_recreation_or_other_history_damage_is_rejected(self):
        before = missing()
        other = {'sl': 'en', 'tl': 'es', 'input': 'Good morning.', 'output': 'Buenos días.'}
        before['tables']['history'] = [row(other, '*another')]
        after = rebuilt(before)
        after['tables']['history'].insert(0, deepcopy(before['tables']['history'][0]))
        fixture.validate_protected_history_rebuild(before, after)
        for change in ('saved_id', 'other_history_id', 'other_history_delete', 'environment', 'cloud'):
            changed = deepcopy(after)
            if change == 'saved_id': changed['tables']['saved'][0]['id'] += '-new'
            elif change == 'other_history_id': changed['tables']['history'][0]['id'] += '-new'
            elif change == 'other_history_delete': changed['tables']['history'].pop(0)
            elif change == 'environment': changed['environment']['wifi_on'] = 1
            else: changed['tables']['cloud'] = [row(other, '*cloud')]
            with self.assertRaises(ValueError, msg=change): fixture.validate_protected_history_rebuild(before, changed)

    def test_already_present_or_wrong_history_payload_rejected(self):
        before = missing(); after = rebuilt(before)
        with self.assertRaises(fixture.FixtureError): fixture.validate_protected_history_rebuild(after, after)
        after['tables']['history'][0]['translation'] = 'Wrong'
        with self.assertRaises(fixture.FixtureError): fixture.validate_protected_history_rebuild(before, after)

    def worker(self, task_id, directory, before, baseline):
        report = {}
        worker = prepare.TranslatePreparer(Mock(serial='emulator-5558'), task_id, directory, report)
        worker.snapshot = Mock(side_effect=[before, baseline])
        for name in ('reset_owned','home','set_language','save_phrase','rebuild_missing_protected_history'):
            setattr(worker, name, Mock())
        worker.wait = Mock(return_value={'directory':'ui-home'})
        return worker, report

    def test_new_task_missing_history_uses_saved_before_creating_target(self):
        for task_id in (2108,2109):
            with tempfile.TemporaryDirectory() as directory, \
                 patch('resumebench.evaluation.clipboard.ensure_clipboard_helper',return_value={}), \
                 patch('resumebench.evaluation.clipboard.set_fixture_clipboard'):
                worker, report = self.worker(task_id,directory,missing(task_id),round2_initial(task_id))
                ordered = Mock(); ordered.attach_mock(worker.rebuild_missing_protected_history,'rebuild')
                ordered.attach_mock(worker.save_phrase,'save')
                worker.run('baseline',manifest_path=Path(directory)/'manifest.json',seed_owned_phrases=True)
                worker.rebuild_missing_protected_history.assert_called_once_with()
                self.assertEqual(worker.save_phrase.call_args.args,(TARGET,))
                self.assertEqual([call[0] for call in ordered.mock_calls],['rebuild','save'])
                self.assertEqual(report['persisted_check']['status'],'true')

    def test_existing_history_avoids_unnecessary_rebuild(self):
        with tempfile.TemporaryDirectory() as directory:
            worker,_ = self.worker(2109,directory,unprepared(2109),round2_initial(2109))
            worker.run('baseline',manifest_path=Path(directory)/'manifest.json',seed_owned_phrases=True)
            worker.rebuild_missing_protected_history.assert_not_called()

    def test_old_save_missing_protected_history_stays_unchanged(self):
        before=initial(); before['tables']['history']=[]
        with tempfile.TemporaryDirectory() as directory:
            worker,_ = self.worker(2100,directory,before,before)
            worker.run('baseline',manifest_path=Path(directory)/'manifest.json',seed_owned_phrases=True)
            worker.rebuild_missing_protected_history.assert_not_called()
            worker.save_phrase.assert_not_called()

    def test_rebuild_uses_existing_saved_object_then_returns_en_es(self):
        with tempfile.TemporaryDirectory() as directory:
            worker=prepare.TranslatePreparer(Mock(serial='emulator-5558'),2109,directory,{})
            before=missing();after=rebuilt(before)
            worker.snapshot=Mock(side_effect=[before,after])
            for name in ('reconnect_saved_entry_session','open_saved_entry','click','wait','home','set_language'):
                setattr(worker,name,Mock())
            worker.rebuild_missing_protected_history()
            worker.reconnect_saved_entry_session.assert_called_once_with(boundary_name='history_seed_session_boundary')
            worker.open_saved_entry.assert_called_once_with(protected_only=True)
            self.assertEqual(worker.click.call_args.args[0]['text'],PROTECTED['input'])
            self.assertEqual(worker.set_language.call_args_list[-1].args,('target','Spanish'))


if __name__=='__main__': unittest.main()
