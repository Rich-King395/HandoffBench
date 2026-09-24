"""New operation seeds keep their own identity, progress and private boundaries."""
from copy import deepcopy
from pathlib import Path
import unittest

from resumebench.batch import lifecycle_apps
from resumebench.core.config import ConfigError, _private_app_evidence_binding, _ui_check_reference
from resumebench.core.instances import TEMPLATES, get_instance, instance_metadata, source_task_id
from resumebench.core.replay_checkpoint import ReplayCheckpointConfigError, validate_replay_checkpoint
from resumebench.evaluation.checks import Checker


CASES = {
    2090: ("android_chrome", "com.android.chrome", "91.0.4472.114", "chrome.rename_bookmark.v1"),
    2091: ("android_chrome", "com.android.chrome", "91.0.4472.114", "chrome.move_bookmark.v1"),
    2092: ("android_antennapod", "de.danoeh.antennapod", "3.12.2", "antennapod.unfavorite_episode.v1"),
    2093: ("android_antennapod", "de.danoeh.antennapod", "3.12.2", "antennapod.remove_queue_episode.v1"),
}


def contract(task_id, checkpoint=False):
    source, package, version, _ = CASES[task_id]
    boundary_kind = ("archived_checkpoint" if task_id == 2091 else "checkpoint") if checkpoint else "initial"
    rules = {kind: {"source": source, "package": package, "task_id": task_id, "kind": kind}
             for kind in ("initial", "goal")}
    rules["entry_ui"] = {"package": package, "activity": package + "/.MainActivity", "conditions": [
        {"name": "visible_entry", "equals": {"resource-id": package + ":id/entry"}, "exactly": 1}]}
    rules["other_ui"] = deepcopy(rules["entry_ui"])
    rules["boundary"] = {"source": source, "package": package, "task_id": task_id,
                         "kind": boundary_kind, "ui_check": "entry_ui"}
    rules["checkpoint"] = deepcopy(rules["boundary"])
    task = {"id": task_id, "app": package, "rule_key": "goal", "preparation": {"initial_check": "initial"},
            "environment": {"android_api": 31, "width": 1080, "height": 2400, "density": 420,
                            "locale": "en-US", "orientation": "portrait", "app_version": version}}
    scenario = {"task_id": task_id, "entry_check": "boundary", "replay_initial_check": "checkpoint",
                "resume_checks": ["goal"]}
    return task, scenario, Checker({"version": 11, "checks": rules})


class OperationSeedBoundaryTests(unittest.TestCase):
    def test_new_operations_are_seeds_not_parameter_aliases_of_opposite_operations(self):
        for task_id, (_, _, _, template) in CASES.items():
            with self.subTest(task_id=task_id):
                self.assertIsNone(get_instance(task_id))
                self.assertEqual(TEMPLATES[task_id][0], template)  # Explicit renderer authorization is separate from seed identity.
                self.assertEqual(source_task_id(task_id), task_id)
                self.assertEqual(instance_metadata(task_id), {"template_id": template,
                    "source_task_id": task_id, "parameters_sha256": None})

    def test_all_four_private_boundaries_require_own_identity_app_and_environment(self):
        for task_id in CASES:
            task, _, checker = contract(task_id)
            with self.subTest(task_id=task_id):
                _private_app_evidence_binding(task, checker, ["initial", "goal", "boundary"])
                _ui_check_reference("boundary", checker, "new operation entry")
                for change in (lambda value: value.update(id=task_id + 100),
                               lambda value: value.update(app="org.example.wrong"),
                               lambda value: value["environment"].update(app_version="latest")):
                    altered = deepcopy(task)
                    change(altered)
                    with self.assertRaises(ConfigError):
                        _private_app_evidence_binding(altered, checker, ["boundary"])
                with self.assertRaises(ConfigError):
                    _private_app_evidence_binding(task, checker, ["boundary"], resume=True)

    def test_archived_and_dequeued_progress_are_explicit_replay_only_contracts(self):
        for task_id in (2091, 2093):
            task, scenario, checker = contract(task_id, checkpoint=True)
            with self.subTest(task_id=task_id):
                self.assertEqual(validate_replay_checkpoint(scenario, task, checker), "checkpoint")
                _ui_check_reference("checkpoint", checker, "declared replay entry")
                self.assertEqual(task["preparation"]["initial_check"], "initial")
                self.assertEqual(scenario["resume_checks"], ["goal"])
                checker.config["checks"]["initial"]["kind"] = checker.config["checks"]["checkpoint"]["kind"]
                with self.assertRaises(ConfigError):
                    _private_app_evidence_binding(task, checker, ["initial", "goal"])

    def test_replay_cannot_borrow_other_task_inventory_or_a_different_progress_kind(self):
        for task_id, foreign in ((2091, 2090), (2091, 2083), (2093, 2085), (2093, 2089)):
            for edit in (lambda rules: rules["checkpoint"].update(task_id=foreign),
                         lambda rules: rules["boundary"].update(task_id=foreign),
                         lambda rules: rules["checkpoint"].update(kind="initial"),
                         lambda rules: rules["boundary"].update(kind="goal"),
                         lambda rules: rules["initial"].update(kind="goal"),
                         lambda rules: rules["goal"].update(kind="initial"),
                         lambda rules: rules["boundary"].update(ui_check="other_ui"),
                         lambda rules: rules.update(checkpoint=deepcopy(rules["entry_ui"]))):
                task, scenario, checker = contract(task_id, checkpoint=True)
                edit(checker.config["checks"])
                with self.subTest(task_id=task_id, foreign=foreign, edit=edit), self.assertRaises(ReplayCheckpointConfigError):
                    validate_replay_checkpoint(scenario, task, checker)

    def test_non_checkpoint_operations_cannot_claim_the_exception(self):
        for task_id, foreign in ((2091, 2090), (2093, 2092)):
            task, scenario, checker = contract(task_id, checkpoint=True)
            task["id"] = scenario["task_id"] = foreign
            for rule in checker.config["checks"].values():
                if "task_id" in rule:
                    rule["task_id"] = foreign
            with self.subTest(task_id=foreign), self.assertRaises(ReplayCheckpointConfigError):
                validate_replay_checkpoint(scenario, task, checker)

    def test_replay_progress_cannot_be_reported_as_recovery_success(self):
        for task_id in (2091, 2093):
            task, scenario, checker = contract(task_id, checkpoint=True)
            scenario["resume_checks"] = ["checkpoint"]
            with self.subTest(task_id=task_id), self.assertRaises(ReplayCheckpointConfigError):
                validate_replay_checkpoint(scenario, task, checker)

    def test_lifecycle_keeps_real_seed_ids_and_does_not_silently_convert_starts_to_checkpoints(self):
        for task_id in CASES:
            app = "chrome" if task_id in (2090, 2091) else "antennapod"
            for state in ("baseline", "entry", "checkpoint"):
                args, actual = lifecycle_apps.helper_command(task_id, state=state, scenario_id="owned_scenario",
                    manifest=None, initialize=True, device="emulator-5998", adb="adb",
                    appium_url="http://localhost:1", tasks_config="tasks.json", output=Path("/tmp/new-operation"),
                    python="python")
                with self.subTest(task_id=task_id, state=state):
                    self.assertIn(f"scripts/{app}/prepare.py", args[1])
                    self.assertEqual(args[args.index("--task-id") + 1], str(task_id))
                    self.assertEqual(args[args.index("--state") + 1], state)
                    self.assertEqual(actual, state)
                    self.assertIn("--manifest", args)
                    self.assertIn("--seed-owned-bookmarks" if app == "chrome" else "--seed-owned-feed", args)
                    self.assertNotIn("--reset-owned-files", args)
        with self.assertRaises(lifecycle_apps.LifecycleError):
            lifecycle_apps.helper_path(9999)


if __name__ == "__main__":
    unittest.main()
