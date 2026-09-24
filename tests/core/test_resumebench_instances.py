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
        original = get_instance(2036)
        changed = deepcopy(original)
        changed["parameters"].clear()
        self.assertEqual(get_instance(2036), original)
        self.assertEqual({row["task_id"] for row in instances_for_source(2009)},
                         {2036, 2037, 2072, 2073})
        self.assertIsNone(get_instance(9876))

    def test_cross_app_duplicate_and_legacy_identity_rejected(self):
        original = get_instance(2036)
        for field, value in (("app", "org.wikipedia"), ("source_task_id", 2013), ("task_id", 2009),
                             ("task_id", True), ("template_id", "unknown")):
            record = deepcopy(original); record[field] = value
            with self.subTest(field=field), self.assertRaises(InstanceError):
                self.load([record])
        with self.assertRaises(InstanceError):
            self.load([original, original])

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
        for tid in (2034, 2036):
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
                row = get_instance(2036)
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


if __name__ == "__main__":
    unittest.main()
