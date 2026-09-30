"""Initial Clock readiness from retained real empty/loaded frames; no devices."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scripts.clock import prepare_clock_2008 as prep
from tests.paths import PROJECT_ROOT

FIXTURES = PROJECT_ROOT / 'tests/fixtures/clock_initial_list'


def recorded(worker, kind):
    path = FIXTURES / f'worker{worker}-{kind}'
    state = json.loads(path.with_suffix('.json').read_text())
    state['xml'] = path.with_suffix('.xml').read_text()
    return state


def mutate(state, change):
    state = deepcopy(state)
    root = ET.fromstring(state['xml'])
    change(root)
    state['xml'] = ET.tostring(root, encoding='unicode')
    return state


def node(root, name):
    return next(n for n in root.iter() if n.get('resource-id') == prep.PREFIX + name)


class FakeClock:
    def __init__(self):
        self.now = 100.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class ClockInitialListTests(unittest.TestCase):
    def helper(self, directory, states):
        device, report = Mock(), {}
        device.capture.side_effect = states
        helper = prep.ClockDeletePreparer(device, Mock(), Path(directory), report)
        return helper, device, report

    def test_real_empty_frames_are_not_valid_inventories_and_loaded_frames_are_strict(self):
        for worker in (3, 4):
            with self.subTest(worker=worker):
                empty, loaded = recorded(worker, 'empty'), recorded(worker, 'loaded')
                self.assertTrue(prep._empty_initial_alarm_list(empty))
                with self.assertRaises(prep.PreparationError):
                    prep.inspect_alarm_list(empty)
                inventory = prep.inspect_alarm_list(loaded)
                self.assertEqual(set(inventory), set(prep.BASELINE))
                self.assertTrue(all(not item['enabled'] and not item['expanded'] and not item['label']
                                    for item in inventory.values()))
                self.assertFalse(prep._empty_initial_alarm_list(loaded))

    def test_recorded_fixture_hashes_match_provenance(self):
        for item in json.loads((FIXTURES / 'provenance.json').read_text()):
            self.assertEqual(hashlib.sha256((FIXTURES / (item['name'] + '.xml')).read_bytes()).hexdigest(),
                             item['xml_sha256'])

    def test_initial_empty_then_loaded_recaptures_without_actions(self):
        for worker in (3, 4):
            with self.subTest(worker=worker), tempfile.TemporaryDirectory() as directory, patch.object(prep.time, 'sleep'):
                helper, device, report = self.helper(directory, [recorded(worker, 'empty'), recorded(worker, 'loaded')])
                helper.run('clean')
                device.execute_control.assert_not_called()
                self.assertEqual(device.capture.call_count, 2)
                self.assertEqual(report['initial_inventory'], prep.inspect_alarm_list(recorded(worker, 'loaded')))
                self.assertEqual(len(report['inventory_recaptures']), 1)

    def test_activation_is_not_repeated_while_initial_rows_load(self):
        initial = recorded(3, 'empty')
        initial['activity'] = ['other.app/.Home']
        with tempfile.TemporaryDirectory() as directory, patch.object(prep.time, 'sleep'):
            helper, device, report = self.helper(directory, [initial, recorded(3, 'empty'), recorded(3, 'loaded')])
            helper.run('clean')
            self.assertEqual([call.args[0] for call in device.execute_control.call_args_list],
                             [{'op': 'activate_app', 'package': prep.PACKAGE}])
            self.assertEqual(len(report['inventory_recaptures']), 1)

    def test_persistent_empty_stops_after_five_seconds_without_mutations(self):
        clock = FakeClock()
        with tempfile.TemporaryDirectory() as directory, patch.object(prep.time, 'monotonic', clock.monotonic), \
                patch.object(prep.time, 'sleep', clock.sleep):
            helper, device, report = self.helper(directory, None)
            device.capture.return_value = recorded(3, 'empty')
            original_deadline = helper.deadline
            with self.assertRaisesRegex(prep.PreparationError, 'Timed out waiting for initial alarm inventory'):
                helper.run('clean')
            self.assertEqual(clock.now, 105)
            self.assertEqual(helper.deadline, original_deadline)
            self.assertTrue(all(call.kwargs['deadline'] == 105 for call in device.capture.call_args_list[1:]))
            device.execute_control.assert_not_called()

    def test_shared_preparation_deadline_caps_the_five_second_wait(self):
        clock = FakeClock()
        with tempfile.TemporaryDirectory() as directory, patch.object(prep.time, 'monotonic', clock.monotonic), \
                patch.object(prep.time, 'sleep', clock.sleep):
            helper, device, _ = self.helper(directory, None)
            helper.deadline = 100.5
            device.capture.return_value = recorded(4, 'empty')
            with self.assertRaisesRegex(prep.PreparationError, 'Timed out waiting for initial alarm inventory'):
                helper.run('clean')
            self.assertEqual(clock.now, 100.5)
            self.assertTrue(all(call.kwargs['deadline'] == 100.5 for call in device.capture.call_args_list))
            device.execute_control.assert_not_called()

    def test_late_capture_cannot_succeed_after_deadline(self):
        clock = FakeClock()
        with tempfile.TemporaryDirectory() as directory, patch.object(prep.time, 'monotonic', clock.monotonic), \
                patch.object(prep.time, 'sleep', clock.sleep):
            helper, device, report = self.helper(directory, None)
            report['captures'] = ['initial']
            def late_capture(*args, **kwargs):
                clock.now = kwargs['deadline'] + .1
                return recorded(3, 'loaded')
            device.capture.side_effect = late_capture
            with self.assertRaisesRegex(prep.PreparationError, 'Timed out waiting for initial alarm inventory'):
                helper.wait_initial_inventory(recorded(3, 'empty'))
            device.execute_control.assert_not_called()

    def test_unknown_or_nonempty_inventory_never_gets_startup_retries(self):
        cases = {
            'foreign_window': mutate(recorded(3, 'empty'), lambda root: ET.SubElement(root, 'node', {'package': 'other.app'})),
            'own_dialog': mutate(recorded(3, 'empty'), lambda root: ET.SubElement(root[0], 'node',
                                     {'package': prep.PACKAGE, 'class': 'android.app.Dialog'})),
            'scrollable': mutate(recorded(3, 'empty'), lambda root: node(root, 'alarm_recycler_view').set('scrollable', 'true')),
            'wrong_class': mutate(recorded(3, 'empty'), lambda root: node(root, 'alarm_recycler_view').set('class', 'android.widget.ListView')),
            'hidden_list': mutate(recorded(3, 'empty'), lambda root: node(root, 'alarm_recycler_view').set('displayed', 'false')),
            'missing_add': mutate(recorded(3, 'empty'), lambda root: node(root, 'fab').set('content-desc', 'Unknown')),
            'changed_original': mutate(recorded(3, 'loaded'), lambda root: node(root, 'onoff').set('checked', 'true')),
            'one_original': mutate(recorded(3, 'loaded'), lambda root: node(root, 'alarm_recycler_view').remove(node(root, 'alarm_recycler_view')[0])),
        }
        for label, state in cases.items():
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                helper, device, report = self.helper(directory, [state])
                with self.assertRaises(prep.PreparationError):
                    helper.run('clean')
                self.assertEqual(device.capture.call_count, 1)
                self.assertNotIn('inventory_recaptures', report)
                device.execute_control.assert_not_called()

    def test_nonempty_wrong_inventory_after_empty_is_rejected_immediately(self):
        changed = mutate(recorded(4, 'loaded'), lambda root: node(root, 'onoff').set('checked', 'true'))
        with tempfile.TemporaryDirectory() as directory, patch.object(prep.time, 'sleep'):
            helper, device, report = self.helper(directory, [recorded(4, 'empty'), changed, recorded(4, 'loaded')])
            with self.assertRaisesRegex(prep.PreparationError, 'original alarm differs'):
                helper.run('clean')
            self.assertEqual(device.capture.call_count, 2)
            device.execute_control.assert_not_called()

    def test_loaded_original_inventory_needs_no_extra_observation(self):
        with tempfile.TemporaryDirectory() as directory:
            helper, device, report = self.helper(directory, [recorded(4, 'loaded')])
            helper.run('clean')
            self.assertEqual(device.capture.call_count, 1)
            self.assertNotIn('inventory_recaptures', report)
            device.execute_control.assert_not_called()


if __name__ == '__main__':
    unittest.main()
