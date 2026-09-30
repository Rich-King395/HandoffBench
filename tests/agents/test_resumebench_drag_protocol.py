"""Public drag mapping, prompt extensions, and timing stay explicit."""
import unittest

from resumebench.agents.qwen import QwenAgent, map_normalized_action
from resumebench.agents.deepseek import DeepSeekAgent, map_image_pixel_action
from resumebench.agents.ui_voyager import map_mobile_use_action
from resumebench.models.api_method_deepseek import _prompt
from resumebench.models.api_method_ui_voyager import DRAG_TOOL, runtime_system_prompt, system_prompt
from resumebench.devices.android import validate_action


class DragProtocolTests(unittest.TestCase):
    def test_qwen_deepseek_map_both_points_without_altering_timing(self):
        action = {"action": "drag", "coords": [250, 200, 750, 800], "duration_ms": 800, "hold_ms": 0}
        mapped = map_normalized_action(action, (1080, 2400))
        self.assertEqual(mapped, {**action, "coords": [270, 480, 810, 1920]})
        self.assertEqual(map_image_pixel_action(action, (1000, 1000), (1080, 2400)), mapped)
        self.assertEqual(action["coords"], [250, 200, 750, 800])
        self.assertTrue(QwenAgent().descriptor["drag_enabled"])
        self.assertTrue(DeepSeekAgent().descriptor["drag_enabled"])
        self.assertIn('"drag"', _prompt("reorder", 1000, 1000, [], allow_drag=True))
        self.assertNotIn('"drag"', _prompt("reorder", 1000, 1000, [], allow_drag=False))

    def test_ui_voyager_extension_preserves_native_swipe_and_archive(self):
        args = {"coordinate": [999, 250], "coordinate2": [0, 750], "duration_ms": 800, "hold_ms": 0}
        self.assertEqual(map_mobile_use_action({"name": "mobile_drag", "arguments": args}, (1080, 2400)),
                         {"action": "drag", "coords": [1079, 600, 0, 1801], "duration_ms": 800, "hold_ms": 0})
        native = {"name": "mobile_use", "arguments": {"action": "swipe", "coordinate": [999, 250], "coordinate2": [0, 750]}}
        self.assertEqual(map_mobile_use_action(native, (1080, 2400))["action"], "swipe")
        self.assertNotIn("mobile_drag", system_prompt())
        self.assertIn("mobile_drag", runtime_system_prompt())
        self.assertEqual(DRAG_TOOL["function"]["parameters"]["required"], ["coordinate", "coordinate2"])

    def test_ui_voyager_drag_rejects_bad_or_missing_fields(self):
        good = {"coordinate": [0, 0], "coordinate2": [999, 999]}
        for changes in ({"coordinate": [True, 0]}, {"coordinate2": [1000, 0]},
                        {"coordinate2": [0, 0]}, {"hold_ms": -1}, {"time": .6}, {"duration_ms": 0}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                map_mobile_use_action({"name": "mobile_drag", "arguments": {**good, **changes}}, (1080, 2400))

    def test_private_anchor_is_not_a_public_action_protocol_field(self):
        with self.assertRaises(ValueError):
            validate_action({'action': 'drag', 'coords': [1, 2, 3, 4],
                             'destination_anchor': [.5, .25]}, 1080, 2400)


if __name__ == "__main__":
    unittest.main()
