"""Manifest-bound image lifecycle with an in-memory device; never calls ADB."""
from copy import deepcopy
import json
from pathlib import Path, PurePosixPath
import shlex
import stat
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps.gallery_evidence import DATABASE, BIN_BASE, GalleryReader, image_metadata
from scripts.gallery import files as fixture
from scripts.gallery.fixtures import assets, DIRECTORIES


class MemoryDevice:
    def __init__(self):
        self.files, self.dirs, self.rows, self.calls = {}, set(), [], []
        self.manifest = None
        self.device_seconds = 1789876800
        self.mtimes = {}

    def reader(self, adb, serial, root, *, deadline, report):
        memory = self
        class Reader:
            canonical = root.replace("/sdcard/", "/storage/emulated/0/", 1)
            bin_root = BIN_BASE + canonical
            def _exists(self, path): return path == DATABASE or path in memory.files or path in memory.dirs
            def _stat(self, path):
                if path in memory.dirs:
                    return (stat.S_IFDIR | 0o755, 0, 0, 0, 0, 0, 1)
                return (stat.S_IFREG | 0o644, len(memory.files[path]), memory.mtimes.get(path, 0), 0, 0, 0, 1)
            def database(self): return deepcopy(memory.rows)
            def tree(self, root, **kwargs):
                directories = ["." if path == root else path[len(root)+1:] for path in sorted(memory.dirs)
                               if path == root or path.startswith(root + "/")]
                files = {path[len(root)+1:]: image_metadata(data) for path, data in memory.files.items()
                         if path.startswith(root + "/")}
                return {"directories": directories, "files": files}, {}
            def _run(self, args, *, output_limit):
                memory.calls.append(deepcopy(args))
                if args[0] == "date":
                    return str(memory.device_seconds).encode()
                elif args[0] == "touch":
                    memory.mtimes[args[-1]] = int(args[3][1:])
                elif args[0] == "mkdir":
                    path = args[-1]
                    while path.startswith(self.canonical):
                        memory.dirs.add(path)
                        path = str(PurePosixPath(path).parent)
                elif args[0] == "rm":
                    del memory.files[args[-1]]
                elif args[0] == "rmdir":
                    path = args[-1]
                    assert not any(p.startswith(path + "/") for p in memory.files)
                    assert not any(p.startswith(path + "/") for p in memory.dirs)
                    memory.dirs.remove(path)
                elif args[0] == "sqlite3":
                    query = args[-1]
                    assert self.canonical + "/" in query
                    assert "BEGIN IMMEDIATE; DELETE FROM media WHERE" in query
                    assert "DELETE FROM media;" not in query
                    memory.rows = []
                return b""
        reader = Reader()
        reader.report = report
        return reader

    def write(self, command, **kwargs):
        assert command[:4] == ["adb", "-s", "emulator-5554", "push"]
        assert len(command) == 6 and "input" not in kwargs
        local, target = Path(command[4]), command[5]
        assert local.is_file() and local.suffix == ".png"
        assert target.startswith("/storage/emulated/0/ResumeBench/") and target.endswith(".png")
        self.files[target] = local.read_bytes()
        assert self.manifest is not None and self.manifest.exists(), "ownership must precede image creation"
        return SimpleNamespace(returncode=0, stdout=b"1 file pushed.\n", stderr=b"[100%]\n")


class GalleryFixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)
        self.memory = MemoryDevice()
        self.addCleanup(patch.stopall)
        patch.object(fixture, "GalleryReader", side_effect=self.memory.reader).start()
        self.writer = patch.object(fixture.subprocess, "run", side_effect=self.memory.write).start()

    def prepare(self, task_id=2018, directory="seed", **kwargs):
        output = self.path / directory
        self.memory.manifest = kwargs.get("manifest_path") or output / "gallery_fixture_manifest.json"
        return fixture.prepare_gallery_files("adb", "emulator-5554", task_id, output, **kwargs)

    def test_create_reuse_reset_cleanup_and_recreate_keep_original_manifest(self):
        original = self.prepare()
        manifest = Path(original["manifest_path"])
        expected = assets(2018)
        root = "/storage/emulated/0/ResumeBench/2018"
        self.assertEqual(self.memory.files, {root + "/" + p: data for p, data in expected.items()})
        before_writes = self.writer.call_count
        result = self.prepare(directory="reuse", manifest_path=manifest)
        self.assertEqual(result["action"], "reused")
        self.assertEqual(self.writer.call_count, before_writes)
        path = next(iter(expected))
        self.memory.files[root + "/" + path] = b"changed by task"
        result = self.prepare(directory="reset", reset=True, manifest_path=manifest)
        self.assertEqual(result["action"], "reset")
        self.assertEqual(self.memory.files[root + "/" + path], expected[path])
        result = self.prepare(directory="cleanup", cleanup=True, manifest_path=manifest)
        self.assertEqual(result["action"], "cleaned")
        self.assertFalse(self.memory.files); self.assertFalse(self.memory.dirs)
        result = self.prepare(directory="recreate", reset=True, manifest_path=manifest)
        self.assertEqual(result["manifest_path"], str(manifest))

    def test_unknown_file_blocks_before_any_file_or_database_mutation(self):
        original = self.prepare()
        self.memory.files["/storage/emulated/0/ResumeBench/2018/foreign.png"] = b"not fixture"
        count, writes = len(self.memory.calls), self.writer.call_count
        with self.assertRaisesRegex(fixture.GalleryFixtureError, "Foreign media"):
            self.prepare(directory="refused", reset=True, manifest_path=Path(original["manifest_path"]))
        self.assertFalse(any(c[0] in {"rm", "rmdir", "sqlite3", "mkdir"} for c in self.memory.calls[count:]))
        self.assertEqual(self.writer.call_count, writes)

    def test_missing_manifest_or_cross_device_manifest_cannot_authorize_reset(self):
        for options in ({"reset": True}, {"cleanup": True}):
            with self.assertRaises(fixture.GalleryFixtureError): self.prepare(**options)
        self.assertFalse(self.memory.calls)
        result = self.prepare()
        manifest = Path(result["manifest_path"])
        document = json.loads(manifest.read_text()); document["serial"] = "other-emulator"
        manifest.write_text(json.dumps(document))
        calls = len(self.memory.calls)
        with self.assertRaisesRegex(fixture.GalleryFixtureError, "does not match"):
            self.prepare(directory="bad-owner", reset=True, manifest_path=manifest)
        self.assertEqual(len(self.memory.calls), calls)

    def test_existing_unowned_scope_does_not_get_a_fabricated_manifest(self):
        self.memory.dirs.add("/storage/emulated/0/ResumeBench/2019")
        with self.assertRaisesRegex(fixture.GalleryFixtureError, "Unowned"):
            self.prepare(task_id=2019)
        self.assertFalse((self.path / "seed/gallery_fixture_manifest.json").exists())
        self.writer.assert_not_called()

    def test_owned_trash_mirror_is_removed_but_unrelated_scope_is_untouched(self):
        original = self.prepare()
        root = "/storage/emulated/0/ResumeBench/2018"
        mirror = BIN_BASE + root
        first_path = next(iter(assets(2018)))
        self.memory.dirs.update([mirror, mirror + "/RB2018Recovery"])
        self.memory.files[mirror + "/" + first_path] = self.memory.files.pop(root + "/" + first_path)
        sibling = "/storage/emulated/0/ResumeBench/2019/RB2019Rotate/keep.png"
        self.memory.files[sibling] = b"unrelated"
        self.prepare(directory="reset-trash", reset=True, manifest_path=Path(original["manifest_path"]))
        self.assertEqual(self.memory.files[sibling], b"unrelated")
        self.assertFalse(any(p.startswith(mirror) for p in self.memory.files))
        self.assertFalse(any("2019" in str(call) for call in self.memory.calls))

    def test_no_reset_refuses_modified_media_and_retains_failure_receipt(self):
        result = self.prepare(task_id=2019)
        root = "/storage/emulated/0/ResumeBench/2019"
        self.memory.files[root + "/RB2019Rotate/arrow.png"] = b"modified"
        with self.assertRaisesRegex(fixture.GalleryFixtureError, "authorize reset"):
            self.prepare(task_id=2019, directory="not-reset", manifest_path=Path(result["manifest_path"]))
        report = json.loads((self.path / "not-reset/gallery_fixture_result.json").read_text())
        self.assertEqual(report["status"], "error")
        self.assertEqual(report["model_calls"], 0)

    def test_push_uses_exact_owned_files_and_removes_local_temporary_files(self):
        result = self.prepare(task_id=2019)
        expected = {"/storage/emulated/0/ResumeBench/2019/" + p for p in assets(2019)}
        calls = self.writer.call_args_list
        self.assertEqual({call.args[0][-1] for call in calls}, expected)
        self.assertTrue(all(not Path(call.args[0][-2]).exists() for call in calls))
        operations = [op for op in result["operations"] if op["operation"] == "write_owned_png"]
        self.assertEqual(len(operations), 2)
        self.assertTrue(all(op["transport"] == "adb_push" and op["stdout"] == "1 file pushed." for op in operations))

    def test_failed_push_keeps_original_manifest_and_failure_receipt(self):
        self.writer.side_effect = None
        self.writer.return_value = SimpleNamespace(returncode=1, stdout=b"", stderr=b"push failed")
        with self.assertRaisesRegex(fixture.GalleryFixtureError, "write failed"):
            self.prepare()
        command = self.writer.call_args.args[0]
        self.assertFalse(Path(command[-2]).exists())
        self.assertTrue((self.path / "seed/gallery_fixture_manifest.json").exists())
        report = json.loads((self.path / "seed/gallery_fixture_result.json").read_text())
        self.assertEqual(report["status"], "error")
        self.assertEqual(report["operations"][-1]["returncode"], 1)
        self.assertEqual(report["operations"][-1]["stderr"], "push failed")

    def test_absent_root_with_linked_existing_ancestor_never_mutates(self):
        root = "/storage/emulated/0/ResumeBench/2018"
        for linked in ("/storage/emulated/0/ResumeBench", BIN_BASE, BIN_BASE + "/storage"):
            with self.subTest(linked=linked):
                calls = []
                def adb_read(arguments, *, output_limit):
                    calls.append(arguments)
                    if arguments[0] == "sh":
                        path = shlex.split(arguments[-1])[3]
                        return b"no" if path in (root, BIN_BASE + root) else b"yes"
                    if arguments[0] == "stat":
                        mode = "a1ff" if arguments[-1] == linked else "41ed"
                        return (mode + "|0|0|0|0|0|1\n").encode()
                    raise AssertionError("Unexpected operation before ancestor rejection: " + str(arguments))
                with patch.object(fixture, "GalleryReader", GalleryReader), patch.object(GalleryReader, "_run", side_effect=adb_read):
                    with self.assertRaisesRegex(fixture.GalleryFixtureError, "symbolic_link"):
                        self.prepare(directory="linked-" + str(len(linked)))
                self.assertFalse(any(call[0] in {"am", "rm", "rmdir", "sqlite3", "mkdir"} for call in calls))
                self.writer.assert_not_called()

    def test_sdcard_database_alias_is_rejected_before_reset_deletion(self):
        initial = self.prepare()
        manifest = Path(initial["manifest_path"])
        self.writer.reset_mock()
        calls = []
        root = "/storage/emulated/0/ResumeBench/2018"
        path = "/sdcard/ResumeBench/2018/RB2018Recovery/restore.png"
        def adb_read(arguments, *, output_limit):
            calls.append(arguments)
            if arguments[0] == "sh":
                target = shlex.split(arguments[-1])[3]
                return b"no" if target in (root, BIN_BASE + root) else b"yes"
            if arguments[0] == "stat": return b"41ed|0|0|0|0|0|1\n"
            if arguments[0] == "am": return b""
            if arguments[0] == "sqlite3" and "-readonly" in arguments:
                values = ["1", "restore.png".encode().hex(), path.encode().hex(), path.rsplit("/", 1)[0].encode().hex(), "0", "0", "1", "10"]
                return ("|".join(values) + "\n").encode()
            raise AssertionError("Unexpected operation before alias rejection: " + str(arguments))
        with patch.object(fixture, "GalleryReader", GalleryReader), patch.object(GalleryReader, "_run", side_effect=adb_read):
            with self.assertRaisesRegex(fixture.GalleryFixtureError, "path_or_trash_state_mismatch"):
                self.prepare(directory="alias-reset", reset=True, manifest_path=manifest)
        self.assertFalse(any(call[0] in {"rm", "rmdir", "mkdir"} or
                             (call[0] == "sqlite3" and "-readonly" not in call) for call in calls))
        self.writer.assert_not_called()


if __name__ == "__main__": unittest.main()
