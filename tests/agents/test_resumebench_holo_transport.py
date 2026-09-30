"""Holo lazy configuration, one-request SDK transport and audit regressions."""
import base64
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

from tests.paths import PROJECT_ROOT
from tests.agents.test_resumebench_holo import completion, image_urls
from resumebench.agents.holo import HoloAgent, map_holo_action, parse_completion
from resumebench.models import api_method_holo as api


class HoloRuntimeTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = self.directory / "screenshot.png"
        Image.new("RGB", (108, 240), "blue").save(self.path)
        self.observation = {"screenshot": str(self.path), "width": 108, "height": 240, "xml": "PRIVATE_XML"}
        self.factory = MagicMock()
        self.client = self.factory.return_value.__enter__.return_value
        self.message = SimpleNamespace(content=completion(), tool_calls=None)
        self.client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(message=self.message)])
        for mocker in (patch.dict(os.environ, {}, clear=True), patch.object(api, "ENV_FILE", self.directory / "missing.env"),
                       patch.object(api, "_openai_class", return_value=self.factory)):
            mocker.start()
            self.addCleanup(mocker.stop)

    def decide(self, agent=None, history=None):
        with patch("sys.stdout", new_callable=io.StringIO) as stdout:
            action = (agent or HoloAgent()).decide(self.observation, "Open Clock.", history or [])
        return action, stdout.getvalue()

    def test_import_and_descriptor_are_lazy(self):
        code = '''
import builtins
original = builtins.__import__
def guard(name, *args, **kwargs):
    if name in ("openai", "dotenv", "dashscope", "qwen_vl_utils", "PIL"):
        raise RuntimeError("Unexpected optional import " + name)
    return original(name, *args, **kwargs)
builtins.__import__ = guard
from resumebench.agents.holo import HoloAgent
assert HoloAgent().descriptor["configuration_validated"] is False
'''
        result = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_configuration_is_local_lazy_snapshotted_and_secret_free(self):
        agent = HoloAgent()
        agent.validate()
        self.assertEqual(agent._configuration, api.HoloConfiguration())
        self.factory.assert_not_called()
        self.assertEqual(agent.descriptor["timeout_seconds"], 200)
        self.assertEqual(agent.descriptor["history_image_limit"], 3)
        self.assertEqual(agent.descriptor["max_retries"], 0)
        os.environ.update(HOLO_MODEL="changed", HOLO_API_KEY="secret-key")
        agent.validate()
        self.assertEqual(agent.descriptor["model"], "Holo-3.1-4B")
        self.assertNotIn("secret-key", repr(agent._configuration) + json.dumps(agent.descriptor))

    def test_bad_configuration_never_calls_service(self):
        values = {"HOLO_MODEL": ["", "bad model"],
                  "HOLO_BASE_URL": ["ftp://host", "http://secret:key@host", "http://host?secret", "http://host:bad"],
                  "HOLO_TIMEOUT_SECONDS": ["0", "-1", "NaN", "inf", "invalid"],
                  "HOLO_MAX_TOKENS": ["0", "-1", "1.1", "invalid", "2049"]}
        for name, invalid in values.items():
            for value in invalid:
                with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}), self.assertRaises(ValueError) as error:
                    api.validate_configuration()
                self.assertNotIn("secret", str(error.exception))
        self.factory.assert_not_called()

    def test_changed_prompt_or_schema_prevents_request(self):
        changed = self.directory / "changed.txt"
        changed.write_text("changed", encoding="utf-8")
        for asset in ("PROMPT_FILE", "TOOLS_FILE"):
            agent = HoloAgent(configuration=api.HoloConfiguration())
            with self.subTest(asset=asset), patch.object(api, asset, changed), self.assertRaisesRegex(ValueError, "pinned source"):
                self.decide(agent)
        self.factory.assert_not_called()

    def test_native_tools_sampling_images_and_no_retries(self):
        action, _ = self.decide()
        self.assertEqual(action["coords"], [54, 180])
        self.factory.assert_called_once_with(api_key="EMPTY", base_url=api.DEFAULT_BASE_URL, timeout=200.0, max_retries=0)
        request = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual((request["model"], request["max_tokens"], request["temperature"], request["top_p"]),
                         ("Holo-3.1-4B", 2048, 0.8, 0.95))
        self.assertEqual(request["extra_body"], {"top_k": 20, "chat_template_kwargs": {"enable_thinking": True}, "skip_special_tokens": False})
        self.assertEqual(request["tools"], api.tools_schema())
        self.assertNotIn("tool_choice", request)
        self.assertFalse(request["stream"])
        self.assertNotIn("PRIVATE_", json.dumps(request))
        image = Image.open(io.BytesIO(base64.b64decode(image_urls(request["messages"])[0].split(",", 1)[1])))
        self.assertEqual((image.format, image.size), ("PNG", (108, 240)))

    def test_sdk_response_native_calls_and_reasoning_alias(self):
        self.message.content = "Visible result."
        self.message.reasoning = "Private reasoning."
        self.message.tool_calls = [SimpleNamespace(id="server_1", type="function",
            function=SimpleNamespace(name="type", arguments='{"text":"note.txt"}'))]
        agent = HoloAgent()
        action, _ = self.decide(agent)
        self.assertEqual(action, {"action": "text", "coords": [], "input_text": "note.txt"})
        self.assertEqual(agent._context[0]["assistant"]["content"], "Visible result.")
        self.assertNotIn("Private reasoning", json.dumps(agent._context[0]["assistant"]))
        audit = json.loads((self.directory / "holo_coordinates.json").read_text())
        self.assertEqual(audit["raw_response"]["reasoning"], "Private reasoning.")

    def test_exceptions_are_redacted_and_not_retried(self):
        error = RuntimeError("secret-key data:image/png;base64,QUJD")
        error.status_code = 503
        self.client.chat.completions.create.side_effect = error
        with patch.dict(os.environ, {"HOLO_API_KEY": "secret-key"}), self.assertRaisesRegex(RuntimeError, "HTTP 503") as caught:
            self.decide()
        self.assertNotIn("secret-key", str(caught.exception))
        self.assertNotIn("QUJD", str(caught.exception))
        self.client.chat.completions.create.assert_called_once()

    def test_response_shape_errors_do_not_retry(self):
        for reply in (SimpleNamespace(choices=[]), SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=[]))])):
            with self.subTest(reply=reply):
                self.client.chat.completions.create.reset_mock()
                self.client.chat.completions.create.return_value = reply
                with self.assertRaises(RuntimeError):
                    self.decide()
                self.client.chat.completions.create.assert_called_once()

    def test_audit_and_stdout_redact_secret_and_data_url(self):
        os.environ["HOLO_API_KEY"] = "secret-key"
        self.message.content = completion(element="secret-key data:image/png;base64,QUJD", x=500, y=500)
        _, stdout = self.decide()
        audit = (self.directory / "holo_coordinates.json").read_text()
        for output in (audit, stdout):
            self.assertNotIn("secret-key", output)
            self.assertNotIn("QUJD", output)
            self.assertIn("REDACTED", output)


class HoloNativeCompatibilityTests(unittest.TestCase):
    def test_template_newline_framing_preserves_user_spaces_and_interior_newlines(self):
        for name, argument, value in (("type", "text", "  note.txt  "), ("type", "text", "\ninner\n"),
                                       ("scroll", "direction", "down"), ("press_key", "key", "ENTER"),
                                       ("open_app", "package", "com.google.android.deskclock")):
            native = f"<tool_call>\n<function={name}>\n<parameter={argument}>\n{value}\n</parameter>\n</function>\n</tool_call>"
            parsed = parse_completion(native)
            self.assertEqual(parsed.call["arguments"][argument], value)
            if "\n" not in value:
                self.assertIsInstance(map_holo_action(parsed.call, (1080, 2400)), dict)

    def test_empty_and_reasoning_only_completions_are_native_noops(self):
        for value in ("", "  ", "<think>consider</think>", "consider</think>"):
            result = parse_completion(value)
            self.assertIsNone(result.call)
            self.assertEqual(result.content, "")
        with self.assertRaises(ValueError):
            parse_completion("<think>truncated")

    def test_real_sdk_serializes_dict_native_arguments_and_three_images(self):
        import httpx
        from openai import OpenAI

        received = []

        def handle(request):
            received.append(json.loads(request.content))
            return httpx.Response(200, json={"id": "mock_holo", "object": "chat.completion", "created": 1,
                "model": api.DEFAULT_MODEL, "choices": [{"index": 0, "finish_reason": "stop",
                "message": {"role": "assistant", "content": completion()}}]})

        def factory(**kwargs):
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handle), trust_env=False), **kwargs)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "screenshot.png"
            Image.new("RGB", (108, 240), "green").save(path)
            agent = HoloAgent(configuration=api.HoloConfiguration())
            observation = {"screenshot": str(path), "width": 108, "height": 240}
            with patch.object(api, "_openai_class", return_value=factory), patch("sys.stdout", new_callable=io.StringIO):
                for _ in range(4):
                    agent.decide(observation, "Open Clock.", [])
        payload = received[-1]
        self.assertEqual(len(image_urls(payload["messages"])), 3)
        self.assertEqual(payload["tools"], api.tools_schema())
        self.assertEqual(payload["chat_template_kwargs"], {"enable_thinking": True})
        assistants = [m for m in payload["messages"] if m["role"] == "assistant"]
        self.assertEqual(len(assistants), 3)
        self.assertIsInstance(assistants[0]["tool_calls"][0]["function"]["arguments"], dict)
        self.assertEqual([m["content"] for m in payload["messages"] if m["role"] == "tool"], ["Action dispatched."] * 3)


if __name__ == "__main__":
    unittest.main()
