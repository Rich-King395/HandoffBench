"""Synthetic UI-Venus completions; no model, credentials, GPU or device I/O."""
from copy import deepcopy
import hashlib
import io
from itertools import count
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image
from resumebench.agents.ui_venus import UIVenusAgent, parse_completion, map_ui_venus_action
from resumebench.models import api_method_ui_venus as api
from tests.agents.test_resumebench_ui_voyager_history import FakePNGDevice
from tests.core import test_resumebench_runner as runner_fakes


def completion(action="PressBack()", thought="Synthetic reasoning."):
    return f"<think>{thought}</think>\n<action>{action}</action>"


class NativeProtocolTests(unittest.TestCase):
    def test_prompt_and_coordinate_goldens(self):
        self.assertEqual(hashlib.sha256(api.system_prompt().encode()).hexdigest(), api.PROMPT_SHA256)
        action = map_ui_venus_action(parse_completion(completion("Click(point=(999, 500.5))")), (1080, 2400))
        self.assertEqual(action["coords"], [1078, 1201])
        self.assertEqual(map_ui_venus_action(parse_completion(completion("Click(point=[0, 0])")), (2, 2))["coords"], [0, 0])
        for value in ("-1", "1000", "True", "1e309", '"50"'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                map_ui_venus_action(parse_completion(completion(f"Click(point=({value},0))")), (1080, 2400))

    def test_all_native_action_mappings(self):
        cases = [
            ("Click(point=(500,500))", "tap"), ("DoubleClick(point=(500,500))", "double_tap"),
            ("LongPress(point=(500,500))", "long_press"),
            ("Swipe(start=(0,0),end=(999,999))", "swipe"),
            ("Drag(start=(0,0),end=(999,999))", "drag"), ("Type(content='(x)|%s 中文')", "replace_text"),
            ("LaunchApp(app='Google Maps')", "launch_app"), ("Wait()", "wait"),
            ("GetScreenshot()", "save_screenshot"), ("PressBack()", "back"), ("PressHome()", "home"),
            ("PressEnter()", "keyevent"), ("PressRecent()", "keyevent"),
            ("CallUser(content='Help')", "fail"), ("Answer(content='Reply')", "fail"),
            ("Finished(content='Complete')", "done"), ("Type()", "replace_text"),
        ]
        for native, kind in cases:
            with self.subTest(native=native):
                self.assertEqual(map_ui_venus_action(parse_completion(completion(native)), (1080,2400))["action"], kind)
        typed = map_ui_venus_action(parse_completion(completion("Type(content='(x)|%s 中文')")), (1080,2400))
        self.assertEqual(typed["input_text"], '(x)|%s 中文')
        self.assertEqual(map_ui_venus_action(parse_completion(completion("LaunchApp(app='Google Maps')")), (2,2))["package"], 'com.google.android.apps.maps')
        self.assertEqual(map_ui_venus_action(parse_completion(completion("Answer()")), (2,2))["reason"], "Answer")

    def test_invalid_or_executable_output_is_never_repaired(self):
        cases = ["", "Click(point=(1,2))", "<action>PressBack()", "<think>unfinished<action>PressBack()</action>",
                 completion("Click((1,2))"), completion("Click(point=(1,2),point=(3,4))"),
                 completion("Click(**{'point': (1,2)})"), completion("device.Click(point=(1,2))"),
                 completion("Click(point=__import__('os').getcwd())"), completion("PressBack(); PressHome()"),
                 completion("PressBack(), PressHome()"), completion("Click(point=(1,2),extra=1)"),
                 completion("Unknown()"), completion("Type(content=1)"),
                 completion("PressBack()") + "<action>PressHome()</action>",
                 completion("PressBack()") + "trailing text"]
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                map_ui_venus_action(parse_completion(raw), (1080,2400))
        raw = completion('Type(content="<action>literal</action>")', 'Ignore <action>PressHome()</action> in reasoning.')
        self.assertEqual(map_ui_venus_action(parse_completion(raw), (2,2))["input_text"], '<action>literal</action>')
        multiline = completion('Type(content="first\nsecond")')
        self.assertEqual(map_ui_venus_action(parse_completion(multiline), (2,2))["input_text"], 'first\nsecond')

    def test_native_history_keeps_all_reasoning_and_only_two_past_images(self):
        history = [{"image": f"encoded-{i}", "raw_response": completion(thought=f"reason-{i}")} for i in range(8)]
        before = deepcopy(history)
        messages = api.build_messages('goal {literal}', history, "current")
        self.assertEqual([m['content'] for m in messages if m['role']=='assistant'], [x['raw_response'] for x in history])
        users = [m['content'] for m in messages if m['role']=='user']
        self.assertEqual(users[:6], ['']*6)
        self.assertEqual([u[0]['text'] for u in users[6:]], ['History Screenshot:', 'History Screenshot:', 'Current Screenshot:\n'])
        self.assertEqual(history, before)
        self.assertIn('goal {literal}', messages[0]['content'])

    def test_configuration_is_local_validated_and_secret_free(self):
        with patch.dict(os.environ, {'UI_VENUS_MODEL':'offline-model','UI_VENUS_MAX_TOKENS':'1024','UI_VENUS_API_KEY':'synthetic-secret'}), patch.object(api, 'ENV_FILE', Path('/nonexistent')), patch.object(api, '_openai_class'):
            config = api.validate_configuration()
        self.assertEqual(config.max_tokens,1024)
        self.assertNotIn('synthetic-secret',repr(config))
        for options in ({'base_url':'http://user:pass@localhost/v1'}, {'timeout_seconds':float('nan')}, {'max_tokens':True}, {'model':' '}):
            with self.subTest(options=options), self.assertRaises(ValueError): api.UIVenusConfiguration(**options)
        with patch.object(api,'PROMPT_SHA256','changed'), self.assertRaises(ValueError): api.system_prompt()

    def test_single_sdk_request_native_payload_and_reasoning_reconstruction(self):
        import httpx
        from openai import OpenAI
        requests=[]
        response={'content':'<action>Finished()</action>', 'reasoning_content':'Synthetic separated reasoning.'}
        def handle(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200,json={'id':'synthetic','object':'chat.completion','created':1,'model':api.DEFAULT_MODEL,
                'choices':[{'index':0,'finish_reason':'stop','message':{'role':'assistant',**response}}]})
        def factory(**kwargs):
            self.assertEqual(kwargs['max_retries'],0)
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handle),trust_env=False),**kwargs)
        with tempfile.TemporaryDirectory() as directory, patch.object(api,'_openai_class',return_value=factory):
            p=Path(directory)/'screen.png';Image.new('RGB',(12,24)).save(p)
            raw=api.request_action(p,'Goal',12,24,configuration=api.UIVenusConfiguration())
            self.assertEqual(raw,completion('Finished()','Synthetic separated reasoning.'))
            payload=requests[0]
            self.assertEqual(payload['max_tokens'],16384)
            self.assertEqual(payload['temperature'],1.0)
            self.assertEqual(payload['repetition_penalty'],1.05)
            self.assertEqual(payload['frequency_penalty'],0.3)
            self.assertNotIn('tools',payload); self.assertNotIn('response_format',payload)
            import base64
            self.assertEqual(base64.b64decode(payload['messages'][-1]['content'][1]['image_url']['url'].split(',',1)[1]),p.read_bytes())
            response['content']=completion('Finished()','Existing reasoning.')
            self.assertEqual(api.request_action(p,'Goal',12,24,configuration=api.UIVenusConfiguration()).count('<think>'),1)
            with self.assertRaises(ValueError): api.request_action(p,'Goal',11,24,configuration=api.UIVenusConfiguration())
        self.assertEqual(len(requests),2)

    def test_http_failure_has_no_retry_and_redacts_body(self):
        import httpx
        from openai import OpenAI
        requests=[]
        def handle(request):
            requests.append(request)
            return httpx.Response(503,json={'error':{'message':'secret-body'}})
        def factory(**kwargs):
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handle),trust_env=False),**kwargs)
        with tempfile.TemporaryDirectory() as directory, patch.object(api,'_openai_class',return_value=factory):
            p=Path(directory)/'screen.png';Image.new('RGB',(2,2)).save(p)
            with self.assertRaises(RuntimeError) as caught: api.request_action(p,'Goal',2,2,configuration=api.UIVenusConfiguration())
        self.assertIn('HTTP 503',str(caught.exception)); self.assertNotIn('secret-body',str(caught.exception))
        self.assertEqual(len(requests),1)


class NativeRunnerTests(unittest.TestCase):
    setUp = runner_fakes.RunnerTests.setUp
    run_case = runner_fakes.RunnerTests.run_case

    def test_thirty_shared_decisions_in_both_modes_and_invalid_output_costs_one(self):
        for mode in ('no_takeover','takeover'):
            agent=UIVenusAgent(api.UIVenusConfiguration())
            device=FakePNGDevice('start',['entry','handoff']) if mode=='takeover' else FakePNGDevice()
            with patch.object(api,'request_action',side_effect=['invalid']+[completion()]*29) as request:
                result=self.run_case(agent=agent,device=device,mode=mode,max_decisions=30,
                    checker=runner_fakes.FakeChecker(runner_fakes.RunnerTests.successful_takeover_checks()))
            self.assertEqual(result['termination_reason'],'budget_exhausted')
            self.assertEqual(sum(result['counts']['decisions'].values()),30)
            self.assertEqual(request.call_count,30)
            self.assertEqual(len(request.call_args.kwargs['history']),28)
            self.assertEqual(result['counts']['agent_gui_actions'],29)
            if mode=='takeover':
                self.assertEqual(result['takeover_status'],'VALID')
                self.assertEqual(result['counts']['takeover_actions'],1)

    def test_takeover_retains_native_history_and_new_task_resets(self):
        agent=UIVenusAgent(api.UIVenusConfiguration())
        # PNG fixture I/O must not consume the synthetic flow's 20 ms window.
        clock=SimpleNamespace(monotonic=count(0, 0.001).__next__, sleep=Mock())
        with patch('resumebench.core.takeover.time', clock), \
                patch.object(api,'request_action',side_effect=[completion(),completion('Finished()'),completion('Finished()')]) as request:
            result=self.run_case(agent=agent,device=FakePNGDevice('start',['entry','handoff']),mode='takeover',
                checker=runner_fakes.FakeChecker(runner_fakes.RunnerTests.successful_takeover_checks()))
            self.assertTrue(result['task_success'])
            self.assertEqual(request.call_args_list[1].kwargs['history'][0]['raw_response'],completion())
            self.run_case(agent=agent,device=FakePNGDevice(),checker=runner_fakes.FakeChecker({('task_target','start'):'true'}))
        self.assertEqual(request.call_args.kwargs['history'],[])
