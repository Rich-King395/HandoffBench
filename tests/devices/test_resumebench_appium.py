"""Appium backend tests: no device, HTTP connection, or optional SDK needed."""
from io import BytesIO
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.devices.appium import (
    AppiumDevice, TargetAmbiguousError, TargetUnavailableError,
    normalize_source, validate_control, validate_selector,
)
from resumebench.devices.android import AndroidDevice, DeviceError
from resumebench.core.config import ConfigError, _flow_action


class Element:
    def __init__(self, element_id="element1", displayed=True, enabled=True):
        self.id = element_id
        self.is_displayed = Mock(return_value=displayed)
        self.is_enabled = Mock(return_value=enabled)
        self.click = Mock()
        self.clear = Mock()
        self.send_keys = Mock()
        self.find_elements = Mock(return_value=[])
        self.rect = {"x": 0, "y": 0, "width": 400, "height": 1000}


def connected_device(**kwargs):
    device = AppiumDevice("emulator-test", **kwargs)
    device._driver = Mock()
    device._driver.session_id = "session1"
    device._client_config = SimpleNamespace(timeout=None)
    device._timeout_class = lambda **kw: SimpleNamespace(**kw)
    return device


def image_png(width=10, height=20):
    from PIL import Image
    data = BytesIO()
    Image.new("RGB", (width, height)).save(data, format="PNG")
    return data.getvalue()


class ValidationTests(unittest.TestCase):
    def test_constructor_is_lazy_and_validates_url(self):
        with patch("resumebench.devices.appium._load_client") as load:
            device = AppiumDevice("emulator-test")
            device.close()
            load.assert_not_called()
        for url in (None, "file:///x", "http://user:password@localhost:4723", "http://localhost/?password=secret", "http://localhost/#x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                AppiumDevice("test", appium_url=url)

    def test_invalid_control_never_contacts_client(self):
        actions = [{"op": "click", "coords": [100, 200]},
                   {"op": "click", "target": {"by": "text", "value": "Photo"}},
                   {"op": "click", "target": {"by": "id", "value": "photo", "index": 0}},
                   {"op": "swipe", "target": {"by": "id", "value": "gallery"}, "percent": 1.5, "direction": "up"},
                   {"op": "swipe", "target": {"by": "id", "value": "gallery"}, "percent": True, "direction": "up"},
                   {"op": "input", "target": {"by": "id", "value": "field"}, "text": "x", "clear": 1},
                   {"op": "activate_app", "package": "bad;name"},
                   {"op": "hide_keyboard", "target": {"by": "id", "value": "field"}},
                   {"op": "hide_keyboard", "strategy": "pressKey"},
                   {"op": "hide_keyboard", "seconds": 1},
                   {"op": "back", "seconds": 10}, {"op": "done"}]
        with patch("resumebench.devices.appium._load_client") as load:
            for action in actions:
                with self.subTest(action=action), self.assertRaises(ValueError):
                    AppiumDevice("test").execute_control(action)
            load.assert_not_called()

    def test_scoped_xpath_requires_relative_expression(self):
        outer = {"by": "id", "value": "pkg:id/panel"}
        with self.assertRaisesRegex(ValueError, "relative"):
            validate_selector({"by": "xpath", "value": "//*[@text='Photo']", "within": outer})
        validate_selector({"by": "xpath", "value": ".//*[@text='Photo']", "within": outer})

    def test_unicode_and_relative_swipe_actions_are_supported(self):
        validate_control({"op": "input", "target": {"by": "id", "value": "field"}, "text": "金门大桥 ☀️", "clear": True})
        validate_control({"op": "swipe", "target": {"by": "id", "value": "gallery"}, "percent": .5, "direction": "up", "duration_ms": 500})

    def test_swipe_duration_validation_rejects_pixel_speed_and_invalid_durations(self):
        base = {"op": "swipe", "target": {"by": "id", "value": "gallery"},
                "percent": .4, "direction": "up"}
        with patch("resumebench.devices.appium._load_client") as load:
            for value in (0, -1, True, 500.0, 60_001, float("nan"), "500", None):
                with self.subTest(duration=value), self.assertRaises(ValueError):
                    AppiumDevice("test").execute_control({**base, "duration_ms": value})
            with self.assertRaises(ValueError):
                AppiumDevice("test").execute_control({**base, "speed": 1000})
            load.assert_not_called()
        validate_control({**base, "duration_ms": 60_000})


class SessionTests(unittest.TestCase):
    def test_session_preserves_app_and_disables_implicit_wait_and_http_retry(self):
        driver = Mock(session_id="session1")
        remote = Mock(return_value=driver)
        captured = {}

        class Options:
            def load_capabilities(self, caps):
                captured["caps"] = caps
                return self

        def config(**kw):
            captured["config"] = kw
            return SimpleNamespace(**kw)

        retry = Mock(return_value="disabled")
        imports = (SimpleNamespace(Remote=remote), Options, config, retry,
                   lambda **kw: SimpleNamespace(**kw))
        with patch("resumebench.devices.appium._load_client", return_value=imports):
            device = AppiumDevice("emulator-test")
            device.execute_control({"op": "back"})
            device.execute_control({"op": "home"})
            device.close()
        caps = captured["caps"]
        self.assertTrue(caps["appium:noReset"])
        self.assertIs(caps["appium:settings[enableMultiWindows]"], False)
        self.assertTrue(caps["appium:dontStopAppOnReset"])
        for key in ("fullReset", "autoLaunch", "forceAppLaunch", "shouldTerminateApp"):
            self.assertIs(caps["appium:" + key], False)
        for key in ("app", "appPackage", "language", "locale", "mockLocationApp", "hideKeyboard", "unicodeKeyboard"):
            self.assertNotIn("appium:" + key, caps)
        self.assertTrue(caps["appium:skipDeviceInitialization"])
        self.assertIs(captured["config"]["direct_connection"], False)
        self.assertIs(captured["config"]["keep_alive"], False)
        self.assertEqual(captured["config"]["init_args_for_pool_manager"]["init_args_for_pool_manager"]["retries"], "disabled")
        retry.assert_called_once_with(total=False, connect=False, read=False, redirect=0)
        remote.assert_called_once()
        driver.implicitly_wait.assert_called_once_with(0)
        self.assertEqual([x.args[0] for x in driver.press_keycode.call_args_list], [4, 3])
        driver.quit.assert_called_once()
        driver.terminate_app.assert_not_called()
        self.assertIsNone(device._driver)

    def test_system_windows_require_explicit_boolean_and_are_logged_per_session(self):
        for invalid in (1, "true", None):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                AppiumDevice("test", include_system_windows=invalid)
        options, driver = Mock(), Mock(session_id="public-windows")
        options.load_capabilities.return_value = options
        events = []
        imports = (SimpleNamespace(Remote=Mock(return_value=driver)), Mock(return_value=options),
                   lambda **kw: SimpleNamespace(**kw), Mock(), lambda **kw: SimpleNamespace(**kw))
        with patch("resumebench.devices.appium._load_client", return_value=imports):
            device = AppiumDevice("test", include_system_windows=True, event_callback=events.append)
            device.execute_control({"op": "back"})
            device.close()
        self.assertIs(options.load_capabilities.call_args.args[0]["appium:settings[enableMultiWindows]"], True)
        self.assertIs(next(e for e in events if e["event"] == "appium_session")["include_system_windows"], True)
        driver.quit.assert_called_once()

    def test_remaining_deadline_applies_to_each_request(self):
        device = connected_device()
        clock = [100.0]
        element = Element()
        timeouts = []

        def find(**kwargs):
            timeouts.append(device._client_config.timeout.total)
            clock[0] += .25
            return [element]

        def click():
            timeouts.append(device._client_config.timeout.total)

        device._driver.find_elements.side_effect = find
        element.click.side_effect = click
        with patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: clock[0]):
            device.execute_control({"op": "click", "target": {"by": "id", "value": "photo"}}, deadline=101)
        self.assertEqual(timeouts, [1.0, .75])

    def test_late_startup_response_keeps_session_available_for_cleanup(self):
        clock = [100.0]
        driver = Mock(session_id="late-session")

        def remote(**kwargs):
            clock[0] = 102.0
            return driver

        options = Mock()
        options.load_capabilities.return_value = options
        imports = (SimpleNamespace(Remote=remote), Mock(return_value=options),
                   lambda **kw: SimpleNamespace(**kw), Mock(return_value="no-retry"),
                   lambda **kw: SimpleNamespace(**kw))
        device = AppiumDevice("test")
        with patch("resumebench.devices.appium._load_client", return_value=imports), \
                patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: clock[0]):
            with self.assertRaisesRegex(DeviceError, "deadline"):
                device.execute_control({"op": "home"}, deadline=101)
            self.assertIs(device._driver, driver)
            driver.press_keycode.assert_not_called()
            device.close(deadline=103)
            driver.quit.assert_called_once()

    def test_expired_or_overrun_deadline_stops_execution(self):
        device = connected_device()
        with patch("resumebench.devices.appium.time.monotonic", return_value=100):
            with self.assertRaisesRegex(DeviceError, "deadline"):
                device.execute_control({"op": "home"}, deadline=99)
            device._driver.press_keycode.assert_not_called()
        clock = [100.0]
        device._driver.press_keycode.side_effect = lambda code: clock.__setitem__(0, 102.0)
        with patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: clock[0]):
            with self.assertRaisesRegex(DeviceError, "deadline"):
                device.execute_control({"op": "home"}, deadline=101)
        device._driver.press_keycode.assert_called_once()

    def test_sdk_failure_is_not_retried_or_leaked_to_event(self):
        events = []
        device = connected_device(event_callback=events.append)
        device._driver.press_keycode.side_effect = RuntimeError("private entered text")
        with self.assertRaisesRegex(DeviceError, "RuntimeError"):
            device.execute_control({"op": "back"})
        device._driver.press_keycode.assert_called_once()
        self.assertNotIn("private entered text", json.dumps(events))


class SelectorExecutionTests(unittest.TestCase):
    def test_unique_visible_enabled_target_clicked_without_coordinates(self):
        device = connected_device()
        hidden, disabled, target = Element("hidden", False), Element("disabled", True, False), Element()
        device._driver.find_elements.return_value = [hidden, disabled, target]
        result = device.execute_control({"op": "click", "target": {"by": "accessibility_id", "value": "Photo"}})
        device._driver.find_elements.assert_called_once_with(by="accessibility id", value="Photo")
        target.click.assert_called_once()
        hidden.click.assert_not_called()
        disabled.click.assert_not_called()
        self.assertTrue(result["success"])

    def test_ambiguity_and_absence_never_guess_or_click(self):
        for candidates, error in (([], TargetUnavailableError), ([Element(), Element("second")], TargetAmbiguousError)):
            with self.subTest(error=error):
                device = connected_device()
                device._driver.find_elements.return_value = candidates
                with self.assertRaises(error):
                    device.execute_control({"op": "click", "target": {"by": "id", "value": "photo"}})
                for element in candidates:
                    element.click.assert_not_called()
                device._driver.execute_script.assert_not_called()

    def test_container_scope_resolves_parent_before_child(self):
        device = connected_device()
        container, target = Element("container"), Element("target")
        device._driver.find_elements.return_value = [container]
        container.find_elements.return_value = [target]
        device.execute_control({"op": "click", "target": {"by": "xpath", "value": ".//*[@text='Photo']",
                               "within": {"by": "id", "value": "pkg:id/panel"}}})
        device._driver.find_elements.assert_called_once_with(by="id", value="pkg:id/panel")
        container.find_elements.assert_called_once_with(by="xpath", value=".//*[@text='Photo']")
        target.click.assert_called_once()

    def test_input_and_swipe_use_element_methods_and_element_gesture(self):
        device = connected_device()
        element = Element()
        device._driver.find_elements.return_value = [element]
        target = {"by": "id", "value": "pkg:id/content"}
        device.execute_control({"op": "input", "target": target, "text": "金门大桥", "clear": True})
        element.clear.assert_called_once()
        element.send_keys.assert_called_once_with("金门大桥")
        device.execute_control({"op": "swipe", "target": target, "direction": "up", "percent": .4, "duration_ms": 500})
        device._driver.execute_script.assert_called_once_with("mobile: swipeGesture", {
            "elementId": "element1", "direction": "up", "percent": .4, "speed": 800})

    def test_swipe_speed_scales_with_current_target_size_and_declared_duration(self):
        target = {"by": "id", "value": "gallery"}
        for direction, width, height, duration, expected in (
                ("up", 400, 1000, 500, 800), ("down", 800, 2000, 500, 1600),
                ("left", 400, 1000, 500, 320), ("right", 800, 2000, 1000, 320)):
            with self.subTest(direction=direction, width=width, height=height, duration=duration):
                device = connected_device()
                element = Element()
                element.rect = {"x": 20, "y": 100, "width": width, "height": height}
                device._driver.find_elements.return_value = [element]
                with patch("resumebench.devices.appium.time.sleep") as sleep:
                    device.execute_control({"op": "swipe", "target": target, "direction": direction,
                                            "percent": .4, "duration_ms": duration})
                sleep.assert_not_called()
                device._driver.execute_script.assert_called_once_with("mobile: swipeGesture", {
                    "elementId": "element1", "direction": direction, "percent": .4, "speed": expected})

    def test_swipe_defaults_to_500ms_and_rejects_unusable_rectangle(self):
        device = connected_device()
        element = Element()
        device._driver.find_elements.return_value = [element]
        action = {"op": "swipe", "target": {"by": "id", "value": "gallery"},
                  "direction": "up", "percent": .4}
        device.execute_control(action)
        self.assertEqual(device._driver.execute_script.call_args.args[1]["speed"], 800)
        device._driver.execute_script.reset_mock()
        for rect in (None, {}, {"width": 0, "height": 1000}, {"width": 400, "height": -1},
                     {"width": 400, "height": float("inf")}, {"width": True, "height": 1000}):
            with self.subTest(rect=rect), self.assertRaisesRegex(DeviceError, "positive finite"):
                element.rect = rect
                device.execute_control(action)
        device._driver.execute_script.assert_not_called()

    def test_swipe_duration_must_fit_remaining_deadline_and_http_budget(self):
        device = connected_device()
        element = Element()
        device._driver.find_elements.return_value = [element]
        action = {"op": "swipe", "target": {"by": "id", "value": "gallery"},
                  "direction": "up", "percent": .4}
        with patch("resumebench.devices.appium.time.monotonic", return_value=100):
            with self.assertRaisesRegex(DeviceError, "too short"):
                device.execute_control(action, deadline=100.4)
            with self.assertRaisesRegex(DeviceError, "too short"):
                device.execute_control({**action, "duration_ms": 31_000}, deadline=200)
        device._driver.execute_script.assert_not_called()

    def test_rectangle_lookup_is_bounded_before_swipe_mutation(self):
        clock = [100.0]
        device = connected_device()

        class LateRectangle(Element):
            @property
            def rect(self):
                clock[0] = 102.0
                return {"width": 400, "height": 1000}

            @rect.setter
            def rect(self, ignored):
                pass

        device._driver.find_elements.return_value = [LateRectangle()]
        with patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: clock[0]):
            with self.assertRaisesRegex(DeviceError, "deadline"):
                device.execute_control({"op": "swipe", "target": {"by": "id", "value": "gallery"},
                                        "direction": "up", "percent": .4}, deadline=101)
        device._driver.execute_script.assert_not_called()

    def test_evaluated_agent_actions_keep_existing_adb_backend(self):
        self.assertIs(AppiumDevice.execute, AndroidDevice.execute)


class LongClickControlTests(unittest.TestCase):
    target = {"by": "id", "value": "org.fossify.filemanager:id/item_name"}

    def test_config_and_runtime_agree_on_duration_contract(self):
        for duration in (None, 1, 600, 60_000):
            extra = {} if duration is None else {"duration_ms": duration}
            with self.subTest(duration=duration):
                _flow_action({"op": "long_click", "target": "file", **extra},
                             {"file": self.target}, "test action")
                validate_control({"op": "long_click", "target": self.target, **extra})
        invalid = [{"duration_ms": value}
                   for value in (0, -1, True, 600.0, 60_001, float("nan"), "600", None)]
        invalid += [{"coords": [10, 20]}, {"x": 10}, {"duration": 600}]
        with patch("resumebench.devices.appium._load_client") as load:
            for extra in invalid:
                with self.subTest(extra=extra):
                    with self.assertRaises(ConfigError):
                        _flow_action({"op": "long_click", "target": "file", **extra},
                                     {"file": self.target}, "test action")
                    with self.assertRaises(ValueError):
                        AppiumDevice("test").execute_control(
                            {"op": "long_click", "target": self.target, **extra})
            with self.assertRaises(ConfigError):
                _flow_action({"op": "long_click"}, {}, "test action")
            with self.assertRaises(ValueError):
                AppiumDevice("test").execute_control({"op": "long_click"})
            load.assert_not_called()

    def test_long_click_uses_unique_element_id_and_milliseconds_once(self):
        for extra, expected_duration in (({}, 600), ({"duration_ms": 850}, 850)):
            with self.subTest(extra=extra):
                events = []
                device = connected_device(event_callback=events.append)
                hidden, disabled, target = Element("hidden", False), Element("disabled", True, False), Element("file1")
                device._driver.find_elements.return_value = [hidden, disabled, target]
                with patch("resumebench.devices.appium.time.sleep") as sleep:
                    result = device.execute_control({"op": "long_click", "target": self.target, **extra})
                device._driver.execute_script.assert_called_once_with(
                    "mobile: longClickGesture", {"elementId": "file1", "duration": expected_duration})
                sleep.assert_not_called()
                target.click.assert_not_called()
                self.assertEqual(result["element_id"], "file1")
                self.assertEqual(result["op"], "long_click")
                self.assertTrue(result["success"])
                gestures = [event for event in events if event.get("command") == "long_click_gesture"]
                self.assertEqual(len(gestures), 1)
                self.assertTrue(gestures[0]["success"])

    def test_absent_or_ambiguous_target_never_issues_gesture(self):
        for candidates, error in (([], TargetUnavailableError), ([Element(), Element("second")], TargetAmbiguousError)):
            with self.subTest(error=error):
                device = connected_device()
                device._driver.find_elements.return_value = candidates
                with self.assertRaises(error):
                    device.execute_control({"op": "long_click", "target": self.target})
                device._driver.execute_script.assert_not_called()

    def test_duration_must_fit_deadline_after_lookup_and_http_budget(self):
        for duration, deadline, lookup_seconds in ((600, 100.5, 0), (600, 101, .5), (31_000, 200, 0)):
            with self.subTest(duration=duration, deadline=deadline, lookup_seconds=lookup_seconds):
                device = connected_device()
                clock = [100.0]

                def find(**kwargs):
                    clock[0] += lookup_seconds
                    return [Element()]

                device._driver.find_elements.side_effect = find
                with patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: clock[0]):
                    with self.assertRaisesRegex(DeviceError, "too short"):
                        device.execute_control({"op": "long_click", "target": self.target,
                                                "duration_ms": duration}, deadline=deadline)
                device._driver.execute_script.assert_not_called()

    def test_failed_long_click_is_logged_without_retry_or_success_event(self):
        events = []
        device = connected_device(event_callback=events.append)
        device._driver.find_elements.return_value = [Element()]
        device._driver.execute_script.side_effect = RuntimeError("private server details")
        with self.assertRaisesRegex(DeviceError, "RuntimeError"):
            device.execute_control({"op": "long_click", "target": self.target})
        device._driver.execute_script.assert_called_once()
        self.assertFalse(any(event["event"] == "device_control" for event in events))
        gestures = [event for event in events if event.get("command") == "long_click_gesture"]
        self.assertEqual(len(gestures), 1)
        self.assertFalse(gestures[0]["success"])
        self.assertNotIn("private server details", json.dumps(events))


class KeyboardControlTests(unittest.TestCase):
    def test_visible_keyboard_is_dismissed_once_and_effect_is_recorded(self):
        events = []
        device = connected_device(event_callback=events.append)
        device._driver.is_keyboard_shown.side_effect = [True, True, False]
        with patch("resumebench.devices.appium.time.sleep") as sleep:
            result = device.execute_control({"op": "hide_keyboard"})
        device._driver.hide_keyboard.assert_called_once_with()
        self.assertEqual(device._driver.is_keyboard_shown.call_count, 3)
        device._driver.press_keycode.assert_not_called()
        device._driver.back.assert_not_called()
        self.assertTrue(result["success"])
        self.assertIs(result["keyboard_initially_shown"], True)
        self.assertIs(result["keyboard_finally_shown"], False)
        self.assertEqual(result["keyboard_effect"], "hidden")
        self.assertEqual(sleep.call_args.args, (0.2,))
        controls = [event for event in events if event["event"] == "device_control"]
        self.assertEqual(len(controls), 1)
        self.assertEqual(controls[0]["keyboard_effect"], "hidden")

    def test_already_hidden_keyboard_does_not_dismiss_or_navigate(self):
        device = connected_device()
        device._driver.is_keyboard_shown.return_value = False
        with patch("resumebench.devices.appium.time.sleep") as sleep:
            result = device.execute_control({"op": "hide_keyboard"})
        device._driver.is_keyboard_shown.assert_called_once_with()
        device._driver.hide_keyboard.assert_not_called()
        device._driver.press_keycode.assert_not_called()
        device._driver.back.assert_not_called()
        sleep.assert_not_called()
        self.assertEqual(result["keyboard_effect"], "already_hidden")
        self.assertIs(result["keyboard_initially_shown"], False)
        self.assertIs(result["keyboard_finally_shown"], False)

    def test_dismiss_failure_is_not_retried_and_does_not_fall_back_to_back(self):
        events = []
        device = connected_device(event_callback=events.append)
        device._driver.is_keyboard_shown.return_value = True
        device._driver.hide_keyboard.side_effect = RuntimeError("private SDK details")
        with self.assertRaisesRegex(DeviceError, "hide_keyboard failed"):
            device.execute_control({"op": "hide_keyboard"})
        device._driver.hide_keyboard.assert_called_once_with()
        device._driver.is_keyboard_shown.assert_called_once_with()
        device._driver.press_keycode.assert_not_called()
        device._driver.back.assert_not_called()
        self.assertFalse(any(event["event"] == "device_control" for event in events))
        self.assertNotIn("private SDK details", json.dumps(events))
        self.assertEqual(events[-1]["keyboard_effect"], "unconfirmed")
        self.assertIs(events[-1]["keyboard_initially_shown"], True)

    def test_nonboolean_visibility_never_dismisses_keyboard(self):
        for shown in (None, "false", 0, 1):
            with self.subTest(shown=shown):
                device = connected_device()
                device._driver.is_keyboard_shown.return_value = shown
                with self.assertRaisesRegex(DeviceError, "visibility must be boolean"):
                    device.execute_control({"op": "hide_keyboard"})
                device._driver.hide_keyboard.assert_not_called()
                device._driver.press_keycode.assert_not_called()

    def test_still_visible_keyboard_expires_without_repeated_mutation(self):
        clock = [100.0]
        events, sleeps = [], []
        device = connected_device(event_callback=events.append)
        device._driver.is_keyboard_shown.return_value = True

        def sleep(seconds):
            sleeps.append(seconds)
            clock[0] += seconds

        with patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: clock[0]), \
                patch("resumebench.devices.appium.time.sleep", side_effect=sleep):
            with self.assertRaisesRegex(DeviceError, "deadline"):
                device.execute_control({"op": "hide_keyboard"}, deadline=100.3)
        device._driver.hide_keyboard.assert_called_once_with()
        device._driver.press_keycode.assert_not_called()
        self.assertEqual(len(sleeps), 2)
        self.assertAlmostEqual(sum(sleeps), 0.3)
        self.assertAlmostEqual(clock[0], 100.3)
        self.assertEqual(events[-1]["keyboard_effect"], "unconfirmed")
        self.assertFalse(any(event["event"] == "device_control" for event in events))

    def test_late_visibility_result_cannot_start_dismissal(self):
        clock = [100.0]
        device = connected_device()

        def late_visibility():
            clock[0] = 102.0
            return True

        device._driver.is_keyboard_shown.side_effect = late_visibility
        with patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: clock[0]):
            with self.assertRaisesRegex(DeviceError, "deadline"):
                device.execute_control({"op": "hide_keyboard"}, deadline=101)
        device._driver.hide_keyboard.assert_not_called()


class CaptureTests(unittest.TestCase):
    def test_class_tags_normalize_without_losing_hierarchy_or_attributes(self):
        xml = normalize_source('<hierarchy rotation="0"><android.widget.FrameLayout resource-id="panel"><android.widget.TextView text="照片" content-desc="Photo" bounds="[0,0][10,10]"/></android.widget.FrameLayout></hierarchy>')
        root = ET.fromstring(xml)
        self.assertEqual(len(list(root.iter("node"))), 2)
        self.assertEqual(root[0][0].get("class"), "android.widget.TextView")
        self.assertEqual(root[0][0].get("text"), "照片")
        self.assertEqual(root[0][0].get("bounds"), "[0,0][10,10]")
        for bad in ("invalid XML", "<hierarchy/>", "<html><body/></html>"):
            with self.assertRaises(DeviceError):
                normalize_source(bad)

    def test_capture_uses_only_appium_and_saves_compatible_observation(self):
        device = connected_device(width=10, height=20)
        device._driver.get_screenshot_as_png.return_value = image_png()
        device._driver.page_source = '<hierarchy><android.view.View text="Photo"/></hierarchy>'
        device._driver.current_package = "com.example.app"
        device._driver.current_activity = ".MainActivity"
        with tempfile.TemporaryDirectory() as tmp, patch.object(device, "_adb") as adb:
            state = device.capture(Path(tmp) / "capture")
            self.assertEqual(state["activity"], ["com.example.app/com.example.app.MainActivity"])
            self.assertEqual(state["width"], 10)
            self.assertTrue(Path(state["screenshot"]).is_file())
            self.assertEqual(json.loads((Path(state["directory"]) / "state.json").read_text()), state)
            self.assertTrue((Path(state["directory"]) / "appium-source.xml").is_file())
            self.assertEqual(ET.fromstring(state["xml"])[0].tag, "node")
            adb.assert_not_called()

    def test_capture_rejects_wrong_dimensions_and_bad_activity(self):
        device = connected_device(width=10, height=20)
        device._driver.get_screenshot_as_png.return_value = image_png(20, 10)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(DeviceError, "Screenshot"):
                device.capture(Path(tmp) / "wrongsize")
            device._driver.get_screenshot_as_png.return_value = image_png()
            device._driver.page_source = '<hierarchy><android.view.View/></hierarchy>'
            device._driver.current_package = "bad package"
            device._driver.current_activity = ".Main"
            with self.assertRaisesRegex(DeviceError, "foreground"):
                device.capture(Path(tmp) / "badactivity")

    def test_capture_accepts_framework_resolver_without_enabling_android_launch(self):
        device = connected_device(width=10, height=20)
        device._driver.get_screenshot_as_png.return_value = image_png()
        device._driver.page_source = '<hierarchy><android.widget.TextView package="android" text="Edit with"/></hierarchy>'
        device._driver.current_package = "android"
        device._driver.current_activity = "com.android.internal.app.ResolverActivity"
        with tempfile.TemporaryDirectory() as tmp, patch.object(device, "_adb") as adb:
            state = device.capture(Path(tmp) / "framework")
        self.assertEqual(state["activity"], ["android/com.android.internal.app.ResolverActivity"])
        self.assertEqual(ET.fromstring(state["xml"])[0].get("package"), "android")
        adb.assert_not_called()
        with self.assertRaises(ValueError):
            validate_control({"op": "activate_app", "package": "android"})
        with self.assertRaises(ValueError):
            device.execute({"action": "launch_app", "package": "android"})
        adb.assert_not_called()

    def test_framework_exception_does_not_admit_other_invalid_package_or_activity(self):
        device = connected_device(width=10, height=20)
        device._driver.get_screenshot_as_png.return_value = image_png()
        device._driver.page_source = '<hierarchy><android.view.View/></hierarchy>'
        device._driver.current_activity = "com.android.internal.app.ResolverActivity"
        with tempfile.TemporaryDirectory() as tmp:
            for index, package in enumerate(("system", "androidx", "android ", "android;id", "com..example", None, 3)):
                device._driver.current_package = package
                with self.subTest(package=package), self.assertRaisesRegex(DeviceError, "foreground"):
                    device.capture(Path(tmp) / str(index))
            device._driver.current_package = "android"
            device._driver.current_activity = "com.android.internal.app.ResolverActivity/Other"
            with self.assertRaisesRegex(DeviceError, "foreground"):
                device.capture(Path(tmp) / "bad_component")


if __name__ == "__main__":
    unittest.main()
