"""Markor preparation contracts and mutation boundaries without a device."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
from scripts.markor import prepare as markor
from scripts.markor.fixtures import FIXTURES


def page(task_id=2012, *, parent=False, parent_path=None, files=None):
    """Minimal normalized version of the measured Markor directory widgets."""
    root = ET.Element("hierarchy")

    def node(container, **attributes):
        return ET.SubElement(container, "node", {"package": markor.PACKAGE,
            "class": "android.widget.TextView", "enabled": "true", **attributes})

    toolbar = node(root, **{"resource-id": markor.PREFIX + "toolbar"})
    node(toolbar, text="> ResumeBench" if parent else f"> {task_id}")
    listing = node(root, **{"resource-id": markor.PREFIX + "ui__filesystem_dialog__list", "scrollable": "false"})
    parent_row = node(listing, **{"resource-id": markor.PREFIX + "opoc_filesystem_item__root",
                                 "content-desc": "Folder .. ", "clickable": "true"})
    node(parent_row, **{"resource-id": markor.PREFIX + "opoc_filesystem_item__title", "text": ".."})
    node(parent_row, **{"resource-id": markor.PREFIX + "opoc_filesystem_item__description",
         "text": parent_path or ("/sdcard" if parent else "/sdcard/ResumeBench")})
    for filename in (files if files is not None else ([str(task_id)] if parent else FIXTURES[task_id]["files"])):
        row = node(listing, **{"resource-id": markor.PREFIX + "opoc_filesystem_item__root",
            "content-desc": ("Folder " if parent else "File ") + filename + " ", "clickable": "true"})
        node(row, **{"resource-id": markor.PREFIX + "opoc_filesystem_item__title", "text": filename})
    node(root, **{"resource-id": markor.PREFIX + "fab_add_new_item",
                 "content-desc": "Create a new file or folder", "clickable": "true"})
    return {"xml": ET.tostring(root, encoding="unicode"), "activity": [markor.MAIN]}


def snapshot(task_id=2012, files=None):
    files = FIXTURES[task_id]["files"] if files is None else files
    return {"status": "ok", "source": "android_files", "scope": SCOPE,
            "root": f"/sdcard/ResumeBench/{task_id}", "consistency": CONSISTENCY,
            "model_calls": 0, "directories": ["."],
            "files": {name: {"text": text, "bytes": len(text.encode()),
                "sha256": hashlib.sha256(text.encode()).hexdigest()} for name, text in files.items()}}


class FakeDevice:
    adb_path = "/fake/adb"
    serial = "emulator-5554"

    def __init__(self, captured):
        self.page = captured
        self.shell = []
        self.events = []
        self.closed = False

    def _shell(self, *arguments, deadline):
        self.shell.append(arguments)
        self.events.append(("shell", arguments))
        return b"Status: ok\n" if arguments[:2] == ("am", "start") else b""

    def capture(self, directory, deadline):
        self.events.append(("capture", str(directory)))
        return deepcopy(self.page)

    def preflight(self, task, deadline):
        self.events.append(("preflight", task))
        return {"validated": True}

    def close(self):
        self.closed = True


class MarkorDirectoryGuardTests(unittest.TestCase):
    def setUp(self):
        self.checker = Checker({"version": 6, "checks": {
            f"{task_id}_{kind}": markor.directory_rule(task_id, parent=kind == "baseline")
            for task_id in (2012, 2013) for kind in ("baseline", "entry")}})

    def check(self, name, state):
        return self.checker.check(name, state)["status"]

    def test_baseline_and_entry_are_distinct_for_both_tasks(self):
        for task_id in (2012, 2013):
            with self.subTest(task_id=task_id):
                parent, entry = page(task_id, parent=True), page(task_id)
                self.assertEqual(self.check(f"{task_id}_baseline", parent), "true")
                self.assertEqual(self.check(f"{task_id}_entry", entry), "true")
                self.assertEqual(self.check(f"{task_id}_entry", parent), "false")
                self.assertEqual(self.check(f"{task_id}_baseline", entry), "false")

    def test_other_parent_or_task_cannot_match_title_only(self):
        self.assertEqual(self.check("2012_entry", page(parent_path="/sdcard/Personal")), "false")
        self.assertEqual(self.check("2012_entry", page(2013)), "false")
        self.assertEqual(self.check("2012_baseline", page(parent=True, parent_path="/sdcard/Personal")), "false")

    def test_canonical_shared_storage_alias_is_supported(self):
        self.assertEqual(self.check("2012_entry", page(parent_path="/storage/emulated/0/ResumeBench")), "true")
        self.assertEqual(self.check("2012_baseline", page(parent=True, parent_path="/storage/emulated/0")), "true")

    def test_unknown_duplicate_and_existing_target_files_refuse_entry(self):
        for files in ([], ["keep.txt", "trip.txt"], ["keep.txt", "keep.txt"], ["keep.txt", "other.txt"]):
            with self.subTest(files=files):
                self.assertEqual(self.check("2012_entry", page(files=files)), "false")
        self.assertEqual(self.check("2013_entry", page(2013, files=["weekend.txt"])), "false")

    def test_shared_parent_allows_other_task_folders_but_requires_own(self):
        self.assertEqual(self.check("2012_baseline", page(parent=True, files=["2012", "2013", "2014"])), "true")
        self.assertEqual(self.check("2012_baseline", page(parent=True, files=["2013", "2014"])), "false")

    def test_scroll_search_and_editor_prevent_entry(self):
        state = page()
        state["xml"] = state["xml"].replace('scrollable="false"', 'scrollable="true"')
        self.assertEqual(self.check("2012_entry", state), "false")
        for suffix in ("new_file_dialog__name", "document__fragment__edit__highlighting_editor", "search_src_text"):
            state = page()
            tree = ET.fromstring(state["xml"])
            ET.SubElement(tree, "node", {"package": markor.PACKAGE, "class": "android.widget.EditText",
                                         "resource-id": markor.PREFIX + suffix})
            state["xml"] = ET.tostring(tree, encoding="unicode")
            self.assertEqual(self.check("2012_entry", state), "false")


class MarkorPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)

    def worker(self, task_id=2012, state="baseline"):
        device = FakeDevice(page(task_id, parent=state == "baseline"))
        report = {}
        return device, markor.MarkorPreparer(device, task_id, self.path, report), report

    def fixture_result(self, *args, **kwargs):
        return {"status": "ok", "action": "created", "manifest_path": str(self.path / "manifest.json")}

    def test_stops_only_markor_then_prepares_before_opening_parent(self):
        device, worker, report = self.worker()

        def prepare(*args, **kwargs):
            self.assertEqual(device.shell, [("am", "force-stop", markor.PACKAGE)])
            self.assertEqual(args[:3], ("/fake/adb", "emulator-5554", 2012))
            self.assertEqual(args[3:6], (FIXTURES[2012]["files"], ["."], ["keep.txt", "trip.txt"]))
            self.assertEqual(kwargs, {"reset": False, "cleanup": False, "manifest_path": None})
            return self.fixture_result()

        with patch.object(markor, "prepare_files", side_effect=prepare), patch.object(
                markor, "read_files_snapshot", return_value=snapshot()) as read:
            worker.run("baseline")
        self.assertEqual(device.shell[1], ("am", "start", "-W", "-n", markor.MAIN,
            "-a", "android.intent.action.VIEW", "-d", "file:///sdcard/ResumeBench"))
        self.assertEqual(read.call_args.args, ("/fake/adb", "emulator-5554", "/sdcard/ResumeBench/2012"))
        self.assertEqual(report["final_directory"], "/sdcard/ResumeBench")
        self.assertEqual(report["final_check"], "markor_2012_home")
        self.assertFalse(any("clear" in args or "pm" in args for args in device.shell))

    def test_entry_2013_launches_only_its_task_directory(self):
        device, worker, report = self.worker(2013, "entry")
        with patch.object(markor, "prepare_files", side_effect=self.fixture_result) as prepare, patch.object(
                markor, "read_files_snapshot", return_value=snapshot(2013)) as read:
            worker.run("entry")
        self.assertEqual(prepare.call_args.args[2], 2013)
        self.assertEqual(device.shell[-1][-1], "file:///sdcard/ResumeBench/2013")
        self.assertEqual(read.call_args.args[-1], "/sdcard/ResumeBench/2013")
        self.assertEqual(report["final_check"], "markor_2013_entry")

    def test_explicit_reset_propagates_manifest_and_never_changes_other_task(self):
        device, worker, _ = self.worker()
        manifest = self.path / "prior-manifest.json"
        with patch.object(markor, "prepare_files", side_effect=self.fixture_result) as prepare, patch.object(
                markor, "read_files_snapshot", return_value=snapshot()):
            worker.run("baseline", reset_owned_files=True, fixture_manifest=manifest)
        self.assertEqual(prepare.call_args.kwargs, {"reset": True, "cleanup": False, "manifest_path": manifest})
        self.assertEqual(prepare.call_args.args[2], 2012)

    def test_reset_or_cleanup_without_authorization_refuses_before_mutation(self):
        for state, reset, manifest in (("baseline", True, None), ("clean", False, None), ("clean", True, None)):
            device, worker, _ = self.worker()
            with self.subTest(state=state, reset=reset), patch.object(markor, "prepare_files") as prepare:
                with self.assertRaises(markor.PreparationError):
                    worker.run(state, reset_owned_files=reset, fixture_manifest=manifest)
                self.assertEqual(device.shell, [])
                prepare.assert_not_called()

    def test_cleanup_stops_app_and_only_delegates_owned_cleanup(self):
        device, worker, report = self.worker()
        manifest = self.path / "prior-manifest.json"
        with patch.object(markor, "prepare_files", side_effect=self.fixture_result) as prepare, patch.object(
                markor, "read_files_snapshot") as read:
            worker.run("clean", reset_owned_files=True, fixture_manifest=manifest)
        self.assertEqual(prepare.call_args.kwargs, {"reset": False, "cleanup": True, "manifest_path": manifest})
        self.assertEqual(device.shell, [("am", "force-stop", markor.PACKAGE)])
        read.assert_not_called()
        self.assertIsNone(report["final_directory"])

    def test_file_changes_after_launch_fail_even_with_correct_directory_ui(self):
        _, worker, _ = self.worker()
        with patch.object(markor, "prepare_files", side_effect=self.fixture_result), patch.object(
                markor, "read_files_snapshot", return_value=snapshot(files={"keep.txt": "Changed"})):
            with self.assertRaisesRegex(markor.PreparationError, "inventory changed"):
                worker.run("baseline")

    def test_fixture_failure_does_not_launch_app(self):
        device, worker, _ = self.worker()
        with patch.object(markor, "prepare_files", side_effect=ValueError("unknown files")):
            with self.assertRaisesRegex(ValueError, "unknown files"):
                worker.run("baseline")
        self.assertEqual(device.shell, [("am", "force-stop", markor.PACKAGE)])

    def test_activity_error_on_stdout_is_not_success(self):
        device, worker, _ = self.worker()
        device._shell = Mock(return_value=b"Error: Activity class does not exist\n")
        with self.assertRaisesRegex(markor.PreparationError, "activity preparation failed"):
            worker.shell("am", "start")

    def test_wrong_task_or_environment_refused(self):
        for task_id in (2014, 0, True):
            with self.subTest(task_id=task_id), self.assertRaises(markor.PreparationError):
                markor.fixture_task(task_id)
        registered = markor.fixture_task(2012)
        registered["environment"]["app_version"] = "other"
        with self.assertRaises(markor.PreparationError):
            markor.fixture_task(2012, registered)

    def test_cli_persists_uniform_report_and_closes_session(self):
        device = FakeDevice(page(parent=True))
        with patch("resumebench.devices.appium.AppiumDevice", return_value=device), patch.object(
                markor, "prepare_files", side_effect=self.fixture_result), patch.object(
                markor, "read_files_snapshot", return_value=snapshot()), patch("builtins.print"):
            code = markor.main(2012, ["--output-dir", str(self.path)])
        report = json.loads(next(self.path.glob("preparation-*/result.json")).read_text())
        self.assertEqual(code, 0)
        self.assertTrue(device.closed)
        self.assertEqual({key: report[key] for key in ("passed", "task_id", "requested_state", "model_calls")},
                         {"passed": True, "task_id": 2012, "requested_state": "baseline", "model_calls": 0})
        self.assertEqual(report["session_cleanup"]["status"], "ok")
        self.assertEqual(report["fixture_manifest"], str(self.path / "manifest.json"))
        self.assertIn("file_fixture", report)


if __name__ == "__main__":
    unittest.main()
