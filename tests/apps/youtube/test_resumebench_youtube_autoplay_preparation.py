"""Public autoplay writes must survive a cold launch before fixture handoff."""
from contextlib import ExitStack
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts.youtube import prepare, templates_config
from tests.apps.youtube.test_resumebench_youtube_templates import page


class Clock:
    def __init__(self):
        self.now = 0

    def sleep(self, seconds):
        self.now += seconds


class PublicAutoplay(prepare.YoutubePreparer):
    def __init__(self, task, initial, directory, clock, *, write_works=True,
                 persists=True, timeout=360):
        super().__init__(SimpleNamespace(serial='offline'), task, directory, {},
                         checker=object(), timeout=timeout)
        self.clock = clock
        self.actual = self.persisted = initial
        self.write_works, self.persists = write_works, persists
        self.toggles, self.homes, self.read_times = [], 0, []
        self.read_override = None

    def current(self):
        result = page('autoplay-on' if self.actual else 'autoplay-off')
        if self.read_override:
            result = self.read_override(result)
        return result

    def capture(self, label):
        self.clock.now += .05
        self.read_times.append(self.clock.now)
        result = self.current()
        result['directory'] = str(self.directory / f'capture-{len(self.read_times)}')
        self.report['captures'].append(result['directory'])
        return result

    def home(self):
        self.homes += 1
        self.actual = self.persisted
        return {'home': True}

    def click(self, target, *, before=None, after=None):
        if target == templates_config.TITLE_SELECTOR('Autoplay next video'):
            if self.write_works:
                self.actual = not self.actual
                if self.persists:
                    self.persisted = self.actual
            self.toggles.append(self.actual)
        return self.current()

    def finish(self, current, state):
        return current


class AutoplayPreparationTests(unittest.TestCase):
    def context(self, task=2061, initial=True, **kwargs):
        clock = Clock()
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch.object(prepare.time, 'monotonic', side_effect=lambda: clock.now))
        stack.enter_context(patch.object(prepare.time, 'sleep', side_effect=clock.sleep))
        folder = stack.enter_context(tempfile.TemporaryDirectory())
        return PublicAutoplay(task, initial, Path(folder), clock, **kwargs)

    def test_matching_on_value_is_deliberately_rewritten_then_proven_after_cold_launch(self):
        worker = self.context()
        self.assertEqual(worker.run_template('baseline'), {'home': True})
        self.assertEqual(worker.toggles, [False, True])
        self.assertEqual(worker.homes, 3)
        proof = worker.report['autoplay_persistence']
        self.assertTrue(proof['verified'])
        self.assertNotEqual(proof['written_evidence'], proof['cold_restart_evidence'])
        self.assertEqual(worker.report['autoplay_initial_evidence'], proof['cold_restart_evidence'])
        self.assertEqual(worker.report['autoplay_enabled_evidence'], proof['cold_restart_evidence'])
        self.assertTrue(worker.actual)

    def test_inverse_instance_writes_off_and_leaves_verified_off_entry(self):
        worker = self.context(task=2069, initial=True)
        current = worker.run_template('entry')
        self.assertEqual(worker.toggles, [False])
        self.assertEqual(worker.homes, 2)
        self.assertFalse(worker.actual)
        self.assertEqual(worker.checker.check('autoplay_off', current)['status'], 'true')
        self.assertEqual(worker.report['autoplay_initial_check'], 'youtube_2069_autoplay_off')
        self.assertNotIn('autoplay_enabled_evidence', worker.report)

    def test_unsuccessful_public_write_is_not_accepted_or_retried(self):
        worker = self.context(initial=False, write_works=False)
        with self.assertRaisesRegex(prepare.PreparationError, 'initial_value_not_proven: write'):
            worker.run_template('baseline')
        self.assertEqual(len(worker.toggles), 1)
        self.assertEqual(worker.homes, 1)
        self.assertNotIn('autoplay_initial_evidence', worker.report)

    def test_value_lost_on_cold_launch_rejects_fixture_without_publishing_initial_proof(self):
        worker = self.context(initial=False, persists=False)
        with self.assertRaisesRegex(prepare.PreparationError, 'initial_value_not_proven: cold_restart'):
            worker.run_template('baseline')
        self.assertEqual(worker.toggles, [True])
        self.assertEqual(worker.homes, 2)
        self.assertFalse(worker.actual)
        self.assertNotIn('autoplay_initial_evidence', worker.report)

    def test_fast_frames_and_a_changed_value_restart_the_one_second_stability_interval(self):
        worker = self.context()
        values = iter([True, False, True])
        def changing(current):
            worker.actual = next(values, worker.actual)
            return page('autoplay-on' if worker.actual else 'autoplay-off')
        worker.read_override = changing
        phase, _ = worker.wait_stable_autoplay()
        self.assertEqual(phase, 'autoplay_on')
        self.assertGreaterEqual(len(worker.read_times), 6)
        self.assertGreaterEqual(worker.read_times[-1] - worker.read_times[2], 1)
        self.assertEqual(worker.toggles, [])

    def test_unknown_wrong_row_or_duplicate_switch_never_passes_stability(self):
        worker = self.context(timeout=2)
        def wrong_title(current):
            current['xml'] = current['xml'].replace('Autoplay next video', 'Another preference')
            return current
        worker.read_override = wrong_title
        with self.assertRaises(prepare.PreparationError):
            worker.wait_stable_autoplay()
        self.assertEqual(worker.toggles, [])
        # A second switch in the target row violates the existing exact-row rule.
        worker.deadline = worker.clock.now + 2
        def duplicate(current):
            root = ET.fromstring(current['xml'])
            for node in root.iter('node'):
                if (node.get('class') == 'android.widget.LinearLayout'
                        and node.get('clickable') == 'true'
                        and any(c.get('text') == 'Autoplay next video' for c in node.iter('node'))):
                    switch = next(c for c in node.iter('node') if c.get('resource-id') == 'android:id/switch_widget')
                    node.append(deepcopy(switch))
                    break
            current['xml'] = ET.tostring(root, encoding='unicode')
            return current
        worker.read_override = duplicate
        with self.assertRaises(prepare.PreparationError):
            worker.wait_stable_autoplay()
        self.assertEqual(worker.toggles, [])

    def test_original_deadline_and_local_fifteen_second_limit_are_respected(self):
        worker = self.context(timeout=.8)
        with self.assertRaisesRegex(prepare.PreparationError, 'unstable_row'):
            worker.wait_stable_autoplay()
        self.assertLessEqual(worker.clock.now, .8)
        worker.deadline = worker.clock.now + 100
        worker.read_override = lambda current: {**current, 'activity': ['wrong/package']}
        started = worker.clock.now
        with self.assertRaises(prepare.PreparationError):
            worker.wait_stable_autoplay()
        self.assertLessEqual(worker.clock.now - started, 15.05)
        self.assertEqual(worker.toggles, [])


if __name__ == '__main__':
    unittest.main()
