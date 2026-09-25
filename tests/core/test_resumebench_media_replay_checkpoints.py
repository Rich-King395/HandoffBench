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


class GalleryParameterCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from resumebench.core.config import load_suite
        from resumebench.paths import CONFIG_DIR
        suite = load_suite(CONFIG_DIR / "tasks.json", mode="takeover",
                           scenario_id="gallery_2137_undo_first_favorite", include_all_scenarios=True)
        cls.contracts = {}
        for tid in (2022, 2137):
            task = next(row for row in suite["tasks"] if row["id"] == tid)
            scenario = suite["all_scenarios"][f"gallery_{tid}_undo_first_favorite"]
            names = (task["preparation"]["initial_check"], scenario["replay_initial_check"], task["rule_key"])
            checks = {name: deepcopy(suite["checks"].config["checks"][name]) for name in names}
            for rule in tuple(checks.values()):
                if rule.get("ui_check"):
                    checks[rule["ui_check"]] = deepcopy(suite["checks"].config["checks"][rule["ui_check"]])
            cls.contracts[tid] = (task, scenario, {"version": 7, "checks": checks})

    def test_legacy_and_parameter_instances_accept_only_the_declared_first_favorite(self):
        from resumebench.core.instances import get_instance
        for tid, (task, scenario, config) in self.contracts.items():
            with self.subTest(task_id=tid):
                record = get_instance(tid)
                expected = record["parameters"]["first_target_path"] if record else "RB2022Favorites/target_a.png"
                checkpoint = scenario["replay_initial_check"]
                rules = config["checks"]
                self.assertEqual(validate_replay_checkpoint(scenario, task, Checker(config)), checkpoint)
                self.assertEqual({path for path, spec in rules[checkpoint]["media"].items() if spec["favorite"]}, {expected})
                self.assertNotEqual(task["preparation"]["initial_check"], checkpoint)
                self.assertNotIn(checkpoint, scenario["resume_checks"])
                self.assertEqual(Checker(config).required_evidence([checkpoint]), {"fossify_gallery"})

    def test_wrong_roots_and_changed_protected_media_cannot_be_replay_starts(self):
        from resumebench.core.instances import get_instance
        for tid, (task, scenario, original) in self.contracts.items():
            record = get_instance(tid)
            protected = record["parameters"]["protected_path"] if record else "RB2022Favorites/keep.png"
            checkpoint = scenario["replay_initial_check"]
            for stage in (task["preparation"]["initial_check"], checkpoint, task["rule_key"]):
                changed = deepcopy(original)
                changed["checks"][stage]["root"] = f"/sdcard/ResumeBench/{2022 if tid == 2137 else 2137}"
                with self.subTest(task_id=tid, wrong_root_stage=stage), self.assertRaises(ReplayCheckpointConfigError):
                    validate_replay_checkpoint(scenario, task, Checker(changed))
            for field, value in (("sha256", "0" * 64), ("rgba_sha256", "0" * 64), ("state", "trash")):
                changed = deepcopy(original)
                changed["checks"][checkpoint]["media"][protected][field] = value
                with self.subTest(task_id=tid, protected_field=field), self.assertRaises(ReplayCheckpointConfigError):
                    validate_replay_checkpoint(scenario, task, Checker(changed))
            changed = deepcopy(original)
            del changed["checks"][checkpoint]["media"][protected]
            with self.subTest(task_id=tid, missing_protection=True), self.assertRaises(ReplayCheckpointConfigError):
                validate_replay_checkpoint(scenario, task, Checker(changed))

    def test_every_other_favorite_subset_is_rejected_for_seed_and_parameter_instance(self):
        from itertools import product
        for tid, (task, scenario, original) in self.contracts.items():
            checkpoint = scenario["replay_initial_check"]
            media = original["checks"][checkpoint]["media"]
            expected = tuple(spec["favorite"] for spec in media.values())
            for favorites in product((0, 1), repeat=len(media)):
                if favorites == expected:
                    continue
                changed = deepcopy(original)
                for path, favorite in zip(media, favorites):
                    changed["checks"][checkpoint]["media"][path]["favorite"] = favorite
                with self.subTest(task_id=tid, favorites=favorites), self.assertRaises(ReplayCheckpointConfigError):
                    validate_replay_checkpoint(scenario, task, Checker(changed))

    def test_restore_instance_cannot_inherit_favorite_replay_authorization(self):
        task, scenario, config = deepcopy(self.contracts[2137])
        task["id"] = scenario["task_id"] = 2136
        for rule in config["checks"].values():
            if rule.get("source") == "fossify_gallery":
                rule["root"] = "/sdcard/ResumeBench/2136"
        with self.assertRaises(ReplayCheckpointConfigError):
            validate_replay_checkpoint(scenario, task, Checker(config))


if __name__ == "__main__":
    unittest.main()
