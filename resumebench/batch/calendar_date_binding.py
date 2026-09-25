"""Pass verified Calendar preparation dates to a run without exposing receipts.

Only the new device-D+1 declaration opts in. Environment batches reuse the
immutable preparation-manifest digest already bound to the active generation;
legacy batches pin the freshly verified owner manifest directly. Standalone
runs without this option continue to freeze their date at run preflight.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from resumebench.evaluation.apps.calendar_instance_date import DECLARATION, _frozen_date


def requires_prepared_date(task, checker):
    config = getattr(checker, "config", {})
    rule = config.get("checks", {}).get(task.get("rule_key"), {})
    return (task.get("app") == "com.google.android.calendar"
            and rule.get("calendar_device_date") == {**DECLARATION, "offset_days": 1})


def load_prepared_date(path, sha256, *, task_id, device):
    """Read only authenticated helper-clock fields from the verified owner file."""
    path = Path(path)
    if (not path.is_absolute() or path.is_symlink() or not path.is_file()
            or not isinstance(sha256, str) or re.fullmatch(r"[0-9a-f]{64}", sha256) is None):
        raise ValueError("Calendar preparation requires an absolute owner manifest and SHA256")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != sha256:
        raise ValueError("Calendar preparation manifest changed before run")
    owner = json.loads(payload)
    if (not isinstance(owner, dict) or owner.get("scope") != "batch_legacy_fixture_ownership_v1"
            or owner.get("schema_version") != 1 or type(owner.get("schema_version")) is not int
            or owner.get("task_id") != task_id or type(owner.get("task_id")) is not int
            or owner.get("device") != device):
        raise ValueError("Calendar preparation belongs to another task/device or ownership schema")
    helper = owner.get("helper_report")
    result_path = Path(owner.get("helper_result", ""))
    if (not isinstance(helper, dict) or not result_path.is_absolute() or result_path.is_symlink()
            or not result_path.is_file()):
        raise ValueError("Calendar preparation helper evidence is missing")
    raw_helper = result_path.read_bytes()
    if (hashlib.sha256(raw_helper).hexdigest() != owner.get("helper_sha256")
            or json.loads(raw_helper) != helper or helper.get("passed") is not True
            or helper.get("scope") != "fixture_preparation_not_agent_evaluation"
            or helper.get("task_id") != task_id or type(helper.get("task_id")) is not int
            or helper.get("session_cleanup", {}).get("status") != "ok"):
        raise ValueError("Calendar preparation helper evidence changed or was not successful")
    clock = helper.get("fixture_clock")
    if (not isinstance(clock, dict) or clock.get("source") != "android_device_clock"
            or clock.get("device") != device or clock.get("timezone") != "Asia/Shanghai"
            or helper.get("fixture_date") != clock.get("local_date")):
        raise ValueError("Calendar preparation has no matching frozen device-clock evidence")
    frozen = {"source": "android_device_clock", "date": clock["local_date"], "serial": device,
              "timezone": clock["timezone"], "clock": {
                  "source": "android_device_clock", "serial": device,
                  "before": {"epoch_seconds": clock.get("before_epoch_seconds"), "timezone": clock["timezone"]},
                  "after": {"epoch_seconds": clock.get("after_epoch_seconds"), "timezone": clock["timezone"]}}}
    _frozen_date({"calendar_fixture_date": frozen, "serial": device})
    return frozen


def bind_run_stage(stage, *, task, checker, device, manifest, manifest_sha256=None):
    """Attach only after lifecycle verification; never change the frozen plan."""
    if not requires_prepared_date(task, checker):
        return stage
    if manifest is None:
        raise ValueError("Calendar D+1 run requires its verified preparation owner manifest")
    path = Path(manifest).resolve()
    digest = manifest_sha256 or hashlib.sha256(path.read_bytes()).hexdigest()
    load_prepared_date(path, digest, task_id=task["id"], device=device)
    output = deepcopy(stage)
    if any(flag in output["argv"] for flag in ("--calendar-preparation-manifest", "--calendar-preparation-sha256")):
        raise ValueError("Calendar preparation binding was already attached")
    output["argv"] += ["--calendar-preparation-manifest", str(path), "--calendar-preparation-sha256", digest]
    return output
