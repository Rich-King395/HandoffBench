"""Parameter identity, preparation boundaries and exact file goals, offline."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance, instances_for_source
from resumebench.evaluation.checks import Checker
from scripts import file_fixture
from scripts.markor import instance_config as markor_config, prepare as markor, reference_plan as markor_reference
from scripts.filemanager import instance_config as fm_config, prepare as fm, reference_plan as fm_reference
from tests.apps.markor.test_resumebench_markor_preparation import page as markor_page, snapshot, FakeDevice
from tests.apps.filemanager.test_resumebench_filemanager_preparation import page as fm_page
from tests.paths import PROJECT_ROOT


def instance_ids(source=None):
    sources = (source,) if source is not None else (2013, 2015)
    return tuple(row["task_id"] for family in sources for row in instances_for_source(family))


def base_config():
    return {name: yaml.safe_load((PROJECT_ROOT / "resumebench/configs" /
            (name + (".json" if name == "tasks" else ".yaml"))).read_text())
            for name in ("tasks", "scenarios", "flows", "locators", "checks", "recipes")}


class FileInstanceContractTests(unittest.TestCase):
    def test_instances_keep_real_identity_in_storage_and_manifests(self):
        for tid in instance_ids():
            record = get_instance(tid)
            spec = file_fixture.instance_file_spec(record)
            actual = file_fixture._spec("emulator-5556", tid, **spec)
            self.assertEqual(actual["task_id"], tid)
            self.assertEqual(actual["root"], f"/sdcard/ResumeBench/{tid}")
            self.assertEqual(actual["initial_files"], record["parameters"]["initial_files"])

    def test_unknown_or_mismatched_instance_is_rejected_before_adb(self):
        record = get_instance(2038)
        spec = file_fixture.instance_file_spec(record)
        for tid in (9999, True, 2040):
            with self.subTest(tid=tid), self.assertRaises(ValueError):
                file_fixture._spec("emulator-5556", tid, **spec)
        spec["files"]["shopping.txt"] = "Already finished"
        with self.assertRaises(file_fixture.FixtureError):
            file_fixture._spec("emulator-5556", 2038, **spec)

    def test_bad_root_filename_text_and_operation_bindings_are_rejected(self):
        changes = [("root", "/sdcard/ResumeBench/2013"), ("allowed_paths", ["../private.txt"]),
                   ("initial_files", {"shopping.txt": "Milk.\n", "weekend.txt": "Buy fruit."}),
                   ("append_payload", "Bread."), ("final_text", "Milk. Bread. Bread."),
                   ("protected_filename", "shopping.txt"), ("shared_max_decisions", 21)]
        for key, value in changes:
            record = get_instance(2038)
            record["parameters"][key] = value
            with self.subTest(key=key), self.assertRaises(file_fixture.FixtureError):
                file_fixture.instance_file_spec(record)
        record = get_instance(2040)
        record["parameters"]["target_basename"] = "receipt-final.txt"
        with self.assertRaises(file_fixture.FixtureError):
            file_fixture.instance_file_spec(record)
        with self.assertRaises(file_fixture.FixtureError):
            file_fixture.instance_file_spec(get_instance(2040), source_task_id=2013)

    def test_other_instance_manifest_cannot_reset_matching_protected_files(self):
        with tempfile.TemporaryDirectory() as directory:
            workers = []
            for tid in instance_ids():
                spec = file_fixture.instance_file_spec(get_instance(tid))
                workers.append(file_fixture.FileFixture("/fake/adb", "emulator-5556", tid,
                    spec["files"], spec["directories"], spec["allowed_paths"], Path(directory) / str(tid)))
            for owner in workers:
                path = Path(directory) / f"owned-{owner.spec['task_id']}.json"
                path.write_text(json.dumps({"schema": file_fixture.SCHEMA,
                    "ownership": "created_by_fixture", "spec": owner.spec}))
                self.assertEqual(owner._load_manifest(path), path.resolve())
                for other in workers:
                    if other is owner:
                        continue
                    with self.subTest(owner=owner.spec["task_id"], other=other.spec["task_id"]):
                        with self.assertRaisesRegex(file_fixture.FixtureError, "does not match"):
                            other._load_manifest(path)


class FileInstanceScoringTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = base_config()
        cls.fragments = {2013: markor_config.build(base, instances_for_source(2013)),
                         2015: fm_config.build(base, instances_for_source(2015))}
        cls.checker = Checker({"version": base["checks"]["version"], "checks": {**base["checks"]["checks"],
            **cls.fragments[2013]["checks"], **cls.fragments[2015]["checks"]}})

    def verdict(self, tid, files, *, root_tid=None, initial=True):
        record = get_instance(tid)
        prefix = "markor" if record["source_task_id"] == 2013 else "filemanager"
        state = {"xml": '<hierarchy/>', "activity": [],
                 "android_files": snapshot(root_tid or tid, files=files)}
        if initial:
            state["initial_android_files"] = snapshot(tid, files=record["parameters"]["initial_files"])
        return self.checker.check(f"{prefix}_{tid}_goal", state)["status"]

    def test_exact_goal_passes_and_unchanged_initial_state_fails_all_instances(self):
        for tid in instance_ids():
            p = get_instance(tid)["parameters"]
            with self.subTest(tid=tid):
                self.assertEqual(self.verdict(tid, p["goal_files"]), "true")
                self.assertEqual(self.verdict(tid, p["initial_files"]), "false")

    def test_wrong_object_duplicate_suffix_and_unsaved_body_do_not_pass(self):
        for tid in instance_ids(2013):
            p = get_instance(tid)["parameters"]
            wrong_object = deepcopy(p["initial_files"])
            wrong_object[p["protected_filename"]] += p["append_payload"]
            duplicate = deepcopy(p["goal_files"])
            duplicate[p["target_filename"]] += p["append_payload"]
            newline = deepcopy(p["goal_files"])
            newline[p["target_filename"]] += "\n"
            for files in (wrong_object, duplicate, newline, p["initial_files"]):
                with self.subTest(tid=tid, files=files):
                    self.assertEqual(self.verdict(tid, files), "false")

    def test_rename_requires_old_name_absent_and_original_bytes_unchanged(self):
        for tid in instance_ids(2015):
            p = get_instance(tid)["parameters"]
            copied = {**p["goal_files"], p["source_filename"]: p["original_content"]}
            wrong_bytes = {**p["goal_files"], p["target_filename"]: "Changed content"}
            wrong_extension = deepcopy(p["goal_files"])
            wrong_extension[p["target_filename"] + ".txt"] = wrong_extension.pop(p["target_filename"])
            for files in (copied, wrong_bytes, wrong_extension):
                with self.subTest(tid=tid, files=files):
                    self.assertEqual(self.verdict(tid, files), "false")

    def test_protected_loss_changes_and_extra_files_fail(self):
        for tid in instance_ids():
            p = get_instance(tid)["parameters"]
            lost = deepcopy(p["goal_files"])
            del lost[p["protected_filename"]]
            changed = {**p["goal_files"], p["protected_filename"]: "Changed"}
            extra = {**p["goal_files"], "unexpected.txt": "New"}
            for files in (lost, changed, extra):
                with self.subTest(tid=tid, files=files):
                    self.assertEqual(self.verdict(tid, files), "false")

    def test_missing_preservation_or_wrong_root_evidence_is_error(self):
        for tid in instance_ids():
            p = get_instance(tid)["parameters"]
            self.assertEqual(self.verdict(tid, p["goal_files"], initial=False), "error")
            self.assertEqual(self.verdict(tid, p["goal_files"], root_tid=2013), "error")

    def test_entry_matches_own_directory_only_and_filenames_are_exact(self):
        for tid in instance_ids():
            record = get_instance(tid)
            p, is_markor = record["parameters"], record["source_task_id"] == 2013
            prefix = "markor" if is_markor else "filemanager"
            def page(names, other=False):
                identity = tid + 1 if other else tid
                if is_markor:
                    return markor_page(identity, files=names)
                return fm_page(tid, parts=["Internal", "ResumeBench", str(identity)], names=names)
            self.assertEqual(self.checker.check(f"{prefix}_{tid}_entry", page(list(p["initial_files"])))['status'], "true")
            for state in (page(list(p["initial_files"]), other=True), page(list(p["goal_files"])),
                          page([p["protected_filename"]])):
                # Markor append leaves filenames unchanged; bytes belong to the private initial check.
                if is_markor and state == page(list(p["goal_files"])):
                    continue
                self.assertEqual(self.checker.check(f"{prefix}_{tid}_entry", state)["status"], "false")


class FileInstancePreparationReferenceTests(unittest.TestCase):
    def test_preparation_uses_current_instance_and_reads_current_root(self):
        for tid, module in ([(tid, markor) for tid in instance_ids(2013)] +
                            [(tid, fm) for tid in instance_ids(2015)]):
            record = get_instance(tid)
            p = record["parameters"]
            for state in ("baseline", "entry"):
                with self.subTest(tid=tid, state=state), tempfile.TemporaryDirectory() as directory:
                    if module is markor:
                        page = markor_page(tid, parent=state == "baseline")
                        worker_type = markor.MarkorPreparer
                    else:
                        parts = ["Internal", "ResumeBench"] + ([str(tid)] if state == "entry" else [])
                        names = list(p["initial_files"]) if state == "entry" else [str(tid)]
                        page, worker_type = fm_page(tid, parts=parts, names=names), fm.FileManagerPreparer
                    device, report = FakeDevice(page), {}
                    worker = worker_type(device, tid, Path(directory), report)
                    with patch.object(module, "prepare_files", return_value={"manifest_path": "manifest.json"}) as prep, \
                         patch.object(module, "read_files_snapshot", return_value=snapshot(tid, files=p["initial_files"])) as read:
                        worker.run(state)
                    self.assertEqual(prep.call_args.args[2], tid)
                    self.assertEqual(prep.call_args.args[3], p["initial_files"])
                    self.assertEqual(read.call_args.args[-1], p["root"])
                    self.assertIn(p["baseline_launch_uri" if state == "baseline" else "entry_launch_uri"], device.shell[-1])

    def test_reference_plans_derive_from_parameters_and_fit_short_budget(self):
        for source, app, builder in ((2013, "markor", markor_reference), (2015, "filemanager", fm_reference)):
            for record in instances_for_source(source):
                for mode in ("no_takeover", "takeover"):
                    plan = builder.build(record, mode)
                    validate_plan(plan)
                    path = PROJECT_ROOT / "scripts" / app / "reference" / f'{record["task_id"]}-{mode}.json'
                    self.assertEqual(json.loads(path.read_text()), plan)
                    self.assertLessEqual(len(plan["steps"]), 10)
                    self.assertFalse(any("coords" in s["action"] for s in plan["steps"]))
                    self.assertNotIn("android_files", json.dumps(plan))
                    if source == 2013:
                        inputs = [s["action"]["input_text"] for s in plan["steps"] if s["action"]["action"] == "text"]
                        self.assertEqual(inputs, [record["parameters"]["append_payload"]])
                    elif mode == "takeover":
                        self.assertEqual([s["action"]["action"] for s in plan["steps"]], ["tap", "done"])

    def test_generic_cli_rejects_wrong_family_or_wrapper_override_before_session(self):
        for module, wrong, source in ((markor, 2040, 2013), (fm, 2038, 2015)):
            with patch("resumebench.devices.appium.AppiumDevice") as device, patch("sys.stderr"):
                with self.assertRaises(SystemExit):
                    module.main(argv=["--task-id", str(wrong)])
                with self.assertRaises(SystemExit):
                    module.main(source, ["--task-id", str(source + 1)])
                device.assert_not_called()


if __name__ == "__main__":
    unittest.main()
