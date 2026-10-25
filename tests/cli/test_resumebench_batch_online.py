"""Online Apps require snapshots and preparation receipts, not data ownership."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from resumebench.batch import online, planning
from scripts import run_resumebench_batch as batch
from scripts import run_resumebench_acceptance as acceptance
from tests.cli.environment_fixtures import baseline_file


class Checker:
    config = {"checks": {"initial": {}, "entry": {}, "checkpoint": {}}}

    def check(self, name, state):
        return deepcopy(state.get(name, {"status": "error"}))

    def required_evidence(self, names):
        return set()


class OnlineLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.task = {"id": 2054, "app": online.PACKAGES["amazon"], "description": "Frozen public goal",
                     "environment": {"app_version": "32.17.0.100"}, "preparation": {"initial_check": "initial"}}
        self.suite = {"scenario": None, "checks": Checker()}

    def files(self, state="baseline", final="initial"):
        captured = {"serial": "device-test", "initial": {"status": "true" if state == "baseline" else "false"},
                    "entry": {"status": "true" if state == "entry" else "false"}, "checkpoint": {"status": "true"}}
        capture = self.directory / "final_state.json"
        capture.write_text(json.dumps(captured))
        receipt = {"version": 1, "scope": online.RECEIPT_SCOPE, "task_id": 2054, "device": "device-test",
                   "package": self.task["app"], "app_version": "32.17.0.100", "requested_state": state,
                   "goal": self.task["description"], "evidence": str(capture), "final_check": final,
                   "baseline_restoration_required": True}
        target = self.directory / "receipt.json"
        target.write_text(json.dumps(receipt))
        report = {"passed": True, "scope": "external_amazon_preparation", "task_id": 2054,
                  "requested_state": state, "device": "device-test", "final_state_path": str(capture),
                  "preparation_receipt": str(target), "final_check": final, "model_calls": 0,
                  "session_cleanup": {"status": "ok"}}
        return report

    def verify(self, report, state="baseline", *, retained_session=False):
        return online.verify_stage(self.directory / "result.json", report, 0, task=self.task,
                                   suite=self.suite, state=state, phase="prepare", retained_session=retained_session)

    def retained_files(self):
        self.suite["scenario"] = {"task_id": 2054, "entry_check": "entry"}
        report = self.files("entry", "entry")
        report["session_id"] = "live-appium-session"
        report["session_cleanup"] = {"status": "retained_for_replay", "session_id": report["session_id"]}
        path = Path(report["preparation_receipt"])
        receipt = json.loads(path.read_text()); receipt["session_id"] = report["session_id"]
        path.write_text(json.dumps(receipt))
        return report

    def test_retained_replay_requires_explicit_internal_audit(self):
        report = self.retained_files()
        with self.assertRaisesRegex(online.LifecycleError, "cleanup must be ok"):
            self.verify(report, "entry")
        verdict = self.verify(report, "entry", retained_session=True)
        self.assertEqual(verdict["session_id"], report["session_id"])
        self.assertEqual(verdict["status"], "true")

    def test_retained_replay_rejects_absent_or_conflicting_session_identity(self):
        for field, value in (("session_id", None), ("session_id", " "),
                             ("session_cleanup", {"status": "ok"}),
                             ("session_cleanup", {"status": "retained_for_replay", "session_id": "other"})):
            report = self.retained_files(); report[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(online.LifecycleError):
                self.verify(report, "entry", retained_session=True)
        report = self.retained_files()
        path = Path(report["preparation_receipt"])
        receipt = json.loads(path.read_text()); receipt["session_id"] = "another-session"
        path.write_text(json.dumps(receipt))
        with self.assertRaisesRegex(online.LifecycleError, "another task/device/state"):
            self.verify(report, "entry", retained_session=True)

    def test_retained_replay_does_not_expand_to_baseline_youtube_or_bypass_entry_check(self):
        report = self.retained_files()
        with self.assertRaisesRegex(online.LifecycleError, "only supported for Amazon"):
            self.verify(report, "baseline", retained_session=True)
        for task_id in (2056, 2057):
            with self.subTest(task=task_id), self.assertRaisesRegex(online.LifecycleError, "only supported for Amazon"):
                online.verify_stage(self.directory / "result.json", report, 0,
                    task={**self.task, "id": task_id}, suite=self.suite, state="entry", retained_session=True)
        path = Path(report["final_state_path"])
        captured = json.loads(path.read_text()); captured["entry"]["status"] = "false"
        path.write_text(json.dumps(captured))
        with self.assertRaisesRegex(online.LifecycleError, "formal initial/entry"):
            self.verify(report, "entry", retained_session=True)

    def test_online_adapter_routes_each_app_and_requires_snapshots(self):
        self.assertIs(planning.adapter("online_v1"), online)
        self.assertEqual(online.TASK_IDS, online.SNAPSHOT_ONLY_TASK_IDS)
        self.assertEqual(online.TASK_IDS, frozenset(range(2054, 2070)))
        self.assertEqual(online.IN_SESSION_REPLAY_TASK_IDS, frozenset({2054, 2055, 2058, 2059, 2062, 2063, 2064, 2065}))
        for task_id, app in online.APPS.items():
            stage = online.build_stage(task_id, "prepare", initialize=True, output=self.directory / str(task_id),
                python="test-python", device_args={"device": "a serial", "adb": "/some path/adb"})
            self.assertIn(f"scripts/{app}/prepare.py", stage["argv"][1])
            self.assertIn("a serial", stage["argv"])
            self.assertEqual(stage["result_layout"], "direct")
            self.assertNotIn("--initialize", stage["argv"])
            self.assertNotIn("--manifest", stage["argv"])

    def test_rejects_post_trial_cleanup_ownership_reuse_and_unbound_entry(self):
        for phase, values in (("cleanup", {}), ("prepare", {"manifest": "old-owned.json"}),
                              ("prepare", {"state": "entry"})):
            with self.assertRaises(online.LifecycleError):
                online.build_stage(2054, phase, output=self.directory, python="python", **values)

    def test_verified_preparation_is_not_business_ownership(self):
        report = self.files()
        verdict = self.verify(report)
        self.assertEqual(verdict["status"], "true")
        self.assertFalse(verdict["business_data_ownership"])
        self.assertIsNone(online.extract_manifest(report))
        self.assertEqual(online.extract_preparation_receipt(report), report["preparation_receipt"])

    def test_forged_pass_does_not_override_formal_initial_check(self):
        report = self.files()
        path = Path(report["final_state_path"])
        value = json.loads(path.read_text()); value["initial"]["status"] = "false"; path.write_text(json.dumps(value))
        with self.assertRaisesRegex(online.LifecycleError, "formal initial"):
            self.verify(report)

    def test_wrong_device_task_or_goal_is_rejected(self):
        for field, value in (("device", "another"), ("task_id", 2055), ("goal", "Another goal")):
            report = self.files()
            path = Path(report["preparation_receipt"])
            receipt = json.loads(path.read_text()); receipt[field] = value; path.write_text(json.dumps(receipt))
            with self.subTest(field=field), self.assertRaises(online.LifecycleError):
                self.verify(report)

    def test_evidence_paths_cannot_escape_stage(self):
        report = self.files()
        with tempfile.TemporaryDirectory() as other:
            path = Path(other) / "copy.json"; path.write_text(Path(report["final_state_path"]).read_text())
            report["final_state_path"] = str(path)
            with self.assertRaisesRegex(online.LifecycleError, "escapes"):
                self.verify(report)

    def test_entry_is_a_separate_checkpoint_and_requires_both_checks(self):
        self.suite["scenario"] = {"task_id": 2054, "entry_check": "entry", "replay_initial_check": "checkpoint"}
        report = self.files("entry", "checkpoint")
        self.assertEqual(self.verify(report, "entry")["status"], "true")
        with self.assertRaises(online.LifecycleError):
            self.verify(report, "baseline")
        path = Path(report["final_state_path"])
        value = json.loads(path.read_text()); value["entry"]["status"] = "false"; path.write_text(json.dumps(value))
        with self.assertRaises(online.LifecycleError):
            self.verify(report, "entry")

    def test_failed_receipt_is_never_bound(self):
        report = self.files()
        report["passed"] = False
        self.assertIsNone(online.extract_preparation_receipt(report))
        self.assertIsNone(online.extract_preparation_receipt(None))

    def test_failed_helper_reports_original_error_before_missing_receipt(self):
        report = {"passed": False, "task_id": 2054,
                  "error": {"type": "DeviceError", "message": "guest session unavailable; api_key=offline-fixture-secret"}}
        path = self.directory / "original-result.json"
        with self.assertRaises(online.LifecycleError) as caught:
            online.verify_stage(path, report, 1, task=self.task, suite=self.suite)
        message = str(caught.exception)
        self.assertIn("task_id=2054", message)
        self.assertIn("error.type=DeviceError", message)
        self.assertIn(str(path.resolve()), message)
        self.assertIn("guest session unavailable", message)
        self.assertNotIn("offline-fixture-secret", message)
        self.assertLessEqual(len(message), 2000)
        self.assertNotIn("receipt does not match", message)

    def test_error_is_rejected_even_with_a_valid_looking_success_receipt(self):
        report = self.files()
        report["error"] = {"type": "DeviceError", "message": "late session error"}
        with self.assertRaisesRegex(online.LifecycleError, "error.type=DeviceError"):
            self.verify(report)
        report.pop("error")
        with self.assertRaisesRegex(online.LifecycleError, "exit_code=1"):
            online.verify_stage(self.directory / "result.json", report, 1, task=self.task, suite=self.suite)

    def test_absent_or_malformed_failure_type_keeps_diagnostic_bounded(self):
        for report in (None, {"passed": False, "error": {"type": "DeviceError\\nprivate detail"}}):
            with self.subTest(report=report), self.assertRaises(online.LifecycleError) as caught:
                online.verify_stage(self.directory / "result.json", report, 1,
                                    task=self.task, suite=self.suite)
            self.assertIn("task_id=2054", str(caught.exception))
            self.assertNotIn("private detail", str(caught.exception))

    def test_engineering_reference_lookup_uses_online_helper(self):
        for task_id in sorted(online.TASK_IDS):
            for mode in ("no_takeover", "takeover"):
                path = online.helper_path(task_id).parent / "reference" / f"{task_id}-{mode}.json"
                plan = json.loads(path.read_text())
                trial = {"task_id": task_id, "mode": mode, "scenario_id": plan.get("scenario_id")}
                resolved = acceptance.reference_path({"recipe": {"adapter": "online_v1"}}, trial)
                self.assertEqual(resolved, path.resolve())


class OnlineSnapshotPlanningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def plan(self, *values):
        return batch.build_plan(batch.parser().parse_args(["--task-id-space", "legacy"] + ["--device", "emulator-5998",
            "--output-dir", str(self.directory / "unused-output"), *values]))

    def test_online_selection_requires_environment_and_old_v4_rejects_it(self):
        with self.assertRaisesRegex(batch.BatchError, "--environment-baseline"):
            self.plan("--tasks", "2054", "--modes", "no_takeover")
        manifest = baseline_file(self.directory, profile="catalog_v4")
        for values in (("--tasks", "2054", "2055", "2056", "2057"), ("--all",)):
            with self.subTest(values=values), self.assertRaisesRegex(batch.BatchError, "outside.*baseline"):
                self.plan(*values, "--environment-baseline", str(manifest))

    def test_online_profile_binds_fresh_receipts_and_never_appends_cleanup(self):
        manifest = baseline_file(self.directory, profile="online_v1")
        plan, _ = self.plan("--tasks", "2054", "2055", "2056", "2057",
            "--modes", "no_takeover", "takeover", "replay", "--environment-baseline", str(manifest))
        self.assertEqual(len(plan["trials"]), 12)
        self.assertEqual(set(plan["task_ids"]), {2054, 2055, 2056, 2057})
        self.assertEqual(plan["environment"]["baseline"]["profile"], "online_v1")
        for trial in plan["trials"]:
            self.assertEqual(set(trial["stages"]), {"environment_restore_before", "prepare", "run"})
            argv = trial["stages"]["prepare"]["argv"]
            self.assertNotIn("--initialize", argv)
            self.assertNotIn("--manifest", argv)
            self.assertNotIn("--reset-owned-files", argv)
            retained = trial["mode"] == "replay" and trial["task_id"] in {2054, 2055}
            self.assertEqual(trial["prepare_state"], "entry" if trial["mode"] == "replay" and not retained else "baseline")
            self.assertEqual(trial.get("replay_preparation"), "in_session" if retained else None)
            self.assertEqual("--prepare-replay-entry" in trial["stages"]["run"]["argv"], retained)
            self.assertEqual(trial["budgets"]["task"], 30)
        self.assertFalse((self.directory / "unused-output").exists())

    def test_new_online_profile_plans_all_eight_tasks_with_same_boundaries(self):
        manifest = baseline_file(self.directory, profile="online_v2")
        plan, _ = self.plan("--tasks", *map(str, range(2054, 2062)),
            "--modes", "no_takeover", "takeover", "replay", "--environment-baseline", str(manifest))
        self.assertEqual(len(plan["trials"]), 24)
        self.assertEqual(set(plan["task_ids"]), set(range(2054, 2062)))
        self.assertEqual(plan["environment"]["baseline"]["profile"], "online_v2")
        for trial in plan["trials"]:
            self.assertEqual(set(trial["stages"]), {"environment_restore_before", "prepare", "run"})
            retained = trial["mode"] == "replay" and trial["task_id"] in online.IN_SESSION_REPLAY_TASK_IDS
            self.assertEqual(trial.get("replay_preparation"), "in_session" if retained else None)
            self.assertEqual("--prepare-replay-entry" in trial["stages"]["run"]["argv"], retained)
            self.assertEqual(trial["budgets"]["task"], 30)
        self.assertFalse((self.directory / "unused-output").exists())


class OnlineAutoplayPreparationTests(unittest.TestCase):
    def setUp(self):
        from resumebench.evaluation.checks import Checker as FormalChecker
        from scripts.youtube.templates_config import rules
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.task = {"id": 2061, "app": online.PACKAGES["youtube"], "description": "Turn autoplay off",
                     "environment": {"app_version": "20.10.41"}, "preparation": {"initial_check": "initial"}}
        self.formal = FormalChecker({"version": 10, "checks": {online.AUTOPLAY_ENABLED_CHECK: rules()["autoplay_on"]}})
        formal = self.formal
        class AuditedChecker(Checker):
            def check(self, name, state):
                if name == online.AUTOPLAY_ENABLED_CHECK:
                    return formal.check(name, state)
                return super().check(name, state)
        self.suite = {"scenario": None, "checks": AuditedChecker()}

    def files(self, state="baseline", enabled=True):
        from scripts.youtube.templates_config import SETTINGS_ACTIVITY
        from tests.paths import PROJECT_ROOT
        final = "initial" if state == "baseline" else "entry"
        captured = {"serial": "device-test", "initial": {"status": "false"}, final: {"status": "true"}}
        capture = self.directory / "final_state.json"
        capture.write_text(json.dumps(captured))
        receipt = self.directory / "receipt.json"
        receipt.write_text(json.dumps({"version": 1, "scope": online.RECEIPT_SCOPE, "task_id": 2061,
            "device": "device-test", "package": self.task["app"], "app_version": "20.10.41",
            "requested_state": state, "goal": self.task["description"], "evidence": str(capture),
            "final_check": final, "baseline_restoration_required": True}))
        fixture = PROJECT_ROOT / "tests/fixtures/youtube_templates" / ("autoplay-on.xml" if enabled else "autoplay-off.xml")
        evidence = self.directory / "autoplay-state.json"
        evidence.write_text(json.dumps({"xml": fixture.read_text(), "activity": [SETTINGS_ACTIVITY],
                                       "serial": "device-test", "width": 1080, "height": 2400}))
        self.suite["scenario"] = {"task_id": 2061, "entry_check": "entry"} if state == "entry" else None
        return {"passed": True, "scope": "external_youtube_preparation", "task_id": 2061,
                "requested_state": state, "device": "device-test", "final_state_path": str(capture),
                "preparation_receipt": str(receipt), "final_check": final, "model_calls": 0,
                "session_cleanup": {"status": "ok"}, "autoplay_enabled_evidence": str(evidence),
                "autoplay_enabled_check": online.AUTOPLAY_ENABLED_CHECK,
                "autoplay_enabled_verdict": {"status": "true"}}

    def verify(self, report, state="baseline"):
        return online.verify_stage(self.directory / "result.json", report, 0,
                                   task=self.task, suite=self.suite, state=state)

    def test_both_initial_and_replay_checkpoint_recompute_retained_on_capture(self):
        for state in ("baseline", "entry"):
            with self.subTest(state=state):
                report = self.files(state)
                report["autoplay_enabled_verdict"] = {"status": "false"}
                result = self.verify(report, state)
                self.assertEqual(result["autoplay_enabled"]["check"], online.AUTOPLAY_ENABLED_CHECK)
                self.assertEqual(result["autoplay_enabled"]["result"]["status"], "true")
                self.assertEqual(result["autoplay_enabled"]["capture"], report["autoplay_enabled_evidence"])

    def test_reported_success_cannot_override_off_switch(self):
        for state in ("baseline", "entry"):
            with self.subTest(state=state), self.assertRaisesRegex(online.LifecycleError, "independently establish"):
                self.verify(self.files(state, enabled=False), state)

    def test_missing_evidence_or_arbitrary_check_is_rejected(self):
        for field, value in (("autoplay_enabled_evidence", None), ("autoplay_enabled_evidence", ""),
                             ("autoplay_enabled_check", None), ("autoplay_enabled_check", "initial"),
                             ("autoplay_enabled_check", {"status": "true"})):
            report = self.files()
            report[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(online.LifecycleError):
                self.verify(report)

    def test_capture_must_belong_to_the_same_device_and_a_readable_ui(self):
        for change in ({"serial": "another-device"}, {"xml": "<broken>"}, {"activity": ["other/.Activity"]}):
            report = self.files()
            path = Path(report["autoplay_enabled_evidence"])
            value = json.loads(path.read_text())
            value.update(change)
            path.write_text(json.dumps(value))
            with self.subTest(change=change), self.assertRaises(online.LifecycleError):
                self.verify(report)

    def test_evidence_cannot_escape_the_current_stage(self):
        report = self.files()
        with tempfile.TemporaryDirectory() as other:
            external = Path(other) / "autoplay-state.json"
            external.write_bytes(Path(report["autoplay_enabled_evidence"]).read_bytes())
            report["autoplay_enabled_evidence"] = str(external)
            with self.assertRaisesRegex(online.LifecycleError, "escapes"):
                self.verify(report)


class OnlineAutoplayOffPreparationTests(unittest.TestCase):
    """A completed Home preparation cannot substitute an ON witness for OFF."""

    def setUp(self):
        from resumebench.evaluation.checks import Checker as FormalChecker
        from scripts.youtube.templates_config import rules
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.task = {"id": 2069, "app": online.PACKAGES["youtube"], "description": "Turn autoplay on",
                     "environment": {"app_version": "20.10.41"}, "preparation": {"initial_check": "initial"}}
        self.expected_check = "youtube_2069_autoplay_off"
        formal = FormalChecker({"version": 10, "checks": {self.expected_check: rules()["autoplay_off"]}})
        expected = self.expected_check
        class AuditedChecker(Checker):
            def check(self, name, state):
                return formal.check(name, state) if name == expected else super().check(name, state)
        self.suite = {"scenario": None, "checks": AuditedChecker()}

    def files(self, state="baseline", enabled=False):
        from scripts.youtube.templates_config import SETTINGS_ACTIVITY
        from tests.paths import PROJECT_ROOT
        final = "initial" if state == "baseline" else "entry"
        capture = self.directory / "final-state.json"
        capture.write_text(json.dumps({"serial": "device-test", "initial": {"status": "false"},
                                       final: {"status": "true"}}))
        receipt = self.directory / "receipt.json"
        receipt.write_text(json.dumps({"version": 1, "scope": online.RECEIPT_SCOPE, "task_id": 2069,
            "device": "device-test", "package": self.task["app"], "app_version": "20.10.41",
            "requested_state": state, "goal": self.task["description"], "evidence": str(capture),
            "final_check": final, "baseline_restoration_required": True}))
        fixture = PROJECT_ROOT / "tests/fixtures/youtube_templates" / ("autoplay-on.xml" if enabled else "autoplay-off.xml")
        witness = self.directory / "autoplay-state.json"
        witness.write_text(json.dumps({"xml": fixture.read_text(), "activity": [SETTINGS_ACTIVITY],
                                       "serial": "device-test", "width": 1080, "height": 2400}))
        self.suite["scenario"] = {"task_id": 2069, "entry_check": "entry"} if state == "entry" else None
        return {"passed": True, "scope": "external_youtube_preparation", "task_id": 2069,
                "requested_state": state, "device": "device-test", "final_state_path": str(capture),
                "preparation_receipt": str(receipt), "final_check": final, "model_calls": 0,
                "session_cleanup": {"status": "ok"}, "autoplay_initial_evidence": str(witness),
                "autoplay_initial_check": self.expected_check, "autoplay_initial_enabled": False,
                "autoplay_initial_verdict": {"status": "true"}}

    def verify(self, report, state="baseline"):
        return online.verify_stage(self.directory / "result.json", report, 0,
                                   task=self.task, suite=self.suite, state=state)

    def test_initial_and_replay_recompute_off_even_when_helper_claims_failure(self):
        for state in ("baseline", "entry"):
            with self.subTest(state=state):
                report = self.files(state)
                report["autoplay_initial_verdict"] = {"status": "false"}
                result = self.verify(report, state)
                self.assertIs(result["autoplay_initial"]["enabled"], False)
                self.assertEqual(result["autoplay_initial"]["result"]["status"], "true")

    def test_helper_success_and_home_cannot_hide_initial_goal_already_on(self):
        for state in ("baseline", "entry"):
            with self.subTest(state=state), self.assertRaisesRegex(online.LifecycleError, "independently establish"):
                self.verify(self.files(state, enabled=True), state)

    def test_wrong_polarity_legacy_check_missing_or_other_device_evidence_rejected(self):
        for field, value in (("autoplay_initial_enabled", True), ("autoplay_initial_enabled", 0),
                             ("autoplay_initial_check", online.AUTOPLAY_ENABLED_CHECK),
                             ("autoplay_initial_evidence", None)):
            report = self.files(); report[field] = value
            with self.subTest(field=field, value=value), self.assertRaises(online.LifecycleError):
                self.verify(report)
        report = self.files()
        path = Path(report["autoplay_initial_evidence"])
        state = json.loads(path.read_text()); state["serial"] = "another-device"
        path.write_text(json.dumps(state))
        with self.assertRaisesRegex(online.LifecycleError, "another device"):
            self.verify(report)


if __name__ == "__main__":
    unittest.main()
