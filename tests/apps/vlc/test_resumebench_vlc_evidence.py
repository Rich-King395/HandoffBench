"""Offline safety and semantic tests for VLC's pinned playlist evidence."""
from copy import deepcopy
import hashlib
from pathlib import Path
import shutil
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import vlc_evidence as vlc


def rule(kind="goal", task_id=2024):
    return {"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": task_id, "kind": kind}


def initial_snapshot():
    tables = {name: [] for name in vlc.COLUMNS}
    tables["Device"] = [{"id_device": 1, "uuid": "main-storage", "scheme": "file://",
                         "is_removable": 0, "is_present": 1, "is_network": 0}]
    tables["Folder"] = [{"id_folder": 1, "path": "file:///storage/emulated/0/ResumeBench/2024/",
                         "device_id": 1, "is_banned": 0, "is_removable": 0}]
    for identity, name in enumerate(vlc.FILE_SPECS[2024], 1):
        tables["Media"].append({"id_media": identity, "type": 2, "duration": 120000, "title": name,
                                "filename": name, "is_present": 1, "device_id": 1, "folder_id": 1})
        tables["File"].append({"id_file": identity, "media_id": identity, "playlist_id": None,
                               "mrl": tables["Folder"][0]["path"] + name, "type": 1,
                               "size": vlc.FILE_SPECS[2024][name]["bytes"], "folder_id": 1,
                               "is_removable": 0, "is_external": 0, "is_network": 0})
    tables["Playlist"] = [{"id_playlist": 1, "name": vlc.KEEP_PLAYLIST, "creation_date": 123, "is_favorite": 0}]
    tables["PlaylistMediaRelation"] = [{"playlist_id": 1, "position": 1, "media_id": 3}]
    return {"status": "ok", "source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": 2024,
            "scope": vlc.SCOPE, "consistency": vlc.CONSISTENCY, "schema_version": vlc.SCHEMA_VERSION,
            "model_calls": 0, "tables": tables,
            "files": {"root": "/sdcard/ResumeBench/2024", "directories": ["."], "files": deepcopy(vlc.FILE_SPECS[2024])},
            "database_copy": {"db": {"bytes": 1234, "sha256": "0" * 64}, "wal": None, "attempts": 1}}


def goal_snapshot(initial=None, target_id=10):
    snapshot = deepcopy(initial or initial_snapshot())
    snapshot["tables"]["Playlist"].append({"id_playlist": target_id, "name": vlc.TARGET_PLAYLIST,
                                           "creation_date": 456, "is_favorite": 0})
    snapshot["tables"]["PlaylistMediaRelation"] += [
        {"playlist_id": target_id, "position": 1, "media_id": 1},
        {"playlist_id": target_id, "position": 2, "media_id": 2},
    ]
    return snapshot


def database(path, tables=None, *, version=38, wal=False):
    db = sqlite3.connect(path)
    if wal:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA wal_autocheckpoint=0")
    db.execute("CREATE TABLE Settings(db_model_version INTEGER)")
    db.execute("INSERT INTO Settings VALUES (?)", (version,))
    for table, columns in vlc.COLUMNS.items():
        db.execute('CREATE TABLE "' + table + '" (' + ",".join('"' + col + '" ' +
                   ("TEXT" if col in vlc.TEXT_COLUMNS else "INTEGER") for col in columns) + ")")
    db.execute("CREATE TABLE Credentials(secret TEXT)")
    db.execute("INSERT INTO Credentials VALUES ('secret-must-not-escape')")
    db.commit()
    if wal:
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    for table, rows in (tables or initial_snapshot()["tables"]).items():
        columns = vlc.COLUMNS[table]
        db.executemany('INSERT INTO "' + table + '" VALUES (' + ",".join("?" for _ in columns) + ")",
                       [tuple(row[col] for col in columns) for row in rows])
    db.commit()
    return db


class VlcRuleAndSnapshotTests(unittest.TestCase):
    def test_valid_rule_contract_and_invalid_extensions(self):
        for task_id, kind in ((2024, "initial"), (2024, "goal"), (2024, "checkpoint"), (2025, "initial"), (2025, "goal")):
            vlc.validate_vlc_rule(rule(kind, task_id))
        for value in (rule("checkpoint", 2025), rule(task_id=True), rule(task_id=2001),
                      {**rule(), "sql": "SELECT secret FROM Credentials"}, {**rule(), "package": "other"},
                      {**rule(), "ui_check": " "}, {**rule(), "kind": "not-a-kind"}, {**rule(), "kind": []}):
            with self.subTest(value=value), self.assertRaises(vlc.VlcEvidenceError):
                vlc.validate_vlc_rule(value)

    def test_invalid_scope_types_columns_hashes_and_orphans_rejected(self):
        mutations = [
            lambda s: s.update(task_id=True), lambda s: s.update(schema_version=0),
            lambda s: s.update(consistency="best_effort"), lambda s: s.update(model_calls=True),
            lambda s: s["files"].update(root="/sdcard"),
            lambda s: s["files"]["files"]["keep.wav"].update(sha256="bad"),
            lambda s: s["tables"]["Media"][0].update(is_present=True),
            lambda s: s["tables"]["File"][0].update(media_id=99),
            lambda s: s["tables"]["Playlist"][0].update(unexpected="field"),
            lambda s: s["tables"]["Playlist"].append(deepcopy(s["tables"]["Playlist"][0])),
            lambda s: s["database_copy"].update(attempts=4),
        ]
        for mutation in mutations:
            changed = initial_snapshot(); mutation(changed)
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                vlc.validate_vlc_snapshot(changed, 2024)

    def test_2025_never_uses_cached_speed_as_runtime_evidence(self):
        with self.assertRaises(vlc.VlcEvidenceError):
            vlc.evaluate_vlc(rule(task_id=2025), {"vlc_snapshot": {"speed": 1.25, "paused": True}})


class VlcPlaylistScorerTests(unittest.TestCase):
    def setUp(self):
        self.initial, self.after = initial_snapshot(), goal_snapshot()

    def score(self, after=None, initial=None, kind="goal"):
        return vlc.evaluate_vlc(rule(kind), {"vlc_snapshot": after or self.after,
                                           "initial_vlc_snapshot": initial or self.initial})["status"]

    def test_initial_checkpoint_and_goal(self):
        self.assertEqual(self.score(self.initial, kind="initial"), "true")
        self.assertEqual(self.score(self.initial, kind="checkpoint"), "false")
        self.assertEqual(self.score(kind="checkpoint"), "true")
        self.assertEqual(self.score(), "true")
        self.assertEqual(self.score(kind="initial"), "false")

    def test_goal_can_recreate_target_under_a_new_id(self):
        self.assertEqual(self.score(goal_snapshot(target_id=900)), "true")

    def test_goal_requires_valid_initial_evidence(self):
        with self.assertRaises(vlc.VlcEvidenceError):
            vlc.evaluate_vlc(rule(), {"vlc_snapshot": self.after})
        with self.assertRaisesRegex(vlc.VlcEvidenceError, "initial_contract"):
            self.score(initial=self.after)

    def test_member_order_unspecified_but_duplicate_missing_extra_tracks_fail(self):
        changed = deepcopy(self.after)
        changed["tables"]["PlaylistMediaRelation"][1]["media_id"] = 2
        changed["tables"]["PlaylistMediaRelation"][2]["media_id"] = 1
        self.assertEqual(self.score(changed), "true")
        for ids in ([1], [1, 1], [1, 2, 2], [1, 2, 3], [2, 3]):
            changed = deepcopy(self.after)
            changed["tables"]["PlaylistMediaRelation"] = changed["tables"]["PlaylistMediaRelation"][:1] + [
                {"playlist_id": 10, "position": i, "media_id": identity} for i, identity in enumerate(ids, 1)]
            with self.subTest(ids=ids):
                self.assertEqual(self.score(changed), "false")

    def test_target_name_is_unique_and_members_have_distinct_positions(self):
        changed = deepcopy(self.after)
        changed["tables"]["Playlist"].append({**changed["tables"]["Playlist"][1], "id_playlist": 11})
        self.assertEqual(self.score(changed), "false")
        changed = deepcopy(self.after)
        changed["tables"]["PlaylistMediaRelation"][2]["position"] = 1
        self.assertEqual(self.score(changed), "false")

    def test_keep_identity_name_favorite_membership_and_bound_file_are_protected(self):
        mutations = [
            lambda s: s["tables"]["Playlist"][0].update(name="renamed"),
            lambda s: s["tables"]["Playlist"][0].update(is_favorite=1),
            lambda s: s["tables"]["Playlist"][0].update(creation_date=124),
            lambda s: s["tables"]["PlaylistMediaRelation"][0].update(media_id=1),
            lambda s: s["tables"]["File"][2].update(id_file=4),
            lambda s: s["tables"]["Media"][2].update(title="modified protected title"),
        ]
        for mutation in mutations:
            changed = deepcopy(self.after); mutation(changed)
            with self.subTest(mutation=mutation):
                self.assertEqual(self.score(changed), "false")
        changed = deepcopy(self.after)
        changed["tables"]["Playlist"][0]["id_playlist"] = 2
        changed["tables"]["PlaylistMediaRelation"][0]["playlist_id"] = 2
        self.assertEqual(self.score(changed), "false")

    def test_all_initial_non_target_playlists_are_protected_including_empty_ones(self):
        initial = deepcopy(self.initial)
        initial["tables"]["Playlist"].append({"id_playlist": 2, "name": "existing unrelated", "creation_date": 99, "is_favorite": 0})
        after = goal_snapshot(initial)
        self.assertEqual(self.score(after, initial), "true")
        after["tables"]["Playlist"].pop(1)
        self.assertEqual(self.score(after, initial), "false")
        after = goal_snapshot(initial)
        after["tables"]["PlaylistMediaRelation"].insert(1, {"playlist_id": 2, "position": 1, "media_id": 1})
        self.assertEqual(self.score(after, initial), "false")

    def test_checkpoint_checks_keep_but_goal_alone_compares_initial_fields(self):
        changed = deepcopy(self.after)
        changed["tables"]["Playlist"][0]["name"] = "renamed"
        self.assertEqual(self.score(changed, kind="checkpoint"), "false")
        self.assertEqual(self.score(changed), "false")
        changed = deepcopy(self.after)
        changed["tables"]["Playlist"][0]["creation_date"] += 1
        self.assertEqual(self.score(changed, kind="checkpoint"), "true")
        self.assertEqual(self.score(changed), "false")

    def test_exact_controlled_files_contents_names_and_directories(self):
        mutations = [
            lambda s: s["files"]["files"]["track_a.wav"].update(sha256="1" * 64),
            lambda s: s["files"]["files"].pop("keep.wav"),
            lambda s: s["files"]["files"].update(extra=s["files"]["files"]["keep.wav"]),
            lambda s: s["files"]["directories"].append("unexpected"),
        ]
        for mutation in mutations:
            changed = deepcopy(self.after); mutation(changed)
            with self.subTest(mutation=mutation):
                self.assertEqual(self.score(changed), "false")
                self.assertEqual(self.score(changed, kind="checkpoint"), "false")

    def test_title_matching_cannot_substitute_wrong_path_or_offline_network_media(self):
        mutations = [
            lambda s: s["tables"]["File"][0].update(mrl="file:///storage/emulated/0/ResumeBench/2024/spoof.wav"),
            lambda s: s["tables"]["File"][0].update(is_network=1),
            lambda s: s["tables"]["File"][0].update(size=123),
            lambda s: s["tables"]["Media"][0].update(type=1),
            lambda s: s["tables"]["Media"][0].update(is_present=0),
            lambda s: s["tables"]["Device"][0].update(uuid="different-storage"),
        ]
        for mutation in mutations:
            changed = deepcopy(self.after); mutation(changed)
            with self.subTest(mutation=mutation):
                self.assertEqual(self.score(changed), "false")


class VlcHostDatabaseTests(unittest.TestCase):
    def test_fixed_projection_excludes_credentials_and_redacts_network_urls(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vlc_media.db"
            db = database(path)
            db.execute("UPDATE File SET mrl='https://user:secret@example.invalid/audio' WHERE id_file=1")
            db.commit(); db.close()
            before = path.read_bytes()
            tables = vlc._read_database(path, deadline=time.monotonic() + 5)
            self.assertEqual(tables["File"][0]["mrl"], None)
            self.assertNotIn("secret", repr(tables))
            self.assertEqual(path.read_bytes(), before)

    def test_version_marker_required_and_exact(self):
        for version in (0, 37, 39):
            with self.subTest(version=version), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "vlc_media.db"
                database(path, version=version).close()
                with self.assertRaisesRegex(vlc.VlcReadError, "unsupported_vlc_database_version"):
                    vlc._read_database(path, deadline=time.monotonic() + 5)

    def test_copied_wal_is_applied_and_source_is_untouched(self):
        with tempfile.TemporaryDirectory() as source, tempfile.TemporaryDirectory() as target:
            path = Path(source) / "vlc_media.db"
            db = database(path, goal_snapshot()["tables"], wal=True)
            try:
                paths = [path, Path(str(path) + "-wal")]
                contents = [p.read_bytes() for p in paths]
                for p in paths:
                    shutil.copyfile(p, Path(target) / p.name)
                tables = vlc._read_database(Path(target) / path.name, deadline=time.monotonic() + 5)
                self.assertEqual(tables, goal_snapshot()["tables"])
                self.assertEqual([p.read_bytes() for p in paths], contents)
            finally:
                db.close()

    def test_wrong_schema_malformed_sqlite_and_expired_deadline_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vlc_media.db"
            path.write_bytes(b"not sqlite")
            with self.assertRaises(vlc.VlcReadError):
                vlc._read_database(path, deadline=time.monotonic() + 5)
            path.unlink()
            db = database(path)
            db.execute("ALTER TABLE Playlist RENAME COLUMN name TO unexpected")
            db.commit(); db.close()
            with self.assertRaises(vlc.VlcReadError):
                vlc._read_database(path, deadline=time.monotonic() + 5)
            with self.assertRaisesRegex(vlc.VlcReadError, "deadline"):
                vlc._read_database(path, deadline=time.monotonic() - 1)

    def test_view_cannot_replace_business_table_and_read_a_secret_table(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "vlc_media.db"
            db = database(path)
            db.execute("DROP TABLE Playlist")
            db.execute("CREATE VIEW Playlist AS SELECT 1 AS id_playlist, secret AS name, 1 AS creation_date, 0 AS is_favorite FROM Credentials")
            db.commit(); db.close()
            with self.assertRaisesRegex(vlc.VlcReadError, "readonly_sql"):
                vlc._read_database(path, deadline=time.monotonic() + 5)


class VlcStableReaderTests(unittest.TestCase):
    def setUp(self):
        self.fingerprint = {"db": {"bytes": 4, "sha256": hashlib.sha256(b"data").hexdigest(), "stat": (1,)}, "wal": None}
        self.inventory = {**initial_snapshot()["files"], "metadata": {}, "parent_metadata": ()}

    def read_mocked(self, fingerprints, inventories=None):
        with patch.object(vlc, "VlcReader") as reader, patch.object(vlc, "_read_database", return_value=initial_snapshot()["tables"]):
            reader.return_value.database_fingerprint.side_effect = fingerprints
            reader.return_value.inventory.side_effect = inventories or [self.inventory] * 6
            result = vlc.read_vlc_snapshot("adb", "emulator-5554", 2024)
            return result, reader.return_value

    def test_matching_copy_returns_provenance_and_no_media_bytes(self):
        result, reader = self.read_mocked([self.fingerprint, self.fingerprint])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["database_copy"]["attempts"], 1)
        self.assertEqual(result["database_copy"]["db"]["sha256"], self.fingerprint["db"]["sha256"])
        self.assertNotIn("metadata", result["files"])
        self.assertEqual(reader.copy_database.call_count, 1)

    def test_changed_hash_or_file_inventory_retries_then_succeeds(self):
        changed = deepcopy(self.fingerprint); changed["db"]["sha256"] = "1" * 64
        result, reader = self.read_mocked([self.fingerprint, changed, self.fingerprint, self.fingerprint])
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["database_copy"]["attempts"], 2)
        changed_files = deepcopy(self.inventory); changed_files["files"]["keep.wav"]["sha256"] = "1" * 64
        result, reader = self.read_mocked([self.fingerprint] * 4, [self.inventory, changed_files, self.inventory, self.inventory])
        self.assertEqual(result["database_copy"]["attempts"], 2)

    def test_continuous_changes_exhaust_exactly_three_attempts(self):
        changed = deepcopy(self.fingerprint); changed["db"]["sha256"] = "1" * 64
        result, reader = self.read_mocked([self.fingerprint, changed] * 3)
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["reason"], "vlc_evidence_changed_during_read")
        self.assertEqual(reader.copy_database.call_count, 3)

    def test_invalid_deadlines_and_device_serials_do_not_call_adb(self):
        with patch.object(vlc.VlcReader, "_run", side_effect=AssertionError("must not invoke adb")):
            for deadline in (True, float("nan"), float("inf"), time.monotonic() - 1):
                self.assertEqual(vlc.read_vlc_snapshot("adb", "emulator-5554", 2024, deadline=deadline)["status"], "error")
            for serial in ("", "two devices", "device\n"):
                self.assertEqual(vlc.read_vlc_snapshot("adb", serial, 2024)["status"], "error")

    def test_binary_copy_requires_matching_remote_hash_and_exact_size(self):
        reader = vlc.VlcReader("adb", "emulator-5554", "/sdcard/ResumeBench/2024")
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(reader, "_run", return_value=b"data") as run:
                reader.copy_database(directory, self.fingerprint)
                self.assertEqual((Path(directory) / "vlc_media.db").read_bytes(), b"data")
                self.assertEqual(run.call_args.args[0], ["su", "0", "head", "-c", "5", "--", vlc.DATABASE])
            for output in (b"date", b"data!", b"dat"):
                with patch.object(reader, "_run", return_value=output), self.assertRaisesRegex(vlc.VlcReadError, "changed"):
                    reader.copy_database(directory, self.fingerprint)

    def test_stat_rejects_links_special_files_and_oversize(self):
        reader = vlc.VlcReader("adb", "emulator-5554", "/sdcard/ResumeBench/2024")
        for output in (b"a1ff|4|1|1|1|1|1\n", b"81a4|4|1|1|1|1|2\n", b"11a4|4|1|1|1|1|1\n",
                       f"81a4|{vlc.MAX_BYTES + 1}|1|1|1|1|1\n".encode()):
            with self.subTest(output=output), patch.object(reader, "_run", return_value=output), self.assertRaises(vlc.VlcReadError):
                reader._stat(vlc.DATABASE, private=True)

    def test_active_rollback_journal_is_not_silently_ignored(self):
        reader = vlc.VlcReader("adb", "emulator-5554", "/sdcard/ResumeBench/2024")
        with patch.object(reader, "_stat", return_value=(0o100644, 100, 1, 1, 1, 1, 1)), self.assertRaisesRegex(vlc.VlcReadError, "journal"):
            reader.database_fingerprint()


if __name__ == "__main__":
    unittest.main()
