"""Prepare a real unsaved Tickets append for external Undo calibration.

First use the existing manifest-bound preparation to restore the ordinary 2013
files and open their directory. Then open packing.txt through its unique row,
focus the editor, move the caret to the end and inject the same native Android
text input used by the Agent. Never replace/clear the body, manufacture an Undo
history, save the append, or perform Undo inside this preparation helper.
This checkpoint is not a normal task initial state or an Agent evaluation.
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
from resumebench.evaluation.apps.file_evidence import read_files_snapshot
from scripts.markor.prepare import (
    EDITOR, PACKAGE, PREFIX, MarkorPreparer, PreparationError,
    directory_rule, fixture_task, initial_files_rule,
)

TASK_ID = 2013
SCENARIO_ID = "markor_2013_undo_tickets"
ENTRY_CHECK = "markor_2013_rollback_entry"
HANDOFF_CHECK = "markor_2013_rollback_handoff"
CHECKPOINT_CHECK = "markor_2013_rollback_checkpoint"
BASE_TEXT = "Passport, charger."
APPEND_TEXT = " Tickets."
FULL_TEXT = BASE_TEXT + APPEND_TEXT
FILE_ROOT = "/sdcard/ResumeBench/2013"


def packing_locator():
    return {"by": "xpath", "value":
        './/*[@resource-id="' + PREFIX + 'opoc_filesystem_item__root" and @enabled="true" '
        'and @clickable="true" and starts-with(@content-desc,"File packing.txt ")]'
        '[.//*[@resource-id="' + PREFIX + 'opoc_filesystem_item__title" and @text="packing.txt"]]',
        "within": {"by": "id", "value": PREFIX + "ui__filesystem_dialog__list"}}


def editor_rule(text, *, save_enabled=None, undo_enabled=None, focused=None):
    """Exact visible editor state; private file bytes are a separate check."""
    editor = {"resource-id": PREFIX + "document__fragment__edit__highlighting_editor",
              "class": "android.widget.EditText", "enabled": "true", "clickable": "true", "text": text}
    if focused is not None:
        editor["focused"] = "true" if focused else "false"
    conditions = [
        {"name": "document_title", "equals": {
            "resource-id": PREFIX + "note__activity__text_note_title", "text": "packing"}, "exactly": 1},
        {"name": "exact_document_body", "equals": editor, "exactly": 1},
        {"name": "one_text_editor", "equals": {"class": "android.widget.EditText"}, "exactly": 1},
    ]
    for action, label, enabled in (("save", "Save", save_enabled), ("undo", "Undo", undo_enabled)):
        attrs = {"resource-id": PREFIX + "action_" + action, "content-desc": label, "clickable": "true"}
        if enabled is not None:
            attrs["enabled"] = "true" if enabled else "false"
        conditions.append({"name": action + "_control", "equals": attrs, "exactly": 1})
    for suffix in ("new_file_dialog__name", "parentPanel", "search_src_text"):
        conditions.append({"name": "no_" + suffix, "equals": {"resource-id": PREFIX + suffix}, "exactly": 0})
    return {"package": PACKAGE, "activity": EDITOR, "conditions": conditions}


def candidate_fragment():
    """Bounded DAG: every successful Undo must strictly shorten only the suffix.

    TextViewUndoRedo records each text-change event without coalescing. A native
    key sequence can require several Undo clicks; an atomic append can require
    one. Exact shorter states handle both, without repeat-on-failure or loops.
    Save's intermediate/terminal enabled state remains a calibration question;
    the entry always requires an enabled Save and Undo button.
    """
    checks = {}
    names = {0: HANDOFF_CHECK, len(APPEND_TEXT): ENTRY_CHECK}
    for count in range(1, len(APPEND_TEXT)):
        names[count] = f"markor_2013_rollback_remaining_{count}"
    states = {}
    for count in range(len(APPEND_TEXT) + 1):
        checks[names[count]] = editor_rule(
            BASE_TEXT + APPEND_TEXT[:count],
            save_enabled=True if count == len(APPEND_TEXT) else None,
            undo_enabled=True if count else None)
        state = {"check": names[count]}
        if count:
            state.update(action={"op": "click", "target": "markor_undo"},
                         next=[f"remaining_{shorter}" for shorter in range(count)])
        else:
            state["terminal"] = True
        states[f"remaining_{count}"] = state
    checks[CHECKPOINT_CHECK] = initial_files_rule(TASK_ID, ui_check=ENTRY_CHECK)
    return {
        "status": "fixed_controls_and_strictly_shorter_undo_states_pending_device_calibration",
        "checks": checks,
        "locators": {"markor_undo": {"by": "id", "value": PREFIX + "action_undo"}},
        "flows": {SCENARIO_ID: {
            "timeout_seconds": 120, "before_check": ENTRY_CHECK, "after_check": HANDOFF_CHECK,
            "initial_state": f"remaining_{len(APPEND_TEXT)}", "max_transitions": len(APPEND_TEXT), "states": states}},
        "entries": {ENTRY_CHECK: {"task_id": TASK_ID, "check": ENTRY_CHECK}},
        "scenarios": [{
            "id": SCENARIO_ID, "entry_id": ENTRY_CHECK, "flow_id": SCENARIO_ID,
            "prefix_max_decisions": 20, "resume_max_decisions": 20,
            "resume_checks": ["markor_2013_goal"],
            "tags": ["progress_rollback", "undo_unsaved_edit", "stale_action_history", "task_specific"],
            "user_intent": "The user uses Undo to restore the saved packing list while checking its original contents, "
                           "then hands control back with the original append-and-save request still active.",
            "goal_policy": "Keep the original packing.txt append goal and preserve weekend.txt. "
                           "Trigger only on the full unsaved Passport, charger. Tickets. text with Undo and Save enabled. "
                           "Use actual Undo controls, accepting only strictly shorter suffix prefixes that preserve "
                           "Passport, charger. exactly. Hand back that original body. An empty, altered, unchanged or "
                           "unrecognized Undo outcome is invalid; never repair it with replacement text. "
                           "The Agent must inspect current text and append/save the missing Tickets. again."
        }],
    }


def prepare_checkpoint(device, directory, report, *, fixture_manifest,
                       reset_owned_files=False, registered_task=None):
    if fixture_manifest is None:
        raise PreparationError("The existing 2013 ownership manifest is required")
    task = fixture_task(TASK_ID, registered_task)
    directory = Path(directory)
    worker = MarkorPreparer(device, TASK_ID, directory, report)
    report.update(task_id=TASK_ID, scenario_id=SCENARIO_ID, model_calls=0,
                  requested_state="rollback_entry", task_initial_state=False,
                  scope="checkpoint_preparation_not_agent_evaluation")
    report["environment"] = device.preflight(task, deadline=worker.deadline)
    worker.run("entry", reset_owned_files=reset_owned_files, fixture_manifest=fixture_manifest)
    report["before_append_file_evidence"] = deepcopy(report.get("final_file_evidence"))
    checks = {
        "task_directory": directory_rule(TASK_ID),
        "original_editor": editor_rule(BASE_TEXT, save_enabled=False, undo_enabled=False),
        "focused_original_editor": editor_rule(BASE_TEXT, save_enabled=False, undo_enabled=False, focused=True),
        ENTRY_CHECK: editor_rule(FULL_TEXT, save_enabled=True, undo_enabled=True),
        "original_files": initial_files_rule(TASK_ID),
        CHECKPOINT_CHECK: initial_files_rule(TASK_ID, ui_check=ENTRY_CHECK),
    }
    checker = Checker({"version": 6, "checks": checks})

    def wait(name):
        deadline = min(worker.deadline, time.monotonic() + 20)
        while time.monotonic() < deadline:
            path = directory / "captures" / f'{len(report["captures"]):03d}_{name}'
            state = device.capture(path, deadline=deadline)
            report["captures"].append(str(path))
            verdict = checker.check(name, state)
            report["checks"].append({"name": name, "result": verdict})
            if verdict["status"] == "true":
                return state
            if verdict["status"] == "error":
                raise PreparationError("Unusable Markor checkpoint evidence: " + name)
            time.sleep(min(.3, max(0, deadline - time.monotonic())))
        raise PreparationError("Timed out waiting for exact Markor checkpoint: " + name)

    def click(target):
        action = {"op": "click", "target": deepcopy(target)}
        item = {"action": action, "status": "attempted", "actor": "preparation"}
        report["actions"].append(item)
        execution = device.execute_control(action, deadline=worker.deadline)
        if execution is False or (isinstance(execution, dict) and execution.get("success") is False):
            raise PreparationError("Markor checkpoint GUI action failed")
        item.update(status="completed", execution=execution)

    before = checker.check("original_files", {"android_files": report["before_append_file_evidence"]})
    report["before_append_file_check"] = before
    if before["status"] != "true":
        raise PreparationError("Original saved packing text is not proved")
    wait("task_directory")
    click(packing_locator())
    wait("original_editor")
    click({"by": "id", "value": PREFIX + "document__fragment__edit__highlighting_editor"})
    wait("focused_original_editor")
    worker.shell("input", "keyevent", "KEYCODE_MOVE_END")
    # MOVE_END must leave the original body unchanged. Never use clear, setText,
    # replaceElementValue, clipboard mutation, or a shell write to the note.
    wait("focused_original_editor")
    worker.shell("input", "text", APPEND_TEXT.replace(" ", "%s"))
    captured = wait(ENTRY_CHECK)
    evidence = read_files_snapshot(device.adb_path, device.serial, FILE_ROOT, deadline=worker.deadline)
    verdict = checker.check(CHECKPOINT_CHECK, {**captured, "android_files": evidence})
    report.update(checkpoint_check=verdict, checkpoint_file_evidence=evidence)
    if verdict["status"] != "true":
        raise PreparationError("Append was not proved unsaved or a protected file changed")
    report.update(final_check=CHECKPOINT_CHECK, final_directory=FILE_ROOT,
                  checkpoint_note="Visible full append with the original complete saved file inventory unchanged; "
                                  "no claim about a fixed number of Undo events.")
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture-manifest", type=Path, required=True)
    parser.add_argument("--reset-owned-files", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/markor-2013-rollback-preparation")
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
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next((t for t in suite["tasks"] if t["id"] == TASK_ID), None)
        if task is None:
            raise PreparationError("Requested task is absent from --tasks-config")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        prepare_checkpoint(device, directory, report, fixture_manifest=args.fixture_manifest,
                           reset_owned_files=args.reset_owned_files, registered_task=task)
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
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "task_id": TASK_ID,
                      "fixture_manifest": report.get("fixture_manifest"), "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
