#!/usr/bin/env python3
"""Audit a proposed release without reading local .env or runtime contents.

Use --root for a clean exported copy; Git roots use their candidate file list.
Findings never contain matching source text or credential values. This bounded
heuristic check complements review; it does not establish license ownership.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import unquote, urlsplit


LIMIT = 100 * 1024 * 1024
REPORT_NAME = "release-tree-report.json"
CACHES = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
RUNTIMES = {".runtime", ".venv", "venv", "node_modules", ".conda"}
PRIVATE_SUFFIXES = {".apk", ".aab", ".db", ".db3", ".sqlite", ".sqlite3", ".db-wal",
                    ".db-shm", ".sqlite-wal", ".sqlite-shm", ".sqlite3-wal", ".sqlite3-shm",
                    ".safetensors", ".gguf", ".pt", ".pth", ".ckpt",
                    ".onnx", ".h5"}
PRIVATE_KEYS = {".pem", ".key", ".p12", ".pfx", ".keystore", ".jks"}
LOCAL_ARCHIVES = {"artifacts", "results", "LOGFINAL"}
HOST_PATH = re.compile(r"(?<![\w:])/(?:home|Users|root|mnt|media|Volumes)/[^\s\"'<>`]+"
                       r"|\b[A-Za-z]:[\\/](?:Users|Documents and Settings)[\\/][^\s\"'<>`]+")
TOKEN = re.compile(r"\b(?:sk-(?:proj-)?[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{30,}"
                   r"|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16}"
                   r"|AIza[A-Za-z0-9_-]{30,}|xox[baprs]-[A-Za-z0-9-]{20,})\b")
KEY_ASSIGNMENT = re.compile(
    r"\b(?:[A-Za-z_]*API[_-]?KEY|[A-Za-z_]*ACCESS[_-]?TOKEN|[A-Za-z_]*SECRET[_-]?KEY)"
    r"[\"']?\s*[:=]\s*([\"'])([^\"'\r\n]+)\1", re.IGNORECASE)
ENV_ASSIGNMENT = re.compile(r"^\s*(?:export\s+)?([A-Za-z_]\w*)\s*=\s*(.*?)\s*$")
KEY_NAME = re.compile(r"(?:API_?KEY|ACCESS_?KEY|SECRET_?KEY|PRIVATE_?KEY|TOKEN|SECRET|PASSWORD|PASSWD)$",
                      re.IGNORECASE)
LINK = re.compile(r"!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|[^\s)]+)(?:\s+[^)\n]*)?\)")
REFERENCE = re.compile(r"^\s*\[[^\]\n]+\]:\s*(<[^>\n]+>|\S+)")
LOCAL_ONLY = re.compile(r"local[- ]only|仅本地|本地归档", re.IGNORECASE)


def placeholder(value: str) -> bool:
    """Only recognizable dummy values, never a blanket exemption for tests."""
    value = value.strip().strip("\"'")
    if value in {"synthetic-secret", "synthetic-local-key", "synthetic-credential", "private-test-key", "SECRET_TEST_TOKEN"}:
        return True
    if not value or value.upper() in {"EMPTY", "NONE", "NULL", "CHANGEME", "REPLACE_ME"}:
        return True
    if re.fullmatch(r"\$\{?[A-Za-z_]\w*\}?|<[^<>]+>", value):
        return True
    if re.fullmatch(r"(?:your[-_](?:api[-_])?key(?:[-_]here)?|x{3,}|\.{3,})", value, re.I):
        return True
    return bool(re.fullmatch(
        r"(?:sk-)?(?:test|unit-test|mock|fake|dummy|example|offline|changed|file)"
        r"(?:[-_](?:key|secret|token|wire|only|not|real|a|fixture|test))+", value, re.I))


def candidate_files(root: Path):
    """Ignore missing old tracked deletions; do not follow directory symlinks."""
    try:
        top = subprocess.run(["git", "-C", str(root), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        if Path(top).resolve() == root:
            names = subprocess.run(
                ["git", "-C", str(root), "ls-files", "--cached", "--others",
                 "--exclude-standard", "-z"], capture_output=True, check=True).stdout
            return "git", sorted({os.fsdecode(name) for name in names.split(b"\0") if name})
    except (OSError, subprocess.CalledProcessError):
        pass
    names = []
    for directory, subdirs, files in os.walk(root, followlinks=False):
        for name in list(subdirs):
            path = Path(directory) / name
            if name in CACHES:
                subdirs.remove(name)
            elif name in RUNTIMES or path.is_symlink():
                names.append(path.relative_to(root).as_posix())
                subdirs.remove(name)
        names.extend((Path(directory) / name).relative_to(root).as_posix()
                     for name in files if name not in CACHES and not name.endswith((".pyc", ".pyo")))
    return "walk", sorted(set(names))


def audit(root: Path, report_path: Path | None = None) -> dict:
    findings = []

    def add(code, path, line=None, severity="error"):
        item = {"code": code, "path": str(path), "severity": severity}
        if line is not None:
            item["line"] = line
        if item not in findings:
            findings.append(item)

    mode, names = candidate_files(root)
    names = [name for name in names if not any(part in CACHES for part in Path(name).parts)
             and root / name != report_path
             and ((root / name).exists() or (root / name).is_symlink())]
    available = {root}
    for name in names:
        candidate = root / name
        available.add(candidate)
        available.update(parent for parent in candidate.parents if parent.is_relative_to(root))
    excluded_runtime = set()
    for name in names:
        relative = Path(name)
        path = root / relative
        if relative.parts[0] in LOCAL_ARCHIVES and not (
                len(relative.parts) == 2 and relative.name == "README.md"):
            add("local_archive_payload_in_release", name)
        runtime = next((i for i, part in enumerate(relative.parts) if part in RUNTIMES), None)
        if runtime is not None:
            prefix = Path(*relative.parts[:runtime + 1]).as_posix()
            excluded_runtime.add(prefix)
            continue  # Report presence below, never open runtime contents.
        if relative.name == ".env" or relative.name.startswith(".env."):
            if relative.name != ".env.example":
                add("private_env_file", name)
                continue  # Its contents must never be read, even for secret checks.
        if path.suffix.lower() in PRIVATE_KEYS:
            add("private_key_file", name)
            continue
        if path.is_symlink():
            add("release_symlink_requires_review", name, severity="warning")
            if not path.resolve().is_relative_to(root) or not path.exists():
                add("external_or_broken_symlink", name)
            continue
        if not path.is_file():
            continue
        if path.suffix.lower() in PRIVATE_SUFFIXES or (
                path.suffix.lower() == ".bin" and any(
                    part.lower() in {"models", "weights", "checkpoints"} for part in relative.parts)):
            add("runtime_model_apk_or_database", name)
        if path.stat().st_size > LIMIT:
            add("file_over_100_mib", name)
            continue
        try:
            data = path.read_bytes()
            if b"\0" in data:
                continue
            content = data.decode("utf-8")
        except UnicodeDecodeError:
            continue
        except OSError:
            add("unreadable_candidate", name)
            continue
        lines = content.splitlines()
        is_example = relative.name == ".env.example"
        is_markdown = path.suffix.lower() == ".md"
        local_header = bool(LOCAL_ONLY.search("\n".join(lines[:30]))) if is_markdown else False
        paragraph_local = set()
        if is_markdown:
            # An annotation applies to its paragraph, including wrapped lines.
            start = 0
            for end in range(len(lines) + 1):
                if end == len(lines) or not lines[end].strip():
                    if LOCAL_ONLY.search("\n".join(lines[start:end])):
                        paragraph_local.update(range(start + 1, end + 1))
                    start = end + 1
        fenced = False
        for number, line in enumerate(lines, 1):
            if HOST_PATH.search(line):
                add("absolute_host_path", name, number)
            values = [match.group(0) for match in TOKEN.finditer(line)]
            values += [match.group(2) for match in KEY_ASSIGNMENT.finditer(line)]
            if not line.lstrip().startswith("#"):
                assignment = ENV_ASSIGNMENT.match(line)
                if assignment and KEY_NAME.search(assignment.group(1)):
                    value = assignment.group(2).split(" #", 1)[0].strip().strip("\"'")
                    if is_example and not placeholder(value):
                        add("nonplaceholder_example_credential", name, number)
                    # Expressions in Python/shell are not literal credentials.
                    if not re.search(r"[().\[\]{}]", value) or placeholder(value):
                        values.append(value)
            for value in values:
                if placeholder(value):
                    if value:
                        add("explicit_credential_placeholder", name, number, "info")
                elif re.fullmatch(r"[A-Za-z0-9+/=_-]{16,}", value):
                    add("suspected_api_credential", name, number)
            if not is_markdown:
                continue
            if line.lstrip().startswith(("```", "~~~")):
                fenced = not fenced
                continue
            if fenced:
                continue
            destinations = [match.group(1) for match in LINK.finditer(line)]
            reference = REFERENCE.match(line)
            if reference:
                destinations.append(reference.group(1))
            for destination in destinations:
                destination = destination.strip("<>")
                parsed = urlsplit(destination)
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                target = (path.parent / unquote(parsed.path)).resolve()
                if target in available:
                    continue
                try:
                    target_relative = target.relative_to(root)
                except ValueError:
                    add("markdown_link_outside_release", name, number)
                    continue
                if (target_relative.parts and target_relative.parts[0] in LOCAL_ARCHIVES
                        and (local_header or number in paragraph_local)):
                    add("local_only_archive_reference", name, number, "info")
                else:
                    add("missing_local_markdown_target", name, number)
    for name in sorted(excluded_runtime):
        add("local_runtime_in_release", name)
    if not any((root / name).is_file() for name in ("LICENSE", "LICENSE.md", "LICENSE.txt")):
        add("root_license_needs_owner_decision", ".", severity="manual_review")
    counts = Counter(item["severity"] for item in findings)
    return {"schema_version": 1, "candidate_source": mode, "candidate_files": len(names),
            "status": "blocked" if counts["error"] else "pass",
            "counts": {key: counts[key] for key in ("error", "warning", "info", "manual_review")},
            "findings": findings}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="Release tree to inspect")
    parser.add_argument("--output-dir", type=Path, help="Write release-tree-report.json here; relative to --root")
    args = parser.parse_args()
    root = args.root.resolve()
    if not root.is_dir():
        parser.error("--root must be an existing directory")
    report_path = None
    if args.output_dir is not None:
        report_path = (root / args.output_dir).resolve() / REPORT_NAME
    result = audit(root, report_path)
    if report_path:
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if result["status"] == "blocked" else 0


if __name__ == "__main__":
    raise SystemExit(main())
