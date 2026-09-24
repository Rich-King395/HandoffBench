"""Saved intermediate media/reading states cannot become ordinary starts."""
from copy import deepcopy
import unittest

from resumebench.core.replay_checkpoint import ReplayCheckpointConfigError, validate_replay_checkpoint
from resumebench.evaluation.checks import Checker


def contract(task_id, source, package):
    rules = {kind: {"source": source, "package": package, "task_id": task_id, "kind": kind}
             for kind in ("initial", "checkpoint", "goal")}
    rules["entry"] = {"package": package, "activity": package + "/.MainActivity", "conditions": [
        {"name": "visible_entry", "equals": {"resource-id": package + ":id/entry"}, "exactly": 1}]}
    rules["checkpoint"]["ui_check"] = "entry"
    task = {"id": task_id, "app": package, "rule_key": "goal", "preparation": {"initial_check": "initial"}}
    scenario = {"task_id": task_id, "entry_check": "entry", "replay_initial_check": "checkpoint",
                "resume_checks": ["goal"]}
    return task, scenario, Checker({"version": 9, "checks": rules})


class MediaCheckpointTests(unittest.TestCase):
    CASES = ((2029, "android_vlc", "org.videolan.vlc"), (2033, "android_wikipedia", "org.wikipedia"))

    def test_saved_order_and_theme_have_separate_replay_only_contracts(self):
        for args in self.CASES:
            task, scenario, checker = contract(*args)
            with self.subTest(task=args[0]):
                self.assertEqual(validate_replay_checkpoint(scenario, task, checker), "checkpoint")
                self.assertEqual(task["preparation"]["initial_check"], "initial")
                self.assertEqual(scenario["resume_checks"], ["goal"])
                self.assertEqual(checker.required_evidence(["checkpoint"]), {args[1]})

    def test_other_tasks_cannot_acquire_saved_progress_exception(self):
        for args, other in ((self.CASES[0], 2028), (self.CASES[1], 2031)):
            task, scenario, checker = contract(*args)
            task["id"] = scenario["task_id"] = other
            for kind in ("initial", "checkpoint", "goal"):
                checker.config["checks"][kind]["task_id"] = other
            with self.subTest(task=other), self.assertRaises(ReplayCheckpointConfigError):
                validate_replay_checkpoint(scenario, task, checker)

    def test_checkpoint_cannot_be_a_goal_or_a_ui_only_shortcut(self):
        for args in self.CASES:
            for edit in (lambda rules: rules["checkpoint"].update(kind="goal"),
                         lambda rules: rules.update(checkpoint=deepcopy(rules["entry"])),
                         lambda rules: rules["initial"].update(kind="checkpoint"),
                         lambda rules: rules["goal"].update(task_id=2026),
                         lambda rules: rules["checkpoint"].update(ui_check="initial")):
                task, scenario, checker = contract(*args)
                edit(checker.config["checks"])
                with self.subTest(task=args[0], mutation=edit), self.assertRaises(ReplayCheckpointConfigError):
                    validate_replay_checkpoint(scenario, task, checker)

    def test_saved_progress_does_not_satisfy_recovery_contract(self):
        for args in self.CASES:
            task, scenario, checker = contract(*args)
            scenario["resume_checks"] = ["checkpoint"]
            with self.subTest(task=args[0]), self.assertRaises(ReplayCheckpointConfigError):
                validate_replay_checkpoint(scenario, task, checker)


if __name__ == "__main__":
    unittest.main()
