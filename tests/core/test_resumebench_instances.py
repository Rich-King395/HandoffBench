"""Instance identity, owned scope and immutable baseline admission regressions."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest

from resumebench.core.instances import load_instances, get_instance, instance_metadata, instances_for_source, InstanceError
from resumebench.environments.baseline import profile_contract
from resumebench.batch import lifecycle_apps, lifecycle_legacy


class ParameterInstanceTests(unittest.TestCase):
    def load(self, records):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "instances.json"
            path.write_text(json.dumps({"version": 1, "instances": records}))
            return load_instances(path)

    def test_identity_and_payload_are_independent_copies(self):
        original = get_instance(2034)
        changed = deepcopy(original)
        changed["parameters"].clear()
        self.assertEqual(get_instance(2034), original)
        self.assertEqual({row["task_id"] for row in instances_for_source(2008)},
                         {2034, 2035, 2070, 2071})
        self.assertIsNone(get_instance(9876))

    def test_cross_app_duplicate_and_legacy_identity_rejected(self):
        original = get_instance(2034)
        for field, value in (("app", "org.wikipedia"), ("source_task_id", 2013), ("task_id", 2009),
                             ("task_id", True), ("template_id", "unknown")):
            record = deepcopy(original); record[field] = value
            with self.subTest(field=field), self.assertRaises(InstanceError):
                self.load([record])
        with self.assertRaises(InstanceError):
            self.load([original, original])

    def test_retired_parameter_identity_cannot_be_registered_again(self):
        record = get_instance(2034)
        record["task_id"] = 2036
        with self.assertRaisesRegex(InstanceError, "retired"):
            self.load([record])
        self.assertIsNone(get_instance(2036))
        self.assertEqual(instances_for_source(2009), ())
        metadata = instance_metadata(2036)
        self.assertEqual(metadata["source_task_id"], 2009)
        self.assertEqual(metadata["template_id"], "contacts.favorite_existing_contact.v1")
        self.assertEqual(len(metadata["parameters_sha256"]), 64)

    def test_other_instance_storage_and_scenario_rejected(self):
        record = get_instance(2038)
        record["parameters"]["root"] = "/sdcard/ResumeBench/2013"
        with self.assertRaises(InstanceError):
            self.load([record])
        record = get_instance(2038)
        record["scenario_id"] = "other"
        with self.assertRaises(InstanceError):
            self.load([record])

    def test_new_routes_are_explicit_and_keep_real_identity(self):
        for tid, app in ((2038, "markor"), (2040, "filemanager"), (2042, "tasks"), (2044, "gallery")):
            path = lifecycle_apps.helper_path(tid)
            self.assertEqual(path.parent.name, app)
            argv, state = lifecycle_apps.helper_command(tid, state="baseline", scenario_id=None,
                manifest=None, initialize=True, device="emulator-5556", adb="adb", appium_url="http://localhost",
                tasks_config="tasks.json", output="out", python="python")
            self.assertEqual(argv[argv.index("--task-id") + 1], str(tid))
            self.assertEqual(state, "baseline")
        for tid in (2034, 2035):
            self.assertIn("instance", lifecycle_legacy.helper_path(tid).name)
        with self.assertRaises(lifecycle_apps.LifecycleError):
            lifecycle_apps.helper_path(99999)

    def test_habit_weather_round2_are_independent_seeds_not_parameter_children(self):
        expected = {2110: "loop.archive_habit.v1", 2111: "loop.delete_habit.v1",
                    2112: "breezy.remove_city.v1", 2113: "breezy.app_dark_mode.v1"}
        for task_id, template_id in expected.items():
            with self.subTest(task_id=task_id):
                self.assertIsNone(get_instance(task_id))
                self.assertEqual(instance_metadata(task_id), {"template_id": template_id,
                    "source_task_id": task_id, "parameters_sha256": None})
                # Seed identities cannot be reused as child IDs, even with a
                # valid unrelated parameter template and payload.
                row = get_instance(2034)
                row["task_id"] = task_id
                with self.assertRaises(InstanceError):
                    self.load([row])

    def test_catalog_v3_does_not_enlarge_old_profiles(self):
        self.assertEqual(len(profile_contract("catalog_v1")["allowed_task_ids"]), 28)
        self.assertEqual(len(profile_contract("catalog_v2")["allowed_task_ids"]), 34)
        new = profile_contract("catalog_v3")["allowed_task_ids"]
        self.assertEqual(len(new), 46)
        self.assertTrue(set(range(2034, 2046)) <= set(new))
        self.assertTrue(set(range(2034, 2046)).isdisjoint(profile_contract("catalog_v2")["allowed_task_ids"]))


class RemainingParameterInstanceRoutingTests(unittest.TestCase):
    def test_surviving_instances_keep_their_identity_across_suite_prepare_and_references(self):
        from resumebench.agents.reference import validate_plan
        from resumebench.core.config import load_suite, _private_app_evidence_binding
        from resumebench.core.replay_checkpoint import validate_replay_checkpoint
        from resumebench.paths import CONFIG_DIR
        expected = {2134: (2110, "loop"), 2135: (2111, "loop"),
                    2138: (2028, "vlc"), 2140: (2031, "wikipedia")}
        normal = load_suite(CONFIG_DIR / "tasks.json", mode="no_takeover")
        takeover = load_suite(CONFIG_DIR / "tasks.json", mode="takeover",
            scenario_id=get_instance(2134)["scenario_id"], include_all_scenarios=True)
        normal_tasks = {row["id"]: row for row in normal["tasks"]}
        takeover_tasks = {row["id"]: row for row in takeover["tasks"]}
        for tid, (source, app) in expected.items():
            with self.subTest(task_id=tid):
                record, task = get_instance(tid), takeover_tasks[tid]
                scenario = takeover["all_scenarios"][record["scenario_id"]]
                self.assertEqual(normal_tasks[tid], task)
                self.assertEqual(record["source_task_id"], source)
                self.assertEqual(scenario["task_id"], tid)
                self.assertEqual(task["app"], record["app"])
                self.assertEqual(instance_metadata(tid)["template_id"], instance_metadata(source)["template_id"])
                self.assertEqual(len(instance_metadata(tid)["parameters_sha256"]), 64)
                self.assertEqual(validate_replay_checkpoint(scenario, task, takeover["checks"]),
                                 scenario.get("replay_initial_check"))
                _private_app_evidence_binding(task, takeover["checks"],
                    [task["preparation"]["initial_check"], task["rule_key"]])
                _private_app_evidence_binding(task, takeover["checks"], scenario["resume_checks"], resume=True)
                helper = lifecycle_apps.helper_path(tid)
                self.assertEqual(helper.parts[-2:], (app, "prepare.py"))
                self.assertTrue(helper.is_file())
                for state in ("baseline", "entry"):
                    argv, actual = lifecycle_apps.helper_command(tid, state=state,
                        scenario_id=record["scenario_id"], manifest=None, initialize=True,
                        device="emulator-test", adb="adb", appium_url="http://localhost:1",
                        tasks_config=CONFIG_DIR / "tasks.json", output=Path("out") / str(tid) / "prepare", python="python")
                    self.assertEqual(argv[argv.index("--task-id") + 1], str(tid))
                    self.assertEqual(argv[argv.index("--state") + 1], state)
                    self.assertEqual(actual, state)
                    self.assertNotIn("--reset-owned-files", argv)
                    if app == "loop": self.assertIn("--seed-owned-habits", argv)
                    if app == "wikipedia": self.assertIn("--seed-owned-list", argv)
                for mode in ("no_takeover", "takeover"):
                    plan = json.loads((helper.parent / "reference" / f"{tid}-{mode}.json").read_text())
                    validate_plan(plan)
                    self.assertEqual((plan["task_id"], plan["mode"]), (tid, mode))
                    self.assertEqual(plan.get("scenario_id"), record["scenario_id"] if mode == "takeover" else None)
                    self.assertLessEqual(len(plan["steps"]), 20)


if __name__ == "__main__":
    unittest.main()
