"""File fixture ownership and failure recovery without a device or model."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shlex
import stat
import subprocess
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

from scripts import file_fixture as fixture
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SOURCE, SCOPE, FileEvidenceError


class MemoryTree:
    def __init__(self, *, directories=None, files=None, parent=True):
        self.directories = None if directories is None else set(directories)
        self.files = dict(files or {})
        self.parent = parent
        self.mutations = []
        self.fail_push_once = False
        self.manifest = None
        self.sibling_files = {"2015/personal.txt": "outside active root"}

    def observe(self):
        root = "/sdcard/ResumeBench/2012"
        if self.directories is None:
            return {"status": "absent", "root": root, "parent_exists": self.parent, "model_calls": 0}
        return {"source": SOURCE, "scope": SCOPE, "root": root, "status": "ok",
                "consistency": CONSISTENCY, "model_calls": 0, "directories": sorted(self.directories),
                "files": {path: {"text": text, "sha256": hashlib.sha256(text.encode()).hexdigest(),
                                 "bytes": len(text.encode())} for path, text in self.files.items()},
                "operations": []}

    def _authorized(self):
        if self.manifest is None or not self.manifest.is_file():
            raise AssertionError("device mutated before durable host manifest")
        manifest = json.loads(self.manifest.read_text())
        if manifest["ownership"] != "created_by_fixture":
            raise AssertionError("missing ownership declaration")

    def shell(self, arguments):
        self._authorized()
        self.mutations.append(arguments)
        command, separator, absolute = arguments
        assert separator == "--"
        if absolute == "/sdcard/ResumeBench":
            assert command == "mkdir" and not self.parent
            self.parent = True
            return
        if absolute == "/sdcard/ResumeBench/2012":
            assert command == "mkdir" and self.directories is None
            self.directories = {"."}
            return
        assert absolute.startswith("/sdcard/ResumeBench/2012/")
        path = absolute.removeprefix("/sdcard/ResumeBench/2012/")
        if command == "mkdir":
            self.directories.add(path)
        elif command == "rm":
            del self.files[path]
        elif command == "rmdir":
            assert not any(item.startswith(path + "/") for item in self.files)
            assert not any(item.startswith(path + "/") for item in self.directories)
            self.directories.remove(path)
        else:
            raise AssertionError(command)

    def push(self, path, text):
        self._authorized()
        self.mutations.append(["push", path])
        assert path not in self.files
        self.files[path] = text
        if self.fail_push_once:
            self.fail_push_once = False
            raise fixture.FixtureError("simulated transport failure after write")


class FileFixtureTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.output = Path(self.temp.name)
        self.files = {"Inbox/one.txt": "First item\n", "Inbox/two.txt": "Second item\n",
                      "keep.txt": "Keep unchanged."}
        self.directories = [".", "Archive", "Inbox"]
        self.allowed = list(self.files) + ["Archive/one.txt", "Archive/two.txt"]

    def make_fixture(self, tree, **overrides):
        args = dict(adb_path="/fake/adb", serial="emulator-5554", task_id=2012,
                    files=self.files, directories=self.directories, allowed_paths=self.allowed,
                    output_dir=self.output)
        args.update(overrides)
        worker = fixture.FileFixture(**args)
        worker._observe = Mock(side_effect=tree.observe)
        worker._shell = Mock(side_effect=tree.shell)
        worker._push = Mock(side_effect=tree.push)
        tree.manifest = self.output / "file_fixture_manifest.json"
        return worker

    def create(self, tree=None):
        tree = tree or MemoryTree()
        worker = self.make_fixture(tree)
        result = worker.prepare()
        return tree, result

    def test_first_creation_persists_complete_manifest_before_every_device_write(self):
        tree, result = self.create(MemoryTree(parent=False))
        self.assertEqual(result["action"], "created")
        self.assertEqual(result["before"]["status"], "absent")
        self.assertEqual(tree.files, self.files)
        self.assertEqual(tree.directories, set(self.directories))
        manifest = json.loads(Path(result["manifest_path"]).read_text())
        self.assertEqual(manifest["spec"]["initial_files"], self.files)
        self.assertEqual(manifest["spec"]["allowed_paths"], sorted(self.allowed))
        self.assertEqual(manifest["spec"]["device_serial"], "emulator-5554")
        self.assertEqual(manifest["spec"]["root"], "/sdcard/ResumeBench/2012")
        self.assertEqual(tree.mutations[0], ["mkdir", "--", "/sdcard/ResumeBench"])
        self.assertEqual(tree.sibling_files, {"2015/personal.txt": "outside active root"})

    def test_preexisting_empty_task_directory_can_be_initialized(self):
        tree, result = self.create(MemoryTree(directories=["."]))
        self.assertEqual(result["action"], "created")
        self.assertNotIn(["mkdir", "--", "/sdcard/ResumeBench/2012"], tree.mutations)

    def test_exact_unowned_initial_state_is_readonly_reuse_without_claimed_ownership(self):
        tree = MemoryTree(directories=self.directories, files=self.files)
        result = self.make_fixture(tree).prepare()
        self.assertEqual(result["action"], "reused_readonly")
        self.assertIsNone(result["manifest_path"])
        self.assertEqual(tree.mutations, [])
        self.assertFalse((self.output / "file_fixture_manifest.json").exists())

    def test_unknown_nonempty_root_cannot_be_adopted_even_with_expected_filename(self):
        for files in ({"personal.txt": "private"}, {"keep.txt": "Keep unchanged."},
                      {**self.files, "keep.txt": "changed"}):
            with self.subTest(files=files):
                tree = MemoryTree(directories=self.directories, files=files)
                with self.assertRaisesRegex(fixture.FixtureError, "explicit owned reset"):
                    self.make_fixture(tree).prepare()
                self.assertEqual(tree.mutations, [])
                self.assertFalse((self.output / "file_fixture_manifest.json").exists())

    def test_reset_and_cleanup_require_manifest_before_any_device_read(self):
        for flag in ("reset", "cleanup"):
            worker = self.make_fixture(MemoryTree())
            with self.subTest(flag=flag), self.assertRaisesRegex(fixture.FixtureError, "previous fixture manifest"):
                worker.prepare(**{flag: True})
            worker._observe.assert_not_called()

    def test_changed_owned_state_requires_explicit_reset_not_just_manifest(self):
        tree, result = self.create()
        tree.files["keep.txt"] = "Agent typed a wrong value"
        tree.mutations.clear()
        with self.assertRaisesRegex(fixture.FixtureError, "explicit owned reset"):
            self.make_fixture(tree).prepare(manifest_path=result["manifest_path"])
        self.assertEqual(tree.mutations, [])

    def test_reset_restores_wrong_text_and_moved_files_within_declared_paths(self):
        tree, first = self.create()
        tree.files["Archive/one.txt"] = tree.files.pop("Inbox/one.txt")
        tree.files["keep.txt"] = "Agent typed a wrong value"
        tree.mutations.clear()
        result = self.make_fixture(tree).prepare(reset=True, manifest_path=first["manifest_path"])
        self.assertEqual(result["action"], "reset")
        self.assertEqual(tree.files, self.files)
        self.assertEqual(tree.mutations[0], ["rm", "--", "/sdcard/ResumeBench/2012/Archive/one.txt"])
        self.assertTrue(all("-r" not in command and "-rf" not in command for command in tree.mutations))

    def test_reset_in_new_output_directory_uses_real_host_staging_before_mock_adb_push(self):
        tree, first = self.create()
        tree.files["keep.txt"] = "Agent typed a wrong value"
        reset_output = self.output / "new-run" / "reset"
        self.assertFalse(reset_output.exists())
        worker = self.make_fixture(tree, output_dir=reset_output)
        del worker._push  # Exercise real tempfile staging, not the in-memory shortcut.
        staged_paths = []

        def upload(arguments, *, push=False):
            self.assertTrue(push)
            self.assertEqual(arguments[0], "push")
            source = Path(arguments[1])
            self.assertTrue(source.is_file())
            self.assertEqual(source.parent.parent, reset_output)
            staged_paths.append(source)
            relative = arguments[2].removeprefix("/sdcard/ResumeBench/2012/")
            tree.push(relative, source.read_text(encoding="utf-8"))

        worker._run_mutation = Mock(side_effect=upload)
        result = worker.prepare(reset=True, manifest_path=first["manifest_path"])
        self.assertEqual(result["action"], "reset")
        self.assertEqual(result["manifest_path"], first["manifest_path"])
        self.assertEqual(tree.files, self.files)
        self.assertEqual(len(staged_paths), len(self.files))
        self.assertTrue(all(not path.exists() for path in staged_paths))
        self.assertTrue((reset_output / "file_fixture_result.json").is_file())

    def test_reset_and_cleanup_refuse_unknown_files_and_directories_before_mutation(self):
        for flag in ("reset", "cleanup"):
            for unknown in ("file", "directory"):
                with tempfile.TemporaryDirectory() as directory, self.subTest(flag=flag, unknown=unknown):
                    old_output, self.output = self.output, Path(directory)
                    tree, result = self.create()
                    if unknown == "file":
                        tree.files["private.txt"] = "unrelated"
                    else:
                        tree.directories.add("Personal")
                    tree.mutations.clear()
                    with self.assertRaisesRegex(fixture.FixtureError, "Unknown files or directories"):
                        self.make_fixture(tree).prepare(**{flag: True}, manifest_path=result["manifest_path"])
                    self.assertEqual(tree.mutations, [])
                    self.output = old_output

    def test_cleanup_removes_only_declared_files_and_directories_leaves_root_and_siblings(self):
        tree, first = self.create()
        tree.files["Archive/two.txt"] = tree.files.pop("Inbox/two.txt")
        tree.mutations.clear()
        result = self.make_fixture(tree).prepare(cleanup=True, manifest_path=first["manifest_path"])
        self.assertEqual(result["action"], "cleaned")
        self.assertEqual(tree.files, {})
        self.assertEqual(tree.directories, {"."})
        self.assertEqual(tree.sibling_files, {"2015/personal.txt": "outside active root"})
        self.assertTrue(all(command[2].startswith("/sdcard/ResumeBench/2012/") for command in tree.mutations))

    def test_cleanup_is_idempotent_but_reseed_requires_explicit_reset(self):
        tree, first = self.create()
        manifest = first["manifest_path"]
        self.make_fixture(tree).prepare(cleanup=True, manifest_path=manifest)
        tree.mutations.clear()
        self.make_fixture(tree).prepare(cleanup=True, manifest_path=manifest)
        self.assertEqual(tree.mutations, [])
        with self.assertRaisesRegex(fixture.FixtureError, "requires explicit reset"):
            self.make_fixture(tree).prepare(manifest_path=manifest)
        self.make_fixture(tree).prepare(reset=True, manifest_path=manifest)
        self.assertEqual(tree.files, self.files)

    def test_missing_owned_root_can_be_cleaned_without_mutation_and_reset_recreated(self):
        tree, first = self.create()
        tree.directories, tree.files = None, {}
        tree.mutations.clear()
        result = self.make_fixture(tree).prepare(cleanup=True, manifest_path=first["manifest_path"])
        self.assertEqual(result["after"]["status"], "absent")
        self.assertEqual(tree.mutations, [])
        self.make_fixture(tree).prepare(reset=True, manifest_path=first["manifest_path"])
        self.assertEqual(tree.files, self.files)

    def test_interrupted_push_preserves_manifest_and_failure_report_then_explicit_reset_recovers(self):
        tree = MemoryTree()
        tree.fail_push_once = True
        with self.assertRaisesRegex(fixture.FixtureError, "simulated transport failure") as raised:
            self.make_fixture(tree).prepare()
        manifest = raised.exception.report["manifest_path"]
        self.assertTrue(Path(manifest).is_file())
        report = json.loads((self.output / "file_fixture_result.json").read_text())
        self.assertEqual(report["status"], "error")
        self.assertEqual(report["manifest_path"], manifest)
        self.assertEqual(len(tree.files), 1)
        with self.assertRaises(fixture.FixtureError):
            self.make_fixture(tree).prepare()
        self.make_fixture(tree).prepare(reset=True, manifest_path=manifest)
        self.assertEqual(tree.files, self.files)

    def test_manifest_mismatch_device_task_paths_or_initial_text_blocks_reads(self):
        tree, result = self.create()
        original = json.loads(Path(result["manifest_path"]).read_text())
        for key, value in (("device_serial", "other-device"), ("task_id", 2013),
                           ("root", "/sdcard/ResumeBench/2013"), ("initial_files", {}),
                           ("allowed_paths", ["private.txt"]), ("directories", ["."])):
            modified = deepcopy(original)
            modified["spec"][key] = value
            bad = self.output / "mismatched.json"
            bad.write_text(json.dumps(modified))
            worker = self.make_fixture(tree)
            with self.subTest(key=key), self.assertRaisesRegex(fixture.FixtureError, "does not match"):
                worker.prepare(reset=True, manifest_path=bad)
            worker._observe.assert_not_called()

    def test_symbolic_host_manifest_is_refused(self):
        tree, result = self.create()
        linked = self.output / "linked.json"
        linked.symlink_to(result["manifest_path"])
        with self.assertRaisesRegex(fixture.FixtureError, "regular durable"):
            self.make_fixture(tree).prepare(reset=True, manifest_path=linked)

    def test_existing_manifest_is_never_overwritten_on_new_creation(self):
        path = self.output / "file_fixture_manifest.json"
        path.write_text("old durable record")
        tree = MemoryTree()
        with self.assertRaises(fixture.FixtureError):
            self.make_fixture(tree).prepare()
        self.assertEqual(path.read_text(), "old durable record")
        self.assertEqual(tree.mutations, [])

    def test_paths_traversal_ambiguous_types_and_file_directory_overlap_are_rejected(self):
        for path in ("../personal.txt", "/sdcard/personal.txt", "Inbox/../personal.txt",
                     "Inbox//one.txt", "Inbox/./one.txt", "Inbox/one\n.txt", "", ".", "Archive"):
            with self.subTest(path=path), self.assertRaises(fixture.FixtureError):
                self.make_fixture(MemoryTree(), allowed_paths=self.allowed + [path])
        for override in ({"task_id": True}, {"task_id": 2011}, {"task_id": "2012"},
                         {"files": {"keep.txt": b"binary"}}, {"directories": [".", "."]},
                         {"directories": ["."]}, {"allowed_paths": []}, {"serial": ""},
                         {"serial": "emulator-5554 --extra"}):
            with self.subTest(override=override), self.assertRaises(fixture.FixtureError):
                self.make_fixture(MemoryTree(), **override)

    def test_missing_inventory_error_is_not_treated_as_absent_or_empty(self):
        tree = MemoryTree()
        worker = self.make_fixture(tree)
        worker._observe.side_effect = FileEvidenceError("symbolic_link_or_special_file_is_not_supported")
        with self.assertRaisesRegex(fixture.FixtureError, "symbolic_link"):
            worker.prepare()
        self.assertEqual(tree.mutations, [])
        self.assertFalse((self.output / "file_fixture_manifest.json").exists())

    def test_concurrent_change_between_read_and_delete_is_refused(self):
        tree, first = self.create()
        worker = self.make_fixture(tree)
        first_snapshot = tree.observe()
        tree.files["keep.txt"] = "changed during inspection"
        worker._observe.side_effect = [first_snapshot, tree.observe()]
        tree.mutations.clear()
        with self.assertRaisesRegex(fixture.FixtureError, "changed before mutation"):
            worker.prepare(reset=True, manifest_path=first["manifest_path"])
        self.assertEqual(tree.mutations, [])

    def test_unexpected_post_mutation_tree_aborts_without_retry(self):
        tree = MemoryTree()
        worker = self.make_fixture(tree)
        worker._push.side_effect = lambda path, text: tree.files.update({path: text, "unknown.txt": "new"})
        with self.assertRaisesRegex(fixture.FixtureError, "Unknown files or directories"):
            worker.prepare()
        self.assertEqual(worker._push.call_count, 1)
        self.assertEqual(json.loads((self.output / "file_fixture_result.json").read_text())["status"], "error")

    def test_adb_shell_tokens_are_quoted_once_and_timeout_does_not_retry(self):
        worker = self.make_fixture(MemoryTree())
        path = "/sdcard/ResumeBench/2012/literal $(id) `text`.txt"
        result = types.SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        with patch.object(fixture.subprocess, "run", return_value=result) as process:
            worker._run_mutation(["rm", "--", path])
        command = process.call_args.args[0]
        self.assertEqual(command[:4], ["/fake/adb", "-s", "emulator-5554", "shell"])
        self.assertEqual(shlex.split(command[4]), ["rm", "--", path])
        self.assertNotIn("shell", process.call_args.kwargs)
        with patch.object(fixture.subprocess, "run", side_effect=subprocess.TimeoutExpired("adb", 30)) as process:
            with self.assertRaisesRegex(fixture.FixtureError, "ADB mutation failed"):
                worker._run_mutation(["rm", "--", path])
        self.assertEqual(process.call_count, 1)
        self.assertEqual(worker.report["operations"][-1]["error_type"], "TimeoutExpired")

    def test_presence_probe_rejects_symlink_parent_special_root_and_unknown_alias(self):
        worker = self.make_fixture(MemoryTree())
        normal = (stat.S_IFDIR | 0o755, 0, 1, 1, 1, 1, 2)
        for invalid in (stat.S_IFLNK, stat.S_IFREG, stat.S_IFIFO):
            reader = Mock()
            reader._run.side_effect = [b"/storage/emulated/0\n", b"present"]
            reader._stat.side_effect = [normal, (invalid, 0, 1, 1, 1, 1, 1)]
            with self.subTest(mode=invalid), patch.object(worker, "_reader", return_value=reader), \
                    self.assertRaisesRegex(fixture.FixtureError, "parent must be an ordinary directory"):
                worker._presence()
        reader = Mock()
        reader._run.return_value = b"/storage/emulated/10\n"
        with patch.object(worker, "_reader", return_value=reader), self.assertRaisesRegex(fixture.FixtureError, "alias"):
            worker._presence()

    def test_changed_presence_and_error_snapshot_never_yield_absence(self):
        worker = self.make_fixture(MemoryTree())
        del worker._observe  # Use the real observe method with mocked read-only reader.
        with patch.object(worker, "_presence", side_effect=[{"root_exists": False}, {"root_exists": True}]), \
                self.assertRaisesRegex(fixture.FixtureError, "presence changed"):
            worker._observe()
        with patch.object(worker, "_presence", return_value={"root_exists": True}), \
                patch.object(fixture, "read_files_snapshot", return_value={"status": "error", "reason": "permission"}), \
                self.assertRaises(FileEvidenceError):
            worker._observe()


class TaskCreatedDirectoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.output = Path(temp.name)
        self.tree = MemoryTree()
        self.tree.manifest = self.output / 'file_fixture_manifest.json'

    def worker(self, allowed=('.', 'Reports')):
        worker = fixture.FileFixture('/fake/adb', 'test-device', 2012,
            {'keep.txt': 'Keep unchanged.'}, ['.'], ['keep.txt'], self.output,
            allowed_directories=list(allowed))
        worker._observe = Mock(side_effect=self.tree.observe)
        worker._shell = Mock(side_effect=self.tree.shell)
        worker._push = Mock(side_effect=self.tree.push)
        return worker

    def test_created_directory_is_not_seeded_and_owned_reset_removes_only_it(self):
        first = self.worker().prepare()
        self.assertEqual(self.tree.directories, {'.'})
        self.tree.directories.add('Reports')
        self.tree.mutations.clear()
        self.worker().prepare(reset=True, manifest_path=first['manifest_path'])
        self.assertEqual(self.tree.directories, {'.'})
        self.assertEqual(self.tree.files, {'keep.txt': 'Keep unchanged.'})
        self.assertIn(['rmdir', '--', '/sdcard/ResumeBench/2012/Reports'], self.tree.mutations)
        self.assertEqual(self.tree.sibling_files, {'2015/personal.txt': 'outside active root'})

    def test_unknown_directory_or_content_in_allowed_directory_blocks_all_mutation(self):
        first = self.worker().prepare()
        for kind in ('directory', 'file'):
            self.tree.directories = {'.', 'Reports'}
            self.tree.files = {'keep.txt': 'Keep unchanged.'}
            if kind == 'directory':
                self.tree.directories.add('Personal')
            else:
                self.tree.files['Reports/personal.txt'] = 'Do not delete.'
            self.tree.mutations.clear()
            with self.subTest(kind=kind), self.assertRaisesRegex(fixture.FixtureError, 'Unknown'):
                self.worker().prepare(reset=True, manifest_path=first['manifest_path'])
            self.assertEqual(self.tree.mutations, [])

    def test_manifest_cannot_expand_directory_ownership_after_creation(self):
        first = self.worker().prepare()
        self.tree.mutations.clear()
        worker = self.worker(('.', 'Reports', 'Personal'))
        with self.assertRaisesRegex(fixture.FixtureError, 'does not match'):
            worker.prepare(reset=True, manifest_path=first['manifest_path'])
        worker._observe.assert_not_called()
        self.assertEqual(self.tree.mutations, [])

    def test_directory_contract_rejects_escape_missing_parent_or_initial_tree(self):
        for allowed in (['.', '../Personal'], ['.', '/sdcard'], ['.', 'Reports/Nested'], ['Reports'], ['.', '.', 'Reports']):
            with self.subTest(allowed=allowed), self.assertRaises(fixture.FixtureError):
                self.worker(allowed)
        spec = fixture._spec('test-device', 2143, {'keep.txt': 'Keep.'}, ['.'], ['keep.txt'],
                             allowed_directories=['.', 'Reports'])
        self.assertEqual(spec['directories'], ['.'])
        self.assertEqual(spec['allowed_directories'], ['.', 'Reports'])
        legacy = fixture._spec('test-device', 2012, {'keep.txt': 'Keep.'}, ['.'], ['keep.txt'])
        self.assertNotIn('allowed_directories', legacy)


if __name__ == "__main__":
    unittest.main()
