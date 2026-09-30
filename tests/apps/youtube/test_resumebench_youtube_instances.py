"""Parameterized goals, initial-state receipts, and child evidence boundaries."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import youtube_evidence as yt
from resumebench.evaluation.apps import youtube_filter_evidence as filt
from resumebench.evaluation.checks import Checker
from scripts.youtube import instance_config as config, seed_config, templates_config, ui
from scripts.youtube.prepare import YoutubePreparer, PreparationError
from tests.apps.youtube.test_resumebench_youtube_evidence import snapshot, rule, xml
from tests.apps.youtube.test_resumebench_youtube_templates import page, type_options


def base_documents():
    seeds, templates = seed_config.fragment(), templates_config.fragment()
    base = {key: {key: deepcopy(seeds[key] + templates[key]) if key in {"tasks", "recipes"}
                  else {**deepcopy(seeds[key]), **deepcopy(templates[key])}}
            for key in ("tasks", "checks", "flows", "locators", "recipes")}
    base["scenarios"] = {"entries": {**deepcopy(seeds["entries"]), **deepcopy(templates["entries"])},
                         "scenarios": deepcopy(seeds["scenarios"] + templates["scenarios"])}
    return base


class FilterDevice:
    def __init__(self, value):
        dialog = page("filter-all")
        dialog["xml"] = dialog["xml"].replace('text="All"', 'text="' + value + '"')
        self.states = iter([page("results"), page("more"), dialog, type_options(value), dialog, page("results")])
        self.actions = []

    def capture(self, directory, deadline=None):
        return next(self.states)

    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        return {"success": True}


class AutoplayPreparation(YoutubePreparer):
    """Run the actual preparation branch with fixture-backed UI operations."""
    def __init__(self, task, initial_on, directory):
        super().__init__(SimpleNamespace(serial="fake"), task, directory, {}, checker=object())
        self.actual_on = initial_on
        self.operations = []

    def current(self):
        return {**page("autoplay-on" if self.actual_on else "autoplay-off"), "directory": str(self.directory / "switch-capture")}

    def home(self):
        self.operations.append("home")
        return {"home": True}

    def click(self, target, *, before=None, after=None):
        self.operations.append({"target": target, "before": before, "after": after})
        if target == templates_config.TITLE_SELECTOR("Autoplay next video"):
            self.actual_on = not self.actual_on
        return self.current()

    def wait(self, names, *, timeout=40):
        return ("autoplay_on" if self.actual_on else "autoplay_off"), self.current()

    def wait_stable_autoplay(self):
        page = self.current()
        for phase in ("autoplay_on", "autoplay_off"):
            if self.checker.check(phase, page)["status"] == "true":
                return phase, page
        raise PreparationError("youtube_autoplay_initial_value_not_proven")

    def finish(self, state, requested):
        return state


class YoutubeInstanceTests(unittest.TestCase):
    def setUp(self):
        self.records = {row["task_id"]: deepcopy(row) for row in config.INSTANCE_RECORDS}
        self.binding = patch("resumebench.core.instances.get_instance", side_effect=lambda task: deepcopy(self.records.get(task)))
        self.binding.start()
        self.addCleanup(self.binding.stop)
        self.base = base_documents()
        self.fragment = config.build(self.base, list(self.records.values()))
        self.checker = Checker({"version": 10, "checks": self.fragment["checks"]})

    def test_children_have_owned_identities_and_leave_source_semantics_unchanged(self):
        self.assertEqual(self.base, base_documents())
        for task, record in self.records.items():
            prefix = f"youtube_{task}_"
            entry = self.fragment["scenarios"]["entries"][prefix + "entry"]
            self.assertEqual(entry["task_id"], task)
            flow = self.fragment["flows"][record["scenario_id"]]
            for state in flow["states"].values():
                self.assertTrue(state["check"].startswith(prefix))
                if "target" in state.get("action", {}):
                    self.assertTrue(state["action"]["target"].startswith(prefix))
            scenario = next(s for s in self.fragment["scenarios"]["scenarios"] if s["id"] == record["scenario_id"])
            self.assertEqual((scenario["prefix_max_decisions"], scenario["resume_max_decisions"]), (20, 20))
            goal = self.fragment["checks"][prefix + "goal"]
            if "source" in goal:
                self.assertEqual(goal["task_id"], task)
        self.assertEqual(config.task_contract(2057)[1]["target_speed"], 1.5)
        self.assertEqual(config.task_contract(2060)[1]["target_type"], "Videos")
        self.assertIs(config.task_contract(2061)[1]["initial_enabled"], True)

    def test_unknown_missing_wrong_type_or_unsupported_parameters_are_rejected(self):
        mutants = []
        for task, key, value in ((2066, "target_speed", True), (2066, "target_speed", 1.0),
                                  (2066, "video_title", "another upload"), (2067, "takeover_speed", 1.5),
                                  (2068, "query", "another query"), (2068, "target_type", "All"),
                                  (2069, "initial_enabled", True), (2069, "initial_enabled", 0)):
            row = deepcopy(self.records[task]); row["parameters"][key] = value; mutants.append(row)
        row = deepcopy(self.records[2066]); row["parameters"]["undeclared"] = "extra"; mutants.append(row)
        row = deepcopy(self.records[2066]); row["task_id"] = 2070; mutants.append(row)
        row = deepcopy(self.records[2069]); row["description"] = "Turn autoplay off"; mutants.append(row)
        row = deepcopy(self.records[2068]); del row["parameters"]["initial_type"]; mutants.append(row)
        for row in mutants:
            with self.subTest(row=row), self.assertRaises(ValueError):
                config.instance_contract(row)

    def test_speed_goals_initial_values_and_media_identity_are_independent(self):
        for task, target in ((2066, 1.25), (2067, 2.0)):
            current = snapshot(task)
            state = {"youtube_snapshot": current, "xml": xml()}
            self.assertEqual(yt.evaluate_youtube(rule(task, "initial"), state)["status"], "true")
            self.assertEqual(yt.evaluate_youtube(rule(task), state)["status"], "false")
            current["session"]["reported_speed"] = target
            self.assertEqual(yt.evaluate_youtube(rule(task), state)["status"], "true")
            self.assertEqual(yt.evaluate_youtube(rule(task, "initial"), state)["status"], "false")
            for key, value in (("title", "another upload"), ("channel", "another channel"),
                               ("state", 3), ("reported_speed", 1.5), ("reported_speed", 0.0)):
                changed = deepcopy(current); changed["session"][key] = value
                self.assertEqual(yt.evaluate_youtube(rule(task), {**state, "youtube_snapshot": changed})["status"], "false")
            with self.assertRaises(yt.YoutubeEvidenceError):
                yt.evaluate_youtube(rule(task), {**state, "youtube_snapshot": snapshot(2057)})

    def test_runtime_sidecar_is_parameter_authority_and_undeclared_children_fail(self):
        self.records[2066]["parameters"]["target_speed"] = 2.0
        self.records[2066]["description"] = config.description(2057, self.records[2066]["parameters"])
        current = snapshot(2066); current["session"]["reported_speed"] = 1.25
        state = {"youtube_snapshot": current, "xml": xml()}
        self.assertEqual(yt.evaluate_youtube(rule(2066), state)["status"], "false")
        current["session"]["reported_speed"] = 2.0
        self.assertEqual(yt.evaluate_youtube(rule(2066), state)["status"], "true")
        self.assertEqual(config.INSTANCE_RECORDS[0]["parameters"]["target_speed"], 1.25)
        with self.assertRaises(yt.YoutubeEvidenceError):
            yt.evaluate_youtube(rule(2070), {"youtube_snapshot": snapshot(2070), "xml": xml()})

    def test_child_private_capture_keeps_real_id_and_never_enters_agent_observation(self):
        from resumebench.core.runner import RunRecorder
        from tests.apps.youtube.test_resumebench_youtube_integration import CaptureDevice
        with tempfile.TemporaryDirectory() as temp:
            recorder = RunRecorder(Path(temp) / "child", task_app=yt.PACKAGE, task_id=2066)
            with patch.object(yt, "read_youtube_snapshot", return_value=snapshot(2066)) as read:
                private = recorder.capture(CaptureDevice(), actor="evaluator", phase="entry")
                public = recorder.capture(CaptureDevice(), actor="agent", phase="resume")
            self.assertEqual(read.call_args.args[2], 2066)
            self.assertEqual(private["youtube_snapshot"]["task_id"], 2066)
            self.assertNotIn("youtube_snapshot", public)
            self.assertNotIn("reported_speed", json.dumps(public))
            self.assertEqual(list((recorder.directory / "observations").rglob("youtube_snapshot.json")), [])

    def test_target_slider_requires_same_task_paused_session_and_actual_target_speed(self):
        for task, target in ((2066, 1.25), (2067, 2.0)):
            current = snapshot(task); current["session"]["reported_speed"] = target
            panel = ('<hierarchy><node package="' + yt.PACKAGE + '" resource-id="' + yt.PREFIX
                     + f'slider_seek_bar" content-desc="{target:.2f}x" bounds="[0,0][500,100]" /></hierarchy>')
            state = {"youtube_snapshot": current, "xml": panel}
            self.assertEqual(yt.evaluate_youtube(rule(task, "checkpoint"), state)["status"], "true")
            current["session"]["reported_speed"] = 1.0
            self.assertEqual(yt.evaluate_youtube(rule(task, "checkpoint"), state)["status"], "false")
            current["session"]["reported_speed"] = target
            self.assertEqual(yt.evaluate_youtube(rule(task), state)["status"], "false")
            with self.assertRaises(yt.YoutubeEvidenceError):
                yt.evaluate_youtube(rule(task, "checkpoint"), {"xml": panel})

    def test_applied_playlists_not_all_videos_channels_or_a_draft_is_success(self):
        goal = self.fragment["checks"]["youtube_2068_goal"]
        for selected in ("All", "Videos", "Channels", "Playlists"):
            with tempfile.TemporaryDirectory() as temp:
                device = FilterDevice(selected)
                proof = filt.read_youtube_filter_snapshot(device, Path(temp) / "reader", task_id=2068)
            result = filt.check_youtube_filter(goal, {filt.SOURCE: proof})
            self.assertEqual(result["status"], "true" if selected == "Playlists" else "false", result)
            self.assertEqual(device.actions, filt.READ_ACTIONS)
            self.assertTrue(proof["restored"])
            wrong = deepcopy(proof); wrong["task_id"] = 2060
            self.assertEqual(filt.check_youtube_filter(goal, {filt.SOURCE: wrong})["status"], "error")
            if selected == "Playlists":
                self.assertEqual(self.checker.check("youtube_2068_goal", {**page("results"), filt.SOURCE: proof})["status"], "true")
                self.assertEqual(self.checker.check("youtube_2068_goal", {**page("filter-videos"), filt.SOURCE: proof})["status"], "false")
        self.assertEqual(self.checker.check("youtube_2068_goal", page("results"))["status"], "error")

    def test_autoplay_on_goal_off_entry_and_specific_switch_identity(self):
        for name, on, expected in (("entry", False, "true"), ("entry", True, "false"),
                                    ("goal", False, "false"), ("goal", True, "true")):
            self.assertEqual(self.checker.check("youtube_2069_" + name, page("autoplay-on" if on else "autoplay-off"))["status"], expected)
        wrong = page("autoplay-on")
        wrong["xml"] = wrong["xml"].replace('text="Autoplay next video"', 'text="Another preference"')
        self.assertEqual(self.checker.check("youtube_2069_goal", wrong)["status"], "false")

    def test_preparer_records_real_off_proof_then_home_and_preserves_legacy_on(self):
        with tempfile.TemporaryDirectory() as temp:
            for task, desired in ((2069, False), (2061, True)):
                for initial in (True, False):
                    worker = AutoplayPreparation(task, initial, Path(temp))
                    final = worker.run_template("baseline")
                    self.assertEqual(final, {"home": True})
                    self.assertIs(worker.actual_on, desired)
                    self.assertIs(worker.report["autoplay_initial_enabled"], desired)
                    self.assertEqual(worker.report["autoplay_initial_check"], f'youtube_{task}_autoplay_' + ("on" if desired else "off"))
                    self.assertEqual(worker.report["autoplay_initial_verdict"]["status"], "true")
                    toggles = [a for a in worker.operations if isinstance(a, dict) and a["target"] == templates_config.TITLE_SELECTOR("Autoplay next video")]
                    self.assertEqual(len(toggles), 2 if initial == desired else 1)
                    self.assertTrue(worker.report["autoplay_persistence"]["verified"])
                    self.assertEqual(worker.operations.count("home"), 3)
                    if task == 2061:
                        self.assertEqual(worker.report["autoplay_enabled_check"], "youtube_2061_autoplay_on")
                    else:
                        self.assertNotIn("autoplay_enabled_evidence", worker.report)

    def test_preparer_rejects_incorrect_switch_capture_even_when_click_claims_success(self):
        with tempfile.TemporaryDirectory() as temp:
            worker = AutoplayPreparation(2069, True, Path(temp))
            with patch.object(worker, "current", return_value={**page("autoplay-on"), "directory": temp}):
                with self.assertRaisesRegex(PreparationError, "initial_value_not_proven"):
                    worker.run_template("baseline")

    def test_checked_in_reference_plans_derive_from_parameters_and_fit_total_budget(self):
        directory = Path(config.__file__).parent / "reference"
        for record in self.records.values():
            for mode in ("no_takeover", "takeover"):
                plan = config.reference_plan(record, mode)
                self.assertEqual(plan, json.loads((directory / f'{record["task_id"]}-{mode}.json').read_text()))
                self.assertLessEqual(len(plan["steps"]), 20)
                self.assertEqual(plan["task_id"], record["task_id"])
                self.assertNotIn("reported_speed", json.dumps(plan))
                if record["source_task_id"] == 2061 and mode == "takeover":
                    self.assertEqual(plan["steps"][-1]["action"], {"action": "done"})
                    self.assertEqual(plan["steps"][-1]["guards"][0]["selector"]["equals"]["checked"], "true")


if __name__ == "__main__":
    unittest.main()
