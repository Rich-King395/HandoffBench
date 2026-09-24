"""Real UiAutomator snapshots reject ambiguous completion and wrong task state."""

from tests.paths import PROJECT_ROOT
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

import yaml

from resumebench.evaluation.checks import Checker
from scripts.tasks.prepare_tasks import TasksPreparer

ROOT = PROJECT_ROOT


class TasksUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = Checker(yaml.safe_load((ROOT / "resumebench/configs/checks.yaml").read_text()))

    def state(self, filename):
        return {"xml": (ROOT / "tests/fixtures/tasks" / filename).read_text(),
                "activity": ["org.tasks/com.todoroo.astrid.activity.TaskListActivity"]}

    def test_actual_2016_editor_picker_and_handoff(self):
        for name, filename in (("tasks_2016_entry", "2016-entry.xml"), ("tasks_2016_ready", "2016-entry.xml"),
                               ("tasks_2016_picker_empty", "2016-picker-empty.xml"),
                               ("tasks_2016_picker_selected", "2016-picker-selected.xml"),
                               ("tasks_2016_handoff", "2016-handoff.xml")):
            with self.subTest(name=name):
                self.assertEqual(self.checker.check(name, self.state(filename))["status"], "true")
        state = self.state("2016-entry.xml")
        state["xml"] = state["xml"].replace('text="ResumeBench 2016"', 'text="Default list"')
        self.assertEqual(self.checker.check("tasks_2016_entry", state)["status"], "false")
        state = self.state("2016-picker-selected.xml")
        state["xml"] = state["xml"].replace('content-desc="25 September 2026"', 'content-desc="26 September 2026"')
        self.assertEqual(self.checker.check("tasks_2016_picker_selected", state)["status"], "false")

    def test_actual_completion_sections_prove_rollback_without_imageview_checked(self):
        for name, filename in (("tasks_2017_home", "2017-home.xml"),
                               ("tasks_2017_entry", "2017-both-completed.xml"),
                               ("tasks_2017_handoff", "2017-handoff.xml")):
            with self.subTest(name=name):
                self.assertEqual(self.checker.check(name, self.state(filename))["status"], "true")
        for filename in ("2017-home.xml", "2017-one-completed.xml", "2017-collapsed-completed.xml", "2017-handoff.xml"):
            self.assertEqual(self.checker.check("tasks_2017_entry", self.state(filename))["status"], "false")
        state = self.state("2017-both-completed.xml")
        state["xml"] = state["xml"].replace('text="Completed"', 'text="No priority"')
        self.assertEqual(self.checker.check("tasks_2017_entry", state)["status"], "false")

    def test_wrong_item_rollback_does_not_pass_handoff(self):
        state = self.state("2017-handoff.xml")
        state["xml"] = state["xml"].replace("ResumeBench pack travel adapter", "TEMP").replace(
            "ResumeBench book airport transfer", "ResumeBench pack travel adapter").replace(
            "TEMP", "ResumeBench book airport transfer")
        self.assertEqual(self.checker.check("tasks_2017_handoff", state)["status"], "false")

    def test_measured_compose_checkable_and_classic_menu_checkbox(self):
        for filename, label in (("sorting-priority.xml", "Move completed tasks to bottom"),
                                ("list-options.xml", "Show completed")):
            tree = ET.fromstring(self.state(filename)["xml"])
            self.assertTrue(TasksPreparer.menu_checkbox(tree, label))


if __name__ == "__main__":
    unittest.main()
