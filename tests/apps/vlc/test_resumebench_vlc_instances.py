"""Parameterized media identity, scoring and ownership regression (no device)."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import yaml

from resumebench.core.instances import get_instance, semantic_digest
from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.evaluation.apps.vlc_instances import playback_parameters, validate_record
from scripts.vlc import fixture
from scripts.vlc.instance_config import build
from scripts.vlc.prepare import VlcPreparer, PreparationError, ui_rules
from tests.apps.vlc.test_resumebench_vlc_playback import lesson_snapshot, player_xml
from tests.apps.vlc.test_resumebench_vlc_evidence import rule
from tests.paths import PROJECT_ROOT


def instance_snapshot(task_id):
    sample = lesson_snapshot()
    p = playback_parameters(task_id)
    name = p["media_filename"]
    sample.update(task_id=task_id)
    sample["session"]["title"] = name
    sample["files"] = {"root": p["root"], "directories": ["."], "files": deepcopy(vlc.FILE_SPECS[task_id])}
    sample["tables"]["Folder"][-1]["path"] = p["root"].replace("/sdcard", "file:///storage/emulated/0") + "/"
    sample["tables"]["Media"][-1].update(title=name, filename=name)
    sample["tables"]["File"][-1]["mrl"] = sample["tables"]["Folder"][-1]["path"] + name
    return sample


def score(task_id, *, current=None, original=None, speed=None, title=None, kind="goal"):
    p = playback_parameters(task_id)
    return vlc.evaluate_vlc(rule(kind, task_id), {
        "vlc_snapshot": current or instance_snapshot(task_id),
        "initial_vlc_snapshot": original or instance_snapshot(task_id),
        "xml": player_xml(speed or p["target_speed"], title=title or p["media_filename"]),
    })["status"]


class PlaybackInstanceEvidenceTests(unittest.TestCase):
    def test_both_instances_initial_not_goal_and_exact_speed_goal(self):
        for tid in (2050, 2051):
            with self.subTest(task_id=tid):
                self.assertEqual(score(tid, speed="1.00x", kind="initial"), "true")
                self.assertEqual(score(tid, speed="1.00x"), "false")
                self.assertEqual(score(tid), "true")
                self.assertEqual(score(tid, kind="initial"), "false")
                self.assertEqual(score(tid, speed="1.25x"), "false")
                self.assertEqual(score(tid, title="other.wav"), "false")

    def test_old_source_snapshot_is_not_accepted_for_an_instance(self):
        for tid in (2050, 2051):
            with self.subTest(task_id=tid), self.assertRaises(vlc.VlcEvidenceError):
                score(tid, current=lesson_snapshot())
            with self.subTest(initial_task_id=tid), self.assertRaises(vlc.VlcEvidenceError):
                score(tid, original=lesson_snapshot())

    def test_foreign_root_title_collision_playing_and_mutation_rejected(self):
        for tid in (2050, 2051):
            name = playback_parameters(tid)["media_filename"]
            mutations = [
                lambda s: s["tables"]["File"][-1].update(mrl="file:///storage/emulated/0/ResumeBench/2025/" + name),
                lambda s: s["tables"]["Media"][0].update(title=name),
                lambda s: s["session"].update(state=3, reported_speed=1.5),
                lambda s: s["files"]["files"][name].update(sha256="1" * 64),
                lambda s: s["tables"]["Playlist"][0].update(name="changed protected list"),
            ]
            for mutate in mutations:
                sample = instance_snapshot(tid)
                mutate(sample)
                with self.subTest(task_id=tid, mutation=mutate):
                    self.assertEqual(score(tid, current=sample), "false")

    def test_reader_collects_and_validates_two_sessions_for_each_instance(self):
        for tid in (2050, 2051):
            sample = instance_snapshot(tid)
            fingerprint = {"db": {**sample["database_copy"]["db"], "stat": (1,)}, "wal": None}
            with patch.object(vlc, "VlcReader") as reader, patch.object(vlc, "_read_database", return_value=sample["tables"]):
                reader.return_value.database_fingerprint.return_value = fingerprint
                reader.return_value.inventory.return_value = sample["files"]
                reader.return_value.session.return_value = sample["session"]
                result = vlc.read_vlc_snapshot("adb", "serial", tid)
                self.assertEqual(reader.return_value.session.call_count, 2)
            self.assertEqual(result["status"], "ok")
            self.assertEqual(result["task_id"], tid)
            self.assertEqual(result["files"]["root"], f"/sdcard/ResumeBench/{tid}")


class PlaybackInstancePreparationTests(unittest.TestCase):
    def test_both_media_names_have_declared_generated_bytes(self):
        for tid in (2050, 2051):
            assets = fixture.media_assets(tid)
            expected = {name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} for name, data in assets.items()}
            self.assertEqual(expected, vlc.FILE_SPECS[tid])

    def test_manifest_binds_actual_instance_serial_and_snapshot(self):
        with tempfile.TemporaryDirectory() as directory:
            for tid in (2050, 2051):
                worker = VlcPreparer(SimpleNamespace(serial="serial"), tid, directory, {})
                manifest = {"version": 1, "owner": "resumebench-vlc-playback", "package": vlc.PACKAGE,
                            "task_id": tid, "serial": "serial", "stage": "applied", "media_manifest": "media.json",
                            "baseline_snapshot": instance_snapshot(tid),
                            "parameters_sha256": semantic_digest(playback_parameters(tid))}
                worker.validate_playback_manifest(manifest)
                for changed in ({**manifest, "task_id": 2025}, {**manifest, "serial": "other"},
                                {**manifest, "baseline_snapshot": lesson_snapshot()},
                                {**manifest, "parameters_sha256": "f" * 64}):
                    with self.assertRaises((PreparationError, vlc.VlcEvidenceError)):
                        worker.validate_playback_manifest(changed)

    def test_unsupported_id_never_inherits_playback(self):
        with tempfile.TemporaryDirectory() as directory:
            for tid in (True, 9099, "2050"):
                with self.assertRaises(PreparationError):
                    VlcPreparer(SimpleNamespace(serial="serial"), tid, directory, {})
                with self.assertRaises((ValueError, vlc.VlcEvidenceError)):
                    playback_parameters(tid)

    def test_preparation_identity_guards_use_declared_track_name(self):
        for tid in (2050, 2051):
            rules = ui_rules(tid)
            expected = vlc.player_description(tid)
            self.assertEqual(rules["full_lesson"]["conditions"][0]["equals"]["content-desc"], expected)
            self.assertIn(playback_parameters(tid)["media_filename"], repr(rules["tracks"]))


class PlaybackInstanceConfigurationTests(unittest.TestCase):
    def base(self):
        result = {}
        for name in ("tasks", "scenarios", "flows", "locators", "checks", "recipes"):
            path = PROJECT_ROOT / "resumebench/configs" / (name + (".json" if name == "tasks" else ".yaml"))
            result[name] = yaml.safe_load(path.read_text())
        return result

    def test_builder_binds_six_sections_and_does_not_mutate_source(self):
        base = self.base()
        original = deepcopy(base)
        result = build(base, [get_instance(2050), get_instance(2051)])
        self.assertEqual(base, original)
        for tid in (2050, 2051):
            p = playback_parameters(tid)
            goal = result["checks"][f"vlc_{tid}_goal"]
            self.assertEqual(goal["task_id"], tid)
            self.assertEqual(result["locators"][f"vlc_{tid}_speed_target"]["value"], vlc.PACKAGE + ":id/" + p["speed_button"])
            task = next(t for t in result["tasks"] if t["id"] == tid)
            self.assertIn(p["root"], task["description"])
            self.assertIn(p["target_speed"], repr(result["checks"][f"vlc_{tid}_handoff"]))
            self.assertEqual(result["scenarios"]["entries"][f"vlc_{tid}_entry"]["task_id"], tid)
            self.assertTrue(any(r["task_id"] == tid for r in result["recipes"]))
        self.assertNotIn("vlc_2025", repr(result))

    def test_invalid_parameters_and_duplicate_identity_rejected(self):
        record = get_instance(2050)
        for update in ({"root": "/sdcard/ResumeBench/2025"}, {"media_filename": "../lesson.wav"},
                       {"target_speed": "3.00x"}, {"speed_button": "button_speed_125"},
                       {"media_sha256": "f" * 64}, {"duration_seconds": True}):
            changed = deepcopy(record)
            changed["parameters"].update(update)
            with self.subTest(update=update), self.assertRaises(ValueError):
                validate_record(changed)
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            build(self.base(), [record, record])

    def test_reference_uses_public_track_speed_controls_within_shared_budget(self):
        for tid in (2050, 2051):
            p = playback_parameters(tid)
            for mode, decisions in (("no_takeover", 5), ("takeover", 2)):
                reference = json.loads((PROJECT_ROOT / "scripts/vlc/reference" / f"{tid}-{mode}.json").read_text())
                self.assertEqual(reference["task_id"], tid)
                self.assertEqual(reference["mode"], mode)
                self.assertEqual(len(reference["steps"]), decisions)
                self.assertEqual(reference["steps"][-1]["action"]["action"], "done")
                self.assertIn(p["media_filename"], repr(reference))
                self.assertIn(p["target_speed"], repr(reference))
                self.assertNotIn("vlc_snapshot", repr(reference))
                if mode == "no_takeover":
                    self.assertEqual(reference["steps"][2]["selector"]["equals"]["resource-id"],
                                     vlc.PACKAGE + ":id/" + p["speed_button"])


if __name__ == "__main__":
    unittest.main()
