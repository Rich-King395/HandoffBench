"""Exercise real CLI dispatch while forbidding ADB, model imports and .env reads."""

from tests.paths import PROJECT_ROOT

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest


ROOT = PROJECT_ROOT


# Python automatically imports this from a temporary PYTHONPATH directory in
# each CLI subprocess. The marker proves the guard was installed successfully.
OFFLINE_GUARD = r'''
import builtins
import importlib.abc
import io
import os
import pathlib
import socket
import subprocess
import sys

class OfflineImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        blocked = ("resumebench.models", "openai", "dashscope", "dotenv",
                   "requests", "httpx", "resumebench.agents.qwen", "resumebench.agents.deepseek",
                   "resumebench.agents.ui_voyager", "appium", "selenium")
        if any(fullname == name or fullname.startswith(name + ".") for name in blocked):
            raise AssertionError("Offline CLI imported forbidden module: " + fullname)

sys.meta_path.insert(0, OfflineImports())

def forbidden_process(*args, **kwargs):
    raise AssertionError("Offline CLI attempted a child process")

def forbidden_network(*args, **kwargs):
    raise AssertionError("Offline CLI attempted network access")

subprocess.run = forbidden_process
subprocess.Popen = forbidden_process
socket.create_connection = forbidden_network
socket.socket.connect = forbidden_network
socket.socket.connect_ex = forbidden_network

def guarded_open(original):
    def wrapper(file, *args, **kwargs):
        if not isinstance(file, int):
            name = os.path.basename(os.fsdecode(file))
            if name == ".env" or name.startswith(".env."):
                raise AssertionError("Offline CLI tried to read an environment file")
        return original(file, *args, **kwargs)
    return wrapper

builtins.open = guarded_open(builtins.open)
io.open = guarded_open(io.open)
pathlib.Path.open = guarded_open(pathlib.Path.open)
with open(os.environ["RESUMEBENCH_TEST_GUARD_MARKER"], "w") as stream:
    stream.write("installed")
'''


class CliTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        (self.directory / "sitecustomize.py").write_text(textwrap.dedent(OFFLINE_GUARD))
        self.invocations = 0

    def cli(self, *arguments):
        self.invocations += 1
        marker = self.directory / f"guard-{self.invocations}"
        env = os.environ.copy()
        env["PYTHONPATH"] = os.pathsep.join([str(self.directory), str(ROOT)])
        env["RESUMEBENCH_TEST_GUARD_MARKER"] = str(marker)
        completed = subprocess.run(
            [sys.executable, str(ROOT / "main.py"), "--task-id-space", "legacy", *map(str, arguments)],
            cwd=self.directory,
            env=env,
            text=True,
            capture_output=True,
            timeout=20,
        )
        self.assertTrue(marker.exists(), f"The offline process guard did not load: {completed.stderr}")
        self.assertEqual(marker.read_text(), "installed")
        self.assertNotIn("AssertionError", completed.stderr, completed.stderr)
        return completed

    def test_both_mode_configurations_validate_without_device_or_model(self):
        for mode, extra, expected_ids in (
            ("no_takeover", [], [task["id"] for task in json.loads((ROOT / "resumebench/configs/tasks.json").read_text())["tasks"]]),
            ("takeover", ["--scenario", "maps_157_inspect_place"], [157]),
            ("takeover", ["--scenario", "clock_2001_label_alarm"], [2001]),
            ("takeover", ["--scenario", "contacts_2002_fill_phone"], [2002]),
            ("takeover", ["--scenario", "calendar_2003_add_description"], [2003]),
            ("takeover", ["--scenario", "contacts_2004_fill_email"], [2004]),
            ("takeover", ["--scenario", "clock_2005_set_weekdays"], [2005]),
            ("takeover", ["--scenario", "calendar_2006_set_start"], [2006]),
            ("takeover", ["--scenario", "maps_2007_select_final_stop"], [2007]),
            ("takeover", ["--scenario", "clock_2008_delete_obsolete_alarm"], [2008]),
            ("takeover", ["--scenario", "contacts_2009_view_taylor"], [2009]),
            ("takeover", ["--scenario", "calendar_2010_protect_review_note"], [2010]),
            ("takeover", ["--scenario", "maps_2011_set_kilometers"], [2011]),
            ("takeover", ["--scenario", "markor_2012_write_first_item"], [2012]),
            ("takeover", ["--scenario", "markor_2013_browse_weekend"], [2013]),
            ("takeover", ["--scenario", "filemanager_2014_move_first_booking"], [2014]),
            ("takeover", ["--scenario", "filemanager_2015_finish_rename"], [2015]),
            ("takeover", ["--scenario", "tasks_2016_supply_due_date"], [2016]),
            ("takeover", ["--scenario", "tasks_2017_reopen_completed_item"], [2017]),
            ("takeover", ["--scenario", "gallery_2018_browse_weekend"], [2018]),
            ("takeover", ["--scenario", "gallery_2019_finish_rotation"], [2019]),
            ("takeover", ["--scenario", "tasks_2020_discard_description_edit"], [2020]),
            ("takeover", ["--scenario", "tasks_2021_finish_list_move"], [2021]),
            ("takeover", ["--scenario", "gallery_2022_undo_first_favorite"], [2022]),
            ("takeover", ["--scenario", "gallery_2023_finish_rename"], [2023]),
            ("takeover", ["--scenario", "vlc_2024_remove_first_track"], [2024]),
            ("takeover", ["--scenario", "vlc_2025_finish_playback_settings"], [2025]),
            ("takeover", ["--scenario", "wikipedia_2026_inspect_related_article"], [2026]),
            ("takeover", ["--scenario", "wikipedia_2027_copy_before_move"], [2027]),
            ("takeover", ["--scenario", "amazon_2054_inspect_alternate_product"], [2054]),
            ("takeover", ["--scenario", "amazon_2055_revert_sort"], [2055]),
            ("takeover", ["--scenario", "youtube_2056_finish_target_video"], [2056]),
            ("takeover", ["--scenario", "youtube_2057_restore_normal_speed"], [2057]),
            ("takeover", ["--scenario", "amazon_2058_compare_five_star"], [2058]),
            ("takeover", ["--scenario", "amazon_2059_compare_black"], [2059]),
            ("takeover", ["--scenario", "youtube_2060_browse_channels"], [2060]),
            ("takeover", ["--scenario", "youtube_2061_finish_autoplay_off"], [2061]),
        ):
            with self.subTest(mode=mode):
                completed = self.cli("--mode", mode, "--validate-only", *extra)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                summary = json.loads(completed.stdout)
                self.assertEqual(summary["mode"], mode)
                self.assertCountEqual(summary["task_ids"], expected_ids)
                self.assertEqual(summary["configuration"], "valid")
                self.assertFalse(summary["device_checked"])
                self.assertEqual(summary["budgets"]["task"], 30)
                self.assertEqual(summary["budget_policy"], "shared_total_v1")
                self.assertEqual(summary["agent"], "qwen")

    def test_deepseek_offline_validation_needs_no_credentials_or_sdk(self):
        for mode, extra in (("no_takeover", []),
                            ("takeover", ["--scenario", "maps_157_inspect_place"])):
            with self.subTest(mode=mode):
                completed = self.cli("--mode", mode, "--agent", "deepseek", "--validate-only", *extra)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                summary = json.loads(completed.stdout)
                self.assertEqual(summary["agent"], "deepseek")
                self.assertEqual(summary["budgets"]["task"], 30)

    def test_same_session_entry_flag_rejects_agent_runs_and_other_apps_offline(self):
        for flags, expected in (
            (["--mode", "no_takeover"], "requires --replay-takeover"),
            (["--mode", "takeover", "--scenario", "amazon_2054_inspect_alternate_product"],
             "requires --replay-takeover"),
            (["--mode", "takeover", "--scenario", "youtube_2056_finish_target_video", "--replay-takeover"],
             "only supported for declared Amazon replay tasks"),
        ):
            with self.subTest(flags=flags):
                completed = self.cli(*flags, "--prepare-replay-entry")
                self.assertEqual(completed.returncode, 2)
                self.assertIn(expected, completed.stderr)

    def test_clock_can_be_selected_explicitly_in_both_modes(self):
        for mode, extra in (
            ("no_takeover", []),
            ("takeover", ["--scenario", "clock_2001_label_alarm"]),
        ):
            with self.subTest(mode=mode):
                completed = self.cli(
                    "--mode", mode, "--start-id", "2001", "--end-id", "2001",
                    "--validate-only", *extra,
                )
                self.assertEqual(completed.returncode, 0, completed.stderr)
                summary = json.loads(completed.stdout)
                self.assertEqual(summary["task_ids"], [2001])
                self.assertEqual(summary["scenario"], extra[-1] if extra else None)
                self.assertFalse(summary["device_checked"])

    def test_ui_voyager_validates_both_modes_without_model_download_or_server(self):
        for mode, extra in (("no_takeover", []),
                            ("takeover", ["--scenario", "clock_2001_label_alarm"])):
            with self.subTest(mode=mode):
                completed = self.cli("--mode", mode, "--agent", "ui_voyager",
                                     "--start-id", "2001", "--end-id", "2001",
                                     "--validate-only", *extra)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                summary = json.loads(completed.stdout)
                self.assertEqual(summary["agent"], "ui_voyager")
                self.assertEqual(summary["task_ids"], [2001])
                self.assertEqual(summary["budgets"]["task"], 30)

    def test_takeover_rejects_another_tasks_scenario_or_multi_task_range(self):
        for scenario, first, last in (
            ("maps_157_inspect_place", 2001, 2001),
            ("clock_2001_label_alarm", 157, 157),
            ("maps_157_inspect_place", 157, 2001),
            ("clock_2001_label_alarm", 157, 2001),
            ("contacts_2002_fill_phone", 2001, 2001),
            ("clock_2001_label_alarm", 2002, 2002),
            ("contacts_2002_fill_phone", 157, 2002),
            ("calendar_2003_add_description", 2002, 2002),
            ("contacts_2002_fill_phone", 2003, 2003),
            ("calendar_2003_add_description", 157, 2003),
        ):
            with self.subTest(scenario=scenario, first=first, last=last):
                completed = self.cli(
                    "--mode", "takeover", "--scenario", scenario,
                    "--start-id", first, "--end-id", last, "--validate-only",
                )
                self.assertEqual(completed.returncode, 2)
                self.assertIn("only the scenario's task", completed.stderr)

    def test_calendar_can_be_selected_explicitly_in_both_modes(self):
        for mode, extra in (("no_takeover", []), ("takeover", ["--scenario", "calendar_2003_add_description"])):
            with self.subTest(mode=mode):
                completed = self.cli("--mode", mode, "--start-id", "2003", "--end-id", "2003",
                                     "--validate-only", *extra)
                self.assertEqual(completed.returncode, 0, completed.stderr)
                summary = json.loads(completed.stdout)
                self.assertEqual(summary["task_ids"], [2003])
                self.assertFalse(summary["device_checked"])

    def test_external_no_takeover_registry_does_not_require_takeover_files(self):
        registry = self.directory / "external_suite"
        registry.mkdir()
        shutil.copyfile(ROOT / "resumebench/configs/tasks.json", registry / "tasks.json")
        shutil.copyfile(ROOT / "resumebench/configs/checks.yaml", registry / "checks.yaml")
        for name in ("instances.json", "suite_bindings.json"):
            source = ROOT / "resumebench/configs" / name
            if source.is_file():
                shutil.copyfile(source, registry / name)
        self.assertFalse((registry / "scenarios.yaml").exists())
        self.assertFalse((registry / "flows.yaml").exists())
        completed = self.cli(
            "--mode", "no_takeover", "--tasks-config", registry / "tasks.json", "--validate-only",
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertIsNone(json.loads(completed.stdout)["scenario"])

    def test_unknown_or_missing_scenario_is_rejected_offline(self):
        for extra in ([], ["--scenario", "does_not_exist"]):
            with self.subTest(extra=extra):
                completed = self.cli("--mode", "takeover", "--validate-only", *extra)
                self.assertEqual(completed.returncode, 2)
                self.assertIn("scenario", completed.stderr)

    def test_resume_options_require_explicit_mode(self):
        for extra in (
            ["--validate-only"], ["--check-device"], ["--scenario", "maps_157_inspect_place"],
            ["--max-decisions", "3"], ["--adb", "/not/an/adb"],
            ["--agent", "deepseek"],
        ):
            with self.subTest(extra=extra):
                completed = self.cli(*extra)
                self.assertEqual(completed.returncode, 2)
                self.assertIn("required: --mode", completed.stderr)

    def test_removed_legacy_flags_are_rejected(self):
        for extra in (["--interference"], ["--max-interferences", "1"], ["--step", "15"]):
            with self.subTest(extra=extra):
                completed = self.cli("--mode", "no_takeover", "--validate-only", *extra)
                self.assertEqual(completed.returncode, 2)
                self.assertIn("unrecognized arguments", completed.stderr)

    def test_modes_reject_each_others_decision_budget_options(self):
        for args in (
            ["--mode", "no_takeover", "--prefix-max-decisions", "2"],
            ["--mode", "no_takeover", "--resume-max-decisions", "2"],
            ["--mode", "no_takeover", "--scenario", "maps_157_inspect_place"],
        ):
            with self.subTest(args=args):
                completed = self.cli(*args, "--validate-only")
                self.assertEqual(completed.returncode, 2)

    def test_invalid_budgets_and_calibrated_dimensions_are_rejected(self):
        for args, fragment in (
            (["--mode", "no_takeover", "--max-decisions", "0"], "positive"),
            (["--mode", "no_takeover", "--max-decisions", "-1"], "positive"),
            (["--mode", "takeover", "--scenario", "maps_157_inspect_place", "--max-decisions", "0"], "positive"),
            (["--mode", "takeover", "--scenario", "maps_157_inspect_place", "--prefix-max-decisions", "0"], "positive"),
            (["--mode", "no_takeover", "--max-decisions", "20.5"], "invalid int"),
            (["--mode", "takeover", "--scenario", "maps_157_inspect_place", "--resume-max-decisions", "-1"], "positive"),
            (["--mode", "no_takeover", "--width", "1440"], "--width conflicts"),
            (["--mode", "no_takeover", "--height", "2560"], "--height conflicts"),
        ):
            with self.subTest(args=args):
                completed = self.cli(*args, "--validate-only")
                self.assertEqual(completed.returncode, 2)
                self.assertIn(fragment, completed.stderr)

    def test_takeover_accepts_a_lower_shared_total_without_allocating_extra_steps(self):
        completed = self.cli("--mode", "takeover", "--scenario", "maps_157_inspect_place",
                             "--max-decisions", "7", "--validate-only")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        summary = json.loads(completed.stdout)
        self.assertEqual(summary["budgets"], {"task": 7, "prefix": None, "resume": None})

    def test_takeover_accepts_an_extended_shared_total(self):
        completed = self.cli("--mode", "takeover", "--tasks-config", self.budget_suite(), "--scenario", "synthetic",
                             "--max-decisions", "30", "--validate-only")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        summary = json.loads(completed.stdout)
        self.assertEqual(summary["budgets"], {"task": 30, "prefix": None, "resume": None})

    def budget_suite(self):
        from tests.integration.test_resumebench_private_apps_integration import task
        rules = {name: {"package": "org.tasks", "activity": "org.tasks/.Main",
                       "conditions": [{"name": "page", "equals": {"text": name}}]}
                 for name in ("home", "goal", "entry", "handoff")}
        documents = {
            "checks.json": {"version": 7, "checks": rules},
            "tasks.json": {"version": 1, "checks_file": "checks.json", "tasks": [task("android_tasks")]},
            "locators.json": {"version": 1, "locators": {"button": {"by": "id", "value": "synthetic"}}},
            "flows.json": {"version": 2, "locators_file": "locators.json", "flows": {"synthetic": {
                "timeout_seconds": 2, "before_check": "entry", "after_check": "handoff",
                "initial_state": "start", "max_transitions": 2,
                "states": {"start": {"check": "entry", "action": {"op": "back"}, "next": "end"},
                           "end": {"check": "handoff", "terminal": True}}}}},
            "scenarios.yaml": {"version": 2, "flows_file": "flows.json",
                "entries": {"synthetic": {"task_id": 2016, "check": "entry"}},
                "scenarios": [{"id": "synthetic", "entry_id": "synthetic", "flow_id": "synthetic",
                               "prefix_max_decisions": 250, "resume_max_decisions": 250,
                               "resume_checks": ["goal"]}]},
        }
        # A small real suite keeps this budget regression independent of the
        # full catalog's YAML loading time and the subprocess's 20s deadline.
        for name, document in documents.items():
            (self.directory / name).write_text(json.dumps(document))
        return self.directory / "tasks.json"

    def test_both_modes_accept_totals_above_old_ceilings(self):
        config = self.budget_suite()
        for mode in ("no_takeover", "takeover"):
            extra = ["--scenario", "synthetic", "--prefix-max-decisions", "201",
                     "--resume-max-decisions", "201"] if mode == "takeover" else []
            completed = self.cli("--mode", mode, "--tasks-config", config,
                                 "--max-decisions", "250", "--validate-only", *extra)
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(completed.stdout)["budgets"],
                             {"task": 250, "prefix": None, "resume": None})
            completed = self.cli("--mode", mode, "--tasks-config", config,
                                 "--max-decisions", "0", "--validate-only", *extra)
            self.assertEqual(completed.returncode, 2, completed.stderr)
            self.assertIn("positive integer", completed.stderr)

    def test_offline_and_live_validation_flags_cannot_be_combined(self):
        completed = self.cli("--mode", "no_takeover", "--validate-only", "--check-device")
        self.assertEqual(completed.returncode, 2)
        self.assertIn("either", completed.stderr)

    def test_help_lists_resume_options_without_loading_agents(self):
        completed = self.cli("--help")
        self.assertEqual(completed.returncode, 0, completed.stderr)
        for option in ("--mode", "--validate-only", "--check-device", "--scenario", "--max-decisions"):
            self.assertIn(option, completed.stdout)
        for option in ("--step", "--interference", "--max-interferences"):
            self.assertNotIn(option, completed.stdout)

    def test_no_arguments_rejects_missing_mode_without_runtime_access(self):
        completed = self.cli()
        self.assertEqual(completed.returncode, 2)
        self.assertIn("required: --mode", completed.stderr)


if __name__ == "__main__":
    unittest.main()
