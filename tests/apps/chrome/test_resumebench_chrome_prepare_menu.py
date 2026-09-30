from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts.chrome import prepare

FIXTURES = Path(__file__).parent / 'fixtures'
ACTIVITY = [prepare.PACKAGE + '/com.google.android.apps.chrome.Main']


def recording(name):
    return {'xml': (FIXTURES / ('new-tab-menu-' + name + '.xml')).read_text(),
            'activity': ACTIVITY, 'width': 1080, 'height': 2400}


def altered(state, change):
    state = deepcopy(state)
    root = ET.fromstring(state['xml'])
    change(root)
    state['xml'] = ET.tostring(root, encoding='unicode')
    return state


class FakeDevice:
    def __init__(self, states):
        self.states = iter(states)
        self.last = None
        self.now = 0
        self.deadlines = []

    def capture(self, folder, *, deadline):
        self.deadlines.append(deadline)
        self.last = next(self.states, self.last)
        self.now += 1
        return deepcopy(self.last)

    def execute_control(self, action, *, deadline):
        self.deadlines.append(deadline)

    def sleep(self, seconds):
        self.now += seconds


class ChromeNewTabMenuTests(unittest.TestCase):
    def run_menu(self, states, *, error=None, timeout=30):
        device = FakeDevice(states)
        report = {}
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(prepare.time, 'monotonic', side_effect=lambda: device.now), \
                patch.object(prepare.time, 'sleep', side_effect=device.sleep):
            preparer = prepare.ChromePreparer(device, 2082, folder, report, timeout=timeout)
            if error:
                with self.assertRaisesRegex(prepare.PreparationError, error):
                    preparer.open_new_tab()
            else:
                preparer.open_new_tab()
        self.assertTrue(all(value == timeout for value in device.deadlines))
        return report['operations']

    def menu_clicks(self, actions):
        return [a for a in actions if a['target'].get('value') == prepare.PREFIX+'menu_button']

    def test_real_menu_opens_once_and_clicks_only_exact_new_tab_row(self):
        actions = self.run_menu([recording('closed'), recording('open')])
        self.assertEqual(len(self.menu_clicks(actions)), 1)
        self.assertEqual(len(actions), 2)
        self.assertEqual(actions[-1]['target'], {'by': 'xpath',
            'value': "//*[@resource-id='com.android.chrome:id/app_menu_list']"
                     "//*[@resource-id='com.android.chrome:id/menu_item_text' and @text='New tab']"})

    def test_slow_open_does_not_toggle_the_open_menu(self):
        actions = self.run_menu([recording('closed'), recording('closed'), recording('open')])
        self.assertEqual(len(self.menu_clicks(actions)), 1)
        self.assertEqual(len(actions), 2)

    def test_real_unchanged_closed_menu_allows_only_one_reclick(self):
        actions = self.run_menu([recording('closed'), recording('closed'),
                                 recording('closed'), recording('open')])
        self.assertEqual(len(self.menu_clicks(actions)), 2)
        self.assertEqual(len(actions), 3)
        actions = self.run_menu([recording('closed')], error='menu_not_ready')
        self.assertEqual(len(self.menu_clicks(actions)), 2)
        self.assertEqual(len(actions), 2)

    def test_changed_tab_and_same_package_overlay_refuse_reclick(self):
        closed = recording('closed')
        changed = altered(closed, lambda root: next(n for n in root.iter('node')
            if n.get('resource-id') == prepare.PREFIX+'url_bar').set('text', 'example.org/another'))
        overlay = altered(closed, lambda root: ET.SubElement(next(n for n in root.iter('node')
            if n.get('resource-id') == prepare.PREFIX+'coordinator'), 'node',
            {'package': prepare.PACKAGE, 'class': 'android.widget.FrameLayout',
             'resource-id': prepare.PREFIX+'account_prompt'}))
        for state in (changed, overlay):
            with self.subTest(state=state['xml'][-100:]):
                actions = self.run_menu([closed, state], error='browser_changed|not_ordinary_browser')
                self.assertEqual(len(actions), 1)

    def test_foreign_window_wrong_activity_and_account_window_are_rejected(self):
        closed = recording('closed')
        foreign = altered(closed, lambda root: root[0].set('package', 'com.android.permissioncontroller'))
        activity = {**closed, 'activity': [prepare.PACKAGE+'/AccountActivity']}
        account = altered(closed, lambda root: ET.SubElement(root, 'node',
            {'package': prepare.PACKAGE, 'class': 'android.app.Dialog'}))
        for state in (foreign, activity, account):
            with self.subTest(activity=state['activity']):
                self.assertEqual(self.run_menu([state], error='unexpected_window'), [])
                actions = self.run_menu([closed, state], error='unexpected_window')
                self.assertEqual(len(actions), 1)

    def test_ambiguous_or_missing_new_tab_menu_item_never_reclicks(self):
        opened = recording('open')
        missing = altered(opened, lambda root: next(n for n in root.iter('node')
            if n.get('text') == 'New tab').set('text', 'Other action'))
        def duplicate(root):
            menu = next(n for n in root.iter('node') if n.get('resource-id') == prepare.PREFIX+'app_menu_list')
            item = next(n for n in menu.iter('node') if n.get('text') == 'New tab')
            menu.append(deepcopy(item))
        ambiguous = altered(opened, duplicate)
        for state in (missing, ambiguous):
            actions = self.run_menu([recording('closed'), state], error='unexpected_menu')
            self.assertEqual(len(actions), 1)

    def test_shared_deadline_prevents_reclick_or_late_new_tab_action(self):
        actions = self.run_menu([recording('closed')], timeout=3.1, error='menu_not_ready')
        self.assertEqual(len(actions), 1)
        actions = self.run_menu([recording('closed'), recording('open')],
                                timeout=1.5, error='menu_not_ready')
        self.assertEqual(len(actions), 1)

    def test_non_new_tab_navigation_does_not_enter_menu_helper(self):
        with tempfile.TemporaryDirectory() as folder:
            preparer = prepare.ChromePreparer(None, 2082, folder, {})
            with patch.object(preparer, 'open_new_tab') as new_tab, \
                    patch.object(preparer, 'capture', side_effect=RuntimeError('address entry reached')):
                with self.assertRaisesRegex(RuntimeError, 'address entry reached'):
                    preparer.open_url(preparer.target)
            new_tab.assert_not_called()


if __name__ == '__main__':
    unittest.main()
