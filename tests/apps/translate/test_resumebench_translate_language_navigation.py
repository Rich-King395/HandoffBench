"""Measured Recent-language selection avoids the obscured Search toolbar."""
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
PICKER=[PACKAGE+'/'+PACKAGE+'.languagepicker.LanguagePickerActivity']


def state(name,activity=HOME):
    return {'xml':normalize_source((FIXTURES/name).read_text()),'activity':activity}


class VisibleLanguageNavigationTests(unittest.TestCase):
    def setUp(self):
        self.chinese=state('round2-resume-home-ready.xml')
        self.spanish=state('round2-save-home-before-click.xml')
        self.picker=state('round2-language-picker-search-obscured.xml',PICKER)
        self.picker_toast=state('round2-language-picker-toast.xml',PICKER)

    def navigate(self,states,*,role='target',label='Spanish',task_id=2108,failure=False):
        clock=[0.0];captures=[];actions=[];report={}
        with tempfile.TemporaryDirectory() as directory, \
             patch('scripts.translate.prepare.time.monotonic',side_effect=lambda:clock[0]), \
             patch('scripts.translate.prepare.time.sleep',side_effect=lambda seconds:clock.__setitem__(0,clock[0]+seconds)):
            worker=TranslatePreparer(Mock(),task_id,directory,report)
            def capture(_):
                clock[0]+=.6;value=deepcopy(states[min(len(captures),len(states)-1)])
                captures.append(value);return value
            worker.capture=capture
            worker.act=lambda action:actions.append((clock[0],deepcopy(action)))
            if failure:
                with self.assertRaises(FixtureError):worker.set_language(role,label)
                result=None
            else:result=worker.set_language(role,label)
        return result,actions,report

    def test_real_spanish_recent_selected_without_search_or_package_icon(self):
        result,actions,report=self.navigate([self.chinese]*3+[self.picker_toast]*3+[self.picker]*3+[self.spanish]*3)
        self.assertEqual(result,self.spanish);self.assertEqual(len(actions),2)
        self.assertIn('language_button_b',actions[0][1]['target']['value'])
        self.assertIn("normalize-space(@text)='Spanish'",actions[1][1]['target']['value'])
        self.assertIn('android.widget.TextView',actions[1][1]['target']['value'])
        self.assertNotIn('img_pin_offline_package',str(actions));self.assertNotIn('languages_search',str(actions))
        self.assertTrue(report['language_navigation'][0]['verified'])
        self.assertEqual(report['language_navigation'][0]['other_role_before'],['English','English, Translate text from English'])

    def test_existing_correct_source_or_target_requires_no_click(self):
        for role,label in (('source','English'),('target','Spanish')):
            result,actions,_=self.navigate([self.spanish]*3,role=role,label=label)
            self.assertEqual(result,self.spanish);self.assertEqual(actions,[])

    def test_lost_selection_retried_once_only_on_same_picker(self):
        _,actions,report=self.navigate([self.chinese]*3+[self.picker]*6+[self.spanish]*3)
        self.assertEqual(len(actions),3);self.assertGreaterEqual(actions[-1][0]-actions[-2][0],2)
        self.assertEqual(report['language_navigation'][0]['selection_attempts'],2)

    def test_lost_picker_navigation_has_at_most_two_clicks(self):
        _,actions,report=self.navigate([self.chinese],failure=True)
        self.assertEqual(len(actions),2);self.assertEqual(report['language_navigation'][0]['picker_attempts'],2)

    def test_stuck_picker_has_at_most_two_row_clicks(self):
        _,actions,report=self.navigate([self.chinese]*3+[self.picker]*3,failure=True)
        self.assertEqual(len(actions),3);self.assertEqual(report['language_navigation'][0]['selection_attempts'],2)

    def test_wrong_role_or_duplicate_disabled_absent_language_never_selected(self):
        for case in ('role','duplicate','disabled','absent'):
            bad=deepcopy(self.picker);tree=ET.fromstring(bad['xml'])
            node=next(n for n in tree.iter() if n.get('resource-id')=='android:id/text1' and n.get('text')=='Spanish')
            if case=='role':
                next(n for n in tree.iter() if n.get('content-desc')=='Translate to').set('content-desc','Translate from')
            elif case=='duplicate':tree.append(deepcopy(node))
            elif case=='disabled':node.set('enabled','false')
            else:node.set('text','Portuguese')
            bad['xml']=ET.tostring(tree,encoding='unicode')
            with self.subTest(case=case):
                _,actions,_=self.navigate([self.chinese]*3+[bad]*3,failure=True)
                self.assertEqual(len(actions),1)

    def test_other_role_change_is_not_success(self):
        bad=deepcopy(self.spanish);tree=ET.fromstring(bad['xml'])
        node=next(n for n in tree.iter() if n.get('resource-id')==PACKAGE+':id/language_button_a')
        node.set('text','French');node.set('content-desc','French, Translate text from French')
        bad['xml']=ET.tostring(tree,encoding='unicode')
        _,actions,report=self.navigate([self.chinese]*3+[self.picker]*3+[bad]*3,failure=True)
        self.assertEqual(len(actions),2);self.assertFalse(report['language_navigation'][0]['verified'])

    def test_protection_chinese_language_is_selected_by_name_not_order(self):
        result,actions,_=self.navigate([self.spanish]*3+[self.picker]*3+[self.chinese]*3,task_id=2109,label='Chinese (Simplified)')
        self.assertEqual(result,self.chinese)
        self.assertIn("normalize-space(@text)='Chinese (Simplified)'",actions[-1][1]['target']['value'])

    def test_new_helper_refuses_unreviewed_role_and_language(self):
        for role,label in (('other','English'),('source','French'),('target','English')):
            _,actions,_=self.navigate([self.spanish],role=role,label=label,failure=True)
            self.assertEqual(actions,[])

    def test_old_tasks_do_not_enter_new_language_helper(self):
        for task in (2100,2101):
            with tempfile.TemporaryDirectory() as directory:
                worker=TranslatePreparer(Mock(),task,directory,{})
                worker.capture=Mock(return_value=self.spanish)
                worker.set_visible_offline_language=Mock(side_effect=AssertionError('new path'))
                worker.set_language('target','Spanish')
                worker.set_visible_offline_language.assert_not_called()


if __name__=='__main__':unittest.main()
