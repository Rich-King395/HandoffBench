"""Offline lifecycle ownership and wrapper integration; no devices or model calls."""
from contextlib import redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests.paths import PROJECT_ROOT as ROOT
from resumebench.batch import lifecycle_legacy as lifecycle
from resumebench.batch.legacy_guards import OwnershipError, guard_initial, ownership_context
from resumebench.core.config import load_suite
from scripts.clock import prepare_clock_2008 as clock


def recorded_clock(name):
    directory = ROOT / "tests/fixtures/clock_2008"
    state = json.loads((directory / f"{name}.json").read_text())
    state["xml"] = (directory / f"{name}.xml").read_text()
    return state


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value))


class LegacyPlanTests(unittest.TestCase):
    def test_all_task_modes_and_clean_states_are_pure(self):
        scenarios = {157: "maps_157_open_photos", 2001: "clock_2001_label_alarm",
                     2004: lifecycle.ROLLBACK[2004], 2006: lifecycle.ROLLBACK[2006]}
        for task in lifecycle.TASK_IDS:
            for phase, state in (("prepare", "baseline"), ("prepare", "entry"), ("cleanup", "clean")):
                with self.subTest(task=task, phase=phase, state=state):
                    stage = lifecycle.build_stage(task, phase, state=state,
                        scenario_id=scenarios.get(task, f"test_{task}"), manifest=None if phase == "prepare" else "/original.json",
                        initialize=phase == "prepare", device_args=["--device", "emulator-5554"],
                        output="/nonexistent-output", python="python")
                    self.assertEqual(stage["result_layout"], "direct")
                    self.assertIn("resumebench.batch.lifecycle_legacy", stage["argv"])
                    if phase == "prepare" and state == "entry" and task in (2004, 2006):
                        self.assertEqual(stage["helper_state"], "rollback_entry")
                    if phase == "cleanup" and task in (2006, 2010, 2048, 2049):
                        self.assertEqual(stage["helper_state"], "cleanup")

    def test_cleanup_never_initializes_or_guesses_an_owner(self):
        for kw in ({"initialize": True}, {"initialize": False}, {"initialize": True, "manifest": "/x"}):
            with self.subTest(kw=kw), self.assertRaises(lifecycle.LifecycleError):
                lifecycle.build_stage(2004, "cleanup", output="/x", python="python", **kw)

    def test_entry_requires_scenario_and_baseline_is_not_rollback(self):
        with self.assertRaises(lifecycle.LifecycleError):
            lifecycle.build_stage(2004, "prepare", state="entry", initialize=True, output="/x", python="python")
        self.assertEqual(lifecycle.helper_state(2004, "prepare", "baseline", lifecycle.ROLLBACK[2004]), "baseline")

    def test_helper_matrix_keeps_contacts_and_calendar_cleanup_distinct(self):
        for task, flag in ((2002, "--remove-test-contact"), (2004, "--reset-test-contact"),
                           (2009, "--reset-test-contacts"), (2006, "--remove-test-event"),
                           (2003, "--remove-test-event"), (2011, "--reset-distance-units")):
            with self.subTest(task=task):
                args = lifecycle.parser().parse_args(["--task-id", str(task), "--phase", "cleanup", "--state", "clean",
                     "--device", "emulator-5554", "--adb", "/adb", "--output-dir", "/x", "--manifest", "/owner"])
                argv = lifecycle.helper_arguments(args, {"helper_report": {}}, "/child")
                self.assertIn(flag, argv)
                self.assertFalse(any(part.startswith("--seed") for part in argv))
                self.assertIn("--tasks-config", argv)

    def test_second_batch_helpers_preserve_true_task_ids_and_calendar_seed_scope(self):
        for task_id, app in ((2046, "maps"), (2047, "maps"), (2048, "calendar"), (2049, "calendar")):
            with self.subTest(task_id=task_id):
                self.assertEqual(lifecycle.helper_path(task_id), ROOT / f"scripts/{app}/prepare_{app}_instance.py")
                args = lifecycle.parser().parse_args(["--task-id", str(task_id), "--phase", "prepare",
                    "--state", "baseline", "--device", "offline", "--adb", "/adb", "--output-dir", "/x", "--initialize"])
                argv = lifecycle.helper_arguments(args, None, "/child")
                self.assertEqual(argv[argv.index("--task-id") + 1], str(task_id))
                self.assertEqual(argv[argv.index("--state") + 1], "baseline")
                self.assertEqual("--seed-test-events" in argv, app == "calendar")
                self.assertEqual("--seed-local-calendar" in argv, app == "calendar")
                self.assertFalse(any(part.startswith("--remove-") for part in argv))

    def test_sources_exist(self):
        self.assertTrue(all(path.is_file() for path in lifecycle.source_paths()))
        from resumebench.core.instances import load_instances
        legacy_sources = {157, *range(2001, 2012)}
        declared_instances = {task_id for task_id, record in load_instances().items()
                              if record["source_task_id"] in legacy_sources}
        self.assertEqual(set(lifecycle.TASK_IDS), legacy_sources | declared_instances)


class OwnershipTests(unittest.TestCase):
    def guard(self, task, inventory, owner=None):
        with ownership_context(task, owner=owner, device="emulator-5554", adb="/adb") as ctx:
            guard_initial(task, inventory)
            return ctx["initial_guard"]

    def test_standalone_helpers_have_no_implicit_batch_policy(self):
        guard_initial(2004, {"kind": "owned"})

    def test_fresh_clock_rejects_existing_target(self):
        with self.assertRaises(OwnershipError):
            self.guard(2008, clock.inspect_alarm_list(recorded_clock("baseline")))
        self.assertTrue(self.guard(2008, clock.inspect_alarm_list(recorded_clock("handoff")))["passed"])

    def test_clock_delete_may_reuse_creation_helper_only_at_empty_proven_baseline(self):
        empty = clock.inspect_alarm_list(recorded_clock("handoff"))
        with ownership_context(2008, owner=None, device="emulator-5554", adb="/adb") as ctx:
            guard_initial(2008, empty)
            guard_initial(2001, empty)
            self.assertEqual(ctx["initial_guard"]["task_id"], 2008)
            with self.assertRaises(OwnershipError):
                guard_initial(2001, clock.inspect_alarm_list(recorded_clock("baseline")))

    def test_fresh_contacts_fixtures_do_not_adopt_exact_named_objects(self):
        for task, inventory in ((2004, {"kind": "owned", "identity": {"id": 1}}),
                                (2009, {"objects": {"alex": {}}, "bindings": {"alex": {"id": 1}}})):
            with self.subTest(task=task), self.assertRaises(OwnershipError):
                self.guard(task, inventory)

    def test_contacts_edit_cleanup_binds_ids(self):
        owner = {"helper_report": {"final_provider_fixture": {"kind": "owned", "identity": {"id": 1}}}}
        self.assertTrue(self.guard(2004, {"kind": "owned", "identity": {"id": 1}}, owner)["passed"])
        with self.assertRaises(OwnershipError):
            self.guard(2004, {"kind": "owned", "identity": {"id": 2}}, owner)
        self.assertTrue(self.guard(2004, {"kind": "empty"}, owner)["passed"])

    def test_calendar_cleanup_accepts_only_original_event_ids_and_container(self):
        old = {"calendars": [{"_id": 1}], "events": [{"_id": 10}, {"_id": 20}]}
        owner = {"helper_report": {"final_inventory": old}}
        self.assertTrue(self.guard(2010, {**old, "events": [{"_id": 20}]}, owner)["passed"])
        for inventory in (old, {**old, "events": [{"_id": 30}]}):
            with self.subTest(inventory=inventory), self.assertRaises(OwnershipError):
                self.guard(2010, inventory, None if inventory == old else owner)
        with self.assertRaises(OwnershipError):
            self.guard(2010, {**old, "calendars": [{"_id": 2}]}, owner)

    def test_creation_contact_requires_full_provider_empty_not_only_visible_list(self):
        result = {"status": "ok", "contact_count": 0, "raw_contact_count": 1, "data_count": 0}
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value=result):
            with self.assertRaises(OwnershipError):
                self.guard(2002, None)
        result["raw_contact_count"] = 0
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value=result):
            self.assertTrue(self.guard(2002, None)["passed"])

    def test_maps_preference_initialization_does_not_overwrite_kilometers(self):
        with self.assertRaises(OwnershipError):
            self.guard(2011, {"distance_units": "kilometers"})
        self.assertTrue(self.guard(2011, {"distance_units": "miles"})["passed"])

    def test_guard_cannot_be_used_for_different_task_or_twice(self):
        with ownership_context(2004, owner=None, device="emulator-5554", adb="/adb"):
            with self.assertRaises(OwnershipError):
                guard_initial(2009, {"objects": {}, "bindings": {}})
            guard_initial(2004, {"kind": "empty"})
            with self.assertRaises(OwnershipError):
                guard_initial(2004, {"kind": "empty"})


class WrapperTests(unittest.TestCase):
    def fake_helper(self):
        argv = sys.argv
        desired = argv[argv.index("--state") + 1]
        directory = Path(argv[argv.index("--output-dir") + 1]) / "preparation-recorded"
        state = recorded_clock("baseline" if desired == "baseline" else "handoff")
        initial = clock.inspect_alarm_list(recorded_clock("handoff" if desired == "baseline" else "baseline"))
        guard_initial(2008, initial)
        capture = directory / "captures/final"
        write(capture / "state.json", state)
        report = {"scope": "fixture_preparation_not_agent_evaluation", "passed": True, "task_id": 2008,
                  "requested_state": desired, "model_calls": 0, "session_cleanup": {"status": "ok"},
                  "captures": [str(capture)], "initial_inventory": initial,
                  "final_inventory": clock.inspect_alarm_list(state),
                  "final_check": "clock_2008_" + ("home" if desired == "baseline" else desired)}
        write(directory / "result.json", report)
        print(json.dumps({"directory": str(directory), **report}))
        return 0

    def run_wrapper(self, directory, *, phase, manifest=None):
        argv = ["--task-id", "2008", "--phase", phase, "--state", "baseline" if phase == "prepare" else "clean",
                "--device", "emulator-5554", "--adb", "/adb", "--output-dir", str(directory)]
        argv += ["--manifest", str(manifest)] if manifest else ["--initialize"]
        stdout = io.StringIO()
        with patch.object(clock, "main", side_effect=self.fake_helper), redirect_stdout(stdout):
            code = lifecycle.main(argv)
        self.assertEqual(len(stdout.getvalue().splitlines()), 1)
        self.assertEqual(json.loads(stdout.getvalue())["directory"], str(directory))
        return code, json.loads((directory / "result.json").read_text())

    def test_complete_prepare_cleanup_ownership_chain_and_release(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            code, prep = self.run_wrapper(directory / "prepare", phase="prepare")
            self.assertEqual(code, 0, prep)
            owner = lifecycle.extract_manifest(prep)
            self.assertTrue(Path(owner).is_file())
            code, clean = self.run_wrapper(directory / "cleanup", phase="cleanup", manifest=owner)
            self.assertEqual(code, 0, clean)
            self.assertIsNone(lifecycle.extract_manifest(clean))
            self.assertTrue((directory / "prepare/helper.stdout.log").is_file())
            self.assertEqual(clean["verification"]["check"], "verified_empty_owned_fixture")

    def test_owner_rejects_task_device_and_receipt_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, prep = self.run_wrapper(Path(tmp) / "prepare", phase="prepare")
            self.assertEqual(code, 0, prep)
            path = lifecycle.extract_manifest(prep)
            for task, device in ((2005, "emulator-5554"), (2008, "different-device")):
                with self.subTest(task=task, device=device), self.assertRaises(lifecycle.LifecycleError):
                    lifecycle.load_owner(path, task_id=task, device=device)
            child = Path(prep["helper_result"])
            child.write_text(child.read_text() + "\n")
            with self.assertRaises(lifecycle.LifecycleError):
                lifecycle.load_owner(path, task_id=2008, device="emulator-5554")

    def test_cleanup_failure_does_not_publish_released_owner(self):
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            code, prep = self.run_wrapper(directory / "prepare", phase="prepare")
            self.assertEqual(code, 0, prep)
            with patch.object(clock, "inspect_alarm_list", side_effect=ValueError("unknown fixture")):
                code, clean = self.run_wrapper(directory / "cleanup", phase="cleanup", manifest=lifecycle.extract_manifest(prep))
            self.assertEqual(code, 1)
            self.assertFalse(clean["passed"])
            self.assertIsNone(lifecycle.extract_manifest(clean))


if __name__ == "__main__":
    unittest.main()
