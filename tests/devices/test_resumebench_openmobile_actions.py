"""Mocked native type-and-Enter semantics; old input actions stay unchanged."""
from unittest import TestCase
from unittest.mock import Mock,patch,call
from resumebench.devices.android import AndroidDevice,DeviceError
from tests.devices.test_resumebench_appium import connected_device


class OpenMobileDeviceTests(TestCase):
    def test_exact_append_newlines_and_final_enter_never_clear(self):
        device=connected_device();element=device._driver.switch_to.active_element
        order=Mock();order.attach_mock(element.send_keys,'type');order.attach_mock(device._driver.press_keycode,'enter')
        result=device.execute({'action':'type_and_enter','input_text':'00123 中文 %s\nnext'})
        self.assertTrue(result['success'])
        self.assertEqual(order.mock_calls,[call.type('00123 中文 %s'),call.enter(66),call.type('next'),call.enter(66)])
        element.clear.assert_not_called()

    def test_empty_type_is_noop_and_invalid_input_has_no_device_effect(self):
        device=connected_device()
        device.execute({'action':'type_and_enter','input_text':''})
        device._driver.press_keycode.assert_not_called();device._driver.switch_to.active_element.send_keys.assert_not_called()
        for action in ({'action':'type_and_enter','input_text':None},{'action':'type_and_enter','input_text':'x','coords':[1,2]}):
            with self.assertRaises(ValueError):device.execute(action)
        device._driver.press_keycode.assert_not_called()

    def test_failure_is_not_retried_and_adb_only_cannot_silently_drop_enter(self):
        device=connected_device();element=device._driver.switch_to.active_element
        element.send_keys.side_effect=RuntimeError('failure')
        with self.assertRaises(DeviceError):device.execute({'action':'type_and_enter','input_text':'x'})
        element.send_keys.assert_called_once_with('x');device._driver.press_keycode.assert_not_called()
        with patch.object(AndroidDevice,'_shell') as shell,self.assertRaisesRegex(DeviceError,'Appium'):
            AndroidDevice('offline').execute({'action':'type_and_enter','input_text':'x'})
        shell.assert_not_called()

    def test_old_append_and_replace_actions_do_not_submit(self):
        device=connected_device();element=device._driver.switch_to.active_element
        with patch.object(device,'_shell') as shell:device.execute({'action':'text','input_text':'abc'})
        self.assertEqual(shell.call_args.args,('input','text','abc'))
        device.execute({'action':'replace_text','input_text':'abc'})
        element.clear.assert_called_once_with();device._driver.press_keycode.assert_not_called()
