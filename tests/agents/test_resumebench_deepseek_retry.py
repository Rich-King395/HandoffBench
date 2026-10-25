"""Real-SDK, offline transport faults must not become extra GUI decisions."""

from __future__ import annotations

import asyncio
from contextlib import contextmanager, redirect_stdout
import io
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import ssl
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx
from openai import AsyncOpenAI
from PIL import Image

from resumebench.agents.deepseek import DeepSeekAgent
from resumebench.core.runner import run_task
from resumebench.models import api_method_deepseek as api
from tests.core.test_resumebench_runner import FakeChecker, FakeDevice


SECRET = "unit-test-secret"


def completion(content='{"action":"tap","coords":[4,4],"target":"Test"}'):
    return httpx.Response(200, json={
        "id": "offline-completion", "object": "chat.completion", "created": 1,
        "model": "offline-vision", "choices": [{"index": 0, "finish_reason": "stop",
            "message": {"role": "assistant", "content": content}}],
    })


class PngDevice(FakeDevice):
    def capture(self, directory, deadline=None):
        observation = super().capture(directory, deadline=deadline)
        observation.update(width=32, height=64)
        Image.new("RGB", (32, 64), "white").save(observation["screenshot"])
        return observation


class DeepSeekRetryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.screenshot = self.directory / "synthetic.png"
        Image.new("RGB", (32, 64), "white").save(self.screenshot)
        self.configuration = api.DeepSeekConfiguration(
            api_key=SECRET, base_url="https://offline.invalid/v1",
            model="offline-vision", timeout_seconds=1, total_timeout_seconds=2)
        self.requests = []
        self.factories = []
        self.stats = {}
        self.output = io.StringIO()
        stdout = redirect_stdout(self.output)
        stdout.__enter__()
        self.addCleanup(stdout.__exit__, None, None, None)

        # Import SDK resources before subsecond transport deadlines start.
        # This performs no request; cold initialization has its own test below.
        async def initialize_sdk():
            async with AsyncOpenAI(api_key=SECRET, http_client=httpx.AsyncClient(
                    transport=httpx.MockTransport(lambda request: completion()), trust_env=False)) as client:
                _ = client.chat.completions

        asyncio.run(initialize_sdk())

    @contextmanager
    def transport(self, handler, *, backoff=(0.001, 0.002)):
        async def record(request):
            self.requests.append(json.loads(request.content))
            return await handler(request)

        def http_client(_configuration):
            # Replace the transport at its construction boundary: creating an
            # unused real TLS client first can consume these short deadlines.
            # The real SDK still owns and closes the supplied mock HTTP client.
            return httpx.AsyncClient(transport=httpx.MockTransport(record), trust_env=False)

        def factory(**kwargs):
            self.factories.append(dict(kwargs))
            return AsyncOpenAI(**kwargs)

        with patch.object(api, "_openai_class", return_value=factory), \
                patch.object(api, "_http_client", side_effect=http_client), \
                patch.object(api, "RETRY_BACKOFF_SECONDS", backoff):
            yield

    def request(self, *, configuration=None):
        return api.request_action(self.screenshot, "Tap the public test button", 32, 64,
            configuration=configuration or self.configuration,
            history=[{"action": "back", "target": "public"}], transport_stats=self.stats)

    def assert_private(self, error=None):
        serialized = json.dumps(self.stats) + self.output.getvalue()
        if error is not None:
            serialized += str(error)
        self.assertNotIn(SECRET, serialized)
        self.assertNotIn("base64,", serialized)
        self.assertNotIn("offline.invalid", serialized)

    def test_two_connection_failures_then_success_send_identical_payload_three_times(self):
        timestamps = []

        async def handler(request):
            timestamps.append(time.monotonic())
            if len(self.requests) < 3:
                raise httpx.ConnectError(SECRET, request=request)
            return completion()

        with self.transport(handler, backoff=(0.02, 0.04)):
            result = self.request()
        self.assertEqual(json.loads(result)["action"], "tap")
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(self.requests, [self.requests[0]] * 3)
        self.assertEqual(self.stats["attempts"], 3)
        self.assertEqual(self.stats["retries"], 2)
        self.assertFalse(self.stats["deadline_exhausted"])
        self.assertGreaterEqual(timestamps[1] - timestamps[0], 0.019)
        self.assertGreaterEqual(timestamps[2] - timestamps[1], 0.039)
        self.assertTrue(all(value["max_retries"] == 0 for value in self.factories))
        self.assert_private()

    def test_transport_failure_stops_after_three_attempts_without_sdk_retries(self):
        async def handler(request):
            raise httpx.ConnectError(SECRET, request=request)

        with self.transport(handler), self.assertRaises(RuntimeError) as caught:
            self.request()
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(self.stats["attempts"], 3)
        self.assertEqual(self.stats["retries"], 2)
        self.assertIn("APIConnectionError", str(caught.exception))
        self.assert_private(caught.exception)

    def test_temporary_read_timeout_is_retryable(self):
        async def handler(request):
            if len(self.requests) == 1:
                raise httpx.ReadTimeout(SECRET, request=request)
            return completion()

        with self.transport(handler):
            self.request()
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(self.stats["retries"], 1)
        self.assert_private()

    def test_http_auth_rate_limit_and_service_errors_are_not_retried(self):
        for status in (400, 401, 402, 403, 429, 500, 503):
            with self.subTest(status=status):
                self.requests.clear()
                self.stats = {}

                async def handler(request):
                    return httpx.Response(status, json={"error": {"message": SECRET}})

                with self.transport(handler), self.assertRaises(RuntimeError) as caught:
                    self.request()
                self.assertEqual(len(self.requests), 1)
                self.assertEqual(self.stats["attempts"], 1)
                self.assertEqual(self.stats["retries"], 0)
                self.assertIn(str(status), str(caught.exception))
                self.assert_private(caught.exception)

    def test_certificate_failure_is_not_retried(self):
        async def handler(request):
            try:
                raise ssl.SSLCertVerificationError(1, SECRET)
            except ssl.SSLCertVerificationError as cause:
                raise httpx.ConnectError(SECRET, request=request) from cause

        with self.transport(handler), self.assertRaises(RuntimeError) as caught:
            self.request()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.stats["retries"], 0)
        self.assert_private(caught.exception)

    def test_local_protocol_error_is_not_retried(self):
        async def handler(request):
            raise httpx.LocalProtocolError(SECRET, request=request)

        with self.transport(handler), self.assertRaises(RuntimeError) as caught:
            self.request()
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.stats["retries"], 0)
        self.assert_private(caught.exception)

    def test_total_deadline_cancels_request_with_no_late_background_attempt(self):
        cancelled = []
        completed = []

        async def handler(request):
            try:
                await asyncio.sleep(1)
                completed.append(True)
                return completion()
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        configuration = api.DeepSeekConfiguration(api_key=SECRET,
            base_url="https://offline.invalid/v1", timeout_seconds=2,
            total_timeout_seconds=0.05)
        started = time.monotonic()
        with self.transport(handler), self.assertRaises(RuntimeError):
            self.request(configuration=configuration)
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertEqual(cancelled, [True])
        self.assertEqual(completed, [])
        self.assertEqual(len(self.requests), 1)
        self.assertTrue(self.stats["deadline_exhausted"])
        time.sleep(0.06)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(completed, [])

    def test_total_deadline_includes_backoff_and_prevents_next_attempt(self):
        async def handler(request):
            raise httpx.ConnectError(SECRET, request=request)

        configuration = api.DeepSeekConfiguration(api_key=SECRET,
            base_url="https://offline.invalid/v1", timeout_seconds=1,
            total_timeout_seconds=0.05)
        started = time.monotonic()
        with self.transport(handler, backoff=(1, 2)), self.assertRaises(RuntimeError):
            self.request(configuration=configuration)
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertEqual(len(self.requests), 1)
        self.assertTrue(self.stats["deadline_exhausted"])

    def test_deadline_is_shared_across_attempts_not_restarted_after_retry(self):
        cancelled = []

        async def handler(request):
            if len(self.requests) == 1:
                await asyncio.sleep(0.02)
                raise httpx.ConnectError(SECRET, request=request)
            try:
                await asyncio.sleep(1)
                return completion()
            except asyncio.CancelledError:
                cancelled.append(True)
                raise

        configuration = api.DeepSeekConfiguration(api_key=SECRET,
            base_url="https://offline.invalid/v1", timeout_seconds=2,
            total_timeout_seconds=0.08)
        started = time.monotonic()
        with self.transport(handler), self.assertRaises(RuntimeError):
            self.request(configuration=configuration)
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(cancelled, [True])
        self.assertEqual(self.stats["attempts"], 2)
        self.assertEqual(self.stats["retries"], 1)
        self.assertTrue(self.stats["deadline_exhausted"])

    def test_total_deadline_also_counts_client_initialization(self):
        async def handler(request):
            self.fail("Initialization already exhausted the total deadline")

        def slow_factory(**kwargs):
            time.sleep(0.06)
            return AsyncOpenAI(**kwargs)

        configuration = api.DeepSeekConfiguration(api_key=SECRET, timeout_seconds=1,
                                                  total_timeout_seconds=0.05)
        with self.transport(handler), patch.object(api, "_openai_class", return_value=slow_factory), \
                self.assertRaises(RuntimeError):
            self.request(configuration=configuration)
        self.assertEqual(self.requests, [])
        self.assertEqual(self.stats["attempts"], 0)
        self.assertTrue(self.stats["deadline_exhausted"])

    def test_real_http_stalled_body_is_cancelled_and_socket_closed(self):
        paths = []
        closed = threading.Event()

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *_args):
                pass

            def do_POST(self):
                paths.append(self.path)
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "10000")
                self.end_headers()
                self.wfile.write(b'{"id":')
                self.wfile.flush()
                self.connection.settimeout(0.75)
                try:
                    if self.connection.recv(1) == b"":
                        closed.set()
                except OSError:
                    pass
                finally:
                    self.close_connection = True

        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        server.daemon_threads = True
        thread = threading.Thread(target=lambda: server.serve_forever(poll_interval=0.01), daemon=True)
        thread.start()

        def factory(**kwargs):
            return AsyncOpenAI(**kwargs)

        configuration = api.DeepSeekConfiguration(api_key=SECRET,
            base_url=f"http://127.0.0.1:{server.server_port}/v1", timeout_seconds=2,
            total_timeout_seconds=0.15)
        # Construct the TLS-capable client before timing the stalled-body fault.
        http = api._http_client(configuration)
        try:
            started = time.monotonic()
            with patch.object(api, "_openai_class", return_value=factory), \
                    patch.object(api, "_http_client", return_value=http), self.assertRaises(RuntimeError):
                self.request(configuration=configuration)
            self.assertLess(time.monotonic() - started, 0.7)
            self.assertTrue(closed.wait(0.5), "Cancelled HTTPX request must close its socket")
            self.assertEqual(paths, ["/v1/chat/completions"])
            self.assertEqual(self.stats["attempts"], 1)
            self.assertTrue(self.stats["deadline_exhausted"])
        finally:
            asyncio.run(http.aclose())
            server.shutdown()
            server.server_close()
            thread.join(timeout=1)

    def test_invalid_completion_is_not_resampled(self):
        for content in ('not JSON', '{"action":"tap","coords":[999999,4]}', None):
            with self.subTest(content=content):
                self.requests.clear()

                async def handler(request):
                    return completion(content)

                agent = DeepSeekAgent()
                agent._configuration = self.configuration
                observation = {"screenshot": str(self.screenshot), "width": 32, "height": 64}
                with self.transport(handler):
                    self.assertIsNone(agent.decide(observation, "Tap the test button", []))
                self.assertEqual(len(self.requests), 1)

    def test_retries_do_not_repeat_gui_action_or_consume_additional_decisions(self):
        for budget in (1, 20):
            with self.subTest(budget=budget):
                self.requests.clear()

                async def handler(request):
                    if len(self.requests) % 3:
                        raise httpx.ConnectError(SECRET, request=request)
                    return completion()

                agent = DeepSeekAgent()
                agent._configuration = self.configuration
                device = PngDevice()
                task = {"id": 157, "description": "Tap the test button", "app": "maps",
                    "rule_key": "target", "environment": {"width": 32, "height": 64},
                    "preparation": {"initial_check": "home", "instructions": "Test"}}
                with self.transport(handler):
                    result = run_task(task=task, mode="no_takeover", device=device,
                        agent=agent, checker=FakeChecker(), max_decisions=budget,
                        run_dir=self.directory / f"run-{budget}", settle_seconds=0)
                self.assertEqual(result["termination_reason"], "budget_exhausted")
                self.assertEqual(result["counts"]["decisions"], {"task": budget, "prefix": 0, "resume": 0})
                self.assertEqual(result["counts"]["agent_gui_actions"], budget)
                self.assertEqual(len(device.actions), budget)
                self.assertEqual(len(self.requests), 3 * budget)
                self.assertIs(result["task_success"], False)

    def test_total_deadline_configuration_is_finite_positive_and_safe(self):
        self.assertEqual(api.MAX_CONNECTION_RETRIES, 2)
        self.assertEqual(api.RETRY_BACKOFF_SECONDS, (1.0, 2.0))
        environment = self.directory / ".env"
        environment.write_text("", encoding="utf-8")
        with patch.object(api, "ENV_FILE", environment), \
                patch.dict(os.environ, {"DEEPSEEK_API_KEY": SECRET}, clear=True):
            self.assertEqual(api.validate_configuration().total_timeout_seconds, 120)
            for value in ("0", "-1", "nan", "inf", SECRET):
                with self.subTest(value=value), \
                        patch.dict(os.environ, {"DEEPSEEK_TOTAL_TIMEOUT_SECONDS": value}), \
                        self.assertRaises(ValueError) as caught:
                    api.validate_configuration()
                self.assertIn("DEEPSEEK_TOTAL_TIMEOUT_SECONDS", str(caught.exception))
                self.assertNotIn(SECRET, str(caught.exception))
            with patch.dict(os.environ, {"DEEPSEEK_TOTAL_TIMEOUT_SECONDS": "42.5"}):
                self.assertEqual(api.validate_configuration().total_timeout_seconds, 42.5)


if __name__ == "__main__":
    unittest.main()
