"""Normal preparation must not complete the target save before the Agent runs."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
from copy import deepcopy
import xml.etree.ElementTree as ET

from resumebench.devices.appium import normalize_source
from resumebench.schemas.translate import PACKAGE, PROTECTED
from scripts.translate.fixture import FixtureError

from scripts.translate.prepare import TranslatePreparer
from tests.apps.translate.test_resumebench_translate_evidence import initial, saved, removed


class TranslatePreparationTests(unittest.TestCase):
    def worker(self, task_id, directory, snapshots):
        device = Mock(serial='emulator-5558')
        report = {}
        worker = TranslatePreparer(device, task_id, directory, report)
        worker.snapshot = Mock(side_effect=snapshots)
        worker.reset_owned = Mock()
        worker.home = Mock()
        worker.set_language = Mock()
        worker.save_phrase = Mock(return_value={'directory': 'ui-detail'})
        worker.wait = Mock(return_value={'directory': 'ui-home'})
        return worker, report

    def test_normal_save_preparation_never_translates_or_saves_target(self):
        before = initial()
        with tempfile.TemporaryDirectory() as directory:
            worker, report = self.worker(2100, directory, [before, before])
            manifest = Path(directory)/'ownership.json'
            worker.run('baseline', manifest_path=manifest, seed_owned_phrases=True)
            worker.save_phrase.assert_not_called()
            self.assertTrue(manifest.is_file())
            self.assertEqual(report['effective_state'], 'baseline')
            self.assertEqual(report['persisted_check']['status'], 'true')

    def test_save_replay_generates_target_only_after_verified_normal_initial(self):
        before = initial()
        with tempfile.TemporaryDirectory() as directory:
            worker, report = self.worker(2100, directory, [before, before, saved(before)])
            worker.run('entry', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
            self.assertEqual(worker.save_phrase.call_count, 1)
            self.assertEqual(worker.save_phrase.call_args[0][0]['input'], 'The train leaves at noon.')
            self.assertEqual(report['effective_state'], 'entry')
            self.assertEqual(report['persisted_check']['status'], 'true')

    def test_remove_initial_creates_target_via_gui(self):
        after = initial(2101)
        before = removed(after)
        before['tables']['history'] = before['tables']['history'][:1]
        with tempfile.TemporaryDirectory() as directory:
            worker, report = self.worker(2101, directory, [before, after])
            worker.run('baseline', manifest_path=Path(directory)/'ownership.json', seed_owned_phrases=True)
            self.assertEqual(worker.save_phrase.call_count, 1)
            self.assertEqual(report['effective_state'], 'baseline')
            self.assertEqual(report['persisted_check']['status'], 'true')


class SavedNavigationReadinessTests(unittest.TestCase):
    """Replay the actual failed 2101 homepage and calibrated Saved inventory."""
    fixtures = Path(__file__).parent/'fixtures'
    home_activity = [PACKAGE+'/'+PACKAGE+'.TranslateActivity']
    saved_activity = [PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity']

    def state(self, filename, *, saved=False):
        return {'xml': normalize_source((self.fixtures/filename).read_text()),
                'activity': self.saved_activity if saved else self.home_activity}

    def execute_navigation(self, observation, *, expected_error=False):
        report = {}
        worker = TranslatePreparer(Mock(serial='emulator-5558'), 2101, Path('/unused'), report)
        worker.deadline = 25
        clock = [0.0]
        clicks = []
        def capture(label):
            clock[0] += .25
            return observation(len(clicks), clock[0])
        def dispatch(action, *, deadline):
            self.assertEqual(deadline, 25)
            clicks.append((clock[0], action))
            return {'element_id': 'saved-button-remote-id'}
        worker.capture = capture
        worker.device.execute_control.side_effect = dispatch
        with patch('scripts.translate.prepare.time.monotonic', side_effect=lambda: clock[0]), \
             patch('scripts.translate.prepare.time.sleep', side_effect=lambda seconds: clock.__setitem__(0, clock[0]+seconds)):
            if expected_error:
                with self.assertRaisesRegex(FixtureError, 'translate_ui_timeout:two_saved_entry'):
                    worker.open_saved_entry()
                result = None
            else:
                result = worker.open_saved_entry()
        self.assertLessEqual(clock[0], 25.5)
        for _, action in clicks:
            self.assertEqual(action['op'], 'click')
            self.assertEqual(action['target']['by'], 'xpath')
            self.assertIn("@resource-id='"+PACKAGE+":id/phrasebook_button'", action['target']['value'])
            self.assertIn("@content-desc='Saved'", action['target']['value'])
            self.assertEqual(set(action), {'op', 'target'})
        self.assertEqual(len(report['operations']), len(clicks))
        for operation in report['operations']:
            self.assertNotIn('gesture', operation)
            self.assertNotIn('element_id', operation)
        return result, report, clicks

    def test_actual_error_toast_disappears_before_first_navigation(self):
        toast = self.state('saved-navigation-home-toast.xml')
        home = self.state('saved-navigation-home-ready.xml')
        saved = self.state('two-saved.xml', saved=True)
        result, report, clicks = self.execute_navigation(
            lambda count, now: saved if count else toast if now < 2 else home)
        self.assertEqual(result, saved)
        self.assertEqual(len(clicks), 1)
        self.assertGreaterEqual(clicks[0][0], 3)
        self.assertTrue(report['saved_navigation']['gms_toast_observed'])

    def test_one_lost_navigation_can_retry_only_after_stable_home(self):
        home = self.state('saved-navigation-home-ready.xml')
        saved = self.state('two-saved.xml', saved=True)
        result, _, clicks = self.execute_navigation(lambda count, now: saved if count == 2 else home)
        self.assertEqual(result, saved)
        self.assertEqual(len(clicks), 2)
        self.assertGreaterEqual(clicks[1][0]-clicks[0][0], 2)

    def test_v4_home_relocates_saved_then_requires_complete_inventory(self):
        home = self.state('saved-navigation-v4-home-ready.xml')
        saved = self.state('two-saved.xml', saved=True)
        result, _, clicks = self.execute_navigation(lambda count, now: saved if count else home)
        self.assertEqual(result, saved)
        self.assertEqual(len(clicks), 1)

    def test_other_prepare_clicks_keep_native_action(self):
        report = {}
        device = Mock(serial='emulator-5558')
        worker = TranslatePreparer(device, 2101, Path('/unused'), report)
        worker.click({'resource-id': PACKAGE+':id/item_save'})
        action = device.execute_control.call_args.args[0]
        self.assertEqual(action['op'], 'click')
        self.assertNotIn('gesture', report['operations'][0])
        self.assertNotIn('element_id', report['operations'][0])

    def test_already_saved_has_no_navigation_click(self):
        saved = self.state('two-saved.xml', saved=True)
        result, _, clicks = self.execute_navigation(lambda count, now: saved)
        self.assertEqual(result, saved)
        self.assertEqual(clicks, [])

    def test_failed_navigation_never_exceeds_two_total_clicks(self):
        home = self.state('saved-navigation-home-ready.xml')
        _, report, clicks = self.execute_navigation(lambda count, now: home, expected_error=True)
        self.assertEqual(len(clicks), 2)
        self.assertEqual(report['saved_navigation']['attempts'], 2)

    def test_persistent_toast_never_clicked(self):
        toast = self.state('saved-navigation-home-toast.xml')
        _, _, clicks = self.execute_navigation(lambda count, now: toast, expected_error=True)
        self.assertEqual(clicks, [])

    def test_partial_saved_inventory_cannot_pass_or_trigger_home_click(self):
        saved = self.state('two-saved.xml', saved=True)
        tree = ET.fromstring(saved['xml'])
        for node in tree.iter():
            if node.get('resource-id') == 'android:id/text1' and node.get('text') == PROTECTED['input']:
                node.set('text', 'Wrong protected phrase')
        saved['xml'] = ET.tostring(tree, encoding='unicode')
        _, _, clicks = self.execute_navigation(lambda count, now: saved, expected_error=True)
        self.assertEqual(clicks, [])

    def test_home_controls_in_other_activity_do_not_authorize_click(self):
        home = self.state('saved-navigation-home-ready.xml')
        home['activity'] = self.saved_activity
        _, _, clicks = self.execute_navigation(lambda count, now: home, expected_error=True)
        self.assertEqual(clicks, [])


if __name__ == '__main__':
    unittest.main()
