"""Task-level semantic counterexamples; recorded GUI evidence, no device/API."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import unittest

from resumebench.core.config import load_suite
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
from scripts.markor.fixtures import FIXTURES as MARKOR
from scripts.filemanager.fixtures import FIXTURES as FILEMANAGER

ROOT = PROJECT_ROOT
ARTIFACTS = ROOT / "tests/fixtures/recorded_inputs/markor_files"


def record(text):
    raw = text.encode()
    return {"text": text, "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def inventory(task_id, files, directories):
    return {"source": "android_files", "scope": SCOPE,
            "root": f"/sdcard/ResumeBench/{task_id}", "status": "ok",
            "consistency": CONSISTENCY, "model_calls": 0,
            "files": {p: record(t) for p, t in files.items()}, "directories": directories}


class FileAppGoals(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")
        cls.checker = suite["checks"]
        cls.tasks = {t["id"]: t for t in suite["tasks"]}

    def state(self, task_id):
        recipe = {**MARKOR, **FILEMANAGER}[task_id]
        suffix = "calibrated-files" if task_id < 2014 else "goal-files"
        actual = json.loads((ARTIFACTS / f"reference/{task_id}-{suffix}.json").read_text())
        return {"android_files": actual, "initial_android_files": inventory(
            task_id, recipe["files"], recipe["directories"])}

    def verdict(self, task_id, state):
        return self.checker.check(self.tasks[task_id]["rule_key"], state)["status"]

    def test_all_four_gui_reference_results_match_exact_goal(self):
        for task_id in (2012, 2013, 2014, 2015):
            with self.subTest(task=task_id):
                self.assertEqual(self.verdict(task_id, self.state(task_id)), "true")

    def test_created_note_partial_duplicate_or_extra_newline_is_not_success(self):
        for text in ("Pack passport.", "Pack passport. Pack passport. Pack charger.",
                     "Pack passport. Pack charger.\n"):
            state = self.state(2012)
            state["android_files"]["files"]["trip.txt"] = record(text)
            self.assertEqual(self.verdict(2012, state), "false")

    def test_append_to_wrong_note_is_not_success(self):
        state = self.state(2013)
        state["android_files"]["files"]["packing.txt"] = record("Passport, charger.")
        state["android_files"]["files"]["weekend.txt"] = record("Buy fruit. Tickets.")
        self.assertEqual(self.verdict(2013, state), "false")

    def test_copying_instead_of_moving_is_not_success(self):
        state = self.state(2014)
        state["android_files"]["files"]["Inbox/flight.txt"] = record("Flight booking: AB123.")
        self.assertEqual(self.verdict(2014, state), "false")

    def test_only_user_moving_first_file_is_not_full_task_success(self):
        state = self.state(2014)
        files = state["android_files"]["files"]
        files["Inbox/hotel.txt"] = files.pop("Archive/hotel.txt")
        self.assertEqual(self.verdict(2014, state), "false")

    def test_renaming_with_wrong_extension_or_losing_content_fails(self):
        for bad_path, text in (("review.txt.txt", "Meeting review draft."), ("review.txt", "")):
            state = self.state(2015)
            files = state["android_files"]["files"]
            files.pop("review.txt")
            files[bad_path] = record(text)
            self.assertEqual(self.verdict(2015, state), "false")

    def test_changed_missing_protected_or_extra_file_fails_every_task(self):
        for task_id, protected in ((2012, "keep.txt"), (2013, "weekend.txt"),
                                   (2014, "Archive/archive-note.txt"), (2015, "keep.txt")):
            for mutation in ("change", "delete", "extra"):
                state = self.state(task_id)
                files = state["android_files"]["files"]
                if mutation == "change":
                    files[protected] = record("Changed by mistake")
                elif mutation == "delete":
                    del files[protected]
                else:
                    files["unexpected.txt"] = record("Duplicate")
                with self.subTest(task=task_id, mutation=mutation):
                    self.assertEqual(self.verdict(task_id, state), "false")

    def test_same_content_from_other_directory_and_unavailable_evidence_are_errors(self):
        for task_id in (2012, 2013, 2014, 2015):
            state = self.state(task_id)
            state["android_files"]["root"] = "/sdcard/ResumeBench/9999"
            self.assertEqual(self.verdict(task_id, state), "error")
            state["android_files"] = {"status": "error", "reason": "read_failed"}
            self.assertEqual(self.verdict(task_id, state), "error")

    def test_markor_entry_binds_parent_path_not_same_named_folder(self):
        for task_id, label in ((2012, "markor-13"), (2013, "markor-18-entry2013")):
            directory = ARTIFACTS / "calibration" / label / "final"
            state = json.loads((directory / "state.json").read_text())
            state["xml"] = (directory / "ui.xml").read_text()
            name = f"markor_{task_id}_entry"
            self.assertEqual(self.checker.check(name, state)["status"], "true")
            wrong = deepcopy(state)
            wrong["xml"] = wrong["xml"].replace('/sdcard/ResumeBench', '/sdcard/Unrelated')
            self.assertEqual(self.checker.check(name, wrong)["status"], "false")

    def test_markor_normal_navigation_metadata_does_not_hide_fixed_entry(self):
        directory = ROOT / "tests/fixtures/file_apps"
        state = json.loads((directory / "markor_runtime_entry2012.json").read_text())
        state["xml"] = (directory / "markor_runtime_entry2012.xml").read_text()
        self.assertIn("File keep.txt 9/19/2026", state["xml"])
        self.assertEqual(self.checker.check("markor_2012_entry", state)["status"], "true")
        for replacement in ('/sdcard/OtherFolder', '/sdcard/ResumeBench/Unrelated'):
            wrong = deepcopy(state)
            wrong["xml"] = wrong["xml"].replace('/sdcard/ResumeBench', replacement)
            self.assertEqual(self.checker.check("markor_2012_entry", wrong)["status"], "false")


if __name__ == "__main__":
    unittest.main()
