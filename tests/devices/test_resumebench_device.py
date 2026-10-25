"""Unit tests use mocked processes only; no Android or paid model calls."""
import importlib.util
from io import BytesIO
import json
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from resumebench.agents.qwen import QwenAgent
from resumebench.devices.android import AndroidDevice, DeviceError, validate_action


def success(stdout=b""):
    return subprocess.CompletedProcess([], 0, stdout=stdout, stderr=b"")


class ActionTests(unittest.TestCase):
    def test_api31_keys_are_idempotent_and_execute_one_key_event(self):
        from resumebench.devices.keycodes import normalize_key, KEYEVENTS
        self.assertEqual(len(KEYEVENTS), 289)
        for code in range(289):
            key = normalize_key(str(code))
            self.assertEqual(normalize_key(key), key)
            self.assertEqual(validate_action({"action": "keyevent", "key": key}, 10, 20)["key"], key)
        for key in ("clear", "KEYCODE_DEL", "KEYCODE_0", "ENTER", "APP_SWITCH"):
            with self.subTest(key=key), patch("resumebench.devices.android.subprocess.run", return_value=success()) as run:
                AndroidDevice("emulator-test").execute({"action": "keyevent", "key": key})
                run.assert_called_once()
                self.assertEqual(shlex.split(run.call_args.args[0][-1]),
                                 ["input", "keyevent", KEYEVENTS[normalize_key(key)]])
        for key in ("clear;id", "KEYCODE_BOGUS", "--longpress", "67 67", "289", "-1", "", None):
            with self.subTest(key=key), patch("resumebench.devices.android.subprocess.run") as run:
                with self.assertRaises(ValueError):
                    AndroidDevice("emulator-test").execute({"action": "keyevent", "key": key})
                run.assert_not_called()

    def test_normalization_and_metadata(self):
        self.assertEqual(validate_action({"action": "CLICK", "coords": [1, 2], "target": "photo"}, 10, 20),
                         {"action": "tap", "coords": [1, 2], "wait_seconds": 0, "target": "photo"})
        self.assertEqual(validate_action({"action": "input", "input_text": "hello world"}, 10, 20)["action"], "text")
        self.assertEqual(validate_action({"action": "DONE", "coords": []}, 10, 20, allow_done=True)["action"], "done")
        with self.assertRaises(ValueError):
            validate_action({"action": "done"}, 10, 20)

    def test_invalid_actions_have_no_device_effects(self):
        device = AndroidDevice("emulator-test", width=10, height=20)
        actions = [None, {}, {"action": "tap", "coords": [10, 0]},
                   {"action": "tap", "coords": [-1, 0]}, {"action": "tap", "coords": [0, True]},
                   {"action": "tap", "coords": [0.5, 0]}, {"action": "tap", "coords": [0, float("nan")]},
                   {"action": "back", "coords": [1, 2]}, {"action": "wait", "seconds": 0},
                   {"action": "wait", "seconds": float("inf")}, {"action": "wait", "seconds": True},
                   {"action": "swipe", "coords": [0, 1, 2, 3], "duration_ms": -1},
                   {"action": "swipe", "coords": [0, 1, 2, 3], "duration_ms": 3.5},
                   {"action": "text", "input_text": "天气"}, {"action": "text", "input_text": "line\nbreak"},
                   {"action": "text", "input_text": "literal%svalue"}, {"action": "tap", "coords": [0, 0], "command": "rm"},
                   {"action": "launch_app", "package": "pkg;echo hi"}]
        with patch("resumebench.devices.android.subprocess.run") as run:
            for action in actions:
                with self.subTest(action=action), self.assertRaises(ValueError):
                    device.execute(action)
            run.assert_not_called()

    def test_remote_shell_quoting_spaces_and_metacharacters(self):
        text = "Golden Gate; $(touch /tmp/nope) `id` ' \" & | > $HOME"
        with patch("resumebench.devices.android.subprocess.run", return_value=success()) as run, patch("resumebench.devices.android.time.sleep") as sleep:
            result = AndroidDevice("emulator-test").execute({"action": "text", "coords": [20, 30], "input_text": text})
        self.assertTrue(result["success"])
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.args[0][:4], ["adb", "-s", "emulator-test", "shell"])
        self.assertEqual(shlex.split(run.call_args.args[0][4]), ["input", "text", text.replace(" ", "%s")])
        self.assertNotIn("shell", run.call_args.kwargs)
        sleep.assert_called_once_with(0.5)

    def test_empty_stdout_is_success_and_errors_are_device_failures(self):
        device = AndroidDevice("emulator-test")
        with patch("resumebench.devices.android.subprocess.run", return_value=success()):
            self.assertTrue(device.execute({"action": "back"})["success"])
        with patch("resumebench.devices.android.subprocess.run", return_value=subprocess.CompletedProcess([], 1, b"", b"offline")):
            with self.assertRaisesRegex(DeviceError, "offline"):
                device.execute({"action": "back"})
        with patch("resumebench.devices.android.subprocess.run", side_effect=FileNotFoundError("adb")):
            with self.assertRaisesRegex(DeviceError, "Cannot execute"):
                device.execute({"action": "back"})
        with patch("resumebench.devices.android.subprocess.run", return_value=subprocess.CompletedProcess([], 0, b"", b"java.lang.SecurityException: input denied")):
            with self.assertRaisesRegex(DeviceError, "Android shell reported"):
                device.execute({"action": "back"})

    def test_launch_requires_resolved_component_and_success_status(self):
        device = AndroidDevice("emulator-test")
        with patch("resumebench.devices.android.subprocess.run", side_effect=[success(b"com.example.app/.Main\n"), success(b"Starting: Intent\nStatus: ok\nComplete\n")]) as run:
            self.assertTrue(device.execute({"action": "launch_app", "package": "com.example.app"})["success"])
            self.assertEqual(shlex.split(run.call_args.args[0][-1]), ["am", "start", "-W", "-n", "com.example.app/.Main"])
        with patch("resumebench.devices.android.subprocess.run", return_value=success(b"No activity found\n")) as run:
            with self.assertRaises(DeviceError):
                device.execute({"action": "launch_app", "package": "com.example.app"})
            self.assertEqual(run.call_count, 1)
        with patch("resumebench.devices.android.subprocess.run", side_effect=[success(b"com.example.app/.Main\n"), success(b"Error type 3\n")]):
            with self.assertRaises(DeviceError):
                device.execute({"action": "launch_app", "package": "com.example.app"})


class DeadlineTests(unittest.TestCase):
    def test_deadline_and_waits_never_exceed_remaining_budget(self):
        device = AndroidDevice("emulator-test")
        with patch("resumebench.devices.android.time.monotonic", return_value=100), patch("resumebench.devices.android.time.sleep") as sleep, patch("resumebench.devices.android.subprocess.run", return_value=success()) as run:
            with self.assertRaises(DeviceError):
                device.execute({"action": "back"}, deadline=99)
            with self.assertRaises(DeviceError):
                device.execute({"action": "wait", "seconds": 3}, deadline=102)
            with self.assertRaises(DeviceError):
                device.execute({"action": "tap", "coords": [0, 0], "wait_seconds": 3}, deadline=102)
            run.assert_not_called()
            sleep.assert_not_called()
            device.execute({"action": "wait", "seconds": 1, "wait_seconds": 0.5}, deadline=102)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [1, 0.5])
            device.execute({"action": "back"}, deadline=102)
            self.assertEqual(run.call_args.kwargs["timeout"], 2)

    def test_subprocess_timeout_is_not_invalid_model_action(self):
        with patch("resumebench.devices.android.subprocess.run", side_effect=subprocess.TimeoutExpired("adb", 1)):
            with self.assertRaisesRegex(DeviceError, "timed out"):
                AndroidDevice("emulator-test").execute({"action": "back"})

    def test_operation_checks_clock_after_command(self):
        clock = [100.0]

        def slow(*args, **kwargs):
            clock[0] = 103.0
            return success()

        with patch("resumebench.devices.android.time.monotonic", side_effect=lambda: clock[0]), patch("resumebench.devices.android.subprocess.run", side_effect=slow):
            with self.assertRaisesRegex(DeviceError, "deadline exceeded"):
                AndroidDevice("emulator-test").execute({"action": "back"}, deadline=102)

    def test_text_focus_wait_is_bounded_and_precedes_input(self):
        operations = []
        clock = [100.0]

        def command(argv, **kwargs):
            operations.append(shlex.split(argv[-1]))
            return success()

        def sleep(seconds):
            operations.append(["sleep", seconds])
            clock[0] += seconds

        device = AndroidDevice("emulator-test")
        with patch("resumebench.devices.android.time.monotonic", side_effect=lambda: clock[0]), patch("resumebench.devices.android.time.sleep", side_effect=sleep), patch("resumebench.devices.android.subprocess.run", side_effect=command):
            with self.assertRaises(DeviceError):
                device.execute({"action": "text", "coords": [1, 2], "input_text": "bridge"}, deadline=100.4)
            self.assertEqual(operations, [])
            device.execute({"action": "text", "coords": [1, 2], "input_text": "bridge"}, deadline=102)
            self.assertEqual(operations, [["input", "tap", "1", "2"], ["sleep", 0.5], ["input", "text", "bridge"]])
            operations.clear()
            device.execute({"action": "text", "input_text": "bridge"}, deadline=102)
            self.assertEqual(operations, [["input", "text", "bridge"]])


@unittest.skipUnless(importlib.util.find_spec("PIL"), "Pillow is required for screenshot validation")
class CaptureTests(unittest.TestCase):
    def setUp(self):
        from PIL import Image
        buffer = BytesIO()
        Image.new("RGB", (10, 20)).save(buffer, "PNG")
        self.png = buffer.getvalue()
        self.xml = b'<hierarchy rotation="0"><node text="Place" package="com.example.app" /></hierarchy>'
        self.activity = b"  mResumedActivity: ActivityRecord{abc u0 com.example.app/.Main t42}\n"
        self.commands = []

    def process(self, argv, **kwargs):
        self.commands.append(argv)
        args = argv[3:]
        if args == ["exec-out", "screencap", "-p"]:
            return success(self.png)
        if args[:2] == ["exec-out", "cat"]:
            return success(self.xml)
        if args[0] == "shell":
            remote_args = shlex.split(args[1])
            if remote_args[:2] == ["uiautomator", "dump"]:
                return success(("UI hierchary dumped to: " + remote_args[2]).encode())
            if remote_args == ["dumpsys", "activity", "activities"]:
                return success(self.activity)
            if remote_args[:2] == ["rm", "-f"]:
                return success()
        self.fail(f"Unexpected command: {argv}")

    def test_capture_evidence_and_unique_remote_cleanup(self):
        with tempfile.TemporaryDirectory() as root, patch("resumebench.devices.android.subprocess.run", side_effect=self.process):
            device = AndroidDevice("emulator-test", width=10, height=20)
            first = device.capture(Path(root) / "first")
            second = device.capture(Path(root) / "second")
            self.assertEqual(first["xml"], self.xml.decode())
            self.assertEqual(first["activity"], [self.activity.decode().strip()])
            self.assertEqual(Path(first["screenshot"]).read_bytes(), self.png)
            self.assertEqual(json.loads((Path(root) / "first" / "state.json").read_text())["width"], 10)
            self.assertEqual((Path(root) / "first" / "ui.xml").read_bytes(), self.xml)
            dump_paths = [shlex.split(c[-1])[-1] for c in self.commands if c[3] == "shell" and c[-1].startswith("uiautomator")]
            remove_paths = [shlex.split(c[-1])[-1] for c in self.commands if c[3] == "shell" and c[-1].startswith("rm ")]
            self.assertEqual(dump_paths, remove_paths)
            self.assertNotEqual(dump_paths[0], dump_paths[1])
            self.assertNotEqual(first["directory"], second["directory"])
            with self.assertRaisesRegex(DeviceError, "capture failed"):
                device.capture(Path(root) / "first")

    def test_invalid_xml_is_error_and_still_cleans_own_temp(self):
        self.xml = b"<hierarchy><broken>"
        with tempfile.TemporaryDirectory() as root, patch("resumebench.devices.android.subprocess.run", side_effect=self.process):
            with self.assertRaises(DeviceError):
                AndroidDevice("emulator-test", width=10, height=20).capture(Path(root) / "bad")
            self.assertTrue(self.commands[-1][-1].startswith("rm -f /sdcard/resumebench_"))
            self.assertFalse((Path(root) / "bad" / "state.json").exists())

    def test_missing_activity_and_wrong_screenshot_are_errors(self):
        with tempfile.TemporaryDirectory() as root, patch("resumebench.devices.android.subprocess.run", side_effect=self.process):
            self.activity = b"mResumedActivity: null\n"
            with self.assertRaisesRegex(DeviceError, "No resumed activity"):
                AndroidDevice("emulator-test", width=10, height=20).capture(Path(root) / "no_activity")
            with self.assertRaisesRegex(DeviceError, "Screenshot must"):
                AndroidDevice("emulator-test", width=20, height=10).capture(Path(root) / "wrong_size")

    def test_adb_capture_already_accepts_framework_resolver(self):
        self.activity = b"mResumedActivity: ActivityRecord{abc u0 android/com.android.internal.app.ResolverActivity t42}\n"
        self.xml = b'<hierarchy><node package="android" text="Edit with"/></hierarchy>'
        with tempfile.TemporaryDirectory() as root, patch("resumebench.devices.android.subprocess.run", side_effect=self.process):
            state = AndroidDevice("emulator-test", width=10, height=20).capture(Path(root) / "resolver")
        self.assertEqual(state["activity"], [self.activity.decode().strip()])
        self.assertEqual(state["xml"], self.xml.decode())

    def test_timeout_does_not_start_cleanup_after_deadline(self):
        clock = [100.0]
        events = []

        def timeout_dump(argv, **kwargs):
            if argv[-1].startswith("uiautomator"):
                clock[0] = 102.0
                raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
            return self.process(argv, **kwargs)

        with tempfile.TemporaryDirectory() as root, patch("resumebench.devices.android.time.monotonic", side_effect=lambda: clock[0]), patch("resumebench.devices.android.subprocess.run", side_effect=timeout_dump):
            with self.assertRaises(DeviceError):
                AndroidDevice("emulator-test", width=10, height=20, event_callback=events.append).capture(Path(root) / "expired", deadline=102)
        self.assertTrue(any(event["event"] == "capture_cleanup_skipped" for event in events))
        self.assertFalse(any(command[-1].startswith("rm ") for command in self.commands))


class EnvironmentTests(unittest.TestCase):
    def setUp(self):
        self.task = {"app": "com.example.app", "environment": {
            "android_api": 31, "app_version": "11.129.0103", "width": 1080, "height": 2400,
            "density": 420, "locale": "en-US", "orientation": "portrait",
            "location": {"latitude": 37.7749, "longitude": -122.4194, "tolerance_m": 100}}}
        self.responses = {
            "wm size": "Physical size: 1080x2400", "wm density": "Physical density: 420",
            "dumpsys input": "SurfaceOrientation: 0", "getprop ro.build.version.sdk": "31",
            "settings get system system_locales": "null", "getprop persist.sys.locale": "",
            "getprop ro.product.locale": "en-US",
            "dumpsys package com.example.app": "  versionName=11.129.0103\nDisabled System Packages:\n versionName=10.75.7",
            "dumpsys location": "last location=Location[gps 37.774900,-122.419398 hAcc=5]\nlast location=Location[fused 37.774900,-122.419398 hAcc=5]",
        }

    def process(self, argv, **kwargs):
        if argv[3:] == ["get-state"]:
            return success(b"device\n")
        self.assertEqual(argv[3], "shell")
        self.assertIn(argv[4], self.responses)
        return success(self.responses[argv[4]].encode())

    def test_environment_reads_active_version_and_checks_location_without_mutations(self):
        with patch("resumebench.devices.android.subprocess.run", side_effect=self.process) as run:
            result = AndroidDevice("emulator-test").preflight(self.task)
        self.assertEqual(result["app_version"], "11.129.0103")
        self.assertEqual(result["locale"], "en-US")
        self.assertLess(result["location"][0]["distance_m"], 1)
        self.assertNotIn("timezone", result)
        self.assertFalse(any(call.args[0][-1] == "getprop persist.sys.timezone" for call in run.call_args_list))

    def test_configured_timezone_is_read_and_recorded_in_preflight(self):
        self.task["environment"]["timezone"] = "Asia/Shanghai"
        self.responses["getprop persist.sys.timezone"] = "Asia/Shanghai\n"
        events = []
        with patch("resumebench.devices.android.subprocess.run", side_effect=self.process):
            result = AndroidDevice("emulator-test", event_callback=events.append).preflight(self.task)
        self.assertEqual(result["timezone"], "Asia/Shanghai")
        preflight = [event for event in events if event["event"] == "device_preflight"]
        self.assertEqual(preflight[0]["environment"]["timezone"], "Asia/Shanghai")

    def test_timezone_mismatch_and_missing_value_fail_without_alias_normalization(self):
        self.task["environment"]["timezone"] = "Asia/Shanghai"
        for actual in ("UTC", "Asia/Chongqing", "", "null", "asia/shanghai"):
            with self.subTest(actual=actual):
                self.responses["getprop persist.sys.timezone"] = actual
                events = []
                with patch("resumebench.devices.android.subprocess.run", side_effect=self.process):
                    with self.assertRaisesRegex(DeviceError, "Environment mismatch for timezone"):
                        AndroidDevice("emulator-test", event_callback=events.append).preflight(self.task)
                self.assertFalse(any(event["event"] == "device_preflight" for event in events))

    def test_timezone_query_obeys_existing_preflight_deadline(self):
        self.task["environment"]["timezone"] = "Asia/Shanghai"
        self.responses["getprop persist.sys.timezone"] = "Asia/Shanghai"
        clock, timeouts = [100.0], []

        def late_timezone(argv, **kwargs):
            response = self.process(argv, **kwargs)
            if argv[-1] == "getprop persist.sys.timezone":
                timeouts.append(kwargs["timeout"])
                clock[0] = 101.0
            return response

        with patch("resumebench.devices.android.time.monotonic", side_effect=lambda: clock[0]), \
                patch("resumebench.devices.android.subprocess.run", side_effect=late_timezone):
            with self.assertRaisesRegex(DeviceError, "deadline"):
                AndroidDevice("emulator-test").preflight(self.task, deadline=100.5)
        self.assertEqual(timeouts, [0.5])

    def test_environment_mismatch_and_missing_location_are_errors(self):
        for command, wrong_value in [("getprop ro.build.version.sdk", "32"),
                                     ("wm density", "Physical density: 420\nOverride density: 440"),
                                     ("dumpsys input", "SurfaceOrientation: 1"),
                                     ("settings get system system_locales", "zh-CN,en-US"),
                                     ("dumpsys location", "last location=null"),
                                     ("dumpsys location", "last location=Location[fused 0.0,0.0 hAcc=5]")]:
            before = self.responses[command]
            self.responses[command] = wrong_value
            with self.subTest(command=command), patch("resumebench.devices.android.subprocess.run", side_effect=self.process):
                with self.assertRaises(DeviceError):
                    AndroidDevice("emulator-test").preflight(self.task)
            self.responses[command] = before


class AgentAdapterTests(unittest.TestCase):
    def test_qwen_nonspatial_coordinates_are_ignored_with_raw_evidence_preserved(self):
        from PIL import Image
        from resumebench.models import api_method_qwen as api
        with tempfile.TemporaryDirectory() as directory:
            screenshot = Path(directory) / "screen.png"
            Image.new("RGB", (1080, 2400)).save(screenshot)
            observation = {"screenshot": str(screenshot), "xml": "<hierarchy/>",
                           "width": 1080, "height": 2400}
            with patch.object(api, "validate_configuration", return_value=api.QwenConfiguration(api_key="offline-key")), \
                 patch.object(api, "request_action") as request:
                for kind in ("back", "home", "wait", "done"):
                    with self.subTest(kind=kind):
                        raw = {"action": kind, "coords": [58, 96], "target": "visible button"}
                        request.return_value = json.dumps(raw)
                        result = QwenAgent().decide(observation, "goal", [])
                        self.assertEqual(result, dict(raw, coords=[]))
                        self.assertEqual(validate_action(result, 1080, 2400, allow_done=True)["action"], kind)
                        audit = json.loads((Path(directory) / "qwen_coordinates.json").read_text())
                        self.assertEqual(audit["raw_response"], raw)
                        self.assertTrue(audit["validation"]["valid"])
                # Coordinate tolerance must not silently rewrite action names.
                raw = {"action": " BACK ", "coords": [58, 96], "target": "visible button"}
                request.return_value = json.dumps(raw)
                self.assertIsNone(QwenAgent().decide(observation, "goal", []))
                audit = json.loads((Path(directory) / "qwen_coordinates.json").read_text())
                self.assertFalse(audit["validation"]["valid"])
                for kind in ("back", "home", "wait", "done"):
                    with self.subTest(valid_kind=kind):
                        request.return_value = json.dumps({"action": kind, "coords": []})
                        result = QwenAgent().decide(observation, "goal", [])
                        self.assertEqual(validate_action(result, 1080, 2400, allow_done=True)["action"], kind)

    def test_adapter_passes_only_public_inputs_to_qwen(self):
        from PIL import Image
        from resumebench.models import api_method_qwen as api
        config = api.QwenConfiguration(api_key="offline-key")
        history = [{"action": "tap", "target": "Place", "coords": [1, 2]}]
        with tempfile.TemporaryDirectory() as directory:
            screenshot = Path(directory) / "screen.png"
            Image.new("RGB", (100, 200)).save(screenshot)
            observation = {"screenshot": str(screenshot), "xml": "<hierarchy />", "width": 100, "height": 200,
                           "private_script": {"secret": "never forward"}, "phase": "resume", "checks": {"private": True}}
            with patch.object(api, "validate_configuration", return_value=config) as validate, \
                 patch.object(api, "request_action", return_value='{"action":"done"}') as request:
                agent = QwenAgent()
                agent.validate_configuration()
                self.assertEqual(agent.decide(observation, "Plan route", history), {"action": "done"})
            self.assertEqual(request.call_args.args,
                             (str(Path(directory) / "screen_model.png"), "Plan route", 96, 192))
            self.assertEqual(request.call_args.kwargs["history"], [{"action": "tap", "target": "Place"}])
            self.assertIs(request.call_args.kwargs["configuration"], config)
        validate.assert_called_once_with()
        self.assertNotIn("api_key", agent.descriptor)


if __name__ == "__main__":
    unittest.main()
