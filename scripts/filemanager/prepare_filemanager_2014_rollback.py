"""Build the 2014 rollback checkpoint through the visible file-manager UI.

This is external calibration preparation, never an Agent run. First restore the
existing manifest-owned baseline; then move only flight.txt with the already
calibrated declarative forward flow. Do not synthesize partial task progress with
shell mv/cp or replace the ordinary task initial-state contract.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.evaluation.checks import Checker
from resumebench.core.config import load_suite
from resumebench.evaluation.apps.file_evidence import read_files_snapshot
from resumebench.core.runner import RunRecorder
from resumebench.core.takeover import execute_takeover
from scripts.filemanager.prepare import (
    FileManagerPreparer, PreparationError, fixture_task, initial_files_rule,
    visible_directory_rule, PREFIX, CANONICAL_PARENT,
)

TASK_ID = 2014
SCENARIO_ID = "filemanager_2014_return_flight_to_inbox"
ENTRY_CHECK = "filemanager_2014_rollback_entry"
CHECKPOINT_CHECK = "filemanager_2014_rollback_checkpoint"
FORWARD_SCENARIO = "filemanager_2014_move_first_booking"


def rollback_entry_rule():
    return visible_directory_rule(["Internal", "ResumeBench", "2014", "Archive"],
                                  ["archive-note.txt", "flight.txt"])


def checkpoint_files_rule(*, ui_check=None):
    rule = initial_files_rule(TASK_ID, ui_check=ui_check)
    rule["files"]["Archive/flight.txt"] = rule["files"].pop("Inbox/flight.txt")
    return rule


def inbox_locator():
    return {"by": "xpath", "value":
        './/*[@resource-id="' + PREFIX + 'item_frame" and @enabled="true"]'
        '[.//*[@resource-id="' + PREFIX + 'item_name" and @text="Inbox"]]',
        "within": {"by": "id", "value": PREFIX + "items_list"}}


class PreparationRecorder(RunRecorder):
    """Reuse bounded flow evidence with an explicit external-preparation actor."""
    def event(self, event, data, *, actor="evaluator", phase="task"):
        super().event(event, data, actor="preparation", phase="checkpoint_preparation")

    def capture(self, device, *, actor, phase, deadline=None):
        return super().capture(device, actor="preparation", phase="checkpoint_preparation",
                               deadline=deadline)

    def execute_control(self, device, action, *, deadline):
        self.device_actor, self.device_phase = "preparation", "checkpoint_preparation"
        return device.execute_control(action, deadline=deadline)


def prepare_checkpoint(device, directory, report, suite, *, fixture_manifest,
                       reset_owned_files=False):
    """Build and verify a checkpoint without changing registered initial checks."""
    if fixture_manifest is None:
        raise PreparationError("The existing 2014 ownership manifest is required")
    if suite["scenario"]["id"] != FORWARD_SCENARIO:
        raise PreparationError("Checkpoint preparation requires the calibrated forward scenario")
    task = next((t for t in suite["tasks"] if t["id"] == TASK_ID), None)
    if task is None:
        raise PreparationError("Task 2014 is missing from the registered suite")
    fixture_task(TASK_ID, task)
    directory = Path(directory)
    report.update(task_id=TASK_ID, scenario_id=SCENARIO_ID, model_calls=0,
                  requested_state="rollback_entry", task_initial_state=False,
                  scope="checkpoint_preparation_not_agent_evaluation")
    worker = FileManagerPreparer(device, TASK_ID, directory, report)
    report["environment"] = device.preflight(task, deadline=worker.deadline)
    worker.run("baseline", reset_owned_files=reset_owned_files,
               fixture_manifest=fixture_manifest)
    recorder = PreparationRecorder(directory / "gui_prefix")
    action = {"op": "click", "target": inbox_locator()}
    recorder.event("prepare_open_inbox", {"action": action})
    execution = recorder.execute_control(device, action, deadline=worker.deadline)
    if execution is False or (isinstance(execution, dict) and execution.get("success") is False):
        raise PreparationError("Opening Inbox failed")
    worker.wait_page("entry")
    flow = deepcopy(suite["flow"])
    flow["timeout_seconds"] = min(flow["timeout_seconds"],
                                  max(1, worker.deadline - time.monotonic()))
    report["preparation_flow"] = deepcopy(flow)
    result = execute_takeover(device=device, checker=suite["checks"], flow=flow,
                              recorder=recorder)
    report["gui_prefix_result"] = result
    if result["status"] != "VALID":
        raise PreparationError("The GUI forward move did not reach the rollback checkpoint")
    captured = recorder.capture(device, actor="preparation", phase="checkpoint_preparation",
                                deadline=worker.deadline)
    evidence = read_files_snapshot(device.adb_path, device.serial,
                                  "/sdcard/ResumeBench/2014", deadline=worker.deadline)
    checker = Checker({"version": 6, "checks": {
        ENTRY_CHECK: rollback_entry_rule(),
        CHECKPOINT_CHECK: checkpoint_files_rule(ui_check=ENTRY_CHECK)}})
    verdict = checker.check(CHECKPOINT_CHECK, {**captured, "android_files": evidence})
    report["checkpoint_check"] = verdict
    report["checkpoint_file_evidence"] = evidence
    if verdict["status"] != "true":
        raise PreparationError("Rollback checkpoint files or visible Archive do not match")
    report.update(final_check=CHECKPOINT_CHECK,
                  final_directory=f"{CANONICAL_PARENT}/2014/Archive")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-manifest", type=Path, required=True)
    parser.add_argument("--reset-owned-files", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path,
                        default=ROOT / "artifacts/filemanager-2014-rollback-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"passed": False, "scope": "checkpoint_preparation_not_agent_evaluation",
              "task_id": TASK_ID, "scenario_id": SCENARIO_ID, "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(),
              "requested_state": "rollback_entry", "task_initial_state": False,
              "reset_owned_files_authorized": args.reset_owned_files}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        suite = load_suite(args.tasks_config, mode="takeover", scenario_id=FORWARD_SCENARIO)
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        prepare_checkpoint(device, directory, report, suite,
                           fixture_manifest=args.fixture_manifest,
                           reset_owned_files=args.reset_owned_files)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if getattr(exc, "report", None) is not None:
            report["file_fixture"] = exc.report
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"directory": str(directory), "passed": report["passed"],
                      "task_id": TASK_ID, "fixture_manifest": report.get("fixture_manifest"),
                      "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
