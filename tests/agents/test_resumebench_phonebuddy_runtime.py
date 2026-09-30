"""PhoneBuddy's isolated serving boundary; no GPU or network is needed."""
import base64
import hashlib
import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def load_script(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


server = load_script("serve_phonebuddy")
downloader = load_script("download_phonebuddy")


class PhoneBuddyRuntimeTests(unittest.TestCase):
    def image_part(self):
        stream = io.BytesIO()
        Image.new("RGB", (4, 8), "red").save(stream, format="PNG")
        return {"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + base64.b64encode(stream.getvalue()).decode()}}

    def test_native_generation_and_visible_reasoning_are_preserved(self):
        generation, thinking, skip = server.generation_options({"model": "PhoneBuddy-4B"})
        self.assertTrue(thinking)
        self.assertFalse(skip)
        self.assertFalse(generation["do_sample"])
        self.assertEqual(generation["max_new_tokens"], 8192)
        self.assertNotIn("temperature", generation)
        self.assertNotIn("top_k", generation)
        sampled, _, _ = server.generation_options({"temperature": 0.6, "top_k": -1, "max_tokens": 256})
        self.assertEqual(sampled["top_k"], 0)
        self.assertTrue(sampled["do_sample"])

    def test_rejects_ignored_or_unbounded_request_parameters(self):
        for request in (
            {"tools": []}, {"stream": True}, {"max_tokens": 9000}, {"max_tokens": True},
            {"max_tokens": 3, "max_completion_tokens": 3}, {"top_p": float("nan")},
            {"chat_template_kwargs": {"unexpected": True}}, {"skip_special_tokens": "False"},
        ):
            with self.subTest(request=request), self.assertRaises(ValueError):
                server.generation_options(request)

    def test_image_decoding_keeps_message_order_and_dimensions(self):
        messages = [{"role": "system", "content": ""}, {"role": "user", "content": [
            {"type": "text", "text": "prompt"}, self.image_part(), {"type": "text", "text": "goal"}]}]
        result = server.prepare_messages(messages)
        self.assertEqual(result[0], messages[0])
        self.assertEqual([p["type"] for p in result[1]["content"]], ["text", "image", "text"])
        self.assertEqual(result[1]["content"][1]["image"].size, (4, 8))

    def test_remote_images_and_multiple_images_are_rejected(self):
        remote = {"type": "image_url", "image_url": {"url": "https://example.com/screenshot.png"}}
        for content in ([remote], [self.image_part(), self.image_part()], [{"type": "text", "text": "no image"}]):
            with self.subTest(content_count=len(content)), self.assertRaises(ValueError):
                server.prepare_messages([{"role": "user", "content": content}])

    def test_prompt_literal_is_verified_without_executing_runner(self):
        source = b'raise RuntimeError("must never execute")\nQWEN3_5_SFT_EN_SYSTEM_PROMPT = "official prompt"\n'
        with patch.object(downloader, "SOURCE_SHA256", hashlib.sha256(source).hexdigest()), \
             patch.object(downloader, "PROMPT_SHA256", hashlib.sha256(b"official prompt").hexdigest()):
            self.assertEqual(downloader.extract_prompt(source), b"official prompt")
            with self.assertRaisesRegex(ValueError, "runner SHA-256"):
                downloader.extract_prompt(source + b"# changed")

    def test_checkpoint_verification_is_read_only_and_detects_corruption(self):
        data = b"pinned bytes"
        expected = {"config.json": {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}}
        with tempfile.TemporaryDirectory() as directory, patch.object(downloader, "EXPECTED_FILES", expected):
            path = Path(directory) / "config.json"
            path.write_bytes(data)
            self.assertEqual(len(downloader.verify_directory(Path(directory))), 1)
            self.assertEqual([p.name for p in Path(directory).iterdir()], ["config.json"])
            path.write_bytes(b"wrong bytes!")
            with self.assertRaisesRegex(ValueError, "verification failed"):
                downloader.verify_directory(Path(directory))


if __name__ == "__main__":
    unittest.main()
