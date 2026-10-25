"""Shared GUI policy and explicit provider protocols, using offline transports."""
from __future__ import annotations

import base64
from contextlib import ExitStack, redirect_stdout
from copy import deepcopy
from dataclasses import fields
import hashlib
from importlib import import_module
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from resumebench.agents.cloud import map_image_pixel_action, parse_action
from resumebench.agents.qwen import QwenAgent
from resumebench.agents.deepseek import DeepSeekAgent
from resumebench.agents.openai import OpenAIAgent
from resumebench.agents.claude import ClaudeAgent
from resumebench.models import cloud_common
from resumebench.models.gui_policy import FRAMEWORK_VERSION, PROMPT_SHA256, shared_action_prompt
from tests.agents.test_resumebench_cloud_transport import completion, model_output_completion
from tests.paths import PROJECT_ROOT

AGENTS = (QwenAgent, DeepSeekAgent, OpenAIAgent, ClaudeAgent)
SECRET = "mock-test-secret"
REPLY = '{"action":"tap","coords":[500,500],"target":"Continue"}'
MODEL_SIZES = {QwenAgent: (768, 1696), DeepSeekAgent: (768, 1696),
               OpenAIAgent: (705, 1568), ClaudeAgent: (705, 1568)}
MAPPED_CENTER = {QwenAgent: [540, 1200], DeepSeekAgent: [703, 707],
                 OpenAIAgent: [765, 765], ClaudeAgent: [765, 765]}


def configuration(api):
    cls = next(getattr(api, name) for name in (
        "QwenConfiguration", "DeepSeekConfiguration", "OpenAIConfiguration", "ClaudeConfiguration"
    ) if hasattr(api, name))
    values = dict(api_key=SECRET, model="offline-model", base_url="https://offline.invalid/v1",
                  timeout_seconds=37, max_output_tokens=2048)
    if cls.__name__ != "QwenConfiguration":
        values.update(proxy_mode="direct", total_timeout_seconds=67)
    accepted = {field.name for field in fields(cls)}
    return cls(**{key: value for key, value in values.items() if key in accepted})


class GenericPolicyTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.image = self.directory / "screen.png"
        screenshot = Image.new("RGB", (1080, 2400), "white")
        screenshot.paste("blue", (0, 0, 540, 1200))
        screenshot.save(self.image)
        self.observation = dict(screenshot=str(self.image), width=1080, height=2400,
                                xml="PRIVATE_XML", phase="PRIVATE_PHASE",
                                takeover_actions=["PRIVATE_TAKEOVER"], checks="PRIVATE_CHECKS")
        self.history = [dict(action="tap", target=f"target-{i}", input_text=f"text-{i}",
                             thought="PRIVATE_THOUGHT", coords=[1, 2], takeover="PRIVATE_HISTORY")
                        for i in range(7)]
        self.goal = "Tap Continue in the current screen"

    def test_all_general_agents_import_and_describe_without_sdks_or_credentials(self):
        script = '''
import builtins, sys
original = builtins.__import__
def guarded(name, *args, **kwargs):
    if name.split('.')[0] in {'dotenv', 'openai', 'anthropic', 'httpx', 'dashscope'}:
        raise AssertionError('Optional network/credential dependency was imported')
    return original(name, *args, **kwargs)
builtins.__import__ = guarded
from resumebench.agents.qwen import QwenAgent
from resumebench.agents.deepseek import DeepSeekAgent
from resumebench.agents.openai import OpenAIAgent
from resumebench.agents.claude import ClaudeAgent
for cls in (QwenAgent, DeepSeekAgent, OpenAIAgent, ClaudeAgent):
    assert not cls().descriptor['configuration_validated']
'''
        result = subprocess.run([sys.executable, "-c", script], cwd=PROJECT_ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_shared_policy_metadata_and_explicit_protocols_separate_historical_runs(self):
        shared_keys = ("framework", "prompt_version", "prompt_sha256", "prompt_language",
                       "allowed_actions", "history_limit", "history_scope", "history_format", "image_overlay")
        descriptors = [cls().descriptor for cls in AGENTS]
        expected = {key: descriptors[0][key] for key in shared_keys}
        for cls, descriptor, version in zip(AGENTS, descriptors, (7, 4, 4, 5)):
            with self.subTest(agent=cls.name):
                self.assertEqual({key: descriptor[key] for key in shared_keys}, expected)
                self.assertEqual(descriptor["adapter_version"], version)
                self.assertEqual(descriptor["framework"], FRAMEWORK_VERSION)
                self.assertEqual(descriptor["framework"], "generic_gui_v3")
                self.assertEqual(descriptor["prompt_version"], 3)
                self.assertEqual(descriptor["prompt_sha256"], PROMPT_SHA256)
                self.assertEqual(descriptor["prompt_language"], "en")
                self.assertIsNone(descriptor["history_limit"])
                self.assertEqual(descriptor["history_scope"], "current_task_only_retained_across_takeover")
                self.assertTrue(cls.retain_full_public_history)
                self.assertFalse(descriptor["enable_thinking"])
                self.assertEqual(descriptor["max_output_tokens"],
                                 4096 if cls in (QwenAgent, DeepSeekAgent) else 2048)
        # GUI semantics are shared; provider transport limits remain explicit.
        self.assertEqual(descriptors[0]["max_retries"], 0)
        self.assertFalse(descriptors[0]["total_deadline_enforced"])
        self.assertEqual(descriptors[0]["output_constraint"], "compact_json_prompt_only")
        self.assertEqual(descriptors[1]["proxy_mode"], "direct")
        self.assertEqual(descriptors[0]["coordinate_space"], "normalized_1000")
        self.assertEqual(descriptors[0]["coordinate_bounds"], "0 <= x < 1000; 0 <= y < 1000")
        for descriptor in descriptors[1:]:
            self.assertEqual(descriptor["coordinate_space"], "image_pixels")
        self.assertEqual(descriptors[1]["message_order"], "text_then_image")
        self.assertEqual(descriptors[1]["output_constraint"], "json_object")
        self.assertNotEqual(descriptors[0]["protocol_sha256"], descriptors[1]["protocol_sha256"])
        self.assertEqual({descriptor["protocol_sha256"] for descriptor in descriptors[1:]},
                         {descriptors[1]["protocol_sha256"]})
        self.assertEqual({descriptor["protocol_version"] for descriptor in descriptors}, {1})
        for descriptor in (descriptors[0], *descriptors[2:]):
            self.assertEqual(descriptor["message_order"], "image_then_text")

    def test_effective_configs_freeze_once_and_own_history_retains_only_public_fields(self):
        for cls in AGENTS:
            api = import_module(cls.api_module)
            config = configuration(api)
            before = deepcopy(self.history)
            with self.subTest(agent=cls.name), \
                 patch.object(api, "validate_configuration", return_value=config) as validate, \
                 patch.object(api, "request_action", return_value=REPLY) as request:
                agent = cls()
                agent.validate()
                with patch.dict(os.environ, {f"{cls.name.upper()}_MODEL": "later-model"}):
                    self.assertEqual(agent.decide(self.observation, self.goal, self.history)["coords"], MAPPED_CENTER[cls])
                validate.assert_called_once_with()
                self.assertIs(request.call_args.kwargs["configuration"], config)
                self.assertEqual(agent.descriptor["model"], "offline-model")
                self.assertEqual(request.call_args.args[1:], (self.goal, *MODEL_SIZES[cls]))
                self.assertEqual(request.call_args.kwargs["history"], [
                    {key: entry[key] for key in ("action", "target", "input_text")}
                    for entry in self.history])
                self.assertEqual(self.history, before)
                self.assertNotIn("PRIVATE_", json.dumps(request.call_args.kwargs["history"]))
                audit = json.loads((self.directory / f"{cls.name}_coordinates.json").read_text())
                self.assertNotIn(SECRET, json.dumps(audit))

    def test_installed_sdk_wire_requests_preserve_policy_and_each_coordinate_protocol(self):
        from openai import AsyncOpenAI, OpenAI
        captured = {}
        decisions = {}
        for cls in AGENTS:
            api = import_module(cls.api_module)
            config = configuration(api)
            requests = []

            def respond(request):
                requests.append(request)
                if cls in (OpenAIAgent, ClaudeAgent):
                    body = completion(api, REPLY)
                else:
                    body = {"id": "offline", "object": "chat.completion", "created": 1,
                            "model": config.model, "choices": [{"index": 0, "finish_reason": "stop",
                            "message": {"role": "assistant", "content": REPLY}}]}
                return httpx.Response(200, json=body)

            def sync_factory(**kwargs):
                kwargs["http_client"] = httpx.Client(transport=httpx.MockTransport(respond), trust_env=False)
                return OpenAI(**kwargs)

            def async_factory(**kwargs):
                kwargs["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
                return AsyncOpenAI(**kwargs)

            with self.subTest(agent=cls.name), ExitStack() as stack:
                stack.enter_context(patch.object(api, "validate_configuration", return_value=config))
                stack.enter_context(patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")))
                stack.enter_context(redirect_stdout(io.StringIO()))
                if cls is QwenAgent:
                    stack.enter_context(patch("openai.OpenAI", side_effect=sync_factory))
                elif cls is DeepSeekAgent:
                    stack.enter_context(patch.object(api, "_openai_class", return_value=async_factory))
                else:
                    stack.enter_context(patch.object(cloud_common, "_http_client", side_effect=lambda _:
                        httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)))
                decisions[cls.name] = cls().decide(self.observation, self.goal, self.history)
            self.assertEqual(len(requests), 1)
            payload = json.loads(requests[0].content)
            if cls in (QwenAgent, DeepSeekAgent):
                self.assertEqual(payload["response_format"], {"type": "json_object"})
            else:
                self.assertNotIn("response_format", payload)
            self.assertNotIn("text", payload)
            self.assertEqual(payload.get("max_tokens", payload.get("max_output_tokens")), 2048)
            if cls is OpenAIAgent:
                content = payload["input"][0]["content"]
                self.assertEqual(content[0]["type"], "input_image")
                encoded = content[0]["image_url"].split(",", 1)[1]
                self.assertEqual(payload["reasoning"], {"effort": "none"})
            elif cls is ClaudeAgent:
                content = payload["messages"][0]["content"]
                self.assertEqual(content[0]["type"], "image")
                encoded = content[0]["source"]["data"]
                self.assertEqual(payload["thinking"], {"type": "disabled"})
            else:
                content = payload["messages"][0]["content"]
                image_index = 1 if cls is DeepSeekAgent else 0
                self.assertEqual(content[image_index]["type"], "image_url")
                encoded = content[image_index]["image_url"]["url"].split(",", 1)[1]
                if cls is QwenAgent:
                    self.assertFalse(payload["enable_thinking"])
                else:
                    self.assertEqual(payload["thinking"], {"type": "disabled"})
            self.assertEqual(len(content), 2)
            prompt = content[0 if cls is DeepSeekAgent else 1]["text"]
            image = base64.b64decode(encoded)
            self.assertTrue(prompt.startswith(shared_action_prompt(self.goal, self.history)))
            self.assertIn("normalized_1000" if cls is QwenAgent else "image_pixels", prompt)
            self.assertTrue(prompt.isascii())
            self.assertNotIn("PRIVATE_", prompt)
            self.assertIn("target-0", prompt)
            self.assertIn("target-1", prompt)
            self.assertIn("target-6", prompt)
            self.assertNotIn("coords", prompt.split("Your previous actions in this task", 1)[1].split("Choose exactly", 1)[0])
            with Image.open(io.BytesIO(image)) as received:
                self.assertEqual(received.size, MODEL_SIZES[cls])
            audit = json.loads((self.directory / f"{cls.name}_coordinates.json").read_text())
            self.assertEqual(audit["request_prompt_sha256"], hashlib.sha256(prompt.encode()).hexdigest())
            captured[cls.name] = prompt
        self.assertNotEqual(captured["qwen"], captured["deepseek"])
        for cls in AGENTS:
            self.assertEqual(decisions[cls.name],
                             {"action": "tap", "coords": MAPPED_CENTER[cls], "target": "Continue"})

    def test_valid_but_nonexecutable_api_completions_are_never_resampled(self):
        from openai import AsyncOpenAI, OpenAI
        for cls in AGENTS:
            api = import_module(cls.api_module)
            config = configuration(api)
            for kind, expected in (("empty", "EmptyCompletion"), ("refusal", "ModelRefusal"),
                                   ("truncated", "OutputTokenLimit")):
                requests = []

                def respond(request):
                    requests.append(request)
                    if cls in (OpenAIAgent, ClaudeAgent):
                        body = model_output_completion(api, kind)
                    else:
                        message = {"role": "assistant", "content": "" if kind == "empty" else REPLY}
                        if kind == "refusal":
                            message["refusal"] = "Model declined"
                        body = {"id": "offline", "object": "chat.completion", "created": 1,
                                "model": config.model, "choices": [{"index": 0,
                                "finish_reason": "length" if kind == "truncated" else "stop",
                                "message": message}]}
                    return httpx.Response(200, json=body)

                def sync_factory(**kwargs):
                    kwargs["http_client"] = httpx.Client(transport=httpx.MockTransport(respond), trust_env=False)
                    return OpenAI(**kwargs)

                def async_factory(**kwargs):
                    kwargs["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
                    return AsyncOpenAI(**kwargs)

                with self.subTest(agent=cls.name, kind=kind), ExitStack() as stack:
                    stack.enter_context(patch.object(api, "validate_configuration", return_value=config))
                    stack.enter_context(patch("socket.socket.connect", side_effect=AssertionError("Network forbidden")))
                    stack.enter_context(redirect_stdout(io.StringIO()))
                    if cls is QwenAgent:
                        stack.enter_context(patch("openai.OpenAI", side_effect=sync_factory))
                    elif cls is DeepSeekAgent:
                        stack.enter_context(patch.object(api, "_openai_class", return_value=async_factory))
                    else:
                        stack.enter_context(patch.object(cloud_common, "_http_client", side_effect=lambda _:
                            httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)))
                    self.assertIsNone(cls().decide(self.observation, self.goal, self.history))
                    self.assertEqual(len(requests), 1)
                    audit = json.loads((self.directory / f"{cls.name}_coordinates.json").read_text())
                    self.assertEqual(audit["validation"], {"valid": False, "reason": expected})
                    self.assertIsNone(audit["request_error"])
                    self.assertIsNone(audit["mapped_decision"])
                    self.assertEqual(audit["transport"]["attempts"], 1)
                    self.assertEqual(audit["transport"]["retries"], 0)

    def test_all_agents_reject_unadvertised_fields_ambiguous_json_and_invalid_actions(self):
        replies = [
            '{"action":"launch_app","app_name":"Settings"}',
            '{"action":"double_tap","coords":[100,100]}',
            '{"action":" TAP ","coords":[100,100]}',
            '{"action":"back","wait_seconds":0}',
            '{"action":"tap","coords":[100,100],"seconds":1}',
            '{"action":"wait","input_text":"extra"}',
            '{"action":"done","target":{"private":"secret"}}',
            '{"action":"done","thought":123}',
            '{"action":"swipe","coords":[0,10,20,30],"duration_ms":60001}',
            '{"action":"long_press","coords":[10,10],"duration_ms":true}',
            '{"action":"drag","coords":[0,10,20,30],"hold_ms":-1}',
            '{"action":"tap","coords":[1000,0]}',
            '{"action":"done","action":"back"}',
            '{"action":"wait","seconds":NaN}',
            'Result: {"action":"done"} or {"action":"back"}',
            '```json\n{"action":"done"}\n```\n```json\n{"action":"back"}\n```',
            '{"action":"tap","coords":[1,2]',
        ]
        for cls in AGENTS:
            api = import_module(cls.api_module)
            with patch.object(api, "validate_configuration", return_value=configuration(api)):
                agent = cls()
                for reply in replies:
                    with self.subTest(agent=cls.name, reply=reply), patch.object(api, "request_action", return_value=reply) as request:
                        self.assertIsNone(agent.decide(self.observation, self.goal, self.history))
                        request.assert_called_once()
                        audit = json.loads((self.directory / f"{cls.name}_coordinates.json").read_text())
                        self.assertFalse(audit["validation"]["valid"])
                        self.assertIsNone(audit["mapped_decision"])
                        self.assertIsNone(audit["request_error"])

    def test_shared_schema_keeps_supported_timing_and_optional_focus(self):
        examples = [dict(action="text", input_text="Public input"),
                    dict(action="text", coords=[], input_text="Public input"),
                    dict(action="wait", seconds=0.1), dict(action="done", coords=[]),
                    dict(action="long_press", coords=[100, 200], duration_ms=60000),
                    dict(action="swipe", coords=[0, 1, 2, 3], duration_ms=1),
                    dict(action="drag", coords=[0, 1, 2, 3], hold_ms=0, duration_ms=600)]
        for raw in examples:
            with self.subTest(action=raw):
                self.assertEqual(map_image_pixel_action(parse_action(json.dumps(raw)), (705, 1568), (705, 1568)), raw)


if __name__ == "__main__":
    unittest.main()
