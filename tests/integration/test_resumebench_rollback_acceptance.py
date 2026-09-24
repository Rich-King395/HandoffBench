"""Offline rollback acceptance receipts, identities, isolation and stop policy."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

ROOT = PROJECT_ROOT
MODULE_PATH = ROOT / "tests/support/rollback_acceptance.py"
_spec = importlib.util.spec_from_file_location("rollback_acceptance_under_test", MODULE_PATH)
acceptance = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(acceptance)


def write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def raw_plan(task_id=2013, phase="replays"):
    result = {"task_id": task_id, "scenario": acceptance.TASKS[task_id]["scenario"],
              "phase": phase, "agent": "qwen", "run_label": f"synthetic-{task_id}-{phase}"}
    if task_id in {2013, 2014}:
        result["manifest"] = f"tests/fixtures/recorded_inputs/markor_files/file-fixtures/{task_id}/seed/file_fixture_manifest.json"
    return result


def suite_for(task_id):
    rules = yaml.safe_load((ROOT / "resumebench/configs/checks.yaml").read_text())["checks"]
    name = {2013: "markor_2013_home", 2014: "filemanager_2014_home",
            2004: "contacts_2004_home", 2006: "calendar_2006_home"}[task_id]
    return {"tasks": [{"id": task_id, "preparation": {"initial_check": name}}],
            "checks": SimpleNamespace(config={"checks": {name: deepcopy(rules[name])}}),
            "scenario": {"task_id": task_id}, "config_paths": []}


def files_snapshot(task_id, *, checkpoint=False):
    from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
    manifest = json.loads((ROOT / raw_plan(task_id)["manifest"]).read_text())
    spec = manifest["spec"]
    files = deepcopy(spec["initial_files"])
    if checkpoint and task_id == 2014:
        files["Archive/flight.txt"] = files.pop("Inbox/flight.txt")
    return {"source": "android_files", "scope": SCOPE, "status": "ok", "root": spec["root"],
            "consistency": CONSISTENCY, "model_calls": 0, "directories": spec["directories"],
            "files": {p: {"text": text, "bytes": len(text.encode()), "sha256": hashlib.sha256(text.encode()).hexdigest()}
                      for p, text in files.items()}}


def provider_snapshot(task_id):
    relative = ("tests/fixtures/calendar_2006/normal_initial_provider.json" if task_id == 2006
                else "tests/fixtures/contacts_2004/provider_initial.json")
    return json.loads((ROOT / relative).read_text())


class PlanCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        # The harness checks executable paths while every process is mocked.
        # Keep that validation without requiring a local Android installation.
        for name in ("PYTHON", "ADB"):
            executable = self.home / name.lower()
            executable.write_text("offline test stand-in; never executed\n")
            replacement = patch.object(acceptance, name, executable)
            replacement.start()
            self.addCleanup(replacement.stop)

    def plan(self, task_id=2013, phase="replays", change=None):
        data = raw_plan(task_id, phase)
        if change:
            change(data)
        return acceptance.load_plan(write(self.home / "plan.json", data), output_dir=self.home / "new-evidence")


class PlanTests(PlanCase):
    def test_all_tasks_have_three_correct_checkpoints_and_baseline_restores(self):
        for task_id in acceptance.TASKS:
            plan = self.plan(task_id)
            commands = acceptance.commands(plan)
            self.assertEqual(len(commands), 3)
            for trial in commands:
                self.assertEqual(trial["mode"], "replay")
                self.assertIn("--replay-takeover", trial["run"])
                self.assertNotIn("--agent", trial["run"])
                self.assertEqual(trial["prepare_state"], "rollback_entry")
                self.assertEqual(trial["restore"][trial["restore"].index("--state") + 1], "baseline")
                if task_id in {2013, 2014}:
                    self.assertIn("_rollback.py", trial["prepare"][1])
                    self.assertNotIn("--state", trial["prepare"])
                    self.assertIn("--fixture-manifest", trial["prepare"])
                    self.assertNotIn("_rollback.py", trial["restore"][1])
                else:
                    self.assertEqual(trial["prepare"][trial["prepare"].index("--state") + 1], "rollback_entry")
                    self.assertNotIn("--fixture-manifest", trial["prepare"])
                    flags = (["--seed-test-event", "--remove-test-event", "--discard-test-editor"] if task_id == 2006
                             else ["--seed-test-contact", "--reset-test-contact"])
                    for flag in flags:
                        self.assertIn(flag, trial["prepare"])
                        self.assertIn(flag, trial["restore"])
                    self.assertNotIn("--seed-local-calendar", trial["prepare"])

    def test_agent_pair_is_exactly_two_baseline_started_shared_twenty_attempts(self):
        for task_id in acceptance.TASKS:
            trials = acceptance.commands(self.plan(task_id, "agent_pair"))
            self.assertEqual([t["mode"] for t in trials], ["no_takeover", "takeover"])
            for trial in trials:
                self.assertEqual(trial["prepare_state"], "baseline")
                self.assertIn("--max-decisions", trial["run"])
                self.assertEqual(trial["run"][trial["run"].index("--max-decisions") + 1], "20")
                self.assertNotIn("--replay-takeover", trial["run"])
                self.assertNotIn("--prefix-max-decisions", trial["run"])
                self.assertNotIn("--resume-max-decisions", trial["run"])
            self.assertNotIn("--scenario", trials[0]["run"])
            self.assertIn("--scenario", trials[1]["run"])

    def test_rejects_changed_helpers_modes_manifest_task_and_unsafe_paths(self):
        changes = [lambda p: p.update(helper="other.py"), lambda p: p.update(modes=["takeover"]),
                   lambda p: p.update(task_id=2012), lambda p: p.update(task_id=True),
                   lambda p: p.update(scenario="wrong"), lambda p: p.update(phase="retry"),
                   lambda p: p.update(run_label="../other"), lambda p: p.update(timeout_seconds=True),
                   lambda p: p.update(appium_url="http://user:secret@localhost:4723"),
                   lambda p: p.update(manifest="/tmp/replacement.json"), lambda p: p.pop("manifest")]
        for change in changes:
            with self.assertRaises(acceptance.AcceptanceError):
                self.plan(change=change)
        with self.assertRaises(acceptance.AcceptanceError):
            self.plan(2004, change=lambda p: p.update(manifest=raw_plan()["manifest"]))

    def test_dry_plan_has_no_output_side_effect_and_refuses_existing_directory(self):
        plan = self.plan()
        self.assertFalse(Path(plan["directory"]).exists())
        Path(plan["directory"]).mkdir()
        with self.assertRaises(acceptance.AcceptanceError):
            self.plan()


class PrivateDataTests(PlanCase):
    def test_replay_requires_original_calendar_values_on_same_event_identity(self):
        plan, suite, before = self.plan(2006), suite_for(2006), provider_snapshot(2006)
        self.assertEqual(acceptance.verify_data(plan, suite, before, before=before)["status"], "true")
        changed = deepcopy(before)
        changed["events"][0]["_id"] += 100
        self.assertEqual(acceptance.verify_data(plan, suite, changed, before=before)["status"], "false")
        changed = deepcopy(before)
        changed["events"][0]["dtstart"] += 3600000
        self.assertEqual(acceptance.verify_data(plan, suite, changed, before=before)["status"], "false")

    def test_replay_requires_old_contact_fields_on_same_contact_raw_ids(self):
        plan, suite, before = self.plan(2004), suite_for(2004), provider_snapshot(2004)
        self.assertEqual(acceptance.verify_data(plan, suite, before, before=before)["status"], "true")
        changed = deepcopy(before)
        for row in changed["contacts"]:
            row["_id"] += 100
        for row in changed["raw_contacts"]:
            row["_id"] += 100
            row["contact_id"] += 100
        for row in changed["data"]:
            row["contact_id"] += 100
            row["raw_contact_id"] += 100
        self.assertEqual(acceptance.verify_data(plan, suite, changed, before=before)["status"], "false")
        changed = deepcopy(before)
        phone = next(row for row in changed["data"] if row["mimetype"].endswith("phone_v2"))
        phone["data1"] = "2025550158"
        self.assertEqual(acceptance.verify_data(plan, suite, changed, before=before)["status"], "false")

    def test_filemanager_checkpoint_and_actual_rollback_are_distinct(self):
        plan, suite = self.plan(2014), suite_for(2014)
        original, moved = files_snapshot(2014), files_snapshot(2014, checkpoint=True)
        self.assertEqual(acceptance.verify_data(plan, suite, moved, checkpoint=True)["status"], "true")
        self.assertEqual(acceptance.verify_data(plan, suite, original, checkpoint=True)["status"], "false")
        self.assertEqual(acceptance.verify_data(plan, suite, original, before=moved)["status"], "true")
        self.assertEqual(acceptance.verify_data(plan, suite, moved, before=moved)["status"], "false")

    def test_markor_saved_original_and_protected_note_are_both_required(self):
        plan, suite, original = self.plan(), suite_for(2013), files_snapshot(2013)
        self.assertEqual(acceptance.verify_data(plan, suite, original)["status"], "true")
        changed = deepcopy(original)
        text = "Passport, charger. Tickets."
        changed["files"]["packing.txt"] = {"text": text, "bytes": len(text), "sha256": hashlib.sha256(text.encode()).hexdigest()}
        self.assertEqual(acceptance.verify_data(plan, suite, changed, before=original)["status"], "false")
        changed = deepcopy(original)
        changed["files"].pop("weekend.txt")
        self.assertEqual(acceptance.verify_data(plan, suite, changed, before=original)["status"], "false")
        self.assertEqual(acceptance.verify_data(plan, suite, {"status": "error"})["status"], "error")


class RunReceiptTests(PlanCase):
    def receipt(self, mode="takeover", *, status="VALID", success=True):
        from resumebench.devices.android import validate_action
        plan = self.plan(2013, "agent_pair")
        directory = self.home / "run-evidence"
        directory.mkdir(exist_ok=True)
        path = directory / "result.json"
        budgets = {"task": 20, "prefix": 20 if mode == "takeover" else None, "resume": 20 if mode == "takeover" else None}
        tap, done = {"action": "tap", "coords": [20, 30]}, {"action": "done", "coords": []}
        history = [validate_action(tap, 1080, 2400, allow_done=True), validate_action(done, 1080, 2400, allow_done=True)]
        phases = ["prefix", "resume" if status == "VALID" else "prefix"] if mode == "takeover" else ["task", "task"]
        counts = {"task": phases.count("task"), "prefix": phases.count("prefix"), "resume": phases.count("resume")}
        events, traces = [], []
        for number, action in enumerate([tap, done], 1):
            phase = phases[number - 1]
            screenshot = directory / "observations" / f"{number:06d}" / "screen.png"
            screenshot.parent.mkdir(parents=True, exist_ok=True)
            screenshot.write_bytes(b"synthetic image")
            events += [{"event": "observation", "actor": "agent", "phase": phase,
                        "data": {"directory": str(screenshot.parent.relative_to(directory))}},
                       {"event": "agent_decision", "actor": "agent", "phase": phase,
                        "data": {"decision_number": number, "decision": action}}]
            traces.append({"decision_number": number, "screenshot": str(screenshot), "decision": action,
                           "history": history[:number - 1]})
            if number == 1 and status == "VALID":
                events += [{"event": "takeover_start", "actor": "takeover", "phase": "takeover", "data": {}},
                           {"event": "takeover_end", "actor": "takeover", "phase": "takeover", "data": {"agent_calls": 0}}]
        config = {"task": {"id": 2013, "environment": {"width": 1080, "height": 2400}}, "mode": mode,
                  "budgets": budgets, "metadata": {"scope": "agent_evaluation", "agent": {"name": "qwen"}}}
        report = {"task_id": 2013, "mode": mode, "scenario_id": plan["scenario"] if mode == "takeover" else None,
                  "run_id": directory.name, "run_dir": str(directory), "session_cleanup": {"status": "ok"},
                  "budget_policy": "shared_total_v1", "budgets": budgets,
                  "counts": {"decisions": counts, "agent_gui_actions": 1}, "takeover_status": status,
                  "termination_reason": "agent_done", "evaluation_status": "ok", "task_check": {"status": "true" if success else "false"},
                  "task_success": success, "agent_done": True, "agent_history": history,
                  "recovery_success": success if status == "VALID" else None,
                  "resume_check": {"status": "true" if success else "false"}}
        write(directory / "config.json", config)
        write(path, report)
        self.write_lines(directory / "events.jsonl", events)
        self.write_lines(directory / "agent_trace.jsonl", traces)
        code = 0 if success and (mode == "no_takeover" or status == "VALID") else 1
        return path, report, code, plan, mode

    @staticmethod
    def write_lines(path, data):
        Path(path).write_text("".join(json.dumps(v) + "\n" for v in data))

    def test_negative_model_and_not_triggered_are_valid_recorded_outcomes(self):
        for mode, status, success in [("no_takeover", "NOT_APPLICABLE", False), ("takeover", "VALID", False),
                                      ("takeover", "NOT_TRIGGERED", True)]:
            result = acceptance.verify_run(*self.receipt(mode, status=status, success=success))
            self.assertFalse(result["outcome_passed"])
            self.assertEqual(result["isolation"]["status"], "passed")

    def test_unknown_score_invalid_flow_budget_overflow_and_wrong_exit_stop(self):
        mutations = [lambda r: r.update(evaluation_status="error"), lambda r: r.update(task_success=None),
                     lambda r: r.update(takeover_status="TAKEOVER_INVALID"),
                     lambda r: r["counts"]["decisions"].update(resume=20)]
        for mutate in mutations:
            args = self.receipt()
            mutate(args[1])
            with self.assertRaises(acceptance.AcceptanceError):
                acceptance.verify_run(*args)
        args = list(self.receipt())
        args[2] = 1
        with self.assertRaises(acceptance.AcceptanceError):
            acceptance.verify_run(*args)

    def test_private_or_forged_history_and_takeover_agent_activity_stop(self):
        path, report, code, plan, mode = self.receipt()
        trace_path = path.parent / "agent_trace.jsonl"
        trace = [json.loads(v) for v in trace_path.read_text().splitlines()]
        trace[1]["history"].append({"op": "click", "target": "private_undo"})
        self.write_lines(trace_path, trace)
        with self.assertRaises(acceptance.AcceptanceError):
            acceptance.verify_run(path, report, code, plan, mode)
        path, report, code, plan, mode = self.receipt()
        events_path = path.parent / "events.jsonl"
        events = [json.loads(v) for v in events_path.read_text().splitlines()]
        events.insert(3, {"actor": "agent", "event": "observation", "phase": "takeover", "data": {}})
        self.write_lines(events_path, events)
        with self.assertRaises(acceptance.AcceptanceError):
            acceptance.verify_run(path, report, code, plan, mode)

    def test_reused_resume_screenshot_and_missing_new_observation_stop(self):
        path, report, code, plan, mode = self.receipt()
        trace_path = path.parent / "agent_trace.jsonl"
        trace = [json.loads(v) for v in trace_path.read_text().splitlines()]
        trace[1]["screenshot"] = trace[0]["screenshot"]
        self.write_lines(trace_path, trace)
        with self.assertRaises(acceptance.AcceptanceError):
            acceptance.verify_run(path, report, code, plan, mode)


class ExecutionStopPolicyTests(PlanCase):
    def execution(self, *, phase="agent_pair", run_failure=False, restore_failure=False, bad_rollback=False):
        plan = self.plan(2014 if bad_rollback else 2013, phase)
        task_id = plan["task_id"]
        stages = []

        def stage(argv, folder, timeout):
            kind = Path(folder).name
            stages.append(kind)
            if kind == "run":
                return 1, Path(folder) / "output/run/result.json", {"synthetic_outcome": "negative"}
            state = "rollback_entry" if kind == "prepare" and phase == "replays" else "baseline"
            checkpoint = state == "rollback_entry"
            return (1 if kind == "restore" and restore_failure else 0), Path(folder) / "result.json", {
                "passed": not (kind == "restore" and restore_failure), "task_id": task_id,
                "scope": "checkpoint_preparation_not_agent_evaluation" if checkpoint else "fixture_preparation_not_agent_evaluation",
                "requested_state": state, "model_calls": 0, "session_cleanup": {"status": "ok"},
                "task_initial_state": False, "scenario_id": plan["scenario"], "checkpoint_check": {"status": "true"}}

        def capture(plan, path):
            data = files_snapshot(task_id, checkpoint=task_id == 2014 and Path(path).name in {"before.json", "after.json"})
            write(path, data)
            return {"path": str(path), "status": "ok"}

        def verify(*args):
            if run_failure:
                raise acceptance.AcceptanceError("Synthetic unavailable score")
            return {"outcome_passed": False, "takeover_status": "NOT_TRIGGERED"} if phase == "agent_pair" else {"scope": "takeover_replay_only"}

        with patch("resumebench.core.config.load_suite", return_value=suite_for(task_id)), patch.object(
                acceptance, "_source_hashes", return_value=[]), patch.object(acceptance, "run_stage", side_effect=stage), patch.object(
                acceptance, "take_snapshot", side_effect=capture), patch.object(acceptance, "verify_run", side_effect=verify), patch("builtins.print"):
            code, summary = acceptance.run_plan(plan)
        return stages, code, summary

    def test_negative_model_scores_continue_without_replacement_attempts(self):
        stages, code, summary = self.execution()
        self.assertEqual(stages, ["prepare", "run", "restore"] * 2)
        self.assertEqual(code, 1)
        self.assertEqual(summary["status"], "COMPLETE")
        self.assertEqual(summary["planned_agent_attempts"], 2)
        self.assertFalse(summary["all_agent_outcomes_passed"])

    def test_unknown_score_stops_before_restore_and_second_trial(self):
        stages, code, summary = self.execution(run_failure=True)
        self.assertEqual(stages, ["prepare", "run"])
        self.assertEqual(code, 2)
        self.assertEqual(summary["status"], "STOPPED")
        self.assertFalse(summary["automatic_cleanup_after_failure"])
        self.assertIn("after_evidence", summary["trials"][0])

    def test_failed_restore_stops_before_second_trial(self):
        stages, code, summary = self.execution(restore_failure=True)
        self.assertEqual(stages, ["prepare", "run", "restore"])
        self.assertEqual(code, 2)
        self.assertEqual(len(summary["trials"]), 1)

    def test_ineffective_replay_cannot_be_made_successful_by_baseline_restore(self):
        stages, code, summary = self.execution(phase="replays", bad_rollback=True)
        self.assertEqual(stages, ["prepare", "run"])
        self.assertEqual(code, 2)
        self.assertEqual(summary["trials"][0]["persisted_rollback"]["status"], "false")

    def test_valid_replays_execute_exactly_three_restore_cycles(self):
        stages, code, summary = self.execution(phase="replays")
        self.assertEqual(stages, ["prepare", "run", "restore"] * 3)
        self.assertEqual(code, 0)
        self.assertIsNone(summary["all_agent_outcomes_passed"])


class StageReceiptTests(PlanCase):
    def test_timeout_keeps_command_logs_and_result_location_receipt(self):
        stage = self.home / "stage"

        def timeout(argv, path, seconds):
            path.mkdir()
            write(path / "command.json", {"error": {"type": "TimeoutError"}})
            (path / "stdout.log").write_text("partial output")
            (path / "stderr.log").write_text("timeout")
            raise TimeoutError("synthetic timeout")

        with patch.object(acceptance, "run_command", side_effect=timeout), self.assertRaises(TimeoutError):
            acceptance.run_stage(["fake"], stage, 1)
        receipt = json.loads((stage / "result_location.json").read_text())
        self.assertIsNone(receipt["result_path"])
        self.assertTrue(Path(receipt["command_path"]).exists())
        self.assertTrue(Path(receipt["stdout_path"]).exists())
        self.assertTrue(Path(receipt["stderr_path"]).exists())

    def test_preparation_scopes_are_exact_not_an_arbitrary_allowed_union(self):
        plan = self.plan()
        report = {"passed": True, "task_id": 2013, "scope": "fixture_preparation_not_agent_evaluation",
                  "requested_state": "rollback_entry", "model_calls": 0, "session_cleanup": {"status": "ok"},
                  "task_initial_state": False, "scenario_id": plan["scenario"], "checkpoint_check": {"status": "true"}}
        with self.assertRaises(acceptance.AcceptanceError):
            acceptance.verify_prepare(self.home / "result.json", report, 0, plan, "rollback_entry")
        report["scope"] = "checkpoint_preparation_not_agent_evaluation"
        acceptance.verify_prepare(self.home / "result.json", report, 0, plan, "rollback_entry")
        with self.assertRaises(acceptance.AcceptanceError):
            acceptance.verify_prepare(self.home / "result.json", report, 0, plan, "baseline")


if __name__ == "__main__":
    unittest.main()
