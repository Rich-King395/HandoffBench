"""CLI integration; config validation is completely offline and model-free."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

from resumebench.core.config import ConfigError, load_suite
from resumebench.core.budgets import BUDGET_POLICY, MAX_AGENT_DECISIONS, resolve_budgets
from resumebench.core.numbering import (
    NUMBERING_PATH, NUMBERING_VERSION, instance_id, resolve_task_id,
)
from .paths import CONFIG_DIR, PROJECT_ROOT, SCHEMA_DIR, experiment_name, python_sources


ROOT = PROJECT_ROOT


def add_arguments(parser):
    parser.add_argument("--device", help="Device serial (optional when exactly one device is connected)")
    parser.add_argument("--width", type=int, help="Screen width (defaults to calibrated task environment)")
    parser.add_argument("--height", type=int, help="Screen height (defaults to calibrated task environment)")
    parser.add_argument("--start-id", type=int, help="First public instance number (inclusive)")
    parser.add_argument("--end-id", type=int, help="Last public instance number (inclusive)")
    parser.add_argument("--task-id-space", choices=("public", "legacy"), default="public",
                        help="Numbering used by --start-id/--end-id (default public); legacy uses internal task IDs")
    parser.add_argument("--mode", choices=["no_takeover", "takeover"], required=True,
                        help="Run without user takeover, or with a named takeover scenario")
    parser.add_argument("--agent", choices=["qwen", "deepseek", "ui_voyager"], default=None,
                        help="ResumeBench GUI Agent provider (default qwen)")
    parser.add_argument("--tasks-config", type=Path, help="Independent ResumeBench task registry")
    parser.add_argument("--takeover-config", type=Path, help="ResumeBench scenarios YAML (takeover only)")
    parser.add_argument("--scenario", help="Named task-specific user takeover")
    parser.add_argument("--max-decisions", type=int,
                        help="Shared total Agent decision budget in either mode (default and maximum 20)")
    parser.add_argument("--prefix-max-decisions", type=int, help="Prefix phase cap within the shared total (1-20)")
    parser.add_argument("--resume-max-decisions", type=int, help="Resume phase cap within the shared total (1-20)")
    parser.add_argument("--validate-only", action="store_true", help="Validate configs offline without ADB or model")
    parser.add_argument("--check-device", action="store_true", help="Read-only environment/initial-page check; no Agent")
    parser.add_argument("--adb", default=None, help="ADB executable path (or ADB_PATH environment variable)")
    parser.add_argument("--output-dir", type=Path,
                        help="Parent for unique task runs (default results/<provider>_<mode>_<N>tasks_<id>)")
    parser.add_argument("--appium-url", help="Appium server for both modes (default http://127.0.0.1:4723)")
    parser.add_argument("--replay-takeover", action="store_true",
                        help="Run only the selected flow from its entry; no Agent or model")
    parser.add_argument("--calendar-preparation-manifest", type=Path,
                        help="Verified Calendar owner receipt; otherwise standalone dates freeze at run preflight")
    parser.add_argument("--calendar-preparation-sha256", help="SHA256 of the Calendar owner receipt")
    parser.add_argument("--prepare-replay-entry", action="store_true",
                        help="Prepare supported Amazon entry in the replay session (engineering replay only)")


def build_parser():
    parser = argparse.ArgumentParser(description="ResumeBench Android GUI Agent evaluation")
    add_arguments(parser)
    return parser


def select_tasks(tasks, start_id, end_id):
    ids = [task["id"] for task in tasks]
    if start_id is not None and start_id not in ids:
        raise ValueError(f"Unknown start task ID: {start_id}")
    if end_id is not None and end_id not in ids:
        raise ValueError(f"Unknown end task ID: {end_id}")
    start = ids.index(start_id) if start_id is not None else 0
    end = ids.index(end_id) if end_id is not None else len(tasks) - 1
    if start > end:
        raise ValueError("Start task occurs after end task")
    return tasks[start:end + 1]


def connected_device(adb_path):
    completed = subprocess.run([adb_path, "devices"], capture_output=True, text=True, check=True, timeout=15)
    devices = [parts[0] for line in completed.stdout.splitlines()
               if len(parts := line.split()) >= 2 and parts[1] == "device"]
    if len(devices) != 1:
        raise ValueError("Specify --device when exactly one connected device cannot be selected")
    return devices[0]


def provenance(paths):
    names = list(paths) + [ROOT / "main.py", NUMBERING_PATH]
    names += python_sources()
    names += sorted(SCHEMA_DIR.rglob("*.json"))
    prompts = ROOT / "resumebench/models/prompts"
    names += [prompts / name for name in ("ui_voyager_qwen3vl_instruct.md",
                                         "UI_VOYAGER_LICENSE", "ui_voyager_source.json")]
    return [{"path": str(Path(path).resolve()), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}
            for path in dict.fromkeys(map(str, names))]


def main(args, parser):
    try:
        agent_name = getattr(args, "agent", None) or "qwen"
        if agent_name not in {"qwen", "deepseek", "ui_voyager"}:
            raise ValueError("Unknown GUI Agent provider")
        if args.validate_only and args.check_device:
            raise ValueError("Choose either offline --validate-only or live --check-device")
        if args.replay_takeover and (args.validate_only or args.check_device):
            raise ValueError("--replay-takeover cannot be combined with validation-only flags")
        prepare_replay_entry = getattr(args, "prepare_replay_entry", False)
        if prepare_replay_entry and not args.replay_takeover:
            raise ValueError("--prepare-replay-entry requires --replay-takeover")
        if args.mode == "no_takeover":
            if any(value is not None for value in (args.scenario, args.takeover_config,
                                                   args.prefix_max_decisions, args.resume_max_decisions)) or args.replay_takeover:
                raise ValueError("no_takeover does not accept takeover settings")
        suite = load_suite(args.tasks_config or CONFIG_DIR / "tasks.json", mode=args.mode,
                           scenario_id=args.scenario, takeover_path=args.takeover_config)
        budgets = resolve_budgets(args.mode, scenario=suite["scenario"],
                                  max_decisions=MAX_AGENT_DECISIONS if args.max_decisions is None else args.max_decisions,
                                  prefix_max_decisions=args.prefix_max_decisions,
                                  resume_max_decisions=args.resume_max_decisions)
        id_space = getattr(args, "task_id_space", "public")
        start_id = resolve_task_id(args.start_id, id_space) if args.start_id is not None else None
        end_id = resolve_task_id(args.end_id, id_space) if args.end_id is not None else None
        available_tasks = suite["tasks"]
        if id_space == "public":
            available_tasks = sorted(available_tasks,
                                     key=lambda task: (instance_id(task["id"]) is None,
                                                       instance_id(task["id"]) or task["id"]))
        tasks = select_tasks(available_tasks, start_id, end_id)
        if args.mode == "takeover":
            selected_id = suite["scenario"]["task_id"]
            if args.start_id is None and args.end_id is None:
                tasks = [task for task in tasks if task["id"] == selected_id]
            if [task["id"] for task in tasks] != [selected_id]:
                raise ValueError("Takeover selection must contain only the scenario's task")
        public_ids = [instance_id(task["id"]) for task in tasks]
        if id_space == "public" and any(number is None for number in public_ids):
            raise ValueError("Selected custom task has no public instance number; use --task-id-space legacy")
        if prepare_replay_entry:
            from resumebench.batch import online
            if (len(tasks) != 1 or tasks[0]["id"] not in online.IN_SESSION_REPLAY_TASK_IDS
                    or tasks[0]["app"] != online.PACKAGES["amazon"]):
                raise ValueError("--prepare-replay-entry is only supported for declared Amazon replay tasks")
        calendar_manifest = getattr(args, "calendar_preparation_manifest", None)
        calendar_digest = getattr(args, "calendar_preparation_sha256", None)
        if (calendar_manifest is None) != (calendar_digest is None):
            raise ValueError("Calendar preparation manifest and SHA256 must be supplied together")
        if calendar_manifest is not None:
            from resumebench.batch.calendar_date_binding import requires_prepared_date
            if len(tasks) != 1 or not requires_prepared_date(tasks[0], suite["checks"]):
                raise ValueError("Calendar preparation binding requires one D+1 Calendar task")
        for task in tasks:
            for cli_value, field in [(args.width, "width"), (args.height, "height")]:
                if cli_value is not None and cli_value != task["environment"][field]:
                    raise ValueError(f"--{field} conflicts with calibrated task {task['id']} environment")
        print(json.dumps({"mode": args.mode, "agent": agent_name, "task_ids": [t["id"] for t in tasks],
                          "task_id_space": "legacy", "selection_id_space": id_space,
                          "instance_ids": public_ids, "numbering_version": NUMBERING_VERSION,
                          "scenario": suite["scenario"]["id"] if suite["scenario"] else None,
                          "configuration": "valid", "device_checked": False,
                          "budgets": budgets, "budget_policy": BUDGET_POLICY}, ensure_ascii=False))
        if args.validate_only:
            return 0
        # Neither module below is imported by offline configuration validation.
        from resumebench.devices.android import AndroidDevice
        from resumebench.core.runner import run_task
        agent = None
        if not args.check_device and not args.replay_takeover:
            if agent_name == "deepseek":
                from resumebench.agents.deepseek import DeepSeekAgent
                agent = DeepSeekAgent()
            elif agent_name == "ui_voyager":
                from resumebench.agents.ui_voyager import UIVoyagerAgent
                agent = UIVoyagerAgent()
            else:
                from resumebench.agents.qwen import QwenAgent
                agent = QwenAgent()
            agent.validate_configuration()
        adb_path = args.adb or os.environ.get("ADB_PATH", "adb")
        serial = args.device or connected_device(adb_path)
        prepared_calendar_date = None
        if calendar_manifest is not None:
            from resumebench.batch.calendar_date_binding import load_prepared_date
            prepared_calendar_date = load_prepared_date(calendar_manifest, calendar_digest,
                                                       task_id=tasks[0]["id"], device=serial)
        if args.output_dir is not None:
            output = args.output_dir.resolve()
        else:
            experiment_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + uuid.uuid4().hex[:8]
            output_mode = "check_device" if args.check_device else "replay" if args.replay_takeover else args.mode
            output = (ROOT / "results" / experiment_name(
                agent_name, [output_mode], [task["id"] for task in tasks], run_id=experiment_id)).resolve()
        sources = list(suite["config_paths"])
        if prepare_replay_entry:
            sources.extend(online.source_paths())
        metadata = {"python": sys.version, "sources": provenance(sources),
                    "agent": agent.descriptor if agent else None,
                    "scope": ("preflight_only" if args.check_device else
                              "takeover_replay_only" if args.replay_takeover else "agent_evaluation")}
        failed = False
        for task in tasks:
            run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + uuid.uuid4().hex[:8]
            backend = AndroidDevice
            options = {}
            needs_ui_evidence = "maps_preferences" in suite["checks"].required_evidence(
                [task["preparation"]["initial_check"], task["rule_key"]])
            if not args.check_device or needs_ui_evidence:
                from resumebench.devices.appium import AppiumDevice
                backend = AppiumDevice
                options["appium_url"] = args.appium_url or "http://127.0.0.1:4723"
            device = backend(serial, adb_path=adb_path, width=task["environment"]["width"],
                             height=task["environment"]["height"], **options)
            cleanup_error = None
            result = None
            replay_options = {}
            if prepared_calendar_date is not None:
                replay_options["prepared_calendar_date"] = prepared_calendar_date
                metadata["calendar_preparation"] = {"manifest": str(calendar_manifest), "sha256": calendar_digest}
            if prepare_replay_entry:
                from scripts.amazon.prepare import prepare_in_session
                def prepare_entry(same_device, directory):
                    report = prepare_in_session(same_device, task, suite["checks"],
                                                suite["flow"]["locators"], directory, state="entry")
                    online.verify_stage(directory / "result.json", report, 0, task=task, suite=suite,
                                        state="entry", phase="prepare", retained_session=True)
                    if (report["device"] != same_device.serial
                            or report["session_id"] != same_device._driver.session_id):
                        raise ValueError("Replay preparation changed the active device/session")
                    return report
                replay_options["replay_preparer"] = prepare_entry
                metadata["replay_preparation"] = "in_session"
            try:
                result = run_task(task=task, mode=args.mode, device=device, agent=agent,
                              checker=suite["checks"], run_dir=output / run_id,
                              scenario=suite["scenario"], flow=suite["flow"],
                              max_decisions=budgets["task"],
                              prefix_max_decisions=budgets["prefix"],
                              resume_max_decisions=budgets["resume"],
                              metadata=metadata, preflight=True, preflight_only=args.check_device,
                              takeover_only=args.replay_takeover, **replay_options)
            finally:
                if hasattr(device, "close"):
                    try:
                        device.close()
                    except Exception as exc:
                        cleanup_error = {"type": type(exc).__name__, "message": str(exc)}
                    if result is not None:
                        cleanup = {"status": "error" if cleanup_error else "ok", "error": cleanup_error}
                        result["session_cleanup"] = cleanup
                        directory = Path(result["run_dir"])
                        (directory / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
                        with (directory / "events.jsonl").open("a") as stream:
                            stream.write(json.dumps({"at": datetime.now(timezone.utc).isoformat(),
                                "actor": "evaluator", "phase": "cleanup", "event": "session_cleanup", "data": cleanup}) + "\n")
            if cleanup_error:
                print(json.dumps({"session_cleanup_error": cleanup_error}, ensure_ascii=False))
            summary = {key: result[key] for key in ("run_dir", "task_id", "termination_reason",
                                                    "task_success", "takeover_status", "recovery_success")}
            summary.update({key: result[key] for key in ("instance_id", "numbering_version", "task_id_space")
                            if key in result})
            print(json.dumps(summary, ensure_ascii=False))
            if result.get("error"):
                print(json.dumps({"error": result["error"], "preparation": task["preparation"]["instructions"]},
                                 ensure_ascii=False))
            success = (result["termination_reason"] == "preflight_only" if args.check_device else
                       result["takeover_status"] == "VALID" if args.replay_takeover else
                       result["recovery_success"] is True if args.mode == "takeover" else
                       result["task_success"] is True)
            failed = failed or not success or cleanup_error is not None
        return 1 if failed else 0
    except (ConfigError, ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
