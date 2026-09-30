from copy import deepcopy
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts.chrome import prepare

FIXTURES = Path(__file__).parent / 'fixtures'


def recording(name):
    return {'xml': (FIXTURES / (name+'.xml')).read_text(),
            'activity': [prepare.PACKAGE+'/com.google.android.apps.chrome.Main'],
            'width': 1080, 'height': 2400}


def mutate(state, change):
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
        self.events = []

    def capture(self, folder, *, deadline):
        self.deadlines.append(deadline)
        self.last = next(self.states, self.last)
        self.now += 1
        self.events.append('capture')
        return deepcopy(self.last)

    def execute_control(self, action, *, deadline):
        self.deadlines.append(deadline)
        self.events.append(action)
        target = action.get('target', {})
        if target.get('by') == 'xpath':
            # Model the same unique matching requirement as Appium using the
            # declared exact attributes. Owned close explicitly declares [1].
            attrs = dict(re.findall(r"@([\w-]+)='([^']*)'", target['value']))
            nodes = [n for n in ET.fromstring(self.last['xml']).iter('node')
                     if all(n.get(k) == value for k, value in attrs.items())]
            if not nodes or len(nodes) > 1 and not target['value'].endswith('[1]'):
                raise prepare.PreparationError('offline_selector_ambiguous_or_missing')

    def sleep(self, seconds):
        self.now += seconds


class ChromeTabGridTests(unittest.TestCase):
    def run_tabs(self, states, *, error=None, timeout=30):
        device = FakeDevice(states)
        report = {}
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(prepare.time, 'monotonic', side_effect=lambda: device.now), \
                patch.object(prepare.time, 'sleep', side_effect=device.sleep):
            preparer = prepare.ChromePreparer(device, 2082, folder, report, timeout=timeout)
            with patch.object(preparer, 'open_url') as opened:
                if error:
                    with self.assertRaisesRegex(prepare.PreparationError, error):
                        preparer.ensure_owned_tabs()
                else:
                    preparer.ensure_owned_tabs()
                new_urls = [call.args[0]['url'] for call in opened.call_args_list]
        self.assertTrue(all(value == timeout for value in device.deadlines))
        return report['operations'], device.events, new_urls

    def test_real_empty_transition_waits_and_never_creates_duplicate_tab(self):
        ready = recording('two-tabs')
        actions, events, urls = self.run_tabs([
            recording('tab-grid-empty'), ready, ready, recording('target-page')])
        self.assertEqual(urls, [])
        self.assertEqual(len(actions), 2)
        self.assertEqual(events[1:4], ['capture']*3)
        self.assertEqual(actions[-1]['target'], {'by': 'xpath',
            'value': "//*[@package='com.android.chrome' and @resource-id='com.android.chrome:id/tab_title'"
                     " and @content-desc='ResumeBench Travel Checklist, tab']"})

    def test_changing_or_incomplete_inventory_requires_two_new_stable_reads(self):
        ready = recording('two-tabs')
        duplicate = recording('tab-grid-duplicate-travel')
        def remove_title(root):
            for parent in root.iter('node'):
                for child in list(parent):
                    if child.get('resource-id') == prepare.PREFIX+'tab_title':
                        parent.remove(child)
                        return
        incomplete = mutate(ready, remove_title)
        actions, events, urls = self.run_tabs([
            ready, duplicate, incomplete, ready, ready, recording('target-page')])
        self.assertEqual(events[1:6], ['capture']*5)
        self.assertEqual(len(actions), 2)
        self.assertEqual(urls, [])

    def test_real_duplicate_owned_tab_is_closed_once_and_unrelated_tab_preserved(self):
        duplicate = recording('tab-grid-duplicate-travel')
        ready = recording('two-tabs')
        actions, events, urls = self.run_tabs([
            duplicate, duplicate, ready, ready, recording('target-page')])
        self.assertEqual(len(actions), 3)
        self.assertIn("Close ResumeBench Travel Checklist tab", actions[1]['target']['value'])
        self.assertNotIn('about:blank', str(actions))
        self.assertNotIn('Weekend Reading tab', str(actions))
        self.assertEqual(events[4:6], ['capture']*2)
        self.assertEqual(urls, [])

    def test_genuinely_missing_owned_tab_is_created_only_after_stable_grid(self):
        def remove_travel(root):
            grid = next(n for n in root.iter('node') if n.get('resource-id') == prepare.PREFIX+'tab_list_view')
            for child in list(grid):
                if any(n.get('text') == 'ResumeBench Travel Checklist' for n in child.iter('node')):
                    grid.remove(child)
        missing = mutate(recording('two-tabs'), remove_travel)
        ready = recording('two-tabs')
        actions, events, urls = self.run_tabs([
            missing, missing, ready, ready, recording('target-page')])
        self.assertEqual(urls, ['http://127.0.0.1:8765/travel.html'])
        self.assertEqual(sum(a.get('target', {}).get('value') == 'New tab' for a in actions), 1)
        self.assertEqual(events[1:3], ['capture']*2)

    def test_same_description_on_non_tab_node_does_not_make_target_ambiguous(self):
        def alias(root):
            card = next(n for n in root.iter('node') if n.get('resource-id') == prepare.PREFIX+'card_view')
            ET.SubElement(card, 'node', {'package': prepare.PACKAGE,
                'class': 'android.view.View', 'content-desc': 'ResumeBench Travel Checklist, tab'})
        aliased = mutate(recording('two-tabs'), alias)
        actions, _, urls = self.run_tabs([aliased, aliased, recording('target-page')])
        self.assertEqual(len(actions), 2)
        self.assertEqual(urls, [])

    def test_empty_grid_deadline_expires_without_creating_or_closing_tabs(self):
        actions, _, urls = self.run_tabs([recording('tab-grid-empty')],
            timeout=3.5, error='chrome_ui_not_ready:inspect_owned_tabs')
        self.assertEqual(len(actions), 1)
        self.assertEqual(actions[0]['target']['value'], prepare.PREFIX+'tab_switcher_button')
        self.assertEqual(urls, [])

    def test_wrong_activity_foreign_window_and_overlay_never_mutate_tabs(self):
        ready = recording('two-tabs')
        wrong = {**ready, 'activity': [prepare.PACKAGE+'/AccountActivity']}
        foreign = mutate(ready, lambda root: root[0].set('package', 'other.app'))
        overlay = mutate(ready, lambda root: ET.SubElement(root, 'node',
            {'package': prepare.PACKAGE, 'class': 'android.app.Dialog'}))
        for state in (wrong, foreign, overlay):
            actions, _, urls = self.run_tabs([state], error='unexpected_window')
            self.assertEqual(len(actions), 1)
            self.assertEqual(urls, [])


if __name__ == '__main__':
    unittest.main()
