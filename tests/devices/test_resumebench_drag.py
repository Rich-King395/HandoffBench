"""Continuous public/private drag contracts without any device or model I/O."""
import unittest
from copy import deepcopy
from unittest.mock import patch

from resumebench.core.config import ConfigError, _flow_action
from resumebench.devices.android import AndroidDevice, DeviceError, validate_action
from resumebench.devices.appium import AppiumDevice, validate_control
from resumebench.devices.geometry import point_in_rect
from tests.devices.test_resumebench_appium import Element, connected_device


SOURCE = {"by": "id", "value": "source"}
DESTINATION = {"by": "id", "value": "destination"}


class DragTests(unittest.TestCase):
    def private(self, **extra):
        return {"op": "drag", "target": SOURCE, "destination": DESTINATION, **extra}

    def connected(self):
        device = connected_device()
        source, destination = Element("source"), Element("destination")
        source.rect = {"x": 10, "y": 20, "width": 40, "height": 60}
        destination.rect = {"x": 100, "y": 200, "width": 60, "height": 80}
        device._driver.find_elements.side_effect = [[source], [destination]]
        return device, source, destination

    def test_private_and_public_use_identical_continuous_touch_sequence(self):
        device, source, destination = self.connected()
        result = device.execute_control(self.private(duration_ms=800, hold_ms=600))
        name, body = device._driver.execute.call_args.args
        self.assertEqual(name, "actions")
        pointer = body["actions"][0]
        self.assertEqual(pointer["parameters"], {"pointerType": "touch"})
        self.assertEqual(pointer["actions"], [
            {"type": "pointerMove", "duration": 0, "origin": "viewport", "x": 30, "y": 50},
            {"type": "pointerDown", "button": 0}, {"type": "pause", "duration": 600},
            {"type": "pointerMove", "duration": 800, "origin": "viewport", "x": 130, "y": 240},
            {"type": "pointerUp", "button": 0}])
        self.assertEqual(result["destination_element_id"], "destination")
        self.assertEqual(result["coords"], [30, 50, 130, 240])
        public_device = connected_device()
        public_device.execute({"action": "drag", "coords": result["coords"], "duration_ms": 800, "hold_ms": 600})
        self.assertEqual(public_device._driver.execute.call_args, device._driver.execute.call_args)
        device._driver.execute.assert_called_once()
        public_device._driver.find_elements.assert_not_called()

    def test_invalid_controls_are_rejected_before_connection(self):
        invalid = [self.private(destination=SOURCE), self.private(coords=[0, 0, 1, 1])]
        for key, values in (("duration_ms", (0, -1, True, 0.5, 60001)),
                            ("hold_ms", (-1, True, .5, 60001))):
            invalid.extend(self.private(**{key: value}) for value in values)
        for action in invalid:
            with self.subTest(action=action), patch("resumebench.devices.appium._load_client") as load:
                with self.assertRaises(ValueError):
                    AppiumDevice("test").execute_control(action)
                load.assert_not_called()
        validate_control(self.private(hold_ms=0))
        for invalid_coords in ([1, 1, 1, 1], [1, 1], [-1, 1, 2, 2], [0, 0, 1080, 5]):
            with self.assertRaises(ValueError):
                validate_action({"action": "drag", "coords": invalid_coords}, 1080, 2400)

    def test_both_selectors_must_be_unique_and_different_objects(self):
        for duplicate in (False, True):
            device, source, destination = self.connected()
            device._driver.find_elements.side_effect = [[source], [destination, Element("other")] if duplicate else [source]]
            with self.assertRaises(DeviceError):
                device.execute_control(self.private())
            device._driver.execute.assert_not_called()

    def test_empty_disabled_or_outside_rectangles_never_drag(self):
        for rect in ({"x": -1, "y": 0, "width": 20, "height": 30},
                     {"x": 0, "y": 0, "width": 0, "height": 30},
                     {"x": 0, "y": 0, "width": 1081, "height": 30},
                     {"x": 0, "y": 0, "width": 1.5, "height": 30}, {}):
            device, _, target = self.connected()
            target.rect = rect
            with self.assertRaises(DeviceError):
                device.execute_control(self.private())
            device._driver.execute.assert_not_called()

    def test_hold_movement_and_lookup_share_bounded_deadline(self):
        device, _, _ = self.connected()
        with patch("resumebench.devices.android.time.monotonic", return_value=100):
            with self.assertRaises(DeviceError):
                device.execute_control(self.private(duration_ms=600, hold_ms=600), deadline=101)
        device._driver.execute.assert_not_called()
        device = connected_device()
        with self.assertRaises(DeviceError):
            device.execute({"action": "drag", "coords": [0, 0, 1, 1], "duration_ms": 30000, "hold_ms": 600})
        device._driver.execute.assert_not_called()

    def test_failed_request_never_retries_and_plain_adb_backend_fails_explicitly(self):
        device, _, _ = self.connected()
        device._driver.execute.side_effect = RuntimeError("response lost")
        with self.assertRaises(DeviceError):
            device.execute_control(self.private())
        device._driver.execute.assert_called_once()
        with patch.object(AndroidDevice, "_shell") as shell, self.assertRaisesRegex(DeviceError, "Appium"):
            AndroidDevice("test").execute({"action": "drag", "coords": [0, 0, 1, 1]})
        shell.assert_not_called()

    def test_flow_schema_requires_both_registered_locators(self):
        action = {"op": "drag", "target": "source", "destination": "destination", "hold_ms": 0}
        locators = {"source": SOURCE, "destination": DESTINATION}
        _flow_action(action, locators, "test")
        for replacement in ({"destination": "missing"}, {"destination": "source"}, {"hold_ms": -1}, {"duration_ms": True}):
            with self.assertRaises(ConfigError):
                _flow_action({**action, **replacement}, locators, "test")

    def test_destination_anchor_resolves_inside_current_rect_and_uses_public_gesture(self):
        for anchor, expected in (([.5, .25], [130, 220]), ([.5, .75], [130, 260]),
                                 ([0, 0], [100, 200]), ([1, 1], [159, 279])):
            with self.subTest(anchor=anchor):
                device, _, _ = self.connected()
                action = self.private(destination_anchor=anchor, duration_ms=650, hold_ms=300)
                original = deepcopy(action)
                result = device.execute_control(action)
                self.assertEqual(action, original)
                self.assertEqual(result['coords'], [30, 50, *expected])
                self.assertEqual(result['destination_anchor'], anchor)
                public = connected_device()
                public.execute({'action': 'drag', 'coords': result['coords'], 'duration_ms': 650, 'hold_ms': 300})
                self.assertEqual(public._driver.execute.call_args, device._driver.execute.call_args)
                device._driver.execute.assert_called_once()

    def test_anchor_schema_and_runtime_reject_invalid_values_before_connection(self):
        invalid = (None, [], [.5], [.5, .5, .5], (.5, .5), 'center',
                   [True, .5], [.5, False], ['.5', .5], [float('nan'), .5],
                   [.5, float('inf')], [-.01, .5], [.5, 1.01], [10**400, .5])
        locators = {'source': SOURCE, 'destination': DESTINATION}
        for anchor in invalid:
            with self.subTest(anchor=anchor), patch('resumebench.devices.appium._load_client') as connect:
                with self.assertRaises(ValueError):
                    AppiumDevice('test').execute_control(self.private(destination_anchor=anchor))
                connect.assert_not_called()
                with self.assertRaises(ConfigError):
                    _flow_action({'op': 'drag', 'target': 'source', 'destination': 'destination',
                                  'destination_anchor': anchor}, locators, 'test')
        _flow_action({'op': 'drag', 'target': 'source', 'destination': 'destination',
                      'destination_anchor': [.5, .25]}, locators, 'test')
        with self.assertRaises(ValueError):
            validate_control({'op': 'click', 'target': SOURCE, 'destination_anchor': [.5, .25]})
        with self.assertRaises(ConfigError):
            _flow_action({'op': 'click', 'target': 'source', 'destination_anchor': [.5, .25]}, locators, 'test')

    def test_anchor_cannot_bypass_same_object_center_or_final_point_rejection(self):
        for kind in ('same_object', 'same_center', 'same_final_point'):
            device, source, destination = self.connected()
            anchor = [.5, .25]
            if kind == 'same_object':
                device._driver.find_elements.side_effect = [[source], [source]]
            elif kind == 'same_center':
                destination.rect = {'x': 20, 'y': 30, 'width': 20, 'height': 40}
            else:
                destination.rect = {'x': 10, 'y': 50, 'width': 40, 'height': 40}
                anchor = [.5, 0]
            with self.subTest(kind=kind), self.assertRaises((DeviceError, ValueError)):
                device.execute_control(self.private(destination_anchor=anchor))
            device._driver.execute.assert_not_called()

    def test_fractional_geometry_preserves_centers_and_half_open_edges(self):
        self.assertEqual(point_in_rect((10, 20, 15, 27), [.5, .5]), [12, 23])
        self.assertEqual(point_in_rect((1079, 2399, 1080, 2400), [1, 1]), [1079, 2399])
        self.assertEqual(point_in_rect((1079, 2399, 1080, 2400), [0, .5]), [1079, 2399])
        for bounds in ((0, 0, 0, 10), (-1, 0, 10, 10), (0, 0, 10),
                       (False, 0, 10, 10), (0, 0, 10.0, 10)):
            with self.subTest(bounds=bounds), self.assertRaises(ValueError):
                point_in_rect(bounds, [.5, .5])


if __name__ == "__main__":
    unittest.main()
