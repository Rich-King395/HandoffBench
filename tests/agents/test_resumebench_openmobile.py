"""OpenMobile native session, parsing and budgets; synthetic model/device I/O."""
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from resumebench.agents.openmobile import OpenMobileAgent, parse_completion, map_openmobile_action
from resumebench.models import api_method_openmobile as api
from tests.agents.test_resumebench_ui_voyager_history import FakePNGDevice
from tests.core import test_resumebench_runner as fakes


def completion(action='system_button', **arguments):
    if action=='system_button':arguments.setdefault('button','Back')
    parts=['Thought: Synthetic reasoning.','<tool_call>','<function=mobile_use>']
    for key,value in dict(action=action,**arguments).items():
        value=json.dumps(value,ensure_ascii=False) if isinstance(value,(dict,list)) else str(value)
        parts.extend([f'<parameter={key}>',value,'</parameter>'])
    parts.extend(['</function>','</tool_call>'])
    return '\n'.join(parts)


def mapped(raw):
    return map_openmobile_action(parse_completion(raw)[0],(1080,2400))


class OpenMobileProtocolTests(unittest.TestCase):
    def test_pinned_prompt_and_original_coordinate_goldens(self):
        self.assertEqual(hashlib.sha256(api.system_prompt().encode()).hexdigest(),api.PROMPT_SHA256)
        self.assertEqual(mapped(completion('click',coordinate=[999,500.5]))['coords'],[1078,1201])
        self.assertEqual(mapped(completion('click',coordinate=[0,0]))['coords'],[0,0])
        for value in (-1,1000,True,float('inf'),'50'):
            with self.subTest(value=value),self.assertRaises(ValueError):mapped(completion('click',coordinate=[value,0]))

    def test_native_actions_and_explicit_compatibility_aliases(self):
        cases=[('click',{'coordinate':[100,200]},'tap'),('left_click',{'coordinate':[100,200]},'tap'),
               ('long_press',{'coordinate':[100,200],'time':1.25},'long_press'),
               ('swipe',{'coordinate':[0,0],'coordinate2':[999,999]},'swipe'),
               ('type',{'text':'00123 中文 %s\nnext'},'type_and_enter'),('wait',{'time':.5},'wait'),
               ('system_button',{'button':'Home'},'home'),('system_button',{'button':'Enter'},'keyevent'),
               ('system_button',{'button':'Menu'},'keyevent'),('terminate',{'status':'success'},'done'),
               ('terminate',{'status':'failure'},'fail'),('answer',{'text':'Synthetic answer'},'done'),
               ('open_app',{'text':'Google Maps'},'launch_app'),('key',{'text':'KEYCODE_ENTER'},'keyevent')]
        for action,args,kind in cases:
            with self.subTest(action=action,args=args):self.assertEqual(mapped(completion(action,**args))['action'],kind)
        self.assertEqual(mapped(completion('system_button',button='Menu'))['key'],'APP_SWITCH')
        self.assertEqual(mapped(completion('long_press',coordinate=[1,2],time=1.25))['duration_ms'],1250)
        self.assertEqual(mapped(completion('answer',text='Reply'))['reason'],'native_answer')
        self.assertFalse(OpenMobileAgent().descriptor['continuous_drag_supported'])

    def test_numeric_ids_multiline_and_literal_words_stay_text(self):
        for value in ('001234','123456','NaN','null','true','line one\nline two','中文 (x)|%s',''):
            with self.subTest(value=value):self.assertEqual(mapped(completion('type',text=value))['input_text'],value)
        for value in (True,0,-1,'NaN','Infinity',61):
            with self.subTest(time=value),self.assertRaises(ValueError):mapped(completion('wait',time=value))
        with self.assertRaises(ValueError):mapped(completion('long_press',coordinate=[1,2],time=.0001))

    def test_duplicate_multi_call_unknown_and_malformed_are_not_guessed(self):
        good=completion()
        cases=['',good+good,good+'trailing',good.replace('</tool_call>',''),
               good.replace('<parameter=button>','<parameter=action>'),
               good.replace('<function=mobile_use>','<function=other>'),
               completion('click'),completion('drag',coordinate=[1,2],coordinate2=[3,4]),
               completion('terminate',status='maybe'),completion('system_button',button='unknown'),
               '<tool_call>{"name":"mobile_use","arguments":{"action":"wait","action":"click"}}</tool_call>',
               '<tool_call><function=mobile_use><parameter=action>wait</parameter>unparsed</function></tool_call>']
        for raw in cases:
            with self.subTest(raw=raw),self.assertRaises(ValueError):mapped(raw)

    def test_xml_json_and_sdk_envelopes_preserve_single_native_action(self):
        xml=completion('type',text='00123')
        native={'content':'Thought: Synthetic reasoning.','reasoning':'','tool_calls':[
            {'name':'mobile_use','arguments':'{"action":"type","text":"00123"}'}]}
        self.assertEqual(mapped(xml),mapped(native))
        compatible='Thought: Synthetic reasoning.\n<tool_call>{"name":"mobile_use","arguments":{"action":"type","text":"00123"}}</tool_call>'
        self.assertEqual(mapped(xml),mapped(compatible))
        self.assertEqual(parse_completion(xml)[2],xml)
        reasoning=completion().replace('Thought: Synthetic reasoning.','<think>Synthetic reasoning.</think>')
        self.assertEqual(parse_completion(reasoning)[2],completion())
        with self.assertRaises(ValueError):parse_completion({**native,'tool_calls':native['tool_calls']*2})
        with self.assertRaises(ValueError):parse_completion({**native,'content':xml})
        # Missing Thought uses the final native parser without another request.
        self.assertEqual(mapped(completion().split('\n',1)[1])['action'],'back')

    def test_native_session_roles_task_once_and_three_total_images(self):
        history=[{'image':f'encoded-{i}','raw_response':completion()} for i in range(6)]
        original=deepcopy(history);messages=api.build_messages('goal {literal}',history,'current')
        self.assertEqual([m['role'] for m in messages],['system','user']+['assistant','tool']*6)
        self.assertEqual(sum('The user query:' in str(m['content']) for m in messages),1)
        slots=[messages[1]]+[m for m in messages if m['role']=='tool']
        images=[p for m in messages if isinstance(m['content'],list) for p in m['content'] if p['type']=='image_url']
        self.assertEqual(len(images),3)
        self.assertEqual([p['image_url']['url'] for p in images],['data:image/png;base64,encoded-4','data:image/png;base64,encoded-5','data:image/png;base64,current'])
        self.assertEqual(slots[0]['content'][-1]['text'],'This screenshot has been collapsed.')
        self.assertEqual([m['tool_call_id'] for m in messages if m['role']=='tool'],[f'mobile_use_{i}' for i in range(1,7)])
        self.assertEqual([m['content'] for m in messages if m['role']=='assistant'],[completion()]*6)
        self.assertEqual(history,original)

    def test_configuration_requires_explicit_output_limit_and_is_secret_free(self):
        with patch.dict(os.environ,{},clear=True),patch.object(api,'ENV_FILE',Path('/nonexistent')),self.assertRaisesRegex(ValueError,'OPENMOBILE_MAX_TOKENS'):
            api.validate_configuration()
        with patch.dict(os.environ,{'OPENMOBILE_MAX_TOKENS':'8192','OPENMOBILE_API_KEY':'synthetic-secret'},clear=True),patch.object(api,'ENV_FILE',Path('/nonexistent')):
            config=api.validate_configuration()
        self.assertEqual(config.max_tokens,8192);self.assertEqual(config.timeout_seconds,300)
        self.assertNotIn('synthetic-secret',repr(config))
        for bad in ({'max_tokens':True},{'timeout_seconds':float('nan')},{'base_url':'http://user:pass@host/v1'}):
            with self.subTest(bad=bad),self.assertRaises(ValueError):api.OpenMobileConfiguration(**dict({'max_tokens':8192},**bad))
        with patch.object(api,'PROMPT_SHA256','changed'),self.assertRaises(ValueError):api.system_prompt()

    def test_real_sdk_request_and_failures_have_no_retries(self):
        import httpx
        from openai import OpenAI
        captured=[];status=[200]
        def handle(request):
            captured.append(json.loads(request.content))
            if status[0]!=200:return httpx.Response(503,json={'error':{'message':'private-error-body'}})
            return httpx.Response(200,json={'id':'synthetic','object':'chat.completion','created':1,'model':api.DEFAULT_MODEL,
                'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant','content':completion()}}]})
        def factory(**kwargs):
            self.assertEqual(kwargs['max_retries'],0)
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handle),trust_env=False),**kwargs)
        with tempfile.TemporaryDirectory() as directory,patch.object(api,'_openai_class',return_value=factory):
            p=Path(directory)/'screen.png';Image.new('RGB',(12,24)).save(p)
            result=api.request_action(p,'Goal',12,24,configuration=api.OpenMobileConfiguration(max_tokens=8192))
            self.assertEqual(mapped(result)['action'],'back')
            payload=captured[-1]
            self.assertEqual(payload['temperature'],0);self.assertEqual(payload['max_tokens'],8192)
            self.assertEqual(payload['chat_template_kwargs'],{'enable_thinking':False})
            self.assertNotIn('tools',payload);self.assertNotIn('response_format',payload)
            import base64
            self.assertEqual(base64.b64decode(payload['messages'][1]['content'][1]['image_url']['url'].split(',',1)[1]),p.read_bytes())
            with self.assertRaises(ValueError):api.request_action(p,'Goal',11,24,configuration=api.OpenMobileConfiguration(max_tokens=8192))
            status[0]=503
            with self.assertRaisesRegex(RuntimeError,'HTTP 503') as caught:api.request_action(p,'Goal',12,24,configuration=api.OpenMobileConfiguration(max_tokens=8192))
        self.assertNotIn('private-error-body',str(caught.exception));self.assertEqual(len(captured),2)


class OpenMobileRunnerTests(unittest.TestCase):
    setUp=fakes.RunnerTests.setUp
    run_case=fakes.RunnerTests.run_case

    def test_both_modes_share_thirty_decisions_invalid_output_costs_one(self):
        for mode in ('no_takeover','takeover'):
            agent=OpenMobileAgent(api.OpenMobileConfiguration(max_tokens=8192))
            device=FakePNGDevice('start',['entry','handoff']) if mode=='takeover' else FakePNGDevice()
            with patch.object(api,'request_action',side_effect=['invalid']+[completion()]*29) as request:
                result=self.run_case(agent=agent,device=device,mode=mode,max_decisions=30,
                    checker=fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()))
            self.assertEqual(result['termination_reason'],'budget_exhausted')
            self.assertEqual(sum(result['counts']['decisions'].values()),30)
            self.assertEqual(request.call_count,30);self.assertEqual(result['counts']['agent_gui_actions'],29)
            self.assertEqual(len(request.call_args.kwargs['history']),28)
            if mode=='takeover':self.assertEqual(result['counts']['takeover_actions'],1)

    def test_takeover_retains_native_history_and_new_task_resets(self):
        agent=OpenMobileAgent(api.OpenMobileConfiguration(max_tokens=8192))
        with patch.object(api,'request_action',side_effect=[completion(),completion('terminate',status='success'),completion('terminate',status='success')]) as request:
            result=self.run_case(agent=agent,device=FakePNGDevice('start',['entry','handoff']),mode='takeover',
                checker=fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()))
            self.assertTrue(result['task_success'])
            self.assertEqual(request.call_args_list[1].kwargs['history'][0]['raw_response'],completion())
            self.run_case(agent=agent,device=FakePNGDevice(),checker=fakes.FakeChecker({('task_target','start'):'true'}))
        self.assertEqual(request.call_args.kwargs['history'],[])
