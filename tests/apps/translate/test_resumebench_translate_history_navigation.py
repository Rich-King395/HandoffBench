"""Real 2109 preparation captures guard transient Toasts and bounded navigation."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.devices.appium import normalize_source
from resumebench.schemas.translate import PACKAGE, TARGET
from scripts.translate.configuration import history_text
from scripts.translate.fixture import FixtureError
from scripts.translate.prepare import TranslatePreparer

FIXTURES = Path(__file__).parent / 'fixtures'
ACTIVITY = [PACKAGE+'/'+PACKAGE+'.TranslateActivity']


def state(name):
    return {'xml': normalize_source((FIXTURES/name).read_text()), 'activity': ACTIVITY}


class HistoryNavigationTests(unittest.TestCase):
    def setUp(self):
        self.home_toast = state('round2-history-home-toast.xml')
        self.editor_toast = state('round2-history-editor-toast.xml')
        self.home = state('round2-home-after-lost-navigation.xml')
        self.editor = state('round2-history-editor-ready.xml')
        self.history = state('translate-history-two.xml')

    def run_navigation(self, states, *, protected_only=False, failure=False, task_id=2109):
        clock = [0.0]; captures = []; actions = []; report = {}
        with tempfile.TemporaryDirectory() as directory, \
             patch('scripts.translate.prepare.time.monotonic', side_effect=lambda: clock[0]), \
             patch('scripts.translate.prepare.time.sleep', side_effect=lambda seconds: clock.__setitem__(0,clock[0]+seconds)):
            worker = TranslatePreparer(Mock(), task_id, directory, report)
            worker.home = Mock()
            def capture(label):
                clock[0] += .6
                value = deepcopy(states[min(len(captures), len(states)-1)])
                captures.append(value)
                return value
            worker.capture = capture
            worker.click = lambda values: actions.append((clock[0], deepcopy(values)))
            if failure:
                with self.assertRaises(FixtureError): worker.open_history_entry(protected_only=protected_only)
                result = None
            else:
                result = worker.open_history_entry(protected_only=protected_only)
        return result, actions, captures, report

    def test_real_toasts_delay_home_and_editor_clicks_until_stable(self):
        sequence = ([self.home_toast]*3 + [self.home]*3
                    + [self.editor_toast]*3 + [self.editor]*3 + [self.history])
        result, actions, captures, report = self.run_navigation(sequence)
        self.assertEqual(result, self.history)
        self.assertEqual(len(actions), 2)
        self.assertEqual(report['history_navigation']['editor_attempts'], 1)
        self.assertEqual(report['history_navigation']['history_attempts'], 1)
        self.assertTrue(report['history_navigation']['toast_observed'])
        self.assertGreater(actions[1][0]-actions[0][0], 2)

    def test_lost_history_navigation_retries_once_on_same_empty_editor(self):
        result, actions, _, report = self.run_navigation([self.home]*3 + [self.editor]*6 + [self.history])
        self.assertEqual(result, self.history)
        self.assertEqual(len(actions), 3)
        self.assertEqual(report['history_navigation']['history_attempts'], 2)
        self.assertGreaterEqual(actions[-1][0]-actions[-2][0], 2)

    def test_persistent_toast_causes_no_navigation(self):
        _, actions, _, _ = self.run_navigation([self.home_toast], failure=True)
        self.assertEqual(actions, [])

    def test_second_lost_click_fails_without_further_attempts(self):
        _, actions, _, report = self.run_navigation([self.home]*3 + [self.editor]*3, failure=True)
        self.assertEqual(len(actions), 3)
        self.assertEqual(report['history_navigation']['history_attempts'], 2)

    def test_partial_history_overlay_never_gets_another_click(self):
        partial = deepcopy(self.editor)
        root = ET.fromstring(partial['xml'])
        ET.SubElement(root, 'node', {'package': PACKAGE, 'class': 'android.widget.TextView', 'text': 'History'})
        partial['xml'] = ET.tostring(root, encoding='unicode')
        _, actions, _, report = self.run_navigation([self.home]*3 + [self.editor]*3 + [partial], failure=True)
        self.assertEqual(len(actions), 2)
        self.assertEqual(report['history_navigation']['history_attempts'], 1)

    def test_wrong_activity_and_nonempty_editor_cannot_be_navigation_source(self):
        for bad in (deepcopy(self.editor), state('round2-target-detail.xml')):
            if bad['xml'] == self.editor['xml']: bad['activity'] = [PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity']
            with self.subTest(activity=bad['activity']):
                _, actions, _, _ = self.run_navigation([bad], failure=True)
                self.assertEqual(actions, [])

    def test_probe_protected_only_history_requires_target_absent(self):
        remaining = deepcopy(self.history)
        root = ET.fromstring(remaining['xml'])
        for parent in root.iter():
            for child in list(parent):
                if all(child.get(k)==v for k,v in history_text(TARGET).items()) or all(
                    child.get(k)==v for k,v in history_text(TARGET,True).items()): parent.remove(child)
        remaining['xml'] = ET.tostring(root, encoding='unicode')
        result, actions, _, _ = self.run_navigation([remaining], protected_only=True)
        self.assertEqual(result, remaining); self.assertEqual(actions, [])
        _, actions, _, _ = self.run_navigation([self.history], protected_only=True, failure=True)
        self.assertEqual(actions, [])

    def test_legacy_tasks_cannot_enter_new_history_helper(self):
        for task_id in (2100, 2101, 2108):
            _, actions, _, report = self.run_navigation([self.home], task_id=task_id, failure=True)
            self.assertEqual(actions, [])
            self.assertNotIn('history_navigation', report)


if __name__ == '__main__': unittest.main()
