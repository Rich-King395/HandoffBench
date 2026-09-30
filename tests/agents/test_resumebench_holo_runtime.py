"""Offline Holo contracts: generated images and fakes, no checkpoint or CUDA."""
import argparse
import base64
from contextlib import nullcontext, redirect_stderr
import hashlib
import http.client
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from tests.paths import PROJECT_ROOT

SPEC = importlib.util.spec_from_file_location("serve_holo", PROJECT_ROOT / "scripts/serve_holo.py")
serve = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(serve)


def image_part(size=(64, 48), image_format="PNG"):
    from PIL import Image
    buffer = io.BytesIO()
    Image.new("RGB", size, (17, 32, 64)).save(buffer, image_format)
    media = "jpeg" if image_format == "JPEG" else "png"
    url = f"data:image/{media};base64," + base64.b64encode(buffer.getvalue()).decode()
    return {"type": "image_url", "image_url": {"url": url}}


class ContractTests(unittest.TestCase):
    def request(self, **kwargs):
        return {"model": serve.MODEL_NAME, "messages": [{"role": "user", "content": "hello"}], **kwargs}

    def test_defaults_and_bounds(self):
        generation, template, skip = serve.generation_options(self.request())
        self.assertEqual(generation["max_new_tokens"], 2048)
        self.assertFalse(generation["do_sample"])
        self.assertTrue(template["enable_thinking"])
        self.assertFalse(skip)
        for setting in ({"max_tokens": True}, {"max_tokens": 2049}, {"temperature": float("nan")},
                        {"top_p": 0}, {"stream": True}, {"stop": "end"}, {"top_k": -1},
                        {"max_tokens": 1, "max_completion_tokens": 1},
                        {"chat_template_kwargs": {"arbitrary": True}}):
            with self.subTest(setting=setting), self.assertRaises(ValueError):
                serve.generation_options(self.request(**setting))
        generation, template, skip = serve.generation_options(self.request(
            temperature=0.8, top_p=0.95, chat_template_kwargs={"enable_thinking": False},
            skip_special_tokens=True))
        self.assertTrue(generation["do_sample"])
        self.assertEqual(generation["temperature"], 0.8)
        self.assertEqual(generation["top_p"], 0.95)
        self.assertFalse(template["enable_thinking"])
        self.assertTrue(skip)

    def test_tools_are_forwarded_to_native_template(self):
        tools = [{"type": "function", "function": {"name": "click", "parameters": {"type": "object"}}}]
        _, template, _ = serve.generation_options(self.request(tools=tools))
        self.assertIs(template["tools"], tools)
        with self.assertRaises(ValueError):
            serve.generation_options(self.request(tools=[{"type": "web_search"}]))

    def test_text_and_invalid_message_protocol(self):
        actual, info = serve.prepare_messages(self.request()["messages"])
        self.assertEqual(actual, self.request()["messages"])
        self.assertEqual(info, [])
        for messages in ([], [{"role": "system", "content": "only system"}],
                         [{"role": "user", "content": "hi", "other": 1}],
                         [{"role": "user", "content": "hi"}, {"role": "system", "content": "late"}],
                         [{"role": "user", "content": "hi", "reasoning_content": "invalid"}]):
            with self.subTest(messages=messages), self.assertRaises(ValueError):
                serve.prepare_messages(messages)

    def test_remote_and_file_image_urls_rejected(self):
        for url in ("https://example.com/a.png", "file:///etc/passwd", "data:image/gif;base64,R0lGODlh", "data:image/png;base64,!!"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                serve.decode_image(url)

    def test_three_png_jpeg_images_are_decoded_in_conversation_order(self):
        messages, metadata = serve.prepare_messages([
            {"role": "user", "content": [image_part((64, 48)), {"type": "text", "text": "history"}]},
            {"role": "assistant", "content": "observed"},
            {"role": "user", "content": [image_part((80, 60), "JPEG"), image_part((96, 72))]},
        ])
        images = [part["image"] for msg in messages if isinstance(msg["content"], list)
                  for part in msg["content"] if part["type"] == "image"]
        self.assertEqual([image.size for image in images], [(64, 48), (80, 60), (96, 72)])
        self.assertTrue(all(image.mode == "RGB" for image in images))
        self.assertEqual([info["width"] for info in metadata], [64, 80, 96])
        self.assertTrue(all(info["processor_max_pixels"] == 1048576 for info in metadata))
        self.assertEqual(messages[0]["content"][1]["text"], "history")

    def test_fourth_image_rejected_across_history_and_current_message(self):
        part = image_part()
        for messages in ([{"role": "user", "content": [part] * 4}],
                         [{"role": "user", "content": [part] * 2},
                          {"role": "assistant", "content": "history"},
                          {"role": "user", "content": [part] * 2}]):
            with self.subTest(messages=len(messages)), self.assertRaisesRegex(ValueError, "At most 3"):
                serve.prepare_messages(messages)

    def test_images_require_user_role_and_matching_encoding(self):
        part = image_part()
        for role in ("system", "assistant", "tool"):
            with self.subTest(role=role), self.assertRaises(ValueError):
                serve.prepare_messages([{"role": role, "content": [part]}])
        with self.assertRaisesRegex(ValueError, "encoding mismatch"):
            serve.decode_image(part["image_url"]["url"].replace("image/png", "image/jpeg"))


class ManifestTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.model = self.root / "model"
        self.model.mkdir()
        rows, pins = [], {}
        for name in serve.PINNED_FILES:
            payload = b"fixture"
            if name == "config.json":
                payload = json.dumps({"architectures": ["Qwen3_5ForConditionalGeneration"]}).encode()
            elif name == "model.safetensors.index.json":
                payload = json.dumps({"weight_map": {"a": "model-00001-of-00002.safetensors", "b": "model-00002-of-00002.safetensors"}}).encode()
            (self.model / name).write_bytes(payload)
            digest = hashlib.sha256(payload).hexdigest()
            rows.append({"path": name, "size": len(payload), "sha256": digest})
            pins[name] = (len(payload), digest)
        pin_patch = patch.object(serve, "PINNED_FILES", pins)
        pin_patch.start()
        self.addCleanup(pin_patch.stop)
        self.manifest = {"repo_id": serve.REPO_ID, "revision": serve.REVISION, "model_dir": str(self.model),
                         "files": rows, "total_bytes": sum(row["size"] for row in rows)}
        self.write_manifest()

    def write_manifest(self):
        (self.root / "model-manifest.json").write_text(json.dumps(self.manifest))

    def test_complete_snapshot_returns_identity_paths_and_hashes(self):
        with patch.dict(sys.modules, {"torch": None, "transformers": None}):
            actual = serve.verify_manifest(self.root)
        self.assertTrue(actual["hashes_checked_this_start"])
        self.assertEqual(actual["path"], str(self.root / "model-manifest.json"))
        self.assertEqual(actual["model_path"], str(self.model))
        self.assertEqual(actual["repo_id"], serve.REPO_ID)
        self.assertEqual(actual["revision"], serve.REVISION)
        self.assertEqual(actual["file_count"], len(serve.PINNED_FILES))
        self.assertEqual(actual["sha256"], hashlib.sha256((self.root / "model-manifest.json").read_bytes()).hexdigest())

    def test_same_size_corruption_rejected_with_original_or_rewritten_manifest(self):
        (self.model / "vocab.json").write_bytes(b"altered")
        with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
            serve.verify_manifest(self.root)
        for row in self.manifest["files"]:
            if row["path"] == "vocab.json":
                row["sha256"] = hashlib.sha256(b"altered").hexdigest()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "pinned file metadata"):
            serve.verify_manifest(self.root)

    def test_repository_revision_and_absolute_model_path_must_match(self):
        for key, value in (("repo_id", "other/model"), ("revision", "0" * 40),
                           ("model_dir", str(self.root / "wrong")), ("model_dir", "model"),
                           ("model_dir", None)):
            original = self.manifest[key]
            with self.subTest(key=key, value=value):
                self.manifest[key] = value
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, "repository, revision, or model directory"):
                    serve.verify_manifest(self.root)
                self.manifest[key] = original

    def test_omitted_duplicated_and_escaping_entries_rejected(self):
        original = self.manifest["files"]
        for rows in (original[:-1], original[:-1] + original[:1],
                     original[:-1] + [{**original[-1], "path": "../vocab.json"}]):
            with self.subTest(rows=len(rows)), self.assertRaises(ValueError):
                self.manifest["files"] = rows
                self.write_manifest()
                serve.verify_manifest(self.root)

    def test_symlink_file_cannot_escape_snapshot(self):
        external = self.root / "outside"
        external.write_bytes(b"fixture")
        target = self.model / "vocab.json"
        target.unlink()
        target.symlink_to(external)
        with self.assertRaisesRegex(ValueError, "missing or size mismatch"):
            serve.verify_manifest(self.root)

    def test_verify_only_never_imports_torch_or_opens_listener(self):
        with patch.dict(sys.modules, {"torch": None, "transformers": None}), \
                patch.dict(os.environ, {}, clear=True), \
                patch.object(sys, "argv", ["serve_holo.py", "--deployment-root", str(self.root), "--verify-only"]), \
                patch.object(serve, "Engine") as engine, patch.object(serve, "ThreadingHTTPServer") as server, \
                patch.object(serve.logging, "basicConfig"):
            serve.main()
        engine.assert_not_called()
        server.assert_not_called()


class FakeTensor:
    def __init__(self, tokens):
        self.tokens = tokens
        self.shape = (len(tokens),)

    def __getitem__(self, index):
        return SimpleNamespace(item=lambda: self.tokens[index])


class FakeOutput:
    def __getitem__(self, index):
        return FakeTensor([91, 92, 99])


class FakeInputs(dict):
    def __init__(self, count):
        super().__init__(input_ids=SimpleNamespace(shape=(1, count)))

    def to(self, device):
        return self


class GenerationTests(unittest.TestCase):
    def engine(self, count=5):
        engine = serve.Engine.__new__(serve.Engine)
        engine.args = argparse.Namespace(served_model_name=serve.MODEL_NAME)
        engine.torch = SimpleNamespace(inference_mode=nullcontext)
        engine.deadline_class = lambda deadline: SimpleNamespace(deadline=deadline, expired=False)
        engine.processor = SimpleNamespace(apply_chat_template=Mock(return_value=FakeInputs(count)),
                                           decode=Mock(return_value="<think>raw</think><tool_call>raw</tool_call>"))
        engine.model = SimpleNamespace(device="fake-device", generate=Mock(return_value=FakeOutput()),
                                      generation_config=SimpleNamespace(eos_token_id=99))
        return engine

    def infer(self, engine, **kwargs):
        request = {"messages": [{"role": "user", "content": "test"}], **kwargs}
        with patch.dict(sys.modules, {"transformers": SimpleNamespace(StoppingCriteriaList=list)}):
            return engine.infer(request)

    def test_real_tensor_counts_and_native_output(self):
        engine = self.engine()
        result = self.infer(engine, max_tokens=3)
        self.assertEqual(result["usage"], {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8})
        self.assertEqual(result["choices"][0]["finish_reason"], "stop")
        self.assertEqual(result["choices"][0]["message"]["content"], "<think>raw</think><tool_call>raw</tool_call>")
        self.assertLessEqual(engine.model.generate.call_args.kwargs["max_time"], 180)
        self.assertFalse(engine.processor.decode.call_args.kwargs["skip_special_tokens"])

    def test_native_processor_receives_three_images_tools_and_tool_history(self):
        tools = [{"type": "function", "function": {"name": "click", "parameters": {"type": "object"}}}]
        messages = [
            {"role": "user", "content": [image_part((64, 48))]},
            {"role": "assistant", "content": None, "reasoning_content": "prior reasoning", "tool_calls": [
                {"id": "call_1", "type": "function", "function": {"name": "click", "arguments": '{"x": 12}'}}]},
            {"role": "tool", "tool_call_id": "call_1", "content": "done"},
            {"role": "user", "content": [image_part((80, 60)), image_part((96, 72))]},
        ]
        engine = self.engine()
        self.infer(engine, messages=messages, tools=tools, temperature=0.8)
        normalized = engine.processor.apply_chat_template.call_args.args[0]
        actual_images = [part["image"] for message in normalized if isinstance(message["content"], list)
                         for part in message["content"] if part["type"] == "image"]
        self.assertEqual([im.size for im in actual_images], [(64, 48), (80, 60), (96, 72)])
        self.assertEqual(normalized[1]["tool_calls"][0]["function"]["arguments"], {"x": 12})
        self.assertEqual(normalized[1]["reasoning_content"], "prior reasoning")
        self.assertEqual(normalized[2], messages[2])
        self.assertEqual(messages[1]["tool_calls"][0]["function"]["arguments"], '{"x": 12}')
        self.assertEqual(engine.processor.apply_chat_template.call_args.kwargs,
                         {"tokenize": True, "add_generation_prompt": True, "return_dict": True,
                          "return_tensors": "pt", "enable_thinking": True, "tools": tools})
        self.assertEqual(engine.model.generate.call_args.kwargs["temperature"], 0.8)

    def test_context_budget_includes_reserved_output_at_exact_boundary(self):
        engine = self.engine(count=16384 - 2048)
        self.infer(engine)
        self.assertEqual(engine.model.generate.call_count, 1)
        engine = self.engine(count=16384 - 2048 + 1)
        with self.assertRaisesRegex(ValueError, "16384"):
            self.infer(engine)
        engine.model.generate.assert_not_called()

    def test_rejected_four_image_request_never_tokenizes_or_generates(self):
        engine = self.engine()
        with self.assertRaisesRegex(ValueError, "At most 3"):
            self.infer(engine, messages=[{"role": "user", "content": [image_part()] * 4}])
        engine.processor.apply_chat_template.assert_not_called()
        engine.model.generate.assert_not_called()

    def test_deadline_returns_error_instead_of_fabricating_stop(self):
        engine = self.engine()
        engine.deadline_class = lambda deadline: SimpleNamespace(deadline=deadline, expired=True)
        with self.assertRaises(TimeoutError):
            self.infer(engine)


class DeploymentTests(unittest.TestCase):
    def test_default_and_explicit_deployment_root(self):
        with patch.dict(os.environ, {}, clear=True):
            args = serve.parse_args([])
        self.assertEqual(args.deployment_root, serve.DEFAULT_DEPLOYMENT_ROOT)
        self.assertEqual(args.port, 8003)
        self.assertEqual(args.runtime_root, args.deployment_root)
        self.assertEqual(args.gpu_memory_fraction, 0.40)
        with patch.dict(os.environ, {"HOLO_DEPLOYMENT_ROOT": "/tmp/env-holo"}):
            self.assertEqual(serve.parse_args([]).deployment_root, Path("/tmp/env-holo"))
            self.assertEqual(serve.parse_args(["--deployment-root", "/tmp/cli-holo"]).deployment_root, Path("/tmp/cli-holo"))
        for arguments in (["--port", "8004"], ["--port", "8005"],
                          ["--deployment-root", "/tmp/holo", "--port", "8004", "--runtime-root", "/tmp/holo"],
                          ["--gpu-memory-fraction", "0.41"], ["--gpu-memory-fraction", "nan"]):
            with self.subTest(arguments=arguments), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                serve.parse_args(arguments)

    def test_second_port_uses_shared_model_and_isolated_runtime(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"CUDA_VISIBLE_DEVICES": "1"}, clear=True):
            deployment = Path(directory) / "deployment"
            runtime = Path(directory) / "worker2"
            args = serve.parse_args(["--deployment-root", str(deployment), "--port", "8004",
                                     "--runtime-root", str(runtime)])
            self.assertEqual(args.deployment_root, deployment)
            self.assertEqual(args.port, 8004)
            self.assertEqual(args.runtime_root, runtime)
            serve.configure_environment(args.runtime_root)
            self.assertFalse(deployment.exists())
            self.assertEqual(os.environ["CUDA_VISIBLE_DEVICES"], "1")
            for name in ("HF_HOME", "HF_HUB_CACHE", "XDG_CACHE_HOME", "TORCH_HOME",
                         "TORCHINDUCTOR_CACHE_DIR", "TRITON_CACHE_DIR", "CUDA_CACHE_PATH"):
                self.assertTrue(Path(os.environ[name]).is_relative_to(runtime / "cache"))

    def test_second_server_binds_its_port_and_writes_only_its_runtime(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {}, clear=True):
            deployment = Path(directory) / "deployment"
            runtime = Path(directory) / "worker2"
            argv = ["serve_holo.py", "--deployment-root", str(deployment), "--port", "8004",
                    "--runtime-root", str(runtime)]
            manifest = {"model_path": str(deployment / "model"), "sha256": "verified"}
            with patch.object(sys, "argv", argv), patch.object(serve, "verify_manifest", return_value=manifest) as verify, \
                    patch.object(serve, "Engine") as engine, patch.object(serve, "ThreadingHTTPServer") as server, \
                    patch.object(serve, "event"), patch.object(serve.logging, "basicConfig"), \
                    patch.object(serve.logging, "FileHandler") as file_handler:
                serve.main()
            verify.assert_called_once_with(deployment)
            server.assert_called_once_with(("127.0.0.1", 8004), serve.Handler)
            args, passed_manifest = engine.call_args.args
            self.assertEqual(args.runtime_root, runtime)
            self.assertIs(passed_manifest, manifest)
            self.assertFalse(deployment.exists())
            self.assertTrue((runtime / "logs").is_dir())
            file_handler.assert_called_once_with(runtime / "logs/server.jsonl", encoding="utf-8")
            server.return_value.server_close.assert_called_once()

    def test_environment_keeps_all_caches_in_selected_deployment(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"HF_HOME": "/tmp/unrelated"}, clear=True):
            root = Path(directory)
            serve.configure_environment(root)
            self.assertEqual(os.environ["CUDA_VISIBLE_DEVICES"], "0")
            self.assertEqual(os.environ["HF_HUB_OFFLINE"], "1")
            self.assertEqual(os.environ["TRANSFORMERS_OFFLINE"], "1")
            self.assertEqual(os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"], "1")
            for name in ("HF_HOME", "HF_HUB_CACHE", "XDG_CACHE_HOME", "TORCH_HOME", "TORCHINDUCTOR_CACHE_DIR", "TRITON_CACHE_DIR", "CUDA_CACHE_PATH"):
                self.assertTrue(Path(os.environ[name]).is_relative_to(root / "cache"))
            os.environ["CUDA_VISIBLE_DEVICES"] = "2"
            serve.configure_environment(root)
            self.assertEqual(os.environ["CUDA_VISIBLE_DEVICES"], "2")

    def test_health_reports_selected_paths_limits_and_single_request_resources(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            processor = SimpleNamespace(image_processor=SimpleNamespace(size={}), chat_template="native template")
            model = Mock(dtype="torch.bfloat16")
            model.eval.return_value = model
            cuda = SimpleNamespace(is_available=lambda: True, device_count=lambda: 1,
                set_per_process_memory_fraction=Mock(), get_device_name=lambda _: "fake GPU",
                mem_get_info=lambda _: (500, 1000), memory_allocated=lambda _: 123, memory_reserved=lambda _: 200)
            torch = SimpleNamespace(cuda=cuda, set_num_threads=Mock(), manual_seed=Mock(), bfloat16="bf16",
                                    get_num_threads=lambda: 4, version=SimpleNamespace(cuda="fake"))
            processor_loader = SimpleNamespace(from_pretrained=Mock(return_value=processor))
            model_loader = SimpleNamespace(from_pretrained=Mock(return_value=model))
            transformers = SimpleNamespace(AutoProcessor=processor_loader,
                Qwen3_5ForConditionalGeneration=model_loader, StoppingCriteria=object)
            args = serve.parse_args(["--deployment-root", str(root)])
            manifest = {"model_path": str(root / "model"), "path": str(root / "model-manifest.json"),
                        "hashes_checked_this_start": True}
            with patch.dict(sys.modules, {"torch": torch, "transformers": transformers}), \
                    patch.dict(os.environ, {"HF_HOME": str(root / "cache/huggingface")}), \
                    patch.object(serve.importlib.metadata, "version", return_value="offline-fixture"):
                engine = serve.Engine(args, manifest)
                health = engine.health()
            processor_loader.from_pretrained.assert_called_once_with(str(root / "model"), local_files_only=True, trust_remote_code=False)
            self.assertEqual(processor.chat_template, "native template")
            cuda.set_per_process_memory_fraction.assert_called_once_with(0.40, device=0)
            self.assertEqual(health["deployment_root"], str(root))
            self.assertEqual(health["runtime_root"], str(root))
            self.assertEqual(health["port"], 8003)
            self.assertEqual(health["host"], "127.0.0.1")
            self.assertEqual(health["runtime_script"], str(PROJECT_ROOT / "scripts/serve_holo.py"))
            self.assertEqual(health["manifest"], manifest)
            self.assertEqual(health["limits"]["images_per_request"], 3)
            self.assertEqual(health["limits"]["context_tokens"], 16384)
            self.assertEqual(health["limits"]["output_tokens"], 2048)
            self.assertEqual(health["limits"]["generation_seconds"], 180)
            self.assertEqual(health["limits"]["concurrent_inference"], 1)
            self.assertEqual(health["defaults"], {"temperature": 0.0, "enable_thinking": True, "skip_special_tokens": False})
            self.assertEqual(health["resources"]["log_dir"], str(root / "logs"))
            self.assertEqual(health["resources"]["gpu_allocator_limit_bytes"], 400)
            engine.lock.acquire()
            try:
                self.assertTrue(engine.health()["busy"])
            finally:
                engine.lock.release()

    def test_launcher_selects_dedicated_venv_and_formal_source(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            binary = root / "venv/bin/python"
            binary.parent.mkdir(parents=True)
            binary.write_text('#!/usr/bin/env python3\nimport json, os, sys\nprint(json.dumps({"argv": sys.argv[1:], "gpu": os.environ["CUDA_VISIBLE_DEVICES"], "root": os.environ["HOLO_DEPLOYMENT_ROOT"]}))\n')
            binary.chmod(0o755)
            (root / "model-manifest.json").write_text("{}")
            env = {"PATH": os.environ["PATH"], "HOLO_DEPLOYMENT_ROOT": str(root)}
            command = ["bash", str(PROJECT_ROOT / "scripts/start_holo.sh"), "--verify-only"]
            result = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
            actual = json.loads(result.stdout)
            self.assertEqual(actual["argv"], [str(PROJECT_ROOT / "scripts/serve_holo.py"), "--verify-only", "--deployment-root", str(root)])
            self.assertEqual(actual["gpu"], "0")
            env.update(HOLO_DEPLOYMENT_ROOT="/missing-deployment", CUDA_VISIBLE_DEVICES="2")
            result = subprocess.run(command + ["--deployment-root", str(root)], env=env, capture_output=True, text=True, check=True)
            self.assertEqual(json.loads(result.stdout)["gpu"], "2")
            runtime = root / "instances/gpu1-8004"
            command = ["bash", str(PROJECT_ROOT / "scripts/start_holo.sh"), "--deployment-root", str(root),
                       "--port", "8004", "--runtime-root", str(runtime), "--verify-only"]
            result = subprocess.run(command, env=env, capture_output=True, text=True, check=True)
            actual = json.loads(result.stdout)
            self.assertIn(str(runtime), actual["argv"])
            self.assertIn("8004", actual["argv"])
            self.assertEqual(actual["root"], str(root))


class HTTPTests(unittest.TestCase):
    def setUp(self):
        class FakeOOM(RuntimeError):
            pass
        self.engine = SimpleNamespace(args=SimpleNamespace(served_model_name=serve.MODEL_NAME),
            lock=threading.Lock(), health=lambda: {"status": "ready", "revision": serve.REVISION},
            infer=Mock(return_value={"object": "chat.completion"}),
            torch=SimpleNamespace(cuda=SimpleNamespace(OutOfMemoryError=FakeOOM, empty_cache=Mock())))
        self.server = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
        self.server.engine = self.engine
        self.thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, path="/v1/chat/completions", method="POST", body=None):
        client = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        if body is None:
            body = {"model": serve.MODEL_NAME, "messages": [{"role": "user", "content": "test"}]}
        client.request(method, path, body=json.dumps(body), headers={"Content-Type": "application/json"})
        response = client.getresponse()
        status, data = response.status, json.loads(response.read())
        client.close()
        return status, data

    def assert_released(self):
        deadline = time.monotonic() + 3
        while self.engine.lock.locked() and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertFalse(self.engine.lock.locked())

    def test_health_models_and_success(self):
        self.assertEqual(self.request("/health", "GET")[1]["status"], "ready")
        self.assertEqual(self.request("/v1/models", "GET")[1]["data"][0]["id"], serve.MODEL_NAME)
        self.assertEqual(self.request()[0], 200)
        self.assert_released()

    def test_busy_returns_429_without_inference(self):
        self.engine.lock.acquire()
        try:
            self.assertEqual(self.request()[0], 429)
        finally:
            self.engine.lock.release()
        self.engine.infer.assert_not_called()

    def test_error_statuses_release_lock_and_allow_next_request(self):
        for error, status in ((ValueError("bad"), 400), (TimeoutError(), 504),
                              (self.engine.torch.cuda.OutOfMemoryError(), 503), (RuntimeError(), 500)):
            with self.subTest(status=status):
                self.engine.infer.side_effect = error
                self.assertEqual(self.request()[0], status)
                self.assert_released()
                self.engine.infer.side_effect = None
                self.assertEqual(self.request()[0], 200)
                self.assert_released()
        self.engine.torch.cuda.empty_cache.assert_called_once()

    def test_invalid_model_rejected_and_lock_released(self):
        self.assertEqual(self.request(body={"model": "wrong", "messages": []})[0], 400)
        self.assert_released()
        self.engine.infer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
