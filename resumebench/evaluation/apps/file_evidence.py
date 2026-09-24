"""Bounded, read-only shared-storage evidence for task-owned text files.

Only /sdcard/ResumeBench/<positive task id> is readable. Android's /sdcard
system alias is accepted, but the ResumeBench parent and everything below it
must be real directories / ordinary files, without symbolic or hard links.
Two complete inventories include bytes and metadata: observed changes fail
closed. This is not an atomic filesystem snapshot or an inode-identity claim.
Evidence is private to the evaluator, never an Agent observation.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import math
from pathlib import Path, PurePosixPath
import re
import shlex
import stat
import subprocess
import time

SOURCE = "android_files"
SCOPE = "task_owned_files_readonly_evidence"
CONSISTENCY = "two_matching_complete_inventories_with_content_and_metadata"
MAX_ENTRIES = 128
MAX_FILE_BYTES = 1_048_576
MAX_TOTAL_BYTES = 4_194_304
MAX_LIST_BYTES = 262_144
MAX_PATH_BYTES = 1024
_PARENT = "/sdcard/ResumeBench"
_END = b"\x1eRESUMEBENCH_FILES_END\x00"
_STAT_FORMAT = "%f|%s|%Y|%Z|%i|%d|%h"


class FileEvidenceError(ValueError):
    """Unusable evidence or an invalid scoped file contract."""


def validate_root(root):
    if (not isinstance(root, str)
            or re.fullmatch(r"/sdcard/ResumeBench/[1-9][0-9]{0,8}", root) is None):
        raise FileEvidenceError("file_root_must_be_sdcard_ResumeBench_positive_task_id")
    return root


def _relative(value, *, directory=False):
    if directory and value == ".":
        return value
    if (not isinstance(value, str) or not value or value.startswith("/")
            or any(part in {"", ".", ".."} for part in value.split("/"))
            or any(ord(char) < 32 or ord(char) == 127 for char in value)):
        raise FileEvidenceError("file_path_must_be_normalized_relative_path")
    try:
        encoded = value.encode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise FileEvidenceError("file_path_must_be_valid_utf8") from exc
    if len(encoded) > MAX_PATH_BYTES or any(len(p.encode("utf-8")) > 255 for p in value.split("/")):
        raise FileEvidenceError("file_path_exceeds_limit")
    return value


def _text_metadata(text):
    if not isinstance(text, str):
        raise FileEvidenceError("file_content_must_be_utf8_text")
    try:
        data = text.encode("utf-8", errors="strict")
    except UnicodeError as exc:
        raise FileEvidenceError("file_content_must_be_utf8_text") from exc
    if len(data) > MAX_FILE_BYTES:
        raise FileEvidenceError("file_content_exceeds_limit")
    return {"text": text, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def _tree(directories, files):
    if (not isinstance(directories, list) or not directories or "." not in directories
            or any(not isinstance(p, str) for p in directories)
            or len(set(directories)) != len(directories) or not isinstance(files, dict)
            or len(directories) + len(files) > MAX_ENTRIES):
        raise FileEvidenceError("malformed_or_oversize_file_inventory")
    for path in directories:
        _relative(path, directory=True)
    for path in files:
        _relative(path)
    dirs = set(directories)
    if dirs & set(files):
        raise FileEvidenceError("file_and_directory_paths_overlap")
    for path in (dirs | set(files)) - {"."}:
        if str(PurePosixPath(path).parent) not in dirs:
            raise FileEvidenceError("file_inventory_missing_parent_directory")


def validate_files_rule(rule, name="files check"):
    required = {"source", "package", "root", "expectation", "directories", "files"}
    allowed = required | {"ui_check", "preserve_paths"}
    if not isinstance(rule, dict) or set(rule) - allowed or not required <= set(rule):
        raise FileEvidenceError(f"{name}: invalid file check fields")
    if rule["source"] != SOURCE or rule["expectation"] != "file_set":
        raise FileEvidenceError(f"{name}: only android_files/file_set is supported")
    if (not isinstance(rule["package"], str) or re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", rule["package"]) is None):
        raise FileEvidenceError(f"{name}: invalid Android package")
    validate_root(rule["root"])
    _tree(rule["directories"], rule["files"])
    total = 0
    for path, spec in rule["files"].items():
        if not isinstance(spec, dict):
            raise FileEvidenceError(f"{name}: file specification must be an object")
        if set(spec) == {"text"}:
            total += _text_metadata(spec["text"])["bytes"]
        elif set(spec) == {"sha256", "bytes"}:
            if (not isinstance(spec["sha256"], str)
                    or re.fullmatch(r"[0-9a-f]{64}", spec["sha256"]) is None
                    or type(spec["bytes"]) is not int or not 0 <= spec["bytes"] <= MAX_FILE_BYTES):
                raise FileEvidenceError(f"{name}: invalid SHA-256/byte-size expectation")
            total += spec["bytes"]
        else:
            raise FileEvidenceError(f"{name}: use exactly text or sha256 plus bytes for {path}")
    if total > MAX_TOTAL_BYTES:
        raise FileEvidenceError(f"{name}: total expected file bytes exceed limit")
    preserve = rule.get("preserve_paths", [])
    if (not isinstance(preserve, list) or any(not isinstance(p, str) for p in preserve)
            or len(set(preserve)) != len(preserve) or any(p not in rule["files"] for p in preserve)):
        raise FileEvidenceError(f"{name}: preserve_paths must be unique expected file paths")
    if "ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()):
        raise FileEvidenceError(f"{name}: ui_check must be a nonempty check name")


def validate_files_snapshot(snapshot, root):
    """Validate complete evidence before any filtering or goal comparison."""
    validate_root(root)
    if not isinstance(snapshot, dict) or snapshot.get("status") != "ok":
        raise FileEvidenceError("missing_or_failed_android_files_evidence")
    if (snapshot.get("source") != SOURCE or snapshot.get("scope") != SCOPE
            or snapshot.get("root") != root or snapshot.get("consistency") != CONSISTENCY
            or type(snapshot.get("model_calls")) is not int or snapshot["model_calls"] != 0):
        raise FileEvidenceError("android_files_evidence_contract_mismatch")
    directories, files = snapshot.get("directories"), snapshot.get("files")
    _tree(directories, files)
    total = 0
    for record in files.values():
        if (not isinstance(record, dict) or set(record) != {"text", "sha256", "bytes"}
                or type(record["bytes"]) is not int or not isinstance(record["sha256"], str)):
            raise FileEvidenceError("malformed_android_file_record")
        if record != _text_metadata(record["text"]):
            raise FileEvidenceError("android_file_content_size_or_digest_mismatch")
        total += record["bytes"]
    if total > MAX_TOTAL_BYTES:
        raise FileEvidenceError("android_files_total_size_exceeds_limit")
    return snapshot


def evaluate_files(rule, state):
    """Return true/false; malformed or unavailable evidence raises ValueError."""
    validate_files_rule(rule)
    snapshot = validate_files_snapshot(state.get(SOURCE) if isinstance(state, dict) else None, rule["root"])
    files = snapshot["files"]
    conditions = []

    def condition(name, matches):
        conditions.append({"condition": name, "status": "true" if matches else "false"})

    condition("exact_directory_set", set(snapshot["directories"]) == set(rule["directories"]))
    condition("exact_file_set", set(files) == set(rule["files"]))
    for path, spec in rule["files"].items():
        actual = files.get(path)
        condition("file_content:" + path, actual is not None and all(actual[k] == v for k, v in spec.items()))
    if rule.get("preserve_paths"):
        initial = validate_files_snapshot(state.get("initial_" + SOURCE), rule["root"])
        for path in rule["preserve_paths"]:
            if path not in initial["files"]:
                raise FileEvidenceError("protected_file_missing_from_initial_evidence")
            condition("preserved_file:" + path, files.get(path) == initial["files"][path])
    return {"source": SOURCE, "status": "true" if all(c["status"] == "true" for c in conditions) else "false",
            "conditions": conditions}


def _parse_stat(output):
    if not isinstance(output, bytes) or len(output) > 512:
        raise FileEvidenceError("malformed_file_stat")
    match = re.fullmatch(rb"([0-9a-fA-F]+)\|(\d+)\|(-?\d+)\|(-?\d+)\|(\d+)\|(\d+)\|(\d+)\n", output)
    if not match:
        raise FileEvidenceError("malformed_file_stat")
    values = (int(match[1], 16), *(int(part) for part in match.groups()[1:]))
    if not stat.S_ISREG(values[0]) and not stat.S_ISDIR(values[0]):
        raise FileEvidenceError("symbolic_link_or_special_file_is_not_supported")
    if stat.S_ISREG(values[0]) and (values[1] > MAX_FILE_BYTES or values[6] != 1):
        raise FileEvidenceError("oversize_or_hardlinked_file_is_not_supported")
    return values


class FilesReader:
    """Fixed read-only commands; no general shell execution interface."""

    def __init__(self, adb_path, serial, root, *, deadline=None, report=None):
        self.root = validate_root(root)
        if not isinstance(serial, str) or not serial or any(c.isspace() or ord(c) < 32 for c in serial):
            raise FileEvidenceError("explicit_device_serial_required")
        if not isinstance(adb_path, (str, Path)) or not str(adb_path):
            raise FileEvidenceError("adb_path_required")
        if deadline is not None and (type(deadline) not in (int, float) or not math.isfinite(deadline)):
            raise FileEvidenceError("finite_monotonic_deadline_required")
        self.adb_path, self.serial = str(adb_path), serial
        self.deadline = time.monotonic() + 120.0 if deadline is None else deadline
        self.report = report if report is not None else {"operations": []}
        self.report.setdefault("operations", [])

    def _run(self, arguments, *, output_limit):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise FileEvidenceError("file_evidence_deadline_expired")
        operation = {"arguments": arguments, "started_at": datetime.now(timezone.utc).isoformat()}
        self.report["operations"].append(operation)
        try:
            result = subprocess.run([self.adb_path, "-s", self.serial, "exec-out", shlex.join(arguments)],
                                    capture_output=True, timeout=min(30.0, remaining), check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            operation["error_type"] = type(exc).__name__
            raise FileEvidenceError("adb_file_read_failed") from exc
        operation.update(returncode=result.returncode, stdout_bytes=len(result.stdout),
                         stderr=result.stderr[:4096].decode("utf-8", errors="replace"),
                         finished_at=datetime.now(timezone.utc).isoformat())
        if result.returncode != 0 or result.stderr:
            raise FileEvidenceError("adb_file_read_failed")
        if len(result.stdout) > output_limit:
            raise FileEvidenceError("adb_file_output_exceeds_limit")
        if time.monotonic() > self.deadline:
            raise FileEvidenceError("file_evidence_deadline_expired")
        return result.stdout

    def _stat(self, absolute):
        return _parse_stat(self._run(["stat", "-c", _STAT_FORMAT, "--", absolute], output_limit=512))

    def _paths(self):
        # Completion marker distinguishes an empty tree from a truncated / failed
        # enumeration. head bounds device output even for an unexpected huge tree.
        script = ("(find " + shlex.quote(self.root) + " -print0 && printf '\\036RESUMEBENCH_FILES_END\\000')"
                  + f" | head -c {MAX_LIST_BYTES + 1}")
        output = self._run(["sh", "-c", script], output_limit=MAX_LIST_BYTES)
        if not output.endswith(_END):
            raise FileEvidenceError("incomplete_file_inventory")
        raw = output[:-len(_END)]
        if not raw or not raw.endswith(b"\x00"):
            raise FileEvidenceError("missing_file_root_inventory")
        try:
            absolute_paths = [part.decode("utf-8", errors="strict") for part in raw[:-1].split(b"\x00")]
        except UnicodeError as exc:
            raise FileEvidenceError("file_path_must_be_valid_utf8") from exc
        if len(absolute_paths) > MAX_ENTRIES or len(set(absolute_paths)) != len(absolute_paths):
            raise FileEvidenceError("oversize_or_duplicate_file_inventory")
        relative_paths = []
        for path in absolute_paths:
            if path == self.root:
                relative_paths.append(".")
            elif path.startswith(self.root + "/"):
                relative_paths.append(_relative(path[len(self.root) + 1:]))
            else:
                raise FileEvidenceError("file_inventory_escaped_owned_root")
        if "." not in relative_paths:
            raise FileEvidenceError("missing_file_root_inventory")
        return sorted(relative_paths)

    def inventory(self):
        alias = self._run(["readlink", "-f", "/sdcard"], output_limit=128)
        if alias != b"/storage/emulated/0\n":
            raise FileEvidenceError("unsupported_sdcard_alias_or_android_user")
        parent = self._stat(_PARENT)
        if not stat.S_ISDIR(parent[0]):
            raise FileEvidenceError("owned_files_parent_is_not_directory")
        # Check before find so a symlink root is rejected without traversing it.
        root_stat = self._stat(self.root)
        if not stat.S_ISDIR(root_stat[0]):
            raise FileEvidenceError("owned_files_root_is_not_directory")
        paths = self._paths()
        directories, files, metadata = [], {}, {}
        total = 0
        for relative in paths:
            absolute = self.root if relative == "." else self.root + "/" + relative
            record = self._stat(absolute)
            metadata[relative] = record
            if stat.S_ISDIR(record[0]):
                directories.append(relative)
                continue
            # Bounded raw bytes, unlike adb shell text/universal-newline decoding.
            data = self._run(["head", "-c", str(MAX_FILE_BYTES + 1), "--", absolute],
                             output_limit=MAX_FILE_BYTES)
            if len(data) != record[1] or self._stat(absolute) != record:
                raise FileEvidenceError("file_changed_during_read")
            try:
                files[relative] = _text_metadata(data.decode("utf-8", errors="strict"))
            except UnicodeError as exc:
                raise FileEvidenceError("file_content_must_be_utf8_text") from exc
            total += len(data)
            if total > MAX_TOTAL_BYTES:
                raise FileEvidenceError("android_files_total_size_exceeds_limit")
        if self._paths() != paths or self._stat(self.root) != root_stat or self._stat(_PARENT) != parent:
            raise FileEvidenceError("file_tree_changed_during_inventory")
        _tree(directories, files)
        return {"directories": directories, "files": files, "metadata": metadata, "parent_metadata": parent}


def read_files_snapshot(adb_path, serial, root, *, deadline=None):
    """Read twice, return a JSON-safe private snapshot or structured error."""
    started = datetime.now(timezone.utc).isoformat()
    report = {"operations": []}
    common = {"source": SOURCE, "scope": SCOPE, "root": root, "model_calls": 0,
              "query_started_at": started}
    try:
        reader = FilesReader(adb_path, serial, root, deadline=deadline, report=report)
        first, second = reader.inventory(), reader.inventory()
        if first != second:
            raise FileEvidenceError("file_tree_changed_between_inventories")
        return {**common, "status": "ok", "consistency": CONSISTENCY,
                "directories": first["directories"], "files": first["files"],
                "query_finished_at": datetime.now(timezone.utc).isoformat(), "operations": report["operations"]}
    except Exception as exc:
        return {**common, "status": "error", "reason": str(exc), "error_type": type(exc).__name__,
                "query_finished_at": datetime.now(timezone.utc).isoformat(), "operations": report["operations"]}
