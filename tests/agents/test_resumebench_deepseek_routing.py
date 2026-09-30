"""Real SDK routing against a loopback stub; no cloud calls or GUI actions."""
from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from resumebench.agents.deepseek import DeepSeekAgent
from resumebench.models import api_method_deepseek as api


SYNTHETIC_KEY = "offline-routing-key-never-export"


class DeepSeekRoutingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.env_file = self.directory / "empty.env"
        self.env_file.write_text("", encoding="utf-8")
        self.image = self.directory / "synthetic.png"
        Image.new("RGB", (32, 64), "white").save(self.image)
        self.requests = []
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                requests.append((self.path, json.loads(body)))
                payload = json.dumps({
                    "id": "offline-routing", "object": "chat.completion", "created": 1,
                    "model": "offline-vision", "choices": [{"index": 0,
                        "finish_reason": "stop", "message": {"role": "assistant",
                        "content": '{"action":"done","coords":[],"target":"Test"}'}}],
                }).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()
        self.addCleanup(self.close_server)
        self.base_url = f"http://127.0.0.1:{self.server.server_port}/v1"
        # Reserving, but not listening on, this port deterministically refuses
        # connections without allowing another test/process to acquire it.
        dead = socket.socket()
        dead.bind(("127.0.0.1", 0))
        self.addCleanup(dead.close)
        self.dead_proxy = f"http://127.0.0.1:{dead.getsockname()[1]}"
        self.environment = {
            "DEEPSEEK_API_KEY": SYNTHETIC_KEY,
            "DEEPSEEK_MODEL": "offline-vision",
            "DEEPSEEK_BASE_URL": self.base_url,
            "DEEPSEEK_TIMEOUT_SECONDS": "0.5",
            "DEEPSEEK_TOTAL_TIMEOUT_SECONDS": "3",
            "HTTP_PROXY": self.dead_proxy, "http_proxy": self.dead_proxy,
            "HTTPS_PROXY": self.dead_proxy, "https_proxy": self.dead_proxy,
            "ALL_PROXY": self.dead_proxy, "all_proxy": self.dead_proxy,
            "NO_PROXY": "", "no_proxy": "",
        }
        for context in (patch.dict(os.environ, self.environment, clear=True),
                        patch.object(api, "ENV_FILE", self.env_file),
                        patch.object(api, "RETRY_BACKOFF_SECONDS", (0.001, 0.002))):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)
        self.output = io.StringIO()
        stdout = redirect_stdout(self.output)
        stdout.__enter__()
        self.addCleanup(stdout.__exit__, None, None, None)
        self.stats = {}

    def close_server(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=1)

    def request(self, configuration=None):
        configuration = configuration or api.validate_configuration()
        return api.request_action(self.image, "Finish the synthetic test", 32, 64,
                                  configuration=configuration, history=[],
                                  transport_stats=self.stats)

    def test_default_is_direct_and_explicit_modes_are_normalized(self):
        self.assertEqual(api.validate_configuration().proxy_mode, "direct")
        self.assertEqual(api.DeepSeekConfiguration(api_key=SYNTHETIC_KEY).proxy_mode, "direct")
        for raw, expected in (("  DiReCt  ", "direct"),
                              ("  ENVIRONMENT  ", "environment")):
            with self.subTest(mode=expected), patch.dict(os.environ, {"DEEPSEEK_PROXY_MODE": raw}):
                self.assertEqual(api.validate_configuration().proxy_mode, expected)

    def test_invalid_mode_is_rejected_without_echoing_sensitive_input(self):
        for invalid in ("", "proxy", "http://user:private-secret@localhost:7890"):
            with self.subTest(mode=bool(invalid)), \
                    patch.dict(os.environ, {"DEEPSEEK_PROXY_MODE": invalid}), \
                    self.assertRaises(ValueError) as caught:
                api.validate_configuration()
            self.assertIn("DEEPSEEK_PROXY_MODE", str(caught.exception))
            self.assertNotIn("private-secret", str(caught.exception))
            self.assertNotIn(SYNTHETIC_KEY, str(caught.exception))
        self.assertEqual(self.requests, [])

    def test_descriptor_freezes_validated_mode_used_by_requests(self):
        with patch.dict(os.environ, {"DEEPSEEK_PROXY_MODE": "direct"}):
            agent = DeepSeekAgent()
            agent.validate_configuration()
        with patch.dict(os.environ, {"DEEPSEEK_PROXY_MODE": "environment"}):
            agent.validate_configuration()
            self.assertEqual(agent.descriptor["proxy_mode"], "direct")
            self.assertEqual(agent.descriptor["transport_policy_version"], 2)
            self.request(agent._configuration)
            another = DeepSeekAgent()
            another.validate_configuration()
            self.assertEqual(another.descriptor["proxy_mode"], "environment")
        self.assertEqual(len(self.requests), 1)

    def test_direct_reaches_stub_without_changing_environment_or_other_clients(self):
        before = dict(os.environ)
        response = self.request()
        self.assertEqual(json.loads(response)["action"], "done")
        self.assertEqual([path for path, _ in self.requests], ["/v1/chat/completions"])
        self.assertEqual(self.stats["attempts"], 1)
        self.assertEqual(self.stats["retries"], 0)
        self.assertEqual(dict(os.environ), before)
        # A separate client still inherits the deliberately broken proxy. The
        # DeepSeek bypass cannot silently alter Qwen or other HTTP clients.
        with httpx.Client(timeout=0.5) as client, self.assertRaises(httpx.ConnectError):
            client.get(self.base_url)
        self.assertEqual(dict(os.environ), before)
        self.assertNotIn(SYNTHETIC_KEY, self.output.getvalue() + json.dumps(self.stats))

    def test_direct_also_ignores_all_proxy_fallback_in_either_case(self):
        for variable in ("ALL_PROXY", "all_proxy"):
            with self.subTest(variable=variable):
                environment = {key: value for key, value in self.environment.items()
                               if "proxy" not in key.lower()}
                environment[variable] = self.dead_proxy
                with patch.dict(os.environ, environment, clear=True):
                    before = dict(os.environ)
                    self.request()
                    self.assertEqual(dict(os.environ), before)
                    with httpx.Client(timeout=0.5) as client, self.assertRaises(httpx.ConnectError):
                        client.get(self.base_url)
        self.assertEqual(len(self.requests), 2)

    def test_environment_mode_uses_proxy_and_retains_two_retry_bound(self):
        configuration = replace(api.validate_configuration(), proxy_mode="environment")
        before = dict(os.environ)
        with self.assertRaises(RuntimeError) as caught:
            self.request(configuration)
        self.assertEqual(self.requests, [])
        self.assertEqual(self.stats["attempts"], 3)
        self.assertEqual(self.stats["retries"], 2)
        self.assertEqual(len(self.stats["errors"]), 3)
        self.assertIn("APIConnectionError", str(caught.exception))
        self.assertNotIn(SYNTHETIC_KEY, str(caught.exception))
        self.assertEqual(dict(os.environ), before)

    def test_environment_mode_still_honors_no_proxy(self):
        configuration = replace(api.validate_configuration(), proxy_mode="environment")
        with patch.dict(os.environ, {"NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}):
            before = dict(os.environ)
            self.request(configuration)
            self.assertEqual(dict(os.environ), before)
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(self.stats["attempts"], 1)


if __name__ == "__main__":
    unittest.main()
