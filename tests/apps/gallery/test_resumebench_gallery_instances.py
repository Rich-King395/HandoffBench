"""Rename parameter variants retain image ownership and device-clock business time."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.core.instances import get_instance
from resumebench.evaluation.apps import gallery_evidence as ge
from scripts.gallery import files as fixture
from scripts.gallery.fixtures import assets, allowed_assets, file_rule, RENAME_SPECS
from tests.apps.gallery.test_resumebench_gallery_round2 import evidence, Round2MemoryDevice
from tests.paths import PROJECT_ROOT


class GalleryRenameInstanceTests(unittest.TestCase):
    def score(self, tid, initial, current):
        return ge.evaluate_gallery(file_rule(tid, goal=True),
                   {"gallery": current, "initial_gallery": initial})["status"]

    def test_initial_cannot_pass_goal_and_rename_requires_original_png(self):
        for tid in (2044, 2045):
            initial, final = evidence(tid), evidence(tid, goal=True)
            self.assertEqual(self.score(tid, initial, initial), "false")
            self.assertEqual(self.score(tid, initial, final), "true")
            spec = RENAME_SPECS[tid]
            self.assertEqual(file_rule(tid, goal=True)["preserve_media_from"],
                             {spec["destination_path"]: spec["source_path"]})
            for path in (spec["destination_path"], spec["protected_path"]):
                wrong = deepcopy(final)
                other = spec["protected_path"] if path == spec["destination_path"] else spec["destination_path"]
                wrong["live"]["files"][path] = deepcopy(final["live"]["files"][other])
                self.assertEqual(self.score(tid, initial, wrong), "false")

    def test_extra_copy_and_changed_favorite_are_not_a_valid_rename(self):
        for tid in (2044, 2045):
            initial, final, spec = evidence(tid), evidence(tid, goal=True), RENAME_SPECS[tid]
            copy = deepcopy(final)
            copy["live"]["files"][spec["source_path"]] = deepcopy(copy["live"]["files"][spec["destination_path"]])
            self.assertEqual(self.score(tid, initial, copy), "false")
            for path in (spec["destination_path"], spec["protected_path"]):
                changed = deepcopy(final)
                changed["favorites"].append({"id": 30, "path": path})
                self.assertEqual(self.score(tid, initial, changed), "false")
            del final["favorites"]
            with self.assertRaises(ge.GalleryEvidenceError): self.score(tid, initial, final)

    def test_manifest_binds_both_paths_and_reset_restores_original_bytes(self):
        for tid in (2044, 2045):
            with self.subTest(task_id=tid), tempfile.TemporaryDirectory() as directory:
                root, memory = Path(directory), Round2MemoryDevice()
                memory.manifest = root / "seed/gallery_fixture_manifest.json"
                with patch.object(fixture, "GalleryReader", side_effect=memory.reader), \
                     patch.object(fixture.subprocess, "run", side_effect=memory.write):
                    seeded = fixture.prepare_gallery_files("adb", "emulator-5554", tid, root / "seed")
                    manifest = Path(seeded["manifest_path"])
                    identity = json.loads(manifest.read_text())
                    self.assertEqual(identity["task_id"], tid)
                    self.assertEqual(set(identity["allowed_files_sha256"]), set(allowed_assets(tid)))
                    base, spec = f"/storage/emulated/0/ResumeBench/{tid}/", RENAME_SPECS[tid]
                    memory.files[base + spec["destination_path"]] = memory.files.pop(base + spec["source_path"])
                    reset = fixture.prepare_gallery_files("adb", "emulator-5554", tid, root / "reset",
                                reset=True, manifest_path=manifest)
                    self.assertEqual(reset["action"], "reset")
                    self.assertEqual(memory.files, {base + p: data for p, data in assets(tid).items()})
                    self.assertEqual(set(memory.mtimes.values()), {memory.device_seconds})
                    self.assertEqual(reset["device_clock"]["epoch_seconds"], memory.device_seconds)
                    self.assertTrue(all(op["verified_mtime_seconds"] == memory.device_seconds
                                        for op in reset["operations"] if op["operation"] == "write_owned_png"))

    def test_invalid_device_clock_stops_before_file_or_database_mutations(self):
        with tempfile.TemporaryDirectory() as directory:
            root, memory = Path(directory), Round2MemoryDevice()
            memory.manifest = root / "seed/gallery_fixture_manifest.json"
            with patch.object(fixture, "GalleryReader", side_effect=memory.reader), \
                 patch.object(fixture.subprocess, "run", side_effect=memory.write) as writer:
                seeded = fixture.prepare_gallery_files("adb", "emulator-5554", 2044, root / "seed")
                memory.device_seconds = 0
                before_calls, before_writes = len(memory.calls), writer.call_count
                with self.assertRaisesRegex(fixture.GalleryFixtureError, "device clock"):
                    fixture.prepare_gallery_files("adb", "emulator-5554", 2044, root / "failed",
                        reset=True, manifest_path=Path(seeded["manifest_path"]))
                self.assertEqual(writer.call_count, before_writes)
                self.assertFalse(any(c[0] in {"sqlite3", "rm", "rmdir", "mkdir", "touch"}
                                     for c in memory.calls[before_calls:]))

    def test_unknown_task_never_inherits_rename_operation(self):
        with self.assertRaises(ValueError): file_rule(9999, goal=True)
        with self.assertRaises(ValueError): allowed_assets(9999)

    def test_reference_plans_bind_names_and_terminal_extension(self):
        for tid in (2044, 2045):
            record, spec = get_instance(tid), RENAME_SPECS[tid]
            for mode, count in (("no_takeover", 9), ("takeover", 7)):
                plan = json.loads((PROJECT_ROOT / f"scripts/gallery/reference/{tid}-{mode}.json").read_text())
                self.assertEqual((plan["task_id"], plan["mode"], len(plan["steps"])), (tid, mode, count))
                text = json.dumps(plan)
                self.assertNotIn("RB2023Rename", text)
                self.assertIn(spec["source_basename"] + ".png", text)
                self.assertIn(spec["destination_basename"], text)
                if mode == "takeover": self.assertEqual(plan["scenario_id"], record["scenario_id"])
                else:
                    confirmation = next(s for s in plan["steps"] if s["name"] == "confirm_rename")
                    self.assertEqual(confirmation["guards"][1]["selector"]["equals"]["text"], "png")
                self.assertEqual(plan["steps"][-1]["action"], {"action": "done"})


if __name__ == "__main__":
    unittest.main()
