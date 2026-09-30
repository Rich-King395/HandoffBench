"""Offline provider contracts and bounded HTTP retries, with no GUI/device use."""
from __future__ import annotations

import asyncio
import base64
from contextlib import contextmanager, redirect_stdout
from dataclasses import replace
import importlib
import io
import json
import os
from pathlib import Path
import ssl
import tempfile
import time
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from resumebench.models import api_method_openai as openai_api
from resumebench.models import api_method_claude as claude_api
from resumebench.models import cloud_common as common

SECRET = "offline-test-secret"
REPLY = '{"action":"tap","target":"Continue","coords":[16,32]}'


def completion(api, text=REPLY):
    if api is openai_api:
        return {"status": "completed", "output": [{"type": "message", "role": "assistant", "status": "completed",
            "content": [{"type": "output_text", "text": text}]}],
            "usage": {"input_tokens": 20, "output_tokens": 10, "total_tokens": 30,
                      "input_tokens_details": {"cached_tokens": 3}}}
    return {"type": "message", "role": "assistant", "stop_reason": "end_turn",
        "content": [{"type": "text", "text": text}], "usage": {"input_tokens": 20, "output_tokens": 10,
        "cache_creation_input_tokens": 2, "cache_read_input_tokens": 3}}


def model_output_completion(api, kind):
    """Valid vendor envelopes whose text must never become an executable action."""
    body = completion(api, "" if kind == "empty" else REPLY)
    if api is openai_api:
        if kind == "refusal":
            body["output"][0]["content"].append({"type": "refusal", "refusal": SECRET})
        elif kind == "truncated":
            body["status"] = "incomplete"
            body["incomplete_details"] = {"reason": "max_output_tokens"}
            body["output"][0]["status"] = "incomplete"
    elif kind in ("refusal", "truncated"):
        body["stop_reason"] = "refusal" if kind == "refusal" else "max_tokens"
    return body


class CloudTransportTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.image = self.directory / "screen.png"
        Image.new("RGB", (32, 64), "white").save(self.image)
        self.stats = {}
        self.requests = []
        self.output = io.StringIO()
        output = redirect_stdout(self.output)
        output.__enter__()
        self.addCleanup(output.__exit__, None, None, None)

    def configuration(self, api, **kwargs):
        cls = api.OpenAIConfiguration if api is openai_api else api.ClaudeConfiguration
        base_url = "https://offline.invalid/v1" if api is openai_api else "https://offline.invalid/v1/messages"
        return cls(api_key=SECRET, base_url=base_url, timeout_seconds=1,
                   total_timeout_seconds=kwargs.pop("total_timeout_seconds", 2), **kwargs)

    def request(self, api=openai_api, configuration=None, **kwargs):
        return api.request_action(self.image, "Tap Continue", 32, 64,
            configuration=configuration or self.configuration(api), transport_stats=self.stats, **kwargs)

    @contextmanager
    def transport(self, handler, *, backoff=(0.001, 0.002)):
        async def record(request):
            self.requests.append(request)
            result = handler(request)
            return await result if hasattr(result, "__await__") else result
        client = httpx.AsyncClient(transport=httpx.MockTransport(record), trust_env=False)
        with patch.object(common, "_http_client", return_value=client), \
                patch.object(common, "RETRY_BACKOFF_SECONDS", backoff):
            yield client

    def assert_private(self, error=None):
        recorded = json.dumps(self.stats) + self.output.getvalue() + (str(error) if error else "")
        for private in (SECRET, "offline.invalid", "data:image/png", "PRIVATE_XML", "PRIVATE_TAKEOVER"):
            self.assertNotIn(private, recorded)

    def test_wire_formats_headers_history_usage_and_visible_reply(self):
        for api in (openai_api, claude_api):
            with self.subTest(provider=api.__name__):
                self.requests.clear()
                history = [{"action": "tap", "target": f"public-{index}", "input_text": "safe",
                            "xml": "PRIVATE_XML", "takeover": "PRIVATE_TAKEOVER"} for index in range(7)]
                with self.transport(lambda request: httpx.Response(200, json=completion(api))):
                    self.assertEqual(self.request(api, history=history), REPLY)
                request = self.requests[0]
                payload = json.loads(request.content)
                self.assertEqual(payload["model"], api.DEFAULT_MODEL)
                self.assertFalse(payload["stream"])
                self.assertEqual(self.stats["attempts"], 1)
                self.assertEqual(self.stats["usage"]["input_tokens"], 20)
                if api is openai_api:
                    self.assertEqual(request.url.path, "/v1/responses")
                    self.assertEqual(request.headers["authorization"], "Bearer " + SECRET)
                    self.assertNotIn("x-api-key", request.headers)
                    self.assertFalse(payload["store"])
                    self.assertEqual(payload["reasoning"], {"effort": "none"})
                    self.assertNotIn("text", payload)
                    self.assertNotIn("response_format", payload)
                    blocks = payload["input"][0]["content"]
                    self.assertEqual(blocks[0]["type"], "input_image")
                    encoded = blocks[0]["image_url"].split(",", 1)[1]
                    prompt = blocks[1]["text"]
                else:
                    self.assertEqual(request.url.path, "/v1/messages")
                    self.assertEqual(request.headers["x-api-key"], SECRET)
                    self.assertEqual(request.headers["anthropic-version"], "2023-06-01")
                    self.assertNotIn("authorization", request.headers)
                    self.assertEqual(payload["thinking"], {"type": "disabled"})
                    blocks = payload["messages"][0]["content"]
                    encoded = blocks[0]["source"]["data"]
                    self.assertEqual(blocks[0]["source"]["media_type"], "image/png")
                    prompt = blocks[1]["text"]
                self.assertEqual(base64.b64decode(encoded), self.image.read_bytes())
                for label in ("PRIVATE_XML", "PRIVATE_TAKEOVER"):
                    self.assertNotIn(label, prompt)
                self.assertIn("public-0", prompt)
                self.assertIn("public-1", prompt)
                self.assertIn("public-2", prompt)
                self.assertIn("public-6", prompt)
                self.assertIn("image_pixels", prompt)
                self.assertIn("long_press", prompt)
                self.assertIn("drag", prompt)
                self.assertIn(REPLY, self.output.getvalue())
                self.assert_private()

    def test_claude_uses_complete_default_and_custom_endpoint_without_appending(self):
        configurations = (
            (claude_api.ClaudeConfiguration(api_key=SECRET), "https://api.anthropic.com/v1/messages"),
            (self.configuration(claude_api), "https://offline.invalid/v1/messages"),
            (replace(self.configuration(claude_api),
                     base_url="https://offline.invalid/gateway/anthropic/v1/messages"),
             "https://offline.invalid/gateway/anthropic/v1/messages"),
        )
        for configuration, expected_url in configurations:
            with self.subTest(endpoint=expected_url):
                self.requests.clear()
                with self.transport(lambda request: httpx.Response(200, json=completion(claude_api))):
                    self.assertEqual(self.request(claude_api, configuration=configuration), REPLY)
                self.assertEqual(len(self.requests), 1)
                self.assertEqual(str(self.requests[0].url), expected_url)

    def test_identical_payload_retried_at_most_three_times(self):
        for api in (openai_api, claude_api):
            with self.subTest(provider=api.__name__):
                self.requests.clear()
                async def handler(request):
                    if len(self.requests) < 3:
                        raise httpx.ConnectError(SECRET, request=request)
                    return httpx.Response(200, json=completion(api))
                with self.transport(handler):
                    self.assertEqual(self.request(api), REPLY)
                self.assertEqual(len(self.requests), 3)
                self.assertEqual(self.stats["retries"], 2)
                self.assertEqual(len({request.content for request in self.requests}), 1)
                self.assert_private()

    def test_transport_failure_is_sanitized_after_two_retries(self):
        def handler(request):
            raise httpx.ReadError(SECRET + "data:image/png;base64,PRIVATE_XML", request=request)
        with self.transport(handler), self.assertRaises(common.CloudAPIError) as caught:
            self.request()
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(self.stats["attempts"], 3)
        self.assertIn("ReadError", str(caught.exception))
        self.assert_private(caught.exception)

    def test_http_error_and_redirect_never_retry_or_log_response_body(self):
        for status in (301, 400, 401, 403, 429, 500, 503):
            with self.subTest(status=status):
                self.requests.clear()
                with self.transport(lambda request: httpx.Response(status, text=SECRET,
                        headers={"location": "https://private.invalid"})), self.assertRaises(common.CloudAPIError) as caught:
                    self.request()
                self.assertEqual(len(self.requests), 1)
                self.assertEqual(caught.exception.status_code, status)
                self.assert_private(caught.exception)

    def test_certificate_and_local_protocol_errors_never_retry(self):
        for kind in ("certificate", "local", "unsupported"):
            with self.subTest(kind=kind):
                self.requests.clear()
                def handler(request):
                    if kind == "local":
                        raise httpx.LocalProtocolError(SECRET, request=request)
                    if kind == "unsupported":
                        raise httpx.UnsupportedProtocol(SECRET, request=request)
                    try:
                        raise ssl.SSLCertVerificationError(SECRET)
                    except ssl.SSLCertVerificationError as error:
                        raise httpx.ConnectError(SECRET, request=request) from error
                with self.transport(handler), self.assertRaises(common.CloudAPIError) as caught:
                    self.request()
                self.assertEqual(len(self.requests), 1)
                self.assert_private(caught.exception)

    def test_total_deadline_cancels_slow_request_and_closes_client(self):
        cancelled = []
        async def handler(request):
            try:
                await asyncio.sleep(5)
            finally:
                cancelled.append(True)
            return httpx.Response(200, json=completion(openai_api))
        started = time.monotonic()
        with self.transport(handler) as client, self.assertRaises(common.CloudAPIError) as caught:
            self.request(configuration=self.configuration(openai_api, total_timeout_seconds=0.05))
        self.assertLess(time.monotonic() - started, 1)
        self.assertEqual(cancelled, [True])
        self.assertTrue(client.is_closed)
        self.assertTrue(self.stats["deadline_exhausted"])
        self.assertEqual(self.stats["attempts"], 1)
        self.assertIn("TotalDeadlineExceeded", str(caught.exception))

    def test_backoff_does_not_exceed_total_deadline(self):
        def handler(request):
            raise httpx.ConnectError(SECRET, request=request)
        with self.transport(handler, backoff=(1.0, 2.0)), self.assertRaises(common.CloudAPIError):
            self.request(configuration=self.configuration(openai_api, total_timeout_seconds=0.05))
        self.assertEqual(len(self.requests), 1)
        self.assertTrue(self.stats["deadline_exhausted"])

    def test_bad_response_shapes_and_json_do_not_retry(self):
        bodies = [None, [], {"status": "completed"}, {"status": "incomplete", "output": []}]
        for body in bodies:
            with self.subTest(body=body):
                self.requests.clear()
                with self.transport(lambda request: httpx.Response(200, json=body)), self.assertRaises(common.CloudAPIError):
                    self.request()
                self.assertEqual(len(self.requests), 1)
        self.requests.clear()
        with self.transport(lambda request: httpx.Response(200, text=SECRET)), self.assertRaises(common.CloudAPIError) as caught:
            self.request()
        self.assertEqual(caught.exception.error_kind, "InvalidJSONResponse")
        self.assertEqual(len(self.requests), 1)
        self.assert_private(caught.exception)

    def test_model_refusal_output_limit_and_empty_completion_consume_invalid_decision(self):
        kinds = {"refusal": "ModelRefusal", "truncated": "OutputTokenLimit", "empty": "EmptyCompletion"}
        for api in (openai_api, claude_api):
            for kind, expected in kinds.items():
                with self.subTest(api=api.__name__, kind=kind):
                    self.requests.clear()
                    body = model_output_completion(api, kind)
                    with self.transport(lambda request: httpx.Response(200, json=body)):
                        self.assertIsNone(self.request(api))
                    self.assertEqual(len(self.requests), 1)
                    self.assertEqual(self.stats["model_output_status"], expected)
                    self.assertEqual(self.stats["errors"], [])
                    self.assertEqual(self.stats["usage"]["input_tokens"], 20)
                    self.assertNotIn(REPLY, self.output.getvalue())
                    self.assert_private()
        self.requests.clear()
        body = model_output_completion(openai_api, "truncated")
        body["incomplete_details"]["reason"] = "content_filter"
        with self.transport(lambda request: httpx.Response(200, json=body)):
            self.assertIsNone(self.request())
        self.assertEqual(self.stats["model_output_status"], "ContentFiltered")
        self.assertEqual(len(self.requests), 1)

    def test_tools_and_malformed_outer_envelopes_remain_api_errors(self):
        for api in (openai_api, claude_api):
            for kind in ("tool", "missing_content", "wrong_role", "failed", "unknown_stop"):
                with self.subTest(api=api.__name__, kind=kind):
                    self.requests.clear()
                    body = model_output_completion(api, "refusal")
                    if api is openai_api:
                        if kind == "tool":
                            body["output"].append({"type": "function_call", "arguments": SECRET})
                        elif kind == "missing_content":
                            body["output"][0].pop("content")
                        elif kind == "wrong_role":
                            body["output"][0]["role"] = "user"
                        elif kind == "failed":
                            body["status"] = "failed"
                        else:
                            body["status"] = "incomplete"
                            body["incomplete_details"] = {"reason": "unknown"}
                    else:
                        if kind == "tool":
                            body["content"].append({"type": "tool_use", "input": SECRET})
                        elif kind == "missing_content":
                            body.pop("content")
                        elif kind == "wrong_role":
                            body["role"] = "user"
                        elif kind == "failed":
                            body["type"] = "error"
                        else:
                            body["stop_reason"] = "unknown"
                    with self.transport(lambda request: httpx.Response(200, json=body)), self.assertRaises(common.CloudAPIError):
                        self.request(api)
                    self.assertEqual(len(self.requests), 1)
                    self.assertNotIn("model_output_status", self.stats)
                    self.assert_private()

    def test_invalid_action_json_is_not_repaired_or_resampled_by_transport(self):
        for api in (openai_api, claude_api):
            self.requests.clear()
            with self.transport(lambda request: httpx.Response(200, json=completion(api, "not action JSON"))):
                self.assertEqual(self.request(api), "not action JSON")
            self.assertEqual(len(self.requests), 1)

    def test_usage_allows_only_safe_nonnegative_integer_token_counts(self):
        body = completion(openai_api)
        body["usage"].update(api_key=SECRET, input_tokens=True, output_tokens=-5,
                             total_tokens="SECRET", cache_read_input_tokens=1.5)
        body["usage"]["input_tokens_details"].update(secret=SECRET, cache_write_tokens=2)
        body["usage"]["output_tokens_details"] = {"reasoning_tokens": 2, "url": "private.invalid"}
        with self.transport(lambda request: httpx.Response(200, json=body)):
            self.request()
        self.assertEqual(self.stats["usage"], {"input_tokens_details": {"cached_tokens": 3, "cache_write_tokens": 2},
                                             "output_tokens_details": {"reasoning_tokens": 2}})
        self.assert_private()

    def test_exact_credential_echo_is_redacted_from_reply_and_output(self):
        with self.transport(lambda request: httpx.Response(200, json=completion(openai_api, SECRET))):
            self.assertEqual(self.request(), "[REDACTED]")
        self.assert_private()

    def test_import_does_not_read_credentials_dotenv_or_contact_network(self):
        with patch("dotenv.load_dotenv", side_effect=AssertionError("eager dotenv")), \
                patch("httpx.AsyncClient", side_effect=AssertionError("eager client")):
            importlib.reload(openai_api)
            importlib.reload(claude_api)

    def test_dotenv_does_not_override_shell_and_key_is_not_in_repr(self):
        for api, prefix, key_name in ((openai_api, "OPENAI", "OPENAI_API_KEY"),
                                     (claude_api, "CLAUDE", "ANTHROPIC_API_KEY")):
            env_file = self.directory / (prefix + ".env")
            env_file.write_text(f"{key_name}=file-key\n{prefix}_MODEL=file-model\n{prefix}_MAX_OUTPUT_TOKENS=777\n")
            with patch.dict(os.environ, {key_name: SECRET, f"{prefix}_MODEL": "shell-model"}, clear=True), \
                    patch.object(api, "ENV_FILE", env_file), patch("httpx.AsyncClient", side_effect=AssertionError("network")):
                configuration = api.validate_configuration()
            self.assertEqual(configuration.api_key, SECRET)
            self.assertEqual(configuration.model, "shell-model")
            self.assertEqual(configuration.max_output_tokens, 777)
            self.assertEqual(configuration.proxy_mode, "environment")
            self.assertNotIn(SECRET, repr(configuration))

    def test_configuration_rejects_invalid_values_without_exposing_them(self):
        invalid = {"OPENAI_API_KEY": "", "OPENAI_MODEL": "bad model", "OPENAI_BASE_URL": "https://user:SECRET@invalid/",
                   "OPENAI_TIMEOUT_SECONDS": "nan", "OPENAI_TOTAL_TIMEOUT_SECONDS": "0",
                   "OPENAI_PROXY_MODE": "garbage", "OPENAI_MAX_OUTPUT_TOKENS": "-1"}
        for key, value in invalid.items():
            with self.subTest(key=key), patch.dict(os.environ, {"OPENAI_API_KEY": SECRET, key: value}, clear=True), \
                    patch.object(openai_api, "ENV_FILE", self.directory / "missing"), self.assertRaises(ValueError) as caught:
                openai_api.validate_configuration()
            self.assertNotIn(SECRET, str(caught.exception))
            self.assertNotIn("user:SECRET", str(caught.exception))

    def test_proxy_choice_is_client_local_and_redirects_are_disabled(self):
        for mode in ("direct", "environment"):
            with patch.dict(os.environ, {"HTTPS_PROXY": "http://127.0.0.1:7890", "NO_PROXY": "localhost"}):
                before = dict(os.environ)
                with patch("httpx.AsyncClient") as factory:
                    common._http_client(self.configuration(openai_api, proxy_mode=mode))
                    factory.assert_called_once_with(trust_env=mode == "environment", follow_redirects=False)
                self.assertEqual(dict(os.environ), before)

    def test_dimension_mismatch_and_local_bad_configuration_never_send_request(self):
        with patch.object(common, "_http_client") as factory, self.assertRaises(ValueError):
            openai_api.request_action(self.image, "task", 33, 64, configuration=self.configuration(openai_api))
        factory.assert_not_called()
        with patch.object(common, "_http_client") as factory, self.assertRaises(ValueError):
            self.request(configuration=replace(self.configuration(openai_api), timeout_seconds=True))
        factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
