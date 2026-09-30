"""Journaled task engineering acceptance: public references/replay, no models.

Each attempt restores the shared baseline, runs the official independent prepare
and audit, then at most one reference/replay. Stop on the first failure; never
retry. Fatal controller/source/host/environment errors preserve the active trial.
"""
from pathlib import Path
import argparse
import hashlib
import json
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from scripts import run_resumebench_batch as batch
from resumebench.batch.planning import adapter, fixture_stage
from resumebench.environments.manager import EnvironmentError
from resumebench.environments.journal import JournalError
from resumebench.core.numbering import NUMBERING_PATH, RETIRED_PATH, NUMBERING_VERSION, instance_id, resolve_task_ids

SCOPE = "reference_validation_not_model_evaluation"
FATAL = (batch.ControlProcessError, batch.SourceIntegrityError,
         batch.EvidencePersistenceError, EnvironmentError, JournalError,
         OSError, KeyboardInterrupt, SystemExit)


def require(condition, message):
    if not condition:
        raise batch.BatchError(message)


def verify_reference(path, report, code, trial, context):
    plan_path = Path(trial["reference_plan"])
    reference_bytes = plan_path.read_bytes()
    reference = json.loads(reference_bytes)
    config = batch.read_json(batch.contained(path.parent / "config.json", path.parent))
    metadata = config.get("metadata", {})
    mode = trial["mode"]
    require(metadata.get("scope") == SCOPE == report.get("scope"), "Reference scope differs")
    require(metadata.get("agent", {}).get("name") == "deterministic_reference"
            and metadata.get("model_calls") == 0, "Reference agent identity differs")
    require(metadata.get("plan") == reference
            and metadata.get("plan_sha256") == hashlib.sha256(reference_bytes).hexdigest(),
            "Reference plan or its frozen hash differs")
    require(reference.get("task_id") == trial["task_id"] and reference.get("mode") == mode
            and reference.get("scenario_id") == trial["scenario_id"], "Reference plan belongs to another trial")
    require(config.get("task") == context["task"]
            and config.get("checks") == context["suite"]["checks"].config
            and config.get("scenario") == (context["suite"]["scenario"] if mode == "takeover" else None)
            and config.get("flow") == (context["suite"]["flow"] if mode == "takeover" else None)
            and config.get("mode") == mode, "Reference task/check/scenario/flow configuration differs")
    require(report.get("task_id") == trial["task_id"] and report.get("mode") == mode
            and report.get("scenario_id") == trial["scenario_id"]
            and report.get("run_id") == path.parent.name
            and batch.contained(report.get("run_dir", ""), path.parent) == path.parent,
            "Reference result identity differs")
    require(config.get("budgets") == report.get("budgets") == trial["budgets"]
            and config.get("budget_policy") == report.get("budget_policy") == batch.BUDGET_POLICY,
            "Reference decision budget differs")
    if code != 0 or report.get("error"):
        reason = report.get("termination_reason")
        error = report.get("error")
        error_type = error.get("type") if isinstance(error, dict) else None
        reason = reason if isinstance(reason, str) and reason.isascii() and reason.isidentifier() and len(reason) <= 80 else "unknown"
        error_type = error_type if isinstance(error_type, str) and error_type.isascii() and error_type.isidentifier() and len(error_type) <= 80 else "unknown"
        raise batch.BatchError(f"Reference task {trial['task_id']} failed: {reason}, "
                               f"{error_type} (exit {code}); inspect {path}")
    actual_environment = config.get("actual_environment") or {}
    require(actual_environment.get("serial") == context["device"], "Reference device differs")
    expected_profile = "public_ui_all_windows" if reference.get("include_system_windows", False) else "public_ui_active_window"
    require(metadata.get("observation_profile") == expected_profile, "Reference public observation profile differs")
    counts = batch.verify_counts(report, trial)
    require(sum(counts["decisions"].values()) == len(reference["steps"]), "Reference decision count differs from consumed plan")
    require(code == 0 and report.get("model_calls") == 0
            and report.get("task_success") is True and not report.get("error"), "Reference goal failed")
    require(report.get("evaluation_status") == "ok"
            and report.get("task_check", {}).get("status") == "true"
            and report.get("termination_reason") == "agent_done" and report.get("agent_done") is True,
            "Reference terminal evaluation differs")
    require(report.get("reference_steps_consumed") == len(reference["steps"]), "Reference steps incomplete")
    require(report.get("session_cleanup", {}).get("status") == "ok", "Reference session cleanup failed")
    if mode == "takeover":
        require(report.get("takeover_status") == "VALID" and report.get("recovery_success") is True
                and report.get("resume_check", {}).get("status") == "true", "Reference recovery failed")
    else:
        require(report.get("takeover_status") == "NOT_APPLICABLE" and report.get("recovery_success") is None,
                "Normal reference unexpectedly contains takeover results")


def verify_restore(receipt, plan, trial=None):
    batch.verify_environment_task_context(receipt, plan, trial)
    environment = plan["environment"]
    if (receipt.get("passed") is not True or receipt.get("status") != "ok"
            or receipt.get("scope") != "environment_reset"
            or receipt.get("baseline_id") != environment["baseline_id"]
            or receipt.get("device_serial") != plan["device"]
            or receipt.get("needs_recovery") is not False or not receipt.get("generation")
            or receipt.get("verification_level") != environment.get("verification_level", "light")):
        raise EnvironmentError("Environment restore receipt does not match the planned baseline/device/verification")


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--baseline", type=Path, required=True)
    result.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    result.add_argument("--recipes", type=Path, default=ROOT / "resumebench/configs/recipes.yaml")
    result.add_argument("--output", type=Path, required=True)
    result.add_argument("--tasks", type=batch.positive, nargs="+", required=True)
    result.add_argument("--task-id-space", choices=("public", "legacy"), default="public",
                        help="Task selection uses public instance numbers by default; legacy selects stable task IDs")
    result.add_argument("--device", required=True)
    result.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    result.add_argument("--appium-url", default="http://127.0.0.1:4725")
    result.add_argument("--kinds", nargs="+", choices=["reference", "replay"], default=["reference", "replay"])
    result.add_argument("--replay-repetitions", type=batch.positive, default=3)
    result.add_argument("--validate-only", action="store_true")
    return result


def reference_path(context, trial):
    """Use the maintained preparation route, never a task-ID numeric heuristic."""
    module = adapter(context["recipe"]["adapter"])
    helper = Path(module.helper_path(trial["task_id"])).resolve()
    scripts = (ROOT / "scripts").resolve()
    require(helper.is_relative_to(scripts) and len(helper.relative_to(scripts).parts) == 2,
            "Preparation helper has no maintained App reference directory")
    path = helper.parent / "reference" / f'{trial["task_id"]}-{trial["mode"]}.json'
    require(path.is_file() and path.resolve().is_relative_to(helper.parent),
            f"Missing maintained reference plan for task {trial['task_id']} mode {trial['mode']}: {path}")
    from resumebench.agents.reference import validate_plan
    reference = batch.read_json(path)
    validate_plan(reference)
    require(reference["task_id"] == trial["task_id"] and reference["mode"] == trial["mode"]
            and reference.get("scenario_id") == trial["scenario_id"],
            "Reference plan belongs to another task, mode or scenario")
    return path.resolve()


def build_plan(args):
    """Only read local configuration; no directories, sessions or model calls."""
    require(len(set(args.kinds)) == len(args.kinds), "Duplicate acceptance kinds are not allowed")
    modes = (["no_takeover", "takeover"] if "reference" in args.kinds else [])
    if "replay" in args.kinds:
        modes.append("replay")
    task_ids = resolve_task_ids(args.tasks, args.task_id_space)
    formal_args = batch.parser().parse_args([
        "--tasks", *map(str, task_ids), "--task-id-space", "legacy", "--modes", *modes,
        "--repetitions", str(args.replay_repetitions if "replay" in args.kinds else 1),
        "--device", args.device, "--adb", args.adb, "--appium-url", args.appium_url,
        "--tasks-config", str(args.tasks_config.resolve()), "--recipes", str(args.recipes.resolve()),
        "--environment-baseline", str(args.baseline.resolve()), "--output-dir", str(args.output.resolve()),
        "--on-task-error", "stop", "--save-details",
    ])
    plan, contexts = batch.build_plan(formal_args)
    require(plan.get("schema_version") == 2 and plan.get("environment", {}).get("reset_policy") == "before_each_trial",
            "Engineering acceptance requires version 2 snapshot lifecycle recipes")
    plan["trials"] = [trial for trial in plan["trials"]
                      if trial["mode"] == "replay" or trial["repetition"] == 1]
    require(bool(plan["trials"]), "No engineering trials selected")
    plan.update(scope=SCOPE, agent="public_xml_reference", model_calls=0,
                engineering_kind="task_reference_and_replay", task_error_policy="stop",
                task_id_space="legacy", selection_id_space=args.task_id_space, numbering_version=NUMBERING_VERSION)
    extras = {Path(__file__).resolve(), ROOT / "scripts/run_resumebench_reference.py", NUMBERING_PATH, RETIRED_PATH}
    plan["instance_ids"] = [instance_id(tid) for tid in plan["task_ids"]]
    for trial in plan["trials"]:
        trial["instance_id"] = instance_id(trial["task_id"])
        trial["numbering_version"] = NUMBERING_VERSION
        trial["kind"] = "replay" if trial["mode"] == "replay" else "reference"
        trial["agent"] = "public_xml_reference" if trial["kind"] == "reference" else "none"
        if trial["kind"] == "reference":
            path = reference_path(contexts[trial["task_id"]], trial)
            extras.add(path)
            trial["reference_plan"] = str(path)
            stage = trial["stages"]["run"]
            stage["argv"] = [sys.executable, str(ROOT / "scripts/run_resumebench_reference.py"),
                "--plan", str(path), "--tasks-config", str(args.tasks_config.resolve()),
                "--device", args.device, "--adb", args.adb,
                "--appium-url", args.appium_url, "--output-dir", stage["output"]]
        else:
            # main.py's explicit replay branch never instantiates the selected
            # provider; omit the unused provider flag to make intent visible.
            argv = trial["stages"]["run"]["argv"]
            pos = argv.index("--agent")
            del argv[pos:pos + 2]
            require("--replay-takeover" in argv, "Replay command lost its no-model contract")
    existing = {source["path"] for source in plan["sources"]}
    plan["sources"].extend({"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}
                           for path in sorted(extras) if str(path.resolve()) not in existing)
    batch.verify_sources(plan)
    return plan, contexts


def run_plan(plan, contexts):
    out = Path(plan["directory"])
    out.mkdir(parents=True, exist_ok=False)
    batch.write_json(out / "plan.json", plan)
    summary = {"scope": SCOPE, "engineering_kind": "task_reference_and_replay", "model_calls": 0,
               "status": "RUNNING", "passed": False, "numbering_version": plan.get("numbering_version"),
               "task_id_space": "legacy", "selection_id_space": plan.get("selection_id_space", "legacy"), "trials": []}

    def save():
        try:
            batch.write_json(out / "summary.json", summary)
        except (OSError, KeyboardInterrupt) as exc:
            raise batch.EvidencePersistenceError("Cannot save engineering summary; preserve active trial") from exc

    def progress(item, phase):
        item["phase"] = phase
        save()
        print(json.dumps({"trial": item["id"], "phase": phase,
                          "completed": sum(t.get("passed") is True for t in summary["trials"]),
                          "total": len(plan["trials"])}), flush=True)

    phase = "environment_create"
    save()
    try:
        with batch.device_lock(plan["device"]) as lock_fd:
            batch.verify_sources(plan)
            manager = batch.create_environment(plan["environment"], lock_fd=lock_fd)
            for trial in plan["trials"]:
                item = {key: trial[key] for key in ("id", "task_id", "mode", "kind", "repetition")}
                item["instance_id"] = trial.get("instance_id")
                item["numbering_version"] = trial.get("numbering_version", plan.get("numbering_version"))
                item.update(passed=False, stages={}, model_calls=0)
                summary["trials"].append(item)
                begun = stage_active = fatal = False
                phase = "environment_restore"
                try:
                    progress(item, phase)
                    batch.verify_sources(plan)
                    batch.select_environment_task_context(manager, plan, trial)
                    item["restore"] = manager.restore(Path(trial["stages"]["environment_restore_before"]["output"]),
                        reason="task_engineering_acceptance",
                        verification_level=plan["environment"].get("verification_level", "light"))
                    verify_restore(item["restore"], plan, trial)
                    context = dict(contexts[trial["task_id"]])
                    context["device"] = plan["device"]
                    if trial["scenario_id"]:
                        context["suite"] = context["suites"][trial["scenario_id"]]
                    phase = "environment_begin"
                    item["initial_binding"] = manager.begin_trial(trial["id"], directory=out / trial["id"])
                    begun = True
                    for phase in ("prepare", "run"):
                        progress(item, phase)
                        batch.verify_sources(plan)
                        stage = fixture_stage(trial["stages"][phase], None) if phase == "prepare" else trial["stages"][phase]
                        if phase == "run":
                            manager.assert_manifest(item["binding"])
                            from resumebench.batch.calendar_date_binding import bind_run_stage
                            stage = bind_run_stage(stage, task=context["task"], checker=context["suite"].get("checks"),
                                device=plan["device"], manifest=item["binding"].get("manifest_path"),
                                manifest_sha256=item["binding"].get("manifest_sha256"))
                            manager.mark_running()
                        started = time.monotonic()
                        item["stages"][phase] = {"status": "RUNNING"}
                        stage_active = True
                        code = batch.execute_stage(stage, lock_fd=lock_fd)
                        stage_active = False
                        batch.verify_sources(plan)
                        path, report = batch.collect(stage)
                        record = item["stages"][phase]
                        record.update(status="COLLECTED", returncode=code, result=str(path), seconds=round(time.monotonic() - started, 3))
                        if phase == "prepare":
                            module = adapter(stage["lifecycle"]["adapter"])
                            observed_device = report.get("device", report.get("environment", {}).get("serial"))
                            require(observed_device in (None, plan["device"]), "Preparation belongs to another device")
                            record["verification"] = module.verify_stage(path, report, code, task=context["task"],
                                suite=context["suite"], state=stage["lifecycle"]["state"], phase="prepare")
                            phase = "environment_binding"
                            receipt_reader = getattr(module, "extract_preparation_receipt", None)
                            prepared_evidence = (receipt_reader(report) if callable(receipt_reader)
                                                 else module.extract_manifest(report))
                            require(bool(prepared_evidence), "Preparation lacks fresh task evidence")
                            item["binding"] = manager.mark_prepared(Path(prepared_evidence).resolve())
                            manager.assert_manifest(item["binding"])
                        elif trial["kind"] == "replay":
                            record["verification"] = batch.verify_run(path, report, code, trial, context)
                            require(code == 0 and report.get("takeover_status") == "VALID", "Replay failed")
                        else:
                            verify_reference(path, report, code, trial, context)
                        if "reference_steps_consumed" in report:
                            item["decisions"] = report["reference_steps_consumed"]
                        if "task_success" in report:
                            item.update({key: report.get(key) for key in ("task_success", "takeover_status", "recovery_success", "counts")})
                        record["status"] = "VERIFIED"
                    batch.verify_sources(plan)
                    item["passed"] = True
                except BaseException as exc:
                    fatal = stage_active or phase.startswith("environment_") or isinstance(exc, FATAL)
                    item.update(passed=False, failed_phase=phase,
                                error={"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()})
                    if phase in item["stages"]:
                        item["stages"][phase]["status"] = "FAILED"
                    summary["status"] = "STOPPED" if fatal else "FAILED"
                # A host persistence failure here is fatal and bypasses sealing.
                save()
                if begun and not stage_active and not fatal:
                    phase = "environment_seal"
                    batch.verify_sources(plan)
                    trial_dir = out / trial["id"]
                    batch.write_json(trial_dir / "result.json", item)
                    seal = manager.seal_result(item, evidence_paths=[trial_dir])
                    # Keep only a seal pointer in the mutable top-level summary.
                    item["seal"] = seal["path"]
                    save()
                elif begun:
                    item["seal_deferred"] = "Fatal controller/source/host/environment error; preserve active trial for explicit recovery"
                    save()
                progress(item, "PASSED" if item["passed"] else "FAILED")
                if not item["passed"]:
                    break
            if len(summary["trials"]) == len(plan["trials"]) and all(item["passed"] for item in summary["trials"]):
                summary.update(status="COMPLETE", passed=True)
            save()
    except BaseException as exc:
        if summary["trials"]:
            summary["trials"][-1].update(passed=False, failed_phase=phase,
                fatal_error={"type": type(exc).__name__, "message": str(exc)})
        summary.update(status="STOPPED", passed=False,
                       error={"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()})
        save()
    print(json.dumps({"status": summary["status"], "passed": summary["passed"],
                      "directory": str(out), "model_calls": 0}), flush=True)
    return 0 if summary["passed"] else 2 if summary["status"] == "STOPPED" else 1


def main(argv=None):
    args = parser().parse_args(argv)
    plan, contexts = build_plan(args)
    if args.validate_only:
        print(json.dumps({"configuration": "valid", "scope": SCOPE, "trials": len(plan["trials"]),
                          "task_ids": plan["task_ids"], "instance_ids": plan.get("instance_ids"),
                          "numbering_version": plan.get("numbering_version"), "task_id_space": "legacy",
                          "selection_id_space": args.task_id_space, "model_calls": 0,
                          "kinds": {kind: sum(t["kind"] == kind for t in plan["trials"])
                                    for kind in ("reference", "replay")}}))
        return 0
    return run_plan(plan, contexts)


if __name__ == "__main__":
    raise SystemExit(main())
