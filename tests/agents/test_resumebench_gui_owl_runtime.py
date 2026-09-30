"""Offline integrity tests for GUI-Owl snapshots, including forged manifests."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import textwrap
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from tests.paths import PROJECT_ROOT

SPEC = importlib.util.spec_from_file_location("download_gui_owl", PROJECT_ROOT / "scripts/download_gui_owl.py")
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


class GUIOwlIntegrityFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.contents = {"config.json": b'{"model_type":"qwen3_vl"}', "weights.safetensors": b"original model bytes"}
        pins = {}
        for name, data in self.contents.items():
            (self.directory / name).write_bytes(data)
            blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
            pins[name] = (len(data), blob, hashlib.sha256(data).hexdigest() if name.endswith("safetensors") else None)
        pin_patch = patch.object(runtime, "PINNED_FILES", pins)
        pin_patch.start()
        self.addCleanup(pin_patch.stop)
        self.manifest = {"repo_id": runtime.REPO_ID, "revision": runtime.REVISION, "verified": True,
                         "files": runtime.verify_files(self.directory),
                         "total_bytes": sum(len(data) for data in self.contents.values())}
        self.write_manifest()

    def write_manifest(self):
        (self.directory / runtime.MANIFEST_NAME).write_text(json.dumps(self.manifest))



class GUIOwlIntegrityTests(GUIOwlIntegrityFixture):
    def test_complete_snapshot_verifies_without_network(self):
        with patch.dict("sys.modules", {"huggingface_hub": None}):
            self.assertEqual(runtime.verify_manifest(self.directory), self.manifest)

    def test_corrupt_weights_rejected_even_with_forged_manifest(self):
        path = self.directory / "weights.safetensors"
        corrupted = b"tampered model bytes"
        self.assertEqual(len(corrupted), path.stat().st_size)
        path.write_bytes(corrupted)
        for entry in self.manifest["files"]:
            if entry["path"] == path.name:
                entry["sha256"] = hashlib.sha256(corrupted).hexdigest()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "Pinned SHA-256 mismatch"):
            runtime.verify_manifest(self.directory)

    def test_corrupt_processor_metadata_rejected_even_with_forged_manifest(self):
        path = self.directory / "config.json"
        corrupted = self.contents[path.name].replace(b"qwen3", b"qwen2")
        path.write_bytes(corrupted)
        for entry in self.manifest["files"]:
            if entry["path"] == path.name:
                entry["sha256"] = hashlib.sha256(corrupted).hexdigest()
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "Pinned Git blob mismatch"):
            runtime.verify_manifest(self.directory)

    def test_manifest_cannot_omit_or_duplicate_files(self):
        original = list(self.manifest["files"])
        for entries in (original[:1], original + original[:1]):
            with self.subTest(entries=len(entries)):
                self.manifest["files"] = entries
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, "all pinned repository files"):
                    runtime.verify_manifest(self.directory)

    def test_revision_mismatch_fails(self):
        self.manifest["revision"] = "0" * 40
        self.write_manifest()
        with self.assertRaisesRegex(ValueError, "model identity"):
            runtime.verify_manifest(self.directory)

    def test_download_disables_credentials_and_limits_workers(self):
        entries = [SimpleNamespace(rfilename=name, size=size, blob_id=blob,
                                   lfs=SimpleNamespace(sha256=sha) if sha else None)
                   for name, (size, blob, sha) in runtime.PINNED_FILES.items()]
        hub = MagicMock()
        hub.HfApi.return_value.model_info.return_value = SimpleNamespace(sha=runtime.REVISION, siblings=entries)
        with patch.dict("sys.modules", {"huggingface_hub": hub}), \
                patch("sys.argv", ["download_gui_owl.py", "--directory", str(self.directory)]), \
                patch.dict("os.environ", {}, clear=False):
            runtime.main()
        hub.HfApi.assert_called_once_with(token=False)
        hub.snapshot_download.assert_called_once_with(runtime.REPO_ID, revision=runtime.REVISION,
                                                     local_dir=self.directory, token=False, max_workers=2)
        self.assertTrue(runtime.verify_manifest(self.directory)["verified"])

    def test_changed_official_metadata_prevents_download(self):
        hub = MagicMock()
        hub.HfApi.return_value.model_info.return_value = SimpleNamespace(sha=runtime.REVISION, siblings=[])
        with patch.dict("sys.modules", {"huggingface_hub": hub}), \
                patch("sys.argv", ["download_gui_owl.py", "--directory", str(self.directory)]), \
                patch.dict("os.environ", {}, clear=False):
            with self.assertRaisesRegex(ValueError, "official|Official"):
                runtime.main()
        hub.snapshot_download.assert_not_called()

    def test_snapshot_symlink_cannot_escape_model_directory(self):
        with tempfile.TemporaryDirectory() as external:
            destination = Path(external) / "config.json"
            destination.write_bytes(self.contents["config.json"])
            path = self.directory / "config.json"
            path.unlink()
            path.symlink_to(destination)
            with self.assertRaisesRegex(ValueError, "Unsafe model path"):
                runtime.verify_manifest(self.directory)


class GUIOwlVariantIntegrityTests(GUIOwlIntegrityFixture):
    """Exercise new snapshot identities against the same corruption protections."""

    def test_explicit_variants_reject_corruption_and_wrong_identity(self):
        for variant in ("2b", "8b"):
            repo_id, revision, _ = runtime.snapshot(variant)
            with self.subTest(variant=variant), patch.object(
                    runtime, "snapshot", return_value=(repo_id, revision, runtime.PINNED_FILES)):
                self.manifest.update(repo_id=repo_id, revision=revision)
                self.write_manifest()
                self.assertTrue(runtime.verify_manifest(self.directory, variant)["verified"])
                self.manifest["repo_id"] = runtime.REPO_ID
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, "model identity"):
                    runtime.verify_manifest(self.directory, variant)
                self.manifest["repo_id"] = repo_id
                path = self.directory / "weights.safetensors"
                path.write_bytes(b"tampered model bytes")
                original = next(entry for entry in self.manifest["files"] if entry["path"] == path.name)
                original["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                self.write_manifest()
                with self.assertRaisesRegex(ValueError, "Pinned SHA-256 mismatch"):
                    runtime.verify_manifest(self.directory, variant)
                path.write_bytes(self.contents[path.name])
                original["sha256"] = hashlib.sha256(self.contents[path.name]).hexdigest()

    def test_download_selects_pinned_variant_and_runtime_directory(self):
        for variant in ("2b", "8b"):
            repo_id, revision, pinned_files = runtime.snapshot(variant)
            entries = [SimpleNamespace(rfilename=name, size=size, blob_id=blob,
                                       lfs=SimpleNamespace(sha256=sha) if sha else None)
                       for name, (size, blob, sha) in pinned_files.items()]
            hub = MagicMock()
            hub.HfApi.return_value.model_info.return_value = SimpleNamespace(sha=revision, siblings=entries)
            instance = self.directory / variant
            with self.subTest(variant=variant), \
                    patch.dict("sys.modules", {"huggingface_hub": hub}), \
                    patch("sys.argv", ["download_gui_owl.py", "--variant", variant, "--max-workers", "1"]), \
                    patch.dict(os.environ, {"GUI_OWL_RUNTIME_DIR": str(instance), "GUI_OWL_VARIANT": "4b"}, clear=True), \
                    patch.object(runtime, "verify_files", return_value=[]) as verify:
                runtime.main()
                self.assertEqual(os.environ["HF_HOME"], str(instance / "gui-owl-cache/huggingface"))
            directory = instance / "models" / repo_id.split("/")[-1]
            hub.HfApi.return_value.model_info.assert_called_once_with(repo_id, revision=revision, files_metadata=True)
            hub.snapshot_download.assert_called_once_with(repo_id, revision=revision, local_dir=directory,
                                                         token=False, max_workers=1)
            verify.assert_called_once_with(directory, variant)
            manifest = json.loads((directory / runtime.MANIFEST_NAME).read_text())
            self.assertEqual((manifest["repo_id"], manifest["revision"]), (repo_id, revision))

    def test_environment_variant_and_explicit_directory_verify_offline(self):
        for variant in ("2b", "8b"):
            with self.subTest(variant=variant), \
                    patch.dict("sys.modules", {"huggingface_hub": None}), \
                    patch.dict(os.environ, {"GUI_OWL_VARIANT": variant.upper()}, clear=True), \
                    patch("sys.argv", ["download_gui_owl.py", "--directory", str(self.directory), "--verify-only"]), \
                    patch.object(runtime, "verify_manifest", return_value={"files": []}) as verify:
                runtime.main()
            verify.assert_called_once_with(self.directory, variant)

    def test_invalid_environment_variant_fails_before_download(self):
        with patch.dict(os.environ, {"GUI_OWL_VARIANT": "bogus"}, clear=True), \
                patch("sys.argv", ["download_gui_owl.py"]), \
                self.assertRaises(SystemExit) as failure:
            runtime.main()
        self.assertEqual(failure.exception.code, 2)


class GUIOwlLauncherTests(unittest.TestCase):
    """Run the real shell and profile code, replacing model verification and vLLM."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="gui owl launch ")
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.python = self.directory / "model-python"
        self.python.write_text(f"#!{sys.executable}\n" + textwrap.dedent(r"""
            import importlib.metadata
            import json
            import os
            from pathlib import Path
            import sys
            args = sys.argv[1:]
            def record(kind):
                path = Path(os.environ["GUI_OWL_RUNTIME_DIR"]) / "calls.jsonl"
                with path.open("a") as stream:
                    stream.write(json.dumps({"kind": kind, "args": args, "env": dict(os.environ)}) + "\n")
            if args[0].endswith("download_gui_owl.py"):
                record("verify")
                raise SystemExit(int(os.environ.get("MOCK_VERIFY_FAILURE", "0")))
            if args[0] == "-":
                importlib.metadata.version = lambda name: "test-version"
                exec(compile(sys.stdin.read(), "<launcher-profile>", "exec"))
            elif args[0] == "-c":
                exec(args[1])
            elif args[:2] == ["-m", "vllm.entrypoints.openai.api_server"]:
                record("serve")
            else:
                raise SystemExit(f"Unexpected Python call: {args}")
        """))
        self.python.chmod(0o755)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            self.port = str(probe.getsockname()[1])

    def launch(self, variant=None, **overrides):
        selected = variant or "4b"
        instance = self.directory / selected
        repo_id, revision, _ = runtime.snapshot(selected)
        model = instance / "models" / repo_id.split("/")[-1]
        model.mkdir(parents=True, exist_ok=True)
        (model / runtime.MANIFEST_NAME).write_text(json.dumps({"repo_id": repo_id, "revision": revision}))
        env = {key: value for key, value in os.environ.items() if not key.startswith("GUI_OWL_")}
        env.update(GUI_OWL_RUNTIME_DIR=str(instance), GUI_OWL_PYTHON=str(self.python), GUI_OWL_PORT=self.port)
        if variant:
            env["GUI_OWL_VARIANT"] = variant
        env.update(overrides)
        result = subprocess.run(["bash", str(PROJECT_ROOT / "scripts/start_gui_owl.sh")],
                                env=env, capture_output=True, text=True, timeout=20)
        calls_path = instance / "calls.jsonl"
        calls = [json.loads(line) for line in calls_path.read_text().splitlines()] if calls_path.exists() else []
        return result, instance, calls

    def test_variants_serve_correct_names_and_isolate_runtime_state(self):
        for variant in (None, "2b", "8b"):
            with self.subTest(variant=variant):
                result, instance, calls = self.launch(variant)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                selected = variant or "4b"
                repo_id, revision, _ = runtime.snapshot(selected)
                name = repo_id.split("/")[-1]
                self.assertEqual([call["kind"] for call in calls], ["verify", "serve"])
                self.assertIn("--verify-only", calls[0]["args"])
                self.assertEqual(calls[0]["args"][1:3], ["--variant", selected])
                args = calls[1]["args"]
                self.assertEqual(args[args.index("--served-model-name") + 1], name)
                self.assertEqual(args[args.index("--model") + 1], str(instance / "models" / name))
                self.assertEqual(args[args.index("--host") + 1], "127.0.0.1")
                profile = json.loads((instance / "gui-owl-service.json").read_text())
                self.assertEqual((profile["model_id"], profile["revision"], profile["served_model_name"]),
                                 (repo_id, revision, name))
                self.assertEqual(profile["variant"], selected)
                self.assertTrue((instance / "logs/gui-owl.log").is_file())
                for key in ("VLLM_CACHE_ROOT", "TORCHINDUCTOR_CACHE_DIR", "TRITON_CACHE_DIR", "HF_HOME"):
                    self.assertTrue(Path(calls[1]["env"][key]).is_relative_to(instance), key)

    def test_custom_served_name_is_recorded_and_passed_to_server(self):
        result, instance, calls = self.launch("8b", GUI_OWL_SERVED_MODEL_NAME="owl-eight-local")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        profile = json.loads((instance / "gui-owl-service.json").read_text())
        self.assertEqual(profile["served_model_name"], "owl-eight-local")
        args = calls[1]["args"]
        self.assertEqual(args[args.index("--served-model-name") + 1], "owl-eight-local")

    def test_8b_cannot_claim_the_4b_model_name(self):
        result, instance, calls = self.launch("8b", GUI_OWL_SERVED_MODEL_NAME="GUI-Owl-1.5-4B-Instruct")
        self.assertEqual(result.returncode, 2)
        self.assertIn("different variant", result.stderr)
        self.assertEqual(calls, [])
        self.assertFalse((instance / "gui-owl-service.json").exists())

    def test_failed_integrity_check_prevents_profile_and_server(self):
        result, instance, calls = self.launch("2b", MOCK_VERIFY_FAILURE="7")
        self.assertEqual(result.returncode, 7)
        self.assertEqual([call["kind"] for call in calls], ["verify"])
        self.assertFalse((instance / "gui-owl-service.json").exists())


if __name__ == "__main__":
    unittest.main()
