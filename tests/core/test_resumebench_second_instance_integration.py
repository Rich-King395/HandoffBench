"""Second instance batch: shared routing, evidence isolation and snapshot scope."""
from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from zoneinfo import ZoneInfo

from resumebench.batch import lifecycle_apps, lifecycle_legacy
from resumebench.core.config import ConfigError, _private_app_evidence_binding, _tasks
from resumebench.core.instances import get_instance, instance_metadata
from resumebench.core.runner import RunRecorder
from resumebench.environments import baseline
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.calendar_instance_date import (
    DECLARATION, resolve_instance_calendar_rule,
)
from tests.cli.environment_fixtures import baseline_file
from tests.core.test_resumebench_media_sources import documents


class SecondMediaBindingTests(unittest.TestCase):
    def test_declared_playback_and_reading_instances_keep_real_rule_identities(self):
        for app, task_ids in (("vlc", (2050, 2051)), ("wikipedia", (2052, 2053))):
            for tid in task_ids:
                config, task, _ = documents(app, tid)
                checker = Checker(config)
                self.assertIn(tid, _tasks({"tasks": [task]}, checker))
                _private_app_evidence_binding(task, checker, ["recovery"], resume=True)
                wrong = deepcopy(config)
                wrong["checks"]["goal"]["task_id"] = get_instance(tid)["source_task_id"]
                with self.assertRaises(ConfigError):
                    _tasks({"tasks": [task]}, Checker(wrong))

    def test_old_sources_remain_supported_and_cross_app_aliases_rejected(self):
        for app, tid in (("vlc", 2025), ("wikipedia", 2026)):
            config, task, _ = documents(app, tid)
            self.assertIn(tid, _tasks({"tasks": [task]}, Checker(config)))
        for app, wrong_tid in (("vlc", 2052), ("wikipedia", 2050)):
            config, task, _ = documents(app, wrong_tid)
            with self.assertRaises(ValueError):
                _tasks({"tasks": [task]}, Checker(config))

    def test_new_reference_helpers_receive_actual_task_and_explicit_initialization(self):
        for tid, app in ((2050, "vlc"), (2051, "vlc"), (2052, "wikipedia"), (2053, "wikipedia")):
            record = get_instance(tid)
            argv, state = lifecycle_apps.helper_command(
                tid, state="entry", scenario_id=record["scenario_id"], manifest=None, initialize=True,
                device="emulator-5556", adb="adb", appium_url="http://127.0.0.1:4725",
                tasks_config="candidate/tasks.json", output="work/prepare", python="python")
            self.assertEqual(Path(argv[1]).parts[-2:], (app, "prepare.py"))
            self.assertEqual(argv[argv.index("--task-id") + 1], str(tid))
            self.assertEqual(state, "entry")
            self.assertNotIn("--reset-owned-files", argv)
            if app == "wikipedia":
                self.assertIn("--seed-owned-list", argv)
            else:
                self.assertIn("--tasks-config", argv)

    def test_source_and_instance_share_template_but_not_parameter_digest(self):
        for tid in (2048, 2049, 2050, 2051, 2052, 2053):
            record = get_instance(tid)
            instance = instance_metadata(tid)
            source = instance_metadata(record["source_task_id"])
            self.assertEqual(instance["template_id"], source["template_id"])
            self.assertEqual(instance["source_task_id"], source["source_task_id"])
            self.assertEqual(len(instance["parameters_sha256"]), 64)
            self.assertIsNone(source["parameters_sha256"])


class SecondCalendarLifecycleTests(unittest.TestCase):
    def test_dynamic_calendar_preparer_gets_instance_identity_and_seed_flags(self):
        for tid in (2048, 2049):
            args = SimpleNamespace(task_id=tid, phase="prepare", state="baseline", scenario=None,
                                   device="emulator-5556", adb="adb", appium_url="appium",
                                   tasks_config="candidate/tasks.json")
            argv = lifecycle_legacy.helper_arguments(args, None, "out")
            self.assertEqual(lifecycle_legacy.helper_path(tid).name, "prepare_calendar_instance.py")
            self.assertEqual(argv[argv.index("--task-id") + 1], str(tid))
            self.assertIn("--seed-test-events", argv)
            self.assertIn("--seed-local-calendar", argv)
            self.assertEqual(lifecycle_legacy.helper_state(tid, "cleanup", "baseline", None), "cleanup")


class ClockBoundCalendarDevice:
    """Supplies real capture shape, but no subprocess/network capability."""
    serial, DEFAULT_OPERATION_SECONDS = "frozen-calendar-device", 30

    def __init__(self):
        self.local_date = "2026-09-20"
        self.shell_calls = []

    def _shell(self, *args, **unused):
        self.shell_calls.append(args)
        if args == ("getprop", "persist.sys.timezone"):
            return b"Asia/Shanghai\n"
        if args == ("date", "+%s"):
            epoch = int(datetime.fromisoformat(self.local_date + "T12:00:00").replace(tzinfo=ZoneInfo("Asia/Shanghai")).timestamp())
            return str(epoch).encode() + b"\n"
        raise AssertionError(args)

    def capture(self, directory, *, deadline=None):
        directory = Path(directory)
        directory.mkdir(parents=True)
        state = {"serial": self.serial, "directory": str(directory),
                 "xml": f'<hierarchy><node text="public calendar {self.local_date}" /></hierarchy>',
                 "activity": ["com.google.android.calendar/.Main"],
                 "screenshot": str(directory / "screen.png"), "width": 1080, "height": 2400}
        (directory / "state.json").write_text(json.dumps(state))
        (directory / "screen.png").write_bytes(b"public test screenshot")
        return state


class CalendarFrozenCaptureTests(unittest.TestCase):
    def test_initial_date_stays_frozen_and_private_across_later_captures(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder = RunRecorder(Path(directory) / "run", task_app="com.google.android.calendar")
            device = ClockBoundCalendarDevice()
            initial = recorder.capture(device, actor="evaluator", phase="preflight")
            self.assertEqual(initial["calendar_fixture_date"]["date"], "2026-09-20")
            device.local_date = "2026-09-21"
            later = recorder.capture(device, actor="takeover", phase="takeover")
            self.assertEqual(later["calendar_fixture_date"], initial["calendar_fixture_date"])
            self.assertNotEqual(later["calendar_device_time"], initial["calendar_device_time"])
            calls = len(device.shell_calls)
            public = recorder.capture(device, actor="agent", phase="resume")
            self.assertEqual(len(device.shell_calls), calls)
            self.assertNotIn("calendar_device_time", public)
            self.assertNotIn("calendar_fixture_date", public)
            self.assertFalse(list((recorder.directory / "observations").rglob("calendar-device-time.json")))
            recorded = json.loads((Path(later["directory"]) / "state.json").read_text())
            self.assertEqual(recorded["calendar_fixture_date"], initial["calendar_fixture_date"])

    def test_goal_date_comes_from_frozen_clock_not_current_clock_or_event_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder = RunRecorder(Path(directory) / "run", task_app="com.google.android.calendar")
            device = ClockBoundCalendarDevice()
            state = recorder.capture(device, actor="evaluator", phase="preflight")
            reference = int(datetime.fromisoformat("2026-09-21T10:00:00").replace(tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()) * 1000
            rule = {"package": "com.google.android.calendar", "source": "android_calendar",
                    "calendar_device_date": deepcopy(DECLARATION),
                    "events": {"A": {"start_ms": reference, "end_ms": reference + 1800000}}}
            expected = reference - 86400000
            state["calendar_provider"] = {"events": [{"dtstart": reference + 172800000}]}
            resolved = resolve_instance_calendar_rule(rule, state)
            self.assertEqual(resolved["events"]["A"]["start_ms"], expected)
            self.assertEqual(rule["events"]["A"]["start_ms"], reference)
            del state["calendar_fixture_date"]
            with self.assertRaisesRegex(ValueError, "frozen"):
                resolve_instance_calendar_rule(rule, state)

    def test_fixture_date_rejects_cross_device_and_inconsistent_clock(self):
        with tempfile.TemporaryDirectory() as directory:
            recorder = RunRecorder(Path(directory) / "run", task_app="com.google.android.calendar")
            state = recorder.capture(ClockBoundCalendarDevice(), actor="evaluator", phase="preflight")
            rule = {"package": "com.google.android.calendar", "calendar_device_date": deepcopy(DECLARATION)}
            for mutate in (lambda s: s.update(serial="other"),
                           lambda s: s["calendar_fixture_date"].update(date="2026-09-21"),
                           lambda s: s["calendar_fixture_date"]["clock"]["after"].update(epoch_seconds=0)):
                changed = deepcopy(state)
                mutate(changed)
                with self.assertRaises(ValueError):
                    resolve_instance_calendar_rule(rule, changed)


class SecondBaselineScopeTests(unittest.TestCase):
    def test_v4_extends_v3_scope_without_changing_old_baselines_or_business_state(self):
        old = baseline.profile_contract("catalog_v3")
        new = baseline.profile_contract("catalog_v4")
        self.assertEqual(set(new["allowed_task_ids"]) - set(old["allowed_task_ids"]), set(range(2046, 2054)))
        for key in ("environment", "app_versions", "verification"):
            self.assertEqual(old[key], new[key])
        self.assertEqual(len(old["allowed_task_ids"]), 46)
        self.assertEqual(len(new["allowed_task_ids"]), 54)
        new["verification"]["calendar"]["events"] = "modified"
        self.assertEqual(baseline.profile_contract("catalog_v3"), old)
        self.assertNotEqual(baseline.profile_contract("catalog_v4"), new)

    def test_v3_manifest_cannot_admit_v4_task_even_with_valid_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            path = baseline_file(Path(directory), profile="catalog_v3")
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(path, task_ids=[2050])
            value = json.loads(path.read_text())
            value["allowed_task_ids"] = list(baseline.CATALOG_V4_TASK_IDS)
            value["manifest_sha256"] = baseline.manifest_digest(value)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value)
            path = baseline_file(Path(directory), profile="catalog_v4")
            self.assertEqual(baseline.load_baseline(path, task_ids=list(range(2046, 2054)))["profile"], "catalog_v4")


if __name__ == "__main__":
    unittest.main()
