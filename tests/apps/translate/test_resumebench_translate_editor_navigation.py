"""New-task editor navigation reproduces ignored Home clicks in cold probe v1."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.devices.appium import normalize_source
from resumebench.schemas.translate import PACKAGE, TARGET, PROTECTED
from scripts.translate.prepare import TranslatePreparer
from scripts.translate.fixture import FixtureError

FIXTURES = Path(__file__).parent/'fixtures'
ACTIVITY = [PACKAGE+'/'+PACKAGE+'.TranslateActivity']


def state(name):
    return {'xml':normalize_source((FIXTURES/name).read_text()), 'activity':ACTIVITY}


class EditorNavigationTests(unittest.TestCase):
    def setUp(self):
        self.home = state('round2-save-home-before-click.xml')
        self.lost = state('round2-save-home-lost-click.xml')
        self.toast = state('round2-save-home-toast.xml')
        self.editor = state('round2-history-editor-ready.xml')

    def navigate(self, states, *, task_id=2108, language='Spanish', failure=False):
        clock=[0.0];captures=[];actions=[];report={}
        with tempfile.TemporaryDirectory() as directory, \
             patch('scripts.translate.prepare.time.monotonic',side_effect=lambda:clock[0]), \
             patch('scripts.translate.prepare.time.sleep',side_effect=lambda seconds:clock.__setitem__(0,clock[0]+seconds)):
            worker=TranslatePreparer(Mock(),task_id,directory,report)
            def capture(label):
                clock[0]+=.6
                result=deepcopy(states[min(len(captures),len(states)-1)])
                captures.append(result)
                return result
            worker.capture=capture
            worker.click=lambda values:actions.append((clock[0],deepcopy(values)))
            if failure:
                with self.assertRaises(FixtureError):worker.open_empty_editor(language)
                result=None
            else:result=worker.open_empty_editor(language)
        return result,actions,report

    def test_toast_disappears_then_one_home_click_and_verified_empty_editor(self):
        result,actions,report=self.navigate([self.toast]*3+[self.home]*3+[self.editor]*3)
        self.assertEqual(result,self.editor);self.assertEqual(len(actions),1)
        self.assertTrue(report['editor_navigation'][0]['editor_verified'])
        self.assertTrue(report['editor_navigation'][0]['toast_observed'])

    def test_real_lost_click_retries_once_only_while_exact_home_remains(self):
        result,actions,report=self.navigate([self.home]*3+[self.lost]*3+[self.editor]*3)
        self.assertEqual(result,self.editor);self.assertEqual(len(actions),2)
        self.assertGreaterEqual(actions[1][0]-actions[0][0],2)
        self.assertEqual(report['editor_navigation'][0]['attempts'],2)

    def test_two_ignored_clicks_exhaust_without_more_actions(self):
        _,actions,report=self.navigate([self.lost],failure=True)
        self.assertEqual(len(actions),2)
        self.assertFalse(report['editor_navigation'][0]['editor_verified'])

    def test_persistent_toast_never_clicks(self):
        _,actions,_=self.navigate([self.toast],failure=True)
        self.assertEqual(actions,[])

    def test_toast_on_editor_blocks_return_until_it_clears(self):
        editor_toast=state('round2-history-editor-toast.xml')
        result,actions,report=self.navigate([editor_toast]*3+[self.editor]*3)
        self.assertEqual(result,self.editor);self.assertEqual(actions,[])
        self.assertTrue(report['editor_navigation'][0]['toast_observed'])

    def test_other_activity_language_nonempty_and_partial_panels_do_not_navigate(self):
        wrong_activity=deepcopy(self.home);wrong_activity['activity']=[PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity']
        for bad in (wrong_activity,state('round2-resume-home-ready.xml'),state('round2-target-detail.xml'),
                    state('translate-history-two.xml')):
            _,actions,_=self.navigate([bad],failure=True)
            self.assertEqual(actions,[])

    def test_exact_chinese_protection_seed_supported_for_both_new_tasks(self):
        chinese=deepcopy(self.editor);tree=ET.fromstring(chinese['xml'])
        node=next(n for n in tree.iter() if n.get('resource-id')==PACKAGE+':id/language_button_b')
        node.set('text','Chinese (Simplified)');node.set('content-desc','Chinese (Simplified), Translate text to Chinese (Simplified)')
        chinese['xml']=ET.tostring(tree,encoding='unicode')
        for task_id in (2108,2109):
            result,actions,_=self.navigate([state('round2-resume-home-ready.xml')]*3+[chinese]*3,
                                            task_id=task_id,language='Chinese (Simplified)')
            self.assertEqual(result,chinese);self.assertEqual(len(actions),1)

    def test_legacy_tasks_and_unreviewed_language_cannot_use_helper(self):
        for task_id,language in ((2100,'Spanish'),(2101,'Spanish'),(2108,'French')):
            _,actions,report=self.navigate([self.home],task_id=task_id,language=language,failure=True)
            self.assertEqual(actions,[]);self.assertNotIn('editor_navigation',report)


class SavePhraseNavigationIsolationTests(unittest.TestCase):
    def worker(self,task_id,directory):
        worker=TranslatePreparer(Mock(),task_id,directory,{})
        for name in ('home','set_language','click','wait','act','open_empty_editor'):
            setattr(worker,name,Mock())
        return worker

    def test_new_target_and_protection_input_require_editor_postcondition_first(self):
        for task_id in (2108,2109):
            for item,language in ((TARGET,'Spanish'),(PROTECTED,'Chinese (Simplified)')):
                with tempfile.TemporaryDirectory() as directory:
                    worker=self.worker(task_id,directory);order=Mock()
                    order.attach_mock(worker.open_empty_editor,'editor');order.attach_mock(worker.act,'act')
                    worker.save_phrase(item)
                    worker.open_empty_editor.assert_called_once_with(language)
                    self.assertEqual(order.mock_calls[0][0],'editor')
                    self.assertEqual(order.mock_calls[1].args[0]['op'],'input')
                    self.assertEqual(worker.click.call_count,1)  # Save only; navigation is the helper.

    def test_new_task_never_inputs_or_saves_when_editor_cannot_be_verified(self):
        for task_id in (2108,2109):
            with tempfile.TemporaryDirectory() as directory:
                worker=self.worker(task_id,directory)
                worker.open_empty_editor.side_effect=FixtureError('navigation failed')
                with self.assertRaises(FixtureError):worker.save_phrase(TARGET)
                worker.act.assert_not_called();worker.click.assert_not_called()

    def test_legacy_save_keeps_original_click_and_wait_sequence(self):
        for task_id in (2100,2101):
            with tempfile.TemporaryDirectory() as directory:
                worker=self.worker(task_id,directory);order=Mock()
                for name in ('click','wait','act'):order.attach_mock(getattr(worker,name),name)
                worker.save_phrase(TARGET)
                worker.open_empty_editor.assert_not_called()
                self.assertEqual([call[0] for call in order.mock_calls[:3]],['click','wait','act'])
                self.assertEqual(order.mock_calls[1].args,('translation_editor',{'resource-id':PACKAGE+':id/original_text'}))
                self.assertEqual(worker.click.call_count,2)


if __name__=='__main__':unittest.main()
