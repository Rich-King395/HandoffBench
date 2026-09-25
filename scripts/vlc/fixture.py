"""Owned VLC fixture files and pure playlist mutation guards.

Playlist mutations are implemented only by the UI preparer. This module never
writes VLC's database. Existing files require their original manifest or an
explicit receipt for the separately authorized calibration media.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import io
import json
import math
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import time
import wave

from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.schemas.vlc import deletion_parameters


class FixtureError(ValueError):
    pass


@lru_cache(maxsize=16)
def media_assets(task_id=2024):
    if type(task_id) is not int or task_id not in vlc.FILE_SPECS:
        raise FixtureError("unsupported_vlc_fixture_task")
    result = {}
    if task_id == 2030:
        for name, expected in vlc.FILE_SPECS[task_id].items():
            data = (Path(__file__).with_name("assets") / name).read_bytes()
            if {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} != expected:
                raise FixtureError("bundled_video_or_subtitle_differs_from_declared_bytes")
            result[name] = data
        return result
    if task_id == 2024:
        tracks = (("track_a.wav", 330), ("track_b.wav", 440), ("keep.wav", 550))
    elif task_id in vlc.PLAYBACK_TASKS:
        parameters = vlc.playback_parameters(task_id)
        tracks = ((parameters["media_filename"], parameters["frequency_hz"]),)
    elif task_id in vlc.DELETION_TASKS and task_id != 2028:
        parameters = deletion_parameters(task_id)
        tracks = tuple(zip(parameters["members"], parameters["frequencies_hz"]))
    else:
        tracks = tuple(zip(vlc.FILE_SPECS[task_id], (330, 440, 550)))
    duration = 600 if task_id in vlc.PLAYBACK_TASKS else 120
    for name, frequency in tracks:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(8000)
            output.writeframes(b"".join(struct.pack("<h", int(1000 * math.sin(2 * math.pi * frequency * i / 8000)))
                                       for i in range(duration * 8000)))
        data = buffer.getvalue()
        if {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()} != vlc.FILE_SPECS[task_id][name]:
            raise FixtureError("generated_media_differs_from_calibrated_bytes")
        result[name] = data
    return result


def write_json(path, value, *, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FixtureError("refuse_symlink_manifest_or_report")
    fd, temporary = tempfile.mkstemp(prefix="." + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        if exclusive:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _ancestors(reader):
    if reader._run(["readlink", "-f", "/sdcard"], output_limit=128) != b"/storage/emulated/0\n":
        raise FixtureError("unsupported_sdcard_alias")
    for path in ("/storage/emulated/0/ResumeBench", reader.root.replace("/sdcard/", "/storage/emulated/0/", 1)):
        record = reader._stat(path, optional=True)
        if record is not None and not stat.S_ISDIR(record[0]):
            raise FixtureError("fixture_ancestor_is_not_an_ordinary_directory")


def _exact_files(reader, task_id):
    _ancestors(reader)
    inventory = reader.inventory()
    if inventory["directories"] != ["."] or inventory["files"] != vlc.FILE_SPECS[task_id]:
        raise FixtureError("foreign_missing_or_changed_task_media")
    return {key: inventory[key] for key in ("root", "directories", "files")}


def prepare_media_files(adb_path, serial, directory, *, task_id=2024, manifest_path=None,
                        calibration_media_manifest=None, cleanup=False, deadline=None):
    """Create/reuse exact files; cleanup never expands beyond the owned root."""
    if type(task_id) is not int or task_id not in vlc.FILE_SPECS:
        raise FixtureError("unsupported_vlc_fixture_task")
    deadline = time.monotonic() + 180 if deadline is None else deadline
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    path = Path(manifest_path) if manifest_path is not None else directory / "media-ownership.json"
    if path.is_symlink():
        raise FixtureError("refuse_symlink_media_manifest")
    identity = {"version": 1, "owner": "resumebench-vlc-media", "task_id": task_id,
                "package": vlc.PACKAGE, "serial": serial, "root": f"/sdcard/ResumeBench/{task_id}",
                "files": deepcopy(vlc.FILE_SPECS[task_id]), "directories": ["."]}
    report = {"scope": "external_vlc_media_preparation", "model_calls": 0, "operations": [], "status": "error"}
    reader = vlc.VlcReader(adb_path, serial, identity["root"], deadline=deadline, report=report)
    existing = path.exists()
    if existing:
        manifest = json.loads(path.read_text())
        if (any(manifest.get(k) != v for k, v in identity.items()) or manifest.get("stage") != "applied"
                or calibration_media_manifest is not None):
            raise FixtureError("media_ownership_manifest_mismatch_or_incomplete")
    elif cleanup or manifest_path is not None:
        raise FixtureError("original_media_manifest_required")
    _ancestors(reader)
    present = reader._stat(reader.root, optional=True) is not None
    if existing:
        inventory = _exact_files(reader, task_id)
    else:
        manifest = {**identity, "stage": "planned", "created_at": datetime.now(timezone.utc).isoformat()}
        if present:
            if calibration_media_manifest is None:
                raise FixtureError("unowned_existing_media_requires_explicit_calibration_receipt")
            if task_id not in {2024, 2025}:
                raise FixtureError("round2_media_requires_fresh_root_or_original_ownership")
            receipt_path = Path(calibration_media_manifest)
            if receipt_path.is_symlink():
                raise FixtureError("refuse_symlink_calibration_receipt")
            raw = receipt_path.read_bytes()
            receipt = json.loads(raw)
            for name, expected in vlc.FILE_SPECS[task_id].items():
                if receipt.get(name) != {"sha256": expected["sha256"], "size": expected["bytes"],
                                         "duration_seconds": 120 if task_id == 2024 else 600}:
                    raise FixtureError("calibration_media_receipt_does_not_match")
            inventory = _exact_files(reader, task_id)
            manifest["calibration_receipt"] = {"path": str(receipt_path.resolve()),
                                                "sha256": hashlib.sha256(raw).hexdigest()}
            write_json(path, manifest, exclusive=True)
        else:
            if calibration_media_manifest is not None:
                raise FixtureError("calibration_receipt_requires_existing_exact_media")
            assets = media_assets(task_id)
            write_json(path, manifest, exclusive=True)
            _ancestors(reader)
            reader._run(["mkdir", "-p", "--", reader.root], output_limit=4096)
            for name, data in assets.items():
                _ancestors(reader)
                target = reader.root + "/" + name
                if reader._stat(target, optional=True) is not None:
                    raise FixtureError("refuse_overwriting_unexpected_media")
                with tempfile.TemporaryDirectory(prefix="resumebench-vlc-media-") as temporary:
                    local = Path(temporary) / name
                    local.write_bytes(data)
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise FixtureError("media_write_deadline_expired")
                    process = subprocess.run([str(adb_path), "-s", serial, "push", str(local), target],
                                             capture_output=True, timeout=min(30, remaining), check=False)
                report["operations"].append({"operation": "push_owned_media", "target": target,
                                               "returncode": process.returncode, **vlc.FILE_SPECS[task_id][name]})
                if process.returncode:
                    raise FixtureError("owned_media_push_failed")
                reader._run(["am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                             "-d", "file://" + target], output_limit=4096)
            inventory = _exact_files(reader, task_id)
        manifest["stage"] = "applied"
        write_json(path, manifest)
    if cleanup:
        # Caller must first remove owned lists via GUI and ensure no surviving
        # playlist references any owned medium before requesting file cleanup.
        _exact_files(reader, task_id)
        manifest["stage"] = "cleaning"
        write_json(path, manifest)
        for name in sorted(identity["files"]):
            _ancestors(reader)
            reader._run(["rm", "--", reader.root + "/" + name], output_limit=4096)
        reader._run(["rmdir", "--", reader.root], output_limit=4096)
        if reader._stat(reader.root, optional=True) is not None:
            raise FixtureError("owned_media_cleanup_incomplete")
        manifest["stage"] = "cleaned"
        write_json(path, manifest)
    report.update(status="ok", manifest_path=str(path.resolve()), inventory=inventory,
                  action="cleaned" if cleanup else "reused" if existing else "created")
    write_json(directory / "media-result.json", report)
    return report


def playlist_inventory(snapshot, *, exclude=()):
    vlc.validate_vlc_snapshot(snapshot)
    tables = snapshot["tables"]
    playlists = [r for r in tables["Playlist"] if r["name"] not in exclude]
    ids = {r["id_playlist"] for r in playlists}
    members = [r for r in tables["PlaylistMediaRelation"] if r["playlist_id"] in ids]
    bindings = {str(r["media_id"]): vlc._media_binding(tables, r["media_id"]) for r in members}
    if any(value is None for value in bindings.values()):
        raise FixtureError("unverifiable_playlist_member")
    return deepcopy({"playlists": playlists, "members": members, "bindings": bindings})


def begin_manifest(snapshot, serial, media_manifest):
    vlc.validate_vlc_snapshot(snapshot, 2024)
    if (snapshot["files"]["directories"] != ["."] or snapshot["files"]["files"] != vlc.FILE_SPECS[2024]
            or vlc._owned_media(snapshot["tables"], 2024) is None):
        raise FixtureError("seed_media_not_ready")
    if any(r["name"] in {vlc.KEEP_PLAYLIST, vlc.TARGET_PLAYLIST} for r in snapshot["tables"]["Playlist"]):
        raise FixtureError("named_playlist_exists_without_original_ownership")
    return {"version": 1, "owner": "resumebench-vlc-playlists", "task_id": 2024, "serial": serial,
            "package": vlc.PACKAGE, "stage": "creating_keep", "media_manifest": str(Path(media_manifest).resolve()),
            "original_snapshot": deepcopy(snapshot), "original_playlists": playlist_inventory(snapshot)}


def finish_manifest(manifest, snapshot):
    if playlist_inventory(snapshot, exclude=(vlc.KEEP_PLAYLIST,)) != manifest["original_playlists"]:
        raise FixtureError("seed_changed_unowned_playlists")
    verdict = vlc.evaluate_vlc({"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": 2024, "kind": "initial"},
                               {"vlc_snapshot": snapshot})
    if verdict["status"] != "true":
        raise FixtureError("created_keep_or_initial_inventory_incorrect")
    result = deepcopy(manifest)
    result.update(stage="applied", baseline_snapshot=deepcopy(snapshot))
    return result


def validate_manifest(manifest, serial):
    if (not isinstance(manifest, dict) or manifest.get("version") != 1
            or manifest.get("owner") != "resumebench-vlc-playlists" or manifest.get("task_id") != 2024
            or manifest.get("package") != vlc.PACKAGE or manifest.get("serial") != serial
            or manifest.get("stage") != "applied" or not isinstance(manifest.get("media_manifest"), str)):
        raise FixtureError("invalid_or_incomplete_vlc_ownership_manifest")
    original, baseline = manifest.get("original_snapshot"), manifest.get("baseline_snapshot")
    expected = begin_manifest(original, serial, manifest["media_manifest"])
    if manifest.get("original_playlists") != expected["original_playlists"]:
        raise FixtureError("manifest_original_inventory_mismatch")
    finish_manifest(expected, baseline)
    return manifest


def assert_reset_scope(snapshot, manifest, serial):
    """Unknown lists/members or protected changes stop before any GUI mutation."""
    validate_manifest(manifest, serial)
    vlc.validate_vlc_snapshot(snapshot, 2024)
    baseline = manifest["baseline_snapshot"]
    if snapshot["files"] != baseline["files"]:
        raise FixtureError("owned_source_media_changed")
    if vlc._owned_media(snapshot["tables"], 2024) != vlc._owned_media(baseline["tables"], 2024):
        raise FixtureError("owned_media_library_identity_changed")
    if playlist_inventory(snapshot, exclude=(vlc.TARGET_PLAYLIST,)) != playlist_inventory(baseline):
        raise FixtureError("protected_or_unowned_playlist_changed")
    targets = [r for r in snapshot["tables"]["Playlist"] if r["name"] == vlc.TARGET_PLAYLIST]
    if len(targets) > 1:
        raise FixtureError("duplicate_target_playlists")
    if targets:
        target = targets[0]
        old_ids = {r["id_playlist"] for r in baseline["tables"]["Playlist"]}
        media = vlc._owned_media(snapshot["tables"], 2024)
        allowed = {media[name]["media"]["id_media"] for name in ("track_a.wav", "track_b.wav")}
        members = [r for r in snapshot["tables"]["PlaylistMediaRelation"] if r["playlist_id"] == target["id_playlist"]]
        if (target["id_playlist"] in old_ids or target["is_favorite"] != 0
                or any(r["media_id"] not in allowed for r in members)
                or len({r["media_id"] for r in members}) != len(members)
                or len({r["position"] for r in members}) != len(members)):
            raise FixtureError("target_playlist_not_a_declared_owned_outcome")
    return deepcopy(targets[0]) if targets else None
