#!/usr/bin/env python3
"""Execute a predeclared, serial acceptance plan; never retry model trials.

Example plan (paths are relative to the repository, not the plan file):
{"task_id": 2012, "scenario": "markor_example", "helper":
 "scripts/markor/prepare_markor_2012.py", "manifest":
 "tests/fixtures/recorded_inputs/markor_files/file-fixtures/2012/seed/file_fixture_manifest.json",
 "phase": "replays", "agent": "qwen", "run_label": "markor-2012-replays"}

Phases: replays = exactly three entry-started, model-free trials; agent_pair =
exactly one baseline-started trial per mode; cross_model = one baseline-started
trial in the sole explicitly supplied modes item. Each ordinary completed trial
is followed by a manifest-based baseline restoration and independent file check.
Infrastructure or lifecycle failures stop before further mutations, preserving
the scene. A model failure is retained and never earns a replacement attempt.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
PYTHON = ROOT / ".runtime/appium-venv/bin/python"
ADB = ROOT / ".runtime/android-sdk/platform-tools/adb"
DEVICE = "emulator-5554"
HERE = ROOT / "tests/fixtures/recorded_inputs/markor_files"
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class AcceptanceError(ValueError):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_json(path, data):
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def rooted(value):
    if not isinstance(value, str) or not value.strip():
        raise AcceptanceError("Expected a nonempty path")
    path = Path(value)
    return (path if path.is_absolute() else ROOT / path).resolve()


def load_plan(path, *, tasks_config=None, output_dir=None, appium_url=None):
    plan = read_json(path)
    required = {"task_id", "scenario", "helper", "manifest", "phase", "agent", "run_label"}
    allowed = required | {"modes", "tasks_config", "appium_url", "timeout_seconds"}
    if not isinstance(plan, dict) or set(plan) - allowed or required - set(plan):
        raise AcceptanceError("Plan has missing or unknown fields")
    if type(plan["task_id"]) is not int or plan["task_id"] not in {2012, 2013, 2014, 2015}:
        raise AcceptanceError("This acceptance run supports task IDs 2012–2015")
    if not isinstance(plan["scenario"], str) or not plan["scenario"].strip():
        raise AcceptanceError("Explicit scenario is required")
    if plan["agent"] not in {"qwen", "ui_voyager", "deepseek"}:
        raise AcceptanceError("Unsupported declared Agent")
    if not isinstance(plan["run_label"], str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", plan["run_label"]):
        raise AcceptanceError("run_label must be a short safe directory label")
    phase = plan["phase"]
    if phase == "replays":
        modes = ["replay"] * 3
    elif phase == "agent_pair":
        modes = ["no_takeover", "takeover"]
    elif phase in {"cross_model", "single_validation"}:
        modes = plan.get("modes")
        if not isinstance(modes, list) or len(modes) != 1 or modes[0] not in {"no_takeover", "takeover"}:
            raise AcceptanceError("Single validation requires exactly one predeclared mode")
    else:
        raise AcceptanceError("Unknown phase")
    if phase not in {"cross_model", "single_validation"} and "modes" in plan:
        raise AcceptanceError("Only single validation phases may specify modes")
    timeout = plan.get("timeout_seconds", 1200)
    if type(timeout) is not int or not 1 <= timeout <= 1200:
        raise AcceptanceError("Each subprocess timeout must be an integer from 1 to 1200 seconds")
    manifest_path, helper = rooted(plan["manifest"]), rooted(plan["helper"])
    spec = read_json(manifest_path)
    if (spec.get("schema") != "resumebench_owned_files_v1" or spec.get("ownership") != "created_by_fixture"
            or spec.get("spec", {}).get("task_id") != plan["task_id"]
            or spec["spec"].get("device_serial") != DEVICE
            or spec["spec"].get("root") != f"/sdcard/ResumeBench/{plan['task_id']}"):
        raise AcceptanceError("Manifest ownership, task, root or device mismatch")
    if not helper.is_relative_to(ROOT / "scripts") or helper.suffix != ".py":
        raise AcceptanceError("Helper must be an explicit Python script within scripts/")
    config = rooted(str(tasks_config) if tasks_config else plan.get("tasks_config", "resumebench/configs/tasks.json"))
    for file in (helper, manifest_path, config, PYTHON, ADB):
        if not file.is_file():
            raise AcceptanceError(f"Required local file is missing: {file}")
    appium = appium_url or plan.get("appium_url", "http://127.0.0.1:4723")
    if not isinstance(appium, str) or not appium.startswith(("http://", "https://")):
        raise AcceptanceError("appium_url must be HTTP(S)")
    unique = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + plan["run_label"] + "_" + uuid.uuid4().hex[:8]
    directory = rooted(str(output_dir)) if output_dir else HERE / "acceptance" / unique
    if directory.exists():
        raise AcceptanceError("Output directory already exists; evidence will never be overwritten")
    return {**plan, "helper": str(helper), "manifest": str(manifest_path), "tasks_config": str(config),
            "appium_url": appium, "timeout_seconds": timeout, "modes": modes,
            "directory": str(directory), "manifest_spec": spec["spec"], "plan_source": str(Path(path).resolve())}


def commands(plan):
    """Pure command construction; no SDK import, directories or subprocesses."""
    common = ["--device", DEVICE, "--adb", str(ADB), "--appium-url", plan["appium_url"],
              "--tasks-config", plan["tasks_config"]]
    result = []
    for index, mode in enumerate(plan["modes"], 1):
        trial = Path(plan["directory"]) / f"{index:02d}-{mode}"
        def prepare(state, stage):
            return [str(PYTHON), plan["helper"], *common, "--state", state,
                    "--reset-owned-files", "--fixture-manifest", plan["manifest"],
                    "--output-dir", str(trial / stage / "output")]
        run = [str(PYTHON), str(ROOT / "main.py"), *common,
               "--mode", "no_takeover" if mode == "no_takeover" else "takeover",
               "--start-id", str(plan["task_id"]), "--end-id", str(plan["task_id"]),
               "--output-dir", str(trial / "run" / "output")]
        if mode != "no_takeover":
            run += ["--scenario", plan["scenario"]]
        if mode == "replay":
            run += ["--replay-takeover"]
        else:
            run += ["--agent", plan["agent"], "--max-decisions", "20"]
        result.append({"number": index, "mode": mode, "directory": str(trial),
                       "prepare_state": "entry" if mode == "replay" else "baseline",
                       "prepare": prepare("entry" if mode == "replay" else "baseline", "prepare"),
                       "run": run, "restore": prepare("baseline", "restore")})
    return result


def run_command(argv, stage, timeout):
    """Capture every exit (including failures); bound and terminate process group."""
    stage = Path(stage)
    stage.mkdir(parents=True, exist_ok=False)
    record = {"argv": argv, "cwd": str(ROOT), "started_at": now(), "timeout_seconds": timeout}
    write_json(stage / "command.json", record)
    process = None
    started = time.monotonic()
    try:
        with (stage / "stdout.log").open("xb") as stdout, (stage / "stderr.log").open("xb") as stderr:
            process = subprocess.Popen(argv, cwd=ROOT, stdout=stdout, stderr=stderr, start_new_session=True)
            next_update = time.monotonic() + 30
            while process.poll() is None:
                if time.monotonic() - started >= timeout:
                    raise TimeoutError(f"Subprocess exceeded {timeout} seconds")
                if time.monotonic() >= next_update:
                    print(json.dumps({"stage": str(stage), "status": "running", "elapsed_seconds": round(time.monotonic() - started)}), flush=True)
                    next_update += 30
                time.sleep(.2)
            record["returncode"] = process.returncode
    except BaseException as exc:
        record["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if process is not None and process.poll() is None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=3)
        raise
    finally:
        record.update(finished_at=now(), elapsed_seconds=time.monotonic() - started)
        if process is not None:
            record["returncode"] = process.returncode
        write_json(stage / "command.json", record)
    return record


def unique_result(stage):
    output = Path(stage) / "output"
    candidates = list(output.rglob("result.json"))
    if len(candidates) != 1 or not candidates[0].resolve().is_relative_to(output.resolve()):
        raise AcceptanceError("Expected one contained result.json in the isolated stage")
    return candidates[0], read_json(candidates[0])


def verify_prepare(stage, code, plan, state):
    path, report = unique_result(stage)
    if (code != 0 or report.get("passed") is not True or report.get("task_id") != plan["task_id"]
            or report.get("scope") != "fixture_preparation_not_agent_evaluation"
            or report.get("requested_state") != state or type(report.get("model_calls")) is not int
            or report["model_calls"] != 0 or report.get("session_cleanup", {}).get("status") != "ok"):
        raise AcceptanceError("Preparation/restoration receipt failed; preserve scene")
    return {"path": str(path), "report": report}


def snapshot(plan, path, *, baseline=False):
    # Called only after the previous subprocess has exited and released Appium.
    from resumebench.evaluation.apps.file_evidence import read_files_snapshot, validate_files_snapshot
    spec = plan["manifest_spec"]
    evidence = read_files_snapshot(str(ADB), DEVICE, spec["root"], deadline=time.monotonic() + 120)
    write_json(path, evidence)
    validate_files_snapshot(evidence, spec["root"])
    if baseline:
        actual = {p: item["text"] for p, item in evidence["files"].items()}
        if actual != spec["initial_files"] or set(evidence["directories"]) != set(spec["directories"]):
            raise AcceptanceError("Independent file snapshot does not match manifest baseline")
    return {"path": str(path), "status": "ok", "baseline_verified": baseline}


def verify_replay_files(plan, path):
    """External post-replay audit, never evidence consumed by a takeover flow."""
    evidence = read_json(path)
    expected = dict(plan["manifest_spec"]["initial_files"])
    task_id = plan["task_id"]
    if task_id == 2012:
        expected["trip.txt"] = "Pack passport."
    elif task_id == 2014:
        expected["Archive/flight.txt"] = expected.pop("Inbox/flight.txt")
    elif task_id == 2015:
        expected["review.txt"] = expected.pop("draft.txt")
    actual = {p: item["text"] for p, item in evidence["files"].items()}
    if actual != expected or set(evidence["directories"]) != set(plan["manifest_spec"]["directories"]):
        raise AcceptanceError("Post-replay persisted files differ from the declared user effect; preserve scene")
    return {"status": "true", "scope": "external_post_replay_audit", "model_calls": 0}


def verify_run(path, report, code, plan, mode):
    config = read_json(path.parent / "config.json")
    replay = mode == "replay"
    expected_mode = "no_takeover" if mode == "no_takeover" else "takeover"
    expected_scenario = None if mode == "no_takeover" else plan["scenario"]
    counts = report.get("counts", {})
    decisions = counts.get("decisions")
    if (report.get("task_id") != plan["task_id"] or report.get("mode") != expected_mode
            or report.get("scenario_id") != expected_scenario
            or report.get("run_id") != path.parent.name
            or Path(report.get("run_dir", "")).resolve() != path.parent.resolve()
            or report.get("session_cleanup", {}).get("status") != "ok"
            or report.get("budget_policy") != "shared_total_v1"
            or report.get("budgets", {}).get("task") != 20
            or config.get("task", {}).get("id") != plan["task_id"]
            or config.get("mode") != expected_mode
            or config.get("budgets") != report.get("budgets")):
        raise AcceptanceError("Run identity, budget or session cleanup mismatch")
    if (not isinstance(decisions, dict) or set(decisions) != {"task", "prefix", "resume"}
            or any(type(n) is not int or n < 0 for n in decisions.values()) or sum(decisions.values()) > 20):
        raise AcceptanceError("Malformed counts or shared 20-decision budget exceeded")
    if expected_mode == "no_takeover" and (decisions["prefix"] or decisions["resume"]):
        raise AcceptanceError("Normal mode contains takeover phase decisions")
    if expected_mode == "takeover" and (decisions["task"] or any(
            type(report["budgets"].get(phase)) is not int or not 1 <= report["budgets"][phase] <= 20
            or decisions[phase] > report["budgets"][phase] for phase in ("prefix", "resume"))):
        raise AcceptanceError("Takeover decision counts contradict phase budgets")
    if type(counts.get("agent_gui_actions")) is not int or not 0 <= counts["agent_gui_actions"] <= sum(decisions.values()):
        raise AcceptanceError("Malformed Agent GUI action count")
    metadata = config.get("metadata", {})
    events_path = path.parent / "events.jsonl"
    if not events_path.is_file():
        raise AcceptanceError("Missing run events")
    events = [json.loads(line) for line in events_path.read_text().splitlines() if line.strip()]
    if replay:
        if (code != 0 or report.get("takeover_status") != "VALID"
                or report.get("termination_reason") != "takeover_replay_only"
                or report.get("evaluation_status") != "not_evaluated"
                or metadata.get("scope") != "takeover_replay_only" or metadata.get("agent") is not None
                or sum(decisions.values()) or counts["agent_gui_actions"]
                or report.get("task_success") is not None or report.get("recovery_success") is not None
                or any(event.get("actor") == "agent" or event.get("event") == "agent_decision" for event in events)):
            raise AcceptanceError("Replay must be VALID, model-free and unscored")
        return {"scope": "takeover_replay_only", "model_calls": 0, "takeover_valid": True}
    if (metadata.get("scope") != "agent_evaluation" or not isinstance(metadata.get("agent"), dict)
            or metadata["agent"].get("name") != plan["agent"]):
        raise AcceptanceError("Run Agent does not match declared provider")
    if report.get("takeover_status") == "TAKEOVER_INVALID" or report.get("termination_reason") not in {
            "agent_done", "agent_failed", "budget_exhausted", "agent_error"}:
        raise AcceptanceError("Preflight, takeover or device execution failed; preserve scene")
    status = report.get("takeover_status")
    if status not in ({"NOT_APPLICABLE"} if expected_mode == "no_takeover" else {"VALID", "NOT_TRIGGERED"}):
        raise AcceptanceError("Unexpected takeover status")
    if status != "VALID" and report.get("recovery_success") is not None:
        raise AcceptanceError("Untriggered/non-takeover trial must not earn a recovery score")
    # Missing evidence is not a negative model score. Stop before restoration
    # so the evaluator's unknown result and device scene remain inspectable.
    # A budget-exhausted run may already be a known failure in result.json; its
    # unavailable terminal evidence still prevents completing acceptance here.
    if (report.get("evaluation_status") != "ok"
            or report.get("task_check", {}).get("status") not in {"true", "false"}
            or type(report.get("task_success")) is not bool):
        raise AcceptanceError("Terminal evaluation is unavailable; retain unknown score and preserve scene")
    reason = report.get("termination_reason")
    if (reason not in {"agent_done", "agent_failed", "budget_exhausted"}
            or type(report.get("agent_done")) is not bool
            or report["agent_done"] != (reason == "agent_done")
            or report["task_success"] != (report["agent_done"] and report["task_check"]["status"] == "true")):
        raise AcceptanceError("Task score contradicts Agent completion and terminal evidence")
    if status == "VALID":
        resume = report.get("resume_check")
        if (not isinstance(resume, dict) or resume.get("status") not in {"true", "false"}
                or type(report.get("recovery_success")) is not bool):
            raise AcceptanceError("Recovery evaluation is unavailable; preserve scene")
        if report["recovery_success"] != (report["task_success"] and resume["status"] == "true"):
            raise AcceptanceError("Recovery score contradicts task and recovery evidence")
    score = report.get("task_success") if expected_mode == "no_takeover" else report.get("recovery_success")
    if code != (0 if score is True else 1):
        raise AcceptanceError("CLI exit code contradicts recorded outcome")
    return {"scope": "agent_evaluation", "decisions": sum(decisions.values()),
            "task_success": report.get("task_success"), "recovery_success": report.get("recovery_success"),
            "takeover_status": status, "recovery_eligible": status == "VALID",
            "termination_reason": report.get("termination_reason"), "evaluation_status": report.get("evaluation_status"),
            "outcome_passed": score is True,
            "interpretation": "Agent outcome; failure alone does not establish a benchmark defect"}


def run_plan(plan):
    trials = commands(plan)
    directory = Path(plan["directory"])
    directory.mkdir(parents=True, exist_ok=False)
    summary = {"started_at": now(), "status": "RUNNING", "task_id": plan["task_id"],
               "phase": plan["phase"], "agent": None if plan["phase"] == "replays" else plan["agent"],
               "planned_attempts": len(trials), "planned_agent_attempts": sum(t["mode"] != "replay" for t in trials),
               "planned_replays": sum(t["mode"] == "replay" for t in trials), "trials": []}
    write_json(directory / "plan.json", plan)
    write_json(directory / "commands.json", trials)
    write_json(directory / "summary.json", summary)
    try:
        from resumebench.core.config import load_suite
        suite = load_suite(plan["tasks_config"], mode="takeover", scenario_id=plan["scenario"])
        if suite["scenario"]["task_id"] != plan["task_id"]:
            raise AcceptanceError("Scenario belongs to another task")
        paths = [Path(__file__), Path(plan["helper"]), Path(plan["manifest"]), Path(plan["plan_source"]),
                 ROOT / "main.py", *map(Path, suite["config_paths"]), *sorted((ROOT / "resumebench").rglob("*.py"))]
        for app in ("markor", "filemanager"):
            paths.extend(sorted((ROOT / "scripts" / app).glob("*.py")))
        paths.append(ROOT / "scripts/file_fixture.py")
        metadata = {"created_at": now(), "device": DEVICE, "python": str(PYTHON), "python_runtime": sys.version,
                    "agent": summary["agent"], "declared_agent": plan["agent"], "phase": plan["phase"],
                    "planned_attempts": summary["planned_attempts"], "planned_agent_attempts": summary["planned_agent_attempts"],
                    "planned_replays": summary["planned_replays"], "budget_policy": "shared_total_v1",
                    "shared_decisions_per_agent_attempt": 20, "model_retry_attempts": 0,
                    "manifest_spec": plan["manifest_spec"], "trial_specification": trials,
                    "sources": [{"path": str(p.resolve()), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                                for p in dict.fromkeys(paths)]}
        write_json(directory / "metadata.json", metadata)
        for trial in trials:
            item = {"number": trial["number"], "mode": trial["mode"], "status": "RUNNING", "started_at": now()}
            summary["trials"].append(item)
            write_json(directory / "summary.json", summary)
            home = Path(trial["directory"])
            print(json.dumps({"trial": trial["number"], "mode": trial["mode"], "status": "preparing"}), flush=True)
            command = run_command(trial["prepare"], home / "prepare", plan["timeout_seconds"])
            item["prepare"] = verify_prepare(home / "prepare", command["returncode"], plan, trial["prepare_state"])
            if trial["prepare_state"] == "baseline":
                item["before_files"] = snapshot(plan, home / "before-files.json", baseline=True)
            command = run_command(trial["run"], home / "run", plan["timeout_seconds"])
            path, report = unique_result(home / "run")
            item["result_path"], item["result"] = str(path), report
            write_json(directory / "summary.json", summary)
            # Preserve after evidence before validating or restoring the run.
            item["after_files"] = snapshot(plan, home / "after-files.json")
            item["verification"] = verify_run(path, report, command["returncode"], plan, trial["mode"])
            if trial["mode"] == "replay":
                item["persisted_user_effect"] = verify_replay_files(plan, home / "after-files.json")
            command = run_command(trial["restore"], home / "restore", plan["timeout_seconds"])
            item["restore"] = verify_prepare(home / "restore", command["returncode"], plan, "baseline")
            item["restored_files"] = snapshot(plan, home / "restored-files.json", baseline=True)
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
    parser.add_argument("--output-dir", type=Path, help="Must not already exist; default is a fresh timestamp/UUID directory")
    parser.add_argument("--appium-url")
    parser.add_argument("--dry-run", action="store_true", help="Print commands without creating files or calling device/model")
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
