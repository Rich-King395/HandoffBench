"""The 2101 replay entry may replace only its automation session, once."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.schemas.translate import PACKAGE
from scripts.translate.fixture import FixtureError
from scripts.translate.prepare import TranslatePreparer
from tests.apps.translate.test_resumebench_translate_evidence import initial, removed, saved


class SavedEntrySessionBoundaryTests(unittest.TestCase):
    def worker(self, *, old_id='old-session', new_id='new-session', pids=(b'42 7\n', b'7 42\n')):
        device = Mock(serial='emulator-5558')
        device._driver = SimpleNamespace(session_id=old_id)
        report = {}
        worker = TranslatePreparer(device, 2101, Path('/unused'), report)
        worker.deadline = 777.25
        order = []
        values = iter(pids)
        def shell(*args, deadline):
            order.append(('pidof', args, deadline))
            return next(values)
        def close(*, deadline):
            order.append(('close', deadline))
            device._driver = None
        def connect(deadline):
            order.append(('connect', deadline))
            device._driver = SimpleNamespace(session_id=new_id)
        device._shell.side_effect = shell
        device.close.side_effect = close
        device._connect.side_effect = connect
        return worker, device, report, order

    def test_exact_session_only_order_same_deadline_same_process_and_shared_receipt(self):
        worker, device, report, order = self.worker()
        worker.reconnect_saved_entry_session()
        self.assertEqual(order, [('pidof', ('pidof', PACKAGE), 777.25), ('close', 777.25),
                                 ('connect', 777.25), ('pidof', ('pidof', PACKAGE), 777.25)])
        device.close.assert_called_once_with(deadline=777.25)
        device._connect.assert_called_once_with(777.25)
        self.assertEqual(device._shell.call_count, 2)
        device.execute_control.assert_not_called()
        receipt = report['saved_session_boundary']
        self.assertEqual(receipt['op'], 'reconnect_automation_session')
        self.assertEqual(receipt['attempts'], 1)
        self.assertEqual(receipt['reconnect_count'], 1)
        self.assertEqual(receipt['old_session_id'], 'old-session')
        self.assertEqual(receipt['new_session_id'], 'new-session')
        self.assertEqual(sorted(receipt['pids_before']), ['42', '7'])
        self.assertEqual(sorted(receipt['pids_after']), ['42', '7'])
        self.assertTrue(receipt['passed'])
        self.assertEqual(len(report['operations']), 1)
        self.assertIs(report['operations'][0], receipt)

    def test_second_boundary_call_is_rejected_before_any_more_device_operation(self):
        worker, device, report, _ = self.worker()
        worker.reconnect_saved_entry_session()
        before = deepcopy(report)
        with self.assertRaises(FixtureError):
            worker.reconnect_saved_entry_session()
        device.close.assert_called_once()
        device._connect.assert_called_once()
        self.assertEqual(device._shell.call_count, 2)
        self.assertEqual(report, before)

    def test_old_session_must_exist_and_have_a_nonempty_string_identity(self):
        for value in (None, '', '   ', 1, True):
            with self.subTest(session_id=value):
                worker, device, _, _ = self.worker(old_id=value)
                with self.assertRaises(FixtureError):
                    worker.reconnect_saved_entry_session()
                device.close.assert_not_called()
                device._connect.assert_not_called()
                device._shell.assert_not_called()
        worker, device, _, _ = self.worker()
        device._driver = None
        with self.assertRaises(FixtureError):
            worker.reconnect_saved_entry_session()
        device.close.assert_not_called()
        device._connect.assert_not_called()
        device._shell.assert_not_called()

    def test_missing_invalid_or_unchanged_new_session_is_never_accepted(self):
        for value in (None, '', '   ', 1, True, 'old-session'):
            with self.subTest(session_id=value):
                worker, device, report, _ = self.worker(new_id=value)
                with self.assertRaises(FixtureError):
                    worker.reconnect_saved_entry_session()
                device.close.assert_called_once()
                device._connect.assert_called_once()
                self.assertFalse(report['saved_session_boundary']['passed'])
                device.execute_control.assert_not_called()
                with self.assertRaises(FixtureError):
                    worker.reconnect_saved_entry_session()
                device._connect.assert_called_once()

    def test_no_running_app_or_malformed_pid_before_reconnect_never_closes_session(self):
        for value in (b'', b'  \n', b'42 invalid\n', b'-42\n'):
            with self.subTest(pids=value):
                worker, device, _, _ = self.worker(pids=(value, b'42\n'))
                with self.assertRaises(FixtureError):
                    worker.reconnect_saved_entry_session()
                device._shell.assert_called_once_with('pidof', PACKAGE, deadline=777.25)
                device.close.assert_not_called()
                device._connect.assert_not_called()
                device.execute_control.assert_not_called()

    def test_changed_missing_or_malformed_pid_after_reconnect_is_not_success(self):
        for value in (b'', b'  \n', b'43\n', b'42 43\n', b'42 invalid\n', b'-42\n'):
            with self.subTest(pids=value):
                worker, device, report, _ = self.worker(pids=(b'42\n', value))
                with self.assertRaises(FixtureError):
                    worker.reconnect_saved_entry_session()
                self.assertFalse(report['saved_session_boundary']['passed'])
                device.close.assert_called_once()
                device._connect.assert_called_once()
                self.assertEqual(device._shell.call_count, 2)
                device.execute_control.assert_not_called()

    def test_close_failure_has_no_connect_retry_or_app_action(self):
        worker, device, report, _ = self.worker()
        device.close.side_effect = RuntimeError('close failed')
        with self.assertRaises(Exception):
            worker.reconnect_saved_entry_session()
        device.close.assert_called_once_with(deadline=777.25)
        device._connect.assert_not_called()
        device._shell.assert_called_once()
        device.execute_control.assert_not_called()
        self.assertFalse(report['saved_session_boundary']['passed'])
        self.assertEqual(report['saved_session_boundary']['reconnect_count'], 0)
        with self.assertRaises(FixtureError):
            worker.reconnect_saved_entry_session()
        device.close.assert_called_once()

    def test_connect_failure_is_never_retried_and_keeps_failed_receipt(self):
        worker, device, report, _ = self.worker()
        device._connect.side_effect = RuntimeError('connect failed')
        with self.assertRaises(Exception):
            worker.reconnect_saved_entry_session()
        device.close.assert_called_once_with(deadline=777.25)
        device._connect.assert_called_once_with(777.25)
        device._shell.assert_called_once()
        device.execute_control.assert_not_called()
        self.assertFalse(report['saved_session_boundary']['passed'])
        with self.assertRaises(FixtureError):
            worker.reconnect_saved_entry_session()
        device._connect.assert_called_once()


class SessionBoundaryPreparationPlacementTests(unittest.TestCase):
    def worker(self, task_id, directory, snapshots):
        worker = TranslatePreparer(Mock(serial='emulator-5558'), task_id, directory, {})
        worker.snapshot = Mock(side_effect=snapshots)
        worker.reset_owned = Mock()
        worker.home = Mock()
        worker.set_language = Mock()
        worker.save_phrase = Mock(return_value={'directory': 'detail'})
        worker.wait = Mock(return_value={'directory': 'home'})
        worker.reconnect_saved_entry_session = Mock()
        worker.open_saved_entry = Mock(return_value={'directory': 'saved'})
        return worker

    def test_both_normal_baselines_never_replace_the_automation_session(self):
        for task_id in (2100, 2101):
            with self.subTest(task_id=task_id), tempfile.TemporaryDirectory() as directory:
                after = initial(task_id)
                before = after if task_id==2100 else removed(after)
                worker = self.worker(task_id, directory, [before, after])
                worker.run('baseline', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
                worker.reconnect_saved_entry_session.assert_not_called()
                worker.open_saved_entry.assert_not_called()

    def test_2100_replay_does_not_use_the_2101_session_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            before = initial(2100)
            worker = self.worker(2100, directory, [before, before, saved(before)])
            worker.run('entry', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
            worker.reconnect_saved_entry_session.assert_not_called()
            worker.open_saved_entry.assert_not_called()

    def test_2101_entry_and_checkpoint_reconnect_only_after_verified_initial_is_saved(self):
        from scripts.translate import prepare
        real_evaluate = prepare.evaluate_translate
        for state in ('entry', 'checkpoint'):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as directory:
                after = initial(2101); before = removed(after)
                worker = self.worker(2101, directory, [before, after, after])
                manifest = Path(directory)/'ownership.json'
                order = []
                def evaluate(rule, data):
                    verdict = real_evaluate(rule, data)
                    order.append('verified_'+rule['kind']+'_'+verdict['status'])
                    return verdict
                def boundary():
                    self.assertTrue(manifest.is_file())
                    snapshot_file = Path(directory)/'initial-snapshot.json'
                    self.assertTrue(snapshot_file.is_file())
                    self.assertEqual(json.loads(snapshot_file.read_text()), after)
                    self.assertEqual(order, ['verified_initial_true'])
                    order.append('boundary')
                worker.reconnect_saved_entry_session.side_effect = boundary
                worker.open_saved_entry.side_effect = lambda: order.append('open_saved') or {'directory': 'saved'}
                with patch('scripts.translate.prepare.evaluate_translate', side_effect=evaluate):
                    worker.run(state, manifest_path=manifest, seed_owned_phrases=True)
                self.assertEqual(order, ['verified_initial_true','boundary','open_saved','verified_checkpoint_true'])
                worker.reconnect_saved_entry_session.assert_called_once_with()
                worker.open_saved_entry.assert_called_once_with()

    def test_failed_private_initial_verdict_never_reconnects_or_navigates(self):
        for verdict in ('false', 'error'):
            with self.subTest(verdict=verdict), tempfile.TemporaryDirectory() as directory:
                after = initial(2101); before = removed(after)
                worker = self.worker(2101, directory, [before, after])
                manifest = Path(directory)/'ownership.json'
                with patch('scripts.translate.prepare.evaluate_translate', return_value={'status':verdict}), self.assertRaises(FixtureError):
                    worker.run('entry', manifest_path=manifest, seed_owned_phrases=True)
                worker.reconnect_saved_entry_session.assert_not_called()
                worker.open_saved_entry.assert_not_called()
                self.assertFalse(manifest.exists())
                self.assertFalse((Path(directory)/'initial-snapshot.json').exists())

    def test_manifest_or_initial_snapshot_write_failure_never_crosses_boundary(self):
        for fail_at in (1, 2):
            with self.subTest(write_number=fail_at), tempfile.TemporaryDirectory() as directory:
                after = initial(2101); before = removed(after)
                worker = self.worker(2101, directory, [before, after])
                with patch('scripts.translate.prepare.write_json', side_effect=[None]*(fail_at-1)+[OSError('disk failure')]), self.assertRaises(OSError):
                    worker.run('entry', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
                worker.reconnect_saved_entry_session.assert_not_called()
                worker.open_saved_entry.assert_not_called()

    def test_boundary_failure_never_opens_saved_or_reports_prepared_success(self):
        with tempfile.TemporaryDirectory() as directory:
            after = initial(2101); before = removed(after)
            worker = self.worker(2101, directory, [before, after])
            worker.reconnect_saved_entry_session.side_effect = FixtureError('boundary failed')
            with self.assertRaises(FixtureError):
                worker.run('entry', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
            worker.reconnect_saved_entry_session.assert_called_once_with()
            worker.open_saved_entry.assert_not_called()
            self.assertNotIn('persisted_check', worker.report)
            self.assertFalse((Path(directory)/'final-snapshot.json').exists())


if __name__ == '__main__':
    unittest.main()
