"""Replay the actual 2108 GMS Toast failure through the declared flow engine."""
from copy import deepcopy
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from resumebench.core.takeover import execute_takeover
from resumebench.devices.appium import normalize_source
from resumebench.evaluation.checks import Checker
from resumebench.schemas.translate import PACKAGE, PROTECTED
from scripts.translate.configuration import round2_fragment
from tests.apps.translate.test_resumebench_translate_round2_evidence import round2_initial, clipboard

FIXTURES=Path(__file__).parent/'fixtures'
HOME=PACKAGE+'/'+PACKAGE+'.TranslateActivity'
SAVED=PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity'


def state(file,*,activity=HOME,copied=False):
    initial=round2_initial(2108)
    current=deepcopy(initial)
    if copied:current['clipboard']=clipboard(PROTECTED['output'])
    return {'xml':normalize_source((FIXTURES/file).read_text()),'activity':[activity],
            'translate_snapshot':current,'initial_translate_snapshot':initial}


class CopyTakeoverNavigationTests(unittest.TestCase):
    def setUp(self):
        self.data=round2_fragment()
        self.checker=Checker({'version':11,'checks':self.data['checks']})
        self.flow=deepcopy(self.data['flows']['translate_2108_copy_another_phrase'])
        self.flow['locators']=self.data['locators']
        self.target=state('round2-target-detail.xml')
        self.toast=state('round2-home-service-toast.xml')
        self.home=state('round2-home-after-lost-navigation.xml')
        self.saved=state('round2-saved-inventory.xml',activity=SAVED)
        self.protected=state('translate-fresh-protected-clipboard-ime-read.xml')
        self.handoff=state('translate-fresh-protected-clipboard-ime-read.xml',copied=True)

    def run_flow(self,states,*,fail_saved_click=False):
        clock=[0.0];captures=[];actions=[];events=[]
        class Recorder:
            def capture(inner,device,*,actor,phase,deadline):
                clock[0]+=1
                value=deepcopy(states[min(len(captures),len(states)-1)])
                captures.append(value)
                return value
            def execute_control(inner,device,action,*,deadline):
                actions.append((clock[0],deepcopy(action)))
                if fail_saved_click and action.get('target',{}).get('value','').find('phrasebook_button')>=0:
                    return {'success':False}
                return {'success':True}
            def event(inner,event,data,**kwargs):events.append((event,deepcopy(data)))
        with patch('resumebench.core.takeover.time.monotonic',side_effect=lambda:clock[0]), \
             patch('resumebench.core.takeover.time.sleep',side_effect=lambda seconds:clock.__setitem__(0,clock[0]+seconds)):
            result=execute_takeover(device=object(),checker=self.checker,flow=self.flow,recorder=Recorder())
        saved=[a for a in actions if 'phrasebook_button' in a[1].get('target',{}).get('value','')]
        return result,actions,saved,captures

    def test_real_error_toast_is_not_ready_even_though_old_home_matched(self):
        self.assertEqual(self.checker.check('translate_2108_home_ui',self.toast)['status'],'true')
        self.assertEqual(self.checker.check('translate_2108_home_ready_ui',self.toast)['status'],'false')
        self.assertEqual(self.checker.check('translate_2108_home_ready_ui',self.home)['status'],'true')

    def test_waits_for_toast_then_successful_first_navigation_does_not_retry(self):
        result,actions,saved,captures=self.run_flow([self.target,self.toast,self.home,self.saved,self.protected,self.handoff])
        self.assertEqual(result['status'],'VALID')
        self.assertEqual(len(actions),4)
        self.assertEqual(len(saved),1)
        self.assertNotIn('home_retry',result['visited_states'])
        self.assertEqual(result['agent_calls'],0)
        self.assertEqual(actions[0][1],{'op':'back'})

    def test_confirmed_ready_home_after_lost_navigation_gets_only_one_retry(self):
        result,actions,saved,_=self.run_flow([self.target,self.home,self.home,self.saved,self.protected,self.handoff])
        self.assertEqual(result['status'],'VALID')
        self.assertEqual(len(actions),5)
        self.assertEqual(len(saved),2)
        self.assertEqual(result['visited_states'],['target','home','home_retry','saved','protected','handoff'])

    def test_persistent_toast_never_clicked(self):
        result,actions,saved,_=self.run_flow([self.target,self.toast])
        self.assertEqual(result['status'],'TAKEOVER_INVALID')
        self.assertEqual(len(actions),1)
        self.assertEqual(saved,[])

    def test_second_lost_navigation_stops_without_unbounded_retry(self):
        result,actions,saved,_=self.run_flow([self.target,self.home])
        self.assertEqual(result['status'],'TAKEOVER_INVALID')
        self.assertEqual(len(saved),2)
        self.assertEqual(len(actions),3)

    def test_transport_failure_is_not_retried(self):
        result,actions,saved,_=self.run_flow([self.target,self.home],fail_saved_click=True)
        self.assertEqual(result['status'],'TAKEOVER_INVALID')
        self.assertEqual(len(saved),1)

    def test_partial_saved_inventory_cannot_be_treated_as_home_retry(self):
        partial=deepcopy(self.saved)
        tree=ET.fromstring(partial['xml'])
        for node in tree.iter():
            if node.get('resource-id')=='android:id/text1' and node.get('text')==PROTECTED['input']:
                node.set('text','Other phrase')
        partial['xml']=ET.tostring(tree,encoding='unicode')
        result,_,saved,_=self.run_flow([self.target,self.home,partial])
        self.assertEqual(result['status'],'TAKEOVER_INVALID')
        self.assertEqual(len(saved),1)

    def test_activity_overlay_and_disabled_saved_button_block_ready_home(self):
        wrong=deepcopy(self.home);wrong['activity']=[SAVED]
        self.assertEqual(self.checker.check('translate_2108_home_ready_ui',wrong)['status'],'false')
        for kind in ('disabled','saved_overlay','backup_overlay'):
            changed=deepcopy(self.home);tree=ET.fromstring(changed['xml'])
            if kind=='disabled':
                next(n for n in tree.iter() if n.get('resource-id')==PACKAGE+':id/phrasebook_button').set('enabled','false')
            else:
                values=({'resource-id':PACKAGE+':id/collapsingtoolbarlayout','content-desc':'Saved'} if kind=='saved_overlay'
                        else {'resource-id':PACKAGE+':id/esi_custom_header_title','text':'Back up your translation history'})
                ET.SubElement(tree,'node',{'package':PACKAGE,**values})
            changed['xml']=ET.tostring(tree,encoding='unicode')
            self.assertEqual(self.checker.check('translate_2108_home_ready_ui',changed)['status'],'false',kind)


if __name__=='__main__':unittest.main()
