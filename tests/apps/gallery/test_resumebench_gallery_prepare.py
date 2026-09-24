"""Gallery preparation guards and UI-only recycling with a simulated device."""
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from scripts.gallery import prepare as prep
from tests.apps.gallery.test_resumebench_gallery_integration import gallery_snapshot

CALIBRATION = prep.ROOT / "tests/fixtures/recorded_inputs/gallery"


class GalleryDevice:
    adb_path, serial = "fake-adb", "fake-emulator"

    def __init__(self, task_id, *, filenames=True):
        self.task_id, self.filenames, self.state = task_id, filenames, "main"
        self.deleted, self.actions, self.shells = set(), [], []

    def _shell(self, *args, deadline):
        self.shells.append(args)
        if args != ("am", "start", "-W", "-n", prep.MAIN):
            raise AssertionError("Unexpected shell mutation")
        self.state = "main"
        return b"Status: ok\n"

    def names(self, album):
        if album == "Recycle bin":
            return [name for name in ("restore.png", "keep_deleted.png") if name in self.deleted]
        names = {"RB2018Recovery": ["restore.png", "keep_deleted.png"],
                 "RB2018Weekend": ["weekend.png"], "RB2019Rotate": ["arrow.png", "keep.png"]}[album]
        return [name for name in names if name not in self.deleted]

    def capture(self, directory, deadline=None):
        root = ET.Element("hierarchy")

        def node(resource=None, text="", parent=root, **attributes):
            values = {"package": prep.PACKAGE, "class": "android.widget.TextView", "text": text,
                      "enabled": "true", "clickable": "false", **attributes}
            if resource:
                values["resource-id"] = resource if ":id/" in resource else prep.PREFIX + resource
            return ET.SubElement(parent, "node", values)

        if self.state == "main":
            activity = prep.MAIN
            node("top_toolbar_search", "Search folders")
            node("directories_grid", scrollable="false")
            for album in ("RB2018Weekend", "RB2018Recovery", "RB2019Rotate"):
                node("dir_name", album)
            if self.deleted:
                node("dir_name", "Recycle bin")
        elif self.state.startswith("album:"):
            activity, album = prep.MEDIA, self.state[6:]
            node("top_toolbar_search", "Search in " + album)
            node("media_grid", scrollable="false")
            node("toggle_filename", clickable="true")
            for index, name in enumerate(self.names(album)):
                row = node("media_item_holder", clickable="true")
                if self.filenames is True or (self.filenames == "partial" and index == 0):
                    node("medium_name", name, parent=row)
        elif self.state.startswith("viewer:"):
            activity, name = prep.VIEWER, self.state[7:]
            toolbar = node("medium_viewer_toolbar")
            node(text=name, parent=toolbar)
            node("menu_rotate", clickable="true")
            node("bottom_delete", clickable="true")
        elif self.state.startswith("dialog:"):
            activity, name = prep.VIEWER, self.state[7:]
            node("delete_remember_title", f'Are you sure you want to move "{name}" (3.3 kB) into the recycle bin?')
            node("skip_the_recycle_bin_checkbox", checked="false")
            node("delete_remember_checkbox", checked="false")
            node("android:id/button1", "Yes", clickable="true")
            node("android:id/button2", "No", clickable="true")
        else:
            raise AssertionError(self.state)
        state = {"xml": ET.tostring(root, encoding="unicode"), "activity": [activity], "width": 1080, "height": 2400}
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=False)
        (directory / "state.json").write_text(json.dumps(state))
        return state

    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        if action["op"] == "back" and self.state.startswith("album:"):
            self.state = "main"
        elif action["op"] == "click":
            target = action["target"]["value"]
            if "dir_holder" in target and self.state == "main":
                self.state = "album:" + target.split("@text='")[1].split("'")[0]
            elif target.endswith("toggle_filename") and self.state.startswith("album:"):
                self.filenames = not self.filenames
            elif "media_item_holder" in target and self.state.startswith("album:"):
                name = target.split("@text='")[1].split("'")[0]
                assert name in self.names(self.state[6:])
                self.state = "viewer:" + name
            elif target.endswith("bottom_delete") and self.state.startswith("viewer:"):
                self.state = "dialog:" + self.state[7:]
            elif target == "android:id/button1" and self.state.startswith("dialog:"):
                name = self.state[7:]
                assert name in {"restore.png", "keep_deleted.png"}
                self.deleted.add(name)
                self.state = "main" if len(self.deleted) == 2 else "viewer:keep_deleted.png"
            else:
                raise AssertionError((action, self.state))
        else:
            raise AssertionError((action, self.state))
        return {"success": True}

    def evidence(self, adb, serial, root, *, deadline):
        assert (adb, serial, root) == (self.adb_path, self.serial, f"/sdcard/ResumeBench/{self.task_id}")
        evidence = gallery_snapshot(self.task_id)
        if self.task_id == 2018:
            for row in evidence["media"]:
                if Path(row["path"]).name not in self.deleted and row["state"] == "trash":
                    row.update(state="live", deleted_ts=0)
                    evidence["live"]["files"][row["path"]] = evidence["trash_storage"]["files"].pop(row["path"])
            if not evidence["trash_storage"]["files"]:
                evidence["trash_storage"]["directories"] = []
        return evidence


class GalleryPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def worker(self, task_id, *, filenames=True, label="run", checker=None):
        device, report = GalleryDevice(task_id, filenames=filenames), {"model_calls": 0}
        worker = prep.GalleryPreparer(device, task_id, self.directory / label, report, checker=checker)
        return device, report, worker

    def test_both_tasks_baseline_and_entry_use_full_inventory_and_only_expected_ui(self):
        for task_id in (2018, 2019):
            for state in ("baseline", "entry"):
                device, report, worker = self.worker(task_id, filenames=False, label=f"{task_id}-{state}")
                with patch.object(prep, "prepare_gallery_files", return_value={"status": "ok", "manifest_path": "owner.json"}) as fixture, \
                     patch.object(prep, "read_gallery_snapshot", side_effect=device.evidence) as read:
                    worker.run(state)
                fixture.assert_called_once()
                self.assertEqual(read.call_count, 2)
                self.assertEqual(device.shells, [("am", "start", "-W", "-n", prep.MAIN)])
                toggle = [a for a in device.actions if a.get("target", {}).get("value", "").endswith("toggle_filename")]
                self.assertEqual(len(toggle), 1)
                confirmations = [a for a in device.actions if a.get("target", {}).get("value") == "android:id/button1"]
                self.assertEqual(len(confirmations), 2 if task_id == 2018 else 0)
                expected = "main" if state == "baseline" else "album:" + ("Recycle bin" if task_id == 2018 else "RB2019Rotate")
                self.assertEqual(device.state, expected)
                self.assertEqual(report["model_calls"], 0)
                self.assertEqual(report["final_check"], f"gallery_{task_id}_" + ("initial" if state == "baseline" else "entry"))
                self.assertTrue(all(item["result"]["status"] == "true" for item in report["checks"] if item["name"] in ("seed_media", "initial_media")))

    def test_visible_filenames_are_not_toggled_and_partial_names_fail_closed(self):
        for filenames in (True, "partial"):
            device, _, worker = self.worker(2019, filenames=filenames, label=str(filenames))
            with patch.object(prep, "prepare_gallery_files", return_value={"status": "ok"}), \
                 patch.object(prep, "read_gallery_snapshot", side_effect=device.evidence):
                if filenames is True:
                    worker.run("entry")
                else:
                    with self.assertRaisesRegex(prep.PreparationError, "partial"):
                        worker.run("entry")
            self.assertFalse(any(a.get("target", {}).get("value", "").endswith("toggle_filename") for a in device.actions))

    def test_provider_error_stops_before_recycle_actions(self):
        device, _, worker = self.worker(2018)
        with patch.object(prep, "prepare_gallery_files", return_value={"status": "ok"}), \
             patch.object(prep, "read_gallery_snapshot", return_value={"status": "error"}):
            with self.assertRaisesRegex(prep.PreparationError, "persisted inventory"):
                worker.run("baseline")
        self.assertFalse(device.deleted)
        self.assertFalse(any(a.get("target", {}).get("value", "").endswith("bottom_delete") for a in device.actions))

    def test_cleanup_authorization_precedes_every_business_action(self):
        device, _, worker = self.worker(2019)
        with patch.object(prep, "prepare_gallery_files", return_value={"status": "ok"}) as fixture:
            for options in ({}, {"reset_owned_files": True}):
                with self.assertRaises(prep.PreparationError):
                    worker.run("clean", **options)
            fixture.assert_not_called()
            worker.run("clean", reset_owned_files=True, fixture_manifest=Path("owner.json"))
        self.assertEqual(fixture.call_args.kwargs["manifest_path"], Path("owner.json"))
        self.assertTrue(fixture.call_args.kwargs["cleanup"])
        self.assertFalse(fixture.call_args.kwargs["reset"])
        self.assertEqual(device.actions, [])
        self.assertEqual(device.shells, [])

    def test_official_final_rule_is_checked_and_cannot_be_ignored(self):
        official = Checker({"version": 7, "checks": {"gallery_2019_entry": prep.viewer_rule("arrow.png")}})
        device, _, worker = self.worker(2019, checker=official)
        with patch.object(prep, "prepare_gallery_files", return_value={"status": "ok"}), \
             patch.object(prep, "read_gallery_snapshot", side_effect=device.evidence):
            with self.assertRaisesRegex(prep.PreparationError, "registered check"):
                worker.run("entry")
        self.assertEqual(device.state, "album:RB2019Rotate")

    def test_calibrated_dialog_requires_exact_target_and_recycle_confirmation(self):
        _, _, worker = self.worker(2018)
        original = json.loads((CALIBRATION / "delete-restore/02/state.json").read_text())
        self.assertEqual(worker.checker.check("delete_restore.png", original)["status"], "true")
        for resource, attribute, value in (("skip_the_recycle_bin_checkbox", "checked", "true"),
                ("delete_remember_checkbox", "checked", "true"), ("delete_remember_title", "text", "Delete every image?")):
            state = deepcopy(original)
            tree = ET.fromstring(state["xml"])
            next(n for n in tree.iter("node") if n.get("resource-id") == prep.PREFIX + resource).set(attribute, value)
            state["xml"] = ET.tostring(tree, encoding="unicode")
            self.assertEqual(worker.checker.check("delete_restore.png", state)["status"], "false")

    def test_calibrated_prepare_pages_have_matching_guards(self):
        cases = {2018: [("main", "all-seeded/00"), ("album_RB2018Recovery_visible", "recovery-album/03"),
                        ("viewer_restore.png", "delete-restore/01"), ("viewer_keep_deleted.png", "restore-trashed/01"),
                        ("delete_keep_deleted.png", "both-trashed/01"), ("baseline", "both-trashed/02"),
                        ("album_Recycle bin_visible", "recycle-entry/01")],
                 2019: [("baseline", "all-seeded/00"), ("album_RB2019Rotate_hidden", "rotate-album/01"),
                        ("album_RB2019Rotate_visible", "rotate-filenames/01")]}
        for task_id, examples in cases.items():
            _, _, worker = self.worker(task_id)
            for name, capture in examples:
                state = json.loads((CALIBRATION / capture / "state.json").read_text())
                with self.subTest(name=name):
                    self.assertEqual(worker.checker.check(name, state)["status"], "true")

    def test_cli_rejects_cleanup_without_manifest_before_device_creation(self):
        with patch("resumebench.devices.appium.AppiumDevice") as device, contextlib.redirect_stdout(io.StringIO()):
            result = prep.main(2018, ["--state", "clean", "--output-dir", str(self.directory)])
        self.assertEqual(result, 1)
        device.assert_not_called()
        reports = list(self.directory.glob("preparation-*/result.json"))
        self.assertEqual(len(reports), 1)
        self.assertFalse(json.loads(reports[0].read_text())["passed"])


if __name__ == "__main__":
    unittest.main()
