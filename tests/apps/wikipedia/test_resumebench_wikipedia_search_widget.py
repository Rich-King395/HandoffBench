"""Measured first-use Search sheet: bounded public-UI preparation only."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scripts.wikipedia import prepare
from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import connection, seed

FIXTURES = Path(__file__).parent / 'fixtures/search-widget'


def measured(name):
    return {'xml': (FIXTURES / (name + '.xml')).read_text(),
            'activity': [prepare.HOME_ACTIVITY], 'directory': 'measured-' + name}


class WikipediaSearchWidgetTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name)
        self.device = Mock(adb_path='test-adb', serial='test-device')
        self.device._shell.return_value = b''
        self.report = {}
        self.worker = prepare.WikipediaPreparer(self.device, 2052, self.output, self.report)

    def drive(self, choose):
        clock = [0.0]
        self.worker.deadline = 40
        def sleep(duration):
            clock[0] += duration
        def capture(label):
            return measured('home-final') if label == 'home_after_search_warmup' else choose(clock[0])
        with patch.object(prepare.time, 'monotonic', side_effect=lambda: clock[0]), \
             patch.object(prepare.time, 'sleep', side_effect=sleep), \
             patch.object(self.worker, 'capture', side_effect=capture):
            result = self.worker.prepare_search_widget()
        return result, clock[0]

    def close_actions(self):
        return [call.args[0] for call in self.device.execute_control.call_args_list
                if call.args[0].get('target', {}).get('value') == prepare.WIDGET_CLOSE_XPATH]

    def test_real_public_capture_hashes_and_known_sheet_identity(self):
        for entry in json.loads((FIXTURES/'manifest.json').read_text())['files']:
            raw = (FIXTURES/entry['path']).read_bytes()
            self.assertEqual(len(raw), entry['bytes'])
            self.assertEqual(hashlib.sha256(raw).hexdigest(), entry['sha256'])
        self.assertEqual(self.worker.search_warmup_state(ET.fromstring(measured('before')['xml'])), 'widget_prompt')
        for name in ('closed', 'search-again'):
            self.assertEqual(self.worker.search_warmup_state(ET.fromstring(measured(name)['xml'])), 'ready')
        for name in ('home', 'home-final'):
            self.assertTrue(self.worker.is_explore(ET.fromstring(measured(name)['xml'])))

    def test_unknown_duplicate_foreign_or_disabled_prompt_never_dismissed(self):
        for change in ('title', 'body', 'duplicate_title', 'duplicate_sheet', 'duplicate_close',
                       'foreign_sheet', 'foreign_title', 'foreign_close', 'disabled_close', 'disabled_parent'):
            tree = ET.fromstring(measured('before')['xml'])
            sheet = next(n for n in tree.iter() if n.get('resource-id') == prepare.PREFIX+'design_bottom_sheet')
            title = next(n for n in tree.iter() if n.get('text') == prepare.WIDGET_TITLE)
            body = next(n for n in tree.iter() if n.get('text') == prepare.WIDGET_BODY)
            close = next(n for n in sheet.iter() if n.get('content-desc') == 'Close')
            parent = next(n for n in sheet.iter() if close in list(n))
            if change in ('title', 'body'):
                (title if change == 'title' else body).set('text', 'Unrecognized prompt')
            elif change.startswith('duplicate_'):
                target = {'duplicate_title': title, 'duplicate_sheet': sheet, 'duplicate_close': close}[change]
                (parent if change == 'duplicate_close' else tree).append(deepcopy(target))
            elif change.startswith('foreign_'):
                {'foreign_sheet': sheet, 'foreign_title': title, 'foreign_close': close}[change].set('package', 'other.app')
            else:
                (parent if change == 'disabled_parent' else close).set('enabled', 'false')
            with self.subTest(change=change), self.assertRaises(prepare.PreparationError):
                self.worker.search_warmup_state(tree)
        self.device.execute_control.assert_not_called()

    def test_missing_prompt_waits_four_seconds_and_returns_home_without_close(self):
        result, seconds = self.drive(lambda now: measured('search-again'))
        self.assertGreaterEqual(seconds, 4)
        self.assertEqual(result['directory'], 'measured-home-final')
        self.assertEqual(len(self.close_actions()), 0)
        self.assertEqual(len(self.device.execute_control.call_args_list), 2)
        self.assertFalse(self.report['checks'][0]['widget_dismissed'])

    def test_late_prompt_is_closed_once_then_requires_a_new_stable_interval(self):
        # First ordinary Search frame precedes the delayed onboarding sheet.
        # One retained animation frame after Close must not cause a second tap.
        def choose(now):
            return measured('before' if 2 <= now < 2.5 else 'search-again')
        result, seconds = self.drive(choose)
        self.assertGreaterEqual(seconds, 6.5)
        self.assertEqual(result['directory'], 'measured-home-final')
        self.assertEqual(len(self.close_actions()), 1)
        self.assertEqual(len(self.device.execute_control.call_args_list), 3)
        self.assertTrue(self.report['checks'][0]['widget_dismissed'])
        self.assertNotIn('Add', json.dumps(self.report['operations']))

    def test_persistent_or_reappearing_prompt_fails_without_retrying_close(self):
        for reappears in (False, True):
            self.device.reset_mock()
            def choose(now):
                return measured('search-again' if reappears and .25 <= now < .75 else 'before')
            with self.subTest(reappears=reappears), self.assertRaisesRegex(prepare.PreparationError, 'not_closed'):
                self.drive(choose)
            self.assertEqual(len(self.close_actions()), 1)

    def test_unknown_activity_or_unrecognized_sheet_refuses_close(self):
        for activity in ('other.app/Activity', prepare.SEARCH_ACTIVITY):
            state = measured('before'); state['activity'] = [activity]
            with self.subTest(activity=activity), self.assertRaisesRegex(prepare.PreparationError, 'unexpected_activity'):
                self.drive(lambda now: state)
        self.assertEqual(self.close_actions(), [])

    def test_preparation_still_rejects_any_business_inventory_change(self):
        for task in (2026, 2052, 2053):
            for mode in ('baseline', 'entry'):
                with self.subTest(task=task, mode=mode), connection() as db:
                    initial = seed(db, task)[1]
                    changed = deepcopy(initial)
                    changed['tables']['ReadingList'][0]['description'] = 'Unexpected change during warmup'
                    worker = prepare.WikipediaPreparer(self.device, task, self.output, {})
                    with patch.object(prepare, 'prepare_wikipedia_fixture', return_value={'manifest_path': 'owned', 'after': initial}), \
                         patch.object(prepare, 'read_wikipedia_snapshot', return_value=changed), \
                         patch.object(worker, 'open_home'), patch.object(worker, 'prepare_search_widget') as warmup, \
                         patch.object(worker, 'open_explore', return_value={'directory': 'home'}), \
                         patch.object(worker, 'open_article_search', return_value={'directory': 'article'}), \
                         self.assertRaisesRegex(prepare.PreparationError, 'navigation_changed_prepared_business_inventory'):
                        worker.run(mode, manifest_path=self.output/'manifest.json', seed_owned_list=True)
                    warmup.assert_called_once()

    def test_source_save_preparation_normalizes_search_in_both_states(self):
        for mode in ('baseline', 'entry'):
            with self.subTest(mode=mode), connection() as db:
                initial = seed(db, 2026)[1]
                worker = prepare.WikipediaPreparer(self.device, 2026, self.output, {})
                with patch.object(prepare, 'prepare_wikipedia_fixture', return_value={'manifest_path': 'owned', 'after': initial}), \
                     patch.object(prepare, 'read_wikipedia_snapshot', return_value=initial), \
                     patch.object(worker, 'open_home'), patch.object(worker, 'prepare_search_widget') as warmup, \
                     patch.object(worker, 'open_explore', return_value={'directory': 'home'}), \
                     patch.object(worker, 'open_article_search', return_value={'directory': 'article'}):
                    worker.run(mode, manifest_path=self.output/'manifest.json', seed_owned_list=True)
                warmup.assert_called_once()

    def test_non_save_tasks_never_enable_search_warmup(self):
        for task in (2027, 2031, 2032, 2033):
            worker = prepare.WikipediaPreparer(self.device, task, self.output, {})
            with self.subTest(task=task), self.assertRaisesRegex(prepare.PreparationError, 'registered_save_tasks_only'):
                worker.prepare_search_widget()
        self.device.execute_control.assert_not_called()


if __name__ == '__main__':
    unittest.main()
