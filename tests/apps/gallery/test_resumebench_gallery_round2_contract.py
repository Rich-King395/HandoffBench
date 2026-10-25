"""Gallery favorites replay and rename binding across registry and runner boundaries."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.evaluation.checks import Checker
from resumebench.core.config import ConfigError, _tasks
from resumebench.evaluation.apps.gallery_evidence import CONSISTENCY, PACKAGE, SCOPE, SOURCE, image_metadata
from resumebench.core.replay_checkpoint import validate_replay_checkpoint
from resumebench.core.runner import run_task
from scripts.gallery.fixtures import assets, file_rule
from tests.integration.test_resumebench_private_apps_integration import AppDevice, flow, task


def documents(task_id=2022):
    rules = {name: {"package": PACKAGE, "activity": PACKAGE + "/.Main",
        "conditions": [{"name": "page", "equals": {"text": text}}]}
        for name, text in (("home_ui", "start"), ("entry", "entry"), ("handoff", "handoff"))}
    rules.update(home=file_rule(task_id, ui_check="home_ui"), goal=file_rule(task_id, goal=True))
    if task_id == 2022:
        rules["checkpoint"] = file_rule(task_id, checkpoint=True, ui_check="entry")
    current_task = task(SOURCE)
    current_task["id"] = task_id
    scenario = {"id": "gallery_2022_replay", "task_id": task_id, "entry_check": "entry", "flow_id": "flow",
        "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": ["goal"],
        "replay_initial_check": "checkpoint"}
    return {"version": 7, "checks": rules}, current_task, scenario


def snapshot(rule):
    originals = assets(int(rule["root"].rsplit("/", 1)[1]))
    files, media, favorites = {}, [], []
    for index, (path, spec) in enumerate(rule["media"].items(), 1):
        original = rule.get("preserve_media_from", {}).get(path, path)
        metadata = image_metadata(originals[original])
        files[path] = metadata
        media.append({"id": index, "path": path, "state": "live", "deleted_ts": 0,
            "favorite": 0, "type": 1, "size": metadata["bytes"]})
        if spec.get("favorite") == 1:
            favorites.append({"id": index, "path": path})
    return {"status": "ok", "source": SOURCE, "package": PACKAGE, "root": rule["root"],
        "scope": SCOPE, "consistency": CONSISTENCY, "model_calls": 0,
        "live": {"directories": rule["directories"], "files": files},
        "trash_storage": {"directories": [], "files": {}}, "media": media, "favorites": favorites}


class GalleryRoundTwoContractTests(unittest.TestCase):
    def test_rename_requires_a_preexisting_source_and_a_new_destination(self):
        config, current_task, _ = documents(2023)
        self.assertIn(2023, _tasks({"tasks": [current_task]}, Checker(config)))
        source = next(iter(config["checks"]["goal"]["preserve_media_from"].values()))
        for replace_source in ("RB2023Rename/missing.png", "RB2023Rename/trip.png"):
            changed = deepcopy(config)
            changed["checks"]["goal"]["preserve_media_from"] = {"RB2023Rename/trip.png": replace_source}
            with self.subTest(source=replace_source), self.assertRaises(ValueError):
                _tasks({"tasks": [current_task]}, Checker(changed))
        changed = deepcopy(config)
        changed["checks"]["home"]["media"]["RB2023Rename/trip.png"] = deepcopy(changed["checks"]["home"]["media"][source])
        with self.assertRaises(ConfigError):
            _tasks({"tasks": [current_task]}, Checker(changed))

    def test_initial_inventory_cannot_require_a_previous_rename_binding(self):
        config, current_task, _ = documents(2023)
        config["checks"]["home"]["preserve_media_from"] = {"RB2023Rename/travel.png": "RB2023Rename/previous.png"}
        with self.assertRaises(ValueError):
            _tasks({"tasks": [current_task]}, Checker(config))

    def test_checkpoint_accepts_only_the_declared_intermediate_favorite_set(self):
        config, current_task, scenario = documents()
        self.assertEqual(validate_replay_checkpoint(scenario, current_task, Checker(config)), "checkpoint")
        for index, favorite in (("target_a", 0), ("target_b", 1), ("keep", 1)):
            changed = deepcopy(config)
            changed["checks"]["checkpoint"]["media"][f"RB2022Favorites/{index}.png"]["favorite"] = favorite
            with self.subTest(index=index), self.assertRaises(ValueError):
                validate_replay_checkpoint(scenario, current_task, Checker(changed))
        changed = deepcopy(config)
        changed["checks"]["checkpoint"]["media"]["RB2022Favorites/target_a.png"]["rgba_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            validate_replay_checkpoint(scenario, current_task, Checker(changed))

    def test_checkpoint_rejects_other_scope_wrong_page_or_use_as_recovery_score(self):
        for mutate in (
            lambda c, t, s: t.update(id=2023),
            lambda c, t, s: c["checks"]["checkpoint"].update(root="/sdcard/ResumeBench/2023"),
            lambda c, t, s: c["checks"]["checkpoint"].update(ui_check="home_ui"),
            lambda c, t, s: s.update(resume_checks=["checkpoint"]),
            lambda c, t, s: s.update(replay_initial_check="entry"),
        ):
            config, current_task, scenario = documents()
            mutate(config, current_task, scenario)
            with self.subTest(mutate=mutate), self.assertRaises(ValueError):
                validate_replay_checkpoint(scenario, current_task, Checker(config))

    def run_case(self, *, replay=True, mode="takeover", stage="checkpoint", page="entry", preflight=True):
        config, current_task, scenario = documents()
        device = AppDevice(SOURCE, state=page)
        agent = Mock(spec=["decide"])
        agent.decide.side_effect = AssertionError("These preflight/replay tests never call an Agent")
        with tempfile.TemporaryDirectory() as directory, patch(
            "resumebench.evaluation.apps.gallery_evidence.read_gallery_snapshot", return_value=snapshot(config["checks"][stage])
        ) as reader, patch("resumebench.core.runner.execute_takeover", return_value={"status": "VALID", "actions": []}) as takeover:
            kwargs = {"task": current_task, "mode": mode, "device": device, "agent": agent,
                "checker": Checker(config), "run_dir": Path(directory) / "run", "preflight": preflight,
                "takeover_only": replay, "settle_seconds": 0}
            if mode == "takeover":
                kwargs.update(scenario=scenario, flow=flow())
            result = run_task(**kwargs)
            agent.decide.assert_not_called()
            return result, reader.call_count, takeover.call_count

    def test_replay_reads_the_checkpoint_without_producing_an_agent_score(self):
        result, reads, takes = self.run_case()
        self.assertEqual((reads, takes), (1, 1))
        self.assertEqual(result["termination_reason"], "takeover_replay_only")
        self.assertEqual(result["preflight"]["scope"], "takeover_replay_checkpoint")
        self.assertIsNone(result["task_success"])
        self.assertIsNone(result["recovery_success"])
        self.assertEqual(sum(result["counts"]["decisions"].values()), 0)

    def test_full_modes_still_reject_the_intermediate_state_as_a_baseline(self):
        for mode in ("no_takeover", "takeover"):
            result, _, takes = self.run_case(replay=False, mode=mode)
            self.assertEqual(result["termination_reason"], "preflight_error")
            self.assertEqual(result["preflight"]["initial_check_name"], "home")
            self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "false")
            self.assertEqual(takes, 0)

    def test_replay_requires_both_private_state_and_the_declared_ui(self):
        for stage, page in (("home", "entry"), ("goal", "entry"), ("checkpoint", "start")):
            result, _, takes = self.run_case(stage=stage, page=page)
            self.assertEqual(result["termination_reason"], "preflight_error")
            self.assertEqual(takes, 0)
        with self.assertRaisesRegex(ValueError, "requires preflight"):
            self.run_case(preflight=False)


if __name__ == "__main__":
    unittest.main()
