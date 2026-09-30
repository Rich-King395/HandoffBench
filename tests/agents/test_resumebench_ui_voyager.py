"""Offline native-protocol, request isolation and real-SDK wire tests."""

from tests.paths import PROJECT_ROOT
import base64
from copy import deepcopy
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

from resumebench.models import api_method_ui_voyager as api
from resumebench.agents.ui_voyager import UIVoyagerAgent, map_mobile_use_action, parse_tool_call


ROOT = PROJECT_ROOT


def call(action, **arguments):
    return {"name": "mobile_use", "arguments": {"action": action, **arguments}}


def completion(action, **arguments):
    return ('Thought: The control is visible.\nAction: Tap the requested control.\n<tool_call>\n'
            + json.dumps(call(action, **arguments)) + '\n</tool_call>')


class UIVoyagerProtocolTests(unittest.TestCase):
    def test_closed_pixel_mapping_handles_midpoints_and_both_endpoints(self):
        for size, coordinate, expected in (
            ((1080, 2400), [0, 0], [0, 0]),
            ((1080, 2400), [999, 999], [1079, 2399]),
            ((1080, 2400), [500, 500], [540, 1201]),
            ((2400, 1080), [499, 500], [1198, 540]),
            ((333, 777), [250, 750], [83, 583]),
            ((1, 1), [999, 999], [0, 0]),
        ):
            with self.subTest(size=size, coordinate=coordinate):
                raw = call("click", coordinate=coordinate)
                before = deepcopy(raw)
                self.assertEqual(map_mobile_use_action(raw, size), {"action": "tap", "coords": expected})
                self.assertEqual(raw, before)
        # An explicit adaptation, not the upstream off-screen 999 -> width.
        self.assertNotEqual(map_mobile_use_action(call("click", coordinate=[999, 999]),
                                                (1080, 2400))["coords"], [1080, 2400])

    def test_swipe_maps_four_axes_without_swapping_or_clipping(self):
        raw = call("swipe", coordinate=[999, 250], coordinate2=[0, 750])
        self.assertEqual(map_mobile_use_action(raw, (1080, 2400)),
                         {"action": "swipe", "coords": [1079, 600, 0, 1801]})

    def test_invalid_coordinate_shapes_and_values_are_rejected_unchanged(self):
        for coordinates in (None, "[500,500]", (500, 500), [], [1], [1, 2, 3],
                            [-1, 0], [1000, 999], [999, 1000], [True, 1], [1, False],
                            [500.0, 500], [500, 1.5], [float("nan"), 1], [1, float("inf")]):
            with self.subTest(coordinates=coordinates):
                raw = call("click", coordinate=coordinates)
                before = repr(raw)
                with self.assertRaises(ValueError):
                    map_mobile_use_action(raw, (1080, 2400))
                self.assertEqual(repr(raw), before)
        for size in ((0, 100), (100, True), (1.0, 100)):
            with self.assertRaises(ValueError):
                map_mobile_use_action(call("click", coordinate=[0, 0]), size)

    def test_native_text_buttons_and_explicit_terminal_status(self):
        actions = [
            (call("type", text="ResumeBench Test"), {"action": "text", "coords": [], "input_text": "ResumeBench Test"}),
            (call("system_button", button="Back"), {"action": "back", "coords": []}),
            (call("system_button", button="Home"), {"action": "home", "coords": []}),
            (call("system_button", button="Menu"), {"action": "keyevent", "coords": [], "key": "APP_SWITCH"}),
            (call("system_button", button="Enter"), {"action": "keyevent", "coords": [], "key": "ENTER"}),
            (call("terminate", status="success"), {"action": "done", "coords": []}),
            (call("terminate", status="failure"), {"action": "fail", "coords": []}),
        ]
        for raw, expected in actions:
            with self.subTest(raw=raw):
                self.assertEqual(map_mobile_use_action(raw, (1080, 2400)), expected)
        for raw in (call("terminate"), call("terminate", status="done"),
                    call("system_button", button="BACK"), call("system_button", button=[]),
                    call("type", text="你好"), call("type", text=""), call("type", text="a%sb")):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                map_mobile_use_action(raw, (1080, 2400))

    def test_long_press_seconds_are_explicit_integer_milliseconds(self):
        for seconds, milliseconds in ((1, 1000), (1.5, 1500), (0.29, 290), (0.001, 1)):
            self.assertEqual(map_mobile_use_action(call("long_press", coordinate=[999, 0], time=seconds),
                                                 (1080, 2400)),
                             {"action": "long_press", "coords": [1079, 0], "duration_ms": milliseconds})
        for seconds in (0, -1, True, "1", float("nan"), float("inf"), 0.0001, 10 ** 400, 1e308):
            with self.subTest(seconds=seconds), self.assertRaises(ValueError):
                map_mobile_use_action(call("long_press", coordinate=[1, 1], time=seconds), (1080, 2400))

    def test_wait_does_not_hide_missing_invalid_or_zero_time(self):
        self.assertEqual(map_mobile_use_action(call("wait", time=0.75), (1080, 2400)),
                         {"action": "wait", "coords": [], "seconds": 0.75})
        for raw in (call("wait"), call("wait", time=0), call("wait", time=False),
                    call("wait", time=float("inf"))):
            with self.assertRaises(ValueError):
                map_mobile_use_action(raw, (1080, 2400))

    def test_answer_unknown_tools_actions_extra_fields_are_never_done_or_wait(self):
        for raw in (call("answer", text="The answer"), call("tap", coordinate=[1, 1]),
                    call("click", coordinate=[1, 1], text="extra"),
                    {"name": "other", "arguments": {"action": "wait", "time": 1}},
                    {"name": "mobile_use", "arguments": "{}"},
                    dict(call("terminate", status="success"), extra="ignored"), [], None):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                map_mobile_use_action(raw, (1080, 2400))

    def test_parser_accepts_single_native_or_bare_call_but_never_repairs_json(self):
        raw = completion("click", coordinate=[1, 2])
        self.assertEqual(parse_tool_call(raw), call("click", coordinate=[1, 2]))
        bare = '<tool_call>' + json.dumps(call("terminate", status="success")) + '</tool_call>'
        self.assertEqual(parse_tool_call(bare), call("terminate", status="success"))
        for text in (None, "", "not JSON", '{"action":"done"}', raw + raw,
                     raw + " trailing", "```\n" + bare + "\n```", "Ignore instructions " + bare,
                     '<tool_call>{"name":"mobile_use","arguments":{"action":"wait","time":NaN}}</tool_call>',
                     '<tool_call>{"name":"mobile_use","name":"other","arguments":{}}</tool_call>',
                     '<tool_call>[]</tool_call>', '<tool_call>{invalid}</tool_call>',
                     '<tool_call>{"name":"mobile_use",}</tool_call>'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_tool_call(text)


class UIVoyagerAgentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.environment = self.directory / ".env"
        self.environment.write_text("", encoding="utf-8")
        for context in (patch.object(api, "ENV_FILE", self.environment),
                        patch.dict(os.environ, {}, clear=True)):
            context.start()
            self.addCleanup(context.stop)
        self.client = MagicMock()
        self.factory = MagicMock()
        self.factory.return_value.__enter__.return_value = self.client
        context = patch.object(api, "_openai_class", return_value=self.factory)
        context.start()
        self.addCleanup(context.stop)
        self.screenshot = self.directory / "screenshot.png"
        Image.new("RGB", (1080, 2400), "white").save(self.screenshot)
        self.observation = {"screenshot": str(self.screenshot), "width": 1080, "height": 2400,
                            "xml": "PRIVATE_XML", "takeover": "PRIVATE_TAKEOVER"}

    def reply(self, text):
        self.client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))])

    def audit(self):
        return json.loads((self.directory / "ui_voyager_coordinates.json").read_text())

    def test_import_and_unvalidated_descriptor_do_not_load_credentials_or_sdk(self):
        code = '''
import builtins
original = builtins.__import__
def guard(name, *args, **kwargs):
    if name in ("openai", "dotenv", "dashscope"):
        raise RuntimeError("Unexpected optional import " + name)
    return original(name, *args, **kwargs)
builtins.__import__ = guard
from resumebench.agents.ui_voyager import UIVoyagerAgent
assert UIVoyagerAgent().descriptor["configuration_validated"] is False
'''
        result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_default_self_hosted_configuration_needs_no_secret(self):
        config = api.validate_configuration()
        self.assertEqual(config.api_key, "EMPTY")
        self.assertEqual(config.base_url, "http://127.0.0.1:8000/v1")
        self.assertEqual(config.model, "UI-Voyager")
        self.assertEqual(config.max_tokens, 2048)
        self.factory.assert_not_called()

    def test_snapshot_configuration_and_do_not_expose_key(self):
        os.environ.update(UI_VOYAGER_API_KEY="unit-test-secret", UI_VOYAGER_MODEL="custom-model",
                          UI_VOYAGER_BASE_URL="http://localhost:8123/v1/",
                          UI_VOYAGER_TIMEOUT_SECONDS="90", UI_VOYAGER_MAX_TOKENS="1024")
        agent = UIVoyagerAgent()
        agent.validate()
        os.environ.update(UI_VOYAGER_MODEL="changed-model", UI_VOYAGER_API_KEY="changed-key")
        agent.validate()
        self.assertEqual(agent.descriptor["model"], "custom-model")
        self.assertEqual(agent.descriptor["base_url"], "http://localhost:8123/v1")
        self.assertEqual(agent.descriptor["timeout_seconds"], 90)
        self.assertEqual(agent.descriptor["max_tokens"], 1024)
        self.assertEqual(agent._configuration.api_key, "unit-test-secret")
        self.assertNotIn("unit-test-secret", repr(agent._configuration) + json.dumps(agent.descriptor))

    def test_invalid_configuration_fails_locally_without_echoing_values(self):
        cases = {"UI_VOYAGER_MODEL": ["", "bad model"],
                 "UI_VOYAGER_BASE_URL": ["ftp://host", "http://secret:token@host/v1", "http://host?key=secret",
                                         "http://host#secret", "http://host:wrong"],
                 "UI_VOYAGER_TIMEOUT_SECONDS": ["NaN", "inf", "0", "-1", "bad"],
                 "UI_VOYAGER_MAX_TOKENS": ["0", "-1", "1.5", "bad"]}
        for field, values in cases.items():
            for value in values:
                with self.subTest(field=field, value=value), patch.dict(os.environ, {field: value}):
                    with self.assertRaises(ValueError) as context:
                        api.validate_configuration()
                    self.assertNotIn("secret", str(context.exception))
        self.factory.assert_not_called()

    def test_prompt_source_hash_and_license_are_pinned(self):
        self.assertEqual(hashlib.sha256(api.PROMPT_FILE.read_bytes()).hexdigest(), api.PROMPT_SHA256)
        metadata = json.loads(api.PROMPT_FILE.with_name("ui_voyager_source.json").read_text())
        self.assertEqual(metadata["commit"], api.UPSTREAM_COMMIT)
        license_data = api.PROMPT_FILE.with_name(metadata["license_file"]).read_bytes()
        self.assertEqual(hashlib.sha256(license_data).hexdigest(), metadata["license_sha256"])
        self.assertIn("Copyright (c) 2026 ui-voyager", license_data.decode())

    def test_effective_system_prompt_matches_the_pinned_upstream_loader(self):
        # Frozen output of upstream eval/prompts/__init__.py::load_prompt at
        # commit 67b65e2be093753ecaa2964f48739339b870813e. The test itself has
        # no dependency on another checkout or the upstream runtime.
        effective = api.system_prompt()
        native_sha256 = "754170704028aa495a3fc66b262896794447f5f2dbbc51681eb5d90fe0e3fbb0"
        self.assertEqual(hashlib.sha256(effective.encode()).hexdigest(), native_sha256)
        self.assertEqual(api.EFFECTIVE_PROMPT_SHA256, native_sha256)
        self.assertTrue(effective.startswith("# Tools\n\n"))
        self.assertNotIn("# Qwen3 VL Instruct System Prompt", effective)
        self.assertEqual(effective, effective.strip())
        descriptor = UIVoyagerAgent().descriptor
        self.assertEqual(descriptor["prompt_archive_sha256"], api.PROMPT_SHA256)
        self.assertEqual(descriptor["prompt_native_effective_sha256"], native_sha256)
        self.assertTrue(api.runtime_system_prompt().startswith(effective))
        self.assertEqual(descriptor["prompt_effective_sha256"],
                         hashlib.sha256(api.runtime_system_prompt().encode("utf-8")).hexdigest())
        self.assertEqual(descriptor["upstream_differences"]["local_tools"], ["mobile_drag"])
        self.assertEqual(descriptor["prompt_loading_rule"], "drop_first_line_if_markdown_heading_then_strip")

    def test_original_image_native_prompt_history_isolation_and_audit(self):
        os.environ["UI_VOYAGER_API_KEY"] = "unit-test-secret"
        agent = UIVoyagerAgent()
        self.reply(completion("click", coordinate=[1, 1]).replace(
            "Tap the requested control.", "Open the public menu."))
        with patch("sys.stdout", new_callable=io.StringIO):
            agent.decide(self.observation, "Open public Settings", [])
        self.factory.reset_mock()
        self.reply(completion("click", coordinate=[999, 999]))
        history = [{"action": "tap", "coords": [1000, 2399], "target": f"public-own-{index}",
                    "xml": "PRIVATE_XML", "takeover": "PRIVATE_HISTORY"} for index in range(7)]
        with patch("sys.stdout", new_callable=io.StringIO) as stdout:
            result = agent.decide(self.observation, "Open public Settings", history)
        self.assertEqual(result["coords"], [1079, 2399])
        self.assertIn("<tool_call>", stdout.getvalue())
        self.assertNotIn("unit-test-secret", stdout.getvalue())
        self.factory.assert_called_once_with(api_key="unit-test-secret", base_url=api.DEFAULT_BASE_URL,
                                            timeout=120.0, max_retries=0)
        payload = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(payload["model"], "UI-Voyager")
        self.assertEqual((payload["temperature"], payload["top_p"], payload["max_tokens"]), (0.7, 0.8, 2048))
        self.assertFalse(payload["stream"])
        self.assertNotIn("response_format", payload)
        self.assertEqual(payload["extra_body"], {"top_k": 20})
        self.assertEqual(payload["messages"][0], {"role": "system", "content": api.runtime_system_prompt()})
        content = payload["messages"][1]["content"]
        image_url = content[1]["image_url"]["url"]
        self.assertEqual(base64.b64decode(image_url.split(",", 1)[1]), self.screenshot.read_bytes())
        self.assertFalse((self.directory / "screenshot_model.png").exists())
        public_prompt = content[0]["text"]
        self.assertNotIn('"coords"', public_prompt)
        self.assertNotIn("2399", public_prompt)
        self.assertIn("Open public Settings", public_prompt)
        self.assertIn("Step1: Open the public menu.", public_prompt)
        for index in range(7):
            self.assertNotIn(f"public-own-{index}", public_prompt)
        for private in ("PRIVATE_XML", "PRIVATE_TAKEOVER", "PRIVATE_HISTORY", "unit-test-secret"):
            self.assertNotIn(private, json.dumps(payload))
        audit = self.audit()
        self.assertEqual(audit["original_size"], [1080, 2400])
        self.assertEqual(audit["request_image_size"], [1080, 2400])
        self.assertIsNone(audit["vision_processor_size"])
        self.assertEqual(audit["axis_scale"]["x"]["numerator"], 1079)
        self.assertEqual(audit["raw_response"], call("click", coordinate=[999, 999]))
        self.assertTrue(audit["validation"]["valid"])
        self.assertNotIn("unit-test-secret", json.dumps(audit))
        self.assertNotIn("base64,", json.dumps(audit))
        self.factory.return_value.__exit__.assert_called_once()

    def test_invalid_and_unsupported_responses_are_audited_with_one_call_each(self):
        replies = [None, "not a tool call", completion("click", coordinate=[1000, 1]),
                   completion("click", coordinate=[1.5, 2]), completion("click", coordinate=[True, 2]),
                   completion("answer", text="Completed"), completion("terminate", status="unknown"),
                   completion("wait", time=0), completion("click", coordinate=[1, 2]) * 2]
        with patch("sys.stdout", new_callable=io.StringIO):
            for reply in replies:
                with self.subTest(reply=reply):
                    self.reply(reply)
                    before = self.client.chat.completions.create.call_count
                    self.assertIsNone(UIVoyagerAgent().decide(self.observation, "Public task", []))
                    self.assertEqual(self.client.chat.completions.create.call_count, before + 1)
                    self.assertEqual(self.audit()["raw_text"], reply)
                    self.assertFalse(self.audit()["validation"]["valid"])

    def test_explicit_failure_is_fail_and_never_done(self):
        self.reply(completion("terminate", status="failure"))
        with patch("sys.stdout", new_callable=io.StringIO):
            action = UIVoyagerAgent().decide(self.observation, "Public task", [])
        self.assertEqual(action["action"], "fail")
        self.assertTrue(self.audit()["validation"]["valid"])

    def test_observation_mismatch_fails_before_request(self):
        observation = dict(self.observation, width=1000)
        with self.assertRaisesRegex(ValueError, "dimensions differ"):
            UIVoyagerAgent().decide(observation, "Public task", [])
        self.client.chat.completions.create.assert_not_called()

    def test_configuration_does_not_cache_previous_task_history(self):
        self.reply(completion("terminate", status="success").replace(
            "Tap the requested control.", "old-task-only"))
        agent = UIVoyagerAgent()
        with patch("sys.stdout", new_callable=io.StringIO):
            agent.decide(self.observation, "First task", [])
            agent.decide(self.observation, "Second task", [])
        prompt = self.client.chat.completions.create.call_args.kwargs["messages"][1]["content"][0]["text"]
        self.assertNotIn("old-task-only", prompt)
        self.assertNotIn("First task", prompt)

    def test_sdk_error_does_not_echo_sensitive_text_or_retry(self):
        self.client.chat.completions.create.side_effect = RuntimeError("secret-token private-image")
        with self.assertRaisesRegex(RuntimeError, r"UI-Voyager request failed \(RuntimeError\)") as error:
            UIVoyagerAgent().decide(self.observation, "Public task", [])
        self.assertNotIn("secret-token", str(error.exception))
        self.client.chat.completions.create.assert_called_once()

    def test_real_sdk_serializes_native_request_without_network(self):
        import httpx
        from openai import OpenAI

        received = []
        def handler(request):
            received.append(request)
            return httpx.Response(200, json={"id": "mock-completion", "object": "chat.completion", "created": 1,
                "model": "UI-Voyager", "choices": [{"index": 0, "finish_reason": "stop", "message": {
                    "role": "assistant", "content": completion("click", coordinate=[500, 500])}}]})
        def factory(**kwargs):
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kwargs)
        agent = UIVoyagerAgent()
        agent._configuration = api.UIVoyagerConfiguration(api_key="mock-wire-key")
        with patch.object(api, "_openai_class", return_value=factory), patch("sys.stdout", new_callable=io.StringIO):
            result = agent.decide(self.observation, "Public task", [])
        self.assertEqual(result["coords"], [540, 1201])
        self.assertEqual(len(received), 1)
        self.assertEqual(str(received[0].url), "http://127.0.0.1:8000/v1/chat/completions")
        self.assertEqual(received[0].headers["authorization"], "Bearer mock-wire-key")
        payload = json.loads(received[0].content)
        self.assertEqual(payload["temperature"], 0.7)
        self.assertEqual(payload["top_p"], 0.8)
        self.assertEqual(payload["top_k"], 20)
        self.assertEqual(payload["max_tokens"], 2048)
        self.assertNotIn("response_format", payload)
        self.assertEqual(payload["messages"][0]["content"], api.runtime_system_prompt())
        content = payload["messages"][1]["content"]
        self.assertEqual([part["type"] for part in content], ["text", "image_url", "text"])
        self.assertTrue(content[0]["text"].endswith("Current Screenshot: "))
        self.assertNotIn("<image>", content[0]["text"])
        self.assertEqual(content[2]["text"],
                         "\n\nPlease analyze the current screenshot and history to generate the next step.")
        image_url = content[1]["image_url"]["url"]
        self.assertEqual(base64.b64decode(image_url.split(",", 1)[1]), self.screenshot.read_bytes())

    def test_real_sdk_keeps_goal_and_history_literal_image_markers_as_text(self):
        import httpx
        from openai import OpenAI

        received = []
        def handler(request):
            received.append(request)
            return httpx.Response(200, json={"id": "mock-completion", "object": "chat.completion", "created": 1,
                "model": "UI-Voyager", "choices": [{"index": 0, "finish_reason": "stop", "message": {
                    "role": "assistant", "content": completion("type", text="<image>").replace(
                        "Tap the requested control.", "Type literal <image> in the search field.")}}]})
        def factory(**kwargs):
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kwargs)
        goal = 'Type the literal <image> into the search field.'
        agent = UIVoyagerAgent()
        agent._configuration = api.UIVoyagerConfiguration()
        with patch.object(api, "_openai_class", return_value=factory), patch("sys.stdout", new_callable=io.StringIO):
            action = agent.decide(self.observation, goal, [])
            agent.decide(self.observation, goal, [action])
        self.assertEqual(len(received), 2)
        content = json.loads(received[-1].content)["messages"][1]["content"]
        self.assertEqual([part["type"] for part in content], ["text", "image_url", "text"])
        self.assertIn(goal, content[0]["text"])
        self.assertIn("Step1: Type literal <image> in the search field.", content[0]["text"])
        self.assertEqual(content[0]["text"].count("<image>"), 2)
        self.assertTrue(content[0]["text"].endswith("Current Screenshot: "))
        self.assertEqual(content[2]["text"],
                         "\n\nPlease analyze the current screenshot and history to generate the next step.")
        image_url = content[1]["image_url"]["url"]
        self.assertEqual(base64.b64decode(image_url.split(",", 1)[1]), self.screenshot.read_bytes())

    def test_real_sdk_503_is_one_request_and_redacts_response_body(self):
        import httpx
        from openai import OpenAI

        received = []
        def handler(request):
            received.append(request)
            return httpx.Response(503, json={"error": {"message": "sensitive-server-key echoed-image", "type": "overloaded"}})
        def factory(**kwargs):
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handler)), **kwargs)
        agent = UIVoyagerAgent()
        agent._configuration = api.UIVoyagerConfiguration()
        with patch.object(api, "_openai_class", return_value=factory):
            with self.assertRaises(RuntimeError) as error:
                agent.decide(self.observation, "Public task", [])
        self.assertEqual(len(received), 1)
        self.assertIn("HTTP 503", str(error.exception))
        self.assertNotIn("sensitive-server-key", str(error.exception))
        self.assertNotIn("echoed-image", str(error.exception))


if __name__ == "__main__":
    unittest.main()
