from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.core.runner import RunRecorder


class Device:
    adb_path = "adb-test"
    serial = "emulator-5558"

    def capture(self, directory, deadline=None):
        Path(directory).mkdir(parents=True)
        return {"xml": "<hierarchy><node/></hierarchy>", "screenshot": "public.png"}


class YoutubeCaptureIsolationTests(unittest.TestCase):
    def test_only_private_speed_task_captures_read_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = RunRecorder(Path(tmp) / "run", task_app="com.google.android.youtube", task_id=2057)
            with patch("resumebench.evaluation.apps.youtube_evidence.read_youtube_snapshot",
                       return_value={"status": "ok", "private_marker": "not_agent_input"}) as read:
                private = recorder.capture(Device(), actor="evaluator", phase="prefix")
                public = recorder.capture(Device(), actor="agent", phase="resume")
            self.assertEqual(read.call_count, 1)
            self.assertIn("youtube_snapshot", private)
            self.assertNotIn("youtube_snapshot", public)
            self.assertFalse(any((Path(tmp) / "run" / "observations").rglob("youtube_snapshot.json")))

    def test_other_tasks_never_request_entry_media(self):
        with tempfile.TemporaryDirectory() as tmp:
            for task in (2056, 2055):
                recorder = RunRecorder(Path(tmp) / str(task), task_app="com.google.android.youtube", task_id=task)
                with patch("resumebench.evaluation.apps.youtube_evidence.read_youtube_snapshot") as read:
                    recorder.capture(Device(), actor="evaluator", phase="prefix")
                read.assert_not_called()

    def test_media_fault_remains_private_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = RunRecorder(Path(tmp) / "run", task_app="com.google.android.youtube", task_id=2057)
            with patch("resumebench.evaluation.apps.youtube_evidence.read_youtube_snapshot",
                       side_effect=RuntimeError("unavailable")):
                state = recorder.capture(Device(), actor="evaluator", phase="takeover")
            self.assertEqual(state["youtube_snapshot"]["status"], "error")

    def test_parameter_speed_capture_keeps_real_identity_and_private_boundary(self):
        for task_id in (2066, 2067):
            with self.subTest(task=task_id), tempfile.TemporaryDirectory() as tmp:
                recorder = RunRecorder(Path(tmp) / "run", task_app="com.google.android.youtube", task_id=task_id)
                with patch("resumebench.evaluation.apps.youtube_evidence.read_youtube_snapshot",
                           return_value={"status": "ok", "task_id": task_id}) as read:
                    private = recorder.capture(Device(), actor="evaluator", phase="prefix")
                    public = recorder.capture(Device(), actor="agent", phase="resume")
                self.assertEqual(read.call_args.args[2], task_id)
                self.assertEqual(read.call_count, 1)
                self.assertEqual(private["youtube_snapshot"]["task_id"], task_id)
                self.assertNotIn("youtube_snapshot", public)
                self.assertFalse(any((recorder.directory / "observations").rglob("youtube_snapshot.json")))


if __name__ == "__main__":
    unittest.main()
