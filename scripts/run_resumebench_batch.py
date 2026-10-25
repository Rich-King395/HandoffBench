"""External serial prepare/run/collect/clean/verify orchestration.

Only audited recipe adapters are executable. Dry-run and validation load local
configuration without subprocesses, devices, Agent imports or credentials.
Exit 0: all trials passed; 1: completed with failures/errors; 2: stopped or
invalid. Snapshot batches skip sealed task errors by default, then restore
before the next trial. No failure triggers a retry or a different cleanup tool.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time
import uuid

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.core.config import _read, load_suite
from resumebench.core.budgets import (
    BUDGET_POLICY, DEFAULT_AGENT_DECISIONS,
    resolve_budgets,
)
from resumebench.core.scoring import SCORING_POLICY_VERSION, forced_failure_basis
from resumebench.batch.diagnostics import compact_error, compact_verdict
from resumebench.paths import python_sources, experiment_name
from resumebench.core.numbering import NUMBERING_PATH, RETIRED_PATH, NUMBERING_VERSION, numbering_metadata, resolve_task_ids


class BatchError(RuntimeError):
    pass


class SourceIntegrityError(BatchError):
    """Frozen implementation changed; do not run recovery with changed code."""


class EvidencePersistenceError(BatchError):
    """Evidence could not be sealed; keep the device scene intact."""


class ControlProcessError(BatchError):
    """A previous device controller may still be alive; restore is blocked."""


def now():
    return datetime.now(timezone.utc).isoformat()


def write_json(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_json(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise BatchError(f"Expected an object in {path}")
    return value


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("Must be a positive integer")
    return number


def clock_contract(task, recipe):
    from scripts.clock.prepare_clock_2008 import fixture_task
    fixture_task(task)
    if recipe["helper"] != "scripts/clock/prepare_clock_2008.py" or recipe["cleanup_check"] != "clock_2008_goal":
        raise BatchError("Clock deletion recipe differs from its audited helper/cleanup contract")


def clock_inventory(state, expected_state):
    from scripts.clock.prepare_clock_2008 import BASELINE, TARGET_TIME, inspect_alarm_list
    inventory = inspect_alarm_list(state)
    expected = set(BASELINE) if expected_state == "clean" else {*BASELINE, TARGET_TIME}
    if set(inventory) != expected:
        raise BatchError("Complete fixture inventory differs from expected lifecycle state")
    if expected_state != "clean" and inventory[TARGET_TIME]["expanded"] != (expected_state == "entry"):
        raise BatchError("Prepared target expansion differs from requested state")
    if any(inventory[key]["expanded"] for key in BASELINE):
        raise BatchError("Preparation/cleanup must leave both protected originals collapsed")
    return inventory


ADAPTERS = {"clock_delete_v1": {"contract": clock_contract, "inventory": clock_inventory,
                               "marker": lambda state: "clock_2008_" + ("home" if state == "baseline" else state),
                               "sources": ["scripts/clock/prepare_clock_2001.py", "scripts/clock/prepare_clock_2005.py"]}}


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--recipes", type=Path, default=ROOT / "resumebench/configs/recipes.yaml")
    result.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    selection = result.add_mutually_exclusive_group(required=True)
    selection.add_argument("--tasks", type=positive, nargs="+", help="Public instance numbers by default")
    result.add_argument("--task-id-space", choices=("public", "legacy"), default="public",
                        help="Interpret --tasks as public instance numbers (default) or stable legacy task IDs")
    selection.add_argument("--all", dest="all_tasks", action="store_true", help="Select every registered batch task")
    result.add_argument("--modes", choices=("no_takeover", "takeover", "replay"), nargs="+",
                        default=["no_takeover", "takeover"])
    result.add_argument("--agent", choices=("qwen", "deepseek", "openai", "claude", "ui_voyager", "ui_venus", "openmobile", "mai_gym", "phonebuddy", "gui_owl", "holo", "qwen35", "lfm25_vl"), default="qwen",
                        help="GUI Agent provider for both modes (default: qwen)")
    result.add_argument("--repetitions", type=positive, default=1)
    scenarios = result.add_mutually_exclusive_group()
    scenarios.add_argument("--scenarios", nargs="+", help="Explicit scenarios for the selected tasks")
    scenarios.add_argument("--scenario-policy", choices=("all", "first"), default="first",
                           help="First registered scenario per task (default); all explicitly includes additional scenarios")
    result.add_argument("--fixture-manifests", type=Path,
                        help="JSON stable legacy task-ID to original ownership-manifest paths; independent of --task-id-space")
    result.add_argument("--environment-baseline", type=Path,
                        help="Verified emulator baseline manifest; restore before each trial and preserve sealed results afterward")
    result.add_argument("--environment-verification", choices=("light", "full"), default="light",
                        help="Before-trial restore verification with --environment-baseline (default: light; full for diagnostics)")
    result.add_argument("--on-task-error", choices=("continue", "stop"),
                        help="After a sealed prepare/run error: continue (default with --environment-baseline), or stop; continuation requires a baseline")
    result.add_argument("--device", required=True)
    result.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    result.add_argument("--appium-url", default="http://127.0.0.1:4723")
    result.add_argument("--max-decisions", "--normal-max-decisions", dest="normal_max_decisions",
                        type=positive, default=DEFAULT_AGENT_DECISIONS,
                        help=f"Shared total Agent decision limit in both modes (positive integer, default {DEFAULT_AGENT_DECISIONS})")
    result.add_argument("--prefix-max-decisions", type=positive, default=DEFAULT_AGENT_DECISIONS,
                        help="Deprecated compatibility option; ignored by the shared budget policy")
    result.add_argument("--resume-max-decisions", type=positive, default=DEFAULT_AGENT_DECISIONS,
                        help="Deprecated compatibility option; ignored by the shared budget policy")
    result.add_argument("--output-dir", type=Path)
    result.add_argument("--save-details", action="store_true",
                        help="Retain raw per-trial evidence; default keeps five compact experiment files")
    offline = result.add_mutually_exclusive_group()
    offline.add_argument("--validate-only", action="store_true")
    offline.add_argument("--dry-run", action="store_true")
    return result


def build_plan(args):
    policy = getattr(args, "on_task_error", None) or ("continue" if args.environment_baseline else "stop")
    if policy == "continue" and not args.environment_baseline:
        raise BatchError("--on-task-error continue requires --environment-baseline to isolate subsequent trials")
    config = _read(args.recipes)
    if isinstance(config, dict) and config.get("version") == 2:
        from resumebench.batch.planning import build_plan as build_multi_plan
        try:
            plan, contexts = build_multi_plan(args, config)
        except ValueError as exc:
            raise BatchError(str(exc)) from exc
    else:
        if args.all_tasks or args.scenarios or args.fixture_manifests or args.environment_baseline:
            raise BatchError("Task/scenario/manifest selection requires a version 2 recipe registry")
        plan, contexts = build_v1_plan(args)
    plan["task_error_policy"] = policy
    configure_retention(plan, save_details=getattr(args, "save_details", False))
    return plan, contexts



def configure_retention(plan, *, save_details=False):
    """Freeze disposable stage paths without creating files during planning."""
    plan["result_retention"] = "detailed" if save_details else "compact"
    plan["runtime"] = {"python": sys.version, "executable": sys.executable}
    if not save_details:
        original = plan["directory"]
        work = str(ROOT / ".runtime/result-work" / plan["batch_id"])
        def relocate(value):
            if isinstance(value, dict):
                return {key: relocate(item) for key, item in value.items()}
            if isinstance(value, list):
                return [relocate(item) for item in value]
            if isinstance(value, str) and (value == original or value.startswith(original + "/")):
                return work + value[len(original):]
            return value
        plan["trials"] = relocate(plan["trials"])
        plan["work_directory"] = work
    # The parent verifies raw child receipts before compacting them. This flag
    # is required even when the public result is compact.
    for trial in plan["trials"]:
        argv = trial["stages"]["run"]["argv"]
        if "--save-details" not in argv:
            argv.append("--save-details")


def initialize_results(plan):
    directory = Path(plan["directory"])
    directory.mkdir(parents=True, exist_ok=False)
    work = Path(plan.get("work_directory", directory))
    if work != directory:
        work.mkdir(parents=True, exist_ok=False)
    if plan.get("result_retention") != "compact":
        write_json(directory / "plan.json", plan)
    return directory, work


def save_results(plan, summary, manifests):
    directory = Path(plan["directory"])
    if plan.get("result_retention") == "compact":
        from resumebench.batch.retention import publish_compact
        publish_compact(directory, plan, summary)
    else:
        from resumebench.batch.reporting import write_reports
        write_json(directory / "summary.json", summary)
        write_json(directory / "fixture-manifests.json", manifests)
        write_reports(directory, plan, summary)


def finish_compact_trial(plan, summary, item, *, manager=None):
    """Publication and journal transition must succeed before raw deletion."""
    if plan.get("result_retention") != "compact" or item.get("_preserve_work"):
        return
    from resumebench.batch.retention import compact_trial, remove_work_directory
    if manager is not None:
        if not item.get("environment", {}).get("result_saved") or item["environment"].get("sealing_error"):
            return
        try:
            save_results(plan, summary, {})
            receipt = manager.compact_result(compact_trial(item))
            item["environment"]["result_seal"] = receipt
            save_results(plan, summary, {})
        except Exception as exc:
            raise EvidencePersistenceError("Cannot persist compact result; raw evidence retained") from exc
    elif item.get("status") != "COMPLETE":
        return
    work = Path(plan["work_directory"])
    remove_work_directory(work / item["id"], work)



def finish_ownership_trial(plan, summary, item, manifests):
    if plan.get("result_retention") != "compact" or item["status"] != "COMPLETE":
        return
    from resumebench.batch.retention import retained_owner_files, prune_work_directory
    from resumebench.environments.journal import atomic_write_json
    work = Path(plan["work_directory"])
    # Keep live ownership documents for subsequent trials/commands. The
    # preparation adapters remain responsible for their lifetime and contents.
    owners = retained_owner_files(manifests, work)
    mapping_path = ROOT / ".runtime/fixture-manifests" / (plan["batch_id"] + ".json")
    if manifests or mapping_path.exists():
        atomic_write_json(mapping_path, manifests)
    save_results(plan, summary, manifests)
    for completed in summary["trials"]:
        if completed["status"] == "COMPLETE":
            prune_work_directory(work / completed["id"], work, owners)
    (work / "events.jsonl").unlink(missing_ok=True)

def finish_compact_workspace(plan):
    if plan.get("result_retention") != "compact":
        return
    from resumebench.batch.retention import remove_work_directory
    work = Path(plan["work_directory"])
    # An unsealed/interrupted trial still owns evidence needed by recovery.
    if work.exists() and not any((work / trial["id"]).exists() for trial in plan["trials"]):
        remove_work_directory(work, ROOT / ".runtime/result-work")

def build_v1_plan(args):
    """Pure local reads and argv construction. Never creates output directories."""
    id_space = getattr(args, "task_id_space", "legacy")
    try:
        selected_ids = resolve_task_ids(args.tasks, id_space)
    except ValueError as exc:
        raise BatchError(str(exc)) from exc
    if len(set(selected_ids)) != len(selected_ids) or len(set(args.modes)) != len(args.modes):
        raise BatchError("Duplicate tasks/modes are not repetitions; use --repetitions")
    if not args.device.strip() or args.device.startswith("-"):
        raise BatchError("An explicit device serial is required")
    try:
        normal_budgets = resolve_budgets("no_takeover", max_decisions=args.normal_max_decisions)
        takeover_budgets = resolve_budgets(
            "takeover", max_decisions=args.normal_max_decisions,
            prefix_max_decisions=args.prefix_max_decisions,
            resume_max_decisions=args.resume_max_decisions)
    except ValueError as exc:
        raise BatchError(str(exc)) from exc
    config = yaml.safe_load(args.recipes.read_text(encoding="utf-8"))
    if (not isinstance(config, dict) or set(config) != {"version", "recipes"}
            or type(config["version"]) is not int or config["version"] != 1):
        raise BatchError("Unsupported recipe registry")
    if not isinstance(config["recipes"], list) or not config["recipes"]:
        raise BatchError("Recipes must be a nonempty list")
    required = {"task_id", "scenario_id", "adapter", "helper", "cleanup_check",
                "prepare_timeout_seconds", "run_timeout_seconds", "cleanup_timeout_seconds"}
    contexts = {}
    sources = {args.recipes.resolve(), args.tasks_config.resolve(), Path(__file__).resolve(), ROOT / "main.py", NUMBERING_PATH, RETIRED_PATH}
    sources.update(python_sources())
    deployment = ROOT / "resumebench/models"
    sources.update([deployment / "__init__.py", deployment / "api_method_qwen.py", deployment / "qwen_model.py"])
    sources.add(deployment / f"api_method_{args.agent}.py")
    if args.agent == "mai_gym":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "mai_gym_mobile_use_windows_wise_system.j2", "mai_gym_source.json"))
    if args.agent == "openmobile":
        sources.update(deployment / "prompts" / name for name in (
            "openmobile_2_system.txt", "openmobile_2_source.json"))
    if args.agent == "ui_venus":
        sources.update(deployment / "prompts" / name for name in (
            "ui_venus_2_system.txt", "ui_venus_2_source.json"))
    if args.agent == "ui_voyager":
        sources.update(deployment / "prompts" / name for name in (
            "ui_voyager_qwen3vl_instruct.md", "UI_VOYAGER_LICENSE", "ui_voyager_source.json"))
    if args.agent == "gui_owl":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "gui_owl_mobile_use.txt", "GUI_OWL_LICENSE", "gui_owl_source.json"))
    if args.agent == "holo":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "holo_mobile_system.txt", "holo_tools.json", "holo_source.json"))
    model_source = deployment / f"{args.agent}_model.py"
    if model_source.is_file():
        sources.add(model_source)
    for recipe in config["recipes"]:
        if not isinstance(recipe, dict) or set(recipe) != required:
            raise BatchError("Recipe has missing or unknown fields")
        task_id = recipe["task_id"]
        if type(task_id) is not int or task_id <= 0 or task_id in contexts:
            raise BatchError("Recipe task IDs must be unique positive integers")
        if any(not isinstance(recipe[k], str) or not recipe[k].strip() for k in ("adapter", "helper", "scenario_id", "cleanup_check")):
            raise BatchError("Recipe references must be nonempty strings")
        if recipe["adapter"] not in ADAPTERS:
            raise BatchError("Unknown recipe adapter")
        for key in ("prepare_timeout_seconds", "run_timeout_seconds", "cleanup_timeout_seconds"):
            if type(recipe[key]) is not int or not 1 <= recipe[key] <= 3600:
                raise BatchError("Recipe timeouts must be integers from 1 to 3600 seconds")
        suite = load_suite(args.tasks_config, mode="takeover", scenario_id=recipe["scenario_id"])
        task = next((t for t in suite["tasks"] if t["id"] == task_id), None)
        if task is None or suite["scenario"]["task_id"] != task_id:
            raise BatchError("Recipe scenario belongs to another task")
        adapter = ADAPTERS[recipe["adapter"]]
        adapter["contract"](task, recipe)
        helper = (ROOT / recipe["helper"]).resolve()
        if not helper.is_relative_to(ROOT) or not helper.is_file():
            raise BatchError("Recipe helper must be an existing project file")
        if recipe["cleanup_check"] not in suite["checks"].names:
            raise BatchError("Missing cleanup verification check")
        sources.update(Path(p) for p in suite["config_paths"])
        sources.add(helper)
        sources.update(ROOT / path for path in adapter["sources"])
        contexts[task_id] = {"recipe": recipe, "task": task, "suite": suite}
    if not set(selected_ids) <= contexts.keys():
        raise BatchError("Selected task has no audited recipe")
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + uuid.uuid4().hex[:8]
    directory = (args.output_dir or ROOT / "results" / experiment_name(
        args.agent, args.modes, selected_ids,
        budget=args.normal_max_decisions if any(mode in {"no_takeover", "takeover"}
                                                for mode in args.modes) else 0,
        run_id=batch_id)).resolve()
    device_args = ["--device", args.device, "--adb", args.adb, "--appium-url", args.appium_url,
                   "--tasks-config", str(args.tasks_config.resolve())]
    plan = {"schema_version": 1, "batch_id": batch_id, "created_at": now(), "directory": str(directory),
            "device": args.device, "agent": args.agent, "task_ids": selected_ids,
            "task_id_space": "legacy", "selection_id_space": id_space, "numbering_version": NUMBERING_VERSION,
            "instance_ids": [numbering_metadata(task_id).get("instance_id") for task_id in selected_ids],
            "execution": "serial_no_retry", "budget_policy": BUDGET_POLICY,
            "sources": [], "trials": []}
    for task_id in selected_ids:
        context = contexts[task_id]
        recipe, task = context["recipe"], context["task"]
        for repetition in range(1, args.repetitions + 1):
            for mode in args.modes:
                numbering = numbering_metadata(task_id)
                display_id = numbering.get("instance_id", task_id)
                name = f'{len(plan["trials"]):03d}_{display_id}_{mode}_{repetition}'
                trial_dir = directory / name
                state = "entry" if mode == "replay" else "baseline"
                prepare = [sys.executable, str(ROOT / recipe["helper"]), *device_args, "--state", state]
                clean = [sys.executable, str(ROOT / recipe["helper"]), *device_args,
                         "--state", "clean", "--reset-test-alarm"]
                run = [sys.executable, str(ROOT / "main.py"), *device_args, "--agent", args.agent,
                       "--task-id-space", "legacy"]
                if mode == "no_takeover":
                    run += ["--mode", mode, "--start-id", str(task_id), "--end-id", str(task_id),
                            "--max-decisions", str(args.normal_max_decisions)]
                else:
                    run += ["--mode", "takeover", "--scenario", recipe["scenario_id"],
                            "--max-decisions", str(args.normal_max_decisions),
                            "--prefix-max-decisions", str(args.prefix_max_decisions),
                            "--resume-max-decisions", str(args.resume_max_decisions)]
                    if mode == "replay":
                        run += ["--replay-takeover"]
                stages = {}
                for phase, argv in (("prepare", prepare), ("run", run), ("cleanup", clean)):
                    output = trial_dir / phase / "results"
                    stages[phase] = {"argv": argv + ["--output-dir", str(output)], "output": str(output),
                                     "timeout_seconds": recipe[phase + "_timeout_seconds"]}
                plan["trials"].append({"id": name, "task_id": task_id, **numbering, "mode": mode,
                                       "agent": args.agent,
                                       "scenario_id": recipe["scenario_id"] if mode != "no_takeover" else None,
                                       "repetition": repetition, "prepare_state": state,
                                       "budgets": dict(normal_budgets if mode == "no_takeover" else takeover_budgets),
                                       "stages": stages})
    plan["sources"] = [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(sources)]
    return plan, contexts


def verify_sources(plan):
    try:
        changed = any(hashlib.sha256(Path(item["path"]).read_bytes()).hexdigest() != item["sha256"] for item in plan["sources"])
    except OSError as exc:
        raise SourceIntegrityError("A frozen source is no longer readable") from exc
    if changed:
        raise SourceIntegrityError("Frozen configuration or implementation changed during this batch")


def live_group_members(pgid, *, proc_root=Path("/proc")):
    """Inspect only our created process group; zombie processes cannot control GUI.

    Linux /proc is required for state inspection. This does not claim to track
    deliberately detached daemons or processes outside the created group.
    Unsupported/unreadable process state fails closed instead of restoring.
    """
    if not sys.platform.startswith("linux") or not proc_root.is_dir():
        raise ControlProcessError("Cannot verify control-process state without Linux /proc")
    active = []
    try:
        candidates = list(proc_root.iterdir())
        for candidate in candidates:
            if not candidate.name.isdecimal():
                continue
            pid = int(candidate.name)
            try:
                group = os.getpgid(pid)
            except ProcessLookupError:
                continue
            if group != pgid:
                continue
            try:
                stat = (candidate / "stat").read_text(encoding="utf-8")
            except (FileNotFoundError, ProcessLookupError):
                continue
            # comm may contain spaces and parentheses; fields after its final
            # closing parenthesis begin with state, ppid and pgrp.
            fields = stat.rsplit(")", 1)[-1].split()
            if len(fields) < 3 or int(fields[2]) != pgid:
                raise ControlProcessError("Control-process identity changed during inspection")
            if fields[0] not in {"Z", "X", "x"}:
                active.append(pid)
    except (OSError, ValueError) as exc:
        raise ControlProcessError("Cannot establish whether the old control process group is stopped") from exc
    return active


def verify_finished_stage_group(pgid):
    """A normal leader exit cannot silently leave live device controllers."""
    try:
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return
        active = live_group_members(pgid)
        if not active:
            return
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(pgid, sig)
            except ProcessLookupError:
                break
        deadline = time.monotonic() + 5
        remaining = live_group_members(pgid)
        while remaining and time.monotonic() < deadline:
            time.sleep(0.05)
            remaining = live_group_members(pgid)
        if remaining:
            raise ControlProcessError("Live control descendants remain; preserve the scene and device lock")
        raise ControlProcessError("Unexpected control descendants were stopped; this trial requires explicit recovery")
    except (OSError, KeyboardInterrupt) as exc:
        raise ControlProcessError("Control descendant inspection/termination was interrupted; do not restore") from exc


def execute_stage(stage, *, lock_fd=None):
    """One process, one bounded attempt; retain stdout/stderr even on timeout."""
    output = Path(stage["output"])
    if stage.get("result_layout") == "direct":
        # The wrapper owns its unique output root; only create its log parent.
        output.parent.mkdir(parents=True, exist_ok=False)
    else:
        output.mkdir(parents=True, exist_ok=False)
    with (output.parent / "stdout.log").open("w") as stdout, (output.parent / "stderr.log").open("w") as stderr:
        inherited = {"pass_fds": (lock_fd,)} if lock_fd is not None else {}
        process = subprocess.Popen(stage["argv"], cwd=ROOT, stdout=stdout, stderr=stderr,
                                   start_new_session=True, **inherited)
        try:
            code = process.wait(timeout=stage["timeout_seconds"])
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            try:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    pass
                # A descendant may ignore SIGTERM after the leader exits.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                if process.poll() is None:
                    process.wait(timeout=5)
                if lock_fd is not None:
                    verify_finished_stage_group(process.pid)
            except (OSError, subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
                raise ControlProcessError("Cannot confirm the old control process group stopped; do not restore") from exc
            raise
        if lock_fd is not None:
            verify_finished_stage_group(process.pid)
    return code


def contained(path, root):
    resolved = Path(path).resolve()
    if not resolved.is_relative_to(Path(root).resolve()):
        raise BatchError("Evidence path escapes its isolated stage directory")
    return resolved


def collect(stage):
    output = Path(stage["output"])
    matches = ([output / "result.json"] if stage.get("result_layout") == "direct" and (output / "result.json").is_file()
               else [] if stage.get("result_layout") == "direct" else list(output.glob("*/result.json")))
    if len(matches) != 1:
        raise BatchError("Expected exactly one result under this isolated stage")
    path = contained(matches[0], output)
    report = read_json(path)
    receipts = []
    for line in (output.parent / "stdout.log").read_text(encoding="utf-8").splitlines():
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and ("directory" in parsed or "run_dir" in parsed):
            receipts.append(parsed.get("directory", parsed.get("run_dir")))
    if len(receipts) != 1 or contained(receipts[0], output) != path.parent:
        raise BatchError("Stdout receipt and unique result directory disagree")
    if stage.get("result_layout") != "direct" and report.get("session_cleanup", {}).get("status") != "ok":
        raise BatchError("Stage did not release its Appium session successfully")
    return path, report


def verify_fixture(path, report, code, expected_state, context):
    task, suite, recipe = context["task"], context["suite"], context["recipe"]
    if (code != 0 or report.get("passed") is not True or report.get("task_id") != task["id"]
            or report.get("scope") != "fixture_preparation_not_agent_evaluation"
            or report.get("requested_state") != expected_state or report.get("model_calls") != 0):
        raise BatchError("Preparation/cleanup receipt failed its lifecycle contract")
    captures = report.get("captures")
    if not isinstance(captures, list) or not captures:
        raise BatchError("Fixture receipt contains no final UI evidence")
    capture_path = contained(Path(captures[-1]) / "state.json", path.parent)
    state = read_json(capture_path)
    inventory = ADAPTERS[recipe["adapter"]]["inventory"](state, expected_state)
    if inventory != report.get("final_inventory"):
        raise BatchError("Final recorded UI inventory differs from the helper receipt")
    check = (recipe["cleanup_check"] if expected_state == "clean" else
             suite["scenario"]["entry_check"] if expected_state == "entry" else task["preparation"]["initial_check"])
    verdict = suite["checks"].check(check, state)
    if verdict["status"] != "true":
        raise BatchError("Final fixture evidence fails the formal lifecycle check")
    expected_marker = ADAPTERS[recipe["adapter"]]["marker"](expected_state)
    if report.get("final_check") != expected_marker:
        raise BatchError("Fixture final state marker differs from requested state")
    return {"check": check, "status": "true", "capture": str(capture_path), "inventory": inventory}


def verify_run_identity(path, report, trial, context):
    config = read_json(contained(path.parent / "config.json", path.parent))
    replay = trial["mode"] == "replay"
    mode = "no_takeover" if trial["mode"] == "no_takeover" else "takeover"
    if (report.get("task_id") != trial["task_id"] or report.get("mode") != mode
            or report.get("scenario_id") != trial["scenario_id"] or report.get("run_id") != path.parent.name
            or contained(report.get("run_dir", ""), path.parent) != path.parent
            or report.get("budgets") != trial["budgets"] or config.get("task") != context["task"]
            or report.get("budget_policy") != BUDGET_POLICY or config.get("budget_policy") != BUDGET_POLICY
            or config.get("checks") != context["suite"]["checks"].config
            or config.get("mode") != mode or config.get("metadata", {}).get("scope") != (
                "takeover_replay_only" if replay else "agent_evaluation")):
        raise BatchError("Run result/configuration does not belong to the planned trial")
    agent_metadata = config["metadata"].get("agent")
    if replay:
        if agent_metadata is not None:
            raise BatchError("Replay unexpectedly contains an instantiated Agent")
    elif not isinstance(agent_metadata, dict) or agent_metadata.get("name") != trial["agent"]:
        raise BatchError("Run Agent provider differs from the planned trial")
    if "suites" in context:
        if (config.get("budgets") != trial["budgets"]
                or config.get("scenario") != (context["suite"]["scenario"] if mode == "takeover" else None)
                or config.get("flow") != (context["suite"]["flow"] if mode == "takeover" else None)):
            raise BatchError("Run scenario/flow/budget configuration differs from the declared trial")
        actual_environment = config.get("actual_environment")
        if actual_environment and actual_environment.get("serial") != context.get("device"):
            raise BatchError("Run environment belongs to another device")
    return config, agent_metadata


def verify_counts(report, trial):
    mode = "no_takeover" if trial["mode"] == "no_takeover" else "takeover"
    counts = report.get("counts", {})
    if not isinstance(counts, dict):
        raise BatchError("Agent decision counts must be an object")
    decisions = counts.get("decisions")
    if (not isinstance(decisions, dict) or set(decisions) != {"task", "prefix", "resume"}
            or any(type(value) is not int or value < 0 for value in decisions.values())):
        raise BatchError("Agent decision counts must be nonnegative integers for all phases")
    total = sum(decisions.values())
    if total > trial["budgets"]["task"]:
        raise BatchError("Agent decision counts exceed the shared task budget")
    if mode == "no_takeover":
        if decisions["prefix"] or decisions["resume"]:
            raise BatchError("Normal mode unexpectedly contains takeover phase decisions")
    elif (decisions["task"]
          or (trial["budgets"]["prefix"] is not None and decisions["prefix"] > trial["budgets"]["prefix"])
          or (trial["budgets"]["resume"] is not None and decisions["resume"] > trial["budgets"]["resume"])):
        raise BatchError("Takeover decision counts contradict phase limits")
    if (type(counts.get("agent_gui_actions")) is not int
            or not 0 <= counts["agent_gui_actions"] <= total):
        raise BatchError("Agent GUI action count contradicts decision counts")
    if type(counts.get("takeover_actions")) is not int or counts["takeover_actions"] < 0:
        raise BatchError("Takeover action count must be a nonnegative integer")
    if mode == "no_takeover" and counts["takeover_actions"]:
        raise BatchError("Normal mode unexpectedly contains user takeover actions")
    return counts


def verify_replay_preparation(path, report, trial, context):
    """Audit the narrowly declared, private in-session replay entry preparation."""
    marker = trial.get("replay_preparation")
    if marker is None:
        if "replay_preparation" in report:
            raise BatchError("Run contains undeclared in-session replay preparation")
        return None
    from resumebench.batch import online
    if (marker != "in_session" or trial["mode"] != "replay"
            or trial["task_id"] not in online.IN_SESSION_REPLAY_TASK_IDS):
        raise BatchError("In-session replay preparation is not allowed for this trial")
    receipt = report.get("replay_preparation")
    if not isinstance(receipt, dict) or receipt.get("status") != "verified":
        raise BatchError("In-session replay preparation is missing or unverified")
    target = receipt.get("result_path")
    if not isinstance(target, str) or not Path(target).is_absolute() or Path(target).is_symlink():
        raise BatchError("In-session preparation requires an absolute regular private result path")
    target = contained(target, path.parent / "private")
    try:
        payload = target.read_bytes()
    except OSError as exc:
        raise BatchError("In-session preparation result is unavailable") from exc
    if hashlib.sha256(payload).hexdigest() != receipt.get("sha256"):
        raise BatchError("In-session preparation result hash differs")
    try:
        prepared = json.loads(payload)
    except (ValueError, UnicodeError) as exc:
        raise BatchError("In-session preparation result is not valid JSON") from exc
    if not isinstance(prepared, dict) or prepared.get("device") != context.get("device"):
        raise BatchError("In-session preparation belongs to another device")
    try:
        verified = online.verify_stage(target, prepared, 0, task=context["task"],
            suite=context["suite"], state="entry", phase="prepare", retained_session=True)
    except online.LifecycleError as exc:
        raise BatchError(f"In-session replay preparation failed verification: {exc}") from exc
    preflight = report.get("preflight")
    cleanup = report.get("session_cleanup")
    entry = preflight.get("initial_entry_check") if isinstance(preflight, dict) else None
    if (not isinstance(preflight, dict) or preflight.get("passed") is not True
            or not isinstance(entry, dict) or entry.get("status") != "true"
            or not isinstance(cleanup, dict) or cleanup.get("status") != "ok"):
        raise BatchError("In-session replay requires a verified entry preflight and final session cleanup")
    if type(report.get("model_calls", 0)) is not int or report.get("model_calls", 0) != 0:
        raise BatchError("In-session replay unexpectedly contains model calls")
    return {**receipt, "verification": verified}


def verify_run(path, report, code, trial, context):
    config, agent_metadata = verify_run_identity(path, report, trial, context)
    replay = trial["mode"] == "replay"
    mode = "no_takeover" if trial["mode"] == "no_takeover" else "takeover"
    replay_preparation = verify_replay_preparation(path, report, trial, context)
    if replay_preparation is not None and config["metadata"].get("model_calls", 0) != 0:
        raise BatchError("In-session replay metadata unexpectedly records model calls")
    counts = verify_counts(report, trial)
    failure_basis = None if replay else forced_failure_basis(report, mode=mode, budgets=trial["budgets"])
    if report.get("error") and failure_basis is None:
        raise BatchError("Run reported an execution error")
    if replay:
        if report.get("evaluation_status") != "not_evaluated" or report.get("termination_reason") != "takeover_replay_only":
            raise BatchError("Replay result is not an independent takeover-only run")
        if report.get("task_success") is not None or report.get("recovery_success") is not None:
            raise BatchError("Replay unexpectedly contains Agent scores")
        if counts.get("decisions") != {"task": 0, "prefix": 0, "resume": 0} or counts.get("agent_gui_actions") != 0:
            raise BatchError("Replay unexpectedly contains Agent calls or actions")
        score = report.get("takeover_status") == "VALID"
        if not score:
            raise BatchError("Takeover replay was not valid")
    elif failure_basis is not None:
        # Completion is already disproved by the validated Agent termination.
        # Independent terminal/capture errors remain diagnostics of that loss.
        score = False
    else:
        if report.get("termination_reason") in {"budget_exhausted", "agent_failed"}:
            raise BatchError("Agent failure contradicts its decision budget or completion evidence")
        if report.get("evaluation_status") != "ok" or report.get("task_check", {}).get("status") not in {"true", "false"}:
            raise BatchError("Agent result has unavailable terminal evaluation")
        if report.get("resume_check") and report["resume_check"].get("status") == "error":
            raise BatchError("Agent result has unavailable recovery evaluation")
        if type(report.get("task_success")) is not bool:
            raise BatchError("Agent task score is missing")
        if (report.get("termination_reason") not in {"agent_done", "agent_failed", "budget_exhausted"}
                or type(report.get("agent_done")) is not bool
                or report["agent_done"] != (report["termination_reason"] == "agent_done")
                or report["task_success"] != (report["agent_done"] and report["task_check"]["status"] == "true")):
            raise BatchError("Agent completion and task score contradict terminal evidence")
        status = report.get("takeover_status")
        if mode == "no_takeover":
            if status != "NOT_APPLICABLE" or report.get("recovery_success") is not None:
                raise BatchError("Normal mode unexpectedly contains takeover results")
        elif status == "VALID":
            resume = report.get("resume_check", {}).get("status")
            if resume not in {"true", "false"} or report.get("recovery_success") != (report["task_success"] and resume == "true"):
                raise BatchError("Recovery score contradicts its terminal evidence")
        elif status != "NOT_TRIGGERED" or report.get("recovery_success") is not None:
            raise BatchError("Takeover result has invalid or inconsistent trigger status")
        score = report["task_success"] if mode == "no_takeover" else report.get("recovery_success") is True
    if code != (0 if score else 1):
        raise BatchError("Process exit code contradicts the recorded benchmark result")
    seconds = report.get("seconds")
    if seconds is not None and (type(seconds) not in {int, float} or not math.isfinite(seconds) or seconds < 0):
        raise BatchError("Invalid run duration")
    result = {key: report.get(key) for key in ("task_success", "takeover_status", "recovery_success",
                                            "termination_reason", "evaluation_status", "counts", "budgets",
                                            "seconds", "timings", "started_at", "finished_at", "goal_satisfied_without_done",
                                            "agent_done")} | {
                                                "passed": score, "result": str(path), "scope": config["metadata"]["scope"],
                                                "agent": agent_metadata}
    if not replay:
        result.update(score_basis=failure_basis or "terminal_evaluation", scoring_policy_version=SCORING_POLICY_VERSION)
    for key in ("task_check", "resume_check"):
        result[key] = compact_verdict(report.get(key))
    if failure_basis is not None and report.get("error"):
        result["error"] = compact_error(report["error"], phase="terminal_evaluation")
    if replay_preparation is not None:
        result["replay_preparation"] = replay_preparation
    return result


def record_run(item, path, report, code, trial, context):
    """Preserve identity-checked diagnostics without inventing model scores."""
    try:
        config, agent_metadata = verify_run_identity(path, report, trial, context)
    except Exception:
        item["diagnostic_verified"] = False
        raise
    item["diagnostic_verified"] = True
    item["run_error"] = {key: report.get(key) for key in (
        "termination_reason", "takeover_status", "evaluation_status", "counts", "seconds", "timings")}
    item["run_error"]["error"] = compact_error(report.get("error"), phase="run")
    for key in ("task_check", "resume_check"):
        item["run_error"][key] = compact_verdict(report.get(key))
    item["run_error"].update(scope=config["metadata"]["scope"], agent=agent_metadata,
                             result=str(path), diagnostic_verified=True)
    try:
        verify_counts(report, trial)
    except (BatchError, TypeError, AttributeError):
        item["run_error"].pop("counts", None)
    try:
        item["run"] = verify_run(path, report, code, trial, context)
    except BatchError:
        known_execution_error = (report.get("error") or report.get("evaluation_status") == "error"
            or report.get("termination_reason") in {"preflight_error", "agent_error", "device_error",
                "entry_check_error", "takeover_invalid", "entry_not_ready"})
        if not known_execution_error:
            item.pop("run_error", None)
            item["diagnostic_verified"] = False
        raise
    item.pop("run_error", None)


@contextmanager
def device_lock(serial):
    directory = ROOT / ".runtime/batch-locks"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (hashlib.sha256(serial.encode()).hexdigest() + ".lock")
    with path.open("a") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise BatchError("Another batch owns this device serial") from exc
        # A stage that inherited the descriptor must retain the flock when
        # its parent's reference closes; explicit LOCK_UN would release both.
        yield stream.fileno()


def run_plan(plan, contexts, *, executor=execute_stage, environment_factory=None):
    if plan.get("environment"):
        return run_environment_plan(plan, contexts, executor=executor, environment_factory=environment_factory)
    batch_started = time.monotonic()
    directory, work_directory = initialize_results(plan)
    summary = {"schema_version": 2, "batch_id": plan["batch_id"], "agent": plan["agent"],
               "started_at": now(), "status": "RUNNING", "trials": [
        {**{k: t.get(k) for k in ("id", "instance_id", "numbering_version", "task_id", "app", "mode", "scenario_id", "takeover_type", "repetition")},
         "status": "NOT_RUN", "stages": {}} for t in plan["trials"]]}
    manifests = dict(plan.get("fixture_manifests", {}))

    def save():
        save_results(plan, summary, manifests)

    def event(trial_id, phase, status):
        with (work_directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"at": now(), "trial": trial_id, "phase": phase, "status": status}) + "\n")
        save()
        print(f'[{sum(t["status"] == "COMPLETE" for t in summary["trials"])} / {len(summary["trials"])}] '
              f'{trial_id}: {phase} {status}', flush=True)

    active_item = None
    trial_started = None
    try:
        with device_lock(plan["device"]):
            for trial, item in zip(plan["trials"], summary["trials"]):
                active_item = item
                trial_started = time.monotonic()
                item["started_at"] = now()
                context = dict(contexts[trial["task_id"]])
                context["device"] = plan["device"]
                if context.get("suites") and trial["scenario_id"]:
                    context["suite"] = context["suites"][trial["scenario_id"]]
                item["status"] = "RUNNING"
                for phase in ("prepare", "run", "cleanup"):
                    item["phase"] = phase
                    item["stages"][phase] = {"status": "RUNNING"}
                    event(trial["id"], phase, "STARTED")
                    verify_sources(plan)
                    stage = trial["stages"][phase]
                    if "lifecycle" in stage:
                        from resumebench.batch.planning import fixture_stage
                        stage = fixture_stage(stage, manifests.get(str(trial["task_id"])))
                    if phase == "run":
                        from resumebench.batch.calendar_date_binding import bind_run_stage
                        stage = bind_run_stage(stage, task=context["task"], checker=context["suite"].get("checks"),
                            device=plan["device"], manifest=manifests.get(str(trial["task_id"])))
                    item["stages"][phase]["argv"] = stage["argv"]
                    start = time.monotonic()
                    try:
                        code = executor(stage)
                    finally:
                        item["stages"][phase]["seconds"] = round(time.monotonic() - start, 6)
                    item["stages"][phase]["returncode"] = code
                    verify_sources(plan)
                    path, report = collect(stage)
                    item["stages"][phase]["result"] = str(path)
                    if "lifecycle" in stage:
                        observed_device = report.get("device", report.get("environment", {}).get("serial"))
                        if observed_device is not None and observed_device != plan["device"]:
                            raise BatchError("Lifecycle receipt belongs to another device")
                    if phase == "run":
                        record_run(item, path, report, code, trial, context)
                        item["stages"][phase]["status"] = "COLLECTED"
                    else:
                        if "lifecycle" in stage:
                            from resumebench.batch.planning import adapter
                            module = adapter(stage["lifecycle"]["adapter"])
                            state = stage["lifecycle"]["state"]
                            item["stages"][phase]["verification"] = module.verify_stage(
                                path, report, code, task=context["task"], suite=context["suite"], state=state, phase=phase)
                            owner = module.extract_manifest(report)
                            if owner:
                                manifests[str(trial["task_id"])] = str(Path(owner).resolve())
                            else:
                                manifests.pop(str(trial["task_id"]), None)
                        else:
                            state = trial["prepare_state"] if phase == "prepare" else "clean"
                            item["stages"][phase]["verification"] = verify_fixture(path, report, code, state, context)
                        item["stages"][phase]["status"] = "VERIFIED"
                    event(trial["id"], phase, item["stages"][phase]["status"])
                item.update(status="COMPLETE", finished_at=now(),
                            timings={"total_seconds": round(time.monotonic() - trial_started, 6)})
                event(trial["id"], "trial", "COMPLETE")
                finish_ownership_trial(plan, summary, item, manifests)
        summary["status"] = "COMPLETE"
        code = 0 if all(item["run"]["passed"] for item in summary["trials"]) else 1
    except (Exception, KeyboardInterrupt) as exc:
        summary["status"] = "STOPPED"
        summary["error"] = {"type": type(exc).__name__, "message": str(exc)}
        for item in summary["trials"]:
            if item["status"] == "RUNNING":
                item["status"] = "FAILED"
                item["stages"][item["phase"]]["status"] = "FAILED"
                item["error"] = summary["error"]
                item.update(finished_at=now(), timings={"total_seconds": round(time.monotonic() - trial_started, 6)})
        code = 2
    summary.update(finished_at=now(), exit_code=code,
                   timings={"total_seconds": round(time.monotonic() - batch_started, 6)})
    save()
    finish_compact_workspace(plan)
    return code, summary


def environment_task_context(plan, trial):
    """Check the frozen per-task restore component for a combined baseline."""
    environment = plan.get("environment", {})
    from resumebench.environments.baseline import FULL_SUITE_PROFILES, full_suite_component_for_task
    profile = environment.get("baseline", {}).get("profile")
    if profile not in FULL_SUITE_PROFILES:
        return None
    if not isinstance(trial, dict):
        raise BatchError("Full-suite restore requires a planned task context")
    task_id = trial.get("task_id")
    try:
        expected = {"task_id": task_id, "component": full_suite_component_for_task(task_id, profile)}
    except ValueError as exc:
        raise BatchError("Full-suite restore has an unknown task context") from exc
    if trial.get("environment", {}).get("task_context") != expected:
        raise BatchError("Full-suite task context differs from the frozen plan")
    return expected


def select_environment_task_context(manager, plan, trial):
    """Select the trial's network and verification policy before restoration."""
    expected = environment_task_context(plan, trial)
    if expected is None:
        return
    backend = getattr(manager, "backend", None)
    setter = getattr(backend, "set_task_context", None)
    if not callable(setter):
        raise BatchError("Full-suite restore backend cannot select a task context")
    setter(expected["task_id"])
    if getattr(backend, "task_context", None) != expected:
        raise BatchError("Full-suite backend selected a different task context")


def verify_environment_task_context(receipt, plan, trial):
    """Do not accept restoration under another task's component policy."""
    expected = environment_task_context(plan, trial)
    if expected is None:
        return
    backend_receipt = receipt.get("backend")
    if not isinstance(backend_receipt, dict) or backend_receipt.get("task_context") != expected:
        raise BatchError("Full-suite restore receipt has a different task context")


def create_environment(environment, *, lock_fd=None):
    """Instantiate the explicit backend only during a locked device run."""
    from resumebench.environments.baseline import load_baseline
    from resumebench.environments.manager import EnvironmentManager
    from resumebench.environments.snapshot import SnapshotBackend
    path = Path(environment["baseline_path"])
    if hashlib.sha256(path.read_bytes()).hexdigest() != environment["baseline_sha256"]:
        raise SourceIntegrityError("Environment baseline changed after planning")
    manifest = load_baseline(path, device=environment["baseline"]["device_serial"])
    if manifest != environment["baseline"]:
        raise SourceIntegrityError("Environment baseline contract changed after planning")
    backend = SnapshotBackend(manifest, adb_path=environment["adb_path"],
                              appium_url=environment["appium_url"],
                              timeout=environment["restore_timeout_seconds"], lock_fd=lock_fd)
    return EnvironmentManager(manifest, backend=backend)


def run_environment_plan(plan, contexts, *, executor=execute_stage, environment_factory=None):
    """Restore before each trial, then seal its result and retain the device.

    This is deliberately separate from the existing ownership-based cleanup
    loop: an erroneous Agent outcome must not enter goal-dependent cleanup.
    The next trial's restore verifies the previous seal before replacing device
    state. Sealed task errors can be skipped; integrity, persistence, controller,
    and environment lifecycle failures stop the batch without retrying a trial.
    """
    from resumebench.batch.planning import adapter, fixture_stage
    environment = plan["environment"]
    error_policy = plan.get("task_error_policy", "continue")
    if error_policy not in {"continue", "stop"}:
        raise BatchError("Unknown task error policy")
    verification_level = environment.get("verification_level", "light")
    if environment.get("reset_policy", "before_each_trial") != "before_each_trial":
        raise BatchError("This model batch requires before_each_trial environment restoration")
    if verification_level not in {"light", "full"}:
        raise BatchError("Unknown environment verification level")
    batch_started = time.monotonic()
    directory, work_directory = initialize_results(plan)
    summary = {"schema_version": 2, "batch_id": plan["batch_id"], "agent": plan["agent"],
               "started_at": now(), "status": "RUNNING", "environment": environment,
               "task_error_policy": error_policy,
               "environment_state": {"status": "UNVERIFIED", "needs_recovery": None,
                                     "result_saved": False, "verification_level": verification_level},
               "trials": [{**{key: trial.get(key) for key in (
                   "id", "instance_id", "numbering_version", "task_id", "app", "mode", "scenario_id", "takeover_type", "repetition")},
                   "status": "NOT_RUN", "stages": {},
                   "environment": {**trial["environment"], "resets": []}}
                   for trial in plan["trials"]]}

    def save():
        try:
            save_results(plan, summary, {})
        except Exception as exc:
            raise EvidencePersistenceError("Cannot save batch evidence; environment restore is blocked") from exc

    def event(item, phase, status):
        try:
            with (work_directory / "events.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"at": now(), "trial": item["id"], "phase": phase, "status": status}) + "\n")
        except Exception as exc:
            raise EvidencePersistenceError("Cannot save lifecycle event; environment restore is blocked") from exc
        save()
        print(f'[{sum(t["status"] in {"COMPLETE", "FAILED"} for t in summary["trials"])} / {len(summary["trials"])}] '
              f'{item["id"]}: {phase} {status}', flush=True)

    def restore(manager, trial, item, phase, reason):
        item["phase"] = phase
        item["stages"][phase] = {"status": "RUNNING"}
        attempt = {"phase": phase, "status": "RUNNING", "attempted": False}
        item["environment"]["resets"].append(attempt)
        summary["environment_state"].update(status="RESTORING", needs_recovery=True)
        event(item, phase, "STARTED")
        verify_sources(plan)
        output = (trial["stages"].get(phase, {}).get("output")
                  or str(work_directory / trial["id"] / phase / "results"))
        start = time.monotonic()
        try:
            select_environment_task_context(manager, plan, trial)
            attempt["attempted"] = True
            receipt = manager.restore(output, reason=reason, verification_level=verification_level)
            attempt["receipt"] = receipt
            verify_environment_task_context(receipt, plan, trial)
            if (receipt.get("passed") is not True or receipt.get("status") != "ok"
                    or receipt.get("scope") != "environment_reset"
                    or receipt.get("baseline_id") != environment["baseline_id"]
                    or receipt.get("device_serial") != plan["device"]
                    or receipt.get("needs_recovery") is not False or not receipt.get("generation")
                    or receipt.get("verification_level") != verification_level):
                raise BatchError("Environment restore receipt does not match the planned baseline or verification level")
            attempt["status"] = "VERIFIED"
            item["stages"][phase].update(status="VERIFIED", verification=receipt)
            if phase == "environment_restore_before":
                item["environment"]["generation"] = receipt["generation"]
            item["environment"]["last_generation"] = receipt["generation"]
            summary["environment_state"] = {"status": "RESTORED", "needs_recovery": False,
                "result_saved": False, "verification_level": verification_level,
                "generation": receipt["generation"], "trial_id": trial["id"]}
            return receipt
        except (Exception, KeyboardInterrupt) as exc:
            summary["environment_state"].update(status="RESTORE_FAILED", needs_recovery=True)
            attempt.update(status="FAILED", error={"type": type(exc).__name__, "message": str(exc)})
            item["stages"][phase]["status"] = "FAILED"
            raise
        finally:
            attempt["seconds"] = round(time.monotonic() - start, 6)
            item["stages"][phase]["seconds"] = attempt["seconds"]
            event(item, phase, attempt["status"])

    def seal(manager, trial, item):
        save()
        evidence_paths = [Path(trial["stages"][phase]["output"]).parent for phase in ("prepare", "run")
                          if Path(trial["stages"][phase]["output"]).parent.exists()]
        try:
            receipt = manager.seal_result(item, evidence_paths=evidence_paths)
        except Exception as exc:
            raise EvidencePersistenceError("Cannot seal original result; environment restore is blocked") from exc
        item["environment"]["result_seal"] = receipt
        item["environment"].update(result_saved=True, restore_deferred=True)
        summary["environment_state"] = {"status": "RESULT_SAVED", "needs_recovery": True,
            "result_saved": True, "restore_before_next_trial": True,
            "verification_level": verification_level,
            "generation": item["environment"].get("generation"), "trial_id": trial["id"]}
        save()

    code = 2
    active_item = None
    try:
        with device_lock(plan["device"]) as lock_fd:
            verify_sources(plan)
            manager = (environment_factory(environment) if environment_factory else
                       create_environment(environment, lock_fd=lock_fd))
            for trial, item in zip(plan["trials"], summary["trials"]):
                active_item = item
                trial_started = time.monotonic()
                item["started_at"] = now()
                item["status"] = "RUNNING"
                begun = False
                stage_active = False
                try:
                    restore(manager, trial, item, "environment_restore_before", "before_trial")
                    context = dict(contexts[trial["task_id"]])
                    context["device"] = plan["device"]
                    if context.get("suites") and trial["scenario_id"]:
                        context["suite"] = context["suites"][trial["scenario_id"]]
                    for phase in ("prepare", "run"):
                        stage_active = False
                        item["phase"] = phase
                        item["stages"][phase] = {"status": "RUNNING"}
                        event(item, phase, "STARTED")
                        verify_sources(plan)
                        stage = trial["stages"][phase]
                        if phase == "prepare":
                            begun = True
                            # begin_trial can persist a dirty intent before it
                            # raises, so never retain a clean reporting state.
                            summary["environment_state"].update(status="IN_USE", needs_recovery=True,
                                                                result_saved=False)
                            item["environment"]["binding"] = manager.begin_trial(
                                trial["id"], directory=work_directory / trial["id"])
                            item["environment"]["prepare_attempted"] = True
                            stage = fixture_stage(stage, None)
                        else:
                            manager.assert_manifest(item["environment"]["binding"])
                            from resumebench.batch.calendar_date_binding import bind_run_stage
                            stage = bind_run_stage(stage, task=context["task"], checker=context["suite"].get("checks"),
                                device=plan["device"], manifest=item["environment"]["binding"].get("manifest_path"),
                                manifest_sha256=item["environment"]["binding"].get("manifest_sha256"))
                            manager.mark_running()
                        item["stages"][phase]["argv"] = stage["argv"]
                        save()
                        start = time.monotonic()
                        stage_active = True
                        try:
                            stage_code = execute_stage(stage, lock_fd=lock_fd) if executor is execute_stage else executor(stage)
                        finally:
                            item["stages"][phase]["seconds"] = round(time.monotonic() - start, 6)
                        item["stages"][phase]["returncode"] = stage_code
                        verify_sources(plan)
                        path, report = collect(stage)
                        item["stages"][phase]["result"] = str(path)
                        if phase == "run":
                            record_run(item, path, report, stage_code, trial, context)
                            item["stages"][phase]["status"] = "COLLECTED"
                        else:
                            observed_device = report.get("device", report.get("environment", {}).get("serial"))
                            if observed_device is not None and observed_device != plan["device"]:
                                raise BatchError("Lifecycle receipt belongs to another device")
                            module = adapter(stage["lifecycle"]["adapter"])
                            item["stages"][phase]["verification"] = module.verify_stage(
                                path, report, stage_code, task=context["task"], suite=context["suite"],
                                state=stage["lifecycle"]["state"], phase="prepare")
                            receipt_reader = getattr(module, "extract_preparation_receipt", None)
                            prepared_evidence = (receipt_reader(report) if callable(receipt_reader)
                                                 else module.extract_manifest(report))
                            if not prepared_evidence:
                                raise BatchError("Prepared trial lacks fresh preparation evidence")
                            stage_active = False
                            item["environment"]["binding"] = manager.mark_prepared(Path(prepared_evidence).resolve())
                            item["environment"]["initial_state_verified"] = True
                            item["stages"][phase]["status"] = "VERIFIED"
                        stage_active = False
                        event(item, phase, item["stages"][phase]["status"])
                    seal(manager, trial, item)
                    item["status"] = "COMPLETE"
                    event(item, "trial", "COMPLETE")
                except (Exception, KeyboardInterrupt) as exc:
                    failure_phase = item.get("phase")
                    if isinstance(exc, (KeyboardInterrupt, OSError, SourceIntegrityError, EvidencePersistenceError, ControlProcessError)):
                        item["_preserve_work"] = True
                    item.update(status="FAILED", failed_phase=failure_phase,
                                error={"type": type(exc).__name__, "message": str(exc)})
                    if failure_phase in item["stages"]:
                        item["stages"][failure_phase]["status"] = "FAILED"
                    # Seal stable evidence before allowing a later trial to
                    # restore. Never retry a seal or race a live controller.
                    if (begun and not str(failure_phase).startswith("environment_")
                            and not item["environment"].get("result_seal")
                            and not isinstance(exc, (SourceIntegrityError, EvidencePersistenceError, ControlProcessError))):
                        try:
                            seal(manager, trial, item)
                        except (Exception, KeyboardInterrupt) as sealing_error:
                            item["environment"]["sealing_error"] = {
                                "type": type(sealing_error).__name__, "message": str(sealing_error)}
                    item["phase"] = failure_phase
                    can_continue = (error_policy == "continue" and stage_active
                        and failure_phase in {"prepare", "run"}
                        and bool(item["environment"].get("binding"))
                        and item["environment"].get("result_saved") is True
                        and bool(item["environment"].get("result_seal"))
                        and not item["environment"].get("sealing_error")
                        and not isinstance(exc, (KeyboardInterrupt, OSError, SourceIntegrityError,
                                                EvidencePersistenceError, ControlProcessError)))
                    item["error_disposition"] = "skip_trial" if can_continue else "stop_batch"
                    if not can_continue:
                        summary.update(status="STOPPED", error=item["error"])
                    event(item, "trial", "FAILED")
                    print(f'{item["id"]}: {failure_phase} error: {type(exc).__name__}: {exc}; '
                          + ("saved; continuing remaining trials" if can_continue else "batch stopped"), flush=True)
                    if can_continue:
                        continue
                    break
                finally:
                    item["finished_at"] = now()
                    item["timings"] = {"total_seconds": round(time.monotonic() - trial_started, 6)}
                    save()
                    finish_compact_trial(plan, summary, item, manager=manager)
            else:
                errors = any(item["status"] == "FAILED" for item in summary["trials"])
                summary["status"] = "COMPLETE_WITH_ERRORS" if errors else "COMPLETE"
                code = 0 if all(item["status"] == "COMPLETE" and item.get("run", {}).get("passed") is True
                                for item in summary["trials"]) else 1
    except (Exception, KeyboardInterrupt) as exc:
        summary.update(status="STOPPED", error={"type": type(exc).__name__, "message": str(exc)})
        if active_item and active_item["status"] == "RUNNING":
            active_item.update(status="FAILED", error=summary["error"])
    summary.update(finished_at=now(), exit_code=code,
                   timings={"total_seconds": round(time.monotonic() - batch_started, 6)})
    save()
    finish_compact_workspace(plan)
    return code, summary


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        plan, contexts = build_plan(args)
        if args.validate_only or args.dry_run:
            result = plan if args.dry_run else {"configuration": "valid", "task_ids": plan.get("task_ids", args.tasks),
                                                "instance_ids": plan.get("instance_ids"),
                                                "numbering_version": plan.get("numbering_version"),
                                                "task_id_space": "legacy",
                                                "selection_id_space": args.task_id_space,
                                                "agent": args.agent,
                                                "task_error_policy": plan["task_error_policy"],
                                                "trials": len(plan["trials"]), "device_checked": False}
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        code, summary = run_plan(plan, contexts)
        print(json.dumps({"directory": plan["directory"], "status": summary["status"], "exit_code": code,
                          "report": str(Path(plan["directory"]) / "report.md"),
                          "metrics": str(Path(plan["directory"]) / "metrics.json")}, ensure_ascii=False))
        return code
    except (Exception, KeyboardInterrupt) as exc:
        print(json.dumps({"status": "error", "type": type(exc).__name__, "message": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
