"""Run one audited App fixture stage for serial ResumeBench batches.

This command only prepares/restores fixtures; it never invokes a GUI model.
Private observations stay in this stage's output and never become Agent input.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch import lifecycle_apps as lifecycle


def write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--task-id", type=int, choices=sorted(lifecycle.TASK_IDS), required=True)
    result.add_argument("--phase", choices=("prepare", "cleanup"), required=True)
    result.add_argument("--state", choices=("baseline", "entry", "checkpoint", "clean"), default="baseline")
    result.add_argument("--scenario")
    owner = result.add_mutually_exclusive_group(required=True)
    owner.add_argument("--manifest", type=Path)
    owner.add_argument("--initialize", action="store_true")
    result.add_argument("--device", required=True)
    result.add_argument("--adb", required=True)
    result.add_argument("--appium-url", default="http://127.0.0.1:4723")
    result.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    result.add_argument("--output-dir", type=Path, required=True)
    return result


def run_child(args, report, *, state, manifest, initialize, index):
    output = args.output_dir / f"child-{index:02d}"
    argv, actual_state = lifecycle.helper_command(args.task_id, state=state, scenario_id=args.scenario,
        manifest=manifest, initialize=initialize, device=args.device, adb=args.adb,
        appium_url=args.appium_url, tasks_config=args.tasks_config, output=output, python=sys.executable)
    child = {"argv": argv, "output": str(output), "state": actual_state, "returncode": None}
    report["children"].append(child)
    # No shell and no subprocess stdout forwarding: the parent sees one receipt.
    with (args.output_dir / f"child-{index:02d}.stdout.log").open("w") as stdout, (
            args.output_dir / f"child-{index:02d}.stderr.log").open("w") as stderr:
        process = subprocess.run(argv, cwd=ROOT, stdout=stdout, stderr=stderr, timeout=420, check=False)
    child["returncode"] = process.returncode
    path, receipt = lifecycle.child_report(output)
    child["result"] = str(path)
    # Retain even a failed child's claim as evidence, never treat it as reusable
    # ownership unless all stage checks subsequently succeed.
    report["fixture_manifest"] = lifecycle.extract_manifest(receipt)
    lifecycle.validate_child(receipt, process.returncode, args.task_id, actual_state)
    owner = Path(report["fixture_manifest"])
    if owner.is_symlink() or not owner.is_file():
        raise lifecycle.LifecycleError("Successful preparation did not retain its original ownership manifest")
    return report["fixture_manifest"]


def audit(args, report, task, suite, *, state):
    from resumebench.core.runner import RunRecorder
    from resumebench.devices.appium import AppiumDevice
    from resumebench.core.instances import get_instance
    record = get_instance(task["id"])
    extra = ({"task_app": task["app"], "task_id": task["id"]}
             if record and task["app"] in {"org.tasks", "org.wikipedia"}
             and record["parameters"].get("takeover_variant") in
             {"additional_note", "additional_description"} else {})
    recorder = RunRecorder(args.output_dir / "audit", **extra)
    device = None
    try:
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=task["environment"]["width"], height=task["environment"]["height"])
        report["environment"] = device.preflight(task, deadline=time.monotonic() + 120)
        capture = recorder.capture(device, actor="evaluator", phase="preflight", deadline=time.monotonic() + 120)
        scenario = suite.get("scenario") if state != "baseline" else None
        name = (scenario.get("replay_initial_check") if scenario else None) or task["preparation"]["initial_check"]
        evidence = recorder.verification_evidence(device, suite["checks"], [name], capture, phase="preflight")
        path = args.output_dir / "audit-state.json"
        write(path, evidence)
        report["audit_state"] = str(path)
        report["audit"] = lifecycle.audit_verdict(task, suite, evidence, entry=state != "baseline")
        if not report["audit"]["passed"]:
            raise lifecycle.LifecycleError("Independent lifecycle audit failed its stored/UI checks")
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__, "message": str(exc)}
                raise


def run(args):
    from resumebench.core.config import load_suite
    lifecycle._validate(args.task_id, args.phase, args.state, args.scenario)
    if args.phase == "cleanup" and args.initialize:
        raise lifecycle.LifecycleError("Cleanup requires the original ownership manifest")
    args.output_dir = args.output_dir.resolve()
    args.output_dir.mkdir(parents=True, exist_ok=False)
    report = {"scope": lifecycle.SCOPE, "task_id": args.task_id, "phase": args.phase,
              "scenario_id": args.scenario, "requested_state": args.state,
              "effective_state": "baseline" if args.phase == "cleanup" else args.state,
              "model_calls": 0, "passed": False, "children": [],
              "started_at": datetime.now(timezone.utc).isoformat()}
    try:
        manifest = args.manifest
        if manifest is not None:
            if manifest.is_symlink() or not manifest.is_file():
                raise lifecycle.LifecycleError("Original manifest must be an existing regular file")
            manifest = str(manifest.resolve())
        suite = load_suite(args.tasks_config, mode="takeover" if args.scenario else "no_takeover",
                           scenario_id=args.scenario)
        task = next((task for task in suite["tasks"] if task["id"] == args.task_id), None)
        if task is None or (args.scenario and suite["scenario"]["task_id"] != args.task_id):
            raise lifecycle.LifecycleError("Task/scenario does not match the registered contract")
        configuration = args.output_dir / "configuration.json"
        write(configuration, {"task": task, "checks": suite["checks"].config, "scenario": suite.get("scenario")})
        report["configuration"] = str(configuration)
        state = report["effective_state"]
        # Rollback helpers intentionally require existing ownership. Seed a
        # baseline first on a new device; never invent already-made progress.
        if manifest is None and state != "baseline" and args.scenario == lifecycle.ROLLBACK.get(args.task_id):
            manifest = run_child(args, report, state="baseline", manifest=None, initialize=True, index=0)
        manifest = run_child(args, report, state=state, manifest=manifest,
                             initialize=manifest is None, index=len(report["children"]))
        report["fixture_manifest"] = manifest
        audit(args, report, task, suite, state=state)
        report["baseline_restored"] = state == "baseline"
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        write(args.output_dir / "result.json", report)
    return report


def main(argv=None):
    args = parser().parse_args(argv)
    report = run(args)
    print(json.dumps({"directory": str(args.output_dir), "passed": report["passed"],
                      "task_id": args.task_id, "fixture_manifest": report.get("fixture_manifest"),
                      "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
