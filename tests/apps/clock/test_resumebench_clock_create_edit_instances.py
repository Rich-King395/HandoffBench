"""Clock create/edit instance contracts and counterexamples; no live device."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import yaml

from resumebench.agents.reference import validate_plan
from resumebench.evaluation.checks import Checker
from scripts.clock import create_edit_instances as prep, instance_config
from tests.apps.clock.test_resumebench_clock_edit_preparation import fixture as edit_fixture, recorded, mutate, node
from tests.paths import PROJECT_ROOT


def records():
    return json.loads((PROJECT_ROOT / "tests/fixtures/clock_parameter_instances/records.json").read_text())


def config():
    base = PROJECT_ROOT / "resumebench/configs"
    return {key: yaml.safe_load((base / (key + (".json" if key == "tasks" else ".yaml"))).read_text())
            for key in ("tasks", "scenarios", "checks", "flows", "locators", "recipes")}


def create_state(name, *, label=True):
    state = recorded(name)
    state["xml"] = state["xml"].replace("7:30", "6:30").replace("Morning commute", "Morning reading")
    if not label:
        def blank(root):
            row = node(root, "alarm_recycler_view")[0]
            labels = prep._nodes(row, prep.PREFIX + "edit_label")
            if labels:
                labels[0].set("text", "Label")
                labels[0].set("content-desc", "No label specified")
            else:
                for n in prep._nodes(row, prep.PREFIX + "label"):
                    row.remove(n)
        state = mutate(state, blank)
    return state


def edited_state(*, expanded=True, goal=False, weekdays=False):
    state = edit_fixture(expanded=expanded, alarm_time="6:45AM" if goal else "6:15AM", weekdays=weekdays)
    state["xml"] = state["xml"].replace("ResumeBench commute", "ResumeBench school run")
    return state


class ClockCreateEditInstancesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, cls.base = records(), config()
        cls.fragment = instance_config.build(cls.base, cls.rows)
        cls.checker = Checker({"version": 2, "checks": cls.fragment["checks"]})

    def test_activation_waits_for_alarm_rows_before_instance_inventory(self):
        ready = recorded("baseline")
        loading = mutate(ready, lambda root: [node(root, "alarm_recycler_view").remove(child)
                                             for child in list(node(root, "alarm_recycler_view"))])
        previous_app = {**ready, "activity": ["com.example.previous/.Main"]}
        device = Mock()
        device.capture.side_effect = [previous_app, loading, ready]
        with tempfile.TemporaryDirectory() as folder:
            report = {}
            helper = prep.ClockInstancePreparer(device, Mock(), Path(folder), report,
                                                instance=self.rows[1])
            helper.run("clean")
        self.assertEqual(device.execute_control.call_count, 1)
        self.assertEqual(device.execute_control.call_args.args[0],
                         {"op": "activate_app", "package": prep.PACKAGE})
        self.assertEqual(len(report["final_inventory"]), 2)

    def test_contract_rejects_ambiguous_labels_times_and_other_templates(self):
        for source in self.rows:
            for key, value in (("enabled", False), ("hour_24", True), ("label", "a\"b"), ("repeat_days", [])):
                bad = deepcopy(source)
                bad["parameters"]["target_alarm"][key] = value
                with self.subTest(task=source["task_id"], key=key), self.assertRaises(prep.PreparationError):
                    prep.instance_contract(bad)
        bad = deepcopy(self.rows[1]);bad["parameters"]["initial_alarm"] = deepcopy(bad["parameters"]["target_alarm"])
        bad["parameters"]["initial_alarm"]["repeat_days"] = list(prep.DAYS)
        with self.assertRaises(prep.PreparationError):
            prep.instance_contract(bad)
        with self.assertRaises(prep.PreparationError):
            prep.instance_contract({"source_task_id": 2008})

    def test_build_is_pure_and_does_not_cascade_overlapping_time_replacements(self):
        before = deepcopy(self.base)
        self.assertEqual(instance_config.build(self.base, self.rows), self.fragment)
        self.assertEqual(self.base, before)
        for record, task, recipe in zip(self.rows, self.fragment["tasks"], self.fragment["recipes"]):
            self.assertEqual(task["id"], record["task_id"])
            self.assertEqual(task["description"], record["description"])
            self.assertEqual(recipe["task_id"], record["task_id"])
            self.assertEqual(prep.fixture_task(task, instance=record), task)
        edit_entry = self.fragment["checks"]["clock_2127_entry"]
        self.assertIn("(?:6:15|6:45)", json.dumps(edit_entry))
        self.assertNotIn("7:00", json.dumps(edit_entry))
        flow = self.fragment["flows"]["clock_2127_set_weekdays"]
        self.assertIn("(?:6:15|6:45)", json.dumps(flow["preserve_fields"]))
        self.assertEqual(self.fragment["recipes"][1]["scenarios"][0]["takeover_type"], ["3_or_4_progress_assistance"])
        self.assertNotIn("Morning reading", self.fragment["tasks"][0]["visible_contract"])

    def test_creation_initial_entry_handoff_goal_and_recovery_are_distinct(self):
        cases = [("home", recorded("baseline"), True), ("entry", create_state("entry"), True),
                 ("handoff", create_state("handoff"), True), ("goal", recorded("baseline"), False),
                 ("goal", create_state("handoff"), False), ("goal", create_state("weekdays_expanded", label=False), True),
                 ("recovery", create_state("weekdays_expanded", label=False), False),
                 ("recovery", create_state("weekdays_expanded"), True)]
        for rule, state, expected in cases:
            with self.subTest(rule=rule, expected=expected):
                self.assertEqual(self.checker.check("clock_2126_" + rule, state)["status"] == "true", expected)
        for name in ("entry", "handoff", "all_days", "weekdays_expanded", "weekdays_collapsed"):
            self.assertEqual(prep.inspect_alarm_list(create_state(name), instance=self.rows[0])["6:30AM"]["enabled"], True)
            self.assertNotEqual(self.checker.check("clock_2126_goal", recorded(name))["status"], "true")

    def test_edit_accepts_both_prefix_times_but_goal_only_accepts_new_weekday_time(self):
        for goal in (False, True):
            state = edited_state(goal=goal)
            self.assertEqual(self.checker.check("clock_2127_entry", state)["status"], "true")
            handoff = edited_state(goal=goal, weekdays=True)
            self.assertEqual(self.checker.check("clock_2127_handoff", handoff)["status"], "true")
            self.assertEqual(self.checker.check("clock_2127_goal", handoff)["status"] == "true", goal)
            self.assertEqual(prep.inspect_alarm_list(handoff, instance=self.rows[1])["6:45AM" if goal else "6:15AM"]["days"], list(prep.WEEKDAYS))
        self.assertEqual(self.checker.check("clock_2127_home", edited_state(expanded=False))["status"], "true")
        self.assertNotEqual(self.checker.check("clock_2127_goal", edited_state(goal=True))["status"], "true")
        self.assertEqual(self.checker.check("clock_2127_goal", edited_state(goal=True, weekdays=True, expanded=False))["status"], "true")

    def test_duplicate_missing_changed_or_disabled_originals_never_pass_goal(self):
        for record, good in ((self.rows[0], create_state("weekdays_expanded")),
                             (self.rows[1], edited_state(goal=True, weekdays=True))):
            def listing(root):return node(root, "alarm_recycler_view")
            changes = [lambda r: listing(r).append(deepcopy(listing(r)[0])),
                       lambda r: listing(r).remove(listing(r)[1]),
                       lambda r: node(listing(r)[1], "onoff").set("checked", "true"),
                       lambda r: node(listing(r)[0], "onoff").set("checked", "false"),
                       lambda r: listing(r).set("scrollable", "true")]
            for change in changes:
                with self.subTest(task=record["task_id"]):
                    invalid = mutate(good, change)
                    self.assertNotEqual(self.checker.check(f'clock_{record["task_id"]}_goal', invalid)["status"], "true")
                    with self.assertRaises(prep.PreparationError):
                        prep.inspect_alarm_list(invalid, instance=record)

    def test_preparation_never_adopts_other_instance_or_seed_alarms(self):
        for record in self.rows:
            for state in (recorded("entry"), edit_fixture()):
                with tempfile.TemporaryDirectory() as folder:
                    device = Mock();device.capture.return_value = state
                    helper = prep.ClockInstancePreparer(device, Mock(), Path(folder), {}, instance=record)
                    with self.assertRaises(prep.PreparationError):
                        helper.run("clean", reset_test_alarm=True)
                    device.execute_control.assert_not_called()

    def test_initial_inspection_cannot_adopt_anonymous_edit_alarm(self):
        state = edited_state()
        def anonymous(root):
            label = node(root, "edit_label");label.set("text", "Label");label.set("content-desc", "No label specified")
        state = mutate(state, anonymous)
        with self.assertRaises(prep.PreparationError):
            prep.inspect_alarm_list(state, instance=self.rows[1])
        allowed = prep.inspect_alarm_list(state, instance=self.rows[1], allow_created_unlabelled=True)
        self.assertEqual(allowed["6:15AM"]["label"], "")

    def test_reference_paths_use_public_controls_and_fit_shared_twenty_decisions(self):
        for record in self.rows:
            for mode in ("no_takeover", "takeover"):
                plan = instance_config.reference_plan(record, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan["steps"]), 20)
                saved = PROJECT_ROOT / f'scripts/clock/reference/{record["task_id"]}-{mode}.json'
                self.assertEqual(json.loads(saved.read_text()), plan)
                self.assertNotIn('"coords"', json.dumps(plan))


if __name__ == "__main__":
    unittest.main()
