"""Deletion/reorder correctness and ownership guards without a device or model."""
from copy import deepcopy
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.evaluation.apps.vlc_collections import CONTRACTS
from scripts.vlc.fixture import media_assets, playlist_inventory
from scripts.vlc.prepare_collections import VlcCollectionPreparer, PreparationError
from tests.apps.vlc.test_resumebench_vlc_evidence import initial_snapshot


def snapshot(task_id):
    value = initial_snapshot()
    names = list(vlc.FILE_SPECS[task_id])
    count = len(names)
    value.update(task_id=task_id)
    value["files"].update(root=f"/sdcard/ResumeBench/{task_id}", files=deepcopy(vlc.FILE_SPECS[task_id]))
    tables = value["tables"]
    tables["Folder"][0]["path"] = f"file:///storage/emulated/0/ResumeBench/{task_id}/"
    tables["Media"] = tables["Media"][:count]
    tables["File"] = tables["File"][:count]
    for index, name in enumerate(names):
        tables["Media"][index].update(title=name, filename=name)
        tables["File"][index].update(mrl=tables["Folder"][0]["path"] + name,
                                      size=vlc.FILE_SPECS[task_id][name]["bytes"])
    tables["Playlist"] = [
        {"id_playlist": 1, "name": CONTRACTS[task_id]["keep"], "creation_date": 100, "is_favorite": 0},
        {"id_playlist": 2, "name": CONTRACTS[task_id]["target"], "creation_date": 101, "is_favorite": 0},
    ]
    tables["PlaylistMediaRelation"] = [{"playlist_id": 1, "position": 1, "media_id": 1}] + [
        {"playlist_id": 2, "position": index + 1, "media_id": index + 1} for index in range(count)]
    return value


def ordered(value, ids):
    result = deepcopy(value)
    result["tables"]["PlaylistMediaRelation"] = [row for row in result["tables"]["PlaylistMediaRelation"] if row["playlist_id"] != 2] + [
        {"playlist_id": 2, "position": index, "media_id": identity} for index, identity in enumerate(ids, 1)]
    return result


def deleted(value):
    result = deepcopy(value)
    result["tables"]["Playlist"] = result["tables"]["Playlist"][:1]
    result["tables"]["PlaylistMediaRelation"] = result["tables"]["PlaylistMediaRelation"][:1]
    return result


def score(current, initial=None, kind="goal"):
    return vlc.evaluate_vlc({"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": current["task_id"], "kind": kind},
                            {"vlc_snapshot": current, "initial_vlc_snapshot": initial})["status"]


class CollectionScoreTests(unittest.TestCase):
    def test_delete_target_preserves_shared_member_and_source_files(self):
        before = snapshot(2028)
        self.assertEqual(score(before, kind="initial"), "true")
        self.assertEqual(score(before, before), "false")
        self.assertEqual(score(deleted(before), before), "true")
        after = deleted(before)
        after["tables"]["PlaylistMediaRelation"] = []
        self.assertEqual(score(after, before), "false")

    def test_delete_wrong_list_rename_recreate_and_source_loss_fail(self):
        before = snapshot(2028)
        mutations = [lambda s: s["tables"]["Playlist"].append({"id_playlist": 3, "name": CONTRACTS[2028]["target"], "creation_date": 103, "is_favorite": 0}),
                     lambda s: s["tables"]["Playlist"][0].update(name="renamed Keep"),
                     lambda s: s["files"]["files"].pop("rb2028_a.wav"),
                     lambda s: s["tables"]["File"][0].update(mrl="file:///storage/emulated/0/ResumeBench/2028/spoof.wav")]
        for mutate in mutations:
            after = deleted(before)
            mutate(after)
            self.assertEqual(score(after, before), "false")
        renamed = deepcopy(before)
        renamed["tables"]["Playlist"][1]["name"] = "Renamed target"
        self.assertEqual(score(renamed, before), "false")

    def test_reorder_requires_same_original_identity_and_persistent_order(self):
        before = snapshot(2029)
        self.assertEqual(score(before, kind="initial"), "true")
        checkpoint = ordered(before, [3, 1, 2])
        self.assertEqual(score(checkpoint, kind="checkpoint"), "true")
        self.assertEqual(score(checkpoint, before), "false")
        goal = ordered(before, [3, 2, 1])
        self.assertEqual(score(goal, before), "true")
        self.assertEqual(score(goal, checkpoint), "true")
        for ids in ([1, 2, 3], [3, 1, 2], [3, 2], [3, 2, 2], [3, 2, 1, 1]):
            self.assertEqual(score(ordered(before, ids), before), "false")
        goal["tables"]["Playlist"][1]["id_playlist"] = 9
        for row in goal["tables"]["PlaylistMediaRelation"]:
            if row["playlist_id"] == 2:
                row["playlist_id"] = 9
        self.assertEqual(score(goal, before), "false")

    def test_ui_sort_or_history_cannot_substitute_for_stored_order(self):
        before = snapshot(2029)
        rule = {"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": 2029, "kind": "goal"}
        result = vlc.evaluate_vlc(rule, {"vlc_snapshot": before, "initial_vlc_snapshot": before,
                                      "xml": "<hierarchy>C B A</hierarchy>", "history": ["dragged C then B"]})
        self.assertEqual(result["status"], "false")

    def test_reorder_protects_list_fields_other_objects_and_media_identity(self):
        before = snapshot(2029)
        mutations = [lambda s: s["tables"]["Playlist"][1].update(is_favorite=1),
                     lambda s: s["tables"]["Playlist"][1].update(creation_date=102),
                     lambda s: s["tables"]["Playlist"][0].update(name="changed keep"),
                     lambda s: s["tables"]["PlaylistMediaRelation"][0].update(media_id=2),
                     lambda s: s["files"]["files"]["rb2029_c.wav"].update(sha256="1" * 64)]
        for mutate in mutations:
            after = ordered(before, [3, 2, 1])
            mutate(after)
            self.assertEqual(score(after, before), "false")

    def test_missing_cross_task_or_invalid_initial_is_evidence_error(self):
        goal = deleted(snapshot(2028))
        for initial in (None, snapshot(2029), goal):
            with self.assertRaises(vlc.VlcEvidenceError):
                score(goal, initial)

    def test_generated_new_audio_matches_pinned_bytes(self):
        import hashlib
        for task_id in (2028, 2029):
            assets = media_assets(task_id)
            self.assertEqual({name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                              for name, data in assets.items()}, vlc.FILE_SPECS[task_id])


class CollectionOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.device = SimpleNamespace(serial="offline", adb_path="adb")

    def worker(self, task_id):
        return VlcCollectionPreparer(self.device, task_id, Path(self.temporary.name), {})

    def test_reset_scope_only_permits_declared_deletion_or_permutations(self):
        for task_id in (2028, 2029):
            worker = self.worker(task_id)
            initial = snapshot(task_id)
            manifest = {"baseline_snapshot": initial}
            after = deleted(initial) if task_id == 2028 else ordered(initial, [3, 2, 1])
            worker.assert_owned_scope(after, manifest)
            after["tables"]["Playlist"][0]["name"] = "foreign edit"
            with self.assertRaises(PreparationError):
                worker.assert_owned_scope(after, manifest)

    def test_existing_manifest_or_cleanup_requires_explicit_authorization_before_files(self):
        worker = self.worker(2028)
        for state, reset, manifest in (("clean", False, None), ("baseline", False, Path("owner.json")),
                                        ("baseline", True, None)):
            with patch("scripts.vlc.prepare_collections.prepare_media_files") as prepare, self.assertRaises(PreparationError):
                worker.run(state, reset_owned_files=reset, fixture_manifest=manifest)
            prepare.assert_not_called()

    def test_post_reset_cannot_absorb_protected_list_or_source_changes(self):
        for task_id in (2028, 2029):
            worker = self.worker(task_id)
            baseline = snapshot(task_id)
            for change in (lambda s: s["tables"]["Playlist"][0].update(creation_date=999),
                           lambda s: s["tables"]["Playlist"][0].update(is_favorite=1),
                           lambda s: s["tables"]["PlaylistMediaRelation"][0].update(position=9),
                           lambda s: s["files"]["files"].pop(next(iter(s["files"]["files"])))):
                current = deepcopy(baseline)
                change(current)
                with self.assertRaises(PreparationError):
                    worker.assert_prepared_preservation(current, {"baseline_snapshot": baseline})

    def test_post_reset_only_deletion_task_may_recreate_its_target(self):
        for task_id in (2028, 2029):
            baseline = snapshot(task_id)
            current = deepcopy(baseline)
            current["tables"]["Playlist"][1]["id_playlist"] = 10
            for member in current["tables"]["PlaylistMediaRelation"]:
                if member["playlist_id"] == 2:
                    member["playlist_id"] = 10
            worker = self.worker(task_id)
            with self.assertRaises(PreparationError):
                worker.assert_prepared_preservation(current, {"baseline_snapshot": baseline})
            if task_id == 2028:
                worker.assert_prepared_preservation(current, {"baseline_snapshot": baseline}, recreated=True)
            else:
                with self.assertRaises(PreparationError):
                    worker.assert_prepared_preservation(current, {"baseline_snapshot": baseline}, recreated=True)

    def test_reorder_issues_bounded_semantic_drags_and_checks_persisted_order(self):
        worker = self.worker(2029)
        before = snapshot(2029)
        with patch.object(worker, "wait"), patch.object(worker, "control") as control, \
                patch.object(worker, "read", side_effect=[before, ordered(before, [3, 1, 2]), ordered(before, [3, 2, 1])]):
            worker.reorder(tuple(reversed(CONTRACTS[2029]["members"])))
        self.assertEqual(control.call_count, 2)
        for call in control.call_args_list:
            action = call.args[0]
            self.assertEqual(action["op"], "drag")
            self.assertEqual(action["target"]["by"], "xpath")
            self.assertIn("item_move", action["destination"]["value"])
            self.assertNotIn("coords", action)


if __name__ == "__main__":
    unittest.main()
