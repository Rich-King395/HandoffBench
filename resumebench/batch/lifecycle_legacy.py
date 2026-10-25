"""Serial batch lifecycle for the calibrated Maps, Clock, Contacts and Calendar tasks.

The wrapper isolates legacy helper output, binds preparation evidence to one
physical device/task and verifies cleanup before releasing fixture ownership.
It never repairs an unknown state or supplies evidence to an Agent.
"""
from __future__ import annotations

import argparse
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
import hashlib
import importlib
import json
from pathlib import Path
import sys

from resumebench.core.instances import instances_for_source, source_task_id, get_instance, INSTANCE_PATH
from resumebench.batch.diagnostics import compact_error, failure_message

ROOT = Path(__file__).resolve().parents[2]
INSTANCE_IDS = frozenset(row["task_id"] for source in (157, 2001, 2002, 2003, 2004, 2005, 2006, 2008, 2009, 2010, 2011)
                        for row in instances_for_source(source))
TASK_IDS = frozenset((157, *range(2001, 2012))) | INSTANCE_IDS
SCOPE = "batch_legacy_fixture_not_agent_evaluation"
OWNER_SCOPE = "batch_legacy_fixture_ownership_v1"
ROLLBACK = {2004: "contacts_2004_discard_update", 2006: "calendar_2006_discard_reschedule"}
APPS = {157: "maps", 2001: "clock", 2002: "contacts", 2003: "calendar",
        2004: "contacts", 2005: "clock", 2006: "calendar", 2007: "maps",
        2008: "clock", 2009: "contacts", 2010: "calendar", 2011: "maps"}
APPS.update({tid: APPS[source_task_id(tid)] for tid in INSTANCE_IDS})


class LifecycleError(ValueError):
    pass


def _read(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise LifecycleError("Lifecycle evidence must be a JSON object")
    return value


def _write(path, value):
    Path(path).write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _contained(path, root):
    path = Path(path).resolve()
    if not path.is_relative_to(Path(root).resolve()) or not path.is_file():
        raise LifecycleError("Fixture evidence is missing or escapes its stage directory")
    return path


def helper_path(task_id):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise LifecycleError("Unsupported legacy task")
    suffix = "instance" if task_id in INSTANCE_IDS else str(task_id)
    return ROOT / f"scripts/{APPS[task_id]}/prepare_{APPS[task_id]}_{suffix}.py"


def helper_state(task_id, phase, state, scenario_id):
    helper_path(task_id)
    if phase not in ("prepare", "cleanup") or state not in ("baseline", "entry", "clean", "checkpoint"):
        raise LifecycleError("Unsupported legacy lifecycle state/phase")
    if phase == "cleanup":
        if source_task_id(task_id) in (2003, 157, 2007, 2001, 2002):
            return "baseline"
        return "cleanup" if source_task_id(task_id) in (2006, 2010) else "clean"
    if state in ("clean", "checkpoint"):
        raise LifecycleError("Legacy tasks require baseline or entry preparation")
    if state == "entry" and not scenario_id:
        raise LifecycleError("Replay entry requires its task-specific scenario")
    return "rollback_entry" if state == "entry" and scenario_id == ROLLBACK.get(task_id) else state


def build_stage(task_id, phase, *, state="baseline", scenario_id=None, manifest=None,
                initialize=False, device_args=(), output, python):
    desired = helper_state(task_id, phase, state, scenario_id)
    if type(initialize) is not bool or (phase == "cleanup" and initialize):
        raise LifecycleError("Cleanup cannot initialize fixture ownership")
    if (manifest is None) != initialize:
        raise LifecycleError("Supply the original owner manifest or initialize a fresh fixture")
    if isinstance(device_args, dict):
        device_args = [piece for key in ("device", "adb", "appium_url", "tasks_config")
                       if key in device_args for piece in ("--" + key.replace("_", "-"), str(device_args[key]))]
    argv = [str(python), "-m", "resumebench.batch.lifecycle_legacy", "--task-id", str(task_id),
            "--phase", phase, "--state", state, "--output-dir", str(output), *map(str, device_args)]
    if scenario_id:
        argv += ["--scenario", scenario_id]
    argv += ["--initialize"] if initialize else ["--manifest", str(manifest)]
    return {"argv": argv, "output": str(output), "timeout_seconds": 600,
            "result_layout": "direct", "helper_state": desired}


def source_paths():
    paths = {Path(__file__).resolve(), ROOT / "resumebench/batch/legacy_guards.py", INSTANCE_PATH}
    for app in set(APPS.values()):
        paths.update((ROOT / "scripts" / app).glob("*.py"))
    return sorted(paths)


def extract_manifest(report):
    return report.get("fixture_manifest") if report.get("phase") == "prepare" and report.get("passed") is True else None


def load_owner(path, *, task_id, device):
    owner = _read(path)
    if (owner.get("scope") != OWNER_SCOPE or owner.get("task_id") != task_id
            or owner.get("device") != device or owner.get("schema_version") != 1
            or not isinstance(owner.get("helper_report"), dict)):
        raise LifecycleError("Manifest is not the original batch ownership record for this task/device")
    result = Path(owner.get("helper_result", ""))
    if (not result.is_file() or hashlib.sha256(result.read_bytes()).hexdigest() != owner.get("helper_sha256")
            or _read(result) != owner["helper_report"] or owner["helper_report"].get("passed") is not True):
        raise LifecycleError("Original preparation receipt is missing, altered or unsuccessful")
    return owner


def helper_arguments(args, owner, output):
    desired = helper_state(args.task_id, args.phase, args.state, args.scenario)
    argv = ["--state", desired, "--device", args.device, "--adb", args.adb,
            "--appium-url", args.appium_url, "--tasks-config", str(args.tasks_config),
            "--output-dir", str(output)]
    reused = owner is not None
    task_id = args.task_id
    if task_id in INSTANCE_IDS:
        argv += ["--task-id", str(task_id)]
    operation = source_task_id(task_id)
    if operation == 2001 and reused:
        argv += ["--remove-test-alarm"]
    elif operation == 2002 and reused:
        argv += ["--remove-test-contact"]
    elif operation == 2003:
        if args.phase == "prepare":
            argv += ["--seed-local-calendar"]
        if reused:
            argv += ["--remove-test-event"]
    elif operation == 2004:
        if args.phase == "prepare":
            argv += ["--seed-test-contact"]
        if reused:
            argv += ["--reset-test-contact"]
    elif operation in (2005, 2008) and reused:
        argv += ["--reset-test-alarm"]
    elif operation == 2006:
        if args.phase == "prepare":
            argv += ["--seed-local-calendar", "--seed-test-event"]
        if reused:
            argv += ["--remove-test-event", "--discard-test-editor"]
    elif operation == 2009:
        if args.phase == "prepare":
            argv += ["--seed-test-contacts"]
        if reused:
            argv += ["--reset-test-contacts"]
    elif operation == 2010:
        if args.phase == "prepare":
            argv += ["--seed-local-calendar", "--seed-test-events"]
        if reused:
            native = _contained(Path(owner["helper_result"]).parent / "fixture_manifest.json",
                                Path(owner["helper_result"]).parent)
            if _read(native) != owner["helper_report"].get("fixture_manifest"):
                raise LifecycleError("Calendar 2010 original event-ID manifest changed")
            argv += ["--remove-test-events", "--fixture-manifest", str(native)]
    elif operation == 2011 and (reused or task_id in INSTANCE_IDS):
        argv += ["--reset-distance-units"]
    return argv


def _helper_report_checks(task_id, report, desired):
    scope = (f"external_maps_{task_id}_preparation" if APPS[task_id] == "maps" else
             f"external_contacts_{task_id}_preparation" if source_task_id(task_id) == 2009 else
             "fixture_preparation_not_agent_evaluation")
    if (report.get("passed") is not True or report.get("scope") != scope
            or report.get("requested_state") != desired or report.get("model_calls") != 0
            or report.get("session_cleanup", {}).get("status") != "ok"
            or ("task_id" in report and report["task_id"] != task_id)):
        raise LifecycleError(failure_message("Underlying helper did not complete the requested lifecycle state", report))


def _last_state(path, child):
    captures = child.get("captures")
    if not isinstance(captures, list) or not captures:
        raise LifecycleError("Preparation has no captured final UI")
    evidence_path = _contained(Path(captures[-1]) / "state.json", path.parent)
    state = _read(evidence_path)
    if "fixture_date" in child:
        from resumebench.evaluation.apps.calendar_instance_date import freeze_calendar_fixture_date
        frozen = freeze_calendar_fixture_date(state)
        if frozen["date"] != child["fixture_date"]:
            raise LifecycleError("Prepared Calendar date differs from device capture")
        state["calendar_fixture_date"] = frozen
    inventory = child.get("final_inventory", child.get("baseline_inventory"))
    if isinstance(inventory, dict) and "calendars" in inventory:
        state["calendar_provider"] = {**inventory, "status": "ok", "source_authority": "content://com.android.calendar"}
    snapshots = child.get("provider_snapshots")
    if snapshots:
        state["contacts_provider"] = _read(_contained(snapshots[-1], path.parent))
    if "final_preferences" in child:
        state["maps_preferences"] = child["final_preferences"]
    return state, evidence_path


def _clean_inventory(task_id, child, state):
    operation = source_task_id(task_id)
    if operation in (2001, 2005, 2008):
        from scripts.clock.prepare_clock_2001 import BASELINE
        module = importlib.import_module(f"scripts.clock.prepare_clock_{2001 if task_id in INSTANCE_IDS else task_id}")
        inventory = module.inspect_alarm_list(state)
        if set(inventory) != set(BASELINE) or any(item["expanded"] for item in inventory.values()):
            raise LifecycleError("Clock cleanup did not preserve exactly the two collapsed original alarms")
        return inventory
    if operation in (2002, 2004, 2009):
        from scripts.contacts.prepare_contacts_2002 import inspect_contact_list
        inventory = inspect_contact_list(state)
        if inventory.get("count") != 0:
            raise LifecycleError("Contacts cleanup is not the empty baseline")
        if operation == 2004 and child.get("final_provider_fixture", {}).get("kind") != "empty":
            raise LifecycleError("Contacts edit cleanup left provider rows")
        if operation == 2009 and child.get("final_provider_fixture") != {"objects": {}, "bindings": {}}:
            raise LifecycleError("Favorite duo cleanup left provider objects")
        return inventory
    if operation in (2003, 2006, 2010):
        inventory = state.get("calendar_provider", {})
        from scripts.calendar.prepare_calendar_2003 import inspect_home
        inspect_home(state)
        if inventory.get("event_count") != 0 or inventory.get("events") != [] or inventory.get("calendar_count") != 1:
            raise LifecycleError("Calendar cleanup did not preserve its empty owned local container")
        return inventory
    return None


def verify_stage(path, report, code, *, task, suite, state="baseline", phase="prepare"):
    path = Path(path)
    desired = helper_state(task["id"], phase, state, report.get("scenario_id"))
    if (code != 0 or report.get("passed") is not True or report.get("scope") != SCOPE
            or report.get("task_id") != task["id"] or report.get("phase") != phase
            or report.get("requested_state") != state or report.get("helper_state") != desired
            or report.get("model_calls") != 0 or report.get("session_cleanup", {}).get("status") != "ok"):
        raise LifecycleError(failure_message("Legacy wrapper failed its lifecycle receipt contract",
                                             report, child_root=path.resolve().parent))
    if report.get("task_config") != task or report.get("checks_config") != suite["checks"].config:
        raise LifecycleError("Lifecycle configuration differs from the frozen batch context")
    if phase == "prepare" and state == "entry" and report.get("scenario_id") != suite["scenario"]["id"]:
        raise LifecycleError("Lifecycle entry belongs to a different scenario")
    child_path = _contained(report.get("helper_result", ""), path.parent)
    if hashlib.sha256(child_path.read_bytes()).hexdigest() != report.get("helper_sha256"):
        raise LifecycleError("Underlying helper receipt changed after collection")
    child = _read(child_path)
    _helper_report_checks(task["id"], child, desired)
    if source_task_id(task["id"]) == 2002:
        contacts = _read(_contained(report.get("final_contacts_provider", ""), path.parent))
        if contacts.get("status") != "ok" or any(contacts.get(name) != 0 for name in ("contact_count", "raw_contact_count", "data_count")):
            raise LifecycleError("Creation-task lifecycle did not leave all Contacts provider tables empty")
    if source_task_id(task["id"]) not in (157, 2007) and report.get("ownership_guard", {}).get("passed") is not True:
        raise LifecycleError("No pre-mutation ownership proof was recorded")
    observed, capture_path = _last_state(child_path, child)
    if phase == "cleanup" and source_task_id(task["id"]) not in (157, 2007, 2011):
        inventory = _clean_inventory(task["id"], child, observed)
        check = "verified_empty_owned_fixture"
    else:
        check = (suite["scenario"]["entry_check"] if phase == "prepare" and state == "entry"
                 else task["preparation"]["initial_check"])
        verdict = suite["checks"].check(check, observed)
        if verdict.get("status") != "true":
            raise LifecycleError(failure_message(f"Final lifecycle evidence fails {check}", {"verification": verdict}))
        inventory = None
    if phase == "prepare":
        manifest = _contained(report.get("fixture_manifest", ""), path.parent)
        owner = load_owner(manifest, task_id=task["id"], device=report.get("device"))
        if owner["helper_result"] != str(child_path):
            raise LifecycleError("Fixture ownership does not refer to this preparation")
    elif report.get("fixture_manifest") is not None:
        raise LifecycleError("Cleaned legacy fixtures must release their previous ownership record")
    return {"status": "true", "check": check, "capture": str(capture_path),
            "inventory": inventory, "fixture_manifest": extract_manifest(report)}


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--task-id", type=int, required=True)
    result.add_argument("--phase", choices=("prepare", "cleanup"), required=True)
    result.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    result.add_argument("--scenario")
    result.add_argument("--manifest", type=Path)
    result.add_argument("--initialize", action="store_true")
    result.add_argument("--device", required=True)
    result.add_argument("--adb", required=True)
    result.add_argument("--appium-url", default="http://127.0.0.1:4723")
    result.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    result.add_argument("--output-dir", type=Path, required=True)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise LifecycleError("Lifecycle output must be a fresh empty directory")
    report = {"schema_version": 1, "scope": SCOPE, "task_id": args.task_id, "phase": args.phase,
              "device": args.device, "requested_state": args.state, "scenario_id": args.scenario,
              "passed": False, "model_calls": 0, "fixture_manifest": None,
              "started_at": datetime.now(timezone.utc).isoformat()}
    try:
        # Reuse the pure validation contract before reading ownership or touching a device.
        stage = build_stage(args.task_id, args.phase, state=args.state, scenario_id=args.scenario,
                            manifest=args.manifest, initialize=args.initialize, output=output,
                            device_args=[], python=sys.executable)
        report["helper_state"] = stage["helper_state"]
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="takeover" if args.scenario else "no_takeover", scenario_id=args.scenario)
        task = next(item for item in suite["tasks"] if item["id"] == args.task_id)
        report.update(task_config=task, checks_config=suite["checks"].config)
        if args.scenario and suite["scenario"]["task_id"] != args.task_id:
            raise LifecycleError("Scenario belongs to another task")
        owner = load_owner(args.manifest, task_id=args.task_id, device=args.device) if args.manifest else None
        helper_args = helper_arguments(args, owner, output / "helper")
        module = importlib.import_module(".".join(helper_path(args.task_id).relative_to(ROOT).with_suffix("").parts))
        from resumebench.batch.legacy_guards import ownership_context
        old_argv = sys.argv
        try:
            sys.argv = [str(helper_path(args.task_id)), *helper_args]
            with (output / "helper.stdout.log").open("w") as stdout, (output / "helper.stderr.log").open("w") as stderr:
                with ownership_context(args.task_id, owner=owner, device=args.device, adb=args.adb) as context:
                    with redirect_stdout(stdout), redirect_stderr(stderr):
                        helper_code = module.main()
                    report["ownership_guard"] = context["initial_guard"]
        finally:
            sys.argv = old_argv
        candidates = list((output / "helper").glob("*/result.json"))
        if len(candidates) != 1:
            raise LifecycleError("Expected exactly one isolated legacy helper result")
        child_path = candidates[0].resolve()
        child = _read(child_path)
        report.update(helper_result=str(child_path), helper_sha256=hashlib.sha256(child_path.read_bytes()).hexdigest(),
                      session_cleanup=child.get("session_cleanup"), helper_exit_code=helper_code)
        if helper_code != 0:
            raise LifecycleError(failure_message("Underlying fixture helper failed; retain its logs and do not retry", child))
        _helper_report_checks(args.task_id, child, stage["helper_state"])
        if source_task_id(args.task_id) == 2002:
            from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
            contacts = read_contacts_snapshot(args.adb, args.device)
            contacts_path = output / "final_contacts_provider.json"
            _write(contacts_path, contacts)
            report["final_contacts_provider"] = str(contacts_path)
        if args.phase == "prepare":
            owner_path = output / "ownership.json"
            owner = {"schema_version": 1, "scope": OWNER_SCOPE, "task_id": args.task_id, "device": args.device,
                     "helper_result": str(child_path), "helper_sha256": report["helper_sha256"], "helper_report": child,
                     "ownership_scope": "complete_visible_calibrated_alarm_inventory_no_database_id" if APPS[args.task_id] == "clock"
                                        else "private_persisted_ids_or_empty_creation_baseline"}
            _write(owner_path, owner)
            report["fixture_manifest"] = str(owner_path)
        report["passed"] = True
        report["verification"] = verify_stage(output / "result.json", report, 0, task=task, suite=suite,
                                               state=args.state, phase=args.phase)
    except Exception as exc:
        report["passed"] = False
        report["error"] = compact_error(exc, phase=args.phase)
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    _write(output / "result.json", report)
    print(json.dumps({"directory": str(output), "passed": report["passed"], "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
