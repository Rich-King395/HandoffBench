"""Real Gallery image contracts through Checker, registry and private runner I/O."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.checks import Checker
from resumebench.core.config import ConfigError, _tasks
from resumebench.evaluation.apps.gallery_evidence import CONSISTENCY, PACKAGE, SCOPE, SOURCE, image_metadata
from resumebench.core.runner import run_task
from scripts.gallery.fixtures import PATHS, file_rule, image_asset
from tests.integration.test_resumebench_private_apps_integration import AppDevice, task
from tests.core.test_resumebench_runner import FakeAgent


def gallery_snapshot(task_id, *, goal=False):
    rule = file_rule(task_id, goal=goal)
    live, trash, rows = {}, {}, []
    for index, (role, path) in enumerate(PATHS[task_id].items(), 1):
        rotation = 90 if task_id == 2019 and goal and role == "arrow" else 0
        metadata = image_metadata(image_asset(role, clockwise=rotation))
        spec = rule["media"][path]
        (live if spec["state"] == "live" else trash)[path] = metadata
        rows.append({"id": index, "path": path, "state": spec["state"],
                     "deleted_ts": 0 if spec["state"] == "live" else 123456,
                     "favorite": 0, "type": 1, "size": metadata["bytes"]})
        if task_id == 2018 and goal and role == "restore":
            trash[path] = deepcopy(metadata)  # The App may keep its inactive restore mirror.
    directories = sorted({".", *(str(Path(path).parent) for path in trash)}) if trash else []
    return {"status": "ok", "source": SOURCE, "package": PACKAGE, "root": rule["root"],
            "scope": SCOPE, "consistency": CONSISTENCY, "model_calls": 0,
            "live": {"directories": rule["directories"], "files": live},
            "trash_storage": {"directories": directories, "files": trash}, "media": rows}


def gallery_configuration(task_id):
    current_task = task(SOURCE)
    current_task["id"] = task_id
    rules = {"home_ui": {"package": PACKAGE, "activity": PACKAGE + "/.Main",
              "conditions": [{"name": "home", "equals": {"text": "start"}}]},
             "home": file_rule(task_id, ui_check="home_ui"), "goal": file_rule(task_id, goal=True)}
    return current_task, Checker({"version": 7, "checks": rules})


class GalleryIntegrationTests(unittest.TestCase):
    def test_actual_gallery_rules_bind_task_root_and_preserved_media(self):
        for task_id in (2018, 2019):
            current_task, checker = gallery_configuration(task_id)
            self.assertIn(task_id, _tasks({"tasks": [current_task]}, checker))
            self.assertEqual(checker.required_evidence(["home", "goal"]), {SOURCE})
            current_task["id"] = 2019 if task_id == 2018 else 2018
            with self.assertRaises(ConfigError):
                _tasks({"tasks": [current_task]}, checker)

    def test_actual_private_inventory_restore_rotation_and_protection(self):
        for task_id in (2018, 2019):
            _, checker = gallery_configuration(task_id)
            initial = gallery_snapshot(task_id)
            current = gallery_snapshot(task_id, goal=True)
            state = {"gallery": current, "initial_gallery": initial}
            self.assertEqual(checker.check("goal", state)["status"], "true")
            state["gallery"] = initial
            self.assertEqual(checker.check("goal", state)["status"], "false")
            state["gallery"] = deepcopy(current)
            protected = PATHS[task_id]["weekend" if task_id == 2018 else "keep"]
            state["gallery"]["live"]["files"][protected] = image_metadata(image_asset("arrow"))
            self.assertEqual(checker.check("goal", state)["status"], "false")
            state["gallery"] = current
            state.pop("initial_gallery")
            self.assertEqual(checker.check("goal", state)["status"], "error")
            state["initial_gallery"] = initial
            state["gallery"] = {"status": "error"}
            self.assertEqual(checker.check("goal", state)["status"], "error")

    def test_real_provider_contract_runs_only_preflight_terminal_and_remains_private(self):
        with tempfile.TemporaryDirectory() as directory:
            for task_id in (2018, 2019):
                current_task, checker = gallery_configuration(task_id)
                device = AppDevice(SOURCE)
                agent = FakeAgent([{"action": "done"}])
                reads = [gallery_snapshot(task_id), gallery_snapshot(task_id, goal=True)]
                with patch("resumebench.evaluation.apps.gallery_evidence.read_gallery_snapshot", side_effect=reads) as reader:
                    result = run_task(task=current_task, mode="no_takeover", device=device, agent=agent,
                        checker=checker, run_dir=Path(directory) / str(task_id), preflight=True, settle_seconds=0)
                self.assertTrue(result["task_success"], result)
                self.assertEqual(reader.call_count, 2)
                for call in reader.call_args_list:
                    self.assertEqual(call.args, (device.adb_path, device.serial, f"/sdcard/ResumeBench/{task_id}"))
                    self.assertIn("deadline", call.kwargs)
                run_dir = Path(result["run_dir"])
                self.assertEqual(len(list(run_dir.glob("private/*/gallery.json"))), 2)
                public = json.dumps(agent.requests)
                for private in ("initial_gallery", "rgba_sha256", "trash_storage", "deleted_ts"):
                    self.assertNotIn(private, public)
                    self.assertNotIn(private, (run_dir / "agent_trace.jsonl").read_text())


if __name__ == "__main__":
    unittest.main()
