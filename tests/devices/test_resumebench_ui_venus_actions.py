"""UI-Venus replacement and album side effects; every device call is mocked."""
from unittest import TestCase
from unittest.mock import Mock, patch, call
from resumebench.devices.android import AndroidDevice, DeviceError, validate_action
from tests.devices.test_resumebench_appium import connected_device


class VenusDeviceTests(TestCase):
    def test_replace_clears_then_types_exact_unicode_and_punctuation(self):
        device=connected_device();element=device._driver.switch_to.active_element
        order=Mock();order.attach_mock(element.clear,'clear');order.attach_mock(element.send_keys,'type')
        device.execute({'action':'replace_text','input_text':'中文 (x)|%s\nline'})
        self.assertEqual(order.mock_calls,[call.clear(),call.type('中文 (x)|%s\nline')])
        device._driver.execute.assert_not_called()
        element.send_keys.reset_mock();element.clear.reset_mock()
        device.execute({'action':'replace_text','input_text':''})
        element.clear.assert_called_once_with();element.send_keys.assert_not_called()

    def test_invalid_input_is_rejected_before_clear_and_no_retry_after_failure(self):
        device=connected_device();element=device._driver.switch_to.active_element
        for action in ({'action':'replace_text','input_text':None}, {'action':'replace_text','input_text':'x','coords':[1,2]}):
            with self.assertRaises(ValueError): device.execute(action)
        element.clear.assert_not_called();element.send_keys.assert_not_called()
        element.clear.side_effect=RuntimeError('failure')
        with self.assertRaises(DeviceError): device.execute({'action':'replace_text','input_text':'x'})
        element.clear.assert_called_once_with();element.send_keys.assert_not_called()
        with patch.object(AndroidDevice,'_shell') as shell,self.assertRaisesRegex(DeviceError,'Appium'):
            AndroidDevice('offline').execute({'action':'replace_text','input_text':'x'})
        shell.assert_not_called()

    def test_screenshot_saves_to_album_and_scans_one_fixed_device_path(self):
        device=AndroidDevice('offline')
        with patch.object(device,'_shell') as shell,patch('resumebench.devices.android.uuid.uuid4',return_value=Mock(hex='synthetic')):
            device.execute({'action':'save_screenshot'})
        self.assertEqual([c.args for c in shell.call_args_list],[('mkdir','-p','/sdcard/DCIM/Camera'),
            ('screencap','-p','/sdcard/DCIM/Camera/resumebench_synthetic.png'),
            ('am','broadcast','-a','android.intent.action.MEDIA_SCANNER_SCAN_FILE','-d','file:///sdcard/DCIM/Camera/resumebench_synthetic.png')])
        with patch.object(device,'_shell') as shell,self.assertRaises(ValueError):
            device.execute({'action':'save_screenshot','path':'/arbitrary'})
        shell.assert_not_called()

    def test_existing_text_still_appends_and_rejects_unsupported_characters(self):
        self.assertEqual(validate_action({'action':'text','input_text':'abc'},10,20)['action'],'text')
        for text in ('','中文','%s'):
            with self.assertRaises(ValueError): validate_action({'action':'text','input_text':text},10,20)
        device=connected_device()
        with patch.object(device,'_shell') as shell: device.execute({'action':'text','input_text':'abc'})
        self.assertEqual(shell.call_args.args,('input','text','abc'))
        device._driver.switch_to.active_element.clear.assert_not_called()
