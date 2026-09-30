"""Compact experiment records, independent of disposable execution evidence.

The plan and summary retain enough verified facts to regenerate every metric.
They cannot be used to re-evaluate screenshots after raw evidence is released.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import shutil

from resumebench.environments.journal import atomic_write_json, read_json
from resumebench.batch.diagnostics import compact_error, compact_verdict

FILES = ("plan.json", "summary.json", "metrics.json", "trials.csv", "report.md")


def _pick(value, keys):
    if not isinstance(value, dict):
        return {}
    return {key: deepcopy(value[key]) for key in keys if key in value}


def _error(value):
    return compact_error(value)


def compact_environment(value):
    return _pick(value, ("enabled", "baseline_id", "baseline_sha256", "device_serial", "profile",
                        "reset_policy", "verification_level", "generation", "last_generation",
                        "task_context", "prepare_attempted", "initial_state_verified",
                        "result_saved", "restore_deferred"))


def compact_plan(plan):
    result = _pick(plan, ("schema_version", "batch_id", "created_at", "directory", "device", "agent",
                         "task_ids", "execution", "budget_policy", "task_id_space", "selection_id_space",
                         "numbering_version", "instance_ids", "scenario_policy", "sources",
                         "task_error_policy", "source_revision", "agent_identities", "runtime",
                         "scoring_policy_version"))
    result.update(result_retention="compact", retention_schema_version=1)
    if plan.get("environment"):
        result["environment"] = compact_environment(plan["environment"]) or {"enabled": True}
    result["trials"] = []
    for trial in plan.get("trials", []):
        item = _pick(trial, ("id", "task_id", "instance_id", "numbering_version", "app", "mode", "agent",
                             "scope", "scenario_id", "takeover_type", "repetition", "budgets", "instance",
                             "prepare_state"))
        if trial.get("environment"):
            item["environment"] = compact_environment(trial["environment"]) or {"enabled": True}
        result["trials"].append(item)
    return result


def _run(value):
    result = _pick(value, ("task_success", "takeover_status", "recovery_success", "termination_reason",
                          "evaluation_status", "counts", "budgets", "seconds", "timings", "started_at",
                          "finished_at", "goal_satisfied_without_done", "passed", "scope", "agent",
                          "diagnostic_verified", "invalid_decisions", "phase", "failed_phase",
                          "agent_done", "score_basis", "scoring_policy_version"))
    if isinstance(value, dict) and value.get("error"):
        result["error"] = _error(value["error"])
    if isinstance(value, dict):
        for name in ("task_check", "resume_check"):
            if name in value:
                result[name] = compact_verdict(value[name])
    return result


def compact_trial(trial):
    """One self-contained score/error record; no raw paths or nested receipts."""
    result = _pick(trial, ("id", "instance_id", "numbering_version", "task_id", "app", "mode", "scenario_id",
                          "takeover_type", "repetition", "status", "phase", "failed_phase", "scope",
                          "diagnostic_verified", "error_disposition", "started_at", "finished_at", "timings"))
    if trial.get("error"):
        result["error"] = _error(trial["error"])
    for field in ("run", "run_error", "diagnostic"):
        value = trial.get(field)
        if isinstance(value, dict):
            if isinstance(value.get("report"), dict):
                result[field] = {"report": _run(value["report"])}
            else:
                result[field] = _run(value)
    result["stages"] = {}
    for phase, stage in trial.get("stages", {}).items():
        result["stages"][phase] = _pick(stage, ("status", "phase", "failed_phase", "seconds", "returncode"))
        if stage.get("error"):
            result["stages"][phase]["error"] = _error(stage["error"])
    environment = trial.get("environment")
    if isinstance(environment, dict):
        compact = compact_environment(environment)
        if environment.get("result_seal"):
            compact["result_saved"] = True
        compact["resets"] = []
        for attempt in environment.get("resets", []):
            item = _pick(attempt, ("phase", "status", "attempted", "seconds"))
            if isinstance(attempt.get("receipt"), dict):
                item["receipt"] = _pick(attempt["receipt"], ("passed", "status"))
            if attempt.get("error"):
                item["error"] = _error(attempt["error"])
            compact["resets"].append(item)
        if environment.get("sealing_error"):
            compact["sealing_error"] = _error(environment["sealing_error"])
        result["environment"] = compact
    return result


def compact_summary(summary):
    result = _pick(summary, ("schema_version", "batch_id", "agent", "started_at", "finished_at", "status",
                            "exit_code", "task_error_policy", "environment_state", "timings"))
    result.update(result_retention="compact", retention_schema_version=1)
    if summary.get("error"):
        result["error"] = _error(summary["error"])
    if summary.get("environment"):
        result["environment"] = compact_environment(summary["environment"]) or {"enabled": True}
    result["trials"] = [compact_trial(trial) for trial in summary.get("trials", [])]
    return result


def publish_compact(directory, plan, summary):
    """Durably publish five records; return only after metric parity/readback.

    Cleanup callers must not catch a publication failure and release evidence.
    plan/summary are authoritative if a crash interrupts derived-report writes.
    """
    from resumebench.batch.reporting import summarize, write_reports
    frozen_plan, frozen_summary = compact_plan(plan), compact_summary(summary)
    identities = []
    for item in frozen_summary["trials"]:
        for key in ("run", "run_error", "diagnostic"):
            value = item.get(key, {})
            value = value.get("report", value)
            agent = value.get("agent")
            if isinstance(agent, dict) and agent not in identities:
                identities.append(deepcopy(agent))
    frozen_plan["agent_identities"] = identities
    expected = summarize(plan, summary)
    expected["result_retention"] = "compact"  # Presentation metadata, not a score.
    if summarize(frozen_plan, frozen_summary) != expected:
        raise ValueError("Compact retention would change experiment metrics")
    target = Path(directory)
    atomic_write_json(target / "plan.json", frozen_plan)
    atomic_write_json(target / "summary.json", frozen_summary)
    metrics = write_reports(target, frozen_plan, frozen_summary)
    for name in FILES:
        path = target / name
        if path.is_symlink():
            raise ValueError("Result files cannot be symbolic links")
        with path.open("rb") as stream:
            os.fsync(stream.fileno())
    fd = os.open(target, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    if (read_json(target / "plan.json") != frozen_plan
            or read_json(target / "summary.json") != frozen_summary
            or read_json(target / "metrics.json") != expected):
        raise ValueError("Compact result readback failed; retain execution evidence")
    return metrics


def remove_work_directory(path, root):
    """Delete only a strict, non-linked descendant of this experiment's work root."""
    path, root = Path(path).absolute(), Path(root).absolute()
    if path == root or not path.is_relative_to(root):
        raise ValueError("Cleanup must be inside the experiment work directory")
    for part in (root, *reversed(path.parents[:len(path.relative_to(root).parts) - 1]), path):
        if part.is_symlink():
            raise ValueError("Refusing to clean a linked work directory")
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError("Work cleanup escaped its root")
    if path.exists():
        if not path.is_dir():
            raise ValueError("Work cleanup requires a directory")
        shutil.rmtree(path)


def retained_owner_files(manifests, root):
    """Files still needed by ownership-based fixture preparation (not telemetry)."""
    root = Path(root).resolve()
    kept = set()
    pending = [Path(value) for value in manifests.values()]
    def references(value):
        if isinstance(value, dict):
            for part in value.values():
                yield from references(part)
        elif isinstance(value, list):
            for part in value:
                yield from references(part)
        elif isinstance(value, str) and value.startswith(str(root) + "/"):
            yield Path(value)
    while pending:
        candidate = pending.pop()
        if candidate.is_symlink():
            raise ValueError("Ownership state cannot use symbolic files")
        path = candidate.resolve()
        if not path.is_relative_to(root) or path in kept:
            continue
        if not path.is_file():
            raise ValueError(f"Fixture ownership record is missing: {path}")
        kept.add(path)
        if path.suffix == ".json":
            for referenced in references(json.loads(path.read_text(encoding="utf-8"))):
                if referenced.is_file():
                    pending.append(referenced)
    return kept


def prune_work_directory(path, root, keep=()):
    """Release raw files while retaining live fixture ownership dependencies."""
    path, root = Path(path), Path(root)
    if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()) or path.resolve() == root.resolve():
        raise ValueError("Invalid experiment work directory")
    kept = {Path(item).resolve() for item in keep}
    if not any(item.is_relative_to(path.resolve()) for item in kept):
        remove_work_directory(path, root)
        return
    children = list(path.rglob("*"))
    if any(item.is_symlink() for item in children):
        raise ValueError("Refusing linked work files")
    for item in sorted(children, key=lambda value: len(value.parts), reverse=True):
        if item.is_file() and item.resolve() not in kept:
            item.unlink()
        elif item.is_dir() and not any(item.iterdir()):
            item.rmdir()
    if not any(path.iterdir()):
        path.rmdir()
