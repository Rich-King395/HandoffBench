"""Snapshot-backed preparation for guest online Apps without owned data.

Each trial receives a fresh preparation receipt. It is deliberately separate
from legacy business-data ownership manifests and is never reused to reset an
online account or to adopt data. Task results remain visible after the trial;
the next trial restores its accepted emulator snapshot before preparation.
"""
from __future__ import annotations

import json
from pathlib import Path
import re

from resumebench.paths import PROJECT_ROOT as ROOT
from resumebench.core.instances import get_instance, load_instances
from resumebench.batch.diagnostics import failure_message

APPS = {2054: "amazon", 2055: "amazon", 2056: "youtube", 2057: "youtube",
        2058: "amazon", 2059: "amazon", 2060: "youtube", 2061: "youtube"}
PARAMETER_SOURCES = {2055, 2058, 2059, 2057, 2060, 2061}
APPS.update({row["task_id"]: APPS[row["source_task_id"]] for row in load_instances().values()
             if row["source_task_id"] in PARAMETER_SOURCES})
PACKAGES = {"amazon": "com.amazon.mShop.android.shopping", "youtube": "com.google.android.youtube"}
TASK_IDS = frozenset(APPS)
SNAPSHOT_ONLY_TASK_IDS = TASK_IDS
IN_SESSION_REPLAY_TASK_IDS = frozenset(task_id for task_id, app in APPS.items() if app == "amazon")
RECEIPT_SCOPE = "online_app_preparation_receipt_not_ownership"
AUTOPLAY_ENABLED_CHECK = "youtube_2061_autoplay_on"


class LifecycleError(ValueError):
    pass


def helper_path(task_id):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise LifecycleError("Unsupported online App task")
    return ROOT / "scripts" / APPS[task_id] / "prepare.py"


def build_stage(task_id, phase, *, state="baseline", scenario_id=None, manifest=None,
                initialize=False, device_args=(), output, python):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise LifecycleError("Unsupported online App task")
    if phase != "prepare":
        raise LifecycleError("Online App tasks require --environment-baseline; no local cleanup/reset is supported")
    if state not in {"baseline", "entry"} or (state == "entry" and not scenario_id):
        raise LifecycleError("Online replay entry requires a bound scenario")
    if manifest is not None:
        raise LifecycleError("Online preparation cannot reuse a business ownership manifest")
    if type(initialize) is not bool:
        raise LifecycleError("initialize must be a boolean compatibility flag")
    if isinstance(device_args, dict):
        unknown = set(device_args) - {"device", "adb", "appium_url", "tasks_config"}
        if unknown:
            raise LifecycleError("Unknown online device arguments")
        device_args = [value for key in ("device", "adb", "appium_url", "tasks_config")
                       if key in device_args for value in ("--" + key.replace("_", "-"), str(device_args[key]))]
    argv = [str(python), str(helper_path(task_id)),
            "--task-id", str(task_id), "--state", state, "--output-dir", str(output), *map(str, device_args)]
    return {"argv": argv, "output": str(output), "timeout_seconds": 300, "result_layout": "direct"}


def extract_manifest(report):
    """No business-data ownership is produced by these read-only tasks."""
    return None


def extract_preparation_receipt(report):
    value = report.get("preparation_receipt") if isinstance(report, dict) else None
    if not isinstance(report, dict) or report.get("passed") is not True or not isinstance(value, str) or not value:
        return None
    return str(Path(value).resolve())


def _read_inside(value, directory):
    if not isinstance(value, str) or not value:
        raise LifecycleError("Missing online preparation evidence path")
    path = Path(value)
    if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(directory):
        raise LifecycleError("Online preparation evidence escapes its stage output")
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise LifecycleError("Online preparation evidence must be a JSON object")
        return path.resolve(), value
    except (OSError, ValueError) as exc:
        raise LifecycleError("Online preparation evidence is unreadable") from exc


def verify_stage(path, report, code, *, task, suite, state="baseline", phase="prepare", retained_session=False):
    """Recompute the planned initial/entry checks from retained UI/evidence."""
    task_id = task.get("id")
    if type(task_id) is not int or task_id not in TASK_IDS or phase != "prepare" or state not in {"baseline", "entry"}:
        raise LifecycleError("Unsupported online preparation phase or identity")
    if (type(retained_session) is not bool or retained_session
            and (task_id not in IN_SESSION_REPLAY_TASK_IDS or state != "entry")):
        raise LifecycleError("Retained sessions are only supported for Amazon engineering replay entry")
    # A failed helper may not have produced any receipt or final capture. Keep
    # its real exception category and report location, rather than presenting a
    # secondary missing-receipt error. Retain a bounded sanitized cause, with
    # raw UI/provider payloads excluded from the diagnostic summary.
    if (not isinstance(report, dict) or code != 0 or report.get("passed") is not True
            or report.get("error")):
        error = report.get("error") if isinstance(report, dict) else None
        error_type = error.get("type") if isinstance(error, dict) else None
        if (not isinstance(error_type, str) or len(error_type) > 120
                or not re.fullmatch(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)*", error_type)):
            error_type = "InvalidPreparationReport" if not isinstance(report, dict) else "UnspecifiedPreparationError"
        raise LifecycleError(failure_message(
            f"Online preparation failed: task_id={task_id}, error.type={error_type}, "
            f"exit_code={code}, result={Path(path).resolve()}", report))
    app = APPS[task_id]
    directory = Path(path).resolve().parent
    cleanup = report.get("session_cleanup")
    if not isinstance(cleanup, dict):
        raise LifecycleError("Online preparation session cleanup is missing")
    if retained_session:
        session_id = report.get("session_id")
        if (cleanup.get("status") != "retained_for_replay" or not isinstance(session_id, str)
                or not session_id.strip() or cleanup.get("session_id") != session_id):
            raise LifecycleError("Online replay preparation does not retain a bound Appium session")
    elif cleanup.get("status") != "ok":
        raise LifecycleError("Online preparation session cleanup must be ok")
    if (report.get("scope") != f"external_{app}_preparation" or report.get("task_id") != task_id
            or report.get("requested_state") != state or type(report.get("model_calls")) is not int
            or report["model_calls"] != 0
            or not isinstance(report.get("device"), str) or not report["device"]
            or task.get("app") != PACKAGES[app]):
        raise LifecycleError("Online preparation receipt does not match the planned stage")
    state_path, captured = _read_inside(report.get("final_state_path"), directory)
    receipt_path, receipt = _read_inside(report.get("preparation_receipt"), directory)
    expected = {"version": 1, "scope": RECEIPT_SCOPE, "task_id": task_id, "device": report["device"],
                "package": task["app"], "app_version": task["environment"]["app_version"],
                "requested_state": state, "goal": task["description"], "evidence": str(state_path),
                "baseline_restoration_required": True}
    if retained_session:
        expected["session_id"] = session_id
    if (any(receipt.get(key) != value for key, value in expected.items())
            or captured.get("serial") != report["device"]
            or receipt.get("final_check") != report.get("final_check")):
        raise LifecycleError("Online preparation evidence belongs to another task/device/state")
    scenario = suite.get("scenario") if state == "entry" else None
    if state == "entry" and (not scenario or scenario.get("task_id") != task_id):
        raise LifecycleError("Online replay entry requires the planned task scenario")
    # A replay checkpoint is not accepted as a normal task's initial state.
    from resumebench.batch.lifecycle_apps import audit_verdict
    verdict = audit_verdict(task, suite, captured, entry=state == "entry")
    if not verdict["passed"]:
        raise LifecycleError(failure_message("Recorded online preparation does not satisfy the formal initial/entry check",
                                             {"audit": verdict}))
    expected_final = ({scenario["entry_check"], scenario.get("replay_initial_check")}
                      if scenario else {task["preparation"]["initial_check"]})
    if not isinstance(report.get("final_check"), str) or report["final_check"] not in expected_final:
        raise LifecycleError("Online preparation final check differs from the planned state")
    result = {"status": "true", "check": verdict["check"], "entry_check": verdict["entry_check"],
            "preparation_receipt": str(receipt_path), "capture": str(state_path),
            "fixture_manifest": None, "business_data_ownership": False,
            "baseline_restoration_required": True}
    if retained_session:
        result["session_id"] = session_id
    if task_id == 2061:
        # Home does not expose the autoplay preference. Recompute the public
        # switch state from preparation's separate ON capture; neither the
        # helper's reported verdict nor an arbitrary check name is evidence.
        if report.get("autoplay_enabled_check") != AUTOPLAY_ENABLED_CHECK:
            raise LifecycleError("YouTube 2061 preparation requires the fixed autoplay enabled check")
        autoplay_path, autoplay_state = _read_inside(report.get("autoplay_enabled_evidence"), directory)
        if autoplay_state.get("serial") != report["device"]:
            raise LifecycleError("YouTube 2061 autoplay evidence belongs to another device")
        autoplay_verdict = suite["checks"].check(AUTOPLAY_ENABLED_CHECK, autoplay_state)
        if autoplay_verdict.get("status") != "true":
            raise LifecycleError("YouTube 2061 preparation did not independently establish autoplay enabled")
        result["autoplay_enabled"] = {"check": AUTOPLAY_ENABLED_CHECK,
                                     "capture": str(autoplay_path), "result": autoplay_verdict}
    instance = get_instance(task_id)
    if instance is not None and instance["source_task_id"] == 2061:
        # Parameter children must prove their declared initial polarity. Home
        # alone is insufficient, and the legacy seed's ON witness cannot be
        # reused for an OFF-to-ON task.
        initial_enabled = instance["parameters"].get("initial_enabled")
        if type(initial_enabled) is not bool:
            raise LifecycleError("Autoplay instance requires a boolean initial preference")
        expected_check = f"youtube_{task_id}_autoplay_{'on' if initial_enabled else 'off'}"
        if (report.get("autoplay_initial_check") != expected_check
                or report.get("autoplay_initial_enabled") is not initial_enabled):
            raise LifecycleError("Autoplay preparation witness differs from the declared instance initial state")
        autoplay_path, autoplay_state = _read_inside(report.get("autoplay_initial_evidence"), directory)
        if autoplay_state.get("serial") != report["device"]:
            raise LifecycleError("Autoplay initial evidence belongs to another device")
        autoplay_verdict = suite["checks"].check(expected_check, autoplay_state)
        if autoplay_verdict.get("status") != "true":
            raise LifecycleError("Autoplay preparation did not independently establish its initial preference")
        result["autoplay_initial"] = {"enabled": initial_enabled, "check": expected_check,
                                     "capture": str(autoplay_path), "result": autoplay_verdict}
    return result


def source_paths():
    result = [Path(__file__)]
    for app in sorted(set(APPS.values())):
        result.extend(sorted((ROOT / "scripts" / app).rglob("*.py")))
        result.extend(sorted((ROOT / "scripts" / app / "reference").glob("*.json")))
    return result
