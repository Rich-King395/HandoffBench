"""Integration boundaries for the only private YouTube takeover entry."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import yaml

from resumebench.core.config import ConfigError, load_suite
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.core.runner import RunRecorder
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps import youtube_evidence as yt
from scripts.youtube.seed_config import SCENARIO, SPEED_SCENARIO, write_fragments
from tests.apps.youtube.test_resumebench_youtube_evidence import snapshot


class YoutubeCheckpointBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        write_fragments(self.root)
        self.path = self.root / "tasks.json"

    def suite(self, scenario=SPEED_SCENARIO):
        return load_suite(self.path, mode="takeover", scenario_id=scenario)

    def change(self, filename, mutate):
        path = self.root / filename
        data = yaml.safe_load(path.read_text()) if filename.endswith(".yaml") else json.loads(path.read_text())
        mutate(data)
        path.write_text(yaml.safe_dump(data, sort_keys=False) if filename.endswith(".yaml") else json.dumps(data))

    def test_exact_2057_checkpoint_is_replay_only_and_initial_remains_normal(self):
        suite = self.suite()
        task = next(row for row in suite["tasks"] if row["id"] == 2057)
        name = validate_replay_checkpoint(suite["scenario"], task, suite["checks"])
        self.assertEqual(name, "youtube_2057_checkpoint")
        self.assertEqual(task["preparation"]["initial_check"], "youtube_2057_initial")
        self.assertEqual(suite["checks"].required_evidence([name]), {yt.SOURCE})
        self.assertNotIn(name, suite["scenario"]["resume_checks"])

    def test_video_find_2056_cannot_adopt_2057_replay_checkpoint(self):
        suite = self.suite(SCENARIO)
        task = next(row for row in suite["tasks"] if row["id"] == 2056)
        scenario = {**suite["scenario"], "replay_initial_check": "youtube_2057_checkpoint"}
        with self.assertRaises(ValueError):
            validate_replay_checkpoint(scenario, task, suite["checks"])

    def test_replay_checkpoint_and_entry_must_bind_the_same_ui_guard(self):
        self.change("checks.yaml", lambda data: data["checks"]["youtube_2057_checkpoint"].update(ui_check="youtube_2057_home"))
        with self.assertRaises(ConfigError):
            self.suite()

    def test_wrong_checkpoint_kind_or_missing_ui_guard_is_rejected(self):
        for mutation in (lambda d: d["checks"]["youtube_2057_checkpoint"].update(kind="goal"),
                         lambda d: d["checks"]["youtube_2057_checkpoint"].pop("ui_check")):
            write_fragments(self.root)
            self.change("checks.yaml", mutation)
            with self.subTest(mutation=mutation), self.assertRaises(ConfigError):
                self.suite()

    def test_checkpoint_cannot_be_used_as_a_recovery_success_rule(self):
        self.change("scenarios.yaml", lambda data: data["scenarios"][1].update(resume_checks=["youtube_2057_checkpoint"]))
        with self.assertRaises(ConfigError):
            self.suite()

    def test_initial_and_goal_cannot_bind_another_task_private_projection(self):
        for key in ("youtube_2057_initial", "youtube_2057_goal"):
            write_fragments(self.root)
            self.change("checks.yaml", lambda data: data["checks"][key].update(task_id=2056))
            with self.subTest(key=key), self.assertRaises(ConfigError):
                self.suite()

    def test_private_youtube_guard_cannot_escape_into_2056_flow(self):
        def mutate(data):
            flow = data["flows"][SCENARIO]
            flow["after_check"] = "youtube_2057_handoff"
            flow["states"]["paused"]["check"] = "youtube_2057_handoff"
        self.change("flows.yaml", mutate)
        with self.assertRaisesRegex(ConfigError, "declared speed-template task"):
            self.suite(SCENARIO)

    def test_private_2056_entry_is_not_added_to_the_2057_only_exception(self):
        self.change("checks.yaml", lambda data: data["checks"].update(youtube_2056_entry={
            "source": yt.SOURCE, "package": yt.PACKAGE, "task_id": 2056, "kind": "initial", "ui_check": "youtube_2056_home"}))
        with self.assertRaisesRegex(ConfigError, "UI-only"):
            self.suite(SCENARIO)

    def test_checker_does_not_invent_missing_private_identity_for_visible_slider(self):
        suite = self.suite()
        xml = ('<hierarchy><node package="' + yt.PACKAGE + '" resource-id="' + yt.PREFIX
               + 'slider_seek_bar" content-desc="1.50x" text="25.0" bounds="[0,0][500,100]"/></hierarchy>')
        result = suite["checks"].check("youtube_2057_entry", {"xml": xml, "activity": [yt.ACTIVITY]})
        self.assertEqual(result["status"], "error")


class CaptureDevice:
    adb_path, serial = "adb", "fake-youtube"

    def capture(self, directory, deadline=None):
        directory = Path(directory)
        directory.mkdir(parents=True)
        state = {"xml": '<hierarchy><node package="' + yt.PACKAGE + '" /></hierarchy>',
                 "activity": [yt.ACTIVITY], "screenshot": str(directory / "screen.png")}
        (directory / "state.json").write_text(json.dumps(state))
        return state


class YoutubePrivateCaptureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_evaluator_speed_capture_reads_privately_then_agent_capture_is_clean(self):
        recorder = RunRecorder(self.root / "speed", task_app=yt.PACKAGE, task_id=2057)
        private = snapshot(2057)
        with patch.object(yt, "read_youtube_snapshot", return_value=private) as read:
            checked = recorder.capture(CaptureDevice(), actor="evaluator", phase="entry")
            public = recorder.capture(CaptureDevice(), actor="agent", phase="resume")
        self.assertEqual(read.call_count, 1)
        self.assertEqual(checked["youtube_snapshot"], private)
        self.assertNotIn("youtube_snapshot", public)
        self.assertEqual(len(list((recorder.directory / "private").rglob("youtube_snapshot.json"))), 1)
        self.assertEqual(list((recorder.directory / "observations").rglob("youtube_snapshot.json")), [])
        self.assertNotIn("reported_speed", json.dumps(public))

    def test_find_task_or_other_package_does_not_gain_private_capture_exception(self):
        for task_id, package in ((2056, yt.PACKAGE), (2057, "other.app"), (2058, yt.PACKAGE)):
            recorder = RunRecorder(self.root / str(task_id) / package, task_app=package, task_id=task_id)
            with patch.object(yt, "read_youtube_snapshot") as read:
                state = recorder.capture(CaptureDevice(), actor="evaluator", phase="entry")
            read.assert_not_called()
            self.assertNotIn("youtube_snapshot", state)

    def test_private_reader_failure_is_preserved_as_error_without_exception_text(self):
        recorder = RunRecorder(self.root / "error", task_app=yt.PACKAGE, task_id=2057)
        with patch.object(yt, "read_youtube_snapshot", side_effect=RuntimeError("private unfiltered stderr")):
            state = recorder.capture(CaptureDevice(), actor="evaluator", phase="entry")
        self.assertEqual(state["youtube_snapshot"]["status"], "error")
        self.assertNotIn("private unfiltered stderr", repr(state))


if __name__ == "__main__":
    unittest.main()
