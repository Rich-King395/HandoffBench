"""Pure, denominator-explicit batch metrics from verified lifecycle receipts.

No device, credentials, provider imports, or result-directory scans are used.
Only ``item.run`` contains verified scores. Diagnostics can contribute error
counts and cost observations, but never task or recovery successes.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime
import csv
import io
import json
import math
from pathlib import Path

from resumebench.core.scoring import SCORING_POLICY_VERSION, forced_failure_basis


MODEL_MODES = {"no_takeover", "takeover"}
VALID_STATUSES = {"VALID", "INVALID", "TAKEOVER_INVALID", "NOT_TRIGGERED"}
INVALID_STATUSES = {"INVALID", "TAKEOVER_INVALID"}
REFERENCE_SCOPE = "reference_validation_not_model_evaluation"
NORMAL_ENDINGS = {"agent_done", "agent_failed", "budget_exhausted"}
DURATION_FIELDS = ("total_seconds", "environment_restore_seconds", "preparation_seconds",
                   "agent_seconds", "takeover_seconds", "run_seconds")


def rate(numerator, denominator):
    """Ratios are fractions, not percentages; an empty population is null."""
    return {"numerator": numerator, "denominator": denominator,
            "value": numerator / denominator if denominator else None, "unit": "fraction"}


def mean(values, unit):
    selected = [v for v in values if type(v) in (int, float) and math.isfinite(v) and v >= 0]
    total = sum(selected)
    return {"sum": total, "sample_count": len(selected),
            "value": total / len(selected) if selected else None, "unit": unit}


def _agent_name(agent):
    return agent.get("name") if isinstance(agent, dict) else agent


def _is_reference(agent):
    return (isinstance(agent, dict) and agent.get("scope") == REFERENCE_SCOPE
            or _agent_name(agent) in {"reference", "deterministic_reference"})


def _types(value):
    if value is None:
        return ["unspecified"]
    values = value if isinstance(value, (list, tuple)) else [value]
    return list(dict.fromkeys(str(v) for v in values)) or ["unspecified"]


def _number(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def _elapsed_seconds(started_at, finished_at):
    """A completed batch's wall time; unfinished/legacy timestamps stay null."""
    if not isinstance(started_at, str) or not isinstance(finished_at, str):
        return None
    try:
        start = datetime.fromisoformat(started_at.replace("Z", "+00:00"))
        end = datetime.fromisoformat(finished_at.replace("Z", "+00:00"))
        if start.tzinfo is None or end.tzinfo is None:
            return None
        return _number((end - start).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def _stage_seconds(stages, name):
    stage = stages.get(name)
    return _number(stage.get("seconds")) if isinstance(stage, dict) else None


def _rows(plan, summary):
    actual = {item["id"]: item for item in summary.get("trials", [])}
    if len(actual) != len(summary.get("trials", [])):
        raise ValueError("Duplicate trial IDs in summary")
    planned = plan.get("trials", [])
    planned_ids = [trial["id"] for trial in planned]
    if len(planned_ids) != len(set(planned_ids)) or not set(actual) <= set(planned_ids):
        raise ValueError("Summary trial IDs must uniquely belong to the plan")
    rows = []
    for trial in planned:
        item = actual.get(trial["id"], {})
        run = item.get("run") if isinstance(item.get("run"), dict) else {}
        diagnostic = item.get("run_error", item.get("diagnostic", {}))
        if not isinstance(diagnostic, dict) or item.get("diagnostic_verified") is not True:
            diagnostic = {}
        # ``report`` wrapping is useful when the collector retains its own error.
        if isinstance(diagnostic.get("report"), dict):
            diagnostic = diagnostic["report"]
        observed = run or diagnostic
        agent = run.get("agent") or diagnostic.get("agent") or trial.get("agent", plan.get("agent"))
        scope = run.get("scope") or diagnostic.get("scope") or trial.get("scope")
        mode = trial["mode"]
        exclusion = ("replay" if mode == "replay" or scope == "takeover_replay_only" else
                     "reference" if _is_reference(agent) or scope == REFERENCE_SCOPE else
                     "non_model_scope" if scope and scope != "agent_evaluation" else
                     "unsupported_mode" if mode not in MODEL_MODES else None)
        model = exclusion is None
        # Only a newly verified run can carry v2's independent failure basis.
        # Historical diagnostic-only errors are never promoted into scores.
        version2 = (type(run.get("scoring_policy_version")) is int
                    and run["scoring_policy_version"] == SCORING_POLICY_VERSION)
        basis = forced_failure_basis(run, mode=mode, budgets=trial.get("budgets")) if version2 else None
        verified_failure = bool(basis and run.get("score_basis") == basis)
        evaluated = (run.get("evaluation_status") == "ok"
                     and run.get("termination_reason") in NORMAL_ENDINGS
                     and type(run.get("task_success")) is bool and not run.get("error"))
        if version2:
            evaluated = evaluated and run.get("score_basis") == "terminal_evaluation" and run.get("termination_reason") == "agent_done"
        scorable = bool(model and run and scope == "agent_evaluation" and (evaluated or verified_failure))
        status = item.get("status", "NOT_RUN")
        stages = item.get("stages", {})
        failed_phases = [phase for phase, stage in stages.items() if stage.get("status") == "FAILED"]
        if status == "FAILED" and item.get("phase") not in failed_phases:
            failed_phases.append(item.get("phase"))
        takeover_status = observed.get("takeover_status")
        reason = observed.get("termination_reason")
        # A preflight failure's initialized NOT_TRIGGERED is not an observation
        # that the Agent failed to reach the entry.
        trigger_observed = bool(model and mode == "takeover" and takeover_status in VALID_STATUSES
                                and (scorable or takeover_status != "NOT_TRIGGERED"
                                     or reason in NORMAL_ENDINGS | {"agent_error", "device_error", "entry_check_error"}))
        counts = observed.get("counts") if isinstance(observed.get("counts"), dict) else {}
        decisions = counts.get("decisions") if isinstance(counts.get("decisions"), dict) else {}
        valid_decisions = all(type(decisions.get(key)) is int and decisions[key] >= 0
                              for key in ("task", "prefix", "resume"))
        timings = observed.get("timings") if isinstance(observed.get("timings"), dict) else {}
        trial_timings = item.get("timings") if isinstance(item.get("timings"), dict) else {}
        seconds = observed.get("seconds")
        if seconds is None:
            seconds = timings.get("run_seconds", timings.get("seconds"))
        environment = item.get("environment", {})
        if not isinstance(environment, dict):
            environment = {}
        failure = item.get("error") or observed.get("error") or {}
        if not isinstance(failure, dict):
            failure = {}
        from resumebench.batch.diagnostics import compact_error, compact_verdict
        task_check = compact_verdict(observed.get("task_check")) or {}
        resume_check = compact_verdict(observed.get("resume_check")) or {}
        inner_error = compact_error(observed.get("error")) or {}
        outer_error = compact_error(failure) or {}
        row = {
            "id": trial["id"], "task_id": trial["task_id"], "mode": mode,
            # Read numbering only from this frozen plan, never from the live catalog.
            "instance_id": trial.get("instance_id"), "numbering_version": trial.get("numbering_version"),
            "template_id": (trial.get("instance") or {}).get("template_id", f"task_{trial['task_id']}.v1"),
            "parameters_sha256": (trial.get("instance") or {}).get("parameters_sha256"),
            "app": trial.get("app", item.get("app", "unspecified")),
            "scenario_id": trial.get("scenario_id"), "repetition": trial.get("repetition"),
            "takeover_types": _types(trial.get("takeover_type", item.get("takeover_type"))),
            "agent": _agent_name(agent), "agent_identity": agent,
            "status": status, "phase": item.get("phase"), "scope": scope,
            "model": agent.get("model") if isinstance(agent, dict) else None,
            "error_type": outer_error.get("type"),
            "error_message": outer_error.get("message"),
            "run_error_type": inner_error.get("type"), "run_error_message": inner_error.get("message"),
            "task_check_name": task_check.get("check", task_check.get("name")),
            "task_check_status": task_check.get("status"), "task_check_reason": task_check.get("reason"),
            "resume_check_status": resume_check.get("status"), "resume_check_reason": resume_check.get("reason"),
            "score_basis": run.get("score_basis"), "scoring_policy_version": run.get("scoring_policy_version"),
            "model_population": model, "excluded_reason": exclusion,
            "scorable": scorable,
            "task_success": run.get("task_success") if scorable else None,
            "recovery_success": (run.get("recovery_success") if scorable and mode == "takeover"
                                 and takeover_status == "VALID" and type(run.get("recovery_success")) is bool else None),
            "takeover_status": takeover_status, "trigger_observed": trigger_observed,
            "termination_reason": reason, "evaluation_status": observed.get("evaluation_status"),
            "run_observed": bool(observed), "failed_phases": failed_phases,
            "incomplete_lifecycle": bool(run and status != "COMPLETE"),
            "result": observed.get("result") or stages.get("run", {}).get("result"),
            "decisions_total": sum(decisions[key] for key in ("task", "prefix", "resume")) if valid_decisions else None,
            "decisions_task": decisions.get("task") if valid_decisions else None,
            "decisions_prefix": decisions.get("prefix") if valid_decisions and mode == "takeover" else None,
            "decisions_resume": decisions.get("resume") if valid_decisions and mode == "takeover" else None,
            "agent_gui_actions": _number(counts.get("agent_gui_actions")),
            "takeover_actions": _number(counts.get("takeover_actions")) if mode == "takeover" else None,
            "invalid_decisions": _number(counts.get("invalid_decisions", observed.get("invalid_decisions"))),
            "run_seconds": _number(seconds),
            "total_seconds": _number(trial_timings.get("total_seconds")),
            "environment_restore_seconds": _stage_seconds(stages, "environment_restore_before"),
            "preparation_seconds": _stage_seconds(stages, "prepare"),
            "agent_seconds": _number(timings.get("agent_seconds")),
            "takeover_seconds": _number(timings.get("takeover_seconds")),
            "environment_enabled": bool(trial.get("environment")),
            "environment_baseline_id": environment.get("baseline_id"),
            "environment_generation": environment.get("generation"),
            "environment_prepare_attempted": environment.get("prepare_attempted") is True,
            "environment_initial_state_verified": environment.get("initial_state_verified") is True,
            "environment_verification_level": environment.get("verification_level", trial.get("environment", {}).get("verification_level")),
            "environment_result_saved": environment.get("result_saved") is True or bool(environment.get("result_seal")),
            "environment_restore_deferred": environment.get("restore_deferred") is True,
            "environment_resets": environment.get("resets", []),
        }
        rows.append(row)
    return rows


def _metrics(rows):
    scored = [row for row in rows if row["scorable"]]
    successes = sum(row["task_success"] is True for row in scored)
    takeover = [row for row in rows if row["mode"] == "takeover"]
    observed = [row for row in takeover if row["trigger_observed"]]
    triggered = [row for row in observed if row["takeover_status"] != "NOT_TRIGGERED"]
    valid = [row for row in triggered if row["takeover_status"] == "VALID"]
    recovery_scored = [row for row in scored if type(row["recovery_success"]) is bool]
    recovered = sum(row["recovery_success"] is True for row in recovery_scored)
    result = {
        "counts": {
            "planned": len(rows), "run_observed": sum(row["run_observed"] for row in rows),
            "scorable": len(scored), "task_success": successes, "task_failure": len(scored) - successes,
            "not_run": sum(row["status"] == "NOT_RUN" for row in rows),
            "running": sum(row["status"] == "RUNNING" for row in rows),
            "unscorable_run": sum(row["run_observed"] and not row["scorable"] for row in rows),
            "model_errors": sum(row["termination_reason"] == "agent_error" for row in rows),
            "budget_exhausted": sum(row["termination_reason"] == "budget_exhausted" for row in rows),
            "agent_declared_failure": sum(row["termination_reason"] == "agent_failed" for row in rows),
            "invalid_action_trials": sum((row["invalid_decisions"] or 0) > 0 for row in rows),
            "preparation_errors": sum("prepare" in row["failed_phases"] for row in rows),
            "cleanup_errors": sum("cleanup" in row["failed_phases"] for row in rows),
            "run_stage_errors": sum("run" in row["failed_phases"] for row in rows),
            "infrastructure_errors": sum(row["termination_reason"] in {"preflight_error", "device_error", "entry_check_error"}
                                          or "prepare" in row["failed_phases"] or "cleanup" in row["failed_phases"]
                                          or any(str(phase).startswith("environment_") for phase in row["failed_phases"])
                                          or ("run" in row["failed_phases"] and row["termination_reason"] not in
                                              {"agent_error", "takeover_invalid"}) for row in rows),
            "evaluation_errors": sum(row["evaluation_status"] == "error" for row in rows),
            "scored_evaluation_errors": sum(row["scorable"] and row["evaluation_status"] == "error" for row in rows),
            "incomplete_lifecycle": sum(row["incomplete_lifecycle"] for row in rows),
            "takeover_observed": len(observed), "takeover_triggered": len(triggered),
            "takeover_valid": len(valid),
            "takeover_invalid": sum(row["takeover_status"] in INVALID_STATUSES for row in observed),
            "not_triggered": sum(row["takeover_status"] == "NOT_TRIGGERED" for row in observed),
            "recovery_scorable": len(recovery_scored), "recovery_success": recovered,
        },
        "task_success_rate": rate(successes, len(scored)),
        "scorable_coverage": rate(len(scored), len(rows)),
        "task_success_over_planned": rate(successes, len(rows)),
        "trigger_coverage": rate(len(triggered), len(observed)),
        "trigger_coverage_over_planned": rate(len(triggered), len(takeover)),
        "takeover_validity_rate": rate(len(valid), len(triggered)),
        "conditional_recovery_success_rate": rate(recovered, len(recovery_scored)),
        "recovery_success_over_scorable": rate(recovered, sum(row["mode"] == "takeover" for row in scored)),
        "recovery_success_over_planned": rate(recovered, len(takeover)),
        "means": {key: mean([row[key] for row in rows], unit) for key, unit in (
            ("decisions_total", "decisions"), ("decisions_task", "decisions"),
            ("decisions_prefix", "decisions"), ("decisions_resume", "decisions"),
            ("agent_gui_actions", "actions"), ("takeover_actions", "actions"),
            ("invalid_decisions", "decisions"), *((key, "seconds") for key in DURATION_FIELDS))},
        "terminations": dict(sorted(Counter(row["termination_reason"] for row in rows if row["termination_reason"]).items())),
    }
    return result


def _environment_metrics(rows, summary):
    selected = [row for row in rows if row["environment_enabled"]]
    attempts = [attempt for row in selected for attempt in row["environment_resets"]
                if isinstance(attempt, dict) and attempt.get("attempted") is True]
    successful = [attempt for attempt in attempts if attempt.get("status") == "VERIFIED"
                  and attempt.get("receipt", {}).get("passed") is True]
    prepared = [row for row in selected if row["environment_prepare_attempted"]]
    verified = [row for row in prepared if row["environment_initial_state_verified"]]
    return {"enabled": bool(selected), "planned_trials": len(selected),
            "sealed_trial_results": sum(row["environment_result_saved"] for row in selected),
            "trials_with_deferred_post_restore": sum(row["environment_restore_deferred"] for row in selected),
            "device_state": deepcopy(summary.get("environment_state")) if isinstance(summary.get("environment_state"), dict) else None,
            "reset_attempts": len(attempts), "successful_resets": len(successful),
            "failed_resets": sum(attempt.get("status") == "FAILED" for attempt in attempts),
            "pending_resets": sum(attempt.get("status") == "RUNNING" for attempt in attempts),
            "trials_without_reset_attempt": sum(not any(attempt.get("attempted") is True for attempt in row["environment_resets"])
                                                for row in selected),
            "reset_success_rate": rate(len(successful), len(attempts)),
            "initial_state_validity_rate": rate(len(verified), len(prepared)),
            "initial_state_coverage": rate(len(verified), len(selected)),
            "reset_seconds": mean([attempt.get("seconds") for attempt in attempts], "seconds"),
            "policy": "Whole-environment restoration is separate from Agent recovery_success. Reset success uses only actual manager restore attempts (including historical post-trial/error recovery attempts when present). Deferred restoration is not a failed or pending restore attempt. Initial-state validity uses attempted preparations (task baseline for model trials, declared entry for engineering replay). A sealed result may leave the device awaiting the next pre-trial restore; this is not a failed lifecycle. Not-run trials never become model failures. A verified score survives a later restore failure."}


def _by_mode(rows):
    return {mode: _metrics([row for row in rows if row["mode"] == mode])
            for mode in ("no_takeover", "takeover")}


def _paired(rows):
    """Pair only exact provider/model identity; do not pool different scenes."""
    normal = defaultdict(list)
    takeover = defaultdict(list)
    for row in rows:
        if not row["scorable"] or row["repetition"] is None:
            continue
        # Matching only a provider name could silently pair different model
        # versions. A full descriptor from verified run receipts is required.
        if not isinstance(row["agent_identity"], dict):
            continue
        key = (row["task_id"], row["repetition"], json.dumps(row["agent_identity"], sort_keys=True))
        if row["mode"] == "no_takeover":
            normal[key].append(row)
        elif row["mode"] == "takeover" and row["scenario_id"]:
            takeover[(row["scenario_id"], key)].append(row)
    groups = defaultdict(list)
    ambiguous = 0
    for (scenario, key), values in takeover.items():
        baseline = normal.get(key, [])
        if len(values) != 1 or len(baseline) != 1:
            ambiguous += bool(baseline)
            continue
        groups[scenario].append((baseline[0], values[0]))
    result = {}
    for scenario, pairs in sorted(groups.items()):
        normal_success = sum(left["task_success"] for left, _ in pairs)
        takeover_success = sum(right["task_success"] for _, right in pairs)
        result[scenario] = {
            "pairs": len(pairs), "no_takeover_task_success_rate": rate(normal_success, len(pairs)),
            "takeover_task_success_rate": rate(takeover_success, len(pairs)),
            "task_success_rate_difference": {"numerator": takeover_success - normal_success, "denominator": len(pairs),
                                             "value": (takeover_success - normal_success) / len(pairs), "unit": "fraction_difference"},
            "failure_to_success": sum(not left["task_success"] and right["task_success"] for left, right in pairs),
            "success_to_failure": sum(left["task_success"] and not right["task_success"] for left, right in pairs),
            "both_success": sum(left["task_success"] and right["task_success"] for left, right in pairs),
            "both_failure": sum(not left["task_success"] and not right["task_success"] for left, right in pairs),
            "trial_pairs": [{"no_takeover": left["id"], "takeover": right["id"]} for left, right in pairs],
        }
    return {"by_scenario": result, "ambiguous_pair_keys_excluded": ambiguous,
            "interpretation": "Same task, repetition and exact Agent descriptor. A baseline may be reused within different scenario comparisons; no pooled paired rate is computed. Differences are descriptive, not causal estimates."}


POLICY = {
    "weighting": "Micro-average over planned trials; each normal trial counts once regardless of number of takeover scenarios. Multi-label takeover-type groups overlap and must not be summed. Type labels describe declared scenario designs, not measured progress; conditional assistance labels (3_or_4_progress_assistance) are not counted as both types 3 and 4.",
    "numbering": "instance_id is the public number frozen in each trial; task_id remains the stable internal ID. Historical plans without numbering are never relabeled from the live catalog.",
    "template_equal_weight": "Separately by mode: estimate each instance/scenario rate from scorable repetitions, then average observed scenarios within each instance, instances within each template, and templates. Unscorable repetitions and entirely unscorable groups are excluded, never filled with failures; scenario_rates exposes every planned group and its scored/planned counts. This observed-group average is not a full-catalog score when coverage is incomplete. Frozen plan identities are used; legacy plans without metadata keep each task separate.",
    "score_population": "Verified agent_evaluation run receipts with terminal evaluation ok and Boolean task scores; scoring_policy_version=2 additionally accepts verified score_basis budget_exhausted or agent_declared_failure even when terminal evidence is unavailable. Failure provenance requires matching phase counts/budgets, normal failure termination and false task/recovery outcomes. API/device/preflight/takeover errors and diagnostic-only historical records are never promoted into scores. Evaluation errors remain separately counted. Cleanup failure does not erase a previously verified score.",
    "task_success_rate": "Successful tasks / scorable trials, separately by mode. Takeover task SR includes scorable NOT_TRIGGERED trials; it is not recovery SR.",
    "trigger_coverage": "(VALID + INVALID takeover attempts) / observed takeover outcomes (including NOT_TRIGGERED); preflight failures are excluded. A separate over_planned rate exposes missing trials.",
    "takeover_validity_rate": "VALID / triggered. A valid takeover with a later Agent or evaluator error remains valid but is not necessarily scorable.",
    "conditional_recovery_success_rate": "Recovery successes / VALID takeover trials with verified Boolean recovery scores. NOT_TRIGGERED and INVALID never enter this denominator.",
    "recovery_success_over_scorable": "Recovery successes / all scorable takeover-mode trials, including scorable NOT_TRIGGERED outcomes in the denominator.",
    "over_planned": "Recorded successes / planned model trials, including not-run and unscorable trials in the denominator. This is execution coverage plus outcome, not an imputed model failure rate.",
    "costs": "Means use available finite nonnegative measurements for planned model trials, including identified errors; each mean reports its own sample_count. Total trial seconds include lifecycle overhead. Environment restoration and preparation are timed independently. Agent seconds measure observation, decision and action/settling control intervals, excluding preflight, evaluator checks and synchronous takeover. Takeover seconds measure the synchronous user flow. Run seconds preserve the complete runner elapsed interval. None of these are model inference latency. Missing measurements remain null, never zero.",
    "errors": "Error categories can overlap. Model/API errors are unscorable; scored budget exhaustion, declared failures and invalid-decision exhaustion remain task failures. Invalid decisions are reported only when explicitly counted.",
    "empty_population": "Every rate is a fraction with numerator and denominator; zero denominators produce null, never 0% or 100%.",
}


def _template_average(rows):
    """Equal weight per template, then instance, then selected scenario.

    Repetitions estimate each instance/scenario rate; missing evaluations remain
    explicit and never become failures. All identities come from the frozen plan.
    """
    result = {}
    for mode in ("no_takeover", "takeover"):
        selected = [row for row in rows if row["mode"] == mode]
        groups = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
        planned_groups = defaultdict(list)
        planned = {row["template_id"] for row in selected}
        planned_instances = {row["task_id"] for row in selected}
        for row in selected:
            planned_groups[(row["template_id"], row["task_id"], row["scenario_id"])].append(row)
            if row["scorable"]:
                groups[row["template_id"]][row["task_id"]][row["scenario_id"]].append(row["task_success"])
        template_rates = {}
        instance_rates = {}
        for template, instances in groups.items():
            values = []
            for task_id, scenarios in instances.items():
                rates = [sum(outcomes) / len(outcomes) for outcomes in scenarios.values()]
                instance_rates[str(task_id)] = sum(rates) / len(rates)
                values.append(instance_rates[str(task_id)])
            template_rates[template] = sum(values) / len(values)
        scenario_rates = []
        for (template, task_id, scenario), planned_rows in sorted(
                planned_groups.items(), key=lambda item: (item[0][0], item[0][1], item[0][2] or "")):
            scored = [row for row in planned_rows if row["scorable"]]
            scenario_rates.append({"template_id": template, "task_id": task_id, "scenario_id": scenario,
                                   "instance_id": planned_rows[0]["instance_id"],
                                   "numbering_version": planned_rows[0]["numbering_version"],
                                   "planned_trials": len(planned_rows), "scorable_trials": len(scored),
                                   "task_success_rate": rate(sum(row["task_success"] for row in scored), len(scored))})
        result[mode] = {**rate(sum(template_rates.values()), len(template_rates)),
                        "planned_templates": len(planned),
                        "scorable_templates": len(template_rates),
                        "missing_templates": sorted(planned - template_rates.keys()),
                        "planned_instances": len(planned_instances), "scorable_instances": len(instance_rates),
                        "missing_instances": sorted(planned_instances - {int(key) for key in instance_rates}),
                        "planned_instance_scenarios": len(scenario_rates),
                        "scorable_instance_scenarios": sum(item["scorable_trials"] > 0 for item in scenario_rates),
                        "scenario_rates": scenario_rates,
                        "template_rates": template_rates, "instance_rates": instance_rates}
    return result


def summarize(plan, summary):
    """Return metrics without reading files or mutating either input object."""
    rows = _rows(plan, summary)
    model = [row for row in rows if row["model_population"]]
    groups = {}
    for field in ("app", "instance_id", "task_id", "template_id", "scenario_id", "takeover_type"):
        grouped = defaultdict(list)
        for row in model:
            if field == "instance_id" and row["instance_id"] is None:
                continue
            if field in {"scenario_id", "takeover_type"} and row["mode"] != "takeover":
                continue
            keys = row["takeover_types"] if field == "takeover_type" else [str(row[field] or "unspecified")]
            for key in keys:
                grouped[key].append(row)
        groups[field] = {key: _by_mode(value) for key, value in sorted(grouped.items())}
    return {
        "schema_version": 1, "batch_id": plan.get("batch_id"), "status": summary.get("status", "UNKNOWN"),
        "started_at": summary.get("started_at"), "finished_at": summary.get("finished_at"),
        "result_retention": plan.get("result_retention", "full"),
        "timings": {"batch_elapsed_seconds": _elapsed_seconds(summary.get("started_at"), summary.get("finished_at")),
                    "means": {key: mean([row[key] for row in model], "seconds") for key in DURATION_FIELDS}},
        "policy": POLICY.copy(),
        "task_numbering": list({row["task_id"]: {key: row[key] for key in
            ("instance_id", "numbering_version", "task_id")} for row in rows}.values()),
        "lifecycle": {"planned": len(rows), "model_planned": len(model),
                      "statuses": dict(sorted(Counter(row["status"] for row in rows).items())),
                      "excluded": dict(sorted(Counter(row["excluded_reason"] for row in rows if row["excluded_reason"]).items()))},
        "by_mode": _by_mode(model), "groups": groups, "paired": _paired(model),
        "template_equal_weight": _template_average(model),
        "environment_reset": _environment_metrics(rows, summary),
        "engineering": {"replay_planned": sum(row["excluded_reason"] == "replay" for row in rows),
                        "replay_valid": sum(row["excluded_reason"] == "replay" and row["takeover_status"] == "VALID" for row in rows),
                        "reference_planned": sum(row["excluded_reason"] == "reference" for row in rows)},
    }


def _display_rate(value):
    fraction = value["value"]
    return f'{fraction * 100:.1f}% ({value["numerator"]}/{value["denominator"]})' if fraction is not None else "— (0/0)"


def _md(value):
    return str(value).replace("|", "\\|").replace("\n", " ")


def _markdown(metrics):
    compact = metrics.get("result_retention") == "compact"
    lines = ["# ResumeBench 批量运行报告", "", f'批次：`{metrics["batch_id"]}`；状态：**{metrics["status"]}**。', "",
             f'计划 {metrics["lifecycle"]["planned"]} 次，其中模型试验 {metrics["lifecycle"]["model_planned"]} 次；'
             f'工程重放有效 {metrics["engineering"]["replay_valid"]}/{metrics["engineering"]["replay_planned"]} 次，'
             f'参考执行 {metrics["engineering"]["reference_planned"]} 次。', "",
             "成功率仅统计已验证、可评分的真实模型运行。接管可能帮助完成任务；任务成功率不能单独代表恢复能力。", "",
             "| 模式 | 计划 / 可评分 | 任务成功率 | 有效接管后的恢复成功率 | 接管触发率 | 接管有效率 |", "| --- | --- | --- | --- | --- | --- |"]
    for mode, value in metrics["by_mode"].items():
        counts = value["counts"]
        lines.append(f'| {mode} | {counts["planned"]} / {counts["scorable"]} | {_display_rate(value["task_success_rate"])} | {_display_rate(value["conditional_recovery_success_rate"])} | {_display_rate(value["trigger_coverage"])} | {_display_rate(value["takeover_validity_rate"])} |')
    batch_seconds = metrics["timings"]["batch_elapsed_seconds"]
    batch_display = f"{batch_seconds:.2f} 秒" if batch_seconds is not None else "—（尚未结束或未记录）"
    lines += ["", f"批次总耗时：{batch_display}。", ""]
    lines += ["", "空分母显示 —。触发率以已有触发结果为分母；计划覆盖率和按计划计的成功比例见 metrics.json。", ""]
    lines += ["## 按模板等权的任务成功率", "", "| 模式 | 成功率 | 可评分／计划模板 | 可评分／计划实例 | 可评分／计划实例场景 |",
              "| --- | --- | --- | --- | --- |"]
    for mode, item in metrics["template_equal_weight"].items():
        display = f'{item["value"] * 100:.1f}%' if item["value"] is not None else "—"
        lines.append(f'| {mode} | {display} | {item["scorable_templates"]}/{item["planned_templates"]} | {item["scorable_instances"]}/{item["planned_instances"]} | {item["scorable_instance_scenarios"]}/{item["planned_instance_scenarios"]} |')
    lines += ["", "先估计每个实例／场景的重复试验成功率，再依次对场景、实例、模板等权平均；不可评分项不填作失败。覆盖不全时，这只是已有评分组的平均，不能视为完整任务集成绩；每组可评分／计划重复数及缺失场景见 metrics.json 的 scenario_rates。模板归属来自冻结的计划，历史无模板元数据时逐 task 单列。", "",
              "## 错误、未运行和执行成本", "",
              "| 模式 | 未运行 | 模型错误 | 准备 / 运行阶段 / 清理错误 | 接管无效 / 未触发 | 步数耗尽 | 已用决策步数均值 | 运行秒数均值 |", "| --- | --- | --- | --- | --- | --- | --- | --- |"]
    for mode, value in metrics["by_mode"].items():
        counts = value["counts"]
        def average(key):
            item = value["means"][key]
            return f'{item["value"]:.2f} (n={item["sample_count"]})' if item["value"] is not None else "— (n=0)"
        lines.append(f'| {mode} | {counts["not_run"]} | {counts["model_errors"]} | {counts["preparation_errors"]} / {counts["run_stage_errors"]} / {counts["cleanup_errors"]} | {counts["takeover_invalid"]} / {counts["not_triggered"]} | {counts["budget_exhausted"]} | {average("decisions_total")} | {average("run_seconds")} |')
    lines += ["", "清理失败会标记生命周期不完整，但已验证的模型成绩保留。评分规则v2下，正常耗尽预算或Agent明确声明失败已有确定结果，末态检查错误不撤销该失败；API、设备执行和准备错误仍单列。旧诊断记录不自动转为成绩。", "",
              "## 按 App" if compact else "## 按 App 与任务", "", "| 分组 | 值 | 模式 | 可评分 / 计划 | 任务成功率 | 条件恢复成功率 |", "| --- | --- | --- | --- | --- | --- |"]
    if any(value["counts"]["evaluation_errors"] for value in metrics["by_mode"].values()):
        # Keep this visible even if all trials have a valid failure score.
        notes = [f'{mode}：终态检查错误{value["counts"]["evaluation_errors"]}次，其中保留失败成绩{value["counts"]["scored_evaluation_errors"]}次'
                 for mode, value in metrics["by_mode"].items() if value["counts"]["evaluation_errors"]]
        # Insert before the following App section, not within its table.
        position = lines.index("## 按 App" if compact else "## 按 App 与任务")
        lines[position:position] = ["；".join(notes) + "。具体错误见 trials.csv / summary.json。", ""]
    numbering = {str(item["task_id"]): item["instance_id"] for item in metrics["task_numbering"]
                 if item["instance_id"] is not None}
    for group in (("app",) if compact else ("app", "task_id")):
        for name, modes in metrics["groups"][group].items():
            for mode, value in modes.items():
                counts = value["counts"]
                display = (f"实例 {numbering[name]}（task_id {name}）"
                           if group == "task_id" and name in numbering else name)
                if counts["planned"]:
                    lines.append(f'| {group} | {_md(display)} | {mode} | {counts["scorable"]} / {counts["planned"]} | {_display_rate(value["task_success_rate"])} | {_display_rate(value["conditional_recovery_success_rate"])} |')
    lines += ["", "## 按接管类型" if compact else "## 按接管场景与类型", "", "| 分组 | 值 | 可评分 / 计划 | 任务成功率 | 条件恢复成功率 |", "| --- | --- | --- | --- | --- |"]
    for group in (("takeover_type",) if compact else ("scenario_id", "takeover_type")):
        for name, modes in metrics["groups"][group].items():
            value = modes["takeover"]
            counts = value["counts"]
            lines.append(f'| {group} | {_md(name)} | {counts["scorable"]} / {counts["planned"]} | {_display_rate(value["task_success_rate"])} | {_display_rate(value["conditional_recovery_success_rate"])} |')
    lines += ["", "类型标签是预声明场景设计分类，不代表实测进度；可重叠且分组计数不能相加。3_or_4_progress_assistance 独立分组，不同时计入第3/4类。普通模式在全局只计一次，不按接管场景数量重复加权。", "",
              "## 配对对照", "", "只匹配相同 task、repetition 和完整 Agent 描述；逐场景比较，不合并重复使用的普通模式基线。差值是描述性结果，不代表因果提升。", ""]
    if compact:
        groups = metrics["paired"]["by_scenario"]
        baseline_ids = {pair["no_takeover"] for value in groups.values() for pair in value["trial_pairs"]}
        lines += [f'已匹配 {len(groups)} 个场景、{sum(value["pairs"] for value in groups.values())} 条场景内配对记录，'
                  f'涉及 {len(baseline_ids)} 次不同的普通模式基线。详细分场景配对、逐任务及模板分组见 `metrics.json`；逐次试验见 `trials.csv`。']
    else:
        lines += ["| 场景 | 配对数 | 普通任务成功率 | 接管任务成功率 | 成功率差（百分点） | 失败→成功 / 成功→失败 |", "| --- | --- | --- | --- | --- | --- |"]
        for scenario, value in metrics["paired"]["by_scenario"].items():
            lines.append(f'| {_md(scenario)} | {value["pairs"]} | {_display_rate(value["no_takeover_task_success_rate"])} | {_display_rate(value["takeover_task_success_rate"])} | {value["task_success_rate_difference"]["value"] * 100:+.1f} | {value["failure_to_success"]} / {value["success_to_failure"]} |')
    lines += ["", "## 分阶段耗时", "", "各列为秒数均值；括号内为具有实际计时的样本数，缺失计时不补零。", "",
              "| 模式 | 单次试验总耗时 | 环境恢复 | 条件准备 | Agent 执行 | 用户接管 | Runner 全程 |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for mode, value in metrics["by_mode"].items():
        displays = []
        for key in DURATION_FIELDS:
            duration = value["means"][key]
            displays.append(f'{duration["value"]:.2f} (n={duration["sample_count"]})'
                            if duration["value"] is not None else "— (n=0)")
        lines.append("| " + " | ".join([mode, *displays]) + " |")
    lines += ["", "Agent 执行时间包括截图、模型决策及动作／等待，排除初态检查、评估检查和用户接管；不是纯模型推理时延。Runner 全程包含上述阶段及检查开销。试验总耗时另包含环境恢复、条件准备与收集开销，分阶段耗时不要求相加等于总耗时。"]
    environment = metrics["environment_reset"]
    if environment["enabled"]:
        lines += ["", "## 实验环境恢复", "",
                  f'环境恢复成功率：{_display_rate(environment["reset_success_rate"])}；失败 {environment["failed_resets"]} 次，进行中 {environment["pending_resets"]} 次。', "",
                  f'已尝试准备的初态有效率：{_display_rate(environment["initial_state_validity_rate"])}；计划初态覆盖：{_display_rate(environment["initial_state_coverage"])}。', "",
                  "环境恢复用于独立试验之间的初态复位，不是 Agent 在用户接管后的恢复成绩。恢复失败保留已验证模型分数；未运行试验不计为模型失败。"]
        state = environment.get("device_state") or {}
        if state.get("status") == "RESULT_SAVED" and state.get("needs_recovery") is True:
            lines += ["", "结果已保存，设备将在下次试验前恢复。当前设备保留最后一次试验的状态；待恢复不计作恢复失败或模型失败。"]
        elif state.get("result_saved") is True and state.get("needs_recovery") is True:
            lines += ["", "已封存的结果保留；设备恢复尚未验证成功。本批次已停止，没有自动重试恢复。"]
        elif state.get("needs_recovery") is True:
            lines += ["", "设备现场已保留，尚未确认结果完整封存；下次恢复前必须先完成证据检查。本批次没有自动执行额外恢复。"]
        if environment["trials_with_deferred_post_restore"]:
            lines += ["", f'共有 {environment["trials_with_deferred_post_restore"]} 次试验封存后延后恢复；恢复计数只包括实际发起的操作。']
    lines += ["", "## 口径和文件", "", "- `summary.json` 保存逐试验成绩与生命周期摘要；`trials.csv` 是每个计划试验的扁平视图。",
              "- `metrics.json` 为机器可读报告：每个率包含分子、分母和 fraction 单位，每个均值包含样本数。",
              "- replay 与无模型 reference 单列为工程验证，不计入模型成功率。",
              "- 运行时长包括 Agent 执行与接管阶段，不等于模型推理耗时。缺少历史计时的数据保留 null。", ""]
    return "\n".join(lines)


def write_reports(directory, plan, summary):
    """Write deterministic report snapshots; callers own summary.json updates."""
    metrics = summarize(plan, summary)
    rows = _rows(plan, summary)
    target = Path(directory)
    target.mkdir(parents=True, exist_ok=True)
    fields = ["id", "instance_id", "numbering_version", "task_id", "app", "mode", "scenario_id", "takeover_types", "repetition", "agent", "scope",
              "status", "phase", "model_population", "excluded_reason", "scorable", "task_success", "recovery_success",
              "takeover_status", "termination_reason", "evaluation_status", "incomplete_lifecycle", "failed_phases",
              "decisions_total", "decisions_task", "decisions_prefix", "decisions_resume", "agent_gui_actions",
              "takeover_actions", "invalid_decisions", "run_seconds", "environment_enabled", "environment_baseline_id",
              "environment_generation", "environment_prepare_attempted", "environment_initial_state_verified", "result"]
    fields += ["model", "error_type", "error_message"]
    fields += [field for field in DURATION_FIELDS if field not in fields]
    fields += ["score_basis", "scoring_policy_version", "run_error_type", "run_error_message",
               "task_check_name", "task_check_status", "task_check_reason", "resume_check_status", "resume_check_reason"]
    fields += ["environment_verification_level", "environment_result_saved", "environment_restore_deferred",
               "template_id", "parameters_sha256"]
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        writer.writerow(row | {"takeover_types": ";".join(row["takeover_types"]),
                               "failed_phases": ";".join(str(v) for v in row["failed_phases"] if v)})
    documents = {"metrics.json": json.dumps(metrics, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
                 "trials.csv": output.getvalue(), "report.md": _markdown(metrics)}
    for name, content in documents.items():
        temporary = target / (name + ".tmp")
        temporary.write_text(content, encoding="utf-8", newline="")
        temporary.replace(target / name)
    return metrics
