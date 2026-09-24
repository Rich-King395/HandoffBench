"""Bounded selector readiness, with no device, optional SDK, or real sleeps."""

from contextlib import contextmanager
import unittest
from unittest.mock import patch

from resumebench.devices.android import DeviceError
from resumebench.devices.appium import TargetAmbiguousError, TargetUnavailableError
from tests.devices.test_resumebench_appium import Element, connected_device


TARGET = {"by": "id", "value": "pkg:id/field"}


class FakeClock:
    def __init__(self):
        self.now = 100.0
        self.sleeps = []

    def sleep(self, seconds):
        if not 0 < seconds <= 0.1:
            raise AssertionError(f"Readiness sleep must be bounded: {seconds}")
        self.sleeps.append(seconds)
        self.now += seconds

    @contextmanager
    def installed(self):
        # Both device modules use the same Python time module. Advancing sleep
        # is essential: patching sleep to a no-op would make deadline loops hang.
        with patch("resumebench.devices.appium.time.monotonic", side_effect=lambda: self.now), \
                patch("resumebench.devices.appium.time.sleep", side_effect=self.sleep):
            yield


class StaleElementReferenceException(Exception):
    """SDK-shaped failure without making Selenium an offline test dependency."""


class SelectorReadinessTests(unittest.TestCase):
    def test_duplicate_remote_id_wrappers_lookup_and_click_exactly_once(self):
        device, clock = connected_device(), FakeClock()
        first, duplicate = Element('same-remote-id'), Element('same-remote-id')
        device._driver.find_elements.return_value = [first, duplicate]
        with clock.installed():
            device.execute_control({'op': 'click', 'target': TARGET}, deadline=110)
        device._driver.find_elements.assert_called_once()
        first.is_displayed.assert_called_once()
        first.is_enabled.assert_called_once()
        first.click.assert_called_once()
        duplicate.is_displayed.assert_not_called()
        duplicate.is_enabled.assert_not_called()
        duplicate.click.assert_not_called()
        self.assertEqual(clock.sleeps, [])

    def test_different_remote_ids_remain_ambiguous_even_with_identical_bounds(self):
        device, clock = connected_device(), FakeClock()
        first, second = Element('first'), Element('second')
        self.assertEqual(first.rect, second.rect)
        device._driver.find_elements.return_value = [first, second]
        with clock.installed(), self.assertRaises(TargetAmbiguousError):
            device.execute_control({'op': 'click', 'target': TARGET}, deadline=110)
        device._driver.find_elements.assert_called_once()
        first.click.assert_not_called()
        second.click.assert_not_called()
        self.assertEqual(clock.sleeps, [])

    def test_missing_or_invalid_remote_ids_are_never_coalesced(self):
        for value in (None, '', '   ', 1, True, ['id']):
            with self.subTest(value=value):
                device, clock = connected_device(), FakeClock()
                first, second = Element(value), Element(value)
                if value is None:
                    del first.id
                    del second.id
                device._driver.find_elements.return_value = [first, second]
                with clock.installed(), self.assertRaises(TargetAmbiguousError):
                    device.execute_control({'op': 'click', 'target': TARGET}, deadline=110)
                device._driver.find_elements.assert_called_once()
                first.click.assert_not_called()
                second.click.assert_not_called()
                self.assertEqual(clock.sleeps, [])

    def test_ineligible_duplicate_does_not_hide_a_later_eligible_wrapper(self):
        for initial in (Element('same', displayed=False), Element('same', enabled=False)):
            device, clock, target = connected_device(), FakeClock(), Element('same')
            device._driver.find_elements.return_value = [initial, target]
            with clock.installed():
                device.execute_control({'op': 'click', 'target': TARGET}, deadline=110)
            initial.click.assert_not_called()
            target.click.assert_called_once()
            device._driver.find_elements.assert_called_once()
            self.assertEqual(clock.sleeps, [])

    def test_nested_scope_coalesces_each_remote_identity_without_bypassing_parent(self):
        device, clock = connected_device(), FakeClock()
        outer, outer_duplicate = Element('outer'), Element('outer')
        inner, inner_duplicate = Element('inner'), Element('inner')
        leaf, leaf_duplicate = Element('leaf'), Element('leaf')
        device._driver.find_elements.return_value = [outer, outer_duplicate]
        outer.find_elements.return_value = [inner, inner_duplicate]
        inner.find_elements.return_value = [leaf, leaf_duplicate]
        selector = {**TARGET, 'within': {'by': 'id', 'value': 'inner',
                    'within': {'by': 'id', 'value': 'outer'}}}
        with clock.installed():
            device.execute_control({'op': 'click', 'target': selector}, deadline=110)
        device._driver.find_elements.assert_called_once_with(by='id', value='outer')
        outer.find_elements.assert_called_once_with(by='id', value='inner')
        inner.find_elements.assert_called_once_with(by='id', value='pkg:id/field')
        leaf.click.assert_called_once()
        for other in (outer, outer_duplicate, inner, inner_duplicate, leaf_duplicate):
            other.click.assert_not_called()
        outer_duplicate.find_elements.assert_not_called()
        inner_duplicate.find_elements.assert_not_called()
        self.assertEqual(clock.sleeps, [])

    def test_ready_target_does_not_sleep_or_repeat_lookup(self):
        device, clock, target = connected_device(), FakeClock(), Element()
        device._driver.find_elements.return_value = [target]
        with clock.installed():
            device.execute_control({"op": "click", "target": TARGET}, deadline=110)
        self.assertEqual(clock.sleeps, [])
        device._driver.find_elements.assert_called_once()
        target.click.assert_called_once()

    def test_transient_zero_hidden_or_disabled_becomes_one_ready_target(self):
        for initial in ([], [Element("hidden", displayed=False)], [Element("disabled", enabled=False)]):
            with self.subTest(initial=[element.id for element in initial]):
                device, clock, target = connected_device(), FakeClock(), Element()
                device._driver.find_elements.side_effect = [initial, [target]]
                with clock.installed():
                    device.execute_control({"op": "click", "target": TARGET}, deadline=110)
                self.assertEqual(device._driver.find_elements.call_count, 2)
                self.assertEqual(clock.sleeps, [0.1])
                target.click.assert_called_once()
                for element in initial:
                    element.click.assert_not_called()

    def test_nested_scope_reacquires_whole_chain_with_one_shared_readiness_deadline(self):
        device, clock, target = connected_device(), FakeClock(), Element("target")
        outer_a, outer_b = Element("outer-a"), Element("outer-b")
        inner_a, inner_b = Element("inner-a"), Element("inner-b")
        device._driver.find_elements.side_effect = [[outer_a], [outer_b]]
        outer_a.find_elements.return_value = [inner_a]
        outer_b.find_elements.return_value = [inner_b]
        inner_a.find_elements.return_value = []
        inner_b.find_elements.return_value = [target]
        selector = {**TARGET, "within": {"by": "id", "value": "pkg:id/inner",
                    "within": {"by": "id", "value": "pkg:id/outer"}}}
        requests = []
        original_rpc = device._rpc

        def record_rpc(name, operation, deadline, **kwargs):
            requests.append((name, deadline))
            return original_rpc(name, operation, deadline, **kwargs)

        device._rpc = record_rpc
        with clock.installed():
            device.execute_control({"op": "click", "target": selector}, deadline=120)
        self.assertEqual(device._driver.find_elements.call_count, 2)
        for element in (outer_a, outer_b, inner_a, inner_b):
            element.find_elements.assert_called_once()
        self.assertEqual(clock.sleeps, [0.1])
        target.click.assert_called_once()
        self.assertTrue(requests)
        self.assertEqual({deadline for name, deadline in requests if name != "element_click"}, {110.0})
        self.assertEqual([deadline for name, deadline in requests if name == "element_click"], [120])

    def test_ambiguity_stale_reference_and_transport_errors_are_immediate(self):
        for failure in ("ambiguous", "stale", "transport"):
            with self.subTest(failure=failure):
                device, clock, target = connected_device(), FakeClock(), Element()
                if failure == "ambiguous":
                    device._driver.find_elements.return_value = [target, Element("second")]
                    error = TargetAmbiguousError
                elif failure == "stale":
                    device._driver.find_elements.return_value = [target]
                    target.is_enabled.side_effect = StaleElementReferenceException("stale")
                    error = DeviceError
                else:
                    device._driver.find_elements.side_effect = ConnectionError("transport failed")
                    error = DeviceError
                with clock.installed(), self.assertRaises(error) as caught:
                    device.execute_control({"op": "click", "target": TARGET}, deadline=110)
                self.assertNotIsInstance(caught.exception, TargetUnavailableError)
                device._driver.find_elements.assert_called_once()
                target.click.assert_not_called()
                self.assertEqual(clock.sleeps, [])

    def test_absence_is_bounded_by_ten_seconds_even_without_an_explicit_deadline(self):
        for deadline in (None, 120):
            with self.subTest(deadline=deadline):
                device, clock = connected_device(), FakeClock()
                device._driver.find_elements.return_value = []
                with clock.installed(), self.assertRaises(TargetUnavailableError):
                    device.execute_control({"op": "click", "target": TARGET}, deadline=deadline)
                self.assertAlmostEqual(clock.now, 110.0)
                self.assertAlmostEqual(sum(clock.sleeps), 10.0)
                self.assertGreater(device._driver.find_elements.call_count, 1)
                device._driver.execute_script.assert_not_called()

    def test_original_deadline_caps_readiness_and_remains_a_deadline_error(self):
        device, clock = connected_device(), FakeClock()
        device._driver.find_elements.return_value = []
        with clock.installed(), self.assertRaisesRegex(DeviceError, "deadline") as caught:
            device.execute_control({"op": "click", "target": TARGET}, deadline=100.25)
        self.assertNotIsInstance(caught.exception, TargetUnavailableError)
        self.assertAlmostEqual(clock.now, 100.25)
        self.assertAlmostEqual(sum(clock.sleeps), 0.25)

    def test_expired_original_deadline_does_not_lookup_or_sleep(self):
        device, clock = connected_device(), FakeClock()
        with clock.installed(), self.assertRaisesRegex(DeviceError, "deadline"):
            device.execute_control({"op": "click", "target": TARGET}, deadline=100)
        device._driver.find_elements.assert_not_called()
        self.assertEqual(clock.sleeps, [])

    def test_lookup_rpc_overrun_is_not_retried_and_never_clicks_late_target(self):
        device, clock, target = connected_device(), FakeClock(), Element()

        def late_find(**kwargs):
            self.assertAlmostEqual(device._client_config.timeout.total, 10.0)
            clock.now += 10.1
            return [target]

        device._driver.find_elements.side_effect = late_find
        with clock.installed(), self.assertRaisesRegex(DeviceError, "deadline") as caught:
            device.execute_control({"op": "click", "target": TARGET}, deadline=120)
        self.assertNotIsInstance(caught.exception, TargetUnavailableError)
        device._driver.find_elements.assert_called_once()
        target.is_displayed.assert_not_called()
        target.click.assert_not_called()
        self.assertEqual(clock.sleeps, [])

    def test_lookup_http_budgets_shrink_but_click_keeps_the_original_deadline(self):
        device, clock, target = connected_device(), FakeClock(), Element()
        find_budgets, click_budgets = [], []

        def find(**kwargs):
            find_budgets.append(device._client_config.timeout.total)
            return [] if len(find_budgets) == 1 else [target]

        device._driver.find_elements.side_effect = find
        target.click.side_effect = lambda: click_budgets.append(device._client_config.timeout.total)
        with clock.installed():
            device.execute_control({"op": "click", "target": TARGET}, deadline=120)
        self.assertEqual(len(find_budgets), 2)
        self.assertAlmostEqual(find_budgets[0], 10.0)
        self.assertAlmostEqual(find_budgets[1], 9.9)
        self.assertEqual(len(click_budgets), 1)
        self.assertAlmostEqual(click_budgets[0], 19.9)

    def test_webview_visibility_latency_fits_readiness_but_never_extends_outer_deadline(self):
        # Real Amazon replay evidence: findElements took 1.774s and displayed
        # returned true 0.252s later, just beyond the old shared 2s budget.
        for deadline in (120, 101.9):
            with self.subTest(deadline=deadline):
                device, clock, target = connected_device(), FakeClock(), Element()
                lookup_budgets = []

                def find(**kwargs):
                    lookup_budgets.append(device._client_config.timeout.total)
                    clock.now += 1.774
                    return [target]

                def displayed():
                    lookup_budgets.append(device._client_config.timeout.total)
                    clock.now += 0.252
                    return True

                device._driver.find_elements.side_effect = find
                target.is_displayed.side_effect = displayed
                with clock.installed():
                    if deadline == 120:
                        device.execute_control({"op": "click", "target": TARGET}, deadline=deadline)
                        target.is_enabled.assert_called_once()
                        target.click.assert_called_once()
                    else:
                        with self.assertRaisesRegex(DeviceError, "deadline"):
                            device.execute_control({"op": "click", "target": TARGET}, deadline=deadline)
                        target.is_enabled.assert_not_called()
                        target.click.assert_not_called()
                device._driver.find_elements.assert_called_once()
                target.is_displayed.assert_called_once()
                self.assertEqual(clock.sleeps, [])
                self.assertAlmostEqual(lookup_budgets[0], min(10, deadline - 100))
                self.assertAlmostEqual(lookup_budgets[1], min(10, deadline - 100) - 1.774)

    def test_mutation_failures_after_readiness_never_replay_click_clear_send_or_replace(self):
        for failing_operation in ("click", "clear", "send_keys", "replace"):
            with self.subTest(failing_operation=failing_operation):
                device, clock, target = connected_device(), FakeClock(), Element()
                device._driver.find_elements.side_effect = [[], [target]]
                if failing_operation == "replace":
                    action = {"op": "replace_text", "target": TARGET, "text": "replacement"}
                    mutation = device._driver.execute_script
                elif failing_operation == "click":
                    action = {"op": "click", "target": TARGET}
                    mutation = target.click
                else:
                    action = {"op": "input", "target": TARGET, "text": "label", "clear": True}
                    mutation = getattr(target, failing_operation)
                mutation.side_effect = TimeoutError("response lost after possible mutation")
                with clock.installed(), self.assertRaises(DeviceError):
                    device.execute_control(action, deadline=110)
                self.assertEqual(device._driver.find_elements.call_count, 2)
                self.assertEqual(clock.sleeps, [0.1])
                mutation.assert_called_once()
                if failing_operation == "clear":
                    target.send_keys.assert_not_called()
                elif failing_operation == "send_keys":
                    target.clear.assert_called_once()
                elif failing_operation == "replace":
                    target.clear.assert_not_called()
                    target.send_keys.assert_not_called()
                    device._driver.execute_script.assert_called_once_with(
                        "mobile: replaceElementValue", {"elementId": target.id, "text": "replacement"})


if __name__ == "__main__":
    unittest.main()
