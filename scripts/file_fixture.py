"""External setup and explicit cleanup of registered task-owned file trees.

Call only while the Agent and apps are not writing these trees. A durable host
manifest precedes every first mutation. Reset/cleanup require that manifest,
operate on enumerated paths, and never clear app data or recursively delete a
directory. Shared-storage inventories detect observed changes; they are not an
atomic filesystem transaction or proof of an inode's identity.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path, PurePosixPath
import shlex
import stat
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.evaluation.apps.file_evidence import (
    FileEvidenceError, FilesReader, read_files_snapshot,
    validate_files_rule, validate_files_snapshot,
)
from resumebench.core.instances import get_instance

SCHEMA = "resumebench_owned_files_v1"
TASK_IDS = {2012, 2013, 2014, 2015, 2142, 2143, 2144}
PARENT = "/sdcard/ResumeBench"


class FixtureError(ValueError):
    """Preparation failed; report/manifest remain available for manual recovery."""

    def __init__(self, message, *, report=None):
        super().__init__(message)
        self.report = report


def _stamp():
    return datetime.now(timezone.utc).isoformat()


def _durable_json(path, value, *, exclusive=False):
    """Write complete private JSON, then sync both the file and its directory."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FixtureError("Host manifest/report must not be a symbolic link")
    descriptor, temporary = tempfile.mkstemp(prefix=".file-fixture-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            json.dump(value, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        if exclusive:
            os.link(temporary, path)  # Never replace an earlier ownership record.
            os.unlink(temporary)
        else:
            os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def instance_file_spec(record, *, source_task_id=None):
    """Validate parameter bindings before any preparation or config generation.

    Parameter instances inherit an operation, never an old task's storage or
    manifest identity. This first family deliberately permits flat text files
    only; extending it requires an explicit new contract.
    """
    if not isinstance(record, dict):
        raise FixtureError("A registered file instance is required")
    if record.get("source_task_id") == 2143:
        if source_task_id not in (None, 2143):
            raise FixtureError("File operation binding differs")
        from scripts.filemanager.directory_instances import fixture_spec
        return fixture_spec(record)
    tid, source, p = record.get("task_id"), record.get("source_task_id"), record.get("parameters")
    apps = {2012: "net.gsantner.markor", 2013: "net.gsantner.markor", 2015: "org.fossify.filemanager"}
    if (type(tid) is not int or tid <= 2033 or source not in apps
            or (source_task_id is not None and source != source_task_id)
            or record.get("app") != apps[source] or not isinstance(p, dict)):
        raise FixtureError("File instance identity or operation binding is invalid")
    try:
        env = {"android_api": 31, "app_version": "2.10.9" if source in (2012, 2013) else "1.6.1",
               "width": 1080, "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}
        root, canonical = f"{PARENT}/{tid}", f"/storage/emulated/0/ResumeBench/{tid}"
        if (p["root"] != root or p["canonical_root"] != canonical or p["environment"] != env
                or p["directories"] != ["."] or p["encoding"] != "UTF-8"
                or p["shared_max_decisions"] != 20):
            raise FixtureError("File instance root, environment or budget differs from its contract")
        initial, goal = p["initial_files"], p["goal_files"]
        protected, target = p["protected_filename"], p["target_filename"]
        names = set(initial) | set(goal)
        import re
        if (not all(isinstance(n, str) and re.fullmatch(r"[A-Za-z0-9_-]+\.txt", n) for n in names)
                or any(not isinstance(t, str) or "\n" in t or "\r" in t
                       for t in [*initial.values(), *goal.values()])
                or protected == target or p["preserve_paths"] != [protected]
                or len(p["allowed_paths"]) != len(names) or set(p["allowed_paths"]) != names):
            raise FixtureError("File instance filenames, exact text or protection scope is invalid")
        if source == 2012:
            expected_initial = {protected: p["protected_text"]}
            expected_goal = {target: p["final_text"], protected: p["protected_text"]}
            if (p["target_editor_title"] != target[:-4]
                    or not p["partial_text"] or not p["remaining_text"]
                    or p["final_text"] != p["partial_text"] + " " + p["remaining_text"]
                    or p["initial_absent_paths"] != [target]
                    or p["baseline_launch_uri"] != "file://" + PARENT
                    or p["entry_launch_uri"] != "file://" + root
                    or p["takeover_timeout_seconds"] != 90 or p["takeover_max_transitions"] != 6):
                raise FixtureError("Create-note instance parameters are inconsistent")
        elif source == 2013:
            expected_initial = {target: p["initial_text"], protected: p["protected_text"]}
            expected_goal = {target: p["final_text"], protected: p["protected_text"]}
            if (p["append_separator"] != " " or p["append_payload"] != " " + p["append_text"]
                    or not p["append_text"] or p["final_text"] != p["initial_text"] + p["append_payload"]
                    or p["target_editor_title"] != target[:-4]
                    or p["protected_editor_title"] != protected[:-4]
                    or p["baseline_launch_uri"] != "file://" + PARENT
                    or p["entry_launch_uri"] != "file://" + root
                    or p["takeover_timeout_seconds"] != 45 or p["takeover_max_transitions"] != 1):
                raise FixtureError("Append-note instance parameters are inconsistent")
        else:
            old = p["source_filename"]
            expected_initial = {old: p["original_content"], protected: p["protected_text"]}
            expected_goal = {target: p["original_content"], protected: p["protected_text"]}
            if (len({old, target, protected}) != 3 or p["extension"] != "txt"
                    or old != p["source_basename"] + ".txt" or target != p["target_basename"] + ".txt"
                    or p["initial_absent_paths"] != [target] or p["goal_absent_paths"] != [old]
                    or p["baseline_launch_uri"] != "file:///storage/emulated/0/ResumeBench"
                    or p["entry_launch_uri"] != "file://" + canonical
                    or p["launch_action"] != "android.intent.action.VIEW" or p["launch_mime_type"] != "resource/folder"
                    or p["takeover_timeout_seconds"] != 90 or p["takeover_max_transitions"] != 4
                    or p["takeover_long_click_ms"] != 600):
                raise FixtureError("Rename-file instance parameters are inconsistent")
        if initial != expected_initial or goal != expected_goal:
            raise FixtureError("File instance initial/goal inventory differs from declared operation")
        if record.get("scenario_id") != p["proposed_scenario_id"]:
            raise FixtureError("File instance scenario binding differs")
    except (KeyError, TypeError, AttributeError) as exc:
        raise FixtureError("Missing or malformed file instance parameter") from exc
    return {"files": dict(initial), "directories": list(p["directories"]),
            "allowed_paths": list(p["allowed_paths"])}


def _spec(serial, task_id, files, directories, allowed_paths, *, allowed_directories=None):
    if type(task_id) is not int:
        raise FixtureError("A registered file task ID is required")
    if task_id not in TASK_IDS:
        declared = instance_file_spec(get_instance(task_id))
        if (files != declared["files"] or directories != declared["directories"]
                or allowed_paths != declared["allowed_paths"]
                or allowed_directories != declared.get("allowed_directories")):
            raise FixtureError("File instance preparation must match its declared parameter inventory")
    if not isinstance(serial, str) or not serial or any(c.isspace() or ord(c) < 32 for c in serial):
        raise FixtureError("An explicit device serial is required")
    if not isinstance(files, dict) or any(not isinstance(text, str) for text in files.values()):
        raise FixtureError("Initial files must map relative paths to UTF-8 text")
    if (not isinstance(allowed_paths, list) or any(not isinstance(p, str) for p in allowed_paths)
            or len(set(allowed_paths)) != len(allowed_paths) or not set(files) <= set(allowed_paths)):
        raise FixtureError("Unique allowed file paths must include every initial file")
    if allowed_directories is not None and (
            not isinstance(allowed_directories, list)
            or any(not isinstance(p, str) for p in allowed_directories)
            or len(set(allowed_directories)) != len(allowed_directories)
            or not set(directories) <= set(allowed_directories)):
        raise FixtureError("Allowed directories must be unique and contain the complete initial tree")
    root = PARENT + "/" + str(task_id)
    rule = {"source": "android_files", "package": "org.resumebench.fixture", "root": root,
            "expectation": "file_set", "directories": directories,
            "files": {p: {"text": text} for p, text in files.items()}}
    try:
        validate_files_rule(rule)
        if allowed_directories is not None:
            validate_files_rule({**rule, "directories": allowed_directories})
        validate_files_rule({**rule, "files": {p: {"text": ""} for p in allowed_paths}})
    except FileEvidenceError as exc:
        raise FixtureError(str(exc)) from exc
    spec = {"device_serial": serial, "task_id": task_id, "root": root,
            "initial_files": dict(sorted(files.items())), "directories": sorted(directories),
            "allowed_paths": sorted(allowed_paths)}
    # Omit the new field for unchanged tasks so old ownership manifests remain valid.
    if allowed_directories is not None:
        spec["allowed_directories"] = sorted(allowed_directories)
    return spec


def _tree(snapshot):
    if snapshot["status"] == "absent":
        return None
    return {"directories": sorted(snapshot["directories"]),
            "files": {p: item["text"] for p, item in sorted(snapshot["files"].items())}}


class FileFixture:
    """Bounded ADB setup for one task; independent of GUI/model execution."""

    def __init__(self, adb_path, serial, task_id, files, directories, allowed_paths, output_dir, *, allowed_directories=None):
        self.spec = _spec(serial, task_id, files, directories, allowed_paths, allowed_directories=allowed_directories)
        self.root, self.serial = self.spec["root"], serial
        self.adb_path = str(adb_path)
        self.output_dir = Path(output_dir).resolve()
        self.deadline = time.monotonic() + 240.0
        self.report = {"status": "running", "task_id": task_id, "root": self.root,
                       "device_serial": serial, "model_calls": 0, "started_at": _stamp(),
                       "manifest_path": None, "operations": [], "mutation_count": 0}
        # Validate executable/device arguments without issuing any command.
        FilesReader(adb_path, serial, self.root, deadline=self.deadline)

    def _reader(self):
        return FilesReader(self.adb_path, self.serial, self.root,
                           deadline=self.deadline, report=self.report)

    def _presence(self):
        reader = self._reader()
        if reader._run(["readlink", "-f", "/sdcard"], output_limit=128) != b"/storage/emulated/0\n":
            raise FixtureError("Unsupported sdcard alias or Android user")
        base = reader._stat("/storage/emulated/0")
        if not stat.S_ISDIR(base[0]):
            raise FixtureError("Shared storage is not an ordinary directory")

        def exists(path):
            # Permission failure is not absence. Inspect the nearest existing
            # directory before using test; include dangling symbolic links.
            parent = str(PurePosixPath(path).parent)
            script = ("test -r " + shlex.quote(parent) + " && test -x " + shlex.quote(parent)
                      + " || exit 61; if [ -e " + shlex.quote(path) + " ] || [ -L "
                      + shlex.quote(path) + " ]; then printf present; else printf absent; fi")
            output = reader._run(["sh", "-c", script], output_limit=16)
            if output not in (b"present", b"absent"):
                raise FixtureError("Malformed owned-root presence evidence")
            return output == b"present"

        if not exists(PARENT):
            return {"root_exists": False, "parent_exists": False, "base_metadata": base}
        parent_stat = reader._stat(PARENT)
        if not stat.S_ISDIR(parent_stat[0]):
            raise FixtureError("ResumeBench parent must be an ordinary directory")
        root_exists = exists(self.root)
        root_stat = reader._stat(self.root) if root_exists else None
        if root_stat is not None and not stat.S_ISDIR(root_stat[0]):
            raise FixtureError("Task root must be an ordinary directory")
        return {"root_exists": root_exists, "parent_exists": True,
                "base_metadata": base, "parent_metadata": parent_stat, "root_metadata": root_stat}

    def _observe(self):
        first, second = self._presence(), self._presence()
        if first != second:
            raise FixtureError("Owned-root presence changed during inspection")
        if not first["root_exists"]:
            return {"status": "absent", "root": self.root, "model_calls": 0,
                    "parent_exists": first["parent_exists"], "presence_evidence": first,
                    "observed_at": _stamp()}
        snapshot = read_files_snapshot(self.adb_path, self.serial, self.root, deadline=self.deadline)
        self.report["operations"].extend(snapshot.get("operations", []))
        validate_files_snapshot(snapshot, self.root)
        return snapshot

    def _run_mutation(self, arguments, *, push=False):
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise FixtureError("File preparation deadline expired")
        operation = {"arguments": arguments, "mutation": True, "started_at": _stamp()}
        self.report["operations"].append(operation)
        command = [self.adb_path, "-s", self.serial]
        command += arguments if push else ["shell", shlex.join(arguments)]
        try:
            result = subprocess.run(command, capture_output=True, check=False,
                                    timeout=min(30.0, remaining))
        except (OSError, subprocess.SubprocessError) as exc:
            operation["error_type"] = type(exc).__name__
            raise FixtureError("ADB mutation failed; inspect durable manifest before retry") from exc
        operation.update(returncode=result.returncode, stdout_bytes=len(result.stdout),
                         stderr=result.stderr[:4096].decode("utf-8", errors="replace"), finished_at=_stamp())
        if result.returncode != 0 or (result.stderr and not push):
            raise FixtureError("ADB mutation failed; inspect durable manifest before retry")
        self.report["mutation_count"] += 1

    def _shell(self, arguments):
        self._run_mutation(arguments)

    def _push(self, path, text):
        # Host staging is outside the phone tree. No untracked device temp file.
        with tempfile.TemporaryDirectory(prefix="file-fixture-", dir=self.output_dir) as directory:
            source = Path(directory) / "content.txt"
            source.write_bytes(text.encode("utf-8"))
            self._run_mutation(["push", str(source), self.root + "/" + path], push=True)

    def _owned(self, snapshot):
        if snapshot["status"] == "absent":
            return
        if (set(snapshot["directories"]) - set(self.spec.get("allowed_directories", self.spec["directories"]))
                or set(snapshot["files"]) - set(self.spec["allowed_paths"])):
            raise FixtureError("Unknown files or directories exist; refusing mutation")

    def _assert_current(self, snapshot):
        current = self._observe()
        self._owned(current)
        if _tree(current) != _tree(snapshot):
            raise FixtureError("Task files changed before mutation")
        return current

    def _verify_after(self, expected):
        snapshot = self._observe()
        self.report["last_observed"] = snapshot
        self._owned(snapshot)
        if _tree(snapshot) != expected:
            raise FixtureError("Mutation did not produce the expected complete file tree")
        return snapshot

    def _load_manifest(self, path):
        path = Path(path)
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 8_388_608:
            raise FixtureError("A regular durable fixture manifest is required")
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise FixtureError("Cannot read the previous fixture manifest") from exc
        if (not isinstance(manifest, dict) or manifest.get("schema") != SCHEMA
                or manifest.get("ownership") != "created_by_fixture"
                or manifest.get("spec") != self.spec):
            raise FixtureError("Fixture manifest does not match device, task or declared path/content contract")
        return path.resolve()

    def prepare(self, *, reset=False, manifest_path=None, cleanup=False):
        try:
            return self._prepare(reset=reset, manifest_path=manifest_path, cleanup=cleanup)
        except Exception as exc:
            self.report.update(status="error", error_type=type(exc).__name__, error=str(exc), finished_at=_stamp())
            _durable_json(self.output_dir / "file_fixture_result.json", self.report)
            raise FixtureError(str(exc), report=self.report) from exc

    def _prepare(self, *, reset, manifest_path, cleanup):
        if type(reset) is not bool or type(cleanup) is not bool or (reset and cleanup):
            raise FixtureError("Choose preparation, explicit reset, or explicit cleanup")
        if (reset or cleanup) and manifest_path is None:
            raise FixtureError("Reset/cleanup require the previous fixture manifest")
        manifest = self._load_manifest(manifest_path) if manifest_path is not None else None
        self.report["manifest_path"] = str(manifest) if manifest else None
        # Every run may use a fresh host output directory, including reset.
        # Establish staging/report storage before deleting any owned device file.
        self.output_dir.mkdir(parents=True, exist_ok=True)
        before = current = self._observe()
        self.report["before"] = before
        initial = {"directories": self.spec["directories"], "files": self.spec["initial_files"]}
        if not reset and not cleanup and _tree(current) == initial:
            return self._finish("reused_readonly", current)
        empty = _tree(current) in (None, {"directories": ["."], "files": {}})
        if not reset and not cleanup:
            if not empty:
                raise FixtureError("Existing task root is not the exact initial state; explicit owned reset required")
            if manifest is not None:
                raise FixtureError("Previously owned incomplete/cleaned fixture requires explicit reset")
            manifest = self.output_dir / "file_fixture_manifest.json"
            _durable_json(manifest, {"schema": SCHEMA, "ownership": "created_by_fixture", "created_at": _stamp(),
                                     "spec": self.spec, "before": before}, exclusive=True)
            self.report["manifest_path"] = str(manifest)
        self._owned(current)

        if reset or cleanup:
            # All bytes may be wrong after an Agent trial. Ownership is the
            # prior exact path contract, never a guess from a matching filename.
            for path in sorted(current.get("files", {})):
                current = self._assert_current(current)
                expected = _tree(current)
                del expected["files"][path]
                self._shell(["rm", "--", self.root + "/" + path])
                current = self._verify_after(expected)
        if reset and not cleanup:
            # Remove only declared task-created directories; rmdir rejects any
            # unobserved contents and never recursively deletes a user tree.
            for path in sorted(set(current.get("directories", [])) - set(self.spec["directories"]),
                               key=lambda p: (-p.count("/"), p)):
                current = self._assert_current(current)
                expected = _tree(current)
                expected["directories"].remove(path)
                self._shell(["rmdir", "--", self.root + "/" + path])
                current = self._verify_after(expected)
        if cleanup:
            for path in sorted(set(current.get("directories", [])) - {"."}, key=lambda p: (-p.count("/"), p)):
                current = self._assert_current(current)
                expected = _tree(current)
                expected["directories"].remove(path)
                self._shell(["rmdir", "--", self.root + "/" + path])
                current = self._verify_after(expected)
            if _tree(current) not in (None, {"directories": ["."], "files": {}}):
                raise FixtureError("Cleanup did not leave an absent or verified empty task root")
            return self._finish("cleaned", current)

        current = self._assert_current(current)
        if current["status"] == "absent":
            if not current["parent_exists"]:
                self._shell(["mkdir", "--", PARENT])
                current = self._observe()
                if current["status"] != "absent" or not current["parent_exists"]:
                    raise FixtureError("Task root appeared while creating parent")
            current = self._assert_current(current)
            self._shell(["mkdir", "--", self.root])
            current = self._verify_after({"directories": ["."], "files": {}})
        for path in sorted(set(self.spec["directories"]) - set(current["directories"]), key=lambda p: (p.count("/"), p)):
            current = self._assert_current(current)
            expected = _tree(current)
            expected["directories"] = sorted(expected["directories"] + [path])
            self._shell(["mkdir", "--", self.root + "/" + path])
            current = self._verify_after(expected)
        for path, text in self.spec["initial_files"].items():
            current = self._assert_current(current)
            if path in current["files"]:
                raise FixtureError("Refusing to overwrite a file without first removing it in explicit reset")
            expected = _tree(current)
            expected["files"][path] = text
            self._push(path, text)
            current = self._verify_after(expected)
        if _tree(current) != initial:
            raise FixtureError("Prepared file tree does not match complete initial contract")
        return self._finish("reset" if reset else "created", current)

    def _finish(self, action, after):
        self.report.update(status="ok", action=action, after=after, finished_at=_stamp())
        _durable_json(self.output_dir / "file_fixture_result.json", self.report)
        return self.report


def prepare_files(adb_path, serial, task_id, files, directories, allowed_paths, output_dir,
                  *, reset=False, manifest_path=None, cleanup=False, allowed_directories=None):
    """Return a private report including manifest path and before/after evidence.

    ``allowed_paths`` lists every file the task may create/move/rename, while
    ``directories`` includes '.' and all of their parent directories. Optional
    ``allowed_directories`` binds extra directories the task may create; owned
    reset removes these exact extra directories before reseeding. Supplying
    a manifest alone does not authorize destructive work: pass reset=True or
    cleanup=True. Exact existing initial trees can be reused without mutation;
    such reuse alone does not establish ownership or permit later cleanup.
    """
    fixture = FileFixture(adb_path, serial, task_id, files, directories, allowed_paths, output_dir,
                          allowed_directories=allowed_directories)
    return fixture.prepare(reset=reset, manifest_path=manifest_path, cleanup=cleanup)
