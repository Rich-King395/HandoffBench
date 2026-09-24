"""Filter witnesses stay private and cannot authorize another task or device."""
from copy import deepcopy
import importlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.core.config import ConfigError, _evidence_environment
from resumebench.core.runner import RunRecorder


CASES = (
    (2058, "com.amazon.mShop.android.shopping", "32.17.0.100", "android_amazon_brand",
     "resumebench.evaluation.apps.amazon_brand_evidence", "read_amazon_brand"),
    (2060, "com.google.android.youtube", "20.10.41", "android_youtube_search_filter",
     "resumebench.evaluation.apps.youtube_filter_evidence", "read_youtube_filter_snapshot"),
)


class CaptureDevice:
    def capture(self, directory, deadline=None):
        directory = Path(directory)
        directory.mkdir(parents=True)
        return {"xml": "<hierarchy><node text='Public UI'/></hierarchy>",
                "screenshot": str(directory / "screen.png")}


class EvidenceRequest:
    def __init__(self, source):
        self.source = source
        self.config = {"checks": {"goal": {"source": source}, "recovery": {"source": source}}}

    def required_evidence(self, names):
        return {self.source}


class OnlineFilterCaptureTests(unittest.TestCase):
    def test_terminal_and_recovery_share_one_private_read_without_polluting_agent_capture(self):
        for task_id, package, _, source, module, reader in CASES:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                recorder = RunRecorder(Path(tmp) / "run", task_app=package, task_id=task_id)
                device = CaptureDevice()
                original = recorder.capture(device, actor="evaluator", phase="terminal")
                with patch.object(importlib.import_module(module), reader,
                                  return_value={"status": "ok", "private_marker": source}) as read:
                    checked = recorder.verification_evidence(device, EvidenceRequest(source),
                        ["goal", "recovery"], original, phase="terminal")
                    public = recorder.capture(device, actor="agent", phase="resume")
                read.assert_called_once()
                self.assertEqual(checked[source]["private_marker"], source)
                self.assertNotIn(source, original)
                self.assertNotIn(source, public)
                self.assertEqual(len(list((recorder.directory / "private").rglob(source + ".json"))), 1)
                self.assertEqual(list((recorder.directory / "observations").rglob(source + ".json")), [])

    def test_reader_failure_remains_private_evidence_error(self):
        for task_id, package, _, source, module, reader in CASES:
            with self.subTest(source=source), tempfile.TemporaryDirectory() as tmp:
                recorder = RunRecorder(Path(tmp) / "run", task_app=package, task_id=task_id)
                with patch.object(importlib.import_module(module), reader,
                                  side_effect=RuntimeError("private remote trace")):
                    result = recorder.verification_evidence(CaptureDevice(), EvidenceRequest(source),
                        ["goal"], {}, phase="terminal")
                self.assertEqual(result[source]["status"], "error")
                self.assertNotIn("private remote trace", json.dumps(result))

    def test_filter_source_is_bound_to_calibrated_task_package_and_environment(self):
        for task_id, package, version, source, _, _ in CASES:
            task = {"id": task_id, "app": package, "environment": {
                "android_api": 31, "width": 1080, "height": 2400, "density": 420,
                "locale": "en-US", "orientation": "portrait", "app_version": version}}
            checker = EvidenceRequest(source)
            _evidence_environment(task, checker, ["goal"])
            for mutation in (lambda t: t.update(id=2054), lambda t: t.update(app="another.app"),
                             lambda t: t["environment"].update(app_version="different"),
                             lambda t: t["environment"].update(locale="zh-CN")):
                changed = deepcopy(task)
                mutation(changed)
                with self.subTest(source=source, task=changed), self.assertRaises(ConfigError):
                    _evidence_environment(changed, checker, ["goal"])


if __name__ == "__main__":
    unittest.main()
