"""New Tasks UI guards are checked against captured controls, not coordinates."""

from tests.paths import PROJECT_ROOT, TESTS_ROOT
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from resumebench.agents.reference import ReferenceAgent
from scripts.tasks.prepare_tasks import TasksPreparer

BASE = TESTS_ROOT / "fixtures/tasks/round2"


class TasksRoundTwoUiTests(unittest.TestCase):
    def setUp(self):
        self.checker = Checker(json.loads((BASE / "checks.json").read_text()))

    def state(self, name):
        return {"xml": (BASE / f"{name}.xml").read_text(),
                "activity": ["org.tasks/com.todoroo.astrid.activity.TaskListActivity"]}

    def test_all_calibrated_pages_pass(self):
        for path in sorted(BASE.glob("tasks_*.xml")):
            with self.subTest(check=path.stem):
                self.assertEqual(self.checker.check(path.stem, self.state(path.stem))["status"], "true")

    def test_progress_rollback_requires_changed_description_then_original_value(self):
        entry, handoff = self.state("tasks_2020_entry"), self.state("tasks_2020_handoff")
        self.assertEqual(self.checker.check("tasks_2020_entry", handoff)["status"], "false")
        self.assertEqual(self.checker.check("tasks_2020_handoff", entry)["status"], "false")
        bad = self.state("tasks_2020_entry")
        bad["xml"] = bad["xml"].replace("ResumeBench review travel briefing", "Another task")
        self.assertEqual(self.checker.check("tasks_2020_entry", bad)["status"], "false")

    def test_migration_requires_original_source_task_and_correct_handoff(self):
        for check, old, new in (
            ("tasks_2021_entry", "ResumeBench 2021 Inbox", "ResumeBench 2021 Trip"),
            ("tasks_2021_moved_draft", "ResumeBench 2021 Trip", "Default list"),
            ("tasks_2021_handoff", "ResumeBench check inbox policy", "ResumeBench reserve airport shuttle"),
        ):
            state = self.state(check)
            state["xml"] = state["xml"].replace(old, new)
            self.assertEqual(self.checker.check(check, state)["status"], "false")
        self.assertEqual(self.checker.check("tasks_2021_source_after_move", self.state("tasks_2021_home"))["status"], "false")

    def test_reference_select_all_uses_captured_public_system_menu(self):
        root = PROJECT_ROOT
        for mode in ("no_takeover", "takeover"):
            plan = json.loads((root / f"scripts/tasks/reference/2020-{mode}.json").read_text())
            self.assertIs(plan["include_system_windows"], True)
            agent = ReferenceAgent(plan)
            agent.index = next(i for i, step in enumerate(plan["steps"]) if step["name"] == "draft_select_all")
            action = agent.decide({"xml": (BASE / "2020_select_all_public.xml").read_text(),
                                   "width": 1080, "height": 2400}, "", [])
            self.assertEqual(action["action"], "tap")
            self.assertEqual(len(action["coords"]), 2)
            replacement = plan["steps"][agent.index]["action"]
            self.assertEqual(replacement["action"], "text")
            self.assertFalse(replacement.get("coords"))

    def test_preparer_rejects_aggregate_list_labels_as_owned_home(self):
        for task_id in (2020, 2021):
            good = ET.fromstring(self.state(f"tasks_{task_id}_home")["xml"])
            self.assertTrue(TasksPreparer.existing_home(good, task_id))
        wrong = ET.fromstring((BASE / "2020_recently_modified_wrong_home.xml").read_text())
        self.assertGreater(TasksPreparer.count(wrong, text="ResumeBench 2020"), 0)
        self.assertFalse(TasksPreparer.existing_home(wrong, 2020))
        self.assertFalse(TasksPreparer.existing_home(wrong, 2021))


if __name__ == "__main__":
    unittest.main()
