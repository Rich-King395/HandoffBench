from copy import deepcopy
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scripts.amazon.startup import PACKAGE, SKIP_TARGET, guest_welcome
from scripts.amazon.prepare import AmazonPreparer, AmazonPreparationError
from tests.apps.amazon import test_resumebench_amazon_session as session_tests
from tests.apps.amazon.test_resumebench_amazon_evidence import recorded


def welcome():
    root = ET.Element('hierarchy')
    for resource, text, cls in (
        ('signin_to_yourAccount', 'Sign in to your account', 'TextView'),
        ('sign_in_button', 'Already a customer? Sign in', 'Button'),
        ('new_user', 'New to Amazon.com? Create an account', 'Button'),
        ('skip_sign_in_button', 'Skip sign in', 'Button'),
    ):
        ET.SubElement(root, 'node', {'package': PACKAGE, 'resource-id': PACKAGE+':id/'+resource,
            'text': text, 'class': 'android.widget.'+cls, 'enabled': 'true', 'displayed': 'true',
            'clickable': str(cls == 'Button').lower(), 'bounds': '[42,500][1038,600]'})
    return {'activity': [PACKAGE+'/com.amazon.mShop.navigation.MainActivity'], 'xml': ET.tostring(root, encoding='unicode')}


class AmazonStartupTests(unittest.TestCase):
    def test_only_measured_visible_enabled_guest_welcome_is_recognized(self):
        state = welcome()
        self.assertTrue(guest_welcome(state))
        for old, new in [('Skip sign in', 'Sign in'), ('displayed="true"', 'displayed="false"'),
                         ('enabled="true"', 'enabled="false"'), ('clickable="true"', 'clickable="false"'),
                         ('[42,500][1038,600]', '[0,2400][1080,2500]')]:
            self.assertFalse(guest_welcome({**state, 'xml': state['xml'].replace(old, new)}))
        self.assertFalse(guest_welcome({**state, 'activity': ['other/.Activity']}))
        self.assertFalse(guest_welcome({**state, 'xml': '<broken>'}))
        for attrs in ({'package': 'other'}, {'package': PACKAGE, 'class': 'android.widget.EditText'},
                      {'package': PACKAGE, 'class': 'android.app.Dialog'}):
            root = ET.fromstring(state['xml'])
            ET.SubElement(root, 'node', {'displayed': 'true', 'bounds': '[0,0][100,100]', **attrs})
            self.assertFalse(guest_welcome({**state, 'xml': ET.tostring(root, encoding='unicode')}))
        root = ET.fromstring(state['xml']); root.append(deepcopy(root[-1]))
        self.assertFalse(guest_welcome({**state, 'xml': ET.tostring(root, encoding='unicode')}))

    def test_preparation_skips_guest_welcome_once_then_requires_original_home(self):
        session_tests.AmazonSessionPreparationTests.setUpClass()
        setup = session_tests.AmazonSessionPreparationTests
        for states, succeeds in (([welcome(), recorded('amazon-home')], True), ([welcome(), welcome()], False)):
            device = Mock(); device.execute_control.return_value = {'success': True}
            clock = [0]
            def capture(*args, **kwargs):
                state = states.pop(0)
                if not states:
                    clock[0] = 41
                return state
            device.capture.side_effect = capture
            with tempfile.TemporaryDirectory() as directory, patch('scripts.amazon.prepare.time.sleep'):
                worker = AmazonPreparer(device, setup.suite['checks'], setup.locators, setup.tasks[2054], directory, {})
                if succeeds:
                    self.assertEqual(worker.home()['xml'], recorded('amazon-home')['xml'])
                else:
                    # The bounded loop must never click Skip a second time.
                    with patch('scripts.amazon.prepare.time.monotonic', side_effect=lambda: clock[0]):
                        worker.deadline = 40
                        with self.assertRaises(AmazonPreparationError):
                            worker.home()
                self.assertEqual([c.args[0] for c in device.execute_control.call_args_list],
                    [{'op': 'activate_app', 'package': PACKAGE}, {'op': 'click', 'target': SKIP_TARGET}])
