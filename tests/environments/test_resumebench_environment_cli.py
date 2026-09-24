"""Canonical maintenance journal and host/AVD separation; no device or API calls."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.environments import baseline, journal, manager, snapshot
from scripts import manage_resumebench_environment as cli
from scripts import run_resumebench_batch as batch


class RecordingBackend:
    def __init__(self, manifest, journal_path):
        self.manifest, self.journal_path = manifest, journal_path
        self.events = []

    def capture_evidence(self, output):
        self.events.append("capture")
        output = Path(output)
        output.mkdir(parents=True)
        (output / "screen.txt").write_text("retained offline interruption evidence")
        return {"passed": True, "status": "ok"}

    def restore(self, output):
        state = journal.read_json(self.journal_path)
        if not state["trial"]["result_saved"]:
            raise AssertionError("Recovery erased an unsealed default-journal trial")
        self.events.append("restore")
        return {"passed": True, "status": "ok", "scope": "whole_emulator_baseline",
                "baseline_id": self.manifest["baseline_id"], "device_serial": self.manifest["device_serial"]}


class EnvironmentMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.avd = self.root / "pilot.avd"; self.avd.mkdir()
        self.manifest = {"baseline_id": "offline-journal-pilot", "device_serial": "emulator-5998",
                         "avd_dir": str(self.avd)}

    def test_maintenance_cli_rejects_journal_override_for_status_and_recover(self):
        for command in ("status", "recover"):
            with self.subTest(command=command), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
                cli.parser().parse_args([command, "--device", "emulator-5998", "--baseline", "baseline.json",
                                         "--journal", "different-empty-journal.json"])
            self.assertEqual(error.exception.code, 2)

    def test_batch_status_and_recover_share_default_dirty_journal_and_seal_before_reset(self):
        source = self.root / "baseline.json"; source.write_text("{}")
        default = self.root / ".runtime/environment-state" / (hashlib.sha256(b"emulator-5998").hexdigest() + ".json")
        backend = RecordingBackend(self.manifest, default)
        environment = {"baseline_path": str(source), "baseline_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
                       "baseline": self.manifest, "adb_path": "not-an-adb", "appium_url": "http://localhost:1",
                       "restore_timeout_seconds": 180}
        with patch.object(manager, "ROOT", self.root), \
             patch.object(baseline, "load_baseline", return_value=self.manifest), \
             patch.object(snapshot, "SnapshotBackend", return_value=backend), \
             patch.object(cli, "load_baseline", return_value=self.manifest), \
             patch.object(cli, "SnapshotBackend", return_value=backend), \
             patch.object(batch, "device_lock", return_value=nullcontext(17)):
            original = batch.create_environment(environment, lock_fd=17)
            self.assertEqual(original.journal_path, default)
            trial = self.root / "unfinished-trial"; trial.mkdir()
            (trial / "run-log.json").write_text('{"task_success":null}')
            dirty = original.state
            dirty.update(phase="RUNNING", generation="previous-generation", needs_recovery=True,
                         trial={"trial_id": "unfinished", "directory": str(trial), "result_saved": False,
                                "generation": "previous-generation", "baseline_id": self.manifest["baseline_id"]})
            journal.atomic_write_json(default, dirty)
            output = io.StringIO()
            with redirect_stdout(output):
                code = cli.main(["status", "--device", "emulator-5998", "--baseline", str(source)])
            self.assertEqual(code, 0)
            status = json.loads(output.getvalue())
            self.assertEqual(Path(status["journal"]), original.journal_path)
            self.assertEqual(status["environment"]["phase"], "RUNNING")
            self.assertEqual(backend.events, [])
            with redirect_stdout(io.StringIO()):
                code = cli.main(["recover", "--device", "emulator-5998", "--baseline", str(source),
                                 "--output-dir", str(self.root / "recovery")])
            self.assertEqual(code, 0)
            self.assertEqual(backend.events, ["capture", "restore"])
            sealed = journal.read_json(trial / "environment/result-seal.json")
            self.assertEqual(sealed["result"]["previous_phase"], "RUNNING")
            self.assertIsNone(sealed["result"]["task_success"])
            self.assertFalse(journal.read_json(default)["needs_recovery"])

    def test_manager_rejects_journal_directly_inside_or_equal_to_avd(self):
        for candidate in (self.avd, self.avd / "host-journal.json", self.avd / "snapshots/pilot/journal.json"):
            with self.subTest(path=candidate), self.assertRaisesRegex(manager.EnvironmentError, "outside"):
                manager.EnvironmentManager(self.manifest, backend=object(), journal_path=candidate)
        self.assertEqual(list(self.avd.iterdir()), [])

    def test_manager_rejects_parent_symlink_and_avd_alias_paths_into_avd(self):
        alias = self.root / "outside-looking-alias"; alias.symlink_to(self.avd, target_is_directory=True)
        cases = ((self.manifest, alias / "journal.json"),
                 ({**self.manifest, "avd_dir": str(alias)}, self.avd / "journal.json"))
        for manifest, candidate in cases:
            with self.subTest(path=candidate), self.assertRaisesRegex(manager.EnvironmentError, "outside"):
                manager.EnvironmentManager(manifest, backend=object(), journal_path=candidate)
        self.assertFalse((self.avd / "journal.json").exists())

    def test_explicit_test_journal_outside_avd_remains_supported(self):
        path = self.root / "isolated-host/journal.json"
        instance = manager.EnvironmentManager(self.manifest, backend=object(), journal_path=path)
        self.assertEqual(instance.journal_path, path)
        self.assertEqual(instance.state["phase"], "UNINITIALIZED")
        self.assertFalse(path.exists())
