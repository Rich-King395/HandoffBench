"""Qualify fresh task preparation and optional takeover replay without models.

This explicit diagnostic command retains full verification before and after
each case. Normal model/replay batches use the lighter before-trial policy.
Each isolated case restores the immutable emulator baseline, prepares its own
fresh fixture, verifies retained formal evidence, seals the result, and restores
again. Baseline qualification never executes an Agent stage. Replay uses only
the existing takeover-only runner. Exit 0 means all engineering cases passed;
exit 2 preserves the first error and stops, even if its recovery succeeds.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts import run_resumebench_batch as batch
from resumebench.batch import planning
from resumebench.environments.journal import atomic_write_json
from resumebench.core.numbering import NUMBERING_PATH, RETIRED_PATH, NUMBERING_VERSION, instance_id, resolve_task_ids

SCOPE = "environment_qualification"


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    selection = result.add_mutually_exclusive_group(required=True)
    selection.add_argument("--tasks", type=batch.positive, nargs="+")
    selection.add_argument("--all", dest="all_tasks", action="store_true")
    result.add_argument("--task-id-space", choices=("public", "legacy"), default="public",
                        help="Task selection uses public instance numbers by default; legacy selects stable task IDs")
    result.add_argument("--baseline", "--environment-baseline", dest="baseline", type=Path, required=True)
    result.add_argument("--modes", choices=("baseline", "replay"), nargs="+", default=["baseline"])
    result.add_argument("--repetitions", type=batch.positive, default=1)
    result.add_argument("--device", required=True)
    result.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    result.add_argument("--appium-url", default="http://127.0.0.1:4723")
    result.add_argument("--output-dir", type=Path)
    result.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    result.add_argument("--recipes", type=Path, default=ROOT / "resumebench/configs/recipes.yaml")
    offline = result.add_mutually_exclusive_group()
    offline.add_argument("--validate-only", action="store_true")
    offline.add_argument("--dry-run", action="store_true")
    return result


def build_plan(args):
    """Reuse frozen batch contracts; remove every baseline Agent command."""
    task_ids = [] if args.all_tasks else resolve_task_ids(args.tasks, args.task_id_space)
    argv = (["--all"] if args.all_tasks else ["--tasks", *map(str, task_ids)]) + [
        "--task-id-space", args.task_id_space if args.all_tasks else "legacy",
        "--device", args.device, "--adb", str(args.adb), "--appium-url", args.appium_url,
        "--environment-baseline", str(args.baseline), "--tasks-config", str(args.tasks_config),
        "--environment-verification", "full", "--save-details",
        "--recipes", str(args.recipes), "--repetitions", str(args.repetitions),
        "--modes", *("no_takeover" if mode == "baseline" else mode for mode in args.modes)]
    if args.output_dir:
        argv += ["--output-dir", str(args.output_dir)]
    else:
        # Reuse the batch planner's collision-resistant name, in a separate tree.
        identifier = batch.now().replace(":", "").replace("+", "_") + "_" + batch.uuid.uuid4().hex[:8]
        argv += ["--output-dir", str(ROOT / "artifacts/resumebench-environment-qualification" / identifier)]
    plan, contexts = batch.build_plan(batch.parser().parse_args(argv))
    if plan.get("schema_version") != 2 or not plan.get("environment"):
        raise batch.BatchError("Qualification requires a version 2 registry and explicit immutable baseline")
    # Qualification proves restoration itself. Keep that diagnostic policy
    # separate from normal experiments, which only restore before each trial.
    plan["environment"].update(reset_policy="before_and_after_trial", verification_level="full")
    plan.update(scope=SCOPE, model_calls=0, agent=None, evaluation_status="not_evaluated",
                task_id_space="legacy", selection_id_space=args.task_id_space, numbering_version=NUMBERING_VERSION)
    plan["instance_ids"] = [instance_id(tid) for tid in plan["task_ids"]]
    for trial in plan["trials"]:
        trial["instance_id"] = instance_id(trial["task_id"])
        trial["numbering_version"] = NUMBERING_VERSION
        trial["environment"].update(reset_policy="before_and_after_trial", verification_level="full")
        trial["stages"]["environment_reset"] = {
            "operation": "environment_restore", "baseline_id": plan["environment"]["baseline_id"],
            "output": str(Path(plan["directory"]) / trial["id"] / "environment_reset" / "results"),
            "timeout_seconds": plan["environment"]["restore_timeout_seconds"],
        }
        trial["qualification_mode"] = "baseline" if trial["mode"] == "no_takeover" else "replay"
        trial["agent"] = None
        if trial["qualification_mode"] == "baseline":
            del trial["stages"]["run"]
        else:
            command = trial["stages"]["run"]["argv"]
            offset = command.index("--agent")
            del command[offset:offset + 2]
    existing_sources = {entry["path"] for entry in plan["sources"]}
    for source_path in (Path(__file__).resolve(), NUMBERING_PATH, RETIRED_PATH):
        own_path = str(source_path.resolve())
        if own_path not in existing_sources:
            plan["sources"].append({"path": own_path, "sha256": hashlib.sha256(source_path.read_bytes()).hexdigest()})
    validate_execution_plan(plan)
    return plan, contexts


def validate_execution_plan(plan):
    """A malformed programmatic plan must never turn qualification into evaluation."""
    if (plan.get("scope") != SCOPE or plan.get("agent") is not None
            or plan.get("model_calls") != 0 or not plan.get("environment")):
        raise batch.BatchError("Not a model-free environment qualification plan")
    if (plan["environment"].get("reset_policy") != "before_and_after_trial"
            or plan["environment"].get("verification_level") != "full"):
        raise batch.BatchError("Qualification requires explicit full before-and-after restoration")
    for trial in plan["trials"]:
        if (trial.get("environment", {}).get("reset_policy") != "before_and_after_trial"
                or trial.get("environment", {}).get("verification_level") != "full"
                or not {"environment_restore_before", "environment_reset"} <= trial["stages"].keys()):
            raise batch.BatchError("Qualification cannot inherit the normal batch's light restore policy")
        mode = trial.get("qualification_mode")
        if mode == "baseline":
            if trial["mode"] != "no_takeover" or "run" in trial["stages"]:
                raise batch.BatchError("Baseline qualification cannot contain a run/Agent stage")
        elif mode == "replay":
            command = trial["stages"].get("run", {}).get("argv", [])
            if trial["mode"] != "replay" or "--replay-takeover" not in command:
                raise batch.BatchError("Replay qualification must retain takeover-only execution")
        else:
            raise batch.BatchError("Unknown qualification mode")


def metrics(summary):
    trials = summary["trials"]
    resets = [attempt for item in trials for attempt in item["environment"]["resets"] if attempt["attempted"]]
    return {"scope": SCOPE, "model_calls": 0, "agent_decisions": 0,
            "evaluation_status": "not_evaluated", "task_success": None, "recovery_success": None,
            "planned": len(trials), "complete": sum(item["status"] == "COMPLETE" for item in trials),
            "failed": sum(item["status"] == "FAILED" for item in trials),
            "not_run": sum(item["status"] == "NOT_RUN" for item in trials),
            "reset_attempts": len(resets), "resets_verified": sum(item["status"] == "VERIFIED" for item in resets),
            "by_mode": {mode: {"planned": sum(item["mode"] == mode for item in trials),
                               "prepared": sum(item["mode"] == mode and item["stages"].get("prepare", {}).get("status") == "VERIFIED" for item in trials),
                               "complete": sum(item["mode"] == mode and item["status"] == "COMPLETE" for item in trials)}
                        for mode in ("baseline", "replay")}}


def run_plan(plan, contexts, *, executor=None, environment_factory=None):
    validate_execution_plan(plan)
    executor = executor or batch.execute_stage
    directory = Path(plan["directory"])
    directory.mkdir(parents=True, exist_ok=False)
    atomic_write_json(directory / "plan.json", plan)
    environment = plan["environment"]
    summary = {"schema_version": 1, "scope": SCOPE, "model_calls": 0, "agent_decisions": 0,
               "task_success": None, "recovery_success": None, "evaluation_status": "not_evaluated",
               "started_at": batch.now(), "status": "RUNNING", "environment": environment,
               "numbering_version": plan.get("numbering_version"), "task_id_space": "legacy",
               "selection_id_space": plan.get("selection_id_space", "legacy"),
               "trials": [{"id": trial["id"], "task_id": trial["task_id"],
                           "instance_id": trial.get("instance_id"), "app": trial["app"],
                           "numbering_version": trial.get("numbering_version", plan.get("numbering_version")),
                           "mode": trial["qualification_mode"], "scenario_id": trial["scenario_id"],
                           "repetition": trial["repetition"], "status": "NOT_RUN", "stages": {},
                           "task_success": None, "recovery_success": None, "model_calls": 0,
                           "environment": {"resets": []}} for trial in plan["trials"]]}

    def save():
        try:
            atomic_write_json(directory / "summary.json", summary)
            counts = metrics(summary)
            atomic_write_json(directory / "metrics.json", counts)
            rows = ["# Environment qualification", "", f'Status: {summary["status"]}', "",
                    "Engineering qualification only; no model calls or Agent task scores.", "",
                    f'Completed: {counts["complete"]}/{counts["planned"]}; verified resets: '
                    f'{counts["resets_verified"]}/{counts["reset_attempts"]}.', "",
                    "| Instance | Legacy task | Mode | Scenario | Status | Failure |",
                    "| --- | --- | --- | --- | --- | --- |"]
            for item in summary["trials"]:
                error = item.get("error", {}).get("message", "").replace("|", "\\|").replace("\n", " ")
                rows.append(f'| {item["instance_id"] if item["instance_id"] is not None else ""} | {item["task_id"]} | {item["mode"]} | {item["scenario_id"] or ""} | {item["status"]} | {error} |')
            (directory / "report.md").write_text("\n".join(rows) + "\n", encoding="utf-8")
        except Exception as exc:
            raise batch.EvidencePersistenceError("Cannot persist qualification evidence; preserve the device scene") from exc

    def event(item, phase, status):
        save()
        complete = sum(row["status"] == "COMPLETE" for row in summary["trials"])
        print(f'[{complete}/{len(summary["trials"])}] {item["task_id"]} {item["mode"]}: {phase} {status}', flush=True)

    def restore(manager, trial, item, phase, reason):
        item["phase"] = phase
        attempt = {"phase": phase, "status": "RUNNING", "attempted": False}
        item["environment"]["resets"].append(attempt)
        item["stages"][phase] = attempt
        event(item, phase, "STARTED")
        started = time.monotonic()
        try:
            batch.verify_sources(plan)
            batch.select_environment_task_context(manager, plan, trial)
            attempt["attempted"] = True
            receipt = manager.restore(directory / trial["id"] / phase / "results", reason=reason,
                                      verification_level="full")
            attempt["receipt"] = receipt
            batch.verify_environment_task_context(receipt, plan, trial)
            if (receipt.get("scope") != "environment_reset" or receipt.get("passed") is not True
                    or receipt.get("status") != "ok" or receipt.get("needs_recovery") is not False
                    or receipt.get("verification_level", "full") != "full"
                    or receipt.get("baseline_id") != environment["baseline_id"]
                    or receipt.get("device_serial") != plan["device"] or not receipt.get("generation")):
                raise batch.BatchError("Whole-emulator restore was not verified")
            attempt["status"] = "VERIFIED"
            item["environment"]["last_generation"] = receipt["generation"]
            if phase == "environment_restore_before":
                item["environment"]["generation"] = receipt["generation"]
        except (Exception, KeyboardInterrupt) as exc:
            attempt.update(status="FAILED", error={"type": type(exc).__name__, "message": str(exc)})
            raise
        finally:
            attempt["seconds"] = round(time.monotonic() - started, 6)
            event(item, phase, attempt["status"])

    def seal(manager, trial, item):
        save()
        paths = [Path(trial["stages"][phase]["output"]).parent for phase in ("prepare", "run")
                 if phase in trial["stages"] and Path(trial["stages"][phase]["output"]).parent.exists()]
        try:
            item["environment"]["result_seal"] = manager.seal_result(deepcopy(item), evidence_paths=paths)
        except Exception as exc:
            raise batch.EvidencePersistenceError("Cannot seal qualification result; preserve the device scene") from exc
        save()

    active = None
    code = 2
    try:
        with batch.device_lock(plan["device"]) as lock_fd:
            batch.verify_sources(plan)
            manager = (environment_factory(environment) if environment_factory else
                       batch.create_environment(environment, lock_fd=lock_fd))
            for trial, item in zip(plan["trials"], summary["trials"]):
                active = item
                item["status"] = "RUNNING"
                begun = False
                try:
                    restore(manager, trial, item, "environment_restore_before", "before_qualification")
                    context = dict(contexts[trial["task_id"]], device=plan["device"])
                    if trial["scenario_id"]:
                        context["suite"] = context["suites"][trial["scenario_id"]]
                    phases = ("prepare",) if item["mode"] == "baseline" else ("prepare", "run")
                    for phase in phases:
                        item["phase"] = phase
                        record = item["stages"][phase] = {"status": "RUNNING"}
                        event(item, phase, "STARTED")
                        batch.verify_sources(plan)
                        stage = trial["stages"][phase]
                        if phase == "prepare":
                            manager.begin_trial(trial["id"], directory=directory / trial["id"])
                            begun = True
                            stage = planning.fixture_stage(stage, None)
                        else:
                            manager.assert_manifest(item["environment"]["binding"])
                            manager.mark_running()
                        record["argv"] = stage["argv"]
                        save()
                        started = time.monotonic()
                        returned = executor(stage, lock_fd=lock_fd) if executor is batch.execute_stage else executor(stage)
                        record.update(returncode=returned, seconds=round(time.monotonic() - started, 6))
                        batch.verify_sources(plan)
                        path, report = batch.collect(stage)
                        record["result"] = str(path)
                        if phase == "prepare":
                            observed = report.get("device", report.get("environment", {}).get("serial"))
                            if observed is not None and observed != plan["device"]:
                                raise batch.BatchError("Preparation receipt belongs to another device")
                            module = planning.adapter(stage["lifecycle"]["adapter"])
                            record["verification"] = module.verify_stage(path, report, returned,
                                task=context["task"], suite=context["suite"], state=stage["lifecycle"]["state"], phase="prepare")
                            owner = module.extract_manifest(report)
                            if not owner:
                                raise batch.BatchError("Preparation lacks a fresh ownership manifest")
                            item["environment"]["binding"] = manager.mark_prepared(Path(owner).resolve())
                        else:
                            record["verification"] = batch.verify_run(path, report, returned, trial, context)
                        record["status"] = "VERIFIED"
                        event(item, phase, "VERIFIED")
                    item["qualification_passed"] = True
                    seal(manager, trial, item)
                    restore(manager, trial, item, "environment_reset", "after_qualification")
                    item["status"] = "COMPLETE"
                    event(item, "qualification", "COMPLETE")
                except (Exception, KeyboardInterrupt) as exc:
                    phase = item.get("phase")
                    item.update(status="FAILED", failed_phase=phase, error={"type": type(exc).__name__, "message": str(exc)})
                    if phase in item["stages"]:
                        item["stages"][phase]["status"] = "FAILED"
                    summary.update(status="STOPPED", error=item["error"])
                    if (begun and not str(phase).startswith("environment_")
                            and not isinstance(exc, (batch.SourceIntegrityError, batch.EvidencePersistenceError, batch.ControlProcessError))):
                        try:
                            seal(manager, trial, item)
                            restore(manager, trial, item, "environment_error_reset", "after_qualification_error")
                        except (Exception, KeyboardInterrupt) as recovery:
                            item["environment"]["recovery_error"] = {"type": type(recovery).__name__, "message": str(recovery)}
                    item["phase"] = phase
                    save()
                    break
            else:
                summary["status"] = "COMPLETE"
                code = 0
    except (Exception, KeyboardInterrupt) as exc:
        summary.update(status="STOPPED", error={"type": type(exc).__name__, "message": str(exc)})
        if active and active["status"] == "RUNNING":
            active.update(status="FAILED", error=summary["error"])
    summary.update(finished_at=batch.now(), exit_code=code)
    save()
    return code, summary


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        plan, contexts = build_plan(args)
        if args.validate_only or args.dry_run:
            result = plan if args.dry_run else {"scope": SCOPE, "configuration": "valid", "model_calls": 0,
                                               "device_checked": False, "cases": len(plan["trials"]),
                                               "task_ids": plan["task_ids"],
                                               "instance_ids": plan.get("instance_ids"),
                                               "numbering_version": plan.get("numbering_version"), "task_id_space": "legacy",
                                               "selection_id_space": args.task_id_space}
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        code, summary = run_plan(plan, contexts)
        print(json.dumps({"scope": SCOPE, "model_calls": 0, "status": summary["status"],
                          "directory": plan["directory"], "exit_code": code}, ensure_ascii=False))
        return code
    except (Exception, KeyboardInterrupt) as exc:
        print(json.dumps({"scope": SCOPE, "model_calls": 0, "status": "STOPPED", "exit_code": 2,
                          "error": {"type": type(exc).__name__, "message": str(exc)}}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
