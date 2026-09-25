"""Prepare owned Markor files and visible directory pages outside Agent runs.

The helper stops only Markor before touching its task tree. File creation,
explicit reset and cleanup delegate to the shared manifest-bound fixture.
Opening a folder uses Markor's exported MainActivity file URI; it never writes
app preferences, clears app data, grants permissions or calls a model.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.file_evidence import read_files_snapshot
from scripts.file_fixture import prepare_files
from scripts.markor.fixtures import FIXTURES, PACKAGE, VERSION

PREFIX = PACKAGE + ":id/"
MAIN = PACKAGE + "/" + PACKAGE + ".activity.MainActivity"
EDITOR = PACKAGE + "/" + PACKAGE + ".activity.DocumentActivity"
PARENT = "/sdcard/ResumeBench"
ENVIRONMENT = {"android_api": 31, "app_version": VERSION, "width": 1080,
               "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}


class PreparationError(RuntimeError):
    pass


def _task_id(task_id):
    if type(task_id) is not int or task_id not in FIXTURES:
        raise PreparationError("A registered Markor file task is required")
    return task_id


def fixture_task(task_id, registered=None):
    task_id = _task_id(task_id)
    task = {"id": task_id, "app": PACKAGE, "environment": deepcopy(ENVIRONMENT),
            "rule_key": f"markor_{task_id}_goal",
            "preparation": {"initial_check": f"markor_{task_id}_home"}}
    if registered is not None:
        if (not isinstance(registered, dict) or any(registered.get(k) != task[k]
                for k in ("id", "app", "environment", "rule_key"))
                or registered.get("preparation", {}).get("initial_check") != task["preparation"]["initial_check"]):
            raise PreparationError("Registered Markor task differs from this fixture contract")
        return deepcopy(registered)
    return task


def initial_files_rule(task_id, *, ui_check=None):
    spec = FIXTURES[_task_id(task_id)]
    rule = {"source": "android_files", "package": PACKAGE,
            "root": f"{PARENT}/{task_id}", "expectation": "file_set",
            "directories": deepcopy(spec["directories"]),
            "files": {path: {"text": text} for path, text in spec["files"].items()}}
    if ui_check is not None:
        rule["ui_check"] = ui_check
    return rule


def directory_rule(task_id, *, parent=False):
    """Bind a visible title to its actual parent row, never to title alone.

    Other task folders are allowed in the shared parent. Task entry lists must
    contain exactly the parent link and the task's complete initial filenames.
    This is a UI guard; private file contents are verified separately.
    """
    task_id = _task_id(task_id)
    return visible_directory_rule(task_id, list(FIXTURES[task_id]["files"]), parent=parent)


def visible_directory_rule(task_id, filenames, *, parent=False):
    """Pure UI rule builder shared with parameter-instance configuration."""
    title = "> ResumeBench" if parent else f"> {task_id}"
    parent_path = r"(?:/sdcard|/storage/emulated/0)" + ("" if parent else "/ResumeBench")
    conditions = [
        {"name": "exact_directory_title", "within_resource_id": PREFIX + "toolbar",
         "equals": {"class": "android.widget.TextView", "text": title}, "exactly": 1},
        {"name": "complete_file_list", "equals": {
            "resource-id": PREFIX + "ui__filesystem_dialog__list", "scrollable": "false"}, "exactly": 1},
        {"name": "bound_parent_directory", "within_resource_id": PREFIX + "ui__filesystem_dialog__list",
         "equals": {"resource-id": PREFIX + "opoc_filesystem_item__root",
                    "clickable": "true", "enabled": "true"}, "regex": {"content-desc": r"Folder \.\. .*"}, "exactly": 1,
         "descendants": [{"name": "exact_parent_path", "equals": {
             "resource-id": PREFIX + "opoc_filesystem_item__description"},
             "regex": {"text": parent_path}, "exactly": 1}]},
        {"name": "new_file_control", "equals": {"resource-id": PREFIX + "fab_add_new_item",
            "content-desc": "Create a new file or folder", "clickable": "true", "enabled": "true"}, "exactly": 1},
        {"name": "no_create_dialog", "equals": {"resource-id": PREFIX + "new_file_dialog__name"}, "exactly": 0},
        {"name": "no_editor", "equals": {"resource-id": PREFIX + "document__fragment__edit__highlighting_editor"}, "exactly": 0},
        {"name": "no_search_filter", "equals": {"class": "android.widget.EditText"}, "exactly": 0},
    ]
    names = [str(task_id)] if parent else list(filenames)
    for name in names:
        conditions.append({"name": "visible_" + name.replace(".", "_"),
            "within_resource_id": PREFIX + "ui__filesystem_dialog__list",
            "equals": {"resource-id": PREFIX + "opoc_filesystem_item__root",
                       "enabled": "true", "clickable": "true"},
            "regex": {"content-desc": ("Folder " if parent else "File ") + re.escape(name) + r" .*"}, "exactly": 1,
            "descendants": [{"name": "exact_filename", "equals": {
                "resource-id": PREFIX + "opoc_filesystem_item__title", "text": name}, "exactly": 1}]})
    if not parent:
        conditions.append({"name": "exact_visible_inventory", "within_resource_id": PREFIX + "ui__filesystem_dialog__list",
            "equals": {"resource-id": PREFIX + "opoc_filesystem_item__root"}, "exactly": len(names) + 1})
        if task_id == 2012:
            conditions.append({"name": "target_not_created", "equals": {
                "resource-id": PREFIX + "opoc_filesystem_item__title", "text": "trip.txt"}, "exactly": 0})
    return {"package": PACKAGE, "activity": MAIN, "conditions": conditions}


class MarkorPreparer:
    def __init__(self, device, task_id, directory, report, *, timeout=300):
        self.task_id = _task_id(task_id)
        self.device, self.directory, self.report = device, Path(directory), report
        self.deadline = time.monotonic() + timeout
        self.checker = Checker({"version": 6, "checks": {
            "baseline": directory_rule(task_id, parent=True), "entry": directory_rule(task_id),
            "files": initial_files_rule(task_id)}})
        report.update(actions=[], captures=[], checks=[])

    def shell(self, *arguments):
        item = {"arguments": list(arguments), "status": "attempted"}
        self.report["actions"].append(item)
        output = self.device._shell(*arguments, deadline=self.deadline)
        decoded = output.decode("utf-8", errors="replace")
        if re.search(r"(?im)^\s*(?:Error:|Exception|Status:\s*(?!ok\b)\S+)", decoded):
            raise PreparationError("Android activity preparation failed: " + decoded[:1000])
        item.update(status="completed", stdout=decoded)

    def wait_page(self, name):
        deadline = min(self.deadline, time.monotonic() + 25)
        while time.monotonic() < deadline:
            path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_{name}'
            state = self.device.capture(path, deadline=deadline)
            self.report["captures"].append(str(path))
            verdict = self.checker.check(name, state)
            self.report["checks"].append({"name": name, "result": verdict})
            if verdict["status"] == "true":
                return state
            time.sleep(min(.3, max(0, deadline - time.monotonic())))
        raise PreparationError("Timed out waiting for the exact Markor directory; inspect retained captures")

    def run(self, state, *, reset_owned_files=False, fixture_manifest=None):
        if state not in {"baseline", "entry", "clean"}:
            raise PreparationError("Unknown Markor preparation state")
        if type(reset_owned_files) is not bool:
            raise PreparationError("Reset authorization must be explicit")
        if state == "clean" and not reset_owned_files:
            raise PreparationError("Cleanup requires --reset-owned-files and --fixture-manifest")
        if reset_owned_files and fixture_manifest is None:
            raise PreparationError("Reset/cleanup require the previous --fixture-manifest")
        self.shell("am", "force-stop", PACKAGE)
        recipe = deepcopy(FIXTURES[self.task_id])
        fixture = prepare_files(self.device.adb_path, self.device.serial, self.task_id,
            recipe["files"], recipe["directories"], recipe["allowed_paths"], self.directory / "fixture",
            reset=reset_owned_files and state != "clean", cleanup=state == "clean", manifest_path=fixture_manifest)
        self.report["file_fixture"] = fixture
        self.report["fixture_manifest"] = fixture.get("manifest_path")
        if state == "clean":
            self.report.update(final_check="manifest_bound_file_cleanup", final_directory=None)
            return
        path = PARENT if state == "baseline" else f"{PARENT}/{self.task_id}"
        self.shell("am", "start", "-W", "-n", MAIN, "-a", "android.intent.action.VIEW", "-d", "file://" + path)
        captured = self.wait_page(state)
        evidence = read_files_snapshot(self.device.adb_path, self.device.serial,
                                       f"{PARENT}/{self.task_id}", deadline=self.deadline)
        verdict = self.checker.check("files", {**captured, "android_files": evidence})
        self.report["checks"].append({"name": "initial_files_after_launch", "result": verdict})
        self.report["final_file_evidence"] = evidence
        if verdict["status"] != "true":
            raise PreparationError("Markor initial file inventory changed or could not be verified after launch")
        if self.task_id == 2142 and state == "entry":
            from scripts.markor.rename_config import prepare_entry
            captured = prepare_entry(self)
            evidence = read_files_snapshot(self.device.adb_path, self.device.serial,
                                           f"{PARENT}/{self.task_id}", deadline=self.deadline)
            verdict = self.checker.check("markor_2142_checkpoint", {**captured, "android_files": evidence})
            self.report["checks"].append({"name": "unsaved_rename_checkpoint", "result": verdict})
            self.report["final_file_evidence"] = evidence
            if verdict["status"] != "true":
                raise PreparationError("Unsaved rename checkpoint changed original files or is not visible")
        self.report.update(final_check=f"markor_{self.task_id}_" + ("home" if state == "baseline" else "entry"),
                           final_directory=path)


def main(task_id=None, argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", type=int, help="Registered task identity; required by the shared helper")
    parser.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    parser.add_argument("--reset-owned-files", action="store_true")
    parser.add_argument("--fixture-manifest", type=Path)
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path,
                        help="Optional registered task configuration, checked against this fixture contract")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    if task_id is not None and args.task_id is not None and task_id != args.task_id:
        parser.error("--task-id conflicts with the task-specific wrapper")
    try:
        task_id = _task_id(task_id if task_id is not None else args.task_id)
    except PreparationError as exc:
        parser.error(str(exc))
    args.output_dir = args.output_dir or ROOT / f"artifacts/markor-{task_id}-preparation"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "task_id": task_id,
              "fixture_version": "markor-owned-files-v1", "model_calls": 0,
              "requested_state": args.state, "reset_owned_files_authorized": args.reset_owned_files,
              "started_at": datetime.now(timezone.utc).isoformat(), "passed": False}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        registered = None
        if args.tasks_config is not None:
            from resumebench.core.config import load_suite
            suite = load_suite(args.tasks_config, mode="no_takeover")
            registered = next((t for t in suite["tasks"] if t["id"] == task_id), None)
            if registered is None:
                raise PreparationError("Requested task is absent from --tasks-config")
        task = fixture_task(task_id, registered)
        report["configuration_scope"] = "registered_task" if registered else "pinned_fixture_contract"
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        worker = MarkorPreparer(device, task_id, directory, report)
        report["environment"] = device.preflight(task, deadline=worker.deadline)
        worker.run(args.state, reset_owned_files=args.reset_owned_files, fixture_manifest=args.fixture_manifest)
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
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__, "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "task_id": task_id,
                      "fixture_manifest": report.get("fixture_manifest"), "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
