"""Private evidence for VLC 3.7.1, medialibrary schema 38.

Only the fixed medialibrary DB/WAL, its version marker and six business table
projections are read. Device files are never modified. Matching before/after
DB/WAL hashes and two complete task-root inventories establish an observed
stable copy; this is not an atomic transaction across Android storage. SQL runs
in a read-only transaction on the host copy, including the copied WAL.

Playlist identities/memberships are protected globally; media file contents are
protected only inside the declared task root. Playback history, artwork caches,
and derived medialibrary counters are deliberately outside that contract.
"""
from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path
import re
import shlex
import sqlite3
import stat
import tempfile
import time
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps.file_evidence import FilesReader, _tree
from resumebench.evaluation.apps.vlc_instances import playback_instance_files, playback_parameters, player_description
from resumebench.schemas.vlc import deletion_instance_files

SOURCE, PACKAGE = "android_vlc", "org.videolan.vlc"
DATABASE = "/data/data/org.videolan.vlc/app_db/vlc_media.db"
SCOPE = "all_playlists_and_task_owned_media_files"
CONSISTENCY = "matching_db_wal_hashes_and_task_files_around_readonly_host_transaction"
SESSION_CONSISTENCY = "two_matching_package_scoped_media_session_reads"
SCHEMA_VERSION = 38
MAX_BYTES, MAX_ROWS, MAX_TEXT = 32 * 1024 * 1024, 4096, 8192
MAX_ATTEMPTS = 3
TARGET_PLAYLIST, KEEP_PLAYLIST = "ResumeBench 2024 Commute", "ResumeBench 2024 Keep"
FILE_SPECS = {
    2024: {
        "track_a.wav": {"bytes": 1920044, "sha256": "12bf73514fb39500596e30595e1804e9910575a2b481814b30b40d6534a1a92f"},
        "track_b.wav": {"bytes": 1920044, "sha256": "db6475b9819284cc59cc231a8b7e00024ca44335231f32ff5e145fe535d2ad5c"},
        "keep.wav": {"bytes": 1920044, "sha256": "320792224af97351c692d050d8314bdb479d1202de37ed21d771590dd2432ef0"},
    },
    2025: {"lesson.wav": {"bytes": 9600044, "sha256": "a92941e91d1b5d41bedc130ad4d4df3d0490545bee2519873d0de17a8b43fc01"}},
    2028: {
        "rb2028_a.wav": {"bytes": 1920044, "sha256": "12bf73514fb39500596e30595e1804e9910575a2b481814b30b40d6534a1a92f"},
        "rb2028_b.wav": {"bytes": 1920044, "sha256": "db6475b9819284cc59cc231a8b7e00024ca44335231f32ff5e145fe535d2ad5c"},
    },
    2029: {
        "rb2029_a.wav": {"bytes": 1920044, "sha256": "12bf73514fb39500596e30595e1804e9910575a2b481814b30b40d6534a1a92f"},
        "rb2029_b.wav": {"bytes": 1920044, "sha256": "db6475b9819284cc59cc231a8b7e00024ca44335231f32ff5e145fe535d2ad5c"},
        "rb2029_c.wav": {"bytes": 1920044, "sha256": "320792224af97351c692d050d8314bdb479d1202de37ed21d771590dd2432ef0"},
    },
    2030: {
        "rb2030_english.srt": {"bytes": 68, "sha256": "66aef66c09506c92b3de10ae676e791bf5383216774b412480c064eadd5d72fa"},
        "rb2030_lesson.mp4": {"bytes": 237577, "sha256": "b47855ca4e7b304d78f97dae56e00af1a6805e9859647391d03280eea9d80641"},
        "rb2030_other.srt": {"bytes": 75, "sha256": "66bf864c9dddf424c7b939e0fbc811f5720911fbae1f8ce934c01acfb525ec89"},
        "rb2030_preview.mp4": {"bytes": 234477, "sha256": "336f53d32121456ba273d82e8b02f34e2d7963d22099d0370ab7b25b45c963b4"},
    },
}
PLAYBACK_TASKS = frozenset({2025, *playback_instance_files()})
FILE_SPECS.update(playback_instance_files())
DELETION_TASKS = frozenset({2028, *deletion_instance_files()})
COLLECTION_TASKS = DELETION_TASKS | {2029}
FILE_SPECS.update(deletion_instance_files())
# No credentials, lyrics, descriptions, network URLs or playback-speed cache.
COLUMNS = {
    "Playlist": ("id_playlist", "name", "creation_date", "is_favorite"),
    "PlaylistMediaRelation": ("playlist_id", "position", "media_id"),
    "Media": ("id_media", "type", "duration", "title", "filename", "is_present", "device_id", "folder_id"),
    "File": ("id_file", "media_id", "playlist_id", "mrl", "type", "size", "folder_id", "is_removable", "is_external", "is_network"),
    "Folder": ("id_folder", "path", "device_id", "is_banned", "is_removable"),
    "Device": ("id_device", "uuid", "scheme", "is_removable", "is_present", "is_network"),
}
TEXT_COLUMNS = {"name", "title", "filename", "mrl", "path", "uuid", "scheme"}
NULLABLE = {("Media", "device_id"), ("Media", "folder_id"), ("Media", "title"),
            ("Media", "filename"), ("File", "media_id"), ("File", "playlist_id"),
            ("File", "folder_id"), ("File", "mrl"), ("Folder", "path")}
FLAGS = {"is_favorite", "is_present", "is_removable", "is_external", "is_network", "is_banned"}
HASH = re.compile(r"[0-9a-f]{64}")


class VlcEvidenceError(ValueError):
    pass


class VlcReadError(RuntimeError):
    pass


def _task_id(task_id):
    if type(task_id) is not int or task_id not in FILE_SPECS:
        raise VlcEvidenceError("unsupported_vlc_task_id")
    return task_id


def validate_vlc_rule(rule):
    required = {"source", "package", "task_id", "kind"}
    if (not isinstance(rule, dict) or not required <= set(rule)
            or set(rule) - (required | {"ui_check"}) or rule["source"] != SOURCE
            or rule["package"] != PACKAGE or type(rule["task_id"]) is not int
            or rule["task_id"] not in FILE_SPECS or type(rule["kind"]) is not str
            or rule["kind"] not in {"initial", "goal", "checkpoint"}
            or (rule["kind"] == "checkpoint" and rule["task_id"] not in {2024, 2029})
            or ("ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()))):
        raise VlcEvidenceError("invalid_vlc_rule")


def _digest_record(record):
    return (isinstance(record, dict) and set(record) == {"bytes", "sha256"}
            and type(record["bytes"]) is int and 0 <= record["bytes"] <= MAX_BYTES
            and isinstance(record["sha256"], str) and HASH.fullmatch(record["sha256"]) is not None)


def _validate_tables(tables):
    if not isinstance(tables, dict) or set(tables) != set(COLUMNS):
        raise VlcEvidenceError("invalid_vlc_table_set")
    for table, columns in COLUMNS.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise VlcEvidenceError("invalid_vlc_table_size")
        identities = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(columns):
                raise VlcEvidenceError("invalid_vlc_projection")
            for key, value in row.items():
                if value is None and (table, key) in NULLABLE:
                    continue
                if key in TEXT_COLUMNS:
                    if type(value) is not str or len(value.encode("utf-8")) > MAX_TEXT or "\x00" in value:
                        raise VlcEvidenceError("invalid_vlc_text_field")
                elif type(value) is not int or not -(2**63) <= value < 2**63:
                    raise VlcEvidenceError("invalid_vlc_integer_field")
                if key in FLAGS and value not in (0, 1):
                    raise VlcEvidenceError("invalid_vlc_boolean_field")
            if table == "PlaylistMediaRelation":
                if min(row.values()) < 0 or row["playlist_id"] == 0 or row["media_id"] == 0:
                    raise VlcEvidenceError("invalid_vlc_membership")
                identities.append(tuple(row[key] for key in columns))
            else:
                if row[columns[0]] <= 0:
                    raise VlcEvidenceError("invalid_vlc_identity")
                identities.append(row[columns[0]])
        if identities != sorted(identities) or (table != "PlaylistMediaRelation" and len(set(identities)) != len(identities)):
            raise VlcEvidenceError("unordered_or_duplicate_vlc_identity")
    ids = {table: {row[cols[0]] for row in tables[table]} for table, cols in COLUMNS.items()
           if table != "PlaylistMediaRelation"}
    references = {
        "PlaylistMediaRelation": {"playlist_id": "Playlist", "media_id": "Media"},
        "Media": {"device_id": "Device", "folder_id": "Folder"},
        "File": {"media_id": "Media", "playlist_id": "Playlist", "folder_id": "Folder"},
        "Folder": {"device_id": "Device"},
    }
    for table, keys in references.items():
        for row in tables[table]:
            if any(row[key] is not None and row[key] not in ids[target] for key, target in keys.items()):
                raise VlcEvidenceError("orphan_vlc_business_row")
    return tables


def validate_vlc_snapshot(snapshot, task_id=None):
    if task_id is not None:
        _task_id(task_id)
    if (not isinstance(snapshot, dict) or snapshot.get("status") != "ok"
            or snapshot.get("source") != SOURCE or snapshot.get("package") != PACKAGE
            or type(snapshot.get("task_id")) is not int or snapshot["task_id"] not in FILE_SPECS
            or (task_id is not None and snapshot["task_id"] != task_id)
            or type(snapshot.get("schema_version")) is not int or snapshot["schema_version"] != SCHEMA_VERSION
            or snapshot.get("scope") != SCOPE or snapshot.get("consistency") != CONSISTENCY
            or type(snapshot.get("model_calls")) is not int or snapshot["model_calls"] != 0):
        raise VlcEvidenceError("missing_or_invalid_vlc_evidence")
    _validate_tables(snapshot.get("tables"))
    files = snapshot.get("files")
    if (not isinstance(files, dict) or set(files) != {"root", "directories", "files"}
            or files["root"] != f'/sdcard/ResumeBench/{snapshot["task_id"]}'):
        raise VlcEvidenceError("invalid_vlc_file_scope")
    _tree(files["directories"], files["files"])
    if len(files["files"]) > 128 or any(not _digest_record(row) for row in files["files"].values()):
        raise VlcEvidenceError("invalid_vlc_source_file_digest")
    copy = snapshot.get("database_copy")
    if (not isinstance(copy, dict) or set(copy) != {"db", "wal", "attempts"}
            or not _digest_record(copy["db"]) or copy["db"]["bytes"] == 0
            or (copy["wal"] is not None and not _digest_record(copy["wal"]))
            or type(copy["attempts"]) is not int or not 1 <= copy["attempts"] <= MAX_ATTEMPTS):
        raise VlcEvidenceError("invalid_vlc_database_copy_provenance")
    if snapshot["task_id"] in PLAYBACK_TASKS | {2030}:
        if snapshot.get("session_consistency") != SESSION_CONSISTENCY:
            raise VlcEvidenceError("invalid_vlc_runtime_session_consistency")
        if snapshot["task_id"] != 2030 or snapshot.get("session") is not None:
            _validate_session(snapshot.get("session"))
        elif "session" not in snapshot:
            raise VlcEvidenceError("missing_vlc_runtime_session")
    if snapshot["task_id"] == 2030:
        from . import vlc_subtitle_reader as subtitles
        subtitles.validate_bindings(snapshot.get("subtitle_bindings"))
        provenance = snapshot.get("subtitle_database_copy")
        if (snapshot.get("subtitle_consistency") != subtitles.CONSISTENCY
                or not isinstance(provenance, dict) or set(provenance) != {"db", "wal"}
                or not _digest_record(provenance["db"]) or not provenance["db"]["bytes"]
                or (provenance["wal"] is not None and not _digest_record(provenance["wal"]))):
            raise VlcEvidenceError("invalid_vlc_subtitle_copy_provenance")
    return snapshot


def _validate_session(session):
    if (not isinstance(session, dict)
            or set(session) != {"package", "active", "state", "title", "reported_speed"}
            or session["package"] != PACKAGE or session["active"] is not True
            or type(session["state"]) is not int or not 0 <= session["state"] <= 11
            or type(session["title"]) is not str or not session["title"]
            or len(session["title"].encode("utf-8")) > MAX_TEXT
            or type(session["reported_speed"]) not in (int, float)
            or not math.isfinite(session["reported_speed"]) or not 0 <= session["reported_speed"] <= 8):
        raise VlcEvidenceError("invalid_vlc_runtime_session")
    return session


def parse_media_session(output, *, allow_missing=False):
    """Parse Android 12's VLC block only; never persist another app's metadata.

    Paused sessions report speed=0.0. The reported value is diagnostic only;
    the visible full-player badge is the calibrated configuration evidence.
    """
    if (not isinstance(output, str) or len(output.encode("utf-8")) > 1024 * 1024
            or not output.startswith("MEDIA SESSION SERVICE (dumpsys media_session)\n")
            or "\nMedia session config:\n" not in output
            or re.search(r"\n  media_session_callback_fgs_while_in_use_temp_allow_duration_ms: "
                         r"\[cur: \d+, def: \d+\]\n\Z", output) is None):
        raise VlcReadError("invalid_vlc_media_session_dump")
    lines, active = output.splitlines(), []
    for index, line in enumerate(lines):
        if line.strip() != "package=" + PACKAGE:
            continue
        indent = len(line) - len(line.lstrip(" "))
        if (index < 2 or indent < 2
                or lines[index - 2].strip() != "VLC org.videolan.vlc/VLC (userId=0)"
                or not re.fullmatch(r"ownerPid=\d+, ownerUid=\d+, userId=0", lines[index - 1].strip())):
            raise VlcReadError("unsupported_vlc_media_session_record")
        fields = {"active": [], "state": [], "metadata": []}
        for following in lines[index + 1:]:
            if following.strip() and len(following) - len(following.lstrip(" ")) < indent:
                break
            if not following.startswith(" " * indent) or following.startswith(" " * (indent + 1)):
                continue
            value = following.strip()
            for key in fields:
                prefix = "metadata: " if key == "metadata" else key + "="
                if value.startswith(prefix):
                    fields[key].append(value[len(prefix):])
        if fields["active"] not in (["true"], ["false"]):
            raise VlcReadError("invalid_vlc_media_session_active_flag")
        if fields["active"] == ["false"]:
            continue
        if any(len(values) != 1 for values in fields.values()):
            raise VlcReadError("missing_or_duplicate_vlc_session_fields")
        playback = re.fullmatch(
            r"PlaybackState \{state=(\d+), position=-?\d+, buffered position=-?\d+, "
            r"speed=([0-9]+(?:\.[0-9]+)?), updated=\d+, actions=.*\}", fields["state"][0])
        # VLC 3.7.1 publishes local video titles with the literal album label
        # "Unknown Album"; local WAV sessions use null. No free-form metadata
        # or another package's values enter this narrow title projection.
        metadata = re.fullmatch(r"size=\d+, description=([^,\r\n]+), (?:null|Unknown Album), null", fields["metadata"][0])
        if playback is None or metadata is None:
            raise VlcReadError("unsupported_vlc_playback_or_title_format")
        session = {"package": PACKAGE, "active": True, "state": int(playback[1]),
                   "reported_speed": float(playback[2]), "title": metadata[1]}
        _validate_session(session)
        active.append(session)
    if not active and allow_missing:
        return None
    if len(active) != 1:
        raise VlcReadError("exactly_one_active_vlc_session_required")
    return active[0]


def _read_database(path, *, deadline):
    """Project only fixed business columns; retain WAL visibility (no immutable=1)."""
    if time.monotonic() >= deadline:
        raise VlcReadError("vlc_read_deadline_expired")
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True, timeout=0)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            if hasattr(db, "setlimit"):
                db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024 * 1024)
            db.set_progress_handler(lambda: int(time.monotonic() >= deadline), 1000)
            allowed = {**{t: set(c) for t, c in COLUMNS.items()}, "Settings": {"db_model_version"}}

            def authorize(action, table, column, database, context):
                if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_TRANSACTION):
                    return sqlite3.SQLITE_OK
                if action == sqlite3.SQLITE_READ and table in allowed and column in allowed[table] and database == "main" and context is None:
                    return sqlite3.SQLITE_OK
                if action == sqlite3.SQLITE_FUNCTION and column == "substr":
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY

            db.set_authorizer(authorize)
            db.execute("BEGIN")
            version = db.execute('SELECT "Settings"."db_model_version" FROM "Settings" LIMIT 2').fetchall()
            if version != [(SCHEMA_VERSION,)] or type(version[0][0]) is not int:
                raise VlcReadError("unsupported_vlc_database_version")
            tables = {}
            for table, columns in COLUMNS.items():
                expressions = []
                for column in columns:
                    qualified = f'"{table}"."{column}"'
                    # Do not expose network URLs, which can contain credentials.
                    if column in {"mrl", "path"}:
                        expressions.append(f'CASE WHEN substr({qualified},1,8)=\'file:///\' THEN {qualified} ELSE NULL END')
                    else:
                        expressions.append(qualified)
                order = columns if table == "PlaylistMediaRelation" else columns[:1]
                sql = f'SELECT {",".join(expressions)} FROM "{table}" ORDER BY ' + ",".join(f'"{table}"."{c}"' for c in order)
                rows = db.execute(sql + f" LIMIT {MAX_ROWS + 1}").fetchall()
                tables[table] = [dict(zip(columns, row)) for row in rows]
            db.execute("COMMIT")
        _validate_tables(tables)
        return tables
    except (sqlite3.Error, OSError) as exc:
        raise VlcReadError("vlc_host_readonly_sql_failed") from exc


class VlcReader(FilesReader):
    """Fixed scoped stat/hash/copy operations; inherited shell output is bounded."""

    def _stat(self, absolute, *, private=False, optional=False):
        args = ["stat", "-c", "%f|%s|%Y|%Z|%i|%d|%h", "--", absolute]
        if optional:
            script = ("if [ -e " + shlex.quote(absolute) + " ] || [ -L " + shlex.quote(absolute)
                      + " ]; then " + shlex.join(args) + "; else printf 'ABSENT\\n'; fi")
            args = ["sh", "-c", script]
        if private:
            args = ["su", "0", *args]
        output = self._run(args, output_limit=512)
        if optional and output == b"ABSENT\n":
            return None
        match = re.fullmatch(rb"([0-9a-fA-F]+)\|(\d+)\|(-?\d+)\|(-?\d+)\|(\d+)\|(\d+)\|(\d+)\n", output)
        if not match:
            raise VlcReadError("invalid_vlc_file_stat")
        record = (int(match[1], 16), *(int(part) for part in match.groups()[1:]))
        if (not (stat.S_ISREG(record[0]) or stat.S_ISDIR(record[0]))
                or (stat.S_ISREG(record[0]) and (record[1] > MAX_BYTES or record[6] != 1))):
            raise VlcReadError("vlc_symlink_special_oversize_or_hardlinked_file")
        return record

    def _hash(self, absolute, *, private=False):
        args = ["sha256sum", "--", absolute]
        output = self._run((["su", "0"] if private else []) + args, output_limit=1024)
        suffix = b"  " + absolute.encode("utf-8") + b"\n"
        if not output.endswith(suffix) or len(output) != 64 + len(suffix):
            raise VlcReadError("invalid_vlc_file_hash")
        value = output[:64].decode("ascii", errors="strict")
        if HASH.fullmatch(value) is None:
            raise VlcReadError("invalid_vlc_file_hash")
        return value

    def database_fingerprint(self):
        journal = self._stat(DATABASE + "-journal", private=True, optional=True)
        if journal is not None and journal[1] != 0:
            raise VlcReadError("vlc_rollback_journal_not_supported")
        result = {}
        for key, path in (("db", DATABASE), ("wal", DATABASE + "-wal")):
            record = self._stat(path, private=True, optional=key == "wal")
            if record is None:
                result[key] = None
                continue
            if not stat.S_ISREG(record[0]) or (key == "db" and record[1] == 0):
                raise VlcReadError("invalid_vlc_database_file")
            digest = self._hash(path, private=True)
            if self._stat(path, private=True) != record:
                raise VlcReadError("vlc_evidence_changed_during_read")
            result[key] = {"bytes": record[1], "sha256": digest, "stat": record}
        return result

    def inventory(self):
        if self._run(["readlink", "-f", "/sdcard"], output_limit=128) != b"/storage/emulated/0\n":
            raise VlcReadError("unsupported_vlc_sdcard_alias")
        parent, root = self._stat("/sdcard/ResumeBench"), self._stat(self.root)
        if not stat.S_ISDIR(parent[0]) or not stat.S_ISDIR(root[0]):
            raise VlcReadError("invalid_vlc_task_root")
        paths, files, directories, metadata = self._paths(), {}, [], {}
        for relative in paths:
            absolute = self.root if relative == "." else self.root + "/" + relative
            record = self._stat(absolute)
            metadata[relative] = record
            if stat.S_ISDIR(record[0]):
                directories.append(relative)
            else:
                files[relative] = {"bytes": record[1], "sha256": self._hash(absolute)}
            if self._stat(absolute) != record:
                raise VlcReadError("vlc_evidence_changed_during_read")
        if (self._paths() != paths or self._stat(self.root) != root
                or self._stat("/sdcard/ResumeBench") != parent):
            raise VlcReadError("vlc_evidence_changed_during_read")
        _tree(directories, files)
        return {"root": self.root, "directories": directories, "files": files,
                "metadata": metadata, "parent_metadata": parent}

    def copy_database(self, directory, fingerprints):
        for key, path in (("db", DATABASE), ("wal", DATABASE + "-wal")):
            expected = fingerprints[key]
            if expected is None:
                continue
            data = self._run(["su", "0", "head", "-c", str(expected["bytes"] + 1), "--", path], output_limit=MAX_BYTES)
            if len(data) != expected["bytes"] or hashlib.sha256(data).hexdigest() != expected["sha256"]:
                raise VlcReadError("vlc_evidence_changed_during_read")
            (Path(directory) / ("vlc_media.db" if key == "db" else "vlc_media.db-wal")).write_bytes(data)

    def session(self, *, allow_missing=False):
        # Limit the command's output on the device. Parse in memory and retain
        # only VLC's small projection; other packages' raw metadata is discarded.
        command = "dumpsys media_session | head -c 1048577"
        output = self._run(["sh", "-c", command], output_limit=1024 * 1024)
        try:
            return parse_media_session(output.decode("utf-8", errors="strict"), allow_missing=allow_missing)
        except UnicodeError as exc:
            raise VlcReadError("invalid_vlc_media_session_encoding") from exc


def read_vlc_snapshot(adb_path, serial, task_id, *, deadline=None):
    started = datetime.now(timezone.utc).isoformat()
    report = {"operations": []}
    common = {"source": SOURCE, "package": PACKAGE, "task_id": task_id,
              "scope": SCOPE, "model_calls": 0, "query_started_at": started}
    try:
        _task_id(task_id)
        now = time.monotonic()
        deadline = now + 120 if deadline is None else deadline
        if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= now:
            raise VlcReadError("invalid_or_expired_vlc_read_deadline")
        reader = VlcReader(adb_path, serial, f"/sdcard/ResumeBench/{task_id}", deadline=deadline, report=report)
        for attempt in range(1, MAX_ATTEMPTS + 1):
            try:
                session_before = (reader.session(allow_missing=True) if task_id == 2030 else
                                  reader.session() if task_id in PLAYBACK_TASKS else None)
                before = reader.database_fingerprint()
                if task_id == 2030:
                    from . import vlc_subtitle_reader as subtitles
                    subtitle_before = subtitles.fingerprint(reader)
                files_before = reader.inventory()
                with tempfile.TemporaryDirectory(prefix="resumebench-vlc-") as directory:
                    reader.copy_database(directory, before)
                    tables = _read_database(Path(directory) / "vlc_media.db", deadline=deadline)
                    if task_id == 2030:
                        subtitle_bindings = subtitles.read_copy(reader, directory, subtitle_before)
                files_after = reader.inventory()
                after = reader.database_fingerprint()
                subtitle_after = subtitles.fingerprint(reader) if task_id == 2030 else None
                session_after = (reader.session(allow_missing=True) if task_id == 2030 else
                                 reader.session() if task_id in PLAYBACK_TASKS else None)
                if (before != after or files_before != files_after or session_before != session_after
                        or (task_id == 2030 and subtitle_before != subtitle_after)):
                    raise VlcReadError("vlc_evidence_changed_during_read")
                if time.monotonic() >= deadline:
                    raise VlcReadError("vlc_read_deadline_expired")
                snapshot = {**common, "status": "ok", "schema_version": SCHEMA_VERSION,
                            "consistency": CONSISTENCY, "tables": tables,
                            "files": {k: files_before[k] for k in ("root", "directories", "files")},
                            "database_copy": {**{k: None if v is None else {f: v[f] for f in ("bytes", "sha256")}
                                                for k, v in before.items()}, "attempts": attempt},
                            "query_finished_at": datetime.now(timezone.utc).isoformat(), "operations": report["operations"]}
                if task_id in PLAYBACK_TASKS | {2030}:
                    snapshot["session"] = session_before
                    snapshot["session_consistency"] = SESSION_CONSISTENCY
                if task_id == 2030:
                    snapshot["subtitle_bindings"] = subtitle_bindings
                    snapshot["subtitle_consistency"] = subtitles.CONSISTENCY
                    snapshot["subtitle_database_copy"] = {key: None if value is None else
                        {field: value[field] for field in ("bytes", "sha256")}
                        for key, value in subtitle_before.items()}
                validate_vlc_snapshot(snapshot, task_id)
                return snapshot
            except VlcReadError as exc:
                if str(exc) != "vlc_evidence_changed_during_read" or attempt == MAX_ATTEMPTS:
                    raise
        raise VlcReadError("vlc_stable_copy_unavailable")
    except Exception as exc:
        return {**common, "status": "error", "reason": str(exc), "error_type": type(exc).__name__,
                "query_finished_at": datetime.now(timezone.utc).isoformat(), "operations": report["operations"]}


def _media_binding(tables, media_id):
    media = next((r for r in tables["Media"] if r["id_media"] == media_id), None)
    files = [r for r in tables["File"] if r["media_id"] == media_id]
    if media is None or len(files) != 1:
        return None
    file = files[0]
    folder = next((r for r in tables["Folder"] if r["id_folder"] == file["folder_id"]), None)
    device = next((r for r in tables["Device"] if r["id_device"] == media["device_id"]), None)
    if (file["mrl"] is None or folder is None or folder["path"] is None or device is None
            or file["is_network"] or file["is_removable"] or file["is_external"]
            or file["playlist_id"] is not None or file["type"] != 1
            or media["is_present"] != 1 or media["folder_id"] != file["folder_id"]
            or folder["device_id"] != media["device_id"] or folder["is_banned"] or folder["is_removable"]
            or device["is_present"] != 1 or device["is_network"] or device["is_removable"]
            or device["scheme"] != "file://" or device["uuid"] != "main-storage"
            or file["mrl"].rsplit("/", 1)[0] + "/" != folder["path"]):
        return None
    return {"media": media, "file": file, "folder": folder, "device": device}


def _owned_media(tables, task_id):
    owned = {}
    for name, spec in FILE_SPECS[task_id].items():
        if task_id == 2030 and name.endswith(".srt"):
            continue
        mrl = f"file:///storage/emulated/0/ResumeBench/{task_id}/{name}"
        files = [row for row in tables["File"] if row["mrl"] == mrl]
        if len(files) != 1:
            return None
        binding = _media_binding(tables, files[0]["media_id"])
        expected_type = 1 if task_id == 2030 else 2
        if binding is None or binding["file"]["size"] != spec["bytes"] or binding["media"]["type"] != expected_type:
            return None
        owned[name] = binding
    if len({r["media"]["id_media"] for r in owned.values()}) != len(owned):
        return None
    return owned


def _playlist(tables, name, expected_ids):
    playlists = [r for r in tables["Playlist"] if r["name"] == name]
    if len(playlists) != 1:
        return False
    members = [r for r in tables["PlaylistMediaRelation"] if r["playlist_id"] == playlists[0]["id_playlist"]]
    return (sorted(r["media_id"] for r in members) == sorted(expected_ids)
            and len({r["position"] for r in members}) == len(members))


def _initial_conditions(snapshot):
    tables = snapshot["tables"]
    owned = _owned_media(tables, 2024)
    return [
        ("exact_task_source_file_inventory", snapshot["files"]["directories"] == ["."] and snapshot["files"]["files"] == FILE_SPECS[2024]),
        ("source_media_bound_to_local_library", owned is not None),
        ("target_playlist_absent", not any(r["name"] == TARGET_PLAYLIST for r in tables["Playlist"])),
        ("protected_keep_playlist", owned is not None and _playlist(tables, KEEP_PLAYLIST, [owned["keep.wav"]["media"]["id_media"]])),
        ("all_playlist_members_have_verifiable_local_bindings", all(_media_binding(tables, r["media_id"]) is not None for r in tables["PlaylistMediaRelation"])),
    ]


def _protected_playlists(tables, *, all_playlists=False):
    lists = [r for r in tables["Playlist"] if all_playlists or r["name"] != TARGET_PLAYLIST]
    ids = {r["id_playlist"] for r in lists}
    members = [r for r in tables["PlaylistMediaRelation"] if r["playlist_id"] in ids]
    return {"playlists": lists, "members": members,
            "bindings": {r["media_id"]: _media_binding(tables, r["media_id"]) for r in members}}


def _lesson_private_conditions(snapshot):
    task_id = snapshot["task_id"]
    name = playback_parameters(task_id)["media_filename"]
    tables, session = snapshot["tables"], snapshot["session"]
    owned = _owned_media(tables, task_id)
    named = [r for r in tables["Media"] if r["title"] == name]
    return [
        ("exact_task_source_file_inventory", snapshot["files"]["directories"] == ["."]
         and snapshot["files"]["files"] == FILE_SPECS[task_id]),
        ("unique_lesson_title_bound_to_owned_local_file", owned is not None and len(named) == 1
         and named[0]["id_media"] == owned[name]["media"]["id_media"]),
        ("active_lesson_media_session_paused", session["state"] == 2 and session["title"] == name),
        ("all_playlist_members_have_verifiable_local_bindings", all(
         _media_binding(tables, r["media_id"]) is not None for r in tables["PlaylistMediaRelation"])),
    ]


def _lesson_ui_conditions(state, *, initial, task_id=2025):
    xml = state.get("xml") if isinstance(state, dict) else None
    if (not isinstance(xml, str) or len(xml.encode("utf-8")) > 1024 * 1024
            or "<!DOCTYPE" in xml or "<!ENTITY" in xml):
        raise VlcEvidenceError("missing_or_invalid_vlc_current_ui_xml")
    try:
        tree = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise VlcEvidenceError("invalid_vlc_current_ui_xml") from exc
    if tree.tag != "hierarchy" or len(list(tree.iter())) > 8192:
        raise VlcEvidenceError("invalid_vlc_current_ui_hierarchy")

    def visible(node):
        bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
        return (node.get("package") == PACKAGE and node.get("displayed", "true") == "true"
                and node.get("enabled", "true") == "true" and bounds is not None
                and int(bounds[3]) > int(bounds[1]) and int(bounds[4]) > int(bounds[2]))

    nodes = [n for n in tree.iter("node") if visible(n)]
    panels = [n for n in nodes if n.get("resource-id") == PACKAGE + ":id/playback_speed_value"]
    players = [n for n in nodes if n.get("resource-id") == PACKAGE + ":id/audio_player"]
    descendants = [n for n in players[0].iter("node") if visible(n)] if len(players) == 1 else []

    def matches(name):
        return [n for n in descendants if n.get("resource-id") == PACKAGE + ":id/" + name]

    button, title, speed = matches("play_pause"), matches("audio_media_switcher"), matches("playback_speed_quick_action")
    advanced = [n for n in nodes if n.get("resource-id") == PACKAGE + ":id/options_list"]
    # Unlike the speed panel, this calibrated menu leaves the actual lesson
    # identity, pause button and normal-speed state visible in the full player.
    # Only initial replay evidence permits it; baseline ui_check and goal do not.
    advanced_speed = [n for n in advanced[0].iter("node") if visible(n)
                      and n.get("resource-id") == PACKAGE + ":id/option_title"
                      and n.get("text") == "Playback speed"] if len(advanced) == 1 else []
    allowed_advanced = initial and len(advanced) == 1 and len(advanced_speed) == 1
    has_panel = bool(panels) or (bool(advanced) and not allowed_advanced)
    description = player_description(task_id)
    return [
        ("current_lesson_player_identity_available" if initial else "current_full_audio_player_visible",
         len(players) == 1 and len(button) == 1 and not has_panel),
        ("current_audio_player_is_lesson", len(title) == 1 and title[0].get("content-desc") == description),
        ("current_audio_player_paused", len(button) == 1 and button[0].get("content-desc") == "Play"),
        ("current_audio_player_normal_speed" if initial else "current_audio_player_speed_1_25_visible",
         (not speed or (len(speed) == 1 and speed[0].get("text") in {"1.0x", "1.00x"})) if initial
         else len(speed) == 1 and speed[0].get("text") == playback_parameters(task_id)["target_speed"]),
    ]


def _evaluate_lesson(rule, state, snapshot):
    conditions = _lesson_private_conditions(snapshot) + _lesson_ui_conditions(state, initial=rule["kind"] == "initial", task_id=rule["task_id"])
    if rule["kind"] == "goal":
        initial = validate_vlc_snapshot(state.get("initial_vlc_snapshot"), rule["task_id"])
        if not all(passed for _, passed in _lesson_private_conditions(initial)):
            raise VlcEvidenceError("vlc_initial_contract_not_satisfied")
        conditions += [
            ("all_initial_playlists_and_members_preserved", _protected_playlists(snapshot["tables"], all_playlists=True)
             == _protected_playlists(initial["tables"], all_playlists=True)),
            ("all_task_owned_source_files_preserved", snapshot["files"] == initial["files"]),
        ]
    return {"source": SOURCE, "status": "true" if all(p for _, p in conditions) else "false",
            "conditions": [{"name": name, "status": "true" if passed else "false"} for name, passed in conditions]}


def evaluate_vlc(rule, state):
    """Return true/false; missing or malformed private/current-UI evidence is an error."""
    validate_vlc_rule(rule)
    snapshot = validate_vlc_snapshot(state.get("vlc_snapshot") if isinstance(state, dict) else None, rule["task_id"])
    if rule["task_id"] in COLLECTION_TASKS:
        from resumebench.evaluation.apps.vlc_collections import evaluate_collections
        return evaluate_collections(rule, state, snapshot)
    if rule["task_id"] == 2030:
        from resumebench.evaluation.apps.vlc_subtitles import evaluate_subtitles
        return evaluate_subtitles(rule, state, snapshot)
    if rule["task_id"] in PLAYBACK_TASKS:
        return _evaluate_lesson(rule, state, snapshot)
    if rule["kind"] == "initial":
        conditions = _initial_conditions(snapshot)
    else:
        tables = snapshot["tables"]
        owned = _owned_media(tables, 2024)
        conditions = [
            ("exact_task_source_file_inventory", snapshot["files"]["directories"] == ["."] and snapshot["files"]["files"] == FILE_SPECS[2024]),
            ("source_media_bound_to_local_library", owned is not None),
            ("target_contains_a_and_b_once", owned is not None and _playlist(tables, TARGET_PLAYLIST,
              [owned[name]["media"]["id_media"] for name in ("track_a.wav", "track_b.wav")])),
            ("protected_keep_playlist", owned is not None and _playlist(tables, KEEP_PLAYLIST,
              [owned["keep.wav"]["media"]["id_media"]])),
            ("all_playlist_members_have_verifiable_local_bindings", all(
              _media_binding(tables, r["media_id"]) is not None for r in tables["PlaylistMediaRelation"])),
        ]
        if rule["kind"] == "goal":
            initial = validate_vlc_snapshot(state.get("initial_vlc_snapshot"), 2024)
            if not all(passed for _, passed in _initial_conditions(initial)):
                raise VlcEvidenceError("vlc_initial_contract_not_satisfied")
            conditions += [
                ("all_initial_non_target_playlists_and_members_preserved", _protected_playlists(tables) == _protected_playlists(initial["tables"])),
                ("all_task_owned_source_files_preserved", snapshot["files"] == initial["files"]),
            ]
    rendered = [{"name": name, "status": "true" if passed else "false"} for name, passed in conditions]
    return {"source": SOURCE, "status": "true" if all(p for _, p in conditions) else "false", "conditions": rendered}
