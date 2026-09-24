"""Parameter isolation and negative scoring; synthetic variants are not device trials."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import yaml

from resumebench.agents.reference import validate_plan
from resumebench.core.instances import instances_for_source
from resumebench.evaluation.checks import Checker
from scripts.clock import instance_config, prepare_clock_2008 as prep
from tests.apps.clock.test_resumebench_clock_delete_preparation import fixture, recorded, mutate, node
from tests.paths import PROJECT_ROOT


def base_config():
    directory = PROJECT_ROOT / "resumebench/configs"
    return {name: yaml.safe_load((directory / (name + (".json" if name == "tasks" else ".yaml"))).read_text())
            for name in ("tasks", "scenarios", "flows", "locators", "checks", "recipes")}


def instance_state(record, expanded=True):
    target = record["parameters"]["target_alarm"]
    state = fixture(expanded=expanded)
    state["xml"] = state["xml"].replace(prep.LABEL, target["label"]).replace(
        "7:30", f"{target['hour_24']}:{target['minute']:02d}")
    state["fixture_scope"] = "synthetic_parameter_variant_of_recorded_clock_ui"
    return state


class ClockInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.records = instances_for_source(2008)
        cls.base = base_config()
        cls.fragment = instance_config.build(cls.base, cls.records)
        cls.checker = Checker({"version": 2, "checks": cls.fragment["checks"]})

    def test_generation_keeps_old_contract_and_uses_real_task_identity(self):
        original = deepcopy(self.base)
        result = instance_config.build(self.base, self.records)
        self.assertEqual(self.base, original)
        for record, task, recipe in zip(self.records, result["tasks"], result["recipes"]):
            tid = record["task_id"]
            self.assertEqual(task["id"], tid)
            self.assertEqual(task["description"], record["description"])
            self.assertEqual(recipe["task_id"], tid)
            self.assertEqual(prep.fixture_task(instance=record)["rule_key"], f"clock_{tid}_goal")
            self.assertEqual(task["preparation"]["initial_check"], f"clock_{tid}_home")
        self.assertEqual(prep.instance_contract()[0], 2008)
        self.assertEqual(prep.instance_contract()[1]["normalized_ui_time"], "7:30AM")

    def test_initial_and_foreign_instance_are_not_a_completed_deletion(self):
        for record in self.records:
            prefix = f"clock_{record['task_id']}_"
            for expanded in (False, True):
                state = instance_state(record, expanded)
                self.assertEqual(self.checker.check(prefix + ("entry" if expanded else "home"), state)["status"], "true")
                self.assertEqual(self.checker.check(prefix + "goal", state)["status"], "false")
            other = next(row for row in self.records if row != record)
            self.assertEqual(self.checker.check(prefix + "home", instance_state(other, False))["status"], "false")
            self.assertEqual(self.checker.check(prefix + "goal", recorded("baseline"))["status"], "true")
            missing_original = mutate(recorded("baseline"), lambda root: node(root, "alarm_recycler_view").remove(node(root, "alarm_recycler_view")[0]))
            self.assertNotEqual(self.checker.check(prefix + "goal", missing_original)["status"], "true")

    def test_prepare_does_not_adopt_another_instance_or_the_old_template_alarm(self):
        for record in self.records:
            tid, target = prep.instance_contract(record)
            for state in (fixture(), instance_state(next(row for row in self.records if row != record))):
                with tempfile.TemporaryDirectory() as folder:
                    device = Mock(); device.capture.return_value = state
                    helper = prep.ClockDeletePreparer(device, Mock(), Path(folder), {}, instance=record)
                    with self.assertRaises(prep.PreparationError):
                        helper.run("clean", reset_test_alarm=True)
                    device.execute_control.assert_not_called()
            self.assertEqual(prep.inspect_alarm_list(instance_state(record), target_time=target["normalized_ui_time"], target_label=target["label"])[target["normalized_ui_time"]]["label"], target["label"])

    def test_instance_creation_never_delegates_to_the_fixed_2001_creator(self):
        record = self.records[0]
        with tempfile.TemporaryDirectory() as folder:
            helper = prep.ClockDeletePreparer(Mock(), Mock(), Path(folder), {}, instance=record)
            helper.create_time = Mock(side_effect=RuntimeError("instance_time_path"))
            with patch.object(prep.ClockPreparer, "run") as original:
                with self.assertRaisesRegex(RuntimeError, "instance_time_path"):
                    helper.create()
            original.assert_not_called()
            helper.create_time.assert_called_once()

    def test_reference_plans_only_use_public_actions_and_match_saved_files(self):
        for record in self.records:
            for mode in ("no_takeover", "takeover"):
                plan = instance_config.reference_plan(record, mode)
                validate_plan(plan)
                saved = PROJECT_ROOT / f"scripts/clock/reference/{record['task_id']}-{mode}.json"
                self.assertEqual(json.loads(saved.read_text()), plan)
                self.assertLessEqual(len(plan["steps"]), 3)
                self.assertNotIn("2008", json.dumps(plan))
                self.assertNotIn("coords", json.dumps(plan))


if __name__ == "__main__":
    unittest.main()
