"""Offline provider, privacy and coordinate-contract tests; no real credentials."""

from tests.paths import PROJECT_ROOT
import base64
from copy import deepcopy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from PIL import Image

from resumebench.models import api_method_deepseek as api
from resumebench.agents.qwen import model_image_size
from resumebench.agents.deepseek import DeepSeekAgent, map_image_pixel_action


ROOT = PROJECT_ROOT


class DeepSeekPixelMappingTests(unittest.TestCase):
    def test_both_axes_use_image_pixels_with_independent_integer_floor(self):
        raw = {"action": "tap", "coords": [500, 500], "target": "Control"}
        before = deepcopy(raw)
        self.assertEqual(map_image_pixel_action(raw, (768, 1696), (1080, 2400)),
                         {"action": "tap", "coords": [703, 707], "target": "Control"})
        self.assertEqual(raw, before)
        # The same plausible 0..999 values are never guessed to be normalized.
        self.assertNotEqual([703, 707], [540, 1200])
        # Fractional per-axis results must floor independently, not round or
        # use a common scale that loses the factor-aligned image's aspect ratio.
        self.assertEqual(map_image_pixel_action({"action": "tap", "coords": [143, 1063]},
                                               (768, 1696), (1080, 2400))["coords"], [201, 1504])

    def test_landscape_portrait_and_small_image_have_dynamic_bounds(self):
        for original, model, pixel, expected in (
            ((1080, 2400), (768, 1696), [767, 1695], [1078, 2398]),
            ((2400, 1080), (1696, 768), [1695, 767], [2398, 1078]),
            ((333, 777), (320, 768), [319, 767], [331, 775]),
            ((17, 33), (32, 32), [31, 31], [16, 31]),
        ):
            with self.subTest(original=original):
                self.assertEqual(model_image_size(*original), model)
                result = map_image_pixel_action({"action": "tap", "coords": pixel}, model, original)
                self.assertEqual(result["coords"], expected)
                self.assertNotIn("wait_seconds", result)
                for invalid in ([model[0], 0], [0, model[1]]):
                    with self.assertRaises(ValueError):
                        map_image_pixel_action({"action": "tap", "coords": invalid}, model, original)

    def test_999_is_valid_only_on_an_axis_that_contains_that_pixel(self):
        self.assertEqual(map_image_pixel_action({"action": "tap", "coords": [0, 999]},
                                               (768, 1696), (1080, 2400))["coords"], [0, 1413])
        self.assertEqual(map_image_pixel_action({"action": "tap", "coords": [999, 0]},
                                               (1696, 768), (2400, 1080))["coords"], [1413, 0])
        for model, original, coords in (((768, 1696), (1080, 2400), [999, 0]),
                                       ((1696, 768), (2400, 1080), [0, 999])):
            with self.assertRaises(ValueError):
                map_image_pixel_action({"action": "tap", "coords": coords}, model, original)

    def test_invalid_shapes_and_numbers_are_never_repaired_or_mutated(self):
        for coords in ((500, 500), "[500,500]", None, [], [1], [1, 2, 3, 4],
                       [True, 1], [1, False], [1.0, 2], [2, 1.5], [-1, 2],
                       [768, 2], [2, 1696], [float("nan"), 2], [2, float("inf")]):
            with self.subTest(coords=coords):
                raw = {"action": "tap", "coords": coords}
                raw_before = repr(raw)
                with self.assertRaises(ValueError):
                    map_image_pixel_action(raw, (768, 1696), (1080, 2400))
                self.assertEqual(repr(raw), raw_before)
        for raw in (None, [], "tap", {"action": "tap"}):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                map_image_pixel_action(raw, (768, 1696), (1080, 2400))

    def test_text_focus_swipe_and_nonspatial_semantics(self):
        text = {"action": "text", "input_text": "Public input"}
        self.assertEqual(map_image_pixel_action(text, (768, 1696), (1080, 2400)), text)
        self.assertEqual(map_image_pixel_action(dict(text, coords=[384, 424]),
                                               (768, 1696), (1080, 2400)), dict(text, coords=[540, 600]))
        swipe = {"action": "swipe", "coords": [384, 1272, 384, 424], "duration_ms": 600}
        before = deepcopy(swipe)
        self.assertEqual(map_image_pixel_action(swipe, (768, 1696), (1080, 2400)),
                         {"action": "swipe", "coords": [540, 1800, 540, 600], "duration_ms": 600})
        self.assertEqual(swipe, before)
        for action in ("done", "back", "home", "wait"):
            for raw in ({"action": action}, {"action": action, "coords": []}):
                self.assertEqual(map_image_pixel_action(raw, (768, 1696), (1080, 2400)), raw)
            raw = {"action": action, "coords": [500, 500]}
            self.assertEqual(map_image_pixel_action(raw, (768, 1696), (1080, 2400)),
                             {"action": action, "coords": []})
            self.assertEqual(raw["coords"], [500, 500])


class DeepSeekTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.environment = self.directory / ".env"
        self.environment.write_text("", encoding="utf-8")
        for context in (patch.object(api, "ENV_FILE", self.environment),
                        patch.dict(os.environ, {"DEEPSEEK_API_KEY": "unit-test-secret"}, clear=True)):
            context.start()
            self.addCleanup(context.stop)
        self.client = MagicMock()
        self.client.chat.completions.create = AsyncMock()
        self.factory = MagicMock()
        self.http_client = MagicMock()
        self.http_client.__aenter__.return_value = self.http_client
        http_context = patch.object(api, "_http_client", return_value=self.http_client)
        http_context.start()
        self.addCleanup(http_context.stop)
        self.factory.return_value.__aenter__.return_value = self.client
        context = patch.object(api, "_openai_class", return_value=self.factory)
        context.start()
        self.addCleanup(context.stop)
        self.screenshot = self.directory / "screen.png"
        Image.new("RGB", (1080, 2400), "white").save(self.screenshot)
        self.observation = {"screenshot": str(self.screenshot), "width": 1080, "height": 2400,
                            "xml": "SECRET_XML", "scenario": "SECRET_SCENARIO",
                            "private_screenshot": "SECRET_SCREENSHOT", "phase": "SECRET_PHASE",
                            "check": "SECRET_CHECK", "takeover_actions": "SECRET_USER_ACTIONS"}
        self.reply('{"action":"tap","coords":[250,999],"target":"Settings"}')

    def reply(self, content):
        self.client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    def audit(self):
        return json.loads((self.directory / "deepseek_coordinates.json").read_text(encoding="utf-8"))

    def test_import_and_construction_do_not_load_credentials_or_sdks(self):
        script = """
import builtins, sys
original_import = builtins.__import__
def guarded(name, *args, **kwargs):
    if name.split('.')[0] in {'dotenv', 'openai', 'dashscope'}:
        raise AssertionError('Provider imported an SDK or credentials at module import')
    return original_import(name, *args, **kwargs)
builtins.__import__ = guarded
from resumebench.models import api_method_deepseek
from resumebench.agents.deepseek import DeepSeekAgent
agent = DeepSeekAgent()
assert agent.descriptor['configuration_validated'] is False
assert not {'dotenv', 'openai', 'dashscope'} & set(sys.modules)
"""
        result = subprocess.run([sys.executable, "-c", script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_configuration_reads_only_explicit_test_env_and_environment_wins(self):
        self.environment.write_text(
            "DEEPSEEK_API_KEY=file-secret\nDEEPSEEK_MODEL=custom-vision\n"
            "DEEPSEEK_BASE_URL=https://example.invalid/v1/\nDEEPSEEK_TIMEOUT_SECONDS=37.5\n",
            encoding="utf-8")
        configuration = api.validate_configuration()
        self.assertEqual(configuration.api_key, "unit-test-secret")
        self.assertEqual(configuration.model, "custom-vision")
        self.assertEqual(configuration.base_url, "https://example.invalid/v1")
        self.assertEqual(configuration.timeout_seconds, 37.5)
        self.assertEqual(configuration.max_output_tokens, 4096)
        self.assertNotIn("unit-test-secret", repr(configuration))
        self.factory.assert_not_called()

    def test_missing_key_fails_without_request(self):
        os.environ.pop("DEEPSEEK_API_KEY")
        with self.assertRaisesRegex(ValueError, "DEEPSEEK_API_KEY"):
            DeepSeekAgent().validate_configuration()
        self.factory.assert_not_called()

    def test_invalid_configuration_is_rejected_without_echoing_values(self):
        cases = [("DEEPSEEK_MODEL", ""), ("DEEPSEEK_MODEL", "bad model"),
                 ("DEEPSEEK_MODEL", "deepseek-v4-pro"),
                 ("DEEPSEEK_BASE_URL", "https://name:unit-test-secret@example.invalid"),
                 ("DEEPSEEK_BASE_URL", "https://example.invalid?key=unit-test-secret"),
                 ("DEEPSEEK_BASE_URL", "https://example.invalid#unit-test-secret"),
                 ("DEEPSEEK_BASE_URL", "https://example.invalid:bad"),
                 ("DEEPSEEK_BASE_URL", "file:///unit-test-secret"),
                 ("DEEPSEEK_TIMEOUT_SECONDS", "nan"), ("DEEPSEEK_TIMEOUT_SECONDS", "inf"),
                 ("DEEPSEEK_TIMEOUT_SECONDS", "0"), ("DEEPSEEK_TIMEOUT_SECONDS", "-1"),
                 ("DEEPSEEK_TIMEOUT_SECONDS", "unit-test-secret"),
                 *[("DEEPSEEK_TOTAL_TIMEOUT_SECONDS", value) for value in ("nan", "inf", "0", "-1", "unit-test-secret")]]
        for name, value in cases:
            with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                with self.assertRaises(ValueError) as caught:
                    api.validate_configuration()
                self.assertIn(name, str(caught.exception))
                self.assertNotIn("unit-test-secret", str(caught.exception))
        self.factory.assert_not_called()

    def test_descriptor_and_requests_share_one_effective_configuration(self):
        agent = DeepSeekAgent()
        os.environ.update(DEEPSEEK_MODEL="custom-vision", DEEPSEEK_BASE_URL="https://example.invalid/v1",
                          DEEPSEEK_TIMEOUT_SECONDS="17")
        agent.validate()
        os.environ.update(DEEPSEEK_MODEL="changed", DEEPSEEK_API_KEY="changed-secret")
        agent.validate_configuration()
        agent.decide(self.observation, "Open Settings", [])
        descriptor = agent.descriptor
        self.assertEqual(descriptor["adapter_version"], 4)
        self.assertEqual(descriptor["coordinate_space"], "image_pixels")
        self.assertEqual(descriptor["message_order"], "text_then_image")
        self.assertEqual(descriptor["output_constraint"], "json_object")
        self.assertEqual(descriptor["image_factor"], 32)
        self.assertEqual(descriptor["image_pixel_budget"], 1_310_720)
        self.assertEqual(descriptor["coordinate_mapping"], "floor_per_axis")
        self.assertEqual(descriptor["coordinate_bounds"], "0 <= x < model_width; 0 <= y < model_height")
        self.assertNotIn("coordinate_range", descriptor)
        self.assertIsNone(descriptor["coordinate_denominator"])
        self.assertEqual(descriptor["model"], "custom-vision")
        self.assertEqual(descriptor["base_url"], "https://example.invalid/v1")
        self.assertEqual(descriptor["timeout_seconds"], 17)
        self.assertEqual(descriptor["max_retries"], 2)
        self.assertEqual(descriptor["sdk_max_retries"], 0)
        self.assertEqual(descriptor["total_timeout_seconds"], 120.0)
        self.assertEqual(descriptor["transport_policy_version"], 2)
        self.assertEqual(descriptor["proxy_mode"], "direct")
        self.assertTrue(descriptor["configuration_validated"])
        self.assertEqual(self.factory.call_args.kwargs, {
            "api_key": "unit-test-secret", "base_url": "https://example.invalid/v1",
            "timeout": 17.0, "max_retries": 0, "http_client": self.http_client})
        self.assertEqual(self.client.chat.completions.create.call_args.kwargs["model"], "custom-vision")
        self.assertNotIn("secret", json.dumps(descriptor))

    def test_single_request_payload_is_visual_private_and_uses_image_pixels(self):
        history = [{"action": "tap", "target": f"history-{i}", "input_text": f"text-{i}",
                    "xml": "SECRET_HISTORY_XML", "takeover_actions": "SECRET_HISTORY_USER"}
                   for i in range(7)]
        agent = DeepSeekAgent()
        agent._configuration = api.DeepSeekConfiguration(api_key="unit-test-secret", max_output_tokens=2048)
        decision = agent.decide(self.observation, "Open Settings", history)
        self.assertEqual(decision["coords"], [351, 1413])
        self.assertEqual(history[0]["target"], "history-0")
        self.factory.assert_called_once_with(api_key="unit-test-secret", base_url="https://api.deepseek.com",
                                             timeout=120.0, max_retries=0, http_client=self.http_client)
        self.client.chat.completions.create.assert_called_once()
        request = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(request["model"], "deepseek-flash")
        self.assertEqual(request["extra_body"], {"thinking": {"type": "disabled"}})
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertFalse(request["stream"])
        self.assertEqual(request["max_tokens"], 2048)
        content = request["messages"][0]["content"]
        prompt = content[0]["text"]
        self.assertIn("Open Settings", prompt)
        self.assertIn("0 <= x < 768", prompt)
        self.assertIn("0 <= y < 1696", prompt)
        self.assertTrue(prompt.isascii())
        self.assertNotIn("[0,999]", prompt)
        self.assertIn("history-0", prompt)
        self.assertIn("history-1", prompt)
        self.assertIn("history-2", prompt)
        self.assertIn("history-6", prompt)
        self.assertNotIn("SECRET_", json.dumps(request))
        self.assertNotIn("unit-test-secret", json.dumps(request))
        image_url = content[1]["image_url"]
        self.assertEqual(image_url["detail"], "high")
        prefix, encoded = image_url["url"].split(",", 1)
        self.assertEqual(prefix, "data:image/png;base64")
        with Image.open(io.BytesIO(base64.b64decode(encoded))) as model_image:
            self.assertEqual(model_image.size, model_image_size(1080, 2400))
        audit = self.audit()
        self.assertEqual(audit["raw_response"]["coords"], [250, 999])
        self.assertEqual(audit["mapped_decision"]["coords"], [351, 1413])
        self.assertEqual(audit["coordinate_bounds"], {"x": [0, 767], "y": [0, 1695]})
        self.assertEqual(audit["axis_scale"], {
            "x": {"numerator": 1080, "denominator": 768, "factor": 1080 / 768},
            "y": {"numerator": 2400, "denominator": 1696, "factor": 2400 / 1696},
        })
        self.assertTrue(audit["validation"]["valid"])
        self.assertNotIn("unit-test-secret", json.dumps(audit))
        self.assertNotIn("base64,", json.dumps(audit))
        self.factory.return_value.__aexit__.assert_called_once()

    def test_invalid_completions_consume_one_request_and_remain_auditable(self):
        replies = ['not JSON', 'null', '[]', None,
                   '{"action":"tap","coords":[1000,500]}', '{"action":"tap","coords":[-1,500]}',
                   '{"action":"tap","coords":[12.5,500]}', '{"action":"tap","coords":[true,500]}',
                   '{"action":"tap","coords":[NaN,500]}', '{"action":"tap","coords":[Infinity,500]}',
                   '{"action":"tap","coords":"[1,2]"}', '{"action":"unknown","coords":[]}']
        for text in replies:
            with self.subTest(text=text):
                self.reply(text)
                before = self.client.chat.completions.create.call_count
                self.assertIsNone(DeepSeekAgent().decide(self.observation, "Open Settings", []))
                self.assertEqual(self.client.chat.completions.create.call_count, before + 1)
                audit = self.audit()
                self.assertFalse(audit["validation"]["valid"])
                self.assertEqual(audit["raw_text"], text)
                json.dumps(audit, allow_nan=False)

    def test_nonspatial_coordinates_are_ignored_and_raw_evidence_is_preserved(self):
        self.reply('{"action":"done","coords":[500,500]}')
        result = DeepSeekAgent().decide(self.observation, "Open Settings", [])
        self.assertEqual(result, {"action": "done", "coords": []})
        self.assertTrue(self.audit()["validation"]["valid"])
        self.assertEqual(self.audit()["raw_response"]["coords"], [500, 500])

    def test_swipe_maps_all_axes_without_clamping(self):
        self.reply('{"action":"swipe","coords":[0,1695,767,0]}')
        result = DeepSeekAgent().decide(self.observation, "Open Settings", [])
        self.assertEqual(result["coords"], [0, 2398, 1078, 0])

    def test_prompt_uses_the_shared_english_policy(self):
        from resumebench.models.cloud_common import action_prompt
        history = [{"action": "tap", "target": "Favorite", "coords": [1, 2]}]
        prompt = api._prompt("Favorite the current contact", 705, 1568, history,
                             allow_long_press=True, allow_drag=True)
        self.assertEqual(prompt, action_prompt("Favorite the current contact", 705, 1568, history,
                                               allow_long_press=True, allow_drag=True))
        self.assertTrue(prompt.isascii())

    def test_long_press_is_advertised_and_mapped_without_changing_duration(self):
        self.reply('{"action":"long_press","coords":[384,848],"duration_ms":600}')
        agent = DeepSeekAgent()
        result = agent.decide(self.observation, "Select a visible item", [])
        self.assertEqual(result["action"], "long_press")
        self.assertEqual(result["coords"], [540, 1200])
        self.assertEqual(result["duration_ms"], 600)
        prompt = api._prompt("Select a visible item", 768, 1696, [], allow_long_press=True)
        self.assertIn("long_press", prompt)
        self.assertIn("duration_ms", prompt)
        self.assertIn("0 <= x < 768", prompt)
        self.assertIn("0 <= y < 1696", prompt)
        self.assertTrue(agent.descriptor["long_press_enabled"])

    def test_adapter_uses_each_screenshots_actual_non_square_input_dimensions(self):
        for size, pixels, expected in (((2400, 1080), [999, 767], [1413, 1078]),
                                       ((333, 777), [319, 767], [331, 775])):
            with self.subTest(size=size):
                Image.new("RGB", size, "white").save(self.screenshot)
                observation = dict(self.observation, width=size[0], height=size[1])
                self.reply(json.dumps({"action": "tap", "coords": pixels}))
                result = DeepSeekAgent().decide(observation, "Open Settings", [])
                self.assertEqual(result["coords"], expected)
                width, height = model_image_size(*size)
                request = self.client.chat.completions.create.call_args.kwargs
                prompt = request["messages"][0]["content"][0]["text"]
                self.assertIn(f"0 <= x < {width}", prompt)
                self.assertIn(f"0 <= y < {height}", prompt)
                audit = self.audit()
                self.assertEqual(audit["original_size"], list(size))
                self.assertEqual(audit["model_size"], [width, height])

    def test_screenshot_size_mismatch_fails_before_request(self):
        observation = dict(self.observation, width=100)
        with self.assertRaisesRegex(ValueError, "dimensions differ"):
            DeepSeekAgent().decide(observation, "Open Settings", [])
        self.factory.assert_not_called()

    def test_sdk_failure_is_redacted_and_never_retried_or_fallback(self):
        class HTTPFailure(Exception):
            status_code = 401
        self.client.chat.completions.create.side_effect = HTTPFailure("unit-test-secret PRIVATE_RESPONSE_BODY")
        with self.assertRaisesRegex(RuntimeError, r"HTTP 401") as caught:
            DeepSeekAgent().decide(self.observation, "Open Settings", [])
        self.assertNotIn("unit-test-secret", str(caught.exception))
        self.assertNotIn("PRIVATE_RESPONSE_BODY", str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)
        self.client.chat.completions.create.assert_called_once()
        self.factory.return_value.__aexit__.assert_called_once()
        self.assertIsNone(self.audit()["validation"]["valid"])
        self.assertIsNotNone(self.audit()["request_error"])

    def test_missing_completion_is_a_provider_error(self):
        self.client.chat.completions.create.return_value = SimpleNamespace(choices=[])
        with self.assertRaises(RuntimeError):
            DeepSeekAgent().decide(self.observation, "Open Settings", [])
        self.client.chat.completions.create.assert_called_once()

    def test_installed_sdk_serializes_the_visual_request_through_mock_transport(self):
        import httpx
        from openai import AsyncOpenAI

        requests = []

        def handle(request):
            requests.append(request)
            return httpx.Response(200, json={
                "id": "offline-completion", "object": "chat.completion", "created": 1,
                "model": "deepseek-flash", "choices": [{
                    "index": 0, "finish_reason": "stop", "message": {
                        "role": "assistant", "content": '{"action":"tap","coords":[500,500]}'}}],
            })

        def factory(**kwargs):
            kwargs["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False)
            return AsyncOpenAI(**kwargs)

        agent = DeepSeekAgent()
        agent._configuration = api.DeepSeekConfiguration(api_key="offline-wire-secret", max_output_tokens=2048)
        with patch.object(api, "_openai_class", return_value=factory):
            decision = agent.decide(self.observation, "Open Settings", [])
        self.assertEqual(decision, {"action": "tap", "coords": [703, 707]})
        self.assertEqual(len(requests), 1)
        request = requests[0]
        self.assertEqual(request.method, "POST")
        self.assertEqual(str(request.url), "https://api.deepseek.com/chat/completions")
        self.assertEqual(request.headers["authorization"], "Bearer offline-wire-secret")
        payload = json.loads(request.content)
        self.assertEqual(payload["model"], "deepseek-flash")
        self.assertEqual(payload["thinking"], {"type": "disabled"})
        self.assertEqual(payload["response_format"], {"type": "json_object"})
        self.assertNotIn("extra_body", payload)
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["max_tokens"], 2048)
        public_content = payload["messages"][0]["content"]
        self.assertIn("Open Settings", public_content[0]["text"])
        image_url = public_content[1]["image_url"]["url"]
        prefix, encoded = image_url.split(",", 1)
        self.assertEqual(prefix, "data:image/png;base64")
        with Image.open(io.BytesIO(base64.b64decode(encoded))) as model_image:
            self.assertEqual(model_image.size, model_image_size(1080, 2400))
        self.assertNotIn("SECRET_", request.content.decode())
        self.assertNotIn("offline-wire-secret", json.dumps(self.audit()))

    def test_installed_sdk_does_not_retry_503_or_expose_its_response_body(self):
        import httpx
        from openai import AsyncOpenAI

        requests = []

        def handle(request):
            requests.append(request)
            return httpx.Response(503, json={"error": {
                "message": "PRIVATE_RESPONSE_BODY offline-wire-secret", "type": "server_error"}})

        def factory(**kwargs):
            kwargs["http_client"] = httpx.AsyncClient(transport=httpx.MockTransport(handle), trust_env=False)
            return AsyncOpenAI(**kwargs)

        agent = DeepSeekAgent()
        agent._configuration = api.DeepSeekConfiguration(api_key="offline-wire-secret")
        with patch.object(api, "_openai_class", return_value=factory):
            with self.assertRaisesRegex(RuntimeError, "HTTP 503") as caught:
                agent.decide(self.observation, "Open Settings", [])
        self.assertEqual(len(requests), 1)
        self.assertNotIn("PRIVATE_RESPONSE_BODY", str(caught.exception))
        self.assertNotIn("offline-wire-secret", str(caught.exception))
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertIsNone(self.audit()["validation"]["valid"])
        self.assertIsNotNone(self.audit()["request_error"])


if __name__ == "__main__":
    unittest.main()
