"""Offline routing, ownership and independent receipt checks for App batches."""
from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.batch import lifecycle_apps as lifecycle
from resumebench.core.config import load_suite
from scripts import run_resumebench_apps_fixture as wrapper
from tests.paths import PROJECT_ROOT


class EvidenceChecker:
    config = {"checks": {"initial": {}, "entry": {}, "checkpoint": {}}}

    def check(self, name, state):
        return deepcopy(state.get(name, {"status": "error"}))

    def required_evidence(self, names):
        return {"android_files"}


class AppBatchLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def stage(self, **options):
        return lifecycle.build_stage(2012, "prepare", state="baseline", initialize=True,
            output=self.directory / "stage", python="python-test", **options)

    def command(self, task, *, state="baseline", scenario=None, manifest="original.json", initialize=False):
        return lifecycle.helper_command(task, state=state, scenario_id=scenario, manifest=manifest,
            initialize=initialize, device="device-test", adb="adb-test", appium_url="http://localhost:7777",
            tasks_config=PROJECT_ROOT / "resumebench/configs/tasks.json", output=self.directory / "child",
            python="python-test")

    def test_stage_is_direct_receipt_and_preserves_custom_device_arguments(self):
        arguments = ["--device", "a serial", "--adb", "/some path/adb", "--appium-url", "http://localhost:7777"]
        stage = self.stage(device_args=arguments)
        self.assertEqual(stage["result_layout"], "direct")
        self.assertEqual(stage["argv"][-len(arguments) - 1:-1], arguments)
        self.assertEqual(stage["argv"][-1], "--initialize")
        self.assertIn("a serial", stage["argv"])

    def test_cleanup_and_manifest_reuse_never_authorize_seed(self):
        for task in lifecycle.TASK_IDS - lifecycle.SNAPSHOT_ONLY_TASK_IDS:
            stage = lifecycle.build_stage(task, "cleanup", state="clean", manifest="owned.json",
                                           output=self.directory, python="python-test")
            self.assertNotIn("--initialize", stage["argv"])
        for phase, options in (("prepare", {}), ("cleanup", {"initialize": True}),
                               ("prepare", {"manifest": "owned.json", "initialize": True})):
            with self.assertRaises(lifecycle.LifecycleError):
                lifecycle.build_stage(2012, phase, output=self.directory, python="python", **options)

    def test_snapshot_only_tasks_explicitly_refuse_local_cleanup(self):
        # VLC subtitle selection plus registered reading, translation, habit
        # and weather tasks require whole-environment restoration.
        # Read the declared App tasks independently of lifecycle's ID sets so
        # later parameter batches do not leave a stale numeric whitelist here.
        tasks = json.loads((PROJECT_ROOT / "resumebench/configs/tasks.json").read_text())["tasks"]
        snapshot_apps = {"org.readera", "com.google.android.apps.translate",
                         "org.isoron.uhabits", "org.breezyweather"}
        expected = frozenset({2030, *(t["id"] for t in tasks if t["app"] in snapshot_apps)})
        self.assertEqual(lifecycle.SNAPSHOT_ONLY_TASK_IDS, expected)
        for task in lifecycle.SNAPSHOT_ONLY_TASK_IDS:
            with self.subTest(task=task), self.assertRaisesRegex(lifecycle.LifecycleError, "--environment-baseline"):
                lifecycle.build_stage(task, "cleanup", state="clean", manifest="owned.json",
                                      output=self.directory, python="python-test")

    def test_all_apps_route_existing_ownership_to_original_preparers(self):
        for task in lifecycle.TASK_IDS:
            with self.subTest(task=task):
                argv, state = self.command(task)
                self.assertTrue(Path(argv[1]).is_file())
                self.assertEqual(state, "baseline")
                self.assertIn("original.json", argv)
                self.assertIn("--appium-url", argv)
                self.assertNotIn("--seed-owned-list", argv)
                self.assertNotIn("--seed-owned-bookmarks", argv)
                self.assertNotIn("--seed-owned-feed", argv)
                self.assertNotIn("--seed-owned-documents", argv)
                self.assertNotIn("--seed-owned-phrases", argv)
                self.assertNotIn("--seed-owned-habits", argv)
                self.assertNotIn("--seed-owned-settings", argv)
                if task in lifecycle.TASKS | lifecycle.WIKIPEDIA | lifecycle.CHROME | lifecycle.ANTENNAPOD | lifecycle.READERA | lifecycle.TRANSLATE | lifecycle.LOOP | lifecycle.BREEZY:
                    self.assertEqual(argv[argv.index("--manifest") + 1], "original.json")
                    self.assertNotIn("--reset-owned-files", argv)
                else:
                    self.assertIn("--reset-owned-files", argv)

    def test_checkpoint_routes_never_replace_ordinary_initial_state(self):
        for task, scenario, expected in ((2013, lifecycle.ROLLBACK[2013], "rollback_entry"),
                (2014, lifecycle.ROLLBACK[2014], "rollback_entry"),
                (2017, "tasks_2017_reopen_completed_item", "checkpoint"),
                (2022, "gallery_2022_undo_first_favorite", "entry"),
                (2024, "vlc_2024_remove_first_track", "entry"),
                (2029, "vlc_2029_restore_original_order", "entry"),
                (2033, "wikipedia_2033_revert_reading_theme", "entry")):
            with self.subTest(task=task):
                baseline, actual = self.command(task, scenario=scenario)
                self.assertEqual(actual, "baseline")
                self.assertNotIn("rollback", baseline[1])
                entry, actual = self.command(task, state="entry", scenario=scenario)
                self.assertEqual(actual, expected)
                if expected == "rollback_entry":
                    self.assertTrue(entry[1].endswith("_rollback.py"))
                    self.assertNotIn("--state", entry)

    def test_tasks_and_wikipedia_initialization_is_explicit_and_batch_local(self):
        for task in sorted(lifecycle.TASKS | lifecycle.WIKIPEDIA):
            argv, _ = self.command(task, manifest=None, initialize=True)
            self.assertIn("--seed-owned-list", argv)
            self.assertEqual(argv[argv.index("--manifest") + 1], str(self.directory / "ownership.json"))
            self.assertNotIn(".runtime/fixtures", " ".join(argv))

    def test_entry_requires_both_valid_stored_state_and_the_right_visible_guard(self):
        task = {"preparation": {"initial_check": "initial"}}
        suite = {"checks": EvidenceChecker(), "scenario": {"entry_check": "entry"}}
        state = {"initial": {"status": "false", "provider_status": "true"}, "entry": {"status": "true"}}
        self.assertTrue(lifecycle.audit_verdict(task, suite, state, entry=True)["passed"])
        for field, value in (("provider_status", "false"), ("provider_status", None), ("status", "error")):
            bad = deepcopy(state); bad["initial"][field] = value
            self.assertFalse(lifecycle.audit_verdict(task, suite, bad, entry=True)["passed"])
        state = {"initial": {"status": "true"}, "entry": {"status": "false"}}
        self.assertFalse(lifecycle.audit_verdict(task, suite, state, entry=True)["passed"])
        self.assertTrue(lifecycle.audit_verdict(task, suite, state)["passed"])

    def test_replay_checkpoint_does_not_fall_back_to_entry_on_invalid_private_progress(self):
        task = {"preparation": {"initial_check": "initial"}}
        suite = {"checks": EvidenceChecker(), "scenario": {"entry_check": "entry", "replay_initial_check": "checkpoint"}}
        state = {"checkpoint": {"status": "false", "provider_status": "true"}, "entry": {"status": "true"}}
        self.assertFalse(lifecycle.audit_verdict(task, suite, state, entry=True)["passed"])
        state["checkpoint"]["status"] = "true"
        self.assertTrue(lifecycle.audit_verdict(task, suite, state, entry=True)["passed"])

    def receipt(self):
        task = {"id": 2012, "preparation": {"initial_check": "initial"}}
        suite = {"checks": EvidenceChecker(), "scenario": None}
        child = {"task_id": 2012, "model_calls": 0, "passed": True, "requested_state": "baseline",
                 "scope": "fixture_preparation_not_agent_evaluation",
                 "fixture_manifest": str(self.directory / "ownership.json"), "session_cleanup": {"status": "ok"}}
        wrapper.write(self.directory / "child.json", child)
        wrapper.write(self.directory / "audit-state.json", {"initial": {"status": "true"}})
        wrapper.write(self.directory / "configuration.json", {"task": task, "checks": suite["checks"].config, "scenario": None})
        report = {"scope": lifecycle.SCOPE, "passed": True, "task_id": 2012, "phase": "cleanup",
                  "requested_state": "clean", "effective_state": "baseline", "model_calls": 0,
                  "scenario_id": None, "session_cleanup": {"status": "ok"}, "baseline_restored": True,
                  "configuration": str(self.directory / "configuration.json"),
                  "children": [{"result": str(self.directory / "child.json"), "state": "baseline", "returncode": 0}],
                  "audit_state": str(self.directory / "audit-state.json"), "fixture_manifest": child["fixture_manifest"]}
        return task, suite, report

    def verify(self, task, suite, report):
        return lifecycle.verify_stage(self.directory / "result.json", report, 0,
                                      task=task, suite=suite, state="clean", phase="cleanup")

    def test_receipt_rechecks_saved_evidence_not_passed_claim(self):
        task, suite, report = self.receipt()
        self.assertEqual(self.verify(task, suite, report)["status"], "true")
        wrapper.write(self.directory / "audit-state.json", {"initial": {"status": "false"}})
        with self.assertRaisesRegex(lifecycle.LifecycleError, "formal lifecycle"):
            self.verify(task, suite, report)

    def test_configuration_session_failure_and_escaped_evidence_are_rejected(self):
        for change in (lambda r: r.update(session_cleanup={"status": "error"}),
                       lambda r: r.update(fixture_manifest="other.json"),
                       lambda r: r.update(audit_state="/etc/passwd"),
                       lambda r: r.update(baseline_restored=False)):
            task, suite, report = self.receipt(); change(report)
            with self.assertRaises(lifecycle.LifecycleError):
                self.verify(task, suite, report)
        task, suite, report = self.receipt()
        wrapper.write(self.directory / "configuration.json", {})
        with self.assertRaisesRegex(lifecycle.LifecycleError, "configuration"):
            self.verify(task, suite, report)

    def test_original_child_failure_is_not_hidden_by_final_success_claim(self):
        task, suite, report = self.receipt()
        child = json.loads((self.directory / "child.json").read_text())
        child["session_cleanup"] = {"status": "error"}
        wrapper.write(self.directory / "child.json", child)
        with self.assertRaises(lifecycle.LifecycleError):
            self.verify(task, suite, report)

    def arguments(self, *extra):
        return wrapper.parser().parse_args(["--task-id", "2013", "--phase", "prepare",
            "--device", "test-device", "--adb", "test-adb", "--output-dir", str(self.directory / "stage"), *extra])

    def test_missing_original_manifest_stops_before_device_or_preparer(self):
        args = self.arguments("--manifest", str(self.directory / "missing.json"))
        with patch.object(wrapper, "run_child") as child, patch.object(wrapper, "audit") as audit:
            report = wrapper.run(args)
        self.assertFalse(report["passed"])
        child.assert_not_called(); audit.assert_not_called()
        self.assertTrue((args.output_dir / "result.json").is_file())

    def test_fresh_rollback_prepares_owned_baseline_before_gui_checkpoint(self):
        args = self.arguments("--initialize", "--state", "entry", "--scenario", lifecycle.ROLLBACK[2013])
        calls = []
        def child(args, report, **values):
            calls.append(values)
            report["children"].append({"state": values["state"]})
            return str(self.directory / "original.json")
        with patch.object(wrapper, "run_child", side_effect=child), patch.object(wrapper, "audit"):
            report = wrapper.run(args)
        self.assertTrue(report["passed"])
        self.assertEqual([c["state"] for c in calls], ["baseline", "entry"])
        self.assertTrue(calls[0]["initialize"])
        self.assertFalse(calls[1]["initialize"])
        self.assertEqual(calls[1]["manifest"], str(self.directory / "original.json"))

    def test_cleanup_resets_baseline_and_keeps_original_manifest(self):
        manifest = self.directory / "ownership.json"; wrapper.write(manifest, {})
        args = self.arguments("--manifest", str(manifest), "--phase", "cleanup", "--state", "clean")
        with patch.object(wrapper, "run_child", return_value=str(manifest)) as child, patch.object(wrapper, "audit"):
            report = wrapper.run(args)
        self.assertTrue(report["baseline_restored"])
        self.assertEqual(child.call_args.kwargs["state"], "baseline")
        self.assertFalse(child.call_args.kwargs["initialize"])
        self.assertEqual(report["fixture_manifest"], str(manifest))

    def test_task_scene_registration_covers_every_supported_entry(self):
        import yaml
        registry = yaml.safe_load((PROJECT_ROOT / "resumebench/configs/scenarios.yaml").read_text())
        for scene in registry["scenarios"]:
            task_id = registry["entries"][scene["entry_id"]]["task_id"]
            if task_id in lifecycle.TASK_IDS:
                argv, _ = self.command(task_id, state="entry", scenario=scene["id"])
                self.assertTrue(Path(argv[1]).is_file())


if __name__ == "__main__":
    unittest.main()
