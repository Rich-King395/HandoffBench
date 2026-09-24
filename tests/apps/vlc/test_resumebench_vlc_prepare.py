"""Offline ownership and calibrated-control regression for VLC preparation."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from resumebench.devices.appium import validate_control
from resumebench.evaluation.checks import Checker
from scripts.vlc import fixture
from scripts.vlc.prepare import PREFIX, PreparationError, VlcPreparer, ui_rules
from tests.apps.vlc.test_resumebench_vlc_evidence import initial_snapshot, goal_snapshot
from tests.apps.vlc.test_resumebench_vlc_playback import lesson_snapshot

vlc = fixture.vlc
ROOT = Path(__file__).resolve().parents[3]
CALIBRATION = ROOT / "tests/fixtures/recorded_inputs/vlc"


def original_snapshot():
    value = initial_snapshot()
    value["tables"]["Playlist"] = []
    value["tables"]["PlaylistMediaRelation"] = []
    return value


def ownership():
    return fixture.finish_manifest(fixture.begin_manifest(original_snapshot(), "serial", "/tmp/media.json"),
                                   initial_snapshot())


class PlaylistOwnershipTests(unittest.TestCase):
    def test_seed_manifest_round_trip_and_allowed_rollback_states(self):
        manifest = json.loads(json.dumps(ownership()))
        fixture.validate_manifest(manifest, "serial")
        self.assertIsNone(fixture.assert_reset_scope(initial_snapshot(), manifest, "serial"))
        for retained in ([], [1], [2], [1, 2]):
            snapshot = goal_snapshot()
            snapshot["tables"]["PlaylistMediaRelation"] = [
                r for r in snapshot["tables"]["PlaylistMediaRelation"]
                if r["playlist_id"] == 1 or r["media_id"] in retained]
            with self.subTest(retained=retained):
                self.assertEqual(fixture.assert_reset_scope(snapshot, manifest, "serial")["id_playlist"], 10)

    def test_preexisting_named_playlist_is_not_adopted(self):
        for snapshot in (initial_snapshot(), goal_snapshot()):
            with self.subTest(snapshot=snapshot), self.assertRaisesRegex(fixture.FixtureError, "without_original_ownership"):
                fixture.begin_manifest(snapshot, "serial", "/tmp/media.json")

    def test_foreign_lists_and_keep_changes_stop_reset(self):
        mutations = [lambda s: s["tables"]["Playlist"][0].update(name="renamed"),
                     lambda s: s["tables"]["Playlist"][0].update(is_favorite=1),
                     lambda s: s["tables"]["Playlist"][0].update(creation_date=999),
                     lambda s: s["tables"]["PlaylistMediaRelation"][0].update(media_id=1),
                     lambda s: s["tables"]["Playlist"].append(
                         {"id_playlist": 22, "name": "user playlist", "is_favorite": 0, "creation_date": 2})]
        for mutate in mutations:
            snapshot = goal_snapshot(); mutate(snapshot)
            with self.subTest(mutate=mutate), self.assertRaisesRegex(fixture.FixtureError, "protected_or_unowned"):
                fixture.assert_reset_scope(snapshot, ownership(), "serial")

    def test_original_nonowned_playlists_survive_seed_and_reset(self):
        original = original_snapshot()
        external = {"id_playlist": 20, "name": "prior user playlist", "creation_date": 100, "is_favorite": 1}
        relation = {"playlist_id": 20, "position": 1, "media_id": 1}
        original["tables"]["Playlist"].append(external)
        original["tables"]["PlaylistMediaRelation"].append(relation)
        baseline = initial_snapshot()
        baseline["tables"]["Playlist"].append(deepcopy(external))
        baseline["tables"]["PlaylistMediaRelation"].append(deepcopy(relation))
        manifest = fixture.finish_manifest(fixture.begin_manifest(original, "serial", "/tmp/media.json"), baseline)
        current = goal_snapshot(baseline, target_id=30)
        fixture.assert_reset_scope(current, manifest, "serial")
        current["tables"]["Playlist"][1]["name"] = "renamed user playlist"
        with self.assertRaisesRegex(fixture.FixtureError, "protected_or_unowned"):
            fixture.assert_reset_scope(current, manifest, "serial")

    def test_target_with_foreign_or_duplicate_members_is_not_deleted(self):
        for ids in ([3], [1, 1], [1, 2, 3]):
            snapshot = goal_snapshot()
            snapshot["tables"]["PlaylistMediaRelation"] = snapshot["tables"]["PlaylistMediaRelation"][:1] + [
                {"playlist_id": 10, "position": pos, "media_id": identity} for pos, identity in enumerate(ids, 1)]
            with self.subTest(ids=ids), self.assertRaisesRegex(fixture.FixtureError, "not_a_declared_owned_outcome"):
                fixture.assert_reset_scope(snapshot, ownership(), "serial")

    def test_changed_media_or_library_identity_blocks_reset(self):
        for mutate in (lambda s: s["files"]["files"]["track_a.wav"].update(sha256="1" * 64),
                       lambda s: s["tables"]["File"][-1].update(id_file=90)):
            snapshot = goal_snapshot(); mutate(snapshot)
            with self.subTest(mutate=mutate), self.assertRaises(fixture.FixtureError):
                fixture.assert_reset_scope(snapshot, ownership(), "serial")

    def test_incomplete_wrong_device_or_tampered_manifest_rejected(self):
        for mutate in (lambda m: m.update(stage="preparing_entry"), lambda m: m.update(serial="other"),
                       lambda m: m["original_playlists"].update(playlists=[{}])):
            manifest = ownership(); mutate(manifest)
            with self.subTest(mutate=mutate), self.assertRaises(fixture.FixtureError):
                fixture.assert_reset_scope(goal_snapshot(), manifest, "serial")


class FakeMediaReader:
    def __init__(self, adb_path, serial, root, **unused):
        self.root, self.present, self.operations = root, True, []
        self.files = deepcopy(vlc.FILE_SPECS[int(root.rsplit("/", 1)[1])])

    def _run(self, args, **unused):
        self.operations.append(args)
        if args == ["readlink", "-f", "/sdcard"]:
            return b"/storage/emulated/0\n"
        if args[0] == "rm":
            self.files.pop(args[-1].rsplit("/", 1)[1])
        elif args[0] == "rmdir":
            self.present = False
        return b""

    def _stat(self, path, **unused):
        if path.endswith(self.root.rsplit("/", 1)[1]) and not self.present:
            return None
        return (stat.S_IFDIR | 0o755, 0, 0, 0, 0, 0, 1)

    def inventory(self):
        return {"root": self.root, "directories": ["."], "files": deepcopy(self.files)}


class MediaOwnershipTests(unittest.TestCase):
    def test_deterministic_assets_reproduce_all_calibrated_hashes(self):
        for task_id in (2024, 2025):
            assets = fixture.media_assets(task_id)
            self.assertEqual(set(assets), set(vlc.FILE_SPECS[task_id]))
            self.assertEqual({name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                              for name, data in assets.items()}, vlc.FILE_SPECS[task_id])

    def test_existing_directory_without_receipt_fails_before_mutation(self):
        reader = FakeMediaReader("adb", "serial", "/sdcard/ResumeBench/2024")
        with tempfile.TemporaryDirectory() as directory, patch.object(vlc, "VlcReader", return_value=reader), \
                patch.object(fixture.subprocess, "run", side_effect=AssertionError("must not push")):
            with self.assertRaisesRegex(fixture.FixtureError, "explicit_calibration_receipt"):
                fixture.prepare_media_files("adb", "serial", directory)
            self.assertTrue(all(args[0] == "readlink" for args in reader.operations))
            self.assertFalse((Path(directory) / "media-ownership.json").exists())

    def test_explicit_receipt_reuse_and_cleanup_only_exact_owned_paths(self):
        reader = FakeMediaReader("adb", "serial", "/sdcard/ResumeBench/2024")
        with tempfile.TemporaryDirectory() as directory, patch.object(vlc, "VlcReader", return_value=reader), \
                patch.object(fixture.subprocess, "run", side_effect=AssertionError("existing files need no push")):
            directory = Path(directory)
            receipt = directory / "receipt.json"
            receipt.write_text(json.dumps({name: {"size": record["bytes"], "sha256": record["sha256"], "duration_seconds": 120}
                                           for name, record in vlc.FILE_SPECS[2024].items()}))
            result = fixture.prepare_media_files("adb", "serial", directory / "seed", calibration_media_manifest=receipt)
            manifest_path = result["manifest_path"]
            fixture.prepare_media_files("adb", "serial", directory / "reuse", manifest_path=manifest_path)
            fixture.prepare_media_files("adb", "serial", directory / "clean", manifest_path=manifest_path, cleanup=True)
            deletes = [args for args in reader.operations if args[0] in ("rm", "rmdir")]
            self.assertEqual(deletes, [["rm", "--", reader.root + "/" + name] for name in sorted(vlc.FILE_SPECS[2024])]
                             + [["rmdir", "--", reader.root]])
            self.assertEqual(json.loads(Path(manifest_path).read_text())["stage"], "cleaned")

    def test_missing_cleanup_manifest_and_foreign_media_fail_closed(self):
        reader = FakeMediaReader("adb", "serial", "/sdcard/ResumeBench/2024")
        with tempfile.TemporaryDirectory() as directory, patch.object(vlc, "VlcReader", return_value=reader):
            with self.assertRaisesRegex(fixture.FixtureError, "original_media_manifest_required"):
                fixture.prepare_media_files("adb", "serial", directory, cleanup=True)
            reader.files["user.wav"] = deepcopy(reader.files["keep.wav"])
            with self.assertRaisesRegex(fixture.FixtureError, "foreign_missing_or_changed"):
                fixture._exact_files(reader, 2024)
            self.assertFalse(any(args[0] in ("rm", "rmdir", "mkdir") for args in reader.operations))

    def test_atomic_manifest_does_not_overwrite_existing_or_follow_symlink(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            fixture.write_json(path, {"original": True}, exclusive=True)
            with self.assertRaises(FileExistsError):
                fixture.write_json(path, {}, exclusive=True)
            alias = Path(directory) / "alias.json"
            alias.symlink_to(path)
            with self.assertRaises(fixture.FixtureError):
                fixture.write_json(alias, {})
            self.assertEqual(json.loads(path.read_text()), {"original": True})


class RecordingPreparer(VlcPreparer):
    def __init__(self):
        self.actions = []

    def tracks(self):
        pass

    def playlists(self):
        pass

    def control(self, action, *, before=None, after=None):
        validate_control(action)
        self.actions.append((action, before, after))


class PreparationControlTests(unittest.TestCase):
    def test_seed_waits_for_saved_keep_member_not_just_created_empty_row(self):
        empty_keep = initial_snapshot()
        empty_keep["tables"]["PlaylistMediaRelation"] = []
        with tempfile.TemporaryDirectory() as directory:
            device = SimpleNamespace(serial="serial", adb_path="adb")
            worker = VlcPreparer(device, 2024, directory, {})
            with patch.object(worker, "restart"), patch.object(worker, "tracks", return_value={}), \
                    patch.object(worker, "add_playlist") as create, \
                    patch("scripts.vlc.prepare.time.sleep"), \
                    patch("scripts.vlc.prepare.prepare_media_files", return_value={"manifest_path": "/tmp/media.json"}), \
                    patch.object(vlc, "read_vlc_snapshot", side_effect=[original_snapshot(), empty_keep, initial_snapshot()]) as read:
                snapshot = worker.run("baseline")
            self.assertEqual(read.call_count, 3)
            create.assert_called_once_with(vlc.KEEP_PLAYLIST, ("keep.wav",))
            self.assertEqual(snapshot, initial_snapshot())
            manifest = json.loads((Path(directory) / "vlc-ownership.json").read_text())
            self.assertEqual(manifest["stage"], "applied")
            fixture.validate_manifest(manifest, "serial")

    def test_playback_reprepare_requires_explicit_reset_before_media_or_device_calls(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "manifest.json"
            path.write_text(json.dumps({"version": 1, "owner": "resumebench-vlc-playback", "task_id": 2025,
                "package": vlc.PACKAGE, "serial": "serial", "stage": "applied", "media_manifest": "/tmp/media.json",
                "baseline_snapshot": lesson_snapshot()}))
            worker = VlcPreparer(SimpleNamespace(serial="serial"), 2025, directory, {})
            with patch("scripts.vlc.prepare.prepare_media_files", side_effect=AssertionError("must not touch media")):
                with self.assertRaisesRegex(PreparationError, "requires_explicit_reset"):
                    worker.run("baseline", fixture_manifest=path)

    def test_create_saves_auto_selected_row_without_toggling_it(self):
        worker = RecordingPreparer()
        worker.add_playlist(vlc.TARGET_PLAYLIST, ("track_a.wav", "track_b.wav"))
        actions = [action for action, _, _ in worker.actions]
        self.assertEqual([action["op"] for action in actions], ["long_click", "click", "click", "click", "input", "click", "click"])
        self.assertEqual(actions[-2]["target"]["value"], PREFIX + "dialog_playlist_create")
        self.assertEqual(actions[-1]["target"]["value"], PREFIX + "dialog_playlist_save")
        self.assertNotIn("textView16", repr(actions))
        self.assertIn("audio_list", actions[0]["target"]["value"])

    def test_delete_is_name_scoped_and_waits_for_row_disappearance(self):
        worker = RecordingPreparer()
        worker.delete_playlist(vlc.TARGET_PLAYLIST)
        self.assertIn(vlc.TARGET_PLAYLIST, worker.actions[0][0]["target"]["value"])
        self.assertEqual(worker.actions[-1][1:], ("delete_confirm_" + vlc.TARGET_PLAYLIST, "absent_" + vlc.TARGET_PLAYLIST))
        with self.assertRaises(PreparationError):
            worker.delete_playlist("user playlist")

    def test_guards_match_calibrated_pages_and_reject_stale_delete_and_overlays(self):
        samples = [(2024, 7, "tracks"), (2024, 8, "selected_1"), (2024, 11, "dialog"),
                   (2024, 19, "created_" + vlc.TARGET_PLAYLIST), (2024, 22, "entry"),
                   (2024, 45, "delete_menu_" + vlc.TARGET_PLAYLIST),
                   (2024, 46, "delete_confirm_" + vlc.TARGET_PLAYLIST),
                   (2025, 35, "normal_speed"), (2025, 38, "full_paused"), (2025, 39, "advanced")]
        def captured(number):
            directory = next(CALIBRATION.glob(f"{number:03d}-*"))
            state = json.loads((directory / "state.json").read_text())
            state["xml"] = (directory / "ui.xml").read_text()
            return state
        for task_id, number, name in samples:
            with self.subTest(task=task_id, number=number, name=name):
                self.assertEqual(Checker({"version": 8, "checks": ui_rules(task_id)}).check(name, captured(number))["status"], "true")
        check = Checker({"version": 8, "checks": ui_rules(2024)})
        self.assertEqual(check.check("absent_" + vlc.TARGET_PLAYLIST, captured(47))["status"], "false")
        self.assertEqual(check.check("absent_" + vlc.TARGET_PLAYLIST, captured(50))["status"], "true")
        check = Checker({"version": 8, "checks": ui_rules(2025)})
        for number in (32, 35, 39):
            self.assertEqual(check.check("full_paused", captured(number))["status"], "false")
        for number in (34, 35):
            self.assertEqual(check.check("advanced", captured(number))["status"], "false")


if __name__ == "__main__":
    unittest.main()
