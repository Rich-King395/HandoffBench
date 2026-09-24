"""Preserve failed Gallery acceptance receipts; all processes/reads mocked."""

from tests.paths import PROJECT_ROOT
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tests.apps.gallery.test_resumebench_gallery_integration import gallery_snapshot

ROOT = PROJECT_ROOT
spec = importlib.util.spec_from_file_location("gallery_acceptance_under_test",
    ROOT / "tests/support/gallery_acceptance.py")
acceptance = importlib.util.module_from_spec(spec)
spec.loader.exec_module(acceptance)


class GalleryAcceptanceReceiptTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.directory = Path(self.temporary.name)

    def test_timeout_retains_partial_bytes_and_never_retries(self):
        error = subprocess.TimeoutExpired(["python", "test.py"], 60, output=b"partial stdout\n", stderr=b"partial stderr\n")
        report = {"operations": []}
        with patch.object(acceptance.subprocess, "run", side_effect=error) as run:
            with self.assertRaisesRegex(RuntimeError, "partial output retained"):
                acceptance.run_recorded_command("python", ["test.py"], self.directory, "timeout", report, timeout=60)
        run.assert_called_once()
        self.assertEqual((self.directory / "timeout.stdout.txt").read_text(), "partial stdout\n")
        self.assertEqual((self.directory / "timeout.stderr.txt").read_text(), "partial stderr\n")
        self.assertEqual(report["operations"][0]["status"], "timeout")

    def test_evidence_error_retained_even_when_evaluator_raises(self):
        evidence = {"status": "error", "reason": "unreadable_private_database"}
        with patch.object(acceptance, "read_gallery_snapshot", return_value=evidence):
            with self.assertRaisesRegex(RuntimeError, "evidence retained"):
                acceptance.verify_replay_business("adb", 2019, {"final_gallery_evidence": gallery_snapshot(2019)}, self.directory, 1)
        receipt = json.loads((self.directory / "replay-1-business.json").read_text())
        self.assertEqual(receipt["evidence"], evidence)
        self.assertEqual(receipt["verdict"]["status"], "error")

    def test_reader_exception_retained_before_stopping(self):
        with patch.object(acceptance, "read_gallery_snapshot", side_effect=OSError("read failed")) as read:
            with self.assertRaises(RuntimeError):
                acceptance.verify_replay_business("adb", 2019, {}, self.directory, 2)
        read.assert_called_once()
        receipt = json.loads((self.directory / "replay-2-business.json").read_text())
        self.assertEqual(receipt["error"]["type"], "OSError")
        self.assertEqual(receipt["verdict"]["status"], "error")

    def test_readable_mismatch_and_correct_goal_remain_distinct(self):
        initial = gallery_snapshot(2019)
        for index, goal in enumerate((False, True), 3):
            with patch.object(acceptance, "read_gallery_snapshot", return_value=gallery_snapshot(2019, goal=goal)):
                if goal:
                    acceptance.verify_replay_business("adb", 2019, {"final_gallery_evidence": initial}, self.directory, index)
                else:
                    with self.assertRaises(RuntimeError):
                        acceptance.verify_replay_business("adb", 2019, {"final_gallery_evidence": initial}, self.directory, index)
            receipt = json.loads((self.directory / f"replay-{index}-business.json").read_text())
            self.assertEqual(receipt["verdict"]["status"], "true" if goal else "false")
            self.assertEqual(receipt["model_calls"], 0)


if __name__ == "__main__":
    unittest.main()
