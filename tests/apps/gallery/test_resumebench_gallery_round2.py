"""Gallery favorites and exact rename evidence, with no device/model access."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import gallery_evidence as ge
from scripts.gallery import files as fixture
from scripts.gallery.fixtures import assets, allowed_assets, file_rule, PATHS, DIRECTORIES, RENAMED_PATH
from tests.apps.gallery.test_resumebench_gallery_fixture import MemoryDevice
from tests.apps.gallery.test_resumebench_gallery_evidence import evidence as legacy_evidence


def evidence(task_id, *, goal=False, checkpoint=False):
    rule = file_rule(task_id, goal=goal, checkpoint=checkpoint)
    allowed = allowed_assets(task_id)
    rows, favorites, files = [], [], {}
    for index, (path, spec) in enumerate(rule["media"].items(), 1):
        files[path] = ge.image_metadata(allowed[path])
        rows.append({"id": index, "path": path, "state": "live", "deleted_ts": 0,
                     "favorite": 0, "type": 1, "size": files[path]["bytes"]})
        if spec["favorite"]:
            favorites.append({"id": index, "path": path})
    return {"status": "ok", "source": ge.SOURCE, "package": ge.PACKAGE, "root": rule["root"],
            "scope": ge.SCOPE, "consistency": ge.CONSISTENCY,
            "live": {"directories": DIRECTORIES[task_id], "files": files},
            "trash_storage": {"directories": [], "files": {}}, "media": rows, "favorites": favorites}


class GalleryRound2EvidenceTests(unittest.TestCase):
    def score(self, task_id, final, initial=None):
        return ge.evaluate_gallery(file_rule(task_id, goal=True),
            {"gallery": final, "initial_gallery": initial or evidence(task_id)})["status"]

    def test_favorites_baseline_checkpoint_goal_and_stale_media_cache(self):
        baseline = evidence(2022)
        checkpoint = evidence(2022, checkpoint=True)
        goal = evidence(2022, goal=True)
        for kwargs, state in (({}, baseline), ({"checkpoint": True}, checkpoint), ({"goal": True}, goal)):
            self.assertEqual(ge.evaluate_gallery(file_rule(2022, **kwargs),
                {"gallery": state, "initial_gallery": baseline})["status"], "true")
        self.assertEqual(self.score(2022, baseline), "false")
        self.assertEqual(self.score(2022, checkpoint), "false")
        # Source writes favorites first and does not update the DB media flag.
        for row in goal["media"]:
            row["favorite"] = 1
        self.assertEqual(self.score(2022, goal), "true")
        goal["favorites"] = []
        self.assertEqual(self.score(2022, goal), "false")

    def test_unwanted_or_duplicate_favorite_and_protected_image_edits_fail(self):
        for path in (PATHS[2022]["keep"], "RB2022Favorites/foreign.png", PATHS[2022]["target_a"]):
            final = evidence(2022, goal=True)
            final["favorites"].append({"id": 20, "path": path})
            self.assertEqual(self.score(2022, final), "false")
        final = evidence(2022, goal=True)
        final["live"]["files"][PATHS[2022]["keep"]] = ge.image_metadata(assets(2022)[PATHS[2022]["target_a"]])
        self.assertEqual(self.score(2022, final), "false")

    def test_explicit_favorite_needs_authoritative_evidence_and_strict_integers(self):
        final = evidence(2022, goal=True); del final["favorites"]
        with self.assertRaisesRegex(ge.GalleryEvidenceError, "authoritative"):
            self.score(2022, final)
        for value in (True, False, 0.0, "1", 2, -1, None):
            rule = file_rule(2022)
            rule["media"][PATHS[2022]["target_a"]]["favorite"] = value
            with self.subTest(value=value), self.assertRaises(ge.GalleryEvidenceError):
                ge.validate_gallery_rule(rule)

    def test_legacy_rules_keep_old_snapshot_and_default_flag_contract(self):
        for task_id in (2018, 2019):
            initial, final = legacy_evidence(task_id), legacy_evidence(task_id, goal=True)
            self.assertNotIn("favorite", next(iter(file_rule(task_id)["media"].values())))
            self.assertEqual(self.score(task_id, final, initial), "true")
            final["media"][0]["favorite"] = 1
            self.assertEqual(self.score(task_id, final, initial), "false")

    def test_exact_rename_preserves_initial_source_bytes_without_requiring_row_id(self):
        final = evidence(2023, goal=True)
        for row in final["media"]:
            row["id"] += 50  # Media cache identities are not persistent image identities.
        self.assertEqual(self.score(2023, final), "true")

    def test_rename_physical_copy_unknown_old_cache_or_extra_copy_cannot_pass(self):
        for area in ("file_and_db", "file_only", "db_only", "extra_copy"):
            final = evidence(2023, goal=True)
            old = PATHS[2023]["travel"] if area != "extra_copy" else "RB2023Rename/trip-copy.png"
            if area != "db_only":
                final["live"]["files"][old] = deepcopy(final["live"]["files"][RENAMED_PATH])
            if area != "file_only":
                final["media"].append({**final["media"][0], "id": 50, "path": old})
                if area == "db_only":
                    final["media"][-1]["size"] += 1  # Unknown cache is not the original row.
            self.assertEqual(self.score(2023, final), "false")

    def test_wrong_rename_image_and_changed_protected_contents_fail(self):
        for path in (RENAMED_PATH, PATHS[2023]["keep"]):
            final = evidence(2023, goal=True)
            other = PATHS[2023]["keep"] if path == RENAMED_PATH else RENAMED_PATH
            final["live"]["files"][path] = deepcopy(final["live"]["files"][other])
            self.assertEqual(self.score(2023, final), "false")
        initial = evidence(2023)
        initial["live"]["files"][PATHS[2023]["travel"]] = deepcopy(initial["live"]["files"][PATHS[2023]["keep"]])
        self.assertEqual(self.score(2023, evidence(2023, goal=True), initial), "false")

    def test_rename_requires_unambiguous_initial_source_and_new_destination(self):
        initial = evidence(2023)
        for variation in ("missing_source", "duplicate_source", "preexisting_destination"):
            changed = deepcopy(initial)
            if variation == "missing_source":
                changed["media"] = [r for r in changed["media"] if r["path"] != PATHS[2023]["travel"]]
            else:
                source = deepcopy(changed["media"][0]); source["id"] = 50
                if variation == "preexisting_destination": source["path"] = RENAMED_PATH
                changed["media"].append(source)
            with self.subTest(variation=variation), self.assertRaises(ge.GalleryEvidenceError):
                self.score(2023, evidence(2023, goal=True), changed)

    def test_invalid_cross_path_map_rejected(self):
        bad = [{RENAMED_PATH: RENAMED_PATH}, {"outside.png": PATHS[2023]["travel"]},
               {RENAMED_PATH: "../outside.png"}, {RENAMED_PATH: PATHS[2023]["keep"]},
               {RENAMED_PATH: ["invalid"]},
               {RENAMED_PATH: PATHS[2023]["travel"], PATHS[2023]["keep"]: PATHS[2023]["travel"]}]
        for mapping in bad:
            rule = file_rule(2023, goal=True); rule["preserve_media_from"] = mapping
            with self.subTest(mapping=mapping), self.assertRaises(ValueError): ge.validate_gallery_rule(rule)

    def test_favorite_reader_is_fixed_scoped_readonly_and_rejects_aliases(self):
        reader = ge.GalleryReader("adb", "emulator-5554", "/sdcard/ResumeBench/2022")
        path = reader.canonical + "/" + PATHS[2022]["target_a"]
        def encoded(path):
            return ("1|" + path.rsplit("/", 1)[1].encode().hex() + "|" + path.encode().hex() + "|"
                    + path.rsplit("/", 1)[0].encode().hex() + "\n").encode()
        with patch.object(reader, "_run", return_value=encoded(path)) as run:
            self.assertEqual(reader.favorites(), [{"id": 1, "path": PATHS[2022]["target_a"]}])
        arguments = run.call_args.args[0]
        self.assertEqual(arguments[:5], ["sqlite3", "-readonly", "-separator", "|", ge.DATABASE])
        self.assertIn("FROM favorites WHERE", arguments[-1])
        self.assertNotIn("DELETE", arguments[-1])
        for bad in (path.replace("/storage/emulated/0", "/sdcard"), path.replace("2022", "2023")):
            with patch.object(reader, "_run", return_value=encoded(bad)), self.assertRaises(ValueError): reader.favorites()

    def stale_rename(self):
        initial, final = evidence(2023), evidence(2023, goal=True)
        initial["media"][0].update(id=257, size=0)
        initial["media"][1].update(id=258, size=0)
        final["media"][0]["id"] = 262
        final["media"][1].update(id=260, size=0)
        final["media"].insert(0, {**initial["media"][0], "id": 259})
        return initial, final

    def test_missing_original_with_exact_stale_cache_and_verified_target_is_accepted(self):
        initial, final = self.stale_rename()
        result = ge.evaluate_gallery(file_rule(2023, goal=True), {"gallery": final, "initial_gallery": initial})
        self.assertEqual(result["status"], "true")
        self.assertEqual(result["ignored_stale_rename_cache"], [{"source_path": PATHS[2023]["travel"],
            "destination_path": RENAMED_PATH, "cache_id": 259, "initial_cache_id": 257}])
        self.assertEqual(len(final["media"]), 3)  # Preserve raw evidence for audit.

    def test_stale_rename_exception_rejects_physical_original_trash_or_favorite(self):
        for variation in ("live", "trash_storage", "favorite"):
            initial, final = self.stale_rename()
            path = PATHS[2023]["travel"]
            if variation == "favorite": final["favorites"].append({"id": 1, "path": path})
            else:
                section = "live" if variation == "live" else "trash_storage"
                final[section]["directories"] = DIRECTORIES[2023]
                final[section]["files"][path] = deepcopy(initial["live"]["files"][path])
            with self.subTest(variation=variation):
                self.assertEqual(self.score(2023, final, initial), "false")

    def test_stale_rename_exception_rejects_duplicate_or_changed_cache(self):
        for variation in ("duplicate_source", "duplicate_target", "size", "favorite", "type", "trash", "unknown_path"):
            initial, final = self.stale_rename()
            row = final["media"][0]
            if variation in ("duplicate_source", "duplicate_target"):
                duplicate = row if variation == "duplicate_source" else final["media"][1]
                final["media"].append({**duplicate, "id": 999})
            elif variation == "trash": row.update(state="trash", deleted_ts=100)
            elif variation == "unknown_path": row["path"] = "RB2023Rename/unknown.png"
            else: row[variation] += 1
            with self.subTest(variation=variation):
                self.assertEqual(self.score(2023, final, initial), "false")

    def test_stale_rename_exception_requires_actual_target_content_and_binding(self):
        for variation in ("wrong_bytes", "missing_target", "missing_map"):
            initial, final = self.stale_rename()
            rule = file_rule(2023, goal=True)
            if variation == "wrong_bytes":
                final["live"]["files"][RENAMED_PATH] = deepcopy(final["live"]["files"][PATHS[2023]["keep"]])
            elif variation == "missing_target": final["live"]["files"].pop(RENAMED_PATH)
            else: del rule["preserve_media_from"]
            with self.subTest(variation=variation):
                result = ge.evaluate_gallery(rule, {"gallery": final, "initial_gallery": initial})
                self.assertEqual(result["status"], "false")
                self.assertNotIn("ignored_stale_rename_cache", result)


class Round2MemoryDevice(MemoryDevice):
    def __init__(self):
        super().__init__()
        self.favorite_rows = []

    def reader(self, *args, **kwargs):
        reader = super().reader(*args, **kwargs)
        run = reader._run
        reader.favorites = lambda: deepcopy(self.favorite_rows)
        def wrapped(arguments, **options):
            result = run(arguments, **options)
            if arguments[0] == "sqlite3": self.favorite_rows = []
            return result
        reader._run = wrapped
        return reader


class GalleryRound2FixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.device = Round2MemoryDevice()
        reader = patch.object(fixture, "GalleryReader", side_effect=self.device.reader)
        writer = patch.object(fixture.subprocess, "run", side_effect=self.device.write)
        reader.start(); self.writer = writer.start()
        self.addCleanup(reader.stop); self.addCleanup(writer.stop)

    def prepare(self, task_id=2023, directory="seed", **kwargs):
        self.device.manifest = kwargs.get("manifest_path") or self.root / directory / "gallery_fixture_manifest.json"
        return fixture.prepare_gallery_files("adb", "emulator-5554", task_id, self.root / directory, **kwargs)

    def test_manifest_lists_rename_outcome_then_resets_exact_owned_paths(self):
        result = self.prepare()
        manifest = Path(result["manifest_path"])
        identity = json.loads(manifest.read_text())
        self.assertEqual(identity["version"], 2)
        self.assertEqual(set(identity["allowed_files_sha256"]), set(allowed_assets(2023)))
        base = "/storage/emulated/0/ResumeBench/2023/"
        self.device.files[base + RENAMED_PATH] = self.device.files.pop(base + PATHS[2023]["travel"])
        sibling = "/storage/emulated/0/ResumeBench/2022/unowned.png"
        self.device.files[sibling] = b"unrelated"
        self.prepare(directory="reset", reset=True, manifest_path=manifest)
        self.assertNotIn(base + RENAMED_PATH, self.device.files)
        self.assertEqual(self.device.files[base + PATHS[2023]["travel"]], assets(2023)[PATHS[2023]["travel"]])
        self.assertEqual(self.device.files[sibling], b"unrelated")
        deletes = [args[-1] for args in self.device.calls if args[0] == "sqlite3"]
        self.assertIn("full_path IN (", deletes[-1])
        self.assertNotIn("substr(", deletes[-1])

    def test_foreign_contents_at_allowed_original_or_renamed_path_stop_before_mutation(self):
        for path in (PATHS[2023]["travel"], RENAMED_PATH):
            with self.subTest(path=path):
                self.device = Round2MemoryDevice()
                # Existing mocks resolve self.device explicitly for this subcase.
                fixture.GalleryReader.side_effect = self.device.reader
                self.writer.side_effect = self.device.write
                directory = path.rsplit("/", 1)[1]
                result = self.prepare(directory=directory)
                self.device.files["/storage/emulated/0/ResumeBench/2023/" + path] = b"external unrelated bytes"
                start, writes = len(self.device.calls), self.writer.call_count
                with self.assertRaisesRegex(fixture.GalleryFixtureError, "Unrecognized"):
                    self.prepare(directory=directory + "-refused", reset=True, manifest_path=Path(result["manifest_path"]))
                self.assertFalse(any(c[0] in {"sqlite3", "rm", "rmdir", "mkdir"} for c in self.device.calls[start:]))
                self.assertEqual(writes, self.writer.call_count)

    def test_missing_or_altered_allowed_catalog_cannot_authorize_rename_cleanup(self):
        result = self.prepare(); manifest = Path(result["manifest_path"])
        original = json.loads(manifest.read_text())
        for variation in ("absent", "digest"):
            bad = deepcopy(original)
            if variation == "absent": del bad["allowed_files_sha256"]
            else: bad["allowed_files_sha256"][RENAMED_PATH] = hashlib.sha256(b"foreign").hexdigest()
            manifest.write_text(json.dumps(bad))
            count = len(self.device.calls)
            with self.assertRaisesRegex(fixture.GalleryFixtureError, "manifest"):
                self.prepare(directory="refused-" + variation, cleanup=True, manifest_path=manifest)
            self.assertEqual(count, len(self.device.calls))

    def test_existing_favorites_require_explicit_reset_and_unknown_records_are_not_deleted(self):
        result = self.prepare(2022); manifest = Path(result["manifest_path"])
        self.device.favorite_rows = [{"id": 1, "path": PATHS[2022]["target_a"]}]
        with self.assertRaisesRegex(fixture.GalleryFixtureError, "authorize reset"):
            self.prepare(2022, directory="reuse", manifest_path=manifest)
        self.prepare(2022, directory="reset", reset=True, manifest_path=manifest)
        self.assertEqual(self.device.favorite_rows, [])
        self.device.favorite_rows = [{"id": 2, "path": "RB2022Favorites/foreign.png"}]
        start = len(self.device.calls)
        with self.assertRaisesRegex(fixture.GalleryFixtureError, "Foreign Gallery"):
            self.prepare(2022, directory="foreign", reset=True, manifest_path=manifest)
        self.assertFalse(any(c[0] == "sqlite3" for c in self.device.calls[start:]))


if __name__ == "__main__":
    unittest.main()
