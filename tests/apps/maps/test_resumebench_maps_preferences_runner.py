"""The new private UI reader runs outside Agent/flow control and never leaks."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.config import ConfigError, _ui_check_reference
from resumebench.core.runner import run_task
from resumebench.evaluation.apps.maps_preferences import PACKAGE, ACTIVITY, CALIBRATION
from tests.core.test_resumebench_runner import FakeAgent, FakeDevice


def evidence(unit):
    return {'schema_version':1,'source':'maps_preferences','package':PACKAGE,'calibration':CALIBRATION,
      'status':'ok','distance_units':unit,'original_page':'units','restored_page':'units','restored':True,
      'captures':[{'status':'ok','page':'units','directory':'private-only','xml_sha256':'0'*64,'distance_units':unit}],'actions':[],
      'evidence':{'units_dialog':{'selected':unit,'checked':{v:v==unit for v in ('automatic','miles','kilometers')}}}}

def rules():
    ui={key:{'activity':ACTIVITY,'package':PACKAGE,'conditions':[{'name':'page','equals':{'text':value}}]}
        for key,value in [('home_ui','start'),('entry','entry'),('handoff','handoff')]}
    ui['home']={'source':'maps_preferences','package':PACKAGE,'expected_units':'miles','ui_check':'home_ui'}
    ui['goal']={'source':'maps_preferences','package':PACKAGE,'expected_units':'kilometers'}
    return {'version':5,'checks':ui}

class Device(FakeDevice):
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw);self.event_callback=None
    def capture(self,*a,**kw):
        state=super().capture(*a,**kw);state['activity']=[ACTIVITY]
        state['xml']=state['xml'].replace('<node ', '<node package="'+PACKAGE+'" ')
        return state

class SpyChecker(Checker):
    def __init__(self): super().__init__(rules());self.states=[]
    def check(self,name,state):
        self.states.append((name,deepcopy(state)));return super().check(name,state)

class MapsPreferencesRunnerTests(unittest.TestCase):
    def test_version_gate_and_ui_only_entry(self):
        config=rules();config['version']=4
        with self.assertRaises(CheckConfigError):Checker(config)
        checker=Checker(rules())
        self.assertEqual(checker.required_evidence(['home','goal','entry']),{'maps_preferences'})
        with self.assertRaises(ConfigError):_ui_check_reference('home',checker,'entry')
        self.assertEqual(checker.check('goal',{})['provider_status'],'error')
        self.assertEqual(checker.check('goal',{'maps_preferences':evidence('miles')})['status'],'false')

    def test_reader_only_preflight_terminal_private_attribution_and_fresh_agent_input(self):
        task={'id':2011,'app':PACKAGE,'description':'Set distance units to kilometers.','rule_key':'goal',
              'environment':{'width':1080,'height':2400},'preparation':{'initial_check':'home'}}
        scenario={'id':'private','task_id':2011,'entry_check':'entry','flow_id':'private',
                  'prefix_max_decisions':2,'resume_max_decisions':2,'resume_checks':['goal']}
        flow={'timeout_seconds':30,'before_check':'entry','after_check':'handoff','initial_state':'entry',
              'max_transitions':1,'locators':{'units':{'by':'id','value':'private_target'}},
              'states':{'entry':{'check':'entry','action':{'op':'click','target':'units'},'next':'end'},
                        'end':{'check':'handoff','terminal':True}}}
        device=Device(transitions=['entry','handoff']);checker=SpyChecker()
        agent=FakeAgent([{'action':'tap','coords':[1,2]},{'action':'done'}]);read_states=[]
        def read(d,directory,*,deadline):
            self.assertIs(d,device);self.assertIn('private',Path(directory).parts)
            read_states.append(d.state)
            # A private collector capture and device event cannot become an
            # Agent observation/action even though they share one device.
            d.capture(Path(directory)/'private_reader')
            d.event_callback({'event':'private_reader_navigation'})
            return evidence('miles' if d.state=='start' else 'kilometers')
        with tempfile.TemporaryDirectory() as temp, patch('resumebench.evaluation.apps.maps_preferences.read_maps_preferences',side_effect=read) as mocked:
            result=run_task(task=task,mode='takeover',device=device,agent=agent,checker=checker,
              run_dir=Path(temp)/'run',scenario=scenario,flow=flow,preflight=True,settle_seconds=0)
            self.assertTrue(result['recovery_success'],result)
            self.assertEqual(mocked.call_count,2);self.assertEqual(read_states,['start','handoff'])
            self.assertEqual(result['counts']['agent_gui_actions'],1)
            self.assertEqual(result['counts']['takeover_actions'],1)
            events=[json.loads(x) for x in (Path(result['run_dir'])/'events.jsonl').read_text().splitlines()]
            private=[e for e in events if e['event']=='device_io' and e['data'].get('event')=='private_reader_navigation']
            self.assertEqual([(e['actor'],e['phase']) for e in private],[('evaluator','preflight'),('evaluator','resume')])
            for request in agent.requests:
                self.assertNotIn('maps_preferences',json.dumps(request));self.assertNotIn('private_reader',json.dumps(request))
                self.assertIn('/observations/',request['observation']['screenshot'])
            for name,state in checker.states:
                if name in ('entry','handoff'):self.assertNotIn('maps_preferences',state)

    def test_unrestored_preflight_stops_before_model(self):
        device=Device();agent=FakeAgent([])
        task={'id':2011,'app':PACKAGE,'description':'Set units','rule_key':'goal',
              'environment':{'width':1080,'height':2400},'preparation':{'initial_check':'home'}}
        bad=evidence('miles');bad['restored']=False
        with tempfile.TemporaryDirectory() as temp, patch('resumebench.evaluation.apps.maps_preferences.read_maps_preferences',return_value=bad):
            result=run_task(task=task,mode='no_takeover',device=device,agent=agent,checker=Checker(rules()),
              run_dir=Path(temp)/'run',preflight=True,settle_seconds=0)
        self.assertEqual(result['termination_reason'],'preflight_error');self.assertEqual(agent.requests,[])

if __name__=='__main__':unittest.main()
