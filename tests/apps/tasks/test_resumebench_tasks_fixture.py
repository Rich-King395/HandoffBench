from copy import deepcopy
import json
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

from scripts.tasks.fixture import FixtureError, TasksFixture, guard_sql, restore_operations, seed_operations
from tests.apps.tasks.test_resumebench_tasks_evidence import connection, insert, seed, snapshot
from resumebench.evaluation.apps.tasks_evidence import _fixture_valid
from scripts.tasks.prepare_tasks import finish_report, main


DEVICE_TIMESTAMP_MS = 1789876800000


def execute(db, before, operations):
    db.executescript("\n".join(["BEGIN IMMEDIATE;", *guard_sql(before["tables"]), *operations, "COMMIT;"]))


class TasksFixtureTests(unittest.TestCase):
    def test_seed_uses_selected_device_clock_despite_host_clock_ahead(self):
        db = connection(); seed(db, 2016)
        calls = []

        def device_command(command, **kwargs):
            calls.append(command)
            self.assertEqual(command[:4], ["adb-test", "-s", "emulator-5556", "shell"])
            output = ""
            if command[4] == "date +%s":
                output = str(DEVICE_TIMESTAMP_MS // 1000) + "\n"
            elif "sqlite3" in command[4]:
                # The test runs the generated write on an isolated in-memory DB.
                db.executescript(kwargs["input"].replace(".bail on\n", ""))
            elif command[4] != "am force-stop org.tasks":
                self.fail("Unexpected device command: " + command[4])
            return subprocess.CompletedProcess(command, 0, output, "")

        with tempfile.TemporaryDirectory() as directory:
            fixture = TasksFixture("adb-test", "emulator-5556", Path(directory) / "manifest.json", directory)
            with patch("scripts.tasks.fixture.subprocess.run", side_effect=device_command), \
                 patch("scripts.tasks.fixture.read_tasks_snapshot", side_effect=lambda *_: snapshot(db)), \
                 patch("time.time", return_value=DEVICE_TIMESTAMP_MS / 1000 + 36000):
                result = fixture.prepare(2017, seed=True)
            manifest = json.loads(fixture.manifest_path.read_text())
            self.assertTrue(result["baseline_valid"])
            self.assertEqual({r["created"] for r in manifest["tasks"]}, {DEVICE_TIMESTAMP_MS})
            receipt = json.loads((Path(directory) / "device-clock.json").read_text())
            self.assertEqual(receipt["serial"], "emulator-5556")
            self.assertEqual(receipt["timestamp_ms"], DEVICE_TIMESTAMP_MS)
            self.assertEqual(sum(c[4] == "date +%s" for c in calls), 1)
            # Model the App's completion/reopen probe at device time + 14 s.
            target_id = manifest["tasks"][1]["_id"]
            db.execute("UPDATE tasks SET completed=?, modified=? WHERE _id=?",
                       (DEVICE_TIMESTAMP_MS + 10000, DEVICE_TIMESTAMP_MS + 10000, target_id))
            db.execute("UPDATE tasks SET completed=0, modified=? WHERE _id=?",
                       (DEVICE_TIMESTAMP_MS + 14000, target_id)); db.commit()
            self.assertTrue(_fixture_valid(snapshot(db)["tables"], 2017))
            db.execute("UPDATE tasks SET modified=created-1 WHERE _id=?", (target_id,)); db.commit()
            self.assertFalse(_fixture_valid(snapshot(db)["tables"], 2017))

    def test_invalid_or_unavailable_device_clock_never_writes_seed(self):
        db = connection(); seed(db, 2016); before = snapshot(db)
        bad_clocks = ("", "not-a-date\n", "0\n", "-1\n", "1789876800.5\n",
                      "1789876800\n1789876801\n", "9223372036854776\n",
                      FixtureError("device clock unavailable"))
        for raw in bad_clocks:
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as directory:
                fixture = TasksFixture("adb-test", "emulator-5556", Path(directory) / "manifest.json", directory)
                with patch.object(fixture, "shell", side_effect=["", raw]) as shell, \
                     patch("scripts.tasks.fixture.read_tasks_snapshot", return_value=before):
                    with self.assertRaises(FixtureError):
                        fixture.prepare(2017, seed=True)
                self.assertEqual(shell.call_count, 2)
                self.assertFalse(fixture.manifest_path.exists())
                self.assertFalse((Path(directory) / "after.json").exists())

    def test_seed_requires_explicit_valid_timestamp(self):
        db = connection(); seed(db, 2016); before = snapshot(db)
        with self.assertRaises(TypeError):
            seed_operations(before, 2017)
        for value in (None, True, 0, -1, 123.5, "123", 2**63):
            with self.subTest(value=value), self.assertRaises(FixtureError):
                seed_operations(before, 2017, timestamp_ms=value)

    def test_failed_contract_keeps_final_snapshot_ui_and_receipt(self):
        db = connection(); seed(db, 2017); observed = snapshot(db)
        observed["tables"]["tasks"][0]["modified"] = 1
        device, fixture, preparer = Mock(), Mock(), Mock()
        fixture.prepare.return_value = {"baseline_valid": True}
        preparer.prepare_grouped_2017.return_value = {"directory": "captured-ui"}
        preparer.operations = [{"op": "back"}]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "prepare"
            with patch("sys.argv", ["prepare_tasks_2017.py", "--device", "emulator-5556", "--output-dir", str(output)]), \
                 patch("scripts.tasks.prepare_tasks.AppiumDevice", return_value=device), \
                 patch("scripts.tasks.prepare_tasks.TasksFixture", return_value=fixture), \
                 patch("scripts.tasks.prepare_tasks.TasksPreparer", return_value=preparer), \
                 patch("scripts.tasks.prepare_tasks.read_tasks_snapshot", return_value=observed):
                with self.assertRaisesRegex(FixtureError, "declared contract"):
                    main(2017)
            self.assertEqual(json.loads((output / "final-snapshot.json").read_text()), observed)
            receipt = json.loads((output / "result.json").read_text())
            self.assertFalse(receipt["passed"])
            self.assertEqual(receipt["persisted_check"]["status"], "false")
            self.assertEqual(receipt["final_ui"], "captured-ui")
            self.assertEqual(receipt["operations"], preparer.operations)
            device.close.assert_called_once()

    def test_session_close_failure_still_writes_receipt_and_keeps_original_error(self):
        class FailingClose:
            def close(self):
                raise RuntimeError("simulated Appium close failure")
        with tempfile.TemporaryDirectory() as directory:
            report = {"passed": True}
            self.assertTrue(finish_report(FailingClose(), report, directory))
            saved = json.loads((Path(directory) / "result.json").read_text())
            self.assertFalse(saved["passed"])
            self.assertEqual(saved["session_cleanup"]["status"], "error")
            original = {"type": "OriginalPreparationError", "message": "original failure"}
            report = {"passed": False, "error": original}
            self.assertFalse(finish_report(FailingClose(), report, directory))
            saved = json.loads((Path(directory) / "result.json").read_text())
            self.assertEqual(saved["error"], original)
            self.assertEqual(saved["session_cleanup"]["error"]["type"], "RuntimeError")

    def test_seed_separate_owned_lists_preserves_existing_rows(self):
        db = connection(); seed(db, 2016); before = snapshot(db)
        manifest, operations, expected = seed_operations(before, 2017, timestamp_ms=DEVICE_TIMESTAMP_MS)
        execute(db, before, operations)
        after = snapshot(db)
        self.assertEqual(after["tables"], expected["tables"])
        self.assertTrue(_fixture_valid(after["tables"], 2017))
        self.assertEqual(manifest["list"]["cdl_id"], 2)
        self.assertEqual(after["tables"]["tasks"][0], before["tables"]["tasks"][0])
        with self.assertRaises(FixtureError):
            seed_operations(after, 2017, timestamp_ms=DEVICE_TIMESTAMP_MS)

    def test_complete_then_reset_same_objects_without_replacing_keeper(self):
        db = connection(); seed(db, 2016); before = snapshot(db)
        manifest, ops, expected = seed_operations(before, 2017, timestamp_ms=DEVICE_TIMESTAMP_MS); execute(db, before, ops)
        baseline = snapshot(db)
        targets = [r["_id"] for r in manifest["tasks"] if r["title"] != "ResumeBench renew passport"]
        db.execute("UPDATE tasks SET completed=modified+100, modified=modified+100 WHERE _id IN (?,?)", targets); db.commit()
        changed = snapshot(db)
        ops, expected = restore_operations(changed, manifest)
        db.execute("DROP TABLE rb_guard")
        execute(db, changed, ops)
        self.assertEqual(snapshot(db)["tables"], baseline["tables"])

    def test_guard_rejects_concurrent_change_before_mutation(self):
        db = connection(); seed(db, 2016); before = snapshot(db)
        _, ops, _ = seed_operations(before, 2017, timestamp_ms=DEVICE_TIMESTAMP_MS)
        db.execute("UPDATE tasks SET notes='external edit'"); db.commit()
        with self.assertRaises(sqlite3.IntegrityError):
            execute(db, before, ops)
        db.rollback()
        self.assertEqual(len(snapshot(db)["tables"]["caldav_lists"]), 1)

    def test_identity_or_undeclared_edits_are_not_destructively_repaired(self):
        db = connection(); seed(db, 2016); before = snapshot(db)
        manifest, ops, _ = seed_operations(before, 2017, timestamp_ms=DEVICE_TIMESTAMP_MS); execute(db, before, ops)
        good = snapshot(db)
        for field, value in (("notes", "unowned note"), ("remoteId", "replacement"), ("title", "another title")):
            changed = deepcopy(good)
            changed["tables"]["tasks"][-1][field] = value
            with self.assertRaises(FixtureError):
                restore_operations(changed, manifest)
        changed = deepcopy(good); changed["tables"]["caldav_lists"][-1]["cdl_uuid"] = "different-list"
        with self.assertRaises(FixtureError):
            restore_operations(changed, manifest)

    def test_preexisting_object_moved_and_renamed_is_never_adopted_for_deletion(self):
        db = connection(); seed(db, 2017); before = snapshot(db)
        manifest, ops, _ = seed_operations(before, 2016, timestamp_ms=DEVICE_TIMESTAMP_MS); execute(db, before, ops)
        db.execute("UPDATE tasks SET title='ResumeBench submit travel request' WHERE _id=1")
        db.execute("UPDATE caldav_tasks SET cd_calendar=? WHERE cd_task=1", (manifest["list"]["cdl_uuid"],))
        db.commit()
        with self.assertRaisesRegex(FixtureError, "pre-existing task"):
            restore_operations(snapshot(db), manifest)
        old_manifest = deepcopy(manifest); del old_manifest["protected_existing_task_identities"]
        with self.assertRaises(FixtureError):
            restore_operations(snapshot(db), old_manifest)


if __name__ == "__main__":
    unittest.main()
