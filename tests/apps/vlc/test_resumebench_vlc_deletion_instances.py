"""Parameter binding, protection and owned reset for 2028 deletion instances."""
from copy import deepcopy
import hashlib
import json
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

from resumebench.core.instances import get_instance, semantic_digest
from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.evaluation.apps.vlc_collections import CONTRACTS
from resumebench.schemas.vlc import AUDIO_DIGESTS, deletion_parameters, validate_record
from scripts.vlc.deletion_config import instance_records, reference_plan_from_record
from scripts.vlc.fixture import media_assets, playlist_inventory
from scripts.vlc.instance_config import build
from scripts.vlc.prepare_collections import VlcCollectionPreparer, PreparationError, collection_ui_rules
from tests.apps.vlc.test_resumebench_vlc_collections import snapshot, score
from tests.paths import PROJECT_ROOT


def baseline(task_id):
    result = snapshot(task_id)
    p = CONTRACTS[task_id]
    shared_id = p["members"].index(p["keep_members"][0]) + 1
    result["tables"]["PlaylistMediaRelation"][0]["media_id"] = shared_id
    result["tables"]["Playlist"].append({"id_playlist": 3, "name": "Unrelated ordered list",
                                         "creation_date": 90, "is_favorite": 1})
    result["tables"]["PlaylistMediaRelation"].extend([
        {"playlist_id": 3, "position": 1, "media_id": 2},
        {"playlist_id": 3, "position": 2, "media_id": 1},
    ])
    return result


def remove_playlist(value, identity=2):
    result = deepcopy(value)
    result["tables"]["Playlist"] = [row for row in result["tables"]["Playlist"] if row["id_playlist"] != identity]
    result["tables"]["PlaylistMediaRelation"] = [row for row in result["tables"]["PlaylistMediaRelation"]
                                                 if row["playlist_id"] != identity]
    return result


def owner_manifest(task_id):
    before = baseline(task_id)
    original = remove_playlist(remove_playlist(before), 1)
    return {"version": 1, "owner": "resumebench-vlc-collections", "task_id": task_id,
            "serial": "offline", "package": vlc.PACKAGE, "stage": "applied", "media_manifest": "media.json",
            "original_snapshot": original, "original_playlists": playlist_inventory(original),
            "baseline_snapshot": before, "parameters_sha256": semantic_digest(deletion_parameters(task_id))}


class DeletionInstanceEvidenceTests(unittest.TestCase):
    def test_two_combinations_are_unfinished_initially_and_only_target_deletion_completes(self):
        for tid in (2028, 2138):
            with self.subTest(task_id=tid):
                before = baseline(tid)
                self.assertEqual(score(before, kind="initial"), "true")
                self.assertEqual(score(before, before), "false")
                self.assertEqual(score(remove_playlist(before), before), "true")
                self.assertEqual(score(remove_playlist(before, 1), before), "false")
                self.assertEqual(score(remove_playlist(before), kind="initial"), "false")

    def test_second_shared_track_and_other_list_order_are_protected(self):
        variant = deepcopy(CONTRACTS[2138])
        variant["keep_members"] = (variant["members"][1],)
        scope = patch.dict(CONTRACTS, {2138: variant})
        scope.start()
        self.addCleanup(scope.stop)
        before = baseline(2138)
        self.assertEqual(before["tables"]["PlaylistMediaRelation"][0]["media_id"], 2)
        mutations = [
            lambda s: s["tables"]["PlaylistMediaRelation"][0].update(media_id=1),
            lambda s: [row.update(media_id=3 - row["media_id"]) for row in s["tables"]["PlaylistMediaRelation"]
                       if row["playlist_id"] == 3],
            lambda s: s["tables"]["Playlist"][0].update(name="Changed protected list"),
            lambda s: s["files"]["files"][variant["keep_members"][0]].update(sha256="f" * 64),
            lambda s: s["tables"]["File"][1].update(mrl="file:///storage/emulated/0/ResumeBench/2028/rb2028_b.wav"),
        ]
        for mutate in mutations:
            after = remove_playlist(before)
            mutate(after)
            with self.subTest(mutation=mutate):
                self.assertEqual(score(after, before), "false")

    def test_renaming_or_recreating_target_cannot_substitute_for_deletion(self):
        before = baseline(2138)
        renamed = deepcopy(before)
        renamed["tables"]["Playlist"][1]["name"] = "Renamed target"
        self.assertEqual(score(renamed, before), "false")
        replaced = remove_playlist(before)
        replaced["tables"]["Playlist"].append({**before["tables"]["Playlist"][1], "id_playlist": 4})
        self.assertEqual(score(replaced, before), "false")

    def test_cross_instance_seed_and_missing_evidence_are_errors(self):
        for original in (None, snapshot(2028)):
            with self.subTest(original=original and original["task_id"]), self.assertRaises(vlc.VlcEvidenceError):
                score(remove_playlist(baseline(2138)), original)
        with self.assertRaises(vlc.VlcEvidenceError):
            vlc.evaluate_vlc({"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": 2138, "kind": "goal"},
                             {"vlc_snapshot": remove_playlist(baseline(2028)), "initial_vlc_snapshot": baseline(2138)})


class DeletionInstancePreparationTests(unittest.TestCase):
    def test_owned_files_have_the_parameterized_pinned_bytes(self):
        for tid in (2028, 2138):
            with self.subTest(task_id=tid):
                assets = media_assets(tid)
                self.assertEqual({name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                                  for name, data in assets.items()}, vlc.FILE_SPECS[tid])
        self.assertNotEqual(set(vlc.FILE_SPECS[2138]), set(vlc.FILE_SPECS[2028]))
        variant = deletion_parameters(2138)
        variant["frequencies_hz"] = [440, 550]
        expected = {name: AUDIO_DIGESTS[frequency] for name, frequency in
                    zip(variant["members"], variant["frequencies_hz"])}
        with patch("scripts.vlc.fixture.deletion_parameters", return_value=variant), \
                patch.dict(vlc.FILE_SPECS, {2138: expected}):
            assets = media_assets.__wrapped__(2138)
        self.assertEqual({name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
                          for name, data in assets.items()}, expected)

    def test_manifest_binds_instance_device_and_parameters_before_mutation(self):
        with tempfile.TemporaryDirectory() as directory:
            for tid in (2138,):
                worker = VlcCollectionPreparer(SimpleNamespace(serial="offline"), tid, directory, {})
                manifest = owner_manifest(tid)
                worker.validate_manifest(manifest)
                for changed in ({**manifest, "task_id": 2028}, {**manifest, "serial": "other"},
                                {**manifest, "parameters_sha256": "f" * 64},
                                {**manifest, "baseline_snapshot": snapshot(2028)}):
                    with self.subTest(task_id=tid), self.assertRaises((PreparationError, vlc.VlcEvidenceError)):
                        worker.validate_manifest(changed)

    def test_owned_reset_allows_completed_deletion_but_not_protected_damage(self):
        with tempfile.TemporaryDirectory() as directory:
            for tid in (2138,):
                worker = VlcCollectionPreparer(SimpleNamespace(serial="offline"), tid, directory, {})
                manifest = owner_manifest(tid)
                after = remove_playlist(manifest["baseline_snapshot"])
                self.assertIsNone(worker.assert_owned_scope(after, manifest))
                after["tables"]["PlaylistMediaRelation"][0]["position"] = 9
                with self.assertRaises(PreparationError):
                    worker.assert_owned_scope(after, manifest)
                recreated = deepcopy(manifest["baseline_snapshot"])
                recreated["tables"]["Playlist"][1]["id_playlist"] = 4
                for row in recreated["tables"]["PlaylistMediaRelation"]:
                    if row["playlist_id"] == 2:
                        row["playlist_id"] = 4
                worker.assert_prepared_preservation(recreated, manifest, recreated=True)
                with self.assertRaises(PreparationError):
                    worker.assert_prepared_preservation(recreated, manifest)

    def test_shared_member_binding_is_used_in_preparation_and_handoff(self):
        for tid in (2028, 2138):
            p = CONTRACTS[tid]
            conditions = collection_ui_rules(tid)["keep_detail"]["conditions"]
            shared = next(row for row in conditions if row["name"] == "shared_media_preserved")
            self.assertEqual(shared["equals"]["text"], p["keep_members"][0])


class DeletionInstanceConfigurationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = {name: yaml.safe_load((PROJECT_ROOT / "resumebench/configs" /
                    (name + (".json" if name == "tasks" else ".yaml"))).read_text())
                    for name in ("tasks", "scenarios", "flows", "locators", "checks", "recipes")}

    def test_generated_records_match_registered_bindings_and_all_six_sections(self):
        records = instance_records()
        before = deepcopy(self.base)
        result = build(self.base, records)
        self.assertEqual(self.base, before)
        for record in records:
            tid, p = record["task_id"], record["parameters"]
            self.assertEqual(record, get_instance(tid))
            self.assertEqual(result["checks"][f"vlc_{tid}_goal"]["task_id"], tid)
            shared = next(row for row in result["checks"][f"vlc_{tid}_handoff"]["conditions"]
                          if row["name"] == "shared_media_preserved")
            self.assertEqual(shared["equals"]["text"], p["keep_members"][0])
            self.assertIn(p["keep_playlist"], repr(result["locators"][f"vlc_{tid}_open_keep"]))
            self.assertIn(record["scenario_id"], result["flows"])
            self.assertEqual(result["scenarios"]["entries"][f"vlc_{tid}_entry"]["task_id"], tid)
            self.assertTrue(any(row["task_id"] == tid for row in result["recipes"]))
            task = next(row for row in result["tasks"] if row["id"] == tid)
            self.assertIn(f"--task-id {tid}", task["preparation"]["instructions"])
        self.assertNotIn("vlc_2028_", repr(result))
        self.assertNotIn("Finished Lessons", repr(result))

    def test_unsupported_names_media_and_cross_task_parameters_rejected(self):
        record = instance_records()[0]
        for change in ({"root": "/sdcard/ResumeBench/2028"}, {"target_playlist": "Wrong' XPath"},
                       {"target_playlist": record["parameters"]["keep_playlist"]},
                       {"members": ["../other.wav", "rain.wav"]},
                       {"members": ["same.wav", "same.wav"]}, {"keep_members": ["missing.wav"]},
                       {"frequencies_hz": [True, 440]}, {"duration_seconds": 600}):
            changed = deepcopy(record)
            changed["parameters"].update(change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_record(changed)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            build(self.base, [record, record])

    def test_references_reuse_four_and_three_decisions_with_no_recovery_deletion(self):
        for record in instance_records():
            for mode, count in (("no_takeover", 4), ("takeover", 3)):
                path = PROJECT_ROOT / "scripts/vlc/reference" / f'{record["task_id"]}-{mode}.json'
                reference = json.loads(path.read_text())
                self.assertEqual(reference, reference_plan_from_record(record, mode))
                self.assertEqual(len(reference["steps"]), count)
                self.assertEqual(reference["steps"][-1]["action"]["action"], "done")
                self.assertIn(record["parameters"]["keep_playlist"], repr(reference["steps"][-1]))
                self.assertNotIn("vlc_snapshot", repr(reference))
                if mode == "takeover":
                    self.assertEqual(reference["scenario_id"], record["scenario_id"])
                    self.assertNotIn("delete_button", repr(reference))


if __name__ == "__main__":
    unittest.main()
