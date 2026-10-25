"""General local VLM wire, image, parsing and error contracts; no live services."""
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
from importlib import import_module
import base64
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from resumebench.models import cloud_common


CASES = (("qwen35", "Qwen35Agent", "Qwen35Configuration", "QWEN35"),
         ("lfm25_vl", "LFM25VLAgent", "LFM25VLConfiguration", "LFM25_VL"))


def completion(content='{"action":"done"}', *, finish="stop", **message):
    return {"usage": {"prompt_tokens": 10, "completion_tokens": 3, "total_tokens": 13},
            "choices": [{"finish_reason": finish, "message": {
        "role": "assistant", "content": content, **message}}]}


class LocalVLMTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.image = Path(directory.name) / "screen.png"
        Image.new("RGB", (1080, 2400), (32, 64, 96)).save(self.image)
        self.requests = []

    def cases(self):
        for name, class_name, configuration_name, prefix in CASES:
            api = import_module("resumebench.models.api_method_" + name)
            cls = getattr(import_module("resumebench.agents." + name), class_name)
            yield name, api, cls, getattr(api, configuration_name), prefix

    @contextmanager
    def transport(self, handler):
        def record(request):
            self.requests.append(request)
            return handler(request)
        def client(_configuration):
            return httpx.AsyncClient(transport=httpx.MockTransport(record), trust_env=False)
        with patch.object(cloud_common, "_http_client", side_effect=client), redirect_stdout(io.StringIO()):
            yield

    def test_defaults_and_overrides_do_not_require_commercial_credentials(self):
        for name, api, cls, configuration_class, prefix in self.cases():
            with self.subTest(model=name), patch.dict(os.environ, {}, clear=True), \
                    patch("dotenv.load_dotenv"):
                agent = cls()
                self.assertFalse(agent.descriptor["configuration_validated"])
                cfg = api.validate_configuration()
                self.assertEqual(cfg, configuration_class())
                self.assertEqual((cfg.api_key, cfg.proxy_mode, cfg.max_connection_retries), ("EMPTY", "direct", 0))
                with patch.dict(os.environ, {prefix + "_MODEL": "local-alias", prefix + "_BASE_URL": "http://localhost:9999/v1/",
                                            prefix + "_MAX_OUTPUT_TOKENS": "512"}):
                    cfg = api.validate_configuration()
                    self.assertEqual((cfg.model, cfg.base_url, cfg.max_output_tokens),
                                     ("local-alias", "http://localhost:9999/v1", 512))
                for field, value in (("TIMEOUT_SECONDS", "nan"), ("MAX_OUTPUT_TOKENS", "0"),
                                     ("BASE_URL", "http://user:secret@localhost/v1")):
                    with patch.dict(os.environ, {prefix + "_" + field: value}), self.assertRaises(ValueError):
                        api.validate_configuration()

    def test_wire_preserves_image_and_model_specific_generation_parameters(self):
        history = [{"action": "tap", "target": "own", "PRIVATE": "PRIVATE_SENTINEL"}]
        for name, api, cls, configuration_class, _ in self.cases():
            with self.subTest(model=name):
                agent = cls()
                agent._configuration = configuration_class()
                with self.transport(lambda request: httpx.Response(200, json=completion(
                        '{"action":"tap","coords":[1079,2399]}'))):
                    action = agent.decide({"screenshot": str(self.image), "width": 1080, "height": 2400},
                                          "Tap the visible control", history)
                self.assertEqual(action["coords"], [1079, 2399])
                request = self.requests[-1]
                body = json.loads(request.content)
                self.assertEqual(str(request.url), api.DEFAULT_BASE_URL + "/chat/completions")
                self.assertEqual(body["model"], api.DEFAULT_MODEL)
                self.assertEqual(body["max_tokens"], 2048)
                self.assertFalse(body["stream"])
                for key, value in api.SAMPLING.items():
                    self.assertEqual(body[key], value)
                self.assertNotIn("tools", body)
                self.assertNotIn("response_format", body)
                content = body["messages"][0]["content"]
                self.assertEqual([item["type"] for item in content], ["image_url", "text"])
                self.assertEqual(base64.b64decode(content[0]["image_url"]["url"].split(",", 1)[1]),
                                 self.image.read_bytes())
                prompt = content[1]["text"]
                self.assertIn("1080 pixels wide", prompt)
                self.assertIn("2400 pixels high", prompt)
                self.assertIn('"target": "own"', prompt)
                self.assertNotIn("PRIVATE_SENTINEL", prompt)
                self.assertEqual(agent.descriptor["generation_parameters"], api.SAMPLING)
                self.assertEqual(agent.descriptor["max_retries"], 0)
                self.assertEqual(agent.descriptor["gui_action_schema_owner"], "benchmark_generic_gui")
                if name == "qwen35":
                    self.assertIs(body["chat_template_kwargs"]["enable_thinking"], False)
                else:
                    self.assertNotIn("chat_template_kwargs", body)

    def test_actions_are_strict_and_complete_gui_policy_is_executable(self):
        actions = [{"action": "tap", "coords": [1079, 2399]},
                   {"action": "text", "input_text": "EMPTY", "coords": []},
                   {"action": "text", "input_text": "sample", "coords": []},
                   {"action": "swipe", "coords": [1, 2, 3, 4]},
                   {"action": "drag", "coords": [1, 2, 3, 4]},
                   {"action": "long_press", "coords": [1, 2]},
                   *({"action": name} for name in ("back", "home", "wait", "done"))]
        invalid = ['{"action":"tap","coords":[1080,0]}', '{"action":"tap","coords":[1.5,2]}',
                   '{"action":"tap","coords":[1,2],"x":0}', '{"action":"done"} {"action":"done"}',
                   '{"action":"tap","action":"done"}', '{"action":"tap","coords":[NaN,2]}']
        for name, _api, cls, configuration_class, _ in self.cases():
            for raw in [json.dumps(action) for action in actions] + invalid:
                with self.subTest(model=name, raw=raw):
                    agent = cls(); agent._configuration = configuration_class()
                    before = len(self.requests)
                    with self.transport(lambda request: httpx.Response(200, json=completion(raw))):
                        action = agent.decide({"screenshot": str(self.image), "width": 1080, "height": 2400},
                                              "Complete the task", [])
                    self.assertEqual(len(self.requests) - before, 1)
                    if raw in invalid:
                        self.assertIsNone(action)
                    else:
                        self.assertEqual(action["action"], json.loads(raw)["action"])
                        if action["action"] == "text":
                            self.assertEqual(action["input_text"], json.loads(raw)["input_text"])

    def test_nonexecuting_outputs_are_countable_and_never_retried(self):
        bodies = [completion("", reasoning_content='{"action":"done"}'),
                  completion('{"action":"done"}', finish="length"),
                  completion(finish="content_filter"), completion(refusal="Cannot comply"),
                  completion(tool_calls=[{"function": {"name": "tap"}}])]
        for name, api, _cls, configuration_class, _ in self.cases():
            for body in bodies:
                stats = {}; before = len(self.requests)
                with self.subTest(model=name, body=body), self.transport(
                        lambda request: httpx.Response(200, json=body)):
                    self.assertIsNone(api.request_action(self.image, "Task", 1080, 2400,
                                      configuration=configuration_class(), transport_stats=stats))
                self.assertEqual((stats["attempts"], stats["retries"]), (1, 0))
                self.assertEqual(len(self.requests) - before, 1)
                self.assertIn("model_output_status", stats)
                self.assertEqual(stats["usage"], {"input_tokens": 10, "output_tokens": 3, "total_tokens": 13})

    def test_transport_failure_and_total_deadline_do_not_retry_or_leak(self):
        import asyncio
        for name, api, _cls, configuration_class, _ in self.cases():
            async def slow(request):
                await asyncio.sleep(0.1)
                return httpx.Response(200, json=completion())
            handlers = [lambda request: (_ for _ in ()).throw(httpx.ConnectError("private detail", request=request)),
                        lambda request: httpx.Response(503, text="private detail"), slow]
            for handler in handlers:
                stats = {}; before = len(self.requests)
                with self.subTest(model=name, handler=handler), self.transport(handler):
                    with self.assertRaises(cloud_common.CloudAPIError) as caught:
                        api.request_action(self.image, "Task", 1080, 2400,
                            configuration=replace(configuration_class(), total_timeout_seconds=0.02), transport_stats=stats)
                self.assertEqual(len(self.requests) - before, 1)
                self.assertEqual((stats["attempts"], stats["retries"]), (1, 0))
                self.assertNotIn("private detail", str(caught.exception) + json.dumps(stats))


if __name__ == "__main__":
    unittest.main()
