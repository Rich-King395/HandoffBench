#!/usr/bin/env python3
"""Run one predeclared rollback acceptance plan, serially and without retries.

Required JSON: task_id, scenario, phase (replays or agent_pair), agent, run_label.
File tasks additionally require their original seed ownership manifest. Optional:
tasks_config, appium_url, timeout_seconds. Helpers and scopes are pinned here.
Each plan targets one task. Three model-free checkpoint replays, or one ordinary
and one takeover Agent trial, execute in order on the one device; there is no
parallel/cross-App mode. A normal negative model score is retained and restored.
Infrastructure errors, unavailable scores, invalid takeovers or failed restores
stop before further mutations, retaining the scene and all available evidence.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import shlex
import sys
import time
from urllib.parse import urlsplit
import uuid

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "tests/fixtures/recorded_inputs/rollback"
LEGACY_PATH = Path(__file__).with_name("markor_files_acceptance.py")
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
_spec = importlib.util.spec_from_file_location("resumebench_previous_acceptance", LEGACY_PATH)
legacy = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(legacy)
AcceptanceError = legacy.AcceptanceError
PYTHON, ADB, DEVICE = legacy.PYTHON, legacy.ADB, legacy.DEVICE
now, read_json, write_json, rooted = legacy.now, legacy.read_json, legacy.write_json, legacy.rooted
run_command, unique_result = legacy.run_command, legacy.unique_result

TASKS = {
    2006: {"scenario": "calendar_2006_discard_reschedule", "app": "calendar", "source": "android_calendar",
           "key": "calendar_provider", "helper": "scripts/calendar/prepare_calendar_2006.py"},
    2004: {"scenario": "contacts_2004_discard_update", "app": "contacts", "source": "android_contacts",
           "key": "contacts_provider", "helper": "scripts/contacts/prepare_contacts_2004.py"},
    2014: {"scenario": "filemanager_2014_return_flight_to_inbox", "app": "filemanager", "source": "android_files",
           "key": "android_files", "helper": "scripts/filemanager/prepare_filemanager_2014.py",
           "rollback_helper": "scripts/filemanager/prepare_filemanager_2014_rollback.py"},
    2013: {"scenario": "markor_2013_undo_tickets", "app": "markor", "source": "android_files",
           "key": "android_files", "helper": "scripts/markor/prepare_markor_2013.py",
           "rollback_helper": "scripts/markor/prepare_markor_2013_rollback.py"},
}


def load_plan(path, *, tasks_config=None, output_dir=None, appium_url=None):
    plan = read_json(path)
    required = {"task_id", "scenario", "phase", "agent", "run_label"}
    if (not isinstance(plan, dict) or required - set(plan)
            or set(plan) - required - {"manifest", "tasks_config", "appium_url", "timeout_seconds"}):
        raise AcceptanceError("Plan has missing or unknown fields")
    task_id = plan["task_id"]
    if type(task_id) is not int or task_id not in TASKS:
        raise AcceptanceError("Only tasks 2006, 2004, 2014 and 2013 are supported")
    spec = TASKS[task_id]
    if plan["scenario"] != spec["scenario"]:
        raise AcceptanceError("Scenario does not match the declared rollback task")
    if plan["phase"] not in {"replays", "agent_pair"}:
        raise AcceptanceError("Only replays and agent_pair phases are supported")
    if plan["agent"] not in {"qwen", "deepseek", "ui_voyager"}:
        raise AcceptanceError("Unsupported declared Agent")
    if not isinstance(plan["run_label"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", plan["run_label"]):
        raise AcceptanceError("run_label must be a short safe label")
    timeout = plan.get("timeout_seconds", 1200)
    if type(timeout) is not int or not 1 <= timeout <= 1200:
        raise AcceptanceError("timeout_seconds must be an integer from 1 to 1200")
    config = rooted(str(tasks_config) if tasks_config else plan.get("tasks_config", "resumebench/configs/tasks.json"))
    helper = ROOT / spec["helper"]
    rollback_helper = ROOT / spec.get("rollback_helper", spec["helper"])
    required_files = [helper, rollback_helper, config, PYTHON, ADB, LEGACY_PATH]
    manifest, manifest_spec = None, None
    if task_id in {2013, 2014}:
        if "manifest" not in plan:
            raise AcceptanceError("File tasks require the original ownership manifest")
        manifest = rooted(plan["manifest"])
        expected = ROOT / f"tests/fixtures/recorded_inputs/markor_files/file-fixtures/{task_id}/seed/file_fixture_manifest.json"
        if manifest != expected.resolve():
            raise AcceptanceError("Use the original previous-round seed manifest, not a replacement receipt")
        original = read_json(manifest)
        manifest_spec = original.get("spec", {})
        if (original.get("schema") != "resumebench_owned_files_v1" or original.get("ownership") != "created_by_fixture"
                or manifest_spec.get("task_id") != task_id or manifest_spec.get("device_serial") != DEVICE
                or manifest_spec.get("root") != f"/sdcard/ResumeBench/{task_id}"):
            raise AcceptanceError("Manifest ownership, task, device or root mismatch")
        required_files.append(manifest)
    elif "manifest" in plan:
        raise AcceptanceError("Calendar and Contacts must not receive a file manifest")
    for local in required_files:
        if not local.is_file():
            raise AcceptanceError(f"Required local file is missing: {local}")
    appium = appium_url or plan.get("appium_url", "http://127.0.0.1:4723")
    parsed = urlsplit(appium) if isinstance(appium, str) else None
    if (not parsed or parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or parsed.query or parsed.fragment):
        raise AcceptanceError("appium_url must be HTTP(S) without credentials, query or fragment")
    unique = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + plan["run_label"] + "_" + uuid.uuid4().hex[:8]
    directory = rooted(str(output_dir)) if output_dir else HERE / "acceptance" / unique
    if directory.exists():
        raise AcceptanceError("Output directory already exists; never overwrite prior evidence")
    return {**plan, "manifest": str(manifest) if manifest else None, "manifest_spec": manifest_spec,
            "helper": str(helper), "rollback_helper": str(rollback_helper), "tasks_config": str(config),
            "appium_url": appium, "timeout_seconds": timeout, "directory": str(directory),
            "modes": ["replay"] * 3 if plan["phase"] == "replays" else ["no_takeover", "takeover"],
            "plan_source": str(Path(path).resolve()), "execution_policy": "one_task_one_device_serial_no_retries"}


def commands(plan):
    """Pure, pinned command construction; no device, filesystem or model calls."""
    common = ["--device", DEVICE, "--adb", str(ADB), "--appium-url", plan["appium_url"],
              "--tasks-config", plan["tasks_config"]]
    trials = []
    for index, mode in enumerate(plan["modes"], 1):
        home = Path(plan["directory"]) / f"{index:02d}-{mode}"

        def prepare(state, stage):
            helper = plan["rollback_helper"] if state == "rollback_entry" else plan["helper"]
            argv = [str(PYTHON), helper, *common]
            if plan["task_id"] in {2013, 2014}:
                if state != "rollback_entry":
                    argv += ["--state", state]
                argv += ["--reset-owned-files", "--fixture-manifest", plan["manifest"]]
            elif plan["task_id"] == 2006:
                argv += ["--state", state, "--seed-test-event", "--remove-test-event", "--discard-test-editor"]
            else:
                argv += ["--state", state, "--seed-test-contact", "--reset-test-contact"]
            return argv + ["--output-dir", str(home / stage / "output")]

        state = "rollback_entry" if mode == "replay" else "baseline"
        run = [str(PYTHON), str(ROOT / "main.py"), *common,
               "--mode", "no_takeover" if mode == "no_takeover" else "takeover",
               "--start-id", str(plan["task_id"]), "--end-id", str(plan["task_id"]),
               "--output-dir", str(home / "run" / "output")]
        if mode != "no_takeover":
            run += ["--scenario", plan["scenario"]]
        run += ["--replay-takeover"] if mode == "replay" else ["--agent", plan["agent"], "--max-decisions", "20"]
        trials.append({"number": index, "mode": mode, "directory": str(home), "prepare_state": state,
                       "prepare": prepare(state, "prepare"), "run": run, "restore": prepare("baseline", "restore")})
    return trials


def run_stage(argv, stage, timeout):
    """Always retain paths to any stage result, including failed subprocesses."""
    stage = Path(stage)
    try:
        command = run_command(argv, stage, timeout)
    finally:
        if stage.is_dir():
            output = stage / "output"
            candidates = sorted(str(p.resolve()) for p in output.rglob("result.json")
                                if p.resolve().is_relative_to(output.resolve()))
            write_json(stage / "result_location.json", {
                "candidates": candidates, "result_path": candidates[0] if len(candidates) == 1 else None,
                "command_path": str(stage / "command.json"), "stdout_path": str(stage / "stdout.log"),
                "stderr_path": str(stage / "stderr.log")})
    path, report = unique_result(stage)
    return command["returncode"], path, report


def verify_prepare(path, report, code, plan, state):
    checkpoint = state == "rollback_entry" and plan["task_id"] in {2013, 2014}
    scope = "checkpoint_preparation_not_agent_evaluation" if checkpoint else "fixture_preparation_not_agent_evaluation"
    if (code != 0 or report.get("passed") is not True or report.get("task_id") != plan["task_id"]
            or report.get("scope") != scope or report.get("requested_state") != state
            or type(report.get("model_calls")) is not int or report["model_calls"] != 0
            or report.get("session_cleanup", {}).get("status") != "ok"
            or checkpoint and (report.get("task_initial_state") is not False or report.get("scenario_id") != plan["scenario"]
                               or report.get("checkpoint_check", {}).get("status") != "true")):
        raise AcceptanceError("Preparation/restoration receipt failed for its exact phase; preserve scene")
    return {"path": str(path), "scope": scope, "requested_state": state, "passed": True}


def take_snapshot(plan, path):
    """Private evidence after a process releases Appium, before any restoration."""
    task_id = plan["task_id"]
    if task_id == 2006:
        from resumebench.evaluation.apps.calendar_provider import read_calendar_snapshot
        from resumebench.evaluation.apps.calendar_transition_checks import validate_inventory
        evidence = read_calendar_snapshot(str(ADB), DEVICE, deadline=time.monotonic() + 120)
        validate = lambda: validate_inventory(evidence)
    elif task_id == 2004:
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
        from resumebench.evaluation.apps.contacts_checks import validate_contacts_inventory
        evidence = read_contacts_snapshot(str(ADB), DEVICE, deadline=time.monotonic() + 120)
        validate = lambda: validate_contacts_inventory(evidence)
    else:
        from resumebench.evaluation.apps.file_evidence import read_files_snapshot, validate_files_snapshot
        root = f"/sdcard/ResumeBench/{task_id}"
        evidence = read_files_snapshot(str(ADB), DEVICE, root, deadline=time.monotonic() + 120)
        validate = lambda: validate_files_snapshot(evidence, root)
    write_json(path, evidence)
    validate()
    return {"path": str(path), "source": TASKS[task_id]["source"], "status": "ok", "model_calls": 0}


def data_rule(plan, suite):
    task = next((t for t in suite["tasks"] if t["id"] == plan["task_id"]), None)
    if task is None:
        raise AcceptanceError("Declared task is absent from the suite")
    rule = deepcopy(suite["checks"].config["checks"][task["preparation"]["initial_check"]])
    rule.pop("ui_check", None)
    if rule.get("source") != TASKS[plan["task_id"]]["source"]:
        raise AcceptanceError("Task initial check no longer has the expected private source")
    if plan["task_id"] in {2013, 2014}:
        spec = plan["manifest_spec"]
        if (rule.get("root") != spec["root"] or set(rule["directories"]) != set(spec["directories"])
                or rule["files"] != {p: {"text": value} for p, value in spec["initial_files"].items()}):
            raise AcceptanceError("Registered baseline differs from the original file ownership manifest")
    return rule


def verify_data(plan, suite, evidence, *, before=None, checkpoint=False):
    """Original saved values, plus same original object identity after replay."""
    from resumebench.evaluation.checks import Checker
    rule = data_rule(plan, suite)
    if checkpoint and plan["task_id"] == 2014:
        rule["files"]["Archive/flight.txt"] = rule["files"].pop("Inbox/flight.txt")
    if before is not None and plan["task_id"] in {2006, 2004}:
        rule["preserve_initial_identity"] = True
        if plan["task_id"] == 2004:
            rule["initial_contact"] = deepcopy(rule["contact"])
    key = TASKS[plan["task_id"]]["key"]
    state = {key: evidence}
    if before is not None:
        state["initial_" + key] = before
    verdict = Checker({"version": 6, "checks": {"expected": rule}}).check("expected", state)
    return {**verdict, "scope": "external_private_saved_state_audit", "model_calls": 0,
            "identity_bound_to_before": before is not None and plan["task_id"] in {2006, 2004},
            "checkpoint": checkpoint}


def audit_isolation(path, report):
    """Audit observable Agent inputs/history and the takeover control interval."""
    from resumebench.devices.android import validate_action
    directory = Path(path).parent
    config = read_json(directory / "config.json")
    events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines() if line.strip()]
    trace_path = directory / "agent_trace.jsonl"
    traces = [json.loads(line) for line in trace_path.read_text().splitlines() if line.strip()] if trace_path.exists() else []
    decisions = [(i, event) for i, event in enumerate(events) if event.get("event") == "agent_decision"]
    if len(traces) != sum(report["counts"]["decisions"].values()) or len(traces) != len(decisions):
        raise AcceptanceError("Agent trace/decision count does not match consumed decisions")
    starts = [i for i, e in enumerate(events) if e.get("event") == "takeover_start"]
    ends = [i for i, e in enumerate(events) if e.get("event") == "takeover_end"]
    if report["takeover_status"] == "VALID":
        if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
            raise AcceptanceError("Missing or repeated valid takeover interval")
        if events[ends[0]].get("data", {}).get("agent_calls") != 0:
            raise AcceptanceError("Takeover reports a nonzero or unknown Agent call count")
        if any(e.get("actor") == "agent" or e.get("event") == "agent_decision" for e in events[starts[0]:ends[0] + 1]):
            raise AcceptanceError("Agent activity occurred during the private takeover interval")
    elif starts or ends:
        raise AcceptanceError("Unexpected takeover events for an untriggered/normal trial")
    environment = config["task"]["environment"]
    history, screenshots = [], set()
    for number, (trace, (index, event)) in enumerate(zip(traces, decisions), 1):
        if (not isinstance(trace, dict) or set(trace) != {"decision_number", "screenshot", "decision", "history"}
                or trace["decision_number"] != number or event.get("actor") != "agent"
                or event.get("data") != {"decision_number": number, "decision": trace["decision"]}
                or trace["history"] != history):
            raise AcceptanceError("Agent input history is not exactly its own last five accepted actions")
        screenshot = Path(trace["screenshot"]).resolve()
        if (not screenshot.is_relative_to((directory / "observations").resolve())
                or not screenshot.is_file() or screenshot in screenshots):
            raise AcceptanceError("Agent screenshot is private, missing, reused or outside normal observations")
        observations = [(i, e) for i, e in enumerate(events[:index])
                        if e.get("actor") == "agent" and e.get("event") == "observation"]
        if (not observations or (directory / observations[-1][1]["data"]["directory"]).resolve() != screenshot.parent
                or observations[-1][1].get("phase") != event.get("phase")):
            raise AcceptanceError("Agent decision lacks its matching fresh observation")
        if event.get("phase") == "resume" and (not ends or observations[-1][0] <= ends[0]):
            raise AcceptanceError("Resumed Agent reused an observation preceding handoff")
        screenshots.add(screenshot)
        try:
            normalized = validate_action(trace["decision"], environment["width"], environment["height"], allow_done=True)
        except (ValueError, TypeError):
            continue
        history = (history + [normalized])[-5:]
    if report.get("agent_history") != history:
        raise AcceptanceError("Final Agent history differs from its own accepted decisions")
    return {"status": "passed", "decisions": len(traces), "own_history_limit": 5,
            "takeover_intervals": len(starts), "agent_events_during_takeover": 0,
            "scope": "recorded_observation_and_action_history_isolation"}


def verify_run(path, report, code, plan, mode):
    result = legacy.verify_run(path, report, code, plan, mode)
    result["isolation"] = audit_isolation(path, report)
    return result


def _source_hashes(plan, suite):
    paths = [Path(__file__), LEGACY_PATH, Path(plan["helper"]), Path(plan["rollback_helper"]),
             Path(plan["plan_source"]), ROOT / "main.py", *map(Path, suite["config_paths"]),
             *sorted((ROOT / "resumebench").rglob("*.py"))]
    for app in ("calendar", "contacts", "markor", "filemanager"):
        paths.extend(sorted((ROOT / "scripts" / app).glob("*.py")))
    paths.append(ROOT / "scripts/file_fixture.py")
    if plan["manifest"]:
        paths.append(Path(plan["manifest"]))
    return [{"path": str(p.resolve()), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in dict.fromkeys(paths)]


def run_plan(plan):
    trials = commands(plan)
    directory = Path(plan["directory"])
    directory.mkdir(parents=True, exist_ok=False)
    summary = {"started_at": now(), "status": "RUNNING", "task_id": plan["task_id"], "phase": plan["phase"],
               "agent": None if plan["phase"] == "replays" else plan["agent"], "planned_attempts": len(trials),
               "planned_agent_attempts": sum(t["mode"] != "replay" for t in trials),
               "planned_replays": sum(t["mode"] == "replay" for t in trials), "trials": [],
               "execution_policy": "one_task_one_device_serial_no_retries"}
    write_json(directory / "plan.json", plan)
    write_json(directory / "commands.json", trials)
    write_json(directory / "summary.json", summary)
    try:
        from resumebench.core.config import load_suite
        suite = load_suite(plan["tasks_config"], mode="takeover", scenario_id=plan["scenario"])
        if suite["scenario"]["task_id"] != plan["task_id"]:
            raise AcceptanceError("Scenario belongs to another task")
        data_rule(plan, suite)
        sources = _source_hashes(plan, suite)
        write_json(directory / "metadata.json", {"created_at": now(), "device": DEVICE, "python": str(PYTHON),
            "python_runtime": sys.version, "agent": summary["agent"], "phase": plan["phase"],
            "execution_policy": summary["execution_policy"], "model_retry_attempts": 0,
            "budget_policy": "shared_total_v1", "shared_decisions_per_agent_attempt": 20,
            "trial_specification": trials, "sources": sources})
        for trial in trials:
            if sources != _source_hashes(plan, suite):
                raise AcceptanceError("Pinned source/config files changed between trials; declare a fresh plan")
            item = {"number": trial["number"], "mode": trial["mode"], "status": "RUNNING", "started_at": now()}
            summary["trials"].append(item)
            write_json(directory / "summary.json", summary)
            home = Path(trial["directory"])
            private = home / "private"
            private.mkdir(parents=True, exist_ok=False)
            print(json.dumps({"trial": trial["number"], "mode": trial["mode"], "status": "preparing"}), flush=True)
            code, path, receipt = run_stage(trial["prepare"], home / "prepare", plan["timeout_seconds"])
            item["prepare"] = verify_prepare(path, receipt, code, plan, trial["prepare_state"])
            item["before_evidence"] = take_snapshot(plan, private / "before.json")
            before = read_json(private / "before.json")
            item["before_check"] = verify_data(plan, suite, before, checkpoint=trial["mode"] == "replay")
            if item["before_check"]["status"] != "true":
                raise AcceptanceError("Prepared saved state is not the declared baseline/checkpoint")
            code, path, report = run_stage(trial["run"], home / "run", plan["timeout_seconds"])
            item.update(result_path=str(path), result=report)
            write_json(directory / "summary.json", summary)
            item["after_evidence"] = take_snapshot(plan, private / "after.json")
            item["verification"] = verify_run(path, report, code, plan, trial["mode"])
            if trial["mode"] == "replay":
                item["persisted_rollback"] = verify_data(plan, suite, read_json(private / "after.json"), before=before)
                if item["persisted_rollback"]["status"] != "true":
                    raise AcceptanceError("Replay did not restore original saved values/identity; preserve scene")
            code, path, receipt = run_stage(trial["restore"], home / "restore", plan["timeout_seconds"])
            item["restore"] = verify_prepare(path, receipt, code, plan, "baseline")
            item["restored_evidence"] = take_snapshot(plan, private / "restored.json")
            item["restored_check"] = verify_data(plan, suite, read_json(private / "restored.json"))
            if item["restored_check"]["status"] != "true":
                raise AcceptanceError("Independent restored baseline verification failed")
            item.update(status="COMPLETE", finished_at=now())
            write_json(directory / "summary.json", summary)
        summary["status"] = "COMPLETE"
        outcomes = [t["verification"]["outcome_passed"] for t in summary["trials"] if "outcome_passed" in t["verification"]]
        summary["all_agent_outcomes_passed"] = all(outcomes) if outcomes else None
        code = 1 if outcomes and not all(outcomes) else 0
    except (Exception, KeyboardInterrupt) as exc:
        summary.update(status="STOPPED", error={"type": type(exc).__name__, "message": str(exc)},
                       scene_preserved=True, automatic_cleanup_after_failure=False)
        if summary["trials"] and summary["trials"][-1]["status"] == "RUNNING":
            summary["trials"][-1].update(status="STOPPED", finished_at=now())
        code = 2
    summary.update(finished_at=now(), exit_code=code)
    write_json(directory / "summary.json", summary)
    return code, summary


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--tasks-config", type=Path)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--appium-url")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without device/model calls or output creation")
    args = parser.parse_args(argv)
    try:
        plan = load_plan(args.plan, tasks_config=args.tasks_config, output_dir=args.output_dir, appium_url=args.appium_url)
        if args.dry_run:
            print(json.dumps({"dry_run": True, "plan": plan, "trials": commands(plan)}, ensure_ascii=False, indent=2))
            for trial in commands(plan):
                for stage in ("prepare", "run", "restore"):
                    print(f"# {trial['number']} {stage}: {shlex.join(trial[stage])}")
            return 0
        code, summary = run_plan(plan)
        print(json.dumps({"directory": plan["directory"], "status": summary["status"], "exit_code": code}), flush=True)
        return code
    except (AcceptanceError, OSError, json.JSONDecodeError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    raise SystemExit(main())
