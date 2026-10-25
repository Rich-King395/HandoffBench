#!/usr/bin/env python3
"""Run one prepared, deterministic reference path without any model SDK.

Preparation and business cleanup remain explicit external operations.
Outputs default to artifacts/reference-validation, never the model score root.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.core.config import load_suite
from resumebench.core.budgets import DEFAULT_AGENT_DECISIONS, decision_budget
from resumebench.agents.reference import ReferenceAgent
from resumebench.paths import SCHEMA_DIR, python_sources
from resumebench.core.numbering import NUMBERING_PATH, NUMBERING_VERSION, instance_id


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True,
                        help="Maintained reference plan whose task_id is the stable fixture identity")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/reference-validation")
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--max-decisions", type=int, default=DEFAULT_AGENT_DECISIONS,
                        help=f"Shared Agent decision budget (positive integer, default {DEFAULT_AGENT_DECISIONS})")
    parser.add_argument("--calendar-preparation-manifest", type=Path)
    parser.add_argument("--calendar-preparation-sha256")
    args = parser.parse_args(argv)
    decision_budget(args.max_decisions, "--max-decisions")
    plan_bytes = args.plan.read_bytes()
    plan = json.loads(plan_bytes)
    agent = ReferenceAgent(plan)
    include_system_windows = plan.get("include_system_windows", False)
    observation_profile = "public_ui_all_windows" if include_system_windows else "public_ui_active_window"
    suite = load_suite(args.tasks_config, mode=plan["mode"], scenario_id=plan.get("scenario_id"))
    tasks = [t for t in suite["tasks"] if t["id"] == plan["task_id"]]
    if len(tasks) != 1 or (suite["scenario"] and suite["scenario"]["task_id"] != plan["task_id"]):
        raise ValueError("Reference task and scenario do not match")
    numbering = {"instance_id": instance_id(plan["task_id"]),
                 "numbering_version": NUMBERING_VERSION, "task_id_space": "legacy"}
    prepared_calendar_date = None
    if (args.calendar_preparation_manifest is None) != (args.calendar_preparation_sha256 is None):
        raise ValueError("Calendar preparation manifest and SHA256 must be supplied together")
    if args.calendar_preparation_manifest is not None:
        from resumebench.batch.calendar_date_binding import requires_prepared_date, load_prepared_date
        if not requires_prepared_date(tasks[0], suite["checks"]):
            raise ValueError("Calendar preparation binding requires a D+1 Calendar task")
        prepared_calendar_date = load_prepared_date(args.calendar_preparation_manifest,
            args.calendar_preparation_sha256, task_id=plan["task_id"], device=args.device)
    if args.validate_only:
        print(json.dumps({"configuration": "valid", "scope": agent.descriptor["scope"],
                          "task_id": plan["task_id"], "reference_decisions": len(plan["steps"]), "model_calls": 0,
                          "max_decisions": args.max_decisions,
                          **numbering,
                          "observation_profile": observation_profile}))
        return 0
    from resumebench.devices.appium import AppiumDevice
    from resumebench.core.runner import run_task
    task = tasks[0]
    run_dir = args.output_dir.resolve() / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + uuid.uuid4().hex[:8])
    source_paths = [*suite["config_paths"], NUMBERING_PATH, __file__, *python_sources(),
                    *sorted(SCHEMA_DIR.rglob("*.json"))]
    sources = [{"path": str(Path(p).resolve()), "sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest()}
               for p in source_paths]
    metadata = {"scope": agent.descriptor["scope"], "agent": agent.descriptor,
                **numbering,
                "model_calls": 0, "plan": plan, "plan_sha256": hashlib.sha256(plan_bytes).hexdigest(),
                "sources": sources, "observation_profile": observation_profile}
    if prepared_calendar_date is not None:
        metadata["calendar_preparation"] = {"manifest": str(args.calendar_preparation_manifest),
                                             "sha256": args.calendar_preparation_sha256}
    device = AppiumDevice(args.device, appium_url=args.appium_url, adb_path=args.adb,
                          width=task["environment"]["width"], height=task["environment"]["height"],
                          include_system_windows=include_system_windows)
    result = None
    cleanup_error = None
    try:
        result = run_task(task=task, mode=plan["mode"], device=device, agent=agent, checker=suite["checks"],
                          run_dir=run_dir, scenario=suite["scenario"], flow=suite["flow"],
                          max_decisions=args.max_decisions, metadata=metadata, preflight=True,
                          **({"prepared_calendar_date": prepared_calendar_date} if prepared_calendar_date is not None else {}))
    finally:
        try:
            device.close()
        except Exception as exc:
            cleanup_error = {"type": type(exc).__name__, "message": str(exc)}
        if result is not None:
            result.update(scope=agent.descriptor["scope"], model_calls=0,
                          **numbering,
                          reference_steps_consumed=agent.index,
                          session_cleanup={"status": "error" if cleanup_error else "ok", "error": cleanup_error})
            (run_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    if result is None:
        return 2
    print(json.dumps(result, ensure_ascii=False))
    passed = result["task_success"] is True and agent.index == len(plan["steps"])
    if plan["mode"] == "takeover":
        passed = passed and result["takeover_status"] == "VALID" and result["recovery_success"] is True
    return 0 if passed and not cleanup_error else 1


if __name__ == "__main__":
    raise SystemExit(main())
