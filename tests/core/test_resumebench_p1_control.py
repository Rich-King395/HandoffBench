"""P1 replacement and preserved-field gates, with no Appium/ADB/model I/O."""
from copy import deepcopy
import json
import unittest
from unittest.mock import Mock, patch

from resumebench.devices.appium import AppiumDevice, TargetAmbiguousError, TargetUnavailableError
from resumebench.evaluation.checks import Checker
from resumebench.core.config import ConfigError, _flows
from resumebench.devices.android import DeviceError
from resumebench.core.takeover import execute_takeover
from tests.devices.test_resumebench_appium import Element, connected_device

PACKAGE = "com.example.contacts"
TARGET = {"by": "id", "value": PACKAGE + ":id/email"}


def flow_config():
    return {"version": 2, "locators_file": "unused-locators.yaml", "flows": {"keep_phone": {
        "timeout_seconds": 30, "before_check": "entry", "after_check": "handoff",
        "initial_state": "entry", "max_transitions": 2,
        "states": {"entry": {"check": "entry", "action": {"op": "hide_keyboard"}, "next": "ready"},
                   "ready": {"check": "ready", "action": {"op": "replace_text", "target": "email",
                                                            "text": "new@example.com"}, "next": "handoff"},
                   "handoff": {"check": "handoff", "terminal": True}},
        "preserve_fields": [{"name": "phone_unchanged", "before_state": "ready", "after_state": "handoff",
                             "package": PACKAGE, "match": {"equals": {"resource-id": PACKAGE + ":id/phone"}},
                             "attribute": "text"}],
    }}}


def flow_checker():
    return Checker({"version": 4, "checks": {name: {"activity": PACKAGE + "/.Main", "package": PACKAGE,
        "conditions": [{"name": "state", "equals": {"text": name}}]} for name in ("entry", "ready", "handoff")}})


def resolve(config=None):
    return _flows(flow_config() if config is None else config, flow_checker(), {"email": TARGET})["keep_phone"]


def xml(value, *, package=PACKAGE, extra="", attribute=True):
    attr = 'text="' + value + '"' if attribute else ''
    return {"xml": f'<hierarchy><node package="{package}" resource-id="{PACKAGE}:id/phone" {attr}/>{extra}</hierarchy>'}


class ReplaceTextControlTests(unittest.TestCase):
    def test_replacement_resolves_unique_visible_enabled_target_and_sends_one_mutation(self):
        device = connected_device()
        hidden, disabled, target = Element("hidden", False), Element("disabled", True, False), Element("email")
        device._driver.find_elements.return_value = [hidden, disabled, target]
        verdict = device.execute_control({"op": "replace_text", "target": TARGET, "text": "new@example.com"})
        self.assertTrue(verdict["success"])
        device._driver.find_elements.assert_called_once_with(by="id", value=TARGET["value"])
        device._driver.execute_script.assert_called_once_with("mobile: replaceElementValue", {
            "elementId": "email", "text": "new@example.com"})
        for item in (hidden, disabled, target):
            item.clear.assert_not_called()
            item.send_keys.assert_not_called()
            item.click.assert_not_called()
        device._driver.press_keycode.assert_not_called()

    def test_no_target_or_multiple_targets_never_replace(self):
        for candidates, error in (([], TargetUnavailableError), ([Element(), Element("other")], TargetAmbiguousError)):
            device = connected_device()
            device._driver.find_elements.return_value = candidates
            with self.subTest(error=error), self.assertRaises(error):
                device.execute_control({"op": "replace_text", "target": TARGET, "text": "new@example.com"})
            device._driver.execute_script.assert_not_called()
            for element in candidates:
                element.clear.assert_not_called()
                element.send_keys.assert_not_called()

    def test_failed_replacement_has_no_retry_clear_or_send_keys_fallback(self):
        events = []
        device = connected_device(event_callback=events.append)
        target = Element()
        device._driver.find_elements.return_value = [target]
        device._driver.execute_script.side_effect = RuntimeError("private underlying entered value")
        with self.assertRaises(DeviceError):
            device.execute_control({"op": "replace_text", "target": TARGET, "text": "new@example.com"})
        self.assertEqual(device._driver.execute_script.call_count, 1)
        self.assertEqual(device._driver.find_elements.call_count, 1)
        target.clear.assert_not_called()
        target.send_keys.assert_not_called()
        self.assertNotIn("private underlying entered value", json.dumps(events))

    def test_invalid_fields_text_or_driver_enter_suffix_fail_before_client_connect(self):
        base = {"op": "replace_text", "target": TARGET, "text": "new@example.com"}
        actions = [{**base, "clear": True}, {**base, "retry": 1}, {**base, "implicitEnterSuffix": False},
                   {**base, "text": None}, {**base, "text": 123}, {**base, "text": "new@example.com\\n"},
                   {"op": "replace_text", "target": TARGET}, {**base, "target": {**TARGET, "index": 0}}]
        with patch("resumebench.devices.appium._load_client") as load:
            for action in actions:
                with self.subTest(action=action), self.assertRaises(ValueError):
                    AppiumDevice("no-real-device").execute_control(action)
            load.assert_not_called()

    def test_empty_replacement_still_sends_exactly_one_declared_mutation(self):
        device = connected_device()
        device._driver.find_elements.return_value = [Element("email")]
        device.execute_control({"op": "replace_text", "target": TARGET, "text": ""})
        device._driver.execute_script.assert_called_once_with("mobile: replaceElementValue", {"elementId": "email", "text": ""})


class PreserveFieldsConfigTests(unittest.TestCase):
    def test_valid_forward_endpoints_and_replacement_resolve_without_changing_configuration(self):
        source = flow_config()
        original = deepcopy(source)
        resolved = resolve(source)
        self.assertEqual(source, original)
        self.assertEqual(resolved["preserve_fields"], source["flows"]["keep_phone"]["preserve_fields"])
        self.assertEqual(resolved["locators"]["email"], TARGET)
        source["flows"]["keep_phone"]["preserve_fields"][0]["before_state"] = "entry"
        resolve(source)  # Capturing before more than one transition is allowed.

    def test_reverse_equal_missing_or_invalid_preservation_endpoints_reject_config(self):
        for before, after in (("handoff", "ready"), ("ready", "ready"), ("missing", "handoff"), ("ready", "missing")):
            source = flow_config()
            source["flows"]["keep_phone"]["preserve_fields"][0].update(before_state=before, after_state=after)
            with self.subTest(before=before, after=after), self.assertRaises(ConfigError):
                resolve(source)
        for fields in ([], {}, [{"name": "incomplete"}]):
            source = flow_config()
            source["flows"]["keep_phone"]["preserve_fields"] = fields
            with self.subTest(fields=fields), self.assertRaises(ConfigError):
                resolve(source)

    def test_replacement_yaml_rejects_unknown_fields_and_enter_suffix(self):
        for extra in ({"clear": True}, {"text": None}, {"text": "value\\n"}, {"target": "unknown"}):
            source = flow_config()
            source["flows"]["keep_phone"]["states"]["ready"]["action"].update(extra)
            with self.subTest(extra=extra), self.assertRaises(ConfigError):
                resolve(source)


class PreserveFieldsTakeoverTests(unittest.TestCase):
    def run_flow(self, before, after):
        recorder = Mock()
        recorder.capture.side_effect = [xml("entry"), before, after]
        recorder.execute_control.return_value = {"success": True}
        checker = Mock()
        checker.check.return_value = {"status": "true"}
        outcome = execute_takeover(device=Mock(), checker=checker, flow=resolve(), recorder=recorder)
        self.assertEqual(recorder.execute_control.call_count, 2)
        self.assertEqual([call.args[1]["op"] for call in recorder.execute_control.call_args_list],
                         ["hide_keyboard", "replace_text"])
        preservation = [call for call in recorder.event.call_args_list if call.args[0] == "flow_preserve_fields"]
        self.assertEqual(len(preservation), 1)
        self.assertEqual(preservation[0].kwargs, {"actor": "evaluator", "phase": "takeover"})
        self.assertEqual(recorder.event.call_args.args[0], "takeover_end")
        self.assertEqual(recorder.event.call_args.args[1]["status"], outcome["status"])
        self.assertEqual(outcome["agent_calls"], 0)
        return outcome

    def test_unchanged_field_allows_valid_flow(self):
        verdict = self.run_flow(xml("2025550147"), xml("2025550147"))
        self.assertEqual(verdict["preserve_fields"]["status"], "true")
        self.assertEqual(verdict["status"], "VALID")

    def test_changed_field_invalidates_otherwise_passing_flow(self):
        verdict = self.run_flow(xml("2025550147"), xml("2025550158"))
        self.assertEqual(verdict["preserve_fields"]["status"], "false")
        self.assertEqual(verdict["status"], "TAKEOVER_INVALID")

    def test_missing_ambiguous_wrong_package_or_malformed_evidence_never_validates(self):
        duplicate = f'<node package="{PACKAGE}" resource-id="{PACKAGE}:id/phone" text="2025550147"/>'
        cases = [{"xml": "bad xml"}, {"xml": "<hierarchy/>"}, xml("2025550147", package="other.app"),
                 xml("2025550147", extra=duplicate), xml("2025550147", attribute=False)]
        for after in cases:
            with self.subTest(after=after):
                verdict = self.run_flow(xml("2025550147"), after)
                self.assertEqual(verdict["preserve_fields"]["status"], "error")
                self.assertEqual(verdict["status"], "TAKEOVER_INVALID")


if __name__ == "__main__":
    unittest.main()
