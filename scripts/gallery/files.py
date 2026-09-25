"""Manifest-bound external preparation of synthetic Gallery PNGs.

Only declared fixture roots, their mirrored private recycle storage and scoped
Gallery cache rows are mutable. This prepares original live images; G1 deletion
into the recycle bin must subsequently happen through the real Gallery UI.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
import stat
import subprocess
import tempfile
import time

from resumebench.evaluation.apps.gallery_evidence import GalleryReader, PACKAGE, DATABASE
from scripts.gallery.fixtures import (assets, allowed_assets, DIRECTORIES, TASK_IDS,
    RENAME_TASK_IDS, FAVORITE_TASK_IDS, RESTORE_TASK_IDS, TRASH_TASK_IDS)

# Original restore/rotate manifests retain their v1 compatibility contract.
STRICT_TASK_IDS = FAVORITE_TASK_IDS | RENAME_TASK_IDS | TRASH_TASK_IDS | (RESTORE_TASK_IDS - {2018})


class GalleryFixtureError(ValueError):
    def __init__(self, message, report=None):
        super().__init__(message)
        self.report = report


def _assert_existing_directories(reader, directory):
    """Reject linked/non-directory owned ancestors even before a root exists.

    Android's fixed /storage/emulated/0 and /data/user/0 mappings are trusted;
    all components below them must be ordinary directories when present.
    This check is repeated before mutations, not only after files are written.
    """
    if directory == "/storage/emulated/0/ResumeBench" or directory.startswith("/storage/emulated/0/ResumeBench/"):
        base = "/storage/emulated/0"
    elif directory.startswith("/data/user/0/" + PACKAGE + "/") or directory == "/data/user/0/" + PACKAGE:
        base = "/data/user/0"
    else:
        raise GalleryFixtureError("Unsupported Gallery fixture directory boundary", reader.report)
    current = base
    for component in directory[len(base) + 1:].split("/"):
        current += "/" + component
        if reader._exists(current) and not stat.S_ISDIR(reader._stat(current)[0]):
            raise GalleryFixtureError("Gallery fixture ancestor must be an ordinary directory", reader.report)


def prepare_gallery_files(adb_path, serial, task_id, output_dir, *, reset=False,
                          cleanup=False, manifest_path=None, deadline=None):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise GalleryFixtureError("Unsupported Gallery task")
    if type(reset) is not bool or type(cleanup) is not bool or (reset and cleanup):
        raise GalleryFixtureError("Choose one explicit reset or cleanup operation")
    if (reset or cleanup) and manifest_path is None:
        raise GalleryFixtureError("Reset/cleanup require the original ownership manifest")
    deadline = time.monotonic() + 180 if deadline is None else deadline
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    root = f"/sdcard/ResumeBench/{task_id}"
    original = assets(task_id)
    allowed = allowed_assets(task_id)
    catalog = {path: hashlib.sha256(data).hexdigest() for path, data in original.items()}
    allowed_catalog = {path: hashlib.sha256(data).hexdigest() for path, data in allowed.items()}
    identity = {"version": 1, "owner": "resumebench-gallery-png-fixture", "task_id": task_id,
                "serial": serial, "package": PACKAGE, "root": root,
                "files_sha256": catalog, "directories": DIRECTORIES[task_id]}
    if task_id in STRICT_TASK_IDS:
        identity.update(version=2, allowed_files_sha256=allowed_catalog)
    report = {"status": "error", "scope": "fixture_preparation_not_agent_evaluation",
              "task_id": task_id, "root": root, "operations": [], "model_calls": 0,
              "reset_authorized": reset, "cleanup_authorized": cleanup}
    reader = GalleryReader(adb_path, serial, root, deadline=deadline, report=report)
    if manifest_path is not None:
        manifest_path = Path(manifest_path).resolve()
        existing = json.loads(manifest_path.read_text())
        if any(existing.get(key) != value for key, value in identity.items()):
            raise GalleryFixtureError("Ownership manifest does not match this Gallery fixture", report)
    else:
        manifest_path = output_dir / "gallery_fixture_manifest.json"
        if manifest_path.exists():
            raise GalleryFixtureError("Refusing to replace an existing ownership manifest", report)
    report["manifest_path"] = str(manifest_path)

    def run(arguments, limit=4096):
        return reader._run(arguments, output_limit=limit)

    def owned_tree(path):
        _assert_existing_directories(reader, path)
        if not reader._exists(path):
            return {"directories": [], "files": {}}, {}
        return reader.tree(path)

    def assert_owned(tree):
        if set(tree["files"]) - set(allowed) or set(tree["directories"]) - set(DIRECTORIES[task_id]):
            raise GalleryFixtureError("Foreign media or directory found; refusing fixture mutation", report)
        if task_id in STRICT_TASK_IDS and any(value["sha256"] != allowed_catalog[path] for path, value in tree["files"].items()):
            raise GalleryFixtureError("Unrecognized image bytes at an owned path; refusing fixture mutation", report)

    def assert_mutation_boundaries():
        _assert_existing_directories(reader, reader.canonical)
        _assert_existing_directories(reader, reader.bin_root)
        _assert_existing_directories(reader, DATABASE.rsplit("/", 1)[0])

    try:
        assert_mutation_boundaries()
        # External preparation quiesces only Gallery, never during Agent runs.
        run(["am", "force-stop", PACKAGE])
        live, _ = owned_tree(reader.canonical)
        trash, _ = owned_tree(reader.bin_root)
        assert_owned(live)
        assert_owned(trash)
        database_present = reader._exists(DATABASE)
        rows = reader.database() if database_present else []
        favorites = reader.favorites() if database_present and task_id in STRICT_TASK_IDS else []
        if any(row["path"] not in allowed for row in [*rows, *favorites]):
            raise GalleryFixtureError("Foreign Gallery rows in task scope; refusing fixture mutation", report)
        if not reset and not cleanup:
            if manifest_path.exists():
                # Reuse is read-only with respect to media and cache state.
                if (set(live["files"]) != set(original) or trash["files"] or favorites
                        or any(row["state"] != "live" for row in rows)
                        or any(live["files"][p]["sha256"] != digest for p, digest in catalog.items())):
                    raise GalleryFixtureError("Existing fixture is not an original live seed; authorize reset", report)
                report.update(status="ok", action="reused")
                return report
            if live["directories"] or trash["directories"] or rows or favorites:
                raise GalleryFixtureError("Unowned existing Gallery state; original manifest required", report)
            manifest_path.write_text(json.dumps({**identity, "created_at": datetime.now(timezone.utc).isoformat()}, indent=2) + "\n")
        # File business time must follow the restored device clock, not the
        # host temporary PNG's mtime. Fail before destructive resets or writes.
        device_seconds = None
        if not cleanup:
            raw_clock = run(["date", "+%s"], limit=128).decode("ascii", errors="strict").strip()
            if not re.fullmatch(r"[1-9][0-9]{0,11}", raw_clock):
                raise GalleryFixtureError("Invalid Gallery device clock", report)
            device_seconds = int(raw_clock)
            report["device_clock"] = {"source": "adb_shell_date", "epoch_seconds": device_seconds,
                                      "file_mtime_seconds": device_seconds}
        if reset or cleanup:
            assert_mutation_boundaries()
            if database_present:
                prefixes = [reader.canonical + "/", "recycle_bin" + reader.canonical + "/"]
                scoped = " OR ".join(f"substr(full_path,1,{len(p)})='{p}'" for p in prefixes)
                folder = reader.canonical
                directory_scope = f"path='{folder}' OR substr(path,1,{len(folder)+1})='{folder}/'"
                if task_id in STRICT_TASK_IDS:
                    # New manifests enumerate every permitted image path.
                    # Do not widen ownership to arbitrary rows under a prefix.
                    paths = [base + "/" + relative for base in (reader.canonical, "recycle_bin" + reader.canonical)
                             for relative in sorted(allowed)]
                    scoped = "full_path IN (" + ",".join("'" + path + "'" for path in paths) + ")"
                    folders = [folder if relative == "." else folder + "/" + relative for relative in DIRECTORIES[task_id]]
                    directory_scope = "path IN (" + ",".join("'" + path + "'" for path in folders) + ")"
                # Fixed tables/projections from Gallery 1.13.1 schema 10.
                query = ("BEGIN IMMEDIATE; DELETE FROM media WHERE " + scoped + "; "
                         "DELETE FROM favorites WHERE " + scoped + "; "
                         "DELETE FROM date_takens WHERE " + scoped + "; "
                         "DELETE FROM directories WHERE " + directory_scope + "; COMMIT;")
                run(["sqlite3", DATABASE, query])
            for base, tree in ((reader.canonical, live), (reader.bin_root, trash)):
                for path in sorted(tree["files"]):
                    _assert_existing_directories(reader, (base + "/" + path).rsplit("/", 1)[0])
                    run(["rm", "--", base + "/" + path])
                for path in sorted(tree["directories"], key=lambda x: x.count("/"), reverse=True):
                    if path != ".":
                        _assert_existing_directories(reader, base + "/" + path)
                        run(["rmdir", "--", base + "/" + path])
                if tree["directories"]:
                    _assert_existing_directories(reader, base)
                    run(["rmdir", "--", base])
        if cleanup:
            if reader._exists(reader.canonical) or reader._exists(reader.bin_root) or (database_present and reader.database()):
                raise GalleryFixtureError("Gallery cleanup was incomplete", report)
            report.update(status="ok", action="cleaned")
            return report
        for directory in DIRECTORIES[task_id]:
            path = reader.canonical if directory == "." else reader.canonical + "/" + directory
            _assert_existing_directories(reader, path)
            run(["mkdir", "-p", "--", path])
        for relative, data in original.items():
            target = reader.canonical + "/" + relative
            _assert_existing_directories(reader, target.rsplit("/", 1)[0])
            if reader._exists(target):
                record = reader._stat(target)
                if not stat.S_ISREG(record[0]) or record[6] != 1:
                    raise GalleryFixtureError("Gallery push target must be an ordinary unlinked file", report)
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise GalleryFixtureError("Gallery fixture deadline expired", report)
            operation = {"operation": "write_owned_png", "transport": "adb_push", "path": target,
                         "bytes": len(data), "sha256": catalog[relative]}
            report["operations"].append(operation)
            # adb exec-out may keep a cat stdin pipe open after Python sends EOF.
            # Push a closed local file to one exact owned destination instead.
            with tempfile.TemporaryDirectory(prefix="resumebench-gallery-") as temporary:
                local = Path(temporary) / "image.png"
                local.write_bytes(data)
                process = subprocess.run([str(adb_path), "-s", serial, "push", str(local), target],
                                         capture_output=True, timeout=min(30, remaining), check=False)
            operation["returncode"] = process.returncode
            # adb push reports successful transfer progress on stdout/stderr.
            operation["stdout"] = process.stdout[:4096].decode("utf-8", errors="replace").strip()
            operation["stderr"] = process.stderr[:4096].decode("utf-8", errors="replace").strip()
            if process.returncode:
                raise GalleryFixtureError("Owned Gallery PNG write failed", report)
            run(["touch", "-m", "-d", "@" + str(device_seconds), "--", target])
            observed_mtime = reader._stat(target)[2]
            if observed_mtime != device_seconds:
                raise GalleryFixtureError("Gallery file mtime does not match device clock", report)
            operation["verified_mtime_seconds"] = observed_mtime
            run(["am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", "file://" + target])
        seeded, _ = reader.tree(reader.canonical)
        if (set(seeded["directories"]) != set(DIRECTORIES[task_id]) or set(seeded["files"]) != set(original)
                or any(seeded["files"][p]["sha256"] != digest for p, digest in catalog.items())):
            raise GalleryFixtureError("Seeded Gallery files do not match the original assets", report)
        report.update(status="ok", action="reset" if reset else "created", seed_files=seeded)
        return report
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if isinstance(exc, GalleryFixtureError):
            raise
        raise GalleryFixtureError(str(exc), report) from exc
    finally:
        (output_dir / "gallery_fixture_result.json").write_text(json.dumps(report, indent=2, default=str) + "\n")
