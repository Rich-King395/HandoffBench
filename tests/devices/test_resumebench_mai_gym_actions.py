"""MAI-Gym input preserves literal text without implicit clear or submit."""
from unittest import TestCase
from unittest.mock import patch
from resumebench.devices.android import AndroidDevice,DeviceError
from tests.devices.test_resumebench_appium import connected_device

class MAIGymDeviceTests(TestCase):
    def test_unicode_append_is_exact_and_never_clears_or_submits(self):
        device=connected_device();element=device._driver.switch_to.active_element
        device.execute({'action':'append_text','input_text':'00123 中文 %s\nnext'})
        element.send_keys.assert_called_once_with('00123 中文 %s\nnext')
        element.clear.assert_not_called();device._driver.press_keycode.assert_not_called()

    def test_empty_and_invalid_input_have_no_device_mutation(self):
        device=connected_device();element=device._driver.switch_to.active_element
        device.execute({'action':'append_text','input_text':''})
        for value in (None,123):
            with self.assertRaises(ValueError):device.execute({'action':'append_text','input_text':value})
        element.send_keys.assert_not_called();element.clear.assert_not_called()
        with patch.object(AndroidDevice,'_shell') as shell,self.assertRaises(DeviceError):
            AndroidDevice('offline').execute({'action':'append_text','input_text':'x'})
        shell.assert_not_called()

    def test_failed_append_does_not_retry_or_press_enter(self):
        device=connected_device();element=device._driver.switch_to.active_element
        element.send_keys.side_effect=RuntimeError('synthetic failure')
        with self.assertRaises(DeviceError):device.execute({'action':'append_text','input_text':'x'})
        element.send_keys.assert_called_once_with('x');device._driver.press_keycode.assert_not_called()
