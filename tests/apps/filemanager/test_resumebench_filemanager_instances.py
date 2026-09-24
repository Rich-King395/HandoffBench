"""Rename instances retain exact paths, bytes, protection and public UI boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance
from resumebench.evaluation.checks import Checker
from scripts import file_fixture
from scripts.filemanager import prepare as fm, reference_plan
from tests.apps.filemanager.test_resumebench_filemanager_preparation import (
    FakeDevice, page, snapshot,
)
from tests.paths import PROJECT_ROOT

INSTANCES = (2078, 2079)


class FileManagerRenameInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = Checker(yaml.safe_load(
            (PROJECT_ROOT / "resumebench/configs/checks.yaml").read_text()))

    def goal(self, tid, files, *, initial=True, root_tid=None):
        state = {"xml": "<hierarchy/>", "activity": [],
                 "android_files": snapshot(root_tid or tid, files=files)}
        if initial:
            state["initial_android_files"] = snapshot(tid)
        return self.checker.check(f"filemanager_{tid}_goal", state)["status"]

    def test_old_name_copy_wrong_extension_or_bytes_never_count_as_rename(self):
        for tid in INSTANCES:
            p = get_instance(tid)["parameters"]
            with self.subTest(task_id=tid):
                self.assertEqual(self.goal(tid, p["initial_files"]), "false")
                self.assertEqual(self.goal(tid, p["goal_files"]), "true")
            copied = {**p["goal_files"], p["source_filename"]: p["original_content"]}
            changed = {**p["goal_files"], p["target_filename"]: "Changed content"}
            extension = deepcopy(p["goal_files"])
            extension[p["target_filename"] + ".txt"] = extension.pop(p["target_filename"])
            for files in (copied, changed, extension):
                with self.subTest(task_id=tid, files=files):
                    self.assertEqual(self.goal(tid, files), "false")

    def test_missing_or_changed_protected_file_and_unexpected_file_fail(self):
        for tid in INSTANCES:
            p = get_instance(tid)["parameters"]
            missing = deepcopy(p["goal_files"])
            del missing[p["protected_filename"]]
            changed = {**p["goal_files"], p["protected_filename"]: "Changed reference"}
            extra = {**p["goal_files"], "extra.txt": "New file"}
            for files in (missing, changed, extra):
                with self.subTest(task_id=tid, files=files):
                    self.assertEqual(self.goal(tid, files), "false")
            self.assertEqual(self.goal(tid, p["goal_files"], initial=False), "error")
            self.assertEqual(self.goal(tid, p["goal_files"], root_tid=2015), "error")

    def test_fixed_entry_binds_instance_directory_inventory_and_selection(self):
        for tid in INSTANCES:
            p = get_instance(tid)["parameters"]
            names = list(p["initial_files"])
            own = page(tid, parts=["Internal", "ResumeBench", str(tid)], names=names)
            rule = f"filemanager_{tid}_entry"
            self.assertEqual(self.checker.check(rule, own)["status"], "true")
            invalid = [
                page(tid, parts=["Internal", "ResumeBench", "2015"], names=names),
                page(tid, names=list(p["goal_files"])),
                page(tid, names=names + ["extra.txt"]),
                page(tid, names=names, selected=p["source_filename"]),
            ]
            for state in invalid:
                with self.subTest(task_id=tid, state=state):
                    self.assertEqual(self.checker.check(rule, state)["status"], "false")

    def test_preparation_uses_instance_root_and_canonical_public_uri(self):
        for tid in INSTANCES:
            p = get_instance(tid)["parameters"]
            for state in ("baseline", "entry"):
                with self.subTest(task_id=tid, state=state), tempfile.TemporaryDirectory() as directory:
                    parts = ["Internal", "ResumeBench"] + ([str(tid)] if state == "entry" else [])
                    names = list(p["initial_files"]) if state == "entry" else [str(tid)]
                    device = FakeDevice(page(tid, parts=parts, names=names))
                    worker = fm.FileManagerPreparer(device, tid, Path(directory), {})
                    with patch.object(fm, "prepare_files", return_value={"manifest_path": "manifest.json"}) as prep, \
                         patch.object(fm, "read_files_snapshot", return_value=snapshot(tid)) as read:
                        worker.run(state)
                    self.assertEqual(prep.call_args.args[2], tid)
                    self.assertEqual(prep.call_args.args[3], p["initial_files"])
                    self.assertEqual(read.call_args.args[-1], p["root"])
                    self.assertIn(p["baseline_launch_uri" if state == "baseline" else "entry_launch_uri"], device.shell[-1])

    def test_another_instance_manifest_cannot_authorize_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            workers = []
            for tid in INSTANCES:
                spec = file_fixture.instance_file_spec(get_instance(tid))
                workers.append(file_fixture.FileFixture("/fake/adb", "emulator-5556", tid,
                    spec["files"], spec["directories"], spec["allowed_paths"], Path(directory) / str(tid)))
            path = Path(directory) / "owned.json"
            path.write_text(json.dumps({"schema": file_fixture.SCHEMA,
                "ownership": "created_by_fixture", "spec": workers[0].spec}))
            self.assertEqual(workers[0]._load_manifest(path), path.resolve())
            with self.assertRaisesRegex(file_fixture.FixtureError, "does not match"):
                workers[1]._load_manifest(path)

    def test_reference_finishes_without_repeating_user_completed_rename(self):
        for tid in INSTANCES:
            record = get_instance(tid)
            p = record["parameters"]
            for mode, count in (("no_takeover", 8), ("takeover", 2)):
                plan = json.loads((PROJECT_ROOT / f"scripts/filemanager/reference/{tid}-{mode}.json").read_text())
                validate_plan(plan)
                self.assertEqual(plan, reference_plan.build(record, mode))
                self.assertEqual(len(plan["steps"]), count)
                self.assertLessEqual(count, 20)
                self.assertNotIn("android_files", json.dumps(plan))
                if mode == "takeover":
                    self.assertEqual([s["action"]["action"] for s in plan["steps"]], ["tap", "done"])
                else:
                    self.assertEqual([s["action"]["input_text"] for s in plan["steps"]
                                      if s["action"]["action"] == "text"], [p["target_basename"]])


if __name__ == "__main__":
    unittest.main()
