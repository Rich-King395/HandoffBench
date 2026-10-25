"""Synthetic native MAI-Gym transport, protocol, history and Runner coverage."""
from copy import deepcopy
import base64
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from resumebench.agents.mai_gym import MAIGymAgent, parse_completion, map_mai_gym_action
from resumebench.models import api_method_mai_gym as api
from tests.agents.test_resumebench_ui_voyager_history import FakePNGDevice
from tests.core import test_resumebench_runner as fakes


def raw(action='system_button', **arguments):
    if action=='system_button':arguments.setdefault('button','back')
    return '<think>Synthetic own reasoning.</think>\n<tool_call>'+json.dumps(
        {'name':'mobile_use','arguments':{'action_type':action,**arguments}},ensure_ascii=False)+'</tool_call>'


def mapped(action='system_button', **arguments):
    return map_mai_gym_action(parse_completion(raw(action,**arguments))[0],(1080,2400))


class MAIGymProtocolTests(unittest.TestCase):
    def test_task_start_resets_native_history_without_model_or_device_io(self):
        from resumebench.core.agent_protocol import TaskStart
        agent=MAIGymAgent(api.MAIGymConfiguration(max_tokens=8192))
        agent._history=[{'image':'old','raw_response':raw()}]
        with patch.object(api,'request_action') as request:
            agent.on_task_start(TaskStart(1,'Goal',30))
        self.assertEqual(agent._history,[]);self.assertEqual(agent._goal,'Goal')
        request.assert_not_called()

    def test_pinned_template_rendering_public_apps_and_coordinate_goldens(self):
        self.assertEqual(hashlib.sha256(api.PROMPT_FILE.read_bytes()).hexdigest(),api.PROMPT_SHA256)
        prompt=api.system_prompt()
        self.assertIn('"Breezy Weather"',prompt);self.assertNotIn('MCP Tools',prompt)
        self.assertNotIn('{{ apps }}',prompt);self.assertEqual(len(api.AVAILABLE_APPS),18)
        self.assertEqual(mapped('click',coordinate=[999,999])['coords'],[1079,2399])
        self.assertEqual(mapped('click',coordinate=[500,500])['coords'],[540,1201])
        self.assertEqual(mapped('click',coordinate=['0','998.5'])['coords'],[0,2398])
        for bad in (-1,1000,True,float('inf'),'NaN',None):
            with self.subTest(bad=bad),self.assertRaises(ValueError):mapped('click',coordinate=[bad,0])

    def test_all_native_actions_and_official_terminal_and_menu_quirks(self):
        cases=[('click',{'coordinate':[1,2]},'tap'),('double_click',{'coordinate':[1,2]},'double_tap'),
               ('long_press',{'coordinate':[1,2]},'long_press'),
               ('drag',{'start_coordinate':[1,2],'end_coordinate':[998,900]},'drag'),
               ('type',{'text':'00123 中文 %s\nnext'},'append_text'),('open',{'text':'Google Maps'},'launch_app'),
               ('system_button',{'button':'enter'},'keyevent'),('system_button',{'button':'menu'},'home'),
               ('wait',{'waiting_time':'0.25'},'wait'),('ask_user',{'text':'Need information'},'fail'),
               ('terminate',{'status':'success'},'done'),('terminate',{'status':'failed'},'fail'),
               ('terminate',{'status':'failed','answer':''},'done'),('answer',{'text':'Reply'},'done')]
        for kind,args,expected in cases:
            with self.subTest(kind=kind,args=args):self.assertEqual(mapped(kind,**args)['action'],expected)
        self.assertEqual(mapped('terminate',status='failed',answer='')['reason'],'native_answer')
        self.assertEqual(mapped('ask_user',text='Need information')['reason'],'requires_user_input')
        self.assertEqual(mapped('wait',waiting_time='0.25')['seconds'],.25)
        self.assertEqual(mapped('open',text='Google Maps')['package'],'com.google.android.apps.maps')
        self.assertEqual(mapped('type',text='00123 中文 %s\nnext')['input_text'],'00123 中文 %s\nnext')

    def test_invalid_calls_are_not_repaired_or_executed(self):
        good=raw()
        bad=['',good+good,good+'trailing',good.replace('</tool_call>',''),
             raw('swipe',coordinate=[1,2]),raw('click'),raw('type',text=123),raw('open',text='unknown'),
             raw('system_button',button='unknown'),raw('wait',waiting_time='NaN'),raw('wait',waiting_time=True),
             raw('drag',start_coordinate=[0,0],end_coordinate=[0,0]),raw('terminate',status='maybe'),raw('terminate',status=[]),
             good.replace('"mobile_use"','"mcp_tool"'),
             '<tool_call>{"name":"mobile_use","arguments":{"action_type":"wait","action_type":"click"}}</tool_call>',
             '<tool_call>{"name":"mobile_use","arguments":{"action_type":"click","coordinate":[NaN,0]}}</tool_call>']
        for value in bad:
            with self.subTest(value=value),self.assertRaises((ValueError,TypeError)):map_mai_gym_action(parse_completion(value)[0],(1080,2400))
        self.assertEqual(parse_completion(good)[2],good)
        self.assertEqual(parse_completion(good.replace('<think>',''))[1],'Synthetic own reasoning.')
        self.assertEqual(parse_completion(good.split('\n',1)[1])[1],'')

    def test_window_boundaries_and_invalid_observations_keep_native_structure(self):
        for count,expected_images in [(0,1),(2,3),(9,10),(10,3),(17,10),(18,3),(29,6)]:
            history=[{'image':str(i),'raw_response':raw() if i!=1 else None} for i in range(count)]
            before=deepcopy(history);messages=api.build_messages('Original task',history,'current')
            images=[m for m in messages if isinstance(m['content'],list) and m['content'][0]['type']=='image_url']
            self.assertEqual(len(images),expected_images)
            self.assertEqual(messages[1],{'role':'user','content':[{'type':'text','text':'Original task'}]})
            self.assertEqual(len([m for m in messages if m['role']=='assistant']),count-(count>1))
            self.assertEqual(history,before)
            self.assertEqual(images[-1]['content'][0]['image_url']['url'],'data:image/png;base64,current')
        self.assertIn(api.HISTORY_IMAGE_PLACEHOLDER,str(api.build_messages('Goal',[{'image':'i','raw_response':raw()}]*10,'current')))

    def test_configuration_is_explicit_secret_free_and_validated_before_request(self):
        with patch.dict(os.environ,{},clear=True),patch.object(api,'ENV_FILE',Path('/nonexistent')),self.assertRaisesRegex(ValueError,'MAI_GYM_MAX_TOKENS'):
            api.validate_configuration()
        with patch.dict(os.environ,{'MAI_GYM_MAX_TOKENS':'8192','MAI_GYM_API_KEY':'synthetic-secret'},clear=True),patch.object(api,'ENV_FILE',Path('/nonexistent')):
            config=api.validate_configuration()
        self.assertEqual(config.model,'MAI-Gym-9B');self.assertEqual(config.timeout_seconds,600)
        self.assertNotIn('synthetic-secret',repr(config))
        for bad in ({'max_tokens':True},{'temperature':float('nan')},{'top_p':0},{'timeout_seconds':float('inf')},{'base_url':'http://user:pass@host/v1'}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):api.MAIGymConfiguration(**{'max_tokens':8192,**bad})
        with patch.object(api,'PROMPT_SHA256','changed'),self.assertRaises(ValueError):api.system_prompt()

    def test_real_sdk_native_text_request_reasoning_and_no_retries(self):
        import httpx
        from openai import OpenAI
        captured=[];status=[200]
        def handle(request):
            captured.append(json.loads(request.content))
            if status[0]!=200:return httpx.Response(503,json={'error':{'message':'private-error-body'}})
            return httpx.Response(200,json={'id':'synthetic','object':'chat.completion','created':1,'model':api.DEFAULT_MODEL,
                'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':raw().split('\n',1)[1],'reasoning_content':'Synthetic own reasoning.'}}]})
        def factory(**kwargs):
            self.assertEqual(kwargs['max_retries'],0)
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handle),trust_env=False),**kwargs)
        with tempfile.TemporaryDirectory() as directory,patch.object(api,'_openai_class',return_value=factory):
            p=Path(directory)/'screen.png';Image.new('RGB',(12,24)).save(p)
            result=api.request_action(p,'Goal',12,24,configuration=api.MAIGymConfiguration(max_tokens=8192,temperature=.2,top_p=.9))
            self.assertEqual(parse_completion(result)[1],'Synthetic own reasoning.')
            payload=captured[-1];self.assertEqual(payload['temperature'],.2);self.assertEqual(payload['top_p'],.9)
            self.assertEqual(payload['max_tokens'],8192)
            for field in ('tools','response_format','chat_template_kwargs'):self.assertNotIn(field,payload)
            self.assertEqual(base64.b64decode(payload['messages'][-1]['content'][0]['image_url']['url'].split(',',1)[1]),p.read_bytes())
            with self.assertRaises(ValueError):api.request_action(p,'Goal',11,24,configuration=api.MAIGymConfiguration(max_tokens=8192))
            status[0]=503
            with self.assertRaisesRegex(RuntimeError,'HTTP 503') as caught:api.request_action(p,'Goal',12,24,configuration=api.MAIGymConfiguration(max_tokens=8192))
        self.assertNotIn('private-error-body',str(caught.exception));self.assertEqual(len(captured),2)

    def test_reasoning_response_variants_and_server_tool_extraction_rejected(self):
        for source,key in [('message','reasoning'),('choice','analysis'),('root','reasoning_content')]:
            data={'choices':[{'message':{'content':[{'type':'text','text':raw().split('\n',1)[1]}]}}]}
            where={'message':data['choices'][0]['message'],'choice':data['choices'][0],'root':data}[source]
            where[key]='Reason'
            self.assertEqual(parse_completion(api.response_text(data))[1],'Reason')
        with self.assertRaises(ValueError):api.response_text({'choices':[{'message':{'tool_calls':[{}]}}]})
        for data in ({},{'choices':[]},{'choices':[{}]}):
            with self.assertRaises(RuntimeError):api.response_text(data)


class MAIGymRunnerTests(unittest.TestCase):
    setUp=fakes.RunnerTests.setUp
    run_case=fakes.RunnerTests.run_case

    def test_both_modes_share_thirty_decisions_invalid_retains_only_observation(self):
        for mode in ('no_takeover','takeover'):
            agent=MAIGymAgent(api.MAIGymConfiguration(max_tokens=8192))
            device=FakePNGDevice('start',['entry','handoff']) if mode=='takeover' else FakePNGDevice()
            with patch.object(api,'request_action',side_effect=['invalid']+[raw()]*29) as request:
                result=self.run_case(agent=agent,device=device,mode=mode,max_decisions=30,
                    checker=fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()))
            self.assertEqual(result['termination_reason'],'budget_exhausted');self.assertEqual(request.call_count,30)
            self.assertEqual(sum(result['counts']['decisions'].values()),30)
            self.assertEqual(result['counts']['agent_gui_actions'],29)
            self.assertEqual(len(request.call_args.kwargs['history']),29)
            self.assertIsNone(request.call_args.kwargs['history'][0]['raw_response'])
            if mode=='takeover':self.assertEqual(result['counts']['takeover_actions'],1)

    def test_takeover_retains_native_history_and_next_task_resets(self):
        agent=MAIGymAgent(api.MAIGymConfiguration(max_tokens=8192))
        with patch.object(api,'request_action',side_effect=[raw(),raw('terminate',status='success'),raw('terminate',status='success')]) as request:
            result=self.run_case(agent=agent,device=FakePNGDevice('start',['entry','handoff']),mode='takeover',
                checker=fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()))
            self.assertTrue(result['task_success'])
            self.assertEqual(request.call_args.kwargs['history'][0]['raw_response'],raw())
            self.run_case(agent=agent,device=FakePNGDevice(),checker=fakes.FakeChecker({('task_target','start'):'true'}))
        self.assertEqual(request.call_args.kwargs['history'],[])
