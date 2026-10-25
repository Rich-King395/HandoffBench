"""Qwen shared screenshot/action contract, using only fake provider calls."""

import base64
from dataclasses import FrozenInstanceError, replace
import json
import os
from pathlib import Path
import sys
import tempfile
from types import ModuleType
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from resumebench.models import api_method_qwen as api
from resumebench.models.cloud_common import CloudModelOutputError
from resumebench.models.qwen_model import MODEL_ID, action_prompt
from resumebench.models.qwen_transport import QwenAPIError


BASE_URL = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
TEST_KEY = "sk-offline-test-key"
RAW_ACTION = '{"action":"tap","coords":[14,63],"target":"Public target"}'


class QwenConfigurationTests(unittest.TestCase):
    def setUp(self):
        dotenv = ModuleType("dotenv")
        self.load_dotenv = dotenv.load_dotenv = Mock()
        context = patch.dict(sys.modules, {"dotenv": dotenv})
        context.start()
        self.addCleanup(context.stop)
        context = patch.dict(os.environ, {"DASHSCOPE_API_KEY": TEST_KEY}, clear=True)
        context.start()
        self.addCleanup(context.stop)

    def test_validation_is_lazy_frozen_and_keeps_native_defaults(self):
        self.load_dotenv.assert_not_called()
        configuration = api.validate_configuration()
        self.load_dotenv.assert_called_once_with(api.ENV_FILE, override=False)
        self.assertEqual(configuration.api_key, TEST_KEY)
        self.assertNotIn(TEST_KEY, repr(configuration))
        self.assertEqual(configuration.model, MODEL_ID)
        self.assertEqual(configuration.base_url, "")
        self.assertEqual(configuration.timeout_seconds, 120)
        self.assertIsNone(configuration.total_timeout_seconds)
        self.assertEqual(configuration.proxy_mode, "environment")
        self.assertEqual(configuration.max_output_tokens, 4096)
        self.assertEqual(api.MAX_CONNECTION_RETRIES, 0)
        self.assertFalse(api.TOTAL_DEADLINE_ENFORCED)
        self.assertFalse(api.NATIVE_TIMEOUT_ENFORCED)
        with self.assertRaises(FrozenInstanceError):
            configuration.model = "changed"

    def test_explicit_compatible_configuration_is_trimmed_and_frozen(self):
        os.environ.update(DASHSCOPE_API_KEY=" " + TEST_KEY + " ",
                          QWEN_BASE_URL=" " + BASE_URL + "/ ", QWEN_MODEL=" custom-qwen ",
                          QWEN_TIMEOUT_SECONDS="37.5", QWEN_MAX_OUTPUT_TOKENS="512")
        configuration = api.validate_configuration()
        os.environ["QWEN_BASE_URL"] = "https://changed.invalid/v1"
        self.assertEqual(configuration.base_url, BASE_URL)
        self.assertEqual(configuration.model, "custom-qwen")
        self.assertEqual(configuration.timeout_seconds, 37.5)
        self.assertEqual(configuration.max_output_tokens, 512)
        self.assertEqual(configuration.api_key, TEST_KEY)

    def test_unsupported_deadline_and_proxy_environment_options_do_not_claim_effect(self):
        os.environ.update(QWEN_TOTAL_TIMEOUT_SECONDS="1", QWEN_PROXY_MODE="direct")
        configuration = api.validate_configuration()
        self.assertIsNone(configuration.total_timeout_seconds)
        self.assertEqual(configuration.proxy_mode, "environment")

    def test_invalid_configuration_is_rejected_without_network(self):
        for name, values in {
            "DASHSCOPE_API_KEY": ("", "contains spaces", "non-ascii-密钥"),
            "QWEN_MODEL": ("", "two words"),
            "QWEN_BASE_URL": ("file:///tmp/qwen", "https://user:secret@example.invalid/v1",
                              "https://example.invalid/v1?key=secret", "https://example.invalid/#fragment"),
            "QWEN_TIMEOUT_SECONDS": ("0", "-1", "nan", "inf", "invalid"),
            "QWEN_MAX_OUTPUT_TOKENS": ("0", "-1", "1.5", "invalid"),
        }.items():
            for value in values:
                with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                    with self.assertRaises(ValueError):
                        api.validate_configuration()


class DeploymentCoordinateProtocolTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.image = Path(temporary.name) / "public.png"
        Image.new("RGB", (64, 96), "blue").save(self.image)
        self.configuration = api.QwenConfiguration(api_key=TEST_KEY, base_url=BASE_URL)
        context = patch("builtins.print")
        self.output = context.start()
        self.addCleanup(context.stop)
        context = patch.object(api, "request_text", return_value=RAW_ACTION)
        self.call = context.start()
        self.addCleanup(context.stop)
        self.history = [
            {"action": "tap", "target": "Previous public target", "coords": [2, 3],
             "private_check": "PRIVATE_SENTINEL"},
        ]

    def invoke(self, **kwargs):
        return api.request_action(str(self.image), "Public goal", 64, 96,
                                  configuration=self.configuration, history=self.history, **kwargs)

    def test_request_uses_shared_english_prompt_with_normalized_contract_and_image_first(self):
        self.assertEqual(self.invoke(), RAW_ACTION)
        messages = self.call.call_args.args[0]
        self.assertEqual(len(messages), 1)
        self.assertEqual(messages[0]["role"], "user")
        content = messages[0]["content"]
        self.assertEqual(len(content), 2)
        self.assertEqual(set(content[0]), {"image", "min_pixels", "max_pixels"})
        self.assertEqual(content[0]["min_pixels"], 64 * 96)
        self.assertEqual(content[0]["max_pixels"], 64 * 96)
        header, encoded = content[0]["image"].split(",", 1)
        self.assertEqual(header, "data:image/png;base64")
        self.assertEqual(base64.b64decode(encoded, validate=True), self.image.read_bytes())
        prompt = content[1]["text"]
        self.assertEqual(prompt, action_prompt("Public goal", 64, 96, self.history,
                                               coordinate_space="normalized_1000"))
        self.assertIn("Coordinate protocol: normalized_1000", prompt)
        self.assertNotIn("Coordinate protocol: image_pixels", prompt)
        self.assertIn("Previous public target", prompt)
        self.assertNotIn("PRIVATE_SENTINEL", prompt)
        self.assertEqual(self.call.call_args.kwargs, {
            "api_key": TEST_KEY, "base_url": BASE_URL, "model": MODEL_ID,
            "enable_thinking": False, "timeout_seconds": 120, "max_tokens": 4096,
        })

    def test_history_keeps_all_public_action_texts_without_private_fields(self):
        self.history = [{"action": "tap", "target": f"Previous-{index}", "coords": [index, 2],
                         "private_check": "PRIVATE_SENTINEL"} for index in range(7)]
        self.invoke()
        prompt = self.call.call_args.args[0][0]["content"][1]["text"]
        self.assertIn("Previous-0", prompt)
        self.assertIn("Previous-1", prompt)
        self.assertIn("Previous-2", prompt)
        self.assertIn("Previous-6", prompt)
        self.assertNotIn("PRIVATE_SENTINEL", prompt)

    def test_optional_actions_follow_the_shared_prompt_flags(self):
        for allow_long_press, allow_drag in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(long_press=allow_long_press, drag=allow_drag):
                self.invoke(allow_long_press=allow_long_press, allow_drag=allow_drag)
                prompt = self.call.call_args.args[0][0]["content"][1]["text"]
                self.assertEqual(prompt, action_prompt("Public goal", 64, 96, self.history,
                                 allow_long_press=allow_long_press, allow_drag=allow_drag,
                                 coordinate_space="normalized_1000"))
                self.assertEqual('"long_press"' in prompt, allow_long_press)
                self.assertEqual('"drag"' in prompt, allow_drag)

    def test_qwen_prompt_has_compact_json_constraint(self):
        self.invoke()
        prompt = self.call.call_args.args[0][0]["content"][1]["text"]
        self.assertTrue(prompt.endswith(
            "Do not output explanations, plans, coordinate calculations, Markdown, or code fences "
            "outside the JSON object. The optional thought field, when present, must be a string; "
            "it is metadata only and is not an action."
        ))

    def test_qwen_transport_normalization_only_removes_explicit_wrappers(self):
        from resumebench.agents.qwen import normalize_model_output, parse_qwen_action

        diagnostics = {}
        normalized = normalize_model_output(
            "<think>inspect the screenshot</think>\n"
            '{"type":"json_object","action":"tap","coords":[14,63]}',
            diagnostics=diagnostics,
        )
        self.assertEqual(parse_qwen_action(normalized),
                         {"action": "tap", "coords": [14, 63]})
        self.assertTrue(diagnostics["qwen_thinking_block_removed"])
        self.assertTrue(diagnostics["json_transport_wrapper_removed"])
        for raw in (
            "Here is the action: {\"action\":\"tap\",\"coords\":[14,63]}",
            "```json\n{\"action\":\"tap\",\"coords\":[14,63]}\n```",
            '{"action":"tap","coords":[14,63]} {"action":"done"}',
            '{"action":"tap"',
        ):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_qwen_action(normalize_model_output(raw))

    def test_qwen_actions_allow_bounded_thought_without_history_leak(self):
        from resumebench.agents.qwen import QwenAgent

        with patch.object(api, "validate_configuration", return_value=self.configuration), \
             patch.object(api, "request_action", return_value=
                          '{"action":"tap","coords":[14,63],"thought":"brief rationale"}'):
            agent = QwenAgent()
            result = agent.decide(
                {"screenshot": str(self.image), "width": 64, "height": 96},
                "Public goal", [],
            )
            self.assertEqual(result["action"], "tap")
            self.assertEqual(result["thought"], "brief rationale")

    def test_qwen_actions_allow_long_thought_but_reject_non_string_thought(self):
        from resumebench.agents.qwen import QwenAgent

        for thought in (123,):
            with self.subTest(thought_type=type(thought).__name__), \
                 patch.object(api, "validate_configuration", return_value=self.configuration), \
                 patch.object(api, "request_action", return_value=
                              json.dumps({"action": "tap", "coords": [14, 63], "thought": thought})):
                agent = QwenAgent()
                self.assertIsNone(agent.decide(
                    {"screenshot": str(self.image), "width": 64, "height": 96},
                    "Public goal", [],
                ))
        long_thought = "x" * 10000
        with patch.object(api, "validate_configuration", return_value=self.configuration), \
             patch.object(api, "request_action", return_value=
                          json.dumps({"action": "tap", "coords": [14, 63],
                                      "thought": long_thought})):
            agent = QwenAgent()
            result = agent.decide(
                {"screenshot": str(self.image), "width": 64, "height": 96},
                "Public goal", [],
            )
            self.assertEqual(result["action"], "tap")
            self.assertEqual(result["thought"], long_thought)

    def test_raw_text_is_never_extracted_repaired_or_stripped(self):
        for raw_text in ("  " + RAW_ACTION + "\n", "```json\n" + RAW_ACTION + "\n```",
                         "Here is the action: " + RAW_ACTION, '{"action":',
                         '{"action":"tap","coords":"[14,63]"}',
                         '{"action":"tap","coords":[true,-1]}'):
            with self.subTest(raw_text=raw_text):
                self.call.return_value = raw_text
                self.assertEqual(self.invoke(), raw_text)

    def test_incorrect_image_dimensions_and_non_png_fail_before_request(self):
        with self.assertRaises(ValueError):
            api.request_action(str(self.image), "Public goal", 65, 96, configuration=self.configuration)
        image = self.image.with_suffix(".jpg")
        Image.new("RGB", (64, 96), "blue").save(image)
        with self.assertRaises(ValueError):
            api.request_action(str(image), "Public goal", 64, 96, configuration=self.configuration)
        self.call.assert_not_called()

    def test_single_request_stats_are_true_for_both_routes(self):
        for base_url in ("", BASE_URL):
            with self.subTest(base_url=base_url):
                self.configuration = replace(self.configuration, base_url=base_url)
                stats = {"stale": "remove me"}
                self.invoke(transport_stats=stats)
                self.assertNotIn("stale", stats)
                self.assertEqual(stats["attempts"], 1)
                self.assertEqual(stats["retries"], 0)
                self.assertGreaterEqual(stats["elapsed_seconds"], 0)
                self.assertFalse(stats["total_deadline_enforced"])
                self.assertFalse(stats["deadline_exhausted"])
                self.assertEqual(stats["request_timeout_enforced"], bool(base_url))
                self.assertEqual(stats["api_protocol"], "openai_compatible" if base_url else "dashscope_native")
                self.assertEqual(stats["errors"], [])
                self.assertEqual(stats["usage"], {})

    def test_error_stats_never_record_exception_text_or_request_material(self):
        error = QwenAPIError("HTTP 429 " + TEST_KEY + " PRIVATE_SENTINEL data:image/png;base64,aW1hZ2U=",
                             error_kind="HTTPStatusError", status_code=429)
        self.call.side_effect = error
        stats = {}
        with self.assertRaises(QwenAPIError) as caught:
            self.invoke(transport_stats=stats)
        self.assertIs(caught.exception, error)
        self.call.assert_called_once()
        self.assertEqual(stats["attempts"], 1)
        self.assertEqual(stats["retries"], 0)
        serialized = json.dumps(stats)
        self.assertNotIn(TEST_KEY, serialized)
        self.assertNotIn("PRIVATE_SENTINEL", serialized)
        self.assertNotIn("aW1hZ2U=", serialized)
        self.assertEqual(stats["errors"], [{"type": "QwenAPIError", "cause_types": [],
                                            "http_status": 429, "kind": "HTTPStatusError"}])

    def test_unusable_completion_is_one_invalid_decision_with_safe_status(self):
        for kind in ("EmptyCompletion", "OutputTokenLimit", "ModelRefusal", "ContentFiltered"):
            with self.subTest(kind=kind):
                self.call.reset_mock()
                self.call.side_effect = CloudModelOutputError(kind)
                stats = {}
                self.assertIsNone(self.invoke(transport_stats=stats))
                self.call.assert_called_once()
                self.assertEqual(stats["model_output_status"], kind)
                self.assertEqual(stats["attempts"], 1)
                self.assertEqual(stats["retries"], 0)
                self.assertEqual(stats["errors"], [])

    def test_full_completion_log_redacts_api_key_without_rewriting_model_text(self):
        raw_text = '{"action":"done","coords":[],"target":"' + TEST_KEY + '"}'
        self.call.return_value = raw_text
        self.assertEqual(self.invoke(), raw_text)
        output = str(self.output.call_args)
        self.assertIn("Qwen 完整模型回复", output)
        self.assertIn("[REDACTED]", output)
        self.assertNotIn(TEST_KEY, output)

    def legacy_call(self, **kwargs):
        with patch.object(api, "validate_configuration", return_value=self.configuration):
            return api.get_action_and_coordinates(
                str(self.image), "Public goal", 64, 96,
                [{"private_check": "PRIVATE_SENTINEL"}], history=self.history, **kwargs)

    def test_legacy_entry_point_maps_normalized_coordinates_to_output_display(self):
        expected = dict(json.loads(RAW_ACTION), coords=[0, 6])
        self.assertEqual(self.legacy_call(), expected)
        self.assertEqual(self.legacy_call(coordinate_space="normalized_1000"), expected)
        self.assertNotIn("PRIVATE_SENTINEL", str(self.call.call_args))
        self.call.return_value = '{"action":"tap","coords":[999,999]}'
        self.assertEqual(self.legacy_call(), {"action": "tap", "coords": [63, 95]})

    def test_legacy_entry_point_rejects_pixel_and_unknown_protocol_before_api(self):
        for options in ({"coordinate_space": "image_pixels"}, {"coordinate_space": "guess"},
                        {"image_coordinate_contract": True}):
            with self.subTest(options=options), patch.object(api, "validate_configuration") as validate:
                with self.assertRaises(ValueError):
                    api.get_action_and_coordinates(
                        str(self.image), "Public goal", 64, 96, [], **options)
                validate.assert_not_called()
        self.call.assert_not_called()

    def test_legacy_entry_point_accepts_formatting_without_changing_coordinates(self):
        expected = dict(json.loads(RAW_ACTION), coords=[0, 6])
        for raw_text in ("```json\n" + RAW_ACTION + "\n```", "Result: " + RAW_ACTION):
            with self.subTest(raw_text=raw_text):
                self.call.return_value = raw_text
                self.assertEqual(self.legacy_call(), expected)

    def test_legacy_entry_point_rejects_invalid_model_decisions(self):
        for raw_text in ("not JSON", '{"action":', '{"action":"tap","coords":"[14,63]"}',
                         '{"action":"tap","coords":[true,63]}',
                         '{"action":"tap","coords":[1000,63]}',
                         '{"action":"tap","coords":[14,1000]}',
                         '{"action":"tap","coords":[14.0,63]}',
                         '{"action":"tap","action":"done","coords":[]}',
                         '{"action":"tap","coords":[NaN,63]}', "[]"):
            with self.subTest(raw_text=raw_text):
                self.call.return_value = raw_text
                self.assertIsNone(self.legacy_call())

    def test_legacy_provider_failure_propagates_without_resampling(self):
        self.call.side_effect = QwenAPIError("HTTP 429")
        with self.assertRaises(QwenAPIError):
            self.legacy_call()
        self.call.assert_called_once()

    def test_explicit_unsupported_transport_options_fail_before_request(self):
        for changes in ({"proxy_mode": "direct"}, {"total_timeout_seconds": 30}, {"base_url": None}):
            with self.subTest(changes=changes):
                self.configuration = replace(api.QwenConfiguration(api_key=TEST_KEY), **changes)
                with self.assertRaises(ValueError):
                    self.invoke()
        self.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
