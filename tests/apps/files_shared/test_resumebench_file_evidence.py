"""Synthetic file inventories and failing ADB reads; no device is contacted."""
from copy import deepcopy
import hashlib
import shlex
import stat
import subprocess
import types
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import file_evidence as evidence

ROOT = "/sdcard/ResumeBench/2012"


def result(stdout=b"", *, stderr=b"", returncode=0):
    return types.SimpleNamespace(stdout=stdout, stderr=stderr, returncode=returncode)


def record(text):
    data = text.encode("utf-8")
    return {"text": text, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def snapshot(files=None, directories=None):
    return {"source": evidence.SOURCE, "scope": evidence.SCOPE, "root": ROOT, "status": "ok",
            "consistency": evidence.CONSISTENCY, "model_calls": 0,
            "directories": ["."] if directories is None else directories,
            "files": {p: record(t) for p, t in (files if files is not None else {"note.txt": "Bring water"}).items()}}


def rule(files=None, directories=None, **extra):
    return {"source": "android_files", "package": "net.gsantner.markor", "root": ROOT,
            "expectation": "file_set", "directories": ["."] if directories is None else directories,
            "files": {p: {"text": t} for p, t in (files if files is not None else {"note.txt": "Bring water"}).items()},
            **extra}


class FakeAdb:
    """Argument-driven toy filesystem, deliberately not an Android recording."""

    def __init__(self, files=None, directories=None):
        self.files = {p: t.encode("utf-8") for p, t in (files or {"note.txt": "Bring water"}).items()}
        self.directories = ["."] if directories is None else directories
        self.modes, self.links = {}, {}
        self.alias = b"/storage/emulated/0\n"
        self.paths_override = None
        self.hook = None
        self.commands = []
        self.alias_reads = 0

    def __call__(self, argv, **kwargs):
        assert argv[:4] == ["/fake/adb", "-s", "emulator-5554", "exec-out"]
        assert "shell" not in kwargs and "text" not in kwargs
        assert 0 < kwargs["timeout"] <= 30
        command = shlex.split(argv[4])
        self.commands.append(command)
        if self.hook:
            response = self.hook(command)
            if response is not None:
                return response
        if command == ["readlink", "-f", "/sdcard"]:
            self.alias_reads += 1
            return result(self.alias)
        if command[0] == "sh":
            assert command[:2] == ["sh", "-c"]
            assert command[2].startswith("(find " + ROOT + " -print0 && printf ")
            assert command[2].endswith(" | head -c " + str(evidence.MAX_LIST_BYTES + 1))
            if self.paths_override is not None:
                return result(self.paths_override)
            paths = [ROOT if p == "." else ROOT + "/" + p for p in self.directories + list(self.files)]
            return result(b"\x00".join(p.encode() for p in paths) + b"\x00" + evidence._END)
        if command[0] == "stat":
            assert command[:4] == ["stat", "-c", evidence._STAT_FORMAT, "--"]
            path = command[-1]
            relative = "." if path == ROOT else path.removeprefix(ROOT + "/")
            is_dir = path == evidence._PARENT or relative in self.directories
            if not is_dir and relative not in self.files:
                return result(stderr=b"No such file or directory\n", returncode=1)
            mode = self.modes.get(relative, stat.S_IFDIR | 0o755 if is_dir else stat.S_IFREG | 0o644)
            size = 4096 if is_dir else len(self.files[relative])
            links = self.links.get(relative, 2 if is_dir else 1)
            return result(f"{mode:x}|{size}|100|100|12|34|{links}\n".encode())
        if command[0] == "head":
            assert command[:4] == ["head", "-c", str(evidence.MAX_FILE_BYTES + 1), "--"]
            return result(self.files[command[-1].removeprefix(ROOT + "/")][:evidence.MAX_FILE_BYTES + 1])
        raise AssertionError(command)


class FileReaderTests(unittest.TestCase):
    def read(self, fake, **kwargs):
        with patch.object(evidence.subprocess, "run", side_effect=fake):
            return evidence.read_files_snapshot("/fake/adb", "emulator-5554", ROOT, **kwargs)

    def test_complete_inventory_preserves_exact_utf8_newlines_and_hidden_files(self):
        files = {"Inbox/日程.txt": "一行\r\n第二行\n", "Archive/.keep": "", "quote ' $(id).txt": "data"}
        fake = FakeAdb(files, [".", "Inbox", "Archive", "Empty"])
        actual = self.read(fake)
        self.assertEqual(actual["status"], "ok", actual)
        self.assertEqual(actual["files"], {p: record(t) for p, t in files.items()})
        self.assertEqual(set(actual["directories"]), {".", "Inbox", "Archive", "Empty"})
        self.assertEqual(actual["model_calls"], 0)
        self.assertEqual(fake.alias_reads, 2)
        self.assertEqual(len([c for c in fake.commands if c[0] == "head"]), 6)
        self.assertEqual(len([c for c in fake.commands if c[0] == "sh"]), 4)
        self.assertEqual(evidence.validate_files_snapshot(actual, ROOT), actual)

    def test_empty_existing_root_is_valid_and_distinct_from_missing(self):
        fake = FakeAdb()
        fake.files = {}
        actual = self.read(fake)
        self.assertEqual(actual["status"], "ok", actual)
        self.assertEqual(actual["files"], {})
        fake.hook = lambda command: result(stderr=b"No such file", returncode=1) if command[0] == "stat" else None
        self.assertEqual(self.read(fake)["status"], "error")

    def test_invalid_roots_serials_and_deadlines_never_execute(self):
        roots = ["/sdcard", "/sdcard/ResumeBench", ROOT + "/", ROOT + "/../2013",
                 "/storage/emulated/0/ResumeBench/2012", "/sdcard/ResumeBench/0", "/sdcard/ResumeBench/02012"]
        with patch.object(evidence.subprocess, "run") as execute:
            for root in roots:
                self.assertEqual(evidence.read_files_snapshot("/fake/adb", "serial", root)["status"], "error")
            for serial in ["", "serial two", "\nserial"]:
                self.assertEqual(evidence.read_files_snapshot("/fake/adb", serial, ROOT)["status"], "error")
            with patch.object(evidence.time, "monotonic", return_value=100):
                for deadline in [99, 100, True, float("nan"), float("inf")]:
                    self.assertEqual(evidence.read_files_snapshot("/fake/adb", "serial", ROOT, deadline=deadline)["status"], "error")
            execute.assert_not_called()

    def test_unknown_sdcard_alias_parent_or_root_symlink_are_errors(self):
        fake = FakeAdb()
        fake.alias = b"/storage/emulated/10\n"
        self.assertEqual(self.read(fake)["status"], "error")
        for path in [".", evidence._PARENT]:
            fake = FakeAdb()
            fake.modes[path] = stat.S_IFLNK | 0o777
            actual = self.read(fake)
            self.assertEqual(actual["status"], "error", actual)
            self.assertFalse(any(c[0] in {"sh", "head"} for c in fake.commands))

    def test_child_symlink_special_file_or_hardlink_is_rejected_before_read(self):
        for mode, links in [(stat.S_IFLNK, 1), (stat.S_IFIFO, 1), (stat.S_IFSOCK, 1),
                            (stat.S_IFCHR, 1), (stat.S_IFREG, 2)]:
            fake = FakeAdb()
            fake.modes["note.txt"], fake.links["note.txt"] = mode | 0o644, links
            actual = self.read(fake)
            self.assertEqual(actual["status"], "error", actual)
            self.assertFalse(any(c[0] == "head" for c in fake.commands))

    def test_malformed_missing_truncated_duplicate_and_escaped_inventory_are_errors(self):
        listings = [b"", ROOT.encode() + b"\x00", evidence._END,
                    ROOT.encode() + b"\x00" + ROOT.encode() + b"\x00" + evidence._END,
                    ROOT.encode() + b"\x00" + (ROOT + "/../outside").encode() + b"\x00" + evidence._END,
                    b"/sdcard/personal.txt\x00" + evidence._END,
                    ROOT.encode() + b"\x00" + (ROOT + "/line\nbreak").encode() + b"\x00" + evidence._END,
                    ROOT.encode() + b"\x00" + (ROOT + "/").encode() + b"\xff\x00" + evidence._END,
                    b"x" * (evidence.MAX_LIST_BYTES + 1)]
        for listing in listings:
            fake = FakeAdb()
            fake.paths_override = listing
            self.assertEqual(self.read(fake)["status"], "error")

    def test_nonzero_exit_stderr_timeout_and_malformed_stat_are_errors(self):
        for failure in [result(b"/storage/emulated/0\n", returncode=1),
                        result(b"/storage/emulated/0\n", stderr=b"warning"),
                        subprocess.TimeoutExpired(["adb"], 1), OSError("adb missing")]:
            with patch.object(evidence.subprocess, "run", side_effect=[failure]):
                actual = evidence.read_files_snapshot("/fake/adb", "serial", ROOT)
            self.assertEqual(actual["status"], "error")
            self.assertNotIn("files", actual)
        fake = FakeAdb()
        fake.hook = lambda c: result(b"garbled stat\n") if c[0] == "stat" else None
        self.assertEqual(self.read(fake)["status"], "error")

    def test_size_utf8_and_total_limit_fail_closed(self):
        for data in [b"a" * (evidence.MAX_FILE_BYTES + 1), b"\xff\xfe"]:
            fake = FakeAdb()
            fake.files["note.txt"] = data
            self.assertEqual(self.read(fake)["status"], "error")
        fake = FakeAdb({str(i) + ".txt": "a" * evidence.MAX_FILE_BYTES for i in range(5)})
        self.assertEqual(self.read(fake)["status"], "error")

    def test_changes_between_reads_and_short_content_are_errors(self):
        fake = FakeAdb()

        def mutate(command):
            if command[0] == "readlink" and fake.alias_reads == 1:
                fake.files["note.txt"] = b"Other thing"

        fake.hook = mutate
        self.assertEqual(self.read(fake)["reason"], "file_tree_changed_between_inventories")
        fake = FakeAdb()
        fake.hook = lambda c: result(b"short") if c[0] == "head" else None
        self.assertEqual(self.read(fake)["reason"], "file_changed_during_read")

    def test_ancestor_directories_cannot_be_omitted(self):
        fake = FakeAdb({"missing/note.txt": "test"})
        self.assertEqual(self.read(fake)["reason"], "file_inventory_missing_parent_directory")

    def test_stat_change_while_reading_rejects_equal_length_content(self):
        fake = FakeAdb()
        reads = 0

        def change_stat(command):
            nonlocal reads
            if command[0] == "stat" and command[-1] == ROOT + "/note.txt":
                reads += 1
                if reads == 2:
                    return result(b"81a4|11|101|101|12|34|1\n")

        fake.hook = change_stat
        self.assertEqual(self.read(fake)["reason"], "file_changed_during_read")


class FileRuleTests(unittest.TestCase):
    def test_exact_text_digest_move_rename_and_empty_directory_sets(self):
        files = {"Archive/a.txt": "first\n", "Archive/b.txt": "second", "keep.txt": "stable"}
        expected = rule(files, [".", "Inbox", "Archive"])
        actual = snapshot(files, ["Archive", ".", "Inbox"])
        self.assertEqual(evidence.evaluate_files(expected, {"android_files": actual})["status"], "true")
        expected["files"]["Archive/a.txt"] = {k: actual["files"]["Archive/a.txt"][k] for k in ("sha256", "bytes")}
        self.assertEqual(evidence.evaluate_files(expected, {"android_files": actual})["status"], "true")

    def test_valid_wrong_text_missing_extra_files_and_directories_are_false(self):
        candidates = [snapshot({"note.txt": "wrong"}), snapshot({}),
                      snapshot({"note.txt": "Bring water", "extra.txt": ""}),
                      snapshot(directories=[".", "extra"]), snapshot({"renamed.txt": "Bring water"})]
        for actual in candidates:
            self.assertEqual(evidence.evaluate_files(rule(), {"android_files": actual})["status"], "false")

    def test_preservation_checks_initial_content_even_when_new_spec_matches(self):
        expected = rule({"note.txt": "Bring water", "keep.txt": "current"}, preserve_paths=["keep.txt"])
        actual = snapshot({"note.txt": "Bring water", "keep.txt": "current"})
        state = {"android_files": actual, "initial_android_files": deepcopy(actual)}
        self.assertEqual(evidence.evaluate_files(expected, state)["status"], "true")
        state["initial_android_files"]["files"]["keep.txt"] = record("original")
        self.assertEqual(evidence.evaluate_files(expected, state)["status"], "false")
        for initial in [None, snapshot({})]:
            state["initial_android_files"] = initial
            with self.assertRaises(evidence.FileEvidenceError):
                evidence.evaluate_files(expected, state)

    def test_invalid_snapshot_is_error_before_filtering_to_expected_files(self):
        variants = []
        for field, value in [("status", "error"), ("source", "other"), ("scope", "other"),
                             ("root", "/sdcard/ResumeBench/2013"), ("consistency", "one_read"),
                             ("model_calls", True), ("model_calls", 1), ("directories", []),
                             ("directories", [".", "."]), ("directories", [".", "../bad"])]:
            actual = snapshot()
            actual[field] = value
            variants.append(actual)
        for field, value in [("sha256", "f" * 64), ("bytes", True), ("bytes", 0), ("text", "forged")]:
            actual = snapshot()
            actual["files"]["note.txt"][field] = value
            variants.append(actual)
        extra = snapshot()
        extra["files"]["unexpected.txt"] = {"text": "bad", "bytes": 0, "sha256": "0" * 64}
        variants.append(extra)
        for actual in [None, *variants]:
            with self.assertRaises(evidence.FileEvidenceError):
                evidence.evaluate_files(rule(), {"android_files": actual})

    def test_configuration_rejects_ambiguous_paths_types_fields_and_incomplete_tree(self):
        variations = [rule(**{"root": ROOT + "/"}), rule(**{"package": "bad package"}),
                      rule(**{"source": "other"}), rule(**{"expectation": "subset"}),
                      rule(**{"unknown": True}), rule(**{"ui_check": ""}),
                      rule(**{"preserve_paths": ["missing.txt"]}),
                      rule(**{"preserve_paths": ["note.txt", "note.txt"]}),
                      rule({"../outside.txt": "x"}), rule({"folder/note.txt": "x"}),
                      rule({"/absolute.txt": "x"}), rule({"a//b.txt": "x"}),
                      rule({"line\nbreak.txt": "x"}), rule({"note.txt": "\ud800"}),
                      rule(directories=[".", "note.txt"])]
        for files in [{"note.txt": {"text": "x", "bytes": 1}},
                      {"note.txt": {"sha256": "F" * 64, "bytes": 1}},
                      {"note.txt": {"sha256": "f" * 64, "bytes": True}},
                      {"note.txt": {"sha256": "f" * 64, "bytes": -1}}]:
            item = rule()
            item["files"] = files
            variations.append(item)
        for item in variations:
            with self.assertRaises(evidence.FileEvidenceError):
                evidence.validate_files_rule(item)

    def test_empty_file_has_exact_empty_digest_and_is_not_a_missing_file(self):
        actual = snapshot({"empty.txt": ""})
        expected = rule({"empty.txt": ""})
        self.assertEqual(evidence.evaluate_files(expected, {"android_files": actual})["status"], "true")
        self.assertEqual(evidence.evaluate_files(expected, {"android_files": snapshot({})})["status"], "false")


if __name__ == "__main__":
    unittest.main()
