"""Public empty-workspace checks reject leftover, partial and unknown data."""
from copy import deepcopy
from contextlib import ExitStack
from datetime import datetime
import json
from pathlib import Path
from types import SimpleNamespace
import sqlite3
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.environments import catalog_verification as cv
from resumebench.evaluation.apps import tasks_evidence as tasks
from resumebench.evaluation.apps import wikipedia_evidence as wiki
from scripts.wikipedia.fixture import fresh_list, fresh_page
from scripts.calendar.calendar_fixture import CALENDAR_IDENTITY


def tasks_empty():
    tables = {table: [] for table in tasks.SCHEMA}
    account = {column["name"]: (None if column["nullable"] else
               0 if column["type"] == "INTEGER" else "") for column in tasks.SCHEMA["caldav_accounts"]}
    account.update(cda_id=1, cda_uuid="local", cda_account_type=2, cda_password=0,
                   cda_collapsed=0, cda_server_type=-1, cda_name="", cda_url="", cda_username="", cda_error="")
    tables["caldav_accounts"] = [account]
    tables["caldav_lists"] = [{"cdl_id": 1, "cdl_account": "local", "cdl_name": "Default list", "cdl_color": 0,
                              "cdl_ctag": None, "cdl_url": "", "cdl_icon": -1, "cdl_order": -1,
                              "cdl_access": 0, "cdl_last_sync": 0, "cdl_uuid": "123456"}]
    return {"status": "ok", "source": tasks.SOURCE, "package": tasks.PACKAGE, "schema_version": 88,
            "scope": tasks.SCOPE, "consistency": tasks.CONSISTENCY, "tables": tables}


def wikipedia_empty():
    default = fresh_list(1, "", 1)
    default.update(description="Default collection for your saved articles", remoteId=0)
    return {"status": "ok", "source": wiki.SOURCE, "package": wiki.PACKAGE, "task_id": 2026,
            "schema_version": 35, "scope": wiki.SCOPE, "consistency": wiki.CONSISTENCY,
            "tables": {"ReadingList": [default], "ReadingListPage": []}}


def media_dump(block=""):
    return ("MEDIA SESSION SERVICE (dumpsys media_session)\n" + block + "\nMedia session config:\n"
            "  media_session_callback_fgs_while_in_use_temp_allow_duration_ms: [cur: 10000, def: 10000]\n")


def gallery_database():
    db = sqlite3.connect(":memory:")
    # Independently transcribed pinned Room v10 entities; exercises SQLite
    # schema introspection instead of mocking the verifier's expected output.
    db.executescript('''PRAGMA user_version=10;
CREATE TABLE media (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL,
full_path TEXT NOT NULL, parent_path TEXT NOT NULL, last_modified INTEGER NOT NULL,
date_taken INTEGER NOT NULL, size INTEGER NOT NULL, type INTEGER NOT NULL,
video_duration INTEGER NOT NULL, is_favorite INTEGER NOT NULL, deleted_ts INTEGER NOT NULL,
media_store_id INTEGER NOT NULL);
CREATE TABLE favorites (id INTEGER PRIMARY KEY AUTOINCREMENT, full_path TEXT NOT NULL,
filename TEXT NOT NULL, parent_path TEXT NOT NULL);''')
    return db


def database_controller(db):
    def shell(*args, **kwargs):
        rows = []
        for statement in args[-1].split(";"):
            if not statement.strip(): continue
            cursor = db.execute(statement)
            if cursor.description: rows.extend(str(row[0]) for row in cursor.fetchall())
        db.execute("PRAGMA query_only=OFF")
        return "\n".join(rows)
    return SimpleNamespace(shell=shell)


class CatalogVerificationTests(unittest.TestCase):
    def test_calendar_empty_or_single_owned_container(self):
        empty = {"status": "ok", "calendars": [], "events": [], "calendar_count": 0, "event_count": 0}
        self.assertEqual(cv.assert_calendar_empty(empty)["events"], 0)
        empty.update(calendars=[{"_id": 1, **CALENDAR_IDENTITY}], calendar_count=1)
        self.assertEqual(cv.assert_calendar_empty(empty)["calendar"], "single_owned")

    def test_calendar_unknown_container_incomplete_and_error_rejected(self):
        original = {"status": "ok", "calendars": [{"_id": 1, **CALENDAR_IDENTITY}],
                    "events": [], "calendar_count": 1, "event_count": 0}
        for change in ("owner", "count", "status", "extra"):
            value = deepcopy(original)
            if change == "owner": value["calendars"][0]["ownerAccount"] = "unrelated"
            if change == "count": value["event_count"] = 1
            if change == "status": value["status"] = "error"
            if change == "extra": value["calendars"].append(deepcopy(value["calendars"][0])); value["calendar_count"] = 2
            with self.subTest(change=change), self.assertRaises(RuntimeError): cv.assert_calendar_empty(value)

    def test_tasks_clean_local_account(self):
        self.assertEqual(cv.assert_tasks_empty(tasks_empty())["tasks"], 0)

    def test_tasks_missing_remote_and_credential_accounts_rejected(self):
        for change in ("missing", "remote", "secret", "username"):
            value = tasks_empty()
            if change == "missing": value["tables"]["caldav_accounts"] = []
            if change == "remote": value["tables"]["caldav_accounts"][0]["cda_account_type"] = 1
            if change == "secret": value["tables"]["caldav_accounts"][0]["cda_password"] = 1
            if change == "username": value["tables"]["caldav_accounts"][0]["cda_username"] = "someone"
            with self.subTest(change=change), self.assertRaises(cv.CatalogVerificationError): cv.assert_tasks_empty(value)

    def test_tasks_wrong_or_partial_task_not_accepted_as_empty(self):
        value = tasks_empty()
        row = {c["name"]: (None if c["nullable"] else 0 if c["type"] == "INTEGER" else "")
               for c in tasks.SCHEMA["tasks"]}
        row.update(_id=1, title="Wrong unfinished object", remoteId="extra")
        value["tables"]["tasks"] = [row]
        with self.assertRaisesRegex(cv.CatalogVerificationError, "business rows: tasks"):
            cv.assert_tasks_empty(value)

    def test_tasks_builtin_list_and_unknown_list_rejected(self):
        value = tasks_empty()
        row = value["tables"]["caldav_lists"][0]
        self.assertEqual(cv.assert_tasks_empty(value)["builtin_lists"], 1)
        for name in ("ResumeBench 2016", "Wrong list"):
            row["cdl_name"] = name
            with self.assertRaises(cv.CatalogVerificationError): cv.assert_tasks_empty(value)

    def test_tasks_reader_error_not_empty(self):
        with self.assertRaises(tasks.TasksEvidenceError): cv.assert_tasks_empty({"status": "error"})

    def test_wikipedia_default_only(self):
        self.assertEqual(cv.assert_wikipedia_empty(wikipedia_empty()), {"default_lists": 1, "pages": 0})

    def test_wikipedia_saved_and_deleted_pages_rejected(self):
        for status in (0, 1, 2, 3):
            value = wikipedia_empty()
            row = fresh_page(1, 1, wiki.TARGET, 1); row["status"] = status
            value["tables"]["ReadingListPage"] = [row]
            with self.subTest(status=status), self.assertRaises(cv.CatalogVerificationError): cv.assert_wikipedia_empty(value)

    def test_wikipedia_extra_modified_missing_default_rejected(self):
        for change in ("extra", "name", "description", "remote", "size", "missing"):
            value = wikipedia_empty(); rows = value["tables"]["ReadingList"]
            if change == "extra": rows.append(fresh_list(2, "unexpected", 1))
            if change == "name": rows[0]["listTitle"] = "Wrong"
            if change == "description": rows[0]["description"] = "Saved note"
            if change == "remote": rows[0]["remoteId"] = 42
            if change == "size": rows[0]["sizeBytes"] = 42
            if change == "missing": rows.clear()
            with self.subTest(change=change), self.assertRaises(cv.CatalogVerificationError): cv.assert_wikipedia_empty(value)

    def test_vlc_absent_inactive_or_stopped_session(self):
        self.assertEqual(cv.assert_vlc_stopped(media_dump())["session_records"], 0)
        for active, state in (("false", 3), ("true", 0), ("true", 1)):
            block = f"  package=org.videolan.vlc\n  active={active}\n  state=PlaybackState {{state={state}, position=0}}\n"
            self.assertEqual(cv.assert_vlc_stopped(media_dump(block))["playback"], "stopped")

    def test_vlc_paused_playing_or_ambiguous_session_fails(self):
        for body in ("active=true\n  state=PlaybackState {state=2, position=0}",
                     "active=true\n  state=PlaybackState {state=3, position=0}",
                     "active=true", "active=true\n  active=false"):
            with self.subTest(body=body), self.assertRaises(cv.CatalogVerificationError):
                cv.assert_vlc_stopped(media_dump("  package=org.videolan.vlc\n  " + body + "\n"))

    def test_vlc_truncated_dump_not_assumed_empty(self):
        for output in ("", media_dump()[:-25], "junk\n" + media_dump(), "x" * 1048577):
            with self.assertRaises(cv.CatalogVerificationError): cv.assert_vlc_stopped(output)

    def test_storage_only_proven_absent_or_empty_accepted(self):
        for private in (False, True):
            for state in ("absent", "empty", "nonempty", "", "Permission denied"):
                ctl = SimpleNamespace(shell=lambda *a, **k: "RB_CATALOG_STORAGE_V1:" + state)
                if state in {"absent", "empty"}:
                    self.assertEqual(cv.storage_empty(ctl, private=private)["state"], state)
                else:
                    with self.assertRaises(cv.CatalogVerificationError): cv.storage_empty(ctl, private=private)

    def vlc_controller(self, directory, *, version=38, contaminated=False, unstable=False):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        from tests.apps.vlc.test_resumebench_vlc_evidence import database
        path = Path(directory) / "source.db"
        tables = {table: [] for table in vlc.COLUMNS}
        if contaminated:
            tables["Playlist"] = [{"id_playlist": 1, "name": "Wrong playlist", "creation_date": 0, "is_favorite": 0}]
        db = database(path, tables=tables, version=version); db.close()
        ticks = []
        def fingerprint():
            ticks.append(1)
            return {"db": {"bytes": path.stat().st_size, "sha256": str(len(ticks) if unstable else 0) * 64}, "wal": None}
        reader = SimpleNamespace(database_fingerprint=fingerprint,
            copy_database=lambda target, before: shutil.copyfile(path, Path(target) / "vlc_media.db"))
        return SimpleNamespace(adb_path="never-called-adb", serial="emulator-5556"), reader

    def test_vlc_empty_database_uses_production_host_reader_not_device_sqlite(self):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        with tempfile.TemporaryDirectory() as temp:
            ctl, reader = self.vlc_controller(temp)
            with patch.object(vlc, "VlcReader", return_value=reader):
                self.assertEqual(cv.database_empty(ctl, "vlc")["counts"]["Media"], 0)

    def test_vlc_wrong_version_or_persistent_data_not_accepted(self):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        for options in ({"version": 37}, {"contaminated": True}, {"unstable": True}):
            with tempfile.TemporaryDirectory() as temp:
                ctl, reader = self.vlc_controller(temp, **options)
                with patch.object(vlc, "VlcReader", return_value=reader), self.assertRaises(RuntimeError):
                    cv.database_empty(ctl, "vlc")

    def test_vlc_transient_copy_race_retries_with_fresh_copy_and_still_validates_database(self):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        with tempfile.TemporaryDirectory() as temp:
            ctl, reader = self.vlc_controller(temp)
            copy_database = reader.copy_database
            attempts = []
            def changing_copy(target, before):
                attempts.append(Path(target))
                if len(attempts) == 1:
                    (Path(target) / "vlc_media.db").write_bytes(b"partial old database")
                    raise vlc.VlcReadError("vlc_evidence_changed_during_read")
                self.assertFalse(attempts[0].exists())
                copy_database(target, before)
            reader.copy_database = changing_copy
            with patch.object(vlc, "VlcReader", return_value=reader):
                snapshot = cv.read_vlc_catalog_snapshot(ctl)
            self.assertEqual(snapshot["attempts"], 2)
            self.assertEqual(snapshot["counts"], {"Playlist": 0, "PlaylistMediaRelation": 0, "Media": 0, "File": 0})
            self.assertEqual(len(set(attempts)), 2)
            self.assertTrue(all(not path.exists() for path in attempts))

    def test_vlc_copy_race_stops_after_three_attempts(self):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        with tempfile.TemporaryDirectory() as temp:
            ctl, reader = self.vlc_controller(temp)
            reader.copy_database = Mock(side_effect=vlc.VlcReadError("vlc_evidence_changed_during_read"))
            with patch.object(vlc, "VlcReader", return_value=reader), \
                 self.assertRaisesRegex(vlc.VlcReadError, "^vlc_evidence_changed_during_read$"):
                cv.read_vlc_catalog_snapshot(ctl)
            self.assertEqual(reader.copy_database.call_count, 3)

    def test_vlc_unexpected_copy_errors_are_never_retried(self):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        errors = (vlc.VlcReadError("vlc_rollback_journal_not_supported"),
                  vlc.VlcReadError("vlc_evidence_changed_during_read: unknown detail"),
                  RuntimeError("vlc_evidence_changed_during_read"), OSError("copy unavailable"))
        for error in errors:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as temp:
                ctl, reader = self.vlc_controller(temp)
                reader.copy_database = Mock(side_effect=error)
                with patch.object(vlc, "VlcReader", return_value=reader), self.assertRaises(type(error)) as caught:
                    cv.read_vlc_catalog_snapshot(ctl)
                self.assertIs(caught.exception, error)
                reader.copy_database.assert_called_once()

    def test_vlc_transient_retry_does_not_extend_original_deadline(self):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        with tempfile.TemporaryDirectory() as temp:
            ctl, reader = self.vlc_controller(temp)
            reader.copy_database = Mock(side_effect=vlc.VlcReadError("vlc_evidence_changed_during_read"))
            with patch.object(vlc, "VlcReader", return_value=reader) as factory, \
                 patch.object(cv.time, "monotonic", side_effect=[100, 100, 191]), \
                 self.assertRaisesRegex(vlc.VlcReadError, "^vlc_read_deadline_expired$"):
                cv.read_vlc_catalog_snapshot(ctl)
            self.assertEqual(factory.call_args.kwargs["deadline"], 190)
            reader.copy_database.assert_called_once()

    def test_vlc_incident_reader_preserves_nonempty_inventory_for_evidence(self):
        from resumebench.evaluation.apps import vlc_evidence as vlc
        with tempfile.TemporaryDirectory() as temp:
            ctl, reader = self.vlc_controller(temp, contaminated=True)
            with patch.object(vlc, "VlcReader", return_value=reader):
                snapshot = cv.read_vlc_catalog_snapshot(ctl)
        self.assertEqual(snapshot["status"], "ok")
        self.assertEqual(snapshot["counts"]["Playlist"], 1)
        self.assertEqual(snapshot["tables"]["Playlist"][0]["name"], "Wrong playlist")

    def test_gallery_media_or_favorites_rows_rejected(self):
        for media, favorites in ((0, 0), (1, 0), (0, 1)):
            db = gallery_database(); self.addCleanup(db.close)
            if media: db.execute("INSERT INTO media VALUES (1,'wrong.png','/wrong.png','/',0,0,0,1,0,0,0,0)")
            if favorites: db.execute("INSERT INTO favorites VALUES (1,'/wrong.png','wrong.png','/')")
            db.commit(); ctl = database_controller(db)
            if media or favorites:
                with self.assertRaises(cv.CatalogVerificationError): cv.database_empty(ctl, "gallery")
            else: self.assertEqual(cv.database_empty(ctl, "gallery")["counts"], {"media": 0, "favorites": 0})

    def test_gallery_empty_but_wrong_version_missing_columns_or_wrong_types_rejected(self):
        for change in ("version", "missing", "type", "extra", "nullable"):
            db = gallery_database(); self.addCleanup(db.close)
            if change == "version": db.execute("PRAGMA user_version=9")
            if change == "missing": db.execute("ALTER TABLE media DROP COLUMN media_store_id")
            if change == "type":
                db.execute("DROP TABLE favorites")
                db.execute("CREATE TABLE favorites (id INTEGER PRIMARY KEY, full_path INTEGER NOT NULL, filename TEXT NOT NULL, parent_path TEXT NOT NULL)")
            if change == "extra": db.execute("ALTER TABLE favorites ADD COLUMN unexpected TEXT")
            if change == "nullable":
                db.execute("DROP TABLE favorites")
                db.execute("CREATE TABLE favorites (id INTEGER PRIMARY KEY, full_path TEXT, filename TEXT NOT NULL, parent_path TEXT NOT NULL)")
            db.commit()
            with self.subTest(change=change), self.assertRaises(cv.CatalogVerificationError):
                cv.database_empty(database_controller(db), "gallery")

    def test_gallery_recycle_probe_covers_non_task_storage_paths(self):
        calls = []
        ctl = SimpleNamespace(shell=lambda *args, **kwargs: calls.append(args) or "RB_CATALOG_STORAGE_V1:absent")
        report = cv.storage_empty(ctl, private=True)
        self.assertEqual(report["root"], "/data/user/0/org.fossify.gallery/files/storage")
        self.assertNotIn("ResumeBench", calls[0][-1])

    def test_ui_requires_calibrated_controls_without_foreign_overlay(self):
        state = {"activity": ["org.tasks/.TaskListActivity"], "xml": '<hierarchy><node package="org.tasks">' +
                 ''.join(f'<node package="org.tasks" resource-id="org.tasks:id/{name}"/>'
                         for name in ("task_list_coordinator", "fab", "menu_search")) + '</node></hierarchy>'}
        self.assertTrue(cv.ui_ready(state, "tasks"))
        state["xml"] = state["xml"].replace('</hierarchy>', '<node package="com.android.permissioncontroller"/></hierarchy>')
        with self.assertRaises(cv.CatalogVerificationError): cv.ui_ready(state, "tasks")

    def test_ui_missing_controls_cannot_prove_first_use_complete(self):
        self.assertFalse(cv.ui_ready({"activity": ["org.tasks/.IntroActivity"],
                         "xml": '<hierarchy><node package="org.tasks"/></hierarchy>'}, "tasks"))

    def test_gallery_calibrated_empty_landing_without_hidden_grid(self):
        labels = {"top_toolbar_search": "Search folders", "directories_empty_placeholder":
                  "No media files have been found. You can solve it by adding the folders containing media files manually.",
                  "directories_empty_placeholder_2": "Add folder"}
        state = {"activity": ["org.fossify.gallery/org.fossify.gallery.activities.MainActivity"],
                 "xml": '<hierarchy>' + ''.join(f'<node package="org.fossify.gallery" '
                     f'resource-id="org.fossify.gallery:id/{name}" text="{text}"/>'
                     for name, text in labels.items()) + '</hierarchy>'}
        self.assertTrue(cv.ui_ready(state, "gallery"))
        state["xml"] = state["xml"].replace('text="Add folder"', 'text="Allow access"')
        self.assertFalse(cv.ui_ready(state, "gallery"))

    def environment_controller(self, overrides=None):
        from resumebench.environments.baseline import CATALOG_VERIFICATION
        epoch = int(datetime.fromisoformat(CATALOG_VERIFICATION["time_policy"]["utc"].replace("Z", "+00:00")).timestamp())
        replies = {("settings", "get", "global", "auto_time"): "0",
                   ("settings", "get", "global", "auto_time_zone"): "0",
                   ("sh", "-c", cv.PROXY_PROBE): "disabled",
                   ("settings", "get", "secure", "location_mode"): "3",
                   ("dumpsys", "package", "com.google.android.apps.maps"):
                       "Packages:\n  User 0: installed=true\n    runtime permissions:\n"
                       "      android.permission.ACCESS_FINE_LOCATION: granted=true, flags=[]\n"
                       "      android.permission.ACCESS_COARSE_LOCATION: granted=true, flags=[]\n",
                   ("cmd", "appops", "get", "com.google.android.apps.maps", "FINE_LOCATION"): "FINE_LOCATION: allow",
                   ("date", "+%s"): str(epoch),
                   ("dumpsys", "location"): "last location=Location[gps 37.774900,-122.419400 hAcc=0]"}
        replies.update(overrides or {})
        return SimpleNamespace(shell=lambda *a, **k: replies[a]), epoch

    def test_environment_fixed_date_location_and_proxy_only_diagnostic(self):
        ctl, epoch = self.environment_controller()
        self.assertEqual(cv.verify_environment(ctl)["observed_epoch"], epoch)
        ctl, _ = self.environment_controller({("sh", "-c", cv.PROXY_PROBE): "configured"})
        report = cv.verify_environment(ctl)
        self.assertTrue(report["network_proxy_configured"])
        self.assertNotIn("secret", str(report))

    def test_environment_clock_wrong_location_and_missing_gps_fail(self):
        ctl, epoch = self.environment_controller()
        for override in ({("date", "+%s"): str(epoch + 121)},
                         {("date", "+%s"): ""},
                         {("settings", "get", "global", "auto_time"): "1"},
                         {("settings", "get", "global", "auto_time_zone"): "null"},
                         {("dumpsys", "location"): "no locations"},
                         {("dumpsys", "location"): "last location=Location[gps 38.774900,-122.419400 hAcc=0]"},
                         {("dumpsys", "location"): "last location=Location[gps 237.774900,-122.419400 hAcc=0]"}):
            ctl, _ = self.environment_controller(override)
            with self.subTest(override=override), self.assertRaises(cv.CatalogVerificationError):
                cv.verify_environment(ctl)

    def test_environment_both_gps_and_fused_must_match(self):
        ctl, _ = self.environment_controller({("dumpsys", "location"):
            "last location=Location[gps 37.774900,-122.419400 hAcc=0]\n"
            "last location=Location[fused 0.0,0.0 hAcc=0]"})
        with self.assertRaisesRegex(cv.CatalogVerificationError, "fused location"):
            cv.verify_environment(ctl)

    def test_cached_location_cannot_hide_disabled_location_or_denied_permissions(self):
        package_key = ("dumpsys", "package", "com.google.android.apps.maps")
        good_permissions = self.environment_controller()[0].shell(*package_key)
        for override in ({("settings", "get", "secure", "location_mode"): "0"},
                         {package_key: good_permissions.replace("FINE_LOCATION: granted=true", "FINE_LOCATION: granted=false")},
                         {package_key: good_permissions.replace("COARSE_LOCATION: granted=true", "COARSE_LOCATION: granted=false")},
                         {package_key: good_permissions.replace("User 0:", "User 10:")},
                         {("cmd", "appops", "get", "com.google.android.apps.maps", "FINE_LOCATION"): "FINE_LOCATION: deny"}):
            ctl, _ = self.environment_controller(override)
            with self.subTest(override=override), self.assertRaises(cv.CatalogVerificationError):
                cv.verify_environment(ctl)

    def test_shared_uid_runtime_permissions_not_confused_with_other_user_sections(self):
        dump = ("Packages:\n    User 0: installed=true\n      install permissions:\n"
                "        unrelated.permission: granted=true\n"
                "  SharedUser [com.google.android.apps.maps] (1705f0f):\n    User 0:\n"
                "      runtime permissions:\n        android.permission.ACCESS_FINE_LOCATION: granted=true\n"
                "        android.permission.ACCESS_COARSE_LOCATION: granted=true\n"
                "    User 10:\n      runtime permissions:\n        android.permission.ACCESS_FINE_LOCATION: granted=false\n")
        ctl, _ = self.environment_controller({("dumpsys", "package", "com.google.android.apps.maps"): dump})
        self.assertTrue(cv.verify_environment(ctl)["maps_location_access"]["fine_granted"])

    def test_environment_normalized_time_naturally_advances(self):
        _, epoch = self.environment_controller()
        ctl, _ = self.environment_controller({("date", "+%s"): str(epoch + 300)})
        ctl.environment_normalized_epoch = epoch
        ctl.environment_normalized_monotonic = 500
        with patch.object(cv.time, "monotonic", return_value=800):
            self.assertEqual(cv.verify_environment(ctl)["delta_seconds"], 0)
        ctl.environment_normalized_epoch += 1
        with patch.object(cv.time, "monotonic", return_value=800), self.assertRaises(cv.CatalogVerificationError):
            cv.verify_environment(ctl)

    def run_catalog_with_database_probe(self, directory, database_probe):
        from resumebench.evaluation.apps import calendar_provider, maps_preferences
        device = SimpleNamespace(execute_control=lambda *a, **k: None,
                                 capture=lambda *a, **k: {"xml": "<hierarchy/>"})
        controller = SimpleNamespace(adb_path="not-real-adb", serial="emulator-5556",
            shell=lambda *a, **k: media_dump() if a == ("dumpsys", "media_session") else "MANAGE_EXTERNAL_STORAGE: allow")
        empty_calendar = {"status": "ok", "calendars": [], "events": [], "calendar_count": 0, "event_count": 0}
        with ExitStack() as stack:
            patches = [patch.object(cv, "verify_environment", return_value={"passed": True}),
                       patch.object(cv, "storage_empty", return_value={"state": "absent"}),
                       patch.object(cv, "database_empty", side_effect=database_probe),
                       patch.object(cv, "ui_ready", return_value=True),
                       patch.object(calendar_provider, "read_calendar_snapshot", return_value=empty_calendar),
                       patch.object(tasks, "read_tasks_snapshot", side_effect=lambda *a, **k: tasks_empty()),
                       patch.object(wiki, "read_wikipedia_snapshot", side_effect=lambda *a, **k: wikipedia_empty()),
                       patch.object(maps_preferences, "read_maps_preferences", return_value={"status": "ok",
                           "restored": True, "distance_units": "miles", "original_page": "home"})]
            for item in patches: stack.enter_context(item)
            return cv.verify_catalog(controller, directory, device)

    def test_media_databases_checked_before_after_activation_and_at_end(self):
        calls = []
        with tempfile.TemporaryDirectory() as temp:
            report = self.run_catalog_with_database_probe(Path(temp) / "catalog",
                lambda controller, kind: calls.append(kind) or {"empty": True})
        self.assertTrue(report["passed"])
        self.assertEqual(calls, ["gallery", "vlc", "gallery", "vlc", "gallery", "vlc"])

    def test_activation_scanned_media_causes_failed_evidence_not_success(self):
        calls = []
        def probe(controller, kind):
            calls.append(kind)
            if kind == "gallery" and calls.count("gallery") == 2:
                raise cv.CatalogVerificationError("gallery acquired media after launch")
            return {"empty": True}
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "catalog"
            with self.assertRaisesRegex(cv.CatalogVerificationError, "acquired media"):
                self.run_catalog_with_database_probe(output, probe)
            report = json.loads((output / "result.json").read_text())
        self.assertFalse(report["passed"])
        self.assertTrue(report["checks"]["gallery_ready"])
        self.assertIn("acquired media", report["error"]["message"])


if __name__ == "__main__":
    unittest.main()
