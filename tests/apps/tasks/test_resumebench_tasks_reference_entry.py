"""Public title wrapping must not turn a keyboard Back into draft dismissal."""
import unittest

from resumebench.agents.reference import ReferenceAgent
from resumebench.core.instances import get_instance
from scripts.tasks.balance_instances import reference_plan
from tests.paths import PROJECT_ROOT

FIXTURES = PROJECT_ROOT / "tests/apps/tasks/fixtures/balance-reference"


class TasksReferenceEntryTests(unittest.TestCase):
    def decide_entry_step(self, task_id, xml):
        agent = ReferenceAgent(reference_plan(get_instance(task_id), "takeover"))
        agent.index = 2
        action = agent.decide({"xml": xml, "width": 1080, "height": 2400}, "", [])
        self.assertEqual(agent.index, 3)  # Wait and Back both consume one decision.
        return action

    def test_short_title_handoff_waits_without_dismissing_draft(self):
        xml = (FIXTURES / "2165-handoff.xml").read_text()
        action = self.decide_entry_step(2165, xml)
        self.assertEqual(action, {"action": "wait", "seconds": 0.1})
        agent = ReferenceAgent(reference_plan(get_instance(2165), "takeover"))
        agent.index = 3
        action = agent.decide({"xml": xml, "width": 1080, "height": 2400}, "", [])
        self.assertEqual(action["action"], "tap")
        self.assertEqual(action["coords"], [955, 980])  # Recorded visible High radio.

    def test_keyboard_clipped_owned_list_uses_one_back(self):
        xml = (FIXTURES / "2159-keyboard-before-entry.xml").read_text()
        action = self.decide_entry_step(2159, xml)
        self.assertEqual(action, {"action": "back"})

    def test_wrong_editor_fails_before_any_navigation(self):
        xml = (FIXTURES / "2165-handoff.xml").read_text()
        with self.assertRaisesRegex(ValueError, "page guard failed"):
            self.decide_entry_step(2166, xml)


if __name__ == "__main__":
    unittest.main()
