"""Offline Qwen transport checks: fake SDKs, temporary images, no credentials."""

import base64
from copy import deepcopy
from pathlib import Path
import subprocess
import sys
import tempfile
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from tests.paths import PROJECT_ROOT
from resumebench.models import api_method_qwen as api
from resumebench.models.cloud_common import CloudModelOutputError
from resumebench.models.qwen_model import MODEL_ID, ENABLE_THINKING
from resumebench.models.qwen_transport import QwenAPIError, request_text


BASE_URL = "https://token-plan.cn-beijing.maas.aliyuncs.com/compatible-mode/v1"
TEST_KEY = "sk-offline-test-key"
RAW_ACTION = '{"action":"tap","coords":[500,999],"target":"Public target"}'


class QwenTransportTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.image = self.directory / "public screenshot.png"
        Image.new("RGB", (64, 96), "blue").save(self.image)
        self.messages = [{"role": "user", "content": [
            {"image": self.image.as_uri(), "min_pixels": 64 * 96, "max_pixels": 64 * 96},
            {"text": "Public goal\nPrevious public target\ncoords use image_pixels."},
        ]}]
        self.client = Mock()
        self.client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=RAW_ACTION))])
        self.factory = Mock(return_value=self.client)
        self.native_call = Mock(return_value=SimpleNamespace(
            status_code=200,
            output=SimpleNamespace(choices=[SimpleNamespace(
                message=SimpleNamespace(content=[{"text": RAW_ACTION}]))])))
        compatible = ModuleType("openai")
        compatible.OpenAI = self.factory
        native = ModuleType("dashscope")
        native.MultiModalConversation = SimpleNamespace(call=self.native_call)
        context = patch.dict(sys.modules, {"openai": compatible, "dashscope": native})
        context.start()
        self.addCleanup(context.stop)

    def compatible_request(self, **kwargs):
        return request_text(self.messages, api_key=TEST_KEY, base_url=BASE_URL, **kwargs)

    def test_import_does_not_load_provider_sdks_or_credentials(self):
        script = """
import builtins, io, os, sys
original_import = builtins.__import__
original_open = builtins.open
original_io_open = io.open

def guarded_import(name, *args, **kwargs):
    if name.split('.')[0] in {'dotenv', 'openai', 'dashscope'}:
        raise AssertionError('Transport imported an SDK or dotenv at module import')
    return original_import(name, *args, **kwargs)

def guarded_open(original):
    def open_file(file, *args, **kwargs):
        if not isinstance(file, int) and os.path.basename(os.fspath(file)) == '.env':
            raise AssertionError('Transport read .env at module import')
        return original(file, *args, **kwargs)
    return open_file

builtins.__import__ = guarded_import
builtins.open = guarded_open(original_open)
io.open = guarded_open(original_io_open)
from resumebench.models.qwen_transport import QwenAPIError, request_text
from resumebench.models.api_method_qwen import QwenConfiguration, request_action
assert QwenConfiguration(api_key="offline").model == "qwen3.8-flash"
assert issubclass(QwenAPIError, RuntimeError)
assert not {'dotenv', 'openai', 'dashscope'} & set(sys.modules)
"""
        result = subprocess.run([sys.executable, "-c", script], cwd=PROJECT_ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_compatible_request_uses_token_plan_url_timeout_and_no_retry(self):
        self.assertEqual(self.compatible_request(), RAW_ACTION)
        self.factory.assert_called_once_with(api_key=TEST_KEY, base_url=BASE_URL,
                                             timeout=120, max_retries=0)
        self.client.chat.completions.create.assert_called_once()
        request = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(request["model"], MODEL_ID)
        self.assertEqual(request["extra_body"], {"enable_thinking": ENABLE_THINKING})
        self.assertEqual(request["max_tokens"], 2048)
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.client.close.assert_called_once()
        self.native_call.assert_not_called()

    def test_qwen_action_request_preserves_exact_image_area_hints_through_sdk(self):
        configuration = api.QwenConfiguration(api_key=TEST_KEY, base_url=BASE_URL)
        self.assertEqual(api.request_action(str(self.image), "Public goal", 64, 96,
                                            configuration=configuration), RAW_ACTION)
        self.client.chat.completions.create.assert_called_once()
        request = self.client.chat.completions.create.call_args.kwargs
        content = request["messages"][0]["content"]
        self.assertEqual([part["type"] for part in content], ["image_url", "text"])
        self.assertEqual(content[0]["min_pixels"], 64 * 96)
        self.assertEqual(content[0]["max_pixels"], 64 * 96)
        encoded = content[0]["image_url"]["url"].split(",", 1)[1]
        self.assertEqual(base64.b64decode(encoded, validate=True), self.image.read_bytes())
        self.assertIn("Coordinate protocol: normalized_1000", content[1]["text"])
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertEqual(request["extra_body"], {"enable_thinking": False})

    def test_local_png_and_jpeg_are_encoded_without_resizing_or_pixel_changes(self):
        for extension, mime in (("png", "image/png"), ("jpg", "image/jpeg")):
            with self.subTest(extension=extension):
                path = self.directory / ("截图 with spaces." + extension)
                Image.new("RGB", (64, 96), "red").save(path)
                self.messages[0]["content"][0]["image"] = path.as_uri()
                before = deepcopy(self.messages)
                self.compatible_request()
                request = self.client.chat.completions.create.call_args.kwargs
                content = request["messages"][0]["content"]
                self.assertEqual(content[0]["type"], "image_url")
                self.assertEqual(content[0]["image_url"]["detail"], "high")
                header, encoded = content[0]["image_url"]["url"].split(",", 1)
                self.assertEqual(header, "data:" + mime + ";base64")
                self.assertEqual(base64.b64decode(encoded, validate=True), path.read_bytes())
                self.assertEqual(content[0]["min_pixels"], 64 * 96)
                self.assertEqual(content[0]["max_pixels"], 64 * 96)
                self.assertEqual(content[1], {"type": "text", "text": before[0]["content"][1]["text"]})
                self.assertEqual(self.messages, before)
                self.assertNotIn("file://", str(request))

    def test_payload_keeps_public_message_order_and_excludes_private_metadata(self):
        self.messages.insert(0, {"role": "system", "content": [{"text": "Public instructions"}]})
        self.messages[1]["xml"] = "PRIVATE_XML_SENTINEL"
        self.messages[1]["content"][0]["private_check"] = "PRIVATE_CHECK_SENTINEL"
        self.messages[1]["content"][1]["xml"] = "PRIVATE_CONTROL_SENTINEL"
        before = deepcopy(self.messages)
        self.compatible_request()
        payload = self.client.chat.completions.create.call_args.kwargs["messages"]
        self.assertEqual([message["role"] for message in payload], ["system", "user"])
        self.assertEqual(payload[0]["content"], [{"type": "text", "text": "Public instructions"}])
        self.assertEqual([part["type"] for part in payload[1]["content"]], ["image_url", "text"])
        self.assertIn("Public goal", payload[1]["content"][1]["text"])
        self.assertIn("Previous public target", payload[1]["content"][1]["text"])
        self.assertNotIn("PRIVATE", str(payload))
        self.assertEqual(self.messages, before)

    def test_remote_and_data_image_urls_are_forwarded_without_fetching(self):
        for url in ("https://example.invalid/public.png", "data:image/png;base64,aW1hZ2U="):
            with self.subTest(url=url):
                self.messages[0]["content"][0]["image"] = url
                self.compatible_request()
                payload = self.client.chat.completions.create.call_args.kwargs["messages"]
                self.assertEqual(payload[0]["content"][0]["image_url"]["url"], url)

    def test_explicit_request_options_are_forwarded(self):
        self.compatible_request(model="custom-qwen", enable_thinking=True,
                                timeout_seconds=37.5, max_tokens=32)
        self.assertEqual(self.factory.call_args.kwargs["timeout"], 37.5)
        request = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(request["model"], "custom-qwen")
        self.assertEqual(request["extra_body"], {"enable_thinking": True})
        self.assertEqual(request["response_format"], {"type": "json_object"})
        self.assertEqual(request["max_tokens"], 32)

    def test_response_text_and_coordinate_values_are_not_rewritten(self):
        for raw_text in (RAW_ACTION, "  " + RAW_ACTION + "\n", '{"action":"tap","coords":[-1,true]}',
                         '{"action":"tap","coords":[1.0,1000]}',
                         '```json\n{"action":"tap","coords":"[500,500]"}\n```'):
            with self.subTest(raw_text=raw_text):
                self.client.chat.completions.create.return_value.choices[0].message.content = raw_text
                self.assertEqual(self.compatible_request(), raw_text)

    def test_compatible_provider_failure_raises_once_and_closes_client(self):
        self.client.chat.completions.create.side_effect = RuntimeError(
            "HTTP 429: quota exhausted; key=" + TEST_KEY + " data:image/png;base64,aW1hZ2U=")
        with self.assertRaises(QwenAPIError) as caught:
            self.compatible_request()
        self.assertIn("429", str(caught.exception))
        self.assertNotIn(TEST_KEY, str(caught.exception))
        self.assertNotIn("aW1hZ2U=", str(caught.exception))
        self.client.chat.completions.create.assert_called_once()
        self.client.close.assert_called_once()
        self.native_call.assert_not_called()

    def test_client_initialization_failure_is_a_provider_error(self):
        self.factory.side_effect = RuntimeError("connection failed")
        with self.assertRaisesRegex(QwenAPIError, "connection failed"):
            self.compatible_request()
        self.factory.assert_called_once()
        self.client.chat.completions.create.assert_not_called()

    def test_nontext_compatible_reply_is_a_response_shape_error(self):
        for content in ([], 123):
            with self.subTest(content=content):
                self.client.chat.completions.create.return_value.choices[0].message.content = content
                with self.assertRaises(QwenAPIError):
                    self.compatible_request()

    def test_native_fallback_preserves_original_dashscope_messages(self):
        before = deepcopy(self.messages)
        for base_url in (None, ""):
            with self.subTest(base_url=base_url):
                self.native_call.reset_mock()
                self.assertEqual(request_text(self.messages, api_key=TEST_KEY, base_url=base_url), RAW_ACTION)
                self.native_call.assert_called_once_with(
                    model=MODEL_ID, messages=before, api_key=TEST_KEY, enable_thinking=ENABLE_THINKING,
                    max_tokens=2048)
                self.assertEqual(self.messages, before)
        self.factory.assert_not_called()

    def test_native_provider_status_failure_is_not_swallowed(self):
        self.native_call.return_value = SimpleNamespace(status_code=401,
                                                        message="bad key " + TEST_KEY)
        with self.assertRaises(QwenAPIError) as caught:
            request_text(self.messages, api_key=TEST_KEY)
        self.assertIn("401", str(caught.exception))
        self.assertNotIn(TEST_KEY, str(caught.exception))
        self.native_call.assert_called_once()
        self.factory.assert_not_called()

    def test_native_sdk_exception_is_a_provider_error(self):
        self.native_call.side_effect = RuntimeError("network unavailable")
        with self.assertRaisesRegex(QwenAPIError, "network unavailable"):
            request_text(self.messages, api_key=TEST_KEY)
        self.native_call.assert_called_once()

    def test_unusable_compatible_completions_are_model_output_errors(self):
        cases = [(None, None, None, "EmptyCompletion"),
                 ("", None, None, "EmptyCompletion"),
                 ("  ", None, None, "EmptyCompletion"),
                 (RAW_ACTION, "length", None, "OutputTokenLimit"),
                 (RAW_ACTION, "content_filter", None, "ContentFiltered"),
                 (None, "stop", "Cannot perform the task", "ModelRefusal")]
        for content, finish_reason, refusal, expected in cases:
            with self.subTest(expected=expected, content=content):
                self.client.chat.completions.create.reset_mock()
                self.client.close.reset_mock()
                self.client.chat.completions.create.return_value = SimpleNamespace(choices=[SimpleNamespace(
                    finish_reason=finish_reason, message=SimpleNamespace(content=content, refusal=refusal))])
                with self.assertRaises(CloudModelOutputError) as caught:
                    self.compatible_request()
                self.assertEqual(caught.exception.error_kind, expected)
                self.client.chat.completions.create.assert_called_once()
                self.client.close.assert_called_once()

    def test_unusable_native_completions_are_model_output_errors(self):
        cases = [(None, None, None, "EmptyCompletion"),
                 ([], None, None, "EmptyCompletion"),
                 ([{"text": ""}], None, None, "EmptyCompletion"),
                 ([{"text": "  "}], None, None, "EmptyCompletion"),
                 ([{"text": RAW_ACTION}], "length", None, "OutputTokenLimit"),
                 ([{"text": RAW_ACTION}], "content_filter", None, "ContentFiltered"),
                 (None, "stop", "Cannot perform the task", "ModelRefusal"),
                 ([{"refusal": "Cannot perform the task"}], "stop", None, "ModelRefusal")]
        for content, finish_reason, refusal, expected in cases:
            with self.subTest(expected=expected, content=content):
                self.native_call.reset_mock()
                self.native_call.return_value = SimpleNamespace(status_code=200,
                    output=SimpleNamespace(choices=[SimpleNamespace(finish_reason=finish_reason,
                        message=SimpleNamespace(content=content, refusal=refusal))]))
                with self.assertRaises(CloudModelOutputError) as caught:
                    request_text(self.messages, api_key=TEST_KEY)
                self.assertEqual(caught.exception.error_kind, expected)
                self.native_call.assert_called_once()

    def test_native_content_never_silently_discards_later_text_or_refusal(self):
        message = self.native_call.return_value.output.choices[0].message
        message.content = [{"text": RAW_ACTION}, {"text": RAW_ACTION}]
        self.assertEqual(request_text(self.messages, api_key=TEST_KEY), RAW_ACTION + "\n" + RAW_ACTION)
        message.content = [{"text": RAW_ACTION}, {"refusal": "Cannot perform the task"}]
        with self.assertRaises(CloudModelOutputError) as caught:
            request_text(self.messages, api_key=TEST_KEY)
        self.assertEqual(caught.exception.error_kind, "ModelRefusal")

    def test_missing_outer_completion_structure_remains_an_api_error(self):
        for response in (SimpleNamespace(), SimpleNamespace(choices=[]),
                         SimpleNamespace(choices=[SimpleNamespace(message=None)])):
            with self.subTest(response=response):
                self.client.chat.completions.create.return_value = response
                with self.assertRaises(QwenAPIError):
                    self.compatible_request()
        for response in (SimpleNamespace(status_code=200),
                         SimpleNamespace(status_code=200, output=SimpleNamespace(choices=[])),
                         SimpleNamespace(status_code=200, output=SimpleNamespace(choices=[SimpleNamespace(
                             message=SimpleNamespace(content={"text": RAW_ACTION}))]))):
            with self.subTest(response=response):
                self.native_call.return_value = response
                with self.assertRaises(QwenAPIError):
                    request_text(self.messages, api_key=TEST_KEY)

    def test_http_status_and_kind_reach_request_stats_without_private_error_text(self):
        for status_code in (401, 429):
            for base_url in ("", BASE_URL):
                with self.subTest(status=status_code, base_url=base_url):
                    self.client.chat.completions.create.reset_mock()
                    self.native_call.reset_mock()
                    error_text = f"HTTP {status_code}: {TEST_KEY} PRIVATE_SENTINEL"
                    if base_url:
                        provider_error = RuntimeError(error_text)
                        provider_error.status_code = status_code
                        self.client.chat.completions.create.side_effect = provider_error
                        expected_kind = "RuntimeError"
                    else:
                        self.native_call.return_value = SimpleNamespace(status_code=status_code, message=error_text)
                        expected_kind = "HTTPStatusError"
                    stats = {}
                    configuration = api.QwenConfiguration(api_key=TEST_KEY, base_url=base_url)
                    with self.assertRaises(QwenAPIError) as caught:
                        api.request_action(str(self.image), "Public goal", 64, 96,
                                           configuration=configuration, transport_stats=stats)
                    self.assertEqual(caught.exception.status_code, status_code)
                    self.assertEqual(caught.exception.error_kind, expected_kind)
                    self.assertNotIn(TEST_KEY, str(caught.exception))
                    self.assertEqual(stats["errors"][0]["http_status"], status_code)
                    self.assertEqual(stats["errors"][0]["kind"], expected_kind)
                    self.assertEqual(stats["attempts"], 1)
                    self.assertEqual(stats["retries"], 0)
                    self.assertNotIn(TEST_KEY, str(stats))
                    self.assertNotIn("PRIVATE_SENTINEL", str(stats))
                    if base_url:
                        self.client.chat.completions.create.assert_called_once()
                        self.native_call.assert_not_called()
                    else:
                        self.native_call.assert_called_once()
                        self.client.chat.completions.create.assert_not_called()

    def test_invalid_base_url_fails_before_sdk_request(self):
        for base_url in ("file:///tmp/qwen", "https://name:secret@example.invalid/v1",
                         "https://example.invalid/v1?api_key=secret", "https://example.invalid/#fragment"):
            with self.subTest(base_url=base_url), self.assertRaises(ValueError):
                request_text(self.messages, api_key=TEST_KEY, base_url=base_url)
        self.factory.assert_not_called()
        self.native_call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
