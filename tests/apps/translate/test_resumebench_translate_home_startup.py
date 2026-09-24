"""New-task Home navigation must never Back out of an unfinished startup."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.devices.appium import normalize_source
from resumebench.schemas.translate import PACKAGE
from scripts.translate.prepare import TranslatePreparer
from scripts.translate.fixture import FixtureError

FIXTURES=Path(__file__).parent/'fixtures'
HOME=[PACKAGE+'/'+PACKAGE+'.TranslateActivity']
LAUNCHER=['com.google.android.apps.nexuslauncher/com.google.android.apps.nexuslauncher.NexusLauncherActivity']


def state(name,activity=HOME):
    return {'xml':normalize_source((FIXTURES/name).read_text()),'activity':activity}


class HomeStartupTests(unittest.TestCase):
    def setUp(self):
        self.start=state('round2-startup-system-only.xml')
        self.launcher=state('round2-startup-launcher.xml',LAUNCHER)
        self.home=state('round2-save-home-before-click.xml')
        self.detail=state('round2-target-detail.xml')

    def navigate(self,states,*,task=2109,failure=False):
        clock=[0.0];captures=[];actions=[];report={}
        with tempfile.TemporaryDirectory() as directory, \
             patch('scripts.translate.prepare.time.monotonic',side_effect=lambda:clock[0]), \
             patch('scripts.translate.prepare.time.sleep',side_effect=lambda seconds:clock.__setitem__(0,clock[0]+seconds)):
            worker=TranslatePreparer(Mock(),task,directory,report)
            def capture(label):
                clock[0]+=.6;value=deepcopy(states[min(len(captures),len(states)-1)])
                captures.append(value);return value
            worker.capture=capture
            worker.act=lambda action:actions.append(deepcopy(action))
            if failure:
                with self.assertRaises(FixtureError):worker.home()
                value=None
            else:value=worker.home()
        return value,actions,report

    def test_real_system_only_startup_waits_without_back_then_accepts_home(self):
        value,actions,report=self.navigate([self.start]*10+[self.home]*3)
        self.assertEqual(value,self.home)
        self.assertEqual(actions,[{'op':'activate_app','package':PACKAGE}])
        self.assertEqual(report['home_navigation'][0]['unknown_frames_waited'],10)
        self.assertTrue(report['home_navigation'][0]['home_verified'])

    def test_stuck_loading_or_launcher_never_gets_blind_back(self):
        for frame in (self.start,self.launcher):
            _,actions,report=self.navigate([frame],failure=True)
            self.assertEqual(actions,[{'op':'activate_app','package':PACKAGE}])
            self.assertFalse(report['home_navigation'][0]['home_verified'])

    def test_only_known_translate_detail_allows_app_navigate_up(self):
        value,actions,_=self.navigate([self.detail]*3+[self.home]*3)
        self.assertEqual(value,self.home);self.assertEqual(len(actions),2)
        self.assertEqual(actions[1]['op'],'click')
        self.assertIn("@package='"+PACKAGE+"'",actions[1]['target']['value'])
        self.assertIn("@content-desc='Navigate up'",actions[1]['target']['value'])

    def test_stuck_known_navigation_is_bounded_to_two_identical_clicks(self):
        _,actions,report=self.navigate([self.detail],failure=True)
        self.assertEqual(len(actions),3)
        self.assertEqual(report['home_navigation'][0]['actions'],2)
        self.assertNotIn({'op':'back'},actions)

    def test_other_activity_with_spoofed_translate_controls_cannot_be_clicked(self):
        bad=deepcopy(self.detail);bad['activity']=LAUNCHER
        _,actions,_=self.navigate([bad],failure=True)
        self.assertEqual(actions,[{'op':'activate_app','package':PACKAGE}])

    def test_saved_and_picker_back_require_own_known_activity(self):
        for file,activity in (('round2-saved-inventory.xml',PACKAGE+'.inputs.PhrasebookActivity'),
                              ('round2-language-picker-search-obscured.xml',PACKAGE+'.languagepicker.LanguagePickerActivity')):
            value,actions,_=self.navigate([state(file,[PACKAGE+'/'+activity])]*3+[self.home]*3)
            self.assertEqual(value,self.home);self.assertEqual(len(actions),2)
            self.assertIn("@content-desc='Back'",actions[1]['target']['value'])

    def test_history_overlay_selects_own_toolbar_not_duplicate_underlying_button(self):
        value,actions,_=self.navigate([state('translate-history-two.xml')]*3+[self.detail]*3+[self.home]*3)
        self.assertEqual(value,self.home);self.assertEqual(len(actions),3)
        self.assertIn("@text='History'",actions[1]['target']['value'])
        self.assertNotIn("@text='History'",actions[2]['target']['value'])

    def test_legacy_home_does_not_use_new_startup_helper(self):
        for task in (2100,2101):
            with tempfile.TemporaryDirectory() as directory:
                worker=TranslatePreparer(Mock(),task,directory,{})
                worker.capture=Mock(return_value=self.home);worker.act=Mock()
                worker.open_stable_home=Mock(side_effect=AssertionError('new helper'))
                self.assertEqual(worker.home(),self.home)
                worker.open_stable_home.assert_not_called()
                worker.act.assert_called_once_with({'op':'activate_app','package':PACKAGE})


if __name__=='__main__':unittest.main()
