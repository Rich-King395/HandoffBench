"""CLI integration; config validation is completely offline and model-free."""

import argparse
from contextlib import nullcontext
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from resumebench.core.config import ConfigError, load_suite
from resumebench.core.budgets import (
    BUDGET_POLICY, DEFAULT_AGENT_DECISIONS,
    resolve_budgets,
)
from resumebench.core.numbering import (
    NUMBERING_PATH, NUMBERING_VERSION, RETIRED_PATH, ensure_active_task_ids,
    instance_id, resolve_task_id, retired_instances,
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
    parser.add_argument("--agent", choices=["qwen", "deepseek", "openai", "claude", "ui_voyager", "ui_venus", "openmobile", "mai_gym", "phonebuddy", "gui_owl", "holo", "qwen35", "lfm25_vl"], default=None,
                        help="ResumeBench GUI Agent provider (default qwen)")
    parser.add_argument("--tasks-config", type=Path, help="Independent ResumeBench task registry")
    parser.add_argument("--takeover-config", type=Path, help="ResumeBench scenarios YAML (takeover only)")
    parser.add_argument("--scenario", help="Named task-specific user takeover")
    parser.add_argument("--max-decisions", type=int,
                        help=f"Shared total Agent decision budget in either mode (positive integer, default {DEFAULT_AGENT_DECISIONS})")
    parser.add_argument("--prefix-max-decisions", type=int,
                        help="Deprecated compatibility option; takeover phases now use only --max-decisions")
    parser.add_argument("--resume-max-decisions", type=int,
                        help="Deprecated compatibility option; takeover phases now use only --max-decisions")
    parser.add_argument("--validate-only", action="store_true", help="Validate configs offline without ADB or model")
    parser.add_argument("--check-device", action="store_true", help="Read-only environment/initial-page check; no Agent")
    parser.add_argument("--adb", default=None, help="ADB executable path (or ADB_PATH environment variable)")
    parser.add_argument("--output-dir", type=Path,
                        help="Experiment directory; with --save-details, parent for unique task runs")
    parser.add_argument("--save-details", action="store_true",
                        help="Keep per-step screenshots, model replies and run files; default saves five summary files. "
                             "--check-device and --replay-takeover always keep engineering details")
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


def select_active_tasks(tasks, start_id, end_id):
    """Select an inclusive registry range even when a bound is now retired."""
    retired = retired_instances()
    if start_id is not None and start_id == end_id:
        ensure_active_task_ids([start_id])
    available = [task for task in tasks if task["id"] not in retired]
    # Restore only retired boundary markers at their frozen registry positions.
    # Active subset bounds still must exist in the supplied suite, as before.
    for bound in dict.fromkeys((start_id, end_id)):
        if bound in retired:
            number = retired[bound]["instance_id"]
            position = next((index for index, task in enumerate(available)
                             if (instance_id(task["id"]) or 0) > number), len(available))
            available.insert(position, {"id": bound})
    selected = [task for task in select_tasks(available, start_id, end_id)
                if task["id"] not in retired]
    if not selected:
        raise ValueError("Selected range contains no active tasks")
    return selected


def connected_device(adb_path):
    completed = subprocess.run([adb_path, "devices"], capture_output=True, text=True, check=True, timeout=15)
    devices = [parts[0] for line in completed.stdout.splitlines()
               if len(parts := line.split()) >= 2 and parts[1] == "device"]
    if len(devices) != 1:
        raise ValueError("Specify --device when exactly one connected device cannot be selected")
    return devices[0]


def provenance(paths):
    names = list(paths) + [ROOT / "main.py", NUMBERING_PATH, RETIRED_PATH]
    names += python_sources()
    names += sorted(SCHEMA_DIR.rglob("*.json"))
    prompts = ROOT / "resumebench/models/prompts"
    names += [prompts / name for name in ("ui_voyager_qwen3vl_instruct.md",
                                         "UI_VOYAGER_LICENSE", "ui_voyager_source.json",
                                         "gui_owl_mobile_use.txt", "GUI_OWL_LICENSE", "gui_owl_source.json",
                                         "holo_mobile_system.txt", "holo_tools.json", "holo_source.json",
                                         "ui_venus_2_system.txt", "ui_venus_2_source.json",
                                         "openmobile_2_system.txt", "openmobile_2_source.json",
                                         "mai_gym_mobile_use_windows_wise_system.j2", "mai_gym_source.json")]
    return [{"path": str(Path(path).resolve()), "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest()}
            for path in dict.fromkeys(map(str, names))]



class _CompactResults:
    """Persist aggregate scores before removing this invocation's raw evidence."""

    def __init__(self, output, tasks, args, serial, metadata, budgets, scenario):
        from resumebench.core.instances import instance_metadata
        from resumebench.core.numbering import numbering_metadata

        self.output = output
        self.work_parent = ROOT / ".runtime/result-work"
        identity = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + uuid.uuid4().hex[:8]
        self.directory = self.work_parent / identity
        self.agent = deepcopy(metadata["agent"])
        self.plan = {"schema_version": 2, "batch_id": identity, "created_at": self.now(),
                     "directory": str(output), "device": serial, "agent": getattr(args, "agent", None) or "qwen",
                     "task_ids": [task["id"] for task in tasks],
                     "instance_ids": [instance_id(task["id"]) for task in tasks],
                     "task_id_space": "legacy", "selection_id_space": getattr(args, "task_id_space", "public"),
                     "numbering_version": NUMBERING_VERSION, "budget_policy": BUDGET_POLICY,
                     "execution": "direct_serial_no_retry", "result_retention": "compact",
                     "sources": deepcopy(metadata["sources"]), "trials": []}
        takeover_types = []
        if scenario:
            from resumebench.core.config import _read
            recipes = Path(args.tasks_config or CONFIG_DIR / "tasks.json").parent / "recipes.yaml"
            if recipes.is_file():
                # Classification belongs to recipes, not inferred from Agent behavior.
                registry = _read(recipes)
                for recipe in registry.get("recipes", []):
                    if recipe.get("task_id") == scenario["task_id"]:
                        takeover_types = next((deepcopy(row.get("takeover_type", []))
                            for row in recipe.get("scenarios", []) if row.get("id") == scenario["id"]), [])
                self.plan["sources"].append({"path": str(recipes.resolve()),
                    "sha256": hashlib.sha256(recipes.read_bytes()).hexdigest()})
        for index, task in enumerate(tasks):
            numbering = numbering_metadata(task["id"])
            display = numbering.get("instance_id", task["id"])
            self.plan["trials"].append({
                "id": f"{index:04d}_{display}_{args.mode}_1", "task_id": task["id"],
                **numbering, "app": task["app"], "mode": args.mode, "agent": self.agent,
                "scope": "agent_evaluation", "scenario_id": scenario["id"] if scenario else None,
                "takeover_type": deepcopy(takeover_types),
                "repetition": 1, "budgets": dict(budgets), "instance": instance_metadata(task["id"]),
            })
        self.summary = {"schema_version": 2, "batch_id": identity, "agent": self.agent,
                        "result_retention": "compact", "status": "RUNNING", "trials": [
                            {"id": trial["id"], "status": "NOT_RUN", "stages": {}}
                            for trial in self.plan["trials"]]}
        self.active = None
        self.persistence_failed = False

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    def publish(self):
        from resumebench.batch.retention import publish_compact
        try:
            return publish_compact(self.output, self.plan, self.summary)
        except BaseException:
            # Keep the raw evidence if any durable report update failed.
            self.persistence_failed = True
            raise

    def __enter__(self):
        if self.output.exists() and (not self.output.is_dir() or any(self.output.iterdir())):
            raise ValueError("Compact --output-dir must be a new or empty experiment directory")
        self.output.mkdir(parents=True, exist_ok=True)
        self.directory.mkdir(parents=True, exist_ok=False)
        self.started = time.monotonic()
        self.summary["started_at"] = self.now()
        self.publish()
        return self

    def start_trial(self, index):
        self.active = self.summary["trials"][index]
        self.active.update(status="RUNNING", phase="run", started_at=self.now())
        self.trial_started = time.monotonic()
        self.active["stages"]["run"] = {"status": "RUNNING"}
        self.publish()

    def finish_trial(self, result, cleanup_error):
        from resumebench.batch.retention import remove_work_directory
        from resumebench.core.scoring import SCORING_POLICY_VERSION, forced_failure_basis

        item = self.active
        trial = next(trial for trial in self.plan["trials"] if trial["id"] == item["id"])
        # Exhaustion or a declared failure settles a negative score before the
        # terminal evaluator runs. Preserve any evaluator error with that score.
        run = deepcopy(result)
        run.update(agent=self.agent, scope="agent_evaluation")
        counts = run.setdefault("counts", {})
        events_path = Path(result["run_dir"]) / "events.jsonl"
        with events_path.open(encoding="utf-8") as stream:
            counts["invalid_decisions"] = sum(json.loads(line).get("event") == "invalid_decision"
                                             for line in stream if line.strip())
        failure_basis = forced_failure_basis(run, mode=trial["mode"], budgets=trial["budgets"])
        verified = (run.get("evaluation_status") == "ok" and not run.get("error")
                    and run.get("termination_reason") == "agent_done"
                    and type(run.get("task_success")) is bool
                    and run.get("task_check", {}).get("status") in {"true", "false"}
                    and type(run.get("agent_done")) is bool
                    and run["agent_done"] == (run["termination_reason"] == "agent_done")
                    and run["task_success"] == (run["agent_done"] and run["task_check"]["status"] == "true"))
        if verified and run.get("mode") == "takeover":
            if run.get("takeover_status") == "VALID":
                resume_status = (run.get("resume_check") or {}).get("status")
                verified = (resume_status in {"true", "false"}
                            and type(run.get("recovery_success")) is bool
                            and run["recovery_success"] == (run["task_success"] and resume_status == "true"))
            else:
                verified = run.get("takeover_status") == "NOT_TRIGGERED" and run.get("recovery_success") is None
        elif verified:
            verified = run.get("takeover_status") == "NOT_APPLICABLE" and run.get("recovery_success") is None
        verified = bool(failure_basis or verified)
        if verified:
            run.update(score_basis=failure_basis or "terminal_evaluation",
                       scoring_policy_version=SCORING_POLICY_VERSION)
            item["run"] = run
            item["stages"]["run"] = {"status": "VERIFIED"}
        else:
            item.update(run_error=run, diagnostic_verified=True)
            item["stages"]["run"] = {"status": "FAILED"}
        item.update(status="COMPLETE" if verified and not cleanup_error else "FAILED",
                    phase="cleanup" if cleanup_error else "run",
                    finished_at=self.now(), timings={"total_seconds": round(time.monotonic() - self.trial_started, 6)})
        item["stages"]["cleanup"] = {"status": "FAILED" if cleanup_error else "VERIFIED"}
        if cleanup_error:
            item["error"] = cleanup_error
        self.publish()
        remove_work_directory(Path(result["run_dir"]), self.directory)
        self.active = None
        return verified and cleanup_error is None

    def __exit__(self, kind, error, traceback):
        from resumebench.batch.retention import remove_work_directory

        self.summary.update(finished_at=self.now(), timings={"total_seconds": round(time.monotonic() - self.started, 6)})
        if kind is not None:
            self.summary.update(status="INTERRUPTED" if issubclass(kind, KeyboardInterrupt) else "STOPPED",
                                error={"type": kind.__name__, "message": str(error)})
            if self.active is not None:
                self.active.update(status="FAILED", finished_at=self.now(),
                                   timings={"total_seconds": round(time.monotonic() - self.trial_started, 6)})
                self.active["stages"]["run"] = {"status": "FAILED"}
        else:
            self.summary["status"] = ("COMPLETE_WITH_ERRORS" if any(
                item["status"] == "FAILED" for item in self.summary["trials"]) else "COMPLETE")
        if not self.persistence_failed:
            self.publish()
            if kind is None:
                remove_work_directory(self.directory, self.work_parent)
        print(json.dumps({"directory": str(self.output), "status": self.summary["status"],
                          "report": str(self.output / "report.md"),
                          "metrics": str(self.output / "metrics.json")}, ensure_ascii=False))
        return False


def main(args, parser):
    try:
        agent_name = getattr(args, "agent", None) or "qwen"
        if agent_name not in {"qwen", "deepseek", "openai", "claude", "ui_voyager", "ui_venus", "openmobile", "mai_gym", "phonebuddy", "gui_owl", "holo", "qwen35", "lfm25_vl"}:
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
        id_space = getattr(args, "task_id_space", "public")
        start_id = resolve_task_id(args.start_id, id_space, allow_retired=True) if args.start_id is not None else None
        end_id = resolve_task_id(args.end_id, id_space, allow_retired=True) if args.end_id is not None else None
        if start_id is not None and start_id == end_id:
            ensure_active_task_ids([start_id])
        if args.scenario is not None:
            ensure_active_task_ids(row["task_id"] for row in retired_instances().values()
                                   if row["scenario_id"] == args.scenario)
        suite = load_suite(args.tasks_config or CONFIG_DIR / "tasks.json", mode=args.mode,
                           scenario_id=args.scenario, takeover_path=args.takeover_config)
        budgets = resolve_budgets(args.mode, scenario=suite["scenario"],
                                  max_decisions=DEFAULT_AGENT_DECISIONS if args.max_decisions is None else args.max_decisions,
                                  prefix_max_decisions=args.prefix_max_decisions,
                                  resume_max_decisions=args.resume_max_decisions)
        available_tasks = suite["tasks"]
        if args.mode == "takeover":
            ensure_active_task_ids([suite["scenario"]["task_id"]])
        if id_space == "public":
            available_tasks = sorted(available_tasks,
                                     key=lambda task: (instance_id(task["id"]) is None,
                                                       instance_id(task["id"]) or task["id"]))
        tasks = select_active_tasks(available_tasks, start_id, end_id)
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
            elif agent_name == "openai":
                from resumebench.agents.openai import OpenAIAgent
                agent = OpenAIAgent()
            elif agent_name == "claude":
                from resumebench.agents.claude import ClaudeAgent
                agent = ClaudeAgent()
            elif agent_name == "mai_gym":
                from resumebench.agents.mai_gym import MAIGymAgent
                agent = MAIGymAgent()
            elif agent_name == "openmobile":
                from resumebench.agents.openmobile import OpenMobileAgent
                agent = OpenMobileAgent()
            elif agent_name == "ui_venus":
                from resumebench.agents.ui_venus import UIVenusAgent
                agent = UIVenusAgent()
            elif agent_name == "ui_voyager":
                from resumebench.agents.ui_voyager import UIVoyagerAgent
                agent = UIVoyagerAgent()
            elif agent_name == "phonebuddy":
                from resumebench.agents.phonebuddy import PhoneBuddyAgent
                agent = PhoneBuddyAgent()
            elif agent_name == "gui_owl":
                from resumebench.agents.gui_owl import GUIOwlAgent
                agent = GUIOwlAgent()
            elif agent_name == "holo":
                from resumebench.agents.holo import HoloAgent
                agent = HoloAgent()
            elif agent_name == "qwen35":
                from resumebench.agents.qwen35 import Qwen35Agent
                agent = Qwen35Agent()
            elif agent_name == "lfm25_vl":
                from resumebench.agents.lfm25_vl import LFM25VLAgent
                agent = LFM25VLAgent()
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
                agent_name, [output_mode], [task["id"] for task in tasks],
                budget=0 if output_mode in {"check_device", "replay"} else budgets["task"],
                run_id=experiment_id)).resolve()
        sources = list(suite["config_paths"])
        if prepare_replay_entry:
            sources.extend(online.source_paths())
        metadata = {"python": sys.version, "sources": provenance(sources),
                    "agent": agent.descriptor if agent else None,
                    "scope": ("preflight_only" if args.check_device else
                              "takeover_replay_only" if args.replay_takeover else "agent_evaluation")}
        compact = None
        if not (getattr(args, "save_details", False) or args.check_device or args.replay_takeover):
            compact = _CompactResults(output, tasks, args, serial, metadata, budgets, suite["scenario"])
        run_output = compact.directory if compact else output
        failed = False
        with compact if compact else nullcontext():
            for task_index, task in enumerate(tasks):
                if compact:
                    compact.start_trial(task_index)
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
                                  checker=suite["checks"], run_dir=run_output / run_id,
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
                if compact:
                    summary.pop("run_dir", None)
                    summary.update(directory=str(output), trial_id=compact.active["id"])
                print(json.dumps(summary, ensure_ascii=False))
                if result.get("error"):
                    print(json.dumps({"error": result["error"], "preparation": task["preparation"]["instructions"]},
                                     ensure_ascii=False))
                success = (result["termination_reason"] == "preflight_only" if args.check_device else
                           result["takeover_status"] == "VALID" if args.replay_takeover else
                           result["recovery_success"] is True if args.mode == "takeover" else
                           result["task_success"] is True)
                failed = failed or not success or cleanup_error is not None
                if compact and not compact.finish_trial(result, cleanup_error):
                    failed = True
        return 1 if failed else 0
    except (ConfigError, ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.error(str(exc))
