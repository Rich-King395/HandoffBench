"""Private Calendar date evidence survives capture, replay and strict guards."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import yaml

from resumebench.batch.lifecycle_legacy import _last_state
from resumebench.core.runner import RunRecorder
from resumebench.evaluation.apps.calendar_capture import capture_calendar_state
from resumebench.evaluation.checks import Checker, CheckConfigError
from scripts.calendar.prepare_calendar_2006 import inspect_saved_detail
from tests.apps.calendar.test_resumebench_calendar_reschedule_preparation import inventory, observation
from tests.apps.calendar.test_resumebench_calendar_delete_fragment import recorded
from tests.paths import PROJECT_ROOT

PACKAGE = "com.google.android.calendar"
EPOCH = 1789876800  # 2026-09-20 12:00 Asia/Shanghai, not host time.


def tomorrow_state(state):
    state = deepcopy(state)
    root = ET.fromstring(state["xml"])
    node, = [n for n in root.iter() if n.get("resource-id") == PACKAGE + ":id/time"]
    prefix = "Monday, September 21, "
    assert node.get("content-desc").startswith(prefix)
    node.set("content-desc", "Tomorrow, " + node.get("content-desc")[len(prefix):])
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


class CaptureDevice:
    DEFAULT_OPERATION_SECONDS = 90
    serial = "recorded-test-device"

    def __init__(self, state):
        self.state, self.trace = deepcopy(state), []

    def _shell(self, *args, deadline):
        self.trace.append(("shell", args, deadline))
        return b"Asia/Shanghai\n" if args[0] == "getprop" else str(EPOCH).encode()

    def capture(self, directory, *, deadline=None):
        self.trace.append(("capture", deadline))
        path = Path(directory)
        path.mkdir(parents=True, exist_ok=False)
        state = {**self.state, "directory": str(path), "serial": self.serial}
        (path / "state.json").write_text(json.dumps(state))
        (path / "ui.xml").write_text(state["xml"])
        return state


class CalendarRelativeCaptureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.config = yaml.safe_load((PROJECT_ROOT / "resumebench/configs/checks.yaml").read_text())
        cls.checker = Checker(cls.config)

    def test_private_clock_brackets_capture_and_survives_saved_state_loader(self):
        device = CaptureDevice(tomorrow_state(observation("saved_detail")))
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp) / "captures" / "detail"
            state = capture_calendar_state(device, directory, deadline=999999999)
            restored, _ = _last_state(Path(tmp) / "result.json", {"captures": [str(directory)]})
            self.assertEqual(restored, state)
            self.assertEqual(state["xml"], device.state["xml"])
            self.assertEqual(state["calendar_device_time"], json.loads((directory / "calendar-device-time.json").read_text()))
            self.assertEqual(self.checker.check("calendar_2006_rollback_handoff", restored)["status"], "true")
            self.assertEqual(inspect_saved_detail(restored, inventory()["events"][0])["time_state"], "original")
        self.assertEqual([item[0] for item in device.trace], ["shell", "shell", "capture", "shell", "shell"])
        self.assertTrue(all(item[-1] == 999999999 for item in device.trace))

    def test_all_four_detail_guards_accept_only_date_bound_relative_label(self):
        cases = [("calendar_2006_rollback_handoff", observation("saved_detail")),
                 ("calendar_2010_entry", recorded("entry")),
                 ("calendar_2010_B_detail", recorded("B_detail")),
                 ("calendar_2010_handoff", recorded("handoff"))]
        for check, original in cases:
            with self.subTest(check=check), tempfile.TemporaryDirectory() as tmp:
                state = capture_calendar_state(CaptureDevice(tomorrow_state(original)), Path(tmp) / "capture")
                self.assertEqual(self.checker.check(check, state)["status"], "true")
                wrong_day = deepcopy(state)
                for key in ("before", "after"):
                    wrong_day["calendar_device_time"][key]["epoch_seconds"] += 86400
                self.assertEqual(self.checker.check(check, wrong_day)["status"], "false")
                missing = deepcopy(state)
                del missing["calendar_device_time"]
                self.assertEqual(self.checker.check(check, missing)["status"], "error")

    def test_wrong_title_keeps_structural_guard_and_other_activity_short_circuits(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = capture_calendar_state(CaptureDevice(tomorrow_state(observation("saved_detail"))), Path(tmp) / "capture")
        changed = deepcopy(state)
        changed["xml"] = changed["xml"].replace("ResumeBench planning meeting", "Unowned event")
        changed["calendar_device_time"]["xml_sha256"] = hashlib.sha256(changed["xml"].encode()).hexdigest()
        self.assertEqual(self.checker.check("calendar_2006_rollback_handoff", changed)["status"], "false")
        changed["activity"] = ["com.android.contacts/.Main"]
        del changed["calendar_device_time"]
        self.assertEqual(self.checker.check("calendar_2006_rollback_handoff", changed)["status"], "false")

    def test_public_agent_observation_never_reads_or_receives_clock_evidence(self):
        for app, actor in ((PACKAGE, "agent"), ("com.android.contacts", "evaluator")):
            with self.subTest(app=app, actor=actor), tempfile.TemporaryDirectory() as tmp:
                recorder = RunRecorder(Path(tmp) / "run", task_app=app)
                device = CaptureDevice(tomorrow_state(observation("saved_detail")))
                state = recorder.capture(device, actor=actor, phase="test")
                self.assertNotIn("calendar_device_time", state)
                self.assertEqual([item[0] for item in device.trace], ["capture"])

    def test_private_calendar_recorder_persists_clock_for_audit(self):
        with tempfile.TemporaryDirectory() as tmp:
            recorder = RunRecorder(Path(tmp) / "run", task_app=PACKAGE)
            state = recorder.capture(CaptureDevice(tomorrow_state(observation("saved_detail"))), actor="evaluator", phase="takeover")
            stored = json.loads((Path(state["directory"]) / "state.json").read_text())
            self.assertEqual(state, stored)
            self.assertEqual(self.checker.check("calendar_2006_rollback_handoff", stored)["status"], "true")

    def test_version_and_package_gate_new_optional_ui_rule(self):
        rule = self.config["checks"]["calendar_2010_entry"]
        for version in range(1, 9):
            with self.subTest(version=version), self.assertRaises(CheckConfigError):
                Checker({"version": version, "checks": {"saved": rule}})
        wrong = deepcopy(rule)
        wrong.update(package="com.android.contacts", activity="com.android.contacts/.Main")
        with self.assertRaises(CheckConfigError):
            Checker({"version": 9, "checks": {"saved": wrong}})

    def test_new_private_modules_are_part_of_frozen_plan_sources(self):
        from resumebench.batch.planning import python_sources
        paths = set(python_sources())
        for name in ("calendar_capture.py", "calendar_ui_time.py"):
            self.assertIn(PROJECT_ROOT / "resumebench/evaluation/apps" / name, paths)


if __name__ == "__main__":
    unittest.main()
