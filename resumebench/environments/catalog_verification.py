"""Read-only business checks for the ten-App public emulator baseline.

These checks validate an explicitly calibrated empty public workspace. They do
not adopt the current device as a baseline, remove data, or repair preferences.
Task-specific fixtures are created only after this verification succeeds.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
import math
from pathlib import Path
import re
import shlex
import tempfile
import time
import xml.etree.ElementTree as ET


class CatalogVerificationError(RuntimeError):
    pass


PROXY_PROBE = ('rb_proxy=$(settings get global http_proxy); '
               'case "$rb_proxy" in ""|null|:0) printf disabled ;; *) printf configured ;; esac')
GALLERY_SCHEMA = {
    "media": [("id", "INTEGER", 0, 1), ("filename", "TEXT", 1, 0), ("full_path", "TEXT", 1, 0),
              ("parent_path", "TEXT", 1, 0), ("last_modified", "INTEGER", 1, 0),
              ("date_taken", "INTEGER", 1, 0), ("size", "INTEGER", 1, 0), ("type", "INTEGER", 1, 0),
              ("video_duration", "INTEGER", 1, 0), ("is_favorite", "INTEGER", 1, 0),
              ("deleted_ts", "INTEGER", 1, 0), ("media_store_id", "INTEGER", 1, 0)],
    "favorites": [("id", "INTEGER", 0, 1), ("full_path", "TEXT", 1, 0),
                  ("filename", "TEXT", 1, 0), ("parent_path", "TEXT", 1, 0)],
}


def _require(condition, message):
    if not condition:
        raise CatalogVerificationError(message)


def _user_runtime_permissions(package_dump):
    """Locate User 0's permission block, including Android shared-UID Apps.

    Maps prints several other 'User 0' sections before its SharedUser runtime
    permissions. Do not infer nesting from a fixed two-space indentation.
    """
    lines, sections = package_dump.splitlines(), []
    for index, line in enumerate(lines):
        match = re.fullmatch(r"([ \t]*)User 0:.*", line)
        if not match:
            continue
        indent, block = len(match[1]), []
        for following in lines[index + 1:]:
            if following.strip() and len(following) - len(following.lstrip()) <= indent:
                break
            block.append(following)
        value = "\n".join(block)
        if "runtime permissions:" in value:
            sections.append(value.split("runtime permissions:", 1)[1])
    _require(len(sections) == 1, "Maps User 0 runtime permissions are unavailable or ambiguous")
    return sections[0]


def verify_environment(controller):
    """Read normalized time/network/location without correcting a mismatch."""
    from resumebench.environments.baseline import CATALOG_VERIFICATION
    policy = getattr(controller, "profile_contract", {}).get("verification", CATALOG_VERIFICATION)["time_policy"]
    _require(isinstance(policy, dict) and policy["kind"] in {"fixed_before_trial", "host_before_trial"},
             "Catalog requires a declared verification clock contract")
    result = {}
    for name in ("auto_time", "auto_time_zone"):
        actual = controller.shell("settings", "get", "global", name, timeout=15)
        _require(actual == str(policy[name]), "Catalog time setting differs: " + name)
        result[name] = int(actual)
    actual = controller.shell("date", "+%s", timeout=15)
    _require(re.fullmatch(r"[0-9]{10,11}", actual), "Catalog wall-clock evidence is invalid")
    host_clock = policy["kind"] == "host_before_trial"
    target = time.time() if host_clock else datetime.fromisoformat(policy["utc"].replace("Z", "+00:00")).timestamp()
    anchor = None if host_clock else getattr(controller, "environment_normalized_monotonic", None)
    if anchor is not None:
        elapsed = time.monotonic() - anchor
        _require(type(anchor) in (int, float) and math.isfinite(anchor) and 0 <= elapsed <= 3600
                 and getattr(controller, "environment_normalized_epoch", None) == target,
                 "Catalog normalized time anchor is unavailable or stale")
        target += elapsed
    delta = int(actual) - target
    _require(abs(delta) <= policy["tolerance_seconds"], "Catalog device date is outside the fixed-date tolerance")
    result.update(utc=datetime.fromtimestamp(target, timezone.utc).isoformat() if host_clock else policy["utc"],
                  observed_epoch=int(actual), delta_seconds=delta)
    # Proxy is diagnostic only; this checker neither changes it nor requires a
    # third-party route. Do not persist a possible credential-bearing value.
    proxy = controller.shell("sh", "-c", PROXY_PROBE, timeout=15)
    _require(proxy in ("disabled", "configured"), "Catalog proxy diagnostic is unavailable")
    result["network_proxy_configured"] = proxy == "configured"
    mode = controller.shell("settings", "get", "secure", "location_mode", timeout=15)
    _require(mode == "3", "Catalog device high-accuracy location is disabled")
    package = "com.google.android.apps.maps"
    permissions = controller.shell("dumpsys", "package", package, timeout=30)
    runtime = _user_runtime_permissions(permissions)
    for permission in ("ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION"):
        matches = re.findall(r"(?m)^\s+android\.permission\." + permission + r": granted=(true|false)\b", runtime)
        _require(matches == ["true"], "Maps location permission is missing or denied: " + permission)
    appop = controller.shell("cmd", "appops", "get", package, "FINE_LOCATION", timeout=15)
    _require(re.findall(r"(?m)^\s*FINE_LOCATION:\s*(allow|foreground)\b", appop) in (["allow"], ["foreground"]),
             "Maps fine-location AppOp is not allowed")
    result["maps_location_access"] = {"location_mode": 3, "fine_granted": True, "coarse_granted": True}
    target_location = CATALOG_VERIFICATION["maps"]["location"]
    dump = controller.shell("dumpsys", "location", timeout=30)
    records = re.findall(r"last location=Location\[(gps|fused)\s+(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)", dump)
    _require(records, "Catalog GPS/fused location evidence is unavailable")
    locations = []
    for provider, lat, lon in records:
        lat, lon = float(lat), float(lon)
        _require(-90 <= lat <= 90 and -180 <= lon <= 180, "Invalid catalog location coordinates")
        a, b = math.radians(lat), math.radians(target_location["latitude"])
        dlon = math.radians(lon - target_location["longitude"])
        haversine = math.sin((a-b)/2)**2 + math.cos(a)*math.cos(b)*math.sin(dlon/2)**2
        distance = 2 * 6371000 * math.asin(math.sqrt(min(1, max(0, haversine))))
        _require(distance <= target_location["tolerance_m"], "Catalog " + provider + " location differs")
        locations.append({"provider": provider, "latitude": lat, "longitude": lon, "distance_m": distance})
    result["location"] = locations
    return result


def assert_calendar_empty(snapshot):
    from scripts.calendar.calendar_fixture import (
        ExpectedEvent, assert_owned_fixture,
    )
    _require(snapshot.get("status") == "ok", "Calendar provider evidence is unavailable")
    calendar, event = assert_owned_fixture(snapshot, ExpectedEvent.from_local(), allow_empty_calendar=True)
    _require(event is None and snapshot.get("event_count") == 0,
             "Calendar public baseline contains an event or tombstone")
    return {"calendar": "absent" if calendar is None else "single_owned", "events": 0}


def assert_tasks_empty(snapshot):
    from resumebench.evaluation.apps.tasks_evidence import validate_snapshot
    tables = validate_snapshot(snapshot)
    # All user-created and task-child tables must be empty. Only the built-in
    # local account/list may survive first-use initialization.
    for table, rows in tables.items():
        if table not in {"caldav_accounts", "caldav_lists"}:
            _require(rows == [], "Tasks public baseline contains business rows: " + table)
    accounts = tables["caldav_accounts"]
    _require(len(accounts) == 1, "Tasks requires exactly one built-in local account")
    account = accounts[0]
    _require(account["cda_id"] == 1 and account["cda_uuid"] == "local" and account["cda_account_type"] == 2
             and account["cda_password"] == 0
             and account["cda_collapsed"] == 0 and account["cda_server_type"] == -1
             and all(account[key] == "" for key in ("cda_name", "cda_url", "cda_username", "cda_error")),
             "Tasks local account differs or a remote account is configured")
    lists = tables["caldav_lists"]
    _require(len(lists) == 1, "Tasks requires exactly one built-in Default list")
    row = lists[0]
    expected = {"cdl_id": 1, "cdl_account": "local", "cdl_name": "Default list", "cdl_color": 0,
                "cdl_ctag": None, "cdl_url": "", "cdl_icon": -1, "cdl_order": -1,
                "cdl_access": 0, "cdl_last_sync": 0}
    _require(all(row[key] == value for key, value in expected.items())
             and isinstance(row["cdl_uuid"], str) and re.fullmatch(r"[1-9][0-9]{0,18}", row["cdl_uuid"]),
             "Tasks contains a non-default list or altered local list")
    return {"tasks": 0, "local_accounts": 1, "builtin_lists": len(lists)}


def assert_wikipedia_empty(snapshot):
    from resumebench.evaluation.apps.wikipedia_evidence import validate_wikipedia_snapshot
    tables = validate_wikipedia_snapshot(snapshot)
    _require(tables["ReadingListPage"] == [], "Wikipedia contains saved or queued-deletion pages")
    rows = tables["ReadingList"]
    _require(len(rows) == 1, "Wikipedia requires exactly its one built-in reading list")
    row = rows[0]
    _require(row["id"] == 1 and row["listTitle"] == ""
             and row["description"] == "Default collection for your saved articles"
             and row["remoteId"] == 0 and row["sizeBytes"] == 0,
             "Wikipedia default list identity, description, size or remote binding differs")
    return {"default_lists": 1, "pages": 0}


def assert_vlc_stopped(output):
    """Validate the complete dumpsys framing while retaining no other App data."""
    _require(isinstance(output, str) and len(output.encode()) <= 1024 * 1024
             and output.startswith("MEDIA SESSION SERVICE (dumpsys media_session)\n")
             and "\nMedia session config:\n" in output
             and re.search(r"\n  media_session_callback_fgs_while_in_use_temp_allow_duration_ms: "
                           r"\[cur: \d+, def: \d+\]\s*\Z", output),
             "VLC playback evidence is incomplete or malformed")
    lines, count = output.splitlines(), 0
    for index, line in enumerate(lines):
        if line.strip() != "package=org.videolan.vlc":
            continue
        count += 1
        indent = len(line) - len(line.lstrip(" "))
        _require(indent >= 2, "VLC session indentation is malformed")
        fields = {"active": [], "state": []}
        for following in lines[index + 1:]:
            if following.strip() and len(following) - len(following.lstrip(" ")) < indent:
                break
            if not following.startswith(" " * indent) or following.startswith(" " * (indent + 1)):
                continue
            for key in fields:
                if following.strip().startswith(key + "="):
                    fields[key].append(following.strip()[len(key) + 1:])
        _require(fields["active"] in (["true"], ["false"]), "VLC session active flag is ambiguous")
        if fields["active"] == ["true"]:
            _require(len(fields["state"]) == 1
                     and re.match(r"PlaybackState \{state=[01],", fields["state"][0]),
                     "VLC public baseline still has an active or paused media item")
    return {"playback": "stopped", "session_records": count}


def storage_empty(controller, *, private=False):
    """Check mounted storage and every owned ancestor, without creating a path."""
    root = ("/data/user/0/org.fossify.gallery/files/storage"
            if private else "/sdcard/ResumeBench")
    paths = (["/data/user/0/org.fossify.gallery/files", root]
             if private else [root])
    prefix = "" if private else r'''[ "$(readlink -f /sdcard)" = /storage/emulated/0 ]
rb_mounted=0
while read -r rb_source rb_mount rb_type rb_options rb_rest; do
    case "$rb_mount:$rb_type" in
        /storage/emulated:fuse|/storage/emulated/0:fuse|/storage/emulated:sdcardfs|/storage/emulated/0:sdcardfs) rb_mounted=1 ;;
    esac
done < /proc/mounts
[ "$rb_mounted" = 1 ]
[ -d /sdcard ] && [ -r /sdcard ] && [ -x /sdcard ]
ls -A /sdcard > /dev/null
'''
    script = "set -eu\n" + prefix + "for rb_path in " + shlex.join(paths) + r'''; do
    [ ! -L "$rb_path" ]
    if [ -e "$rb_path" ]; then
        [ -d "$rb_path" ] && [ -r "$rb_path" ] && [ -x "$rb_path" ]
        ls -A "$rb_path" > /dev/null
    else
        printf 'RB_CATALOG_STORAGE_V1:absent\n'
        exit 0
    fi
done
for rb_item in "$rb_path"/* "$rb_path"/.[!.]* "$rb_path"/..?*; do
    if [ -e "$rb_item" ] || [ -L "$rb_item" ]; then
        printf 'RB_CATALOG_STORAGE_V1:nonempty\n'
        exit 0
    fi
done
printf 'RB_CATALOG_STORAGE_V1:empty\n'
'''
    args = (["su", "0"] if private else []) + ["sh", "-c", script]
    value = controller.shell(*args, timeout=30)
    _require(value in {"RB_CATALOG_STORAGE_V1:absent", "RB_CATALOG_STORAGE_V1:empty"},
             ("Gallery recycle storage" if private else "Shared ResumeBench storage")
             + " is nonempty, unavailable or not an ordinary directory")
    return {"root": root, "state": value.rsplit(":", 1)[1], "symlinks_rejected": True}


def read_vlc_catalog_snapshot(controller):
    """Use VLC's production DB/WAL copy reader, not Android's older sqlite3.

    The schema-38 trigger uses UPDATE ... FROM, which API 31's system SQLite
    cannot parse. The existing host reader opens the immutable copy read-only
    and verifies schema, columns and relationships without executing triggers.
    """
    from resumebench.evaluation.apps.vlc_evidence import VlcReader, VlcReadError, _read_database, DATABASE
    deadline = time.monotonic() + 90
    reader = VlcReader(controller.adb_path, controller.serial, "/sdcard/ResumeBench/2024", deadline=deadline)
    for attempt in range(1, 4):
        if time.monotonic() >= deadline:
            raise VlcReadError("vlc_read_deadline_expired")
        try:
            before = reader.database_fingerprint()
            with tempfile.TemporaryDirectory(prefix="resumebench-catalog-vlc-") as temporary:
                reader.copy_database(temporary, before)
                tables = _read_database(Path(temporary) / "vlc_media.db", deadline=deadline)
            if reader.database_fingerprint() != before:
                continue
        except VlcReadError as exc:
            # Startup can checkpoint the DB/WAL during the copy itself. Retry
            # only that observed race, using the same bounded read deadline.
            if str(exc) != "vlc_evidence_changed_during_read" or attempt == 3:
                raise
            continue
        if time.monotonic() >= deadline:
            raise VlcReadError("vlc_read_deadline_expired")
        counts = {table: len(tables[table]) for table in ("Playlist", "PlaylistMediaRelation", "Media", "File")}
        return {"status": "ok", "source": "android_vlc", "scope": "all_vlc_playlists_and_media_inventory",
                "tables": tables, "database": DATABASE, "schema_version": 38, "counts": counts,
                "database_copy": before, "attempts": attempt,
                "consistency": "matching_db_wal_fingerprints_around_host_readonly_transaction"}
    raise CatalogVerificationError("VLC database kept changing during public baseline verification")


def vlc_database_empty(controller):
    snapshot = read_vlc_catalog_snapshot(controller)
    _require(not any(snapshot["counts"].values()),
             "VLC public database contains playlist/media rows: " + str(snapshot["counts"]))
    return {key: value for key, value in snapshot.items() if key != "tables"}


def database_empty(controller, kind):
    """Fixed table counts in one read-only transaction; absent DB is an error."""
    if kind == "vlc":
        return vlc_database_empty(controller)
    definitions = {
        "gallery": ("/data/user/0/org.fossify.gallery/databases/gallery.db", ("media", "favorites"), 10),
    }
    _require(kind in definitions, "Unsupported public database inventory")
    database, tables, version = definitions[kind]
    sql = ["PRAGMA query_only=ON;", "BEGIN;"]
    sql.append("SELECT 'VERSION|'||user_version FROM pragma_user_version;")
    for table in tables:
        sql.append(f"SELECT 'COLUMN|{table}|'||cid||'|'||name||'|'||upper(type)||'|'||\"notnull\"||'|'||pk "
                   f"FROM pragma_table_info('{table}') ORDER BY cid;")
    for table in tables:
        sql.append(f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";")
    sql += ["SELECT 'END|CATALOG';", "COMMIT;"]
    output = controller.shell("su", "0", "/system/bin/sqlite3", "-readonly", database, "\n".join(sql), timeout=30)
    expected = ["VERSION|" + str(version)]
    if kind == "gallery":
        expected += ["COLUMN|" + table + "|" + str(index) + "|" + "|".join(map(str, column))
                     for table, columns in GALLERY_SCHEMA.items() for index, column in enumerate(columns)]
    expected += ["TABLE|" + table + "|0" for table in tables] + ["END|CATALOG"]
    _require(output.splitlines() == expected,
             kind + " public database is not empty, has an unsupported version, or is unreadable")
    return {"database": database, "counts": {table: 0 for table in tables}}


def ui_ready(state, kind):
    """Require calibrated landing controls, never just the process/package."""
    if kind == "calendar":
        from scripts.calendar.prepare_calendar_2003 import inspect_home
        inspect_home(state)
        return True
    if kind == "maps":
        from resumebench.evaluation.apps.maps_preferences import classify_maps_page
        return classify_maps_page(state)["page"] == "home"
    rules = {
        "tasks": ("org.tasks", ["task_list_coordinator", "fab", "menu_search"]),
        "filemanager": ("org.fossify.filemanager", ["breadcrumbs", "items_list", "top_toolbar_search"]),
        "gallery": ("org.fossify.gallery", ["top_toolbar_search"]),
        "vlc": ("org.videolan.vlc", ["nav_audio", "nav_playlists"]),
        "wikipedia": ("org.wikipedia", ["nav_tab_home", "nav_tab_reading_lists", "nav_tab_search"]),
    }
    package, required = rules[kind]
    tree = ET.fromstring(state["xml"])
    nodes = list(tree.iter("node"))
    _require(nodes and state.get("activity") and all(activity.startswith(package + "/")
             for activity in state["activity"]), kind + " landing activity is unavailable")
    _require(all(not n.get("package") or n.get("package") == package for n in nodes),
             kind + " has a foreign window or permission dialog")
    _require(not any(n.get("resource-id") in {"android:id/parentPanel", package + ":id/parentPanel"}
                     for n in nodes), kind + " has an open dialog")
    if kind == "gallery":
        def count(name, text=None):
            return sum(n.get("resource-id") == package + ":id/" + name
                       and (text is None or n.get("text") == text) for n in nodes)
        # Gallery 1.13.1 does not expose directories_grid at all while its
        # library is empty (device setup/gallery-agent-01). Validate that exact
        # public empty-page variant rather than requiring a populated library.
        empty_page = (count("directories_empty_placeholder", "No media files have been found. You can solve it by adding the folders containing media files manually.") == 1
                      and count("directories_empty_placeholder_2", "Add folder") == 1)
        if (state["activity"] != [package + "/" + package + ".activities.MainActivity"]
                or count("top_toolbar_search", "Search folders") != 1
                or not (count("directories_grid") == 1 or empty_page)):
            return False
    return all(sum(n.get("resource-id") == package + ":id/" + name for n in nodes) == 1
               for name in required)


def verify_catalog(controller, directory, device):
    """Called within the fresh snapshot-verification session; no model calls."""
    from resumebench.evaluation.apps.calendar_provider import read_calendar_snapshot
    from resumebench.evaluation.apps.tasks_evidence import read_tasks_snapshot
    from resumebench.evaluation.apps.wikipedia_evidence import read_wikipedia_snapshot
    from resumebench.evaluation.apps.maps_preferences import read_maps_preferences
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    report = {"scope": "catalog_public_business_baseline", "passed": False, "model_calls": 0,
              "checks": {}, "evidence": {}}

    def retain(name, value):
        path = directory / (name + ".json")
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        report["evidence"][name] = str(path)
        return value

    try:
        report["checks"]["environment"] = verify_environment(controller)
        report["checks"]["shared_storage"] = storage_empty(controller)
        report["checks"]["gallery_recycle"] = storage_empty(controller, private=True)
        for label, reader, validate in (
            ("calendar", lambda: read_calendar_snapshot(controller.adb_path, controller.serial,
                 deadline=time.monotonic() + 60), assert_calendar_empty),
            ("tasks", lambda: read_tasks_snapshot(controller.adb_path, controller.serial,
                 deadline=time.monotonic() + 60), assert_tasks_empty),
            ("wikipedia", lambda: read_wikipedia_snapshot(controller.adb_path, controller.serial, 2026,
                 deadline=time.monotonic() + 60), assert_wikipedia_empty),
        ):
            report["checks"][label] = validate(retain(label, reader()))
        for kind in ("gallery", "vlc"):
            report["checks"][kind + "_database"] = database_empty(controller, kind)
        media = controller.shell("dumpsys", "media_session", timeout=30)
        report["checks"]["vlc_playback"] = assert_vlc_stopped(media)
        permission = controller.shell("cmd", "appops", "get", "org.fossify.filemanager",
                                      "MANAGE_EXTERNAL_STORAGE", timeout=30)
        _require(re.search(r"\bMANAGE_EXTERNAL_STORAGE:\s*allow\b", permission),
                 "File Manager lacks all-files management permission")
        report["checks"]["filemanager_permission"] = "allow"
        packages = {"maps": "com.google.android.apps.maps", "calendar": "com.google.android.calendar",
                    "tasks": "org.tasks", "filemanager": "org.fossify.filemanager",
                    "gallery": "org.fossify.gallery", "vlc": "org.videolan.vlc", "wikipedia": "org.wikipedia"}
        for kind, package in packages.items():
            device.execute_control({"op": "activate_app", "package": package}, deadline=time.monotonic() + 45)
            deadline, count, failure = time.monotonic() + 30, 0, None
            while time.monotonic() < deadline:
                count += 1
                state = device.capture(directory / f"ui-{kind}-{count:03d}", deadline=deadline)
                try:
                    if ui_ready(state, kind):
                        break
                except (ValueError, RuntimeError) as exc:
                    failure = str(exc)
                time.sleep(.25)
            else:
                raise CatalogVerificationError(kind + " first-use/landing verification failed: " + str(failure))
            report["checks"][kind + "_ready"] = True
            if kind in ("gallery", "vlc"):
                report["checks"][kind + "_database_after_activation"] = database_empty(controller, kind)
            if kind == "maps":
                units = retain("maps-preferences", read_maps_preferences(device, directory / "maps-units",
                                deadline=time.monotonic() + 90))
                _require(units.get("status") == "ok" and units.get("restored") is True
                         and units.get("distance_units") == "miles" and units.get("original_page") == "home",
                         "Maps public baseline is not a signed-out Miles homepage")
                report["checks"]["maps_units"] = "miles"
        # Launching media Apps can start asynchronous indexing. Recheck after
        # all landing-page work, including the final Wikipedia activation.
        for kind in ("gallery", "vlc"):
            report["checks"][kind + "_database_final"] = database_empty(controller, kind)
        report["checks"]["gallery_recycle_final"] = storage_empty(controller, private=True)
        report["checks"]["shared_storage_final"] = storage_empty(controller)
        report["checks"]["vlc_playback_final"] = assert_vlc_stopped(controller.shell("dumpsys", "media_session", timeout=30))
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise CatalogVerificationError("Catalog business verification failed: " + str(exc)) from exc
    finally:
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    return report
