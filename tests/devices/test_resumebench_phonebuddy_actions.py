"""Native double click/app close execute once, with checked fields and deadlines."""
import shlex
import subprocess
import unittest
from unittest.mock import patch

from resumebench.devices.android import AndroidDevice, DeviceError, validate_action
from tests.devices.test_resumebench_appium import connected_device


class PhoneBuddyActionTests(unittest.TestCase):
    def test_double_tap_is_one_timed_touch_request_without_element_lookup(self):
        device = connected_device()
        result = device.execute({'action': 'double_tap', 'coords': [120, 300]})
        self.assertTrue(result['success'])
        device._driver.execute.assert_called_once()
        command, payload = device._driver.execute.call_args.args
        self.assertEqual(command, 'actions')
        pointer = payload['actions'][0]
        self.assertEqual(pointer['parameters'], {'pointerType': 'touch'})
        actions = pointer['actions']
        self.assertEqual(actions[0], {'type': 'pointerMove', 'duration': 0, 'origin': 'viewport', 'x': 120, 'y': 300})
        self.assertEqual([x['type'] for x in actions], ['pointerMove', 'pointerDown', 'pause', 'pointerUp', 'pause', 'pointerDown', 'pause', 'pointerUp'])
        self.assertEqual([x['duration'] for x in actions if x['type'] == 'pause'], [50, 100, 50])
        device._driver.find_elements.assert_not_called()

    def test_invalid_actions_have_no_side_effects(self):
        device = connected_device()
        invalid = [{'action': 'double_tap', 'coords': [0, 2400]},
                   {'action': 'double_tap', 'coords': [1, 2], 'duration_ms': 100},
                   {'action': 'close_app', 'package': 'com.app; id'},
                   {'action': 'close_app', 'package': 'com.app', 'coords': [1, 2]},
                   {'action': 'close_app', 'package': 'com.app', 'clear': True}]
        invalid += [{'action': 'double_tap', 'coords': [1, 2], 'interval_ms': v} for v in (0, -1, True, 1001, 1.5)]
        with patch.object(device, '_shell') as shell:
            for action in invalid:
                with self.subTest(action=action), self.assertRaises(ValueError):
                    device.execute(action)
            shell.assert_not_called()
        device._driver.execute.assert_not_called()

    def test_double_tap_deadline_and_failed_call_never_retry(self):
        device = connected_device()
        with patch('resumebench.devices.android.time.monotonic', return_value=100):
            with self.assertRaises(DeviceError):
                device.execute({'action': 'double_tap', 'coords': [1, 2], 'wait_seconds': .5}, deadline=100.6)
        device._driver.execute.assert_not_called()
        device._driver.execute.side_effect = RuntimeError('lost response')
        with self.assertRaises(DeviceError):
            device.execute({'action': 'double_tap', 'coords': [1, 2]})
        device._driver.execute.assert_called_once()
        with patch.object(AndroidDevice, '_shell') as shell, self.assertRaisesRegex(DeviceError, 'Appium'):
            AndroidDevice('fake').execute({'action': 'double_tap', 'coords': [1, 2]})
        shell.assert_not_called()

    def test_close_uses_one_force_stop_not_clear_data_or_home(self):
        with patch('resumebench.devices.android.subprocess.run', return_value=subprocess.CompletedProcess([], 0, b'', b'')) as call:
            AndroidDevice('fake').execute({'action': 'close_app', 'package': 'com.example.app'})
        call.assert_called_once()
        argv = call.call_args.args[0]
        self.assertEqual(argv[:4], ['adb', '-s', 'fake', 'shell'])
        self.assertEqual(shlex.split(argv[4]), ['am', 'force-stop', 'com.example.app'])
        self.assertNotIn('shell', call.call_args.kwargs)

    def test_close_failure_is_device_error(self):
        for stdout, stderr, status in [(b'Error: cannot stop', b'', 0), (b'', b'SecurityException: denied', 0), (b'', b'offline', 1)]:
            with self.subTest(stdout=stdout, stderr=stderr), patch('resumebench.devices.android.subprocess.run', return_value=subprocess.CompletedProcess([], status, stdout, stderr)):
                with self.assertRaises(DeviceError):
                    AndroidDevice('fake').execute({'action': 'close_app', 'package': 'com.example.app'})


if __name__ == '__main__':
    unittest.main()
