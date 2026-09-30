"""Offline coordinate-contract checks: no credentials, model or device calls."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from resumebench.agents.qwen import (
    IMAGE_FACTOR, IMAGE_PIXEL_BUDGET, QwenAgent, map_model_action,
    map_normalized_action, model_image_size,
)


class CoordinateMappingTests(unittest.TestCase):
    def test_dimensions_are_explicit_aligned_and_within_budget(self):
        self.assertEqual(model_image_size(1080, 2400), (768, 1696))
        self.assertEqual(model_image_size(100, 200), (96, 192))
        for size in ((1080, 2400), (2400, 1080), (100, 200), (32, 32),
                     (1, 1), (8192, 8192), (50, 10000)):
            with self.subTest(size=size):
                width, height = model_image_size(*size)
                self.assertEqual(width % IMAGE_FACTOR, 0)
                self.assertEqual(height % IMAGE_FACTOR, 0)
                self.assertLessEqual(width * height, IMAGE_PIXEL_BUDGET)
                self.assertGreater(min(width, height), 0)

    def test_invalid_dimensions_rejected(self):
        for size in ((0, 200), (-1, 200), (True, 200), (100.0, 200), (1, 201)):
            with self.subTest(size=size), self.assertRaises(ValueError):
                model_image_size(*size)

    def test_maps_physical_coordinates_and_swipe_axes(self):
        raw = {"action": "tap", "coords": [143, 1063], "target": "Directions"}
        mapped = map_model_action(raw, (768, 1696), (1080, 2400))
        self.assertEqual(mapped["coords"], [201, 1504])
        self.assertEqual(raw["coords"], [143, 1063])
        self.assertNotIn("wait_seconds", mapped)
        swipe = map_model_action({"action": "swipe", "coords": [384, 1272, 384, 424]},
                                 (768, 1696), (1080, 2400))
        self.assertEqual(swipe["coords"], [540, 1800, 540, 600])

    def test_upper_edges_never_escape_device_in_down_or_upscale(self):
        self.assertEqual(map_model_action({"action": "tap", "coords": [767, 1695]},
                                          (768, 1696), (1080, 2400))["coords"], [1078, 2398])
        self.assertEqual(map_model_action({"action": "tap", "coords": [31, 31]},
                                          (32, 32), (1, 1))["coords"], [0, 0])

    def test_invalid_model_pixels_are_rejected_without_clamping(self):
        for coords in ([768, 100], [100, 1696], [-1, 0], [True, 0], [1.0, 0],
                       [float("nan"), 0], [float("inf"), 0], [], [1, 2, 3, 4]):
            with self.subTest(coords=coords), self.assertRaises(ValueError):
                map_model_action({"action": "tap", "coords": coords}, (768, 1696), (1080, 2400))

    def test_nonspatial_semantics_and_optional_text_location(self):
        for action in ("back", "home", "wait", "done", " BACK "):
            raw = {"action": action, "coords": [99999, -1]}
            self.assertEqual(map_model_action(raw, (768, 1696), (1080, 2400))["coords"], [])
            self.assertEqual(raw["coords"], [99999, -1])
        text = {"action": "text", "input_text": "Golden Gate Bridge"}
        self.assertEqual(map_model_action(text, (768, 1696), (1080, 2400)), text)


class NormalizedCoordinateMappingTests(unittest.TestCase):
    def test_center_and_edges_map_directly_to_device_pixels(self):
        for coords, expected in (([0, 0], [0, 0]), ([1, 1], [1, 2]), ([500, 500], [540, 1200]),
                                 ([999, 999], [1078, 2397])):
            with self.subTest(coords=coords):
                raw = {"action": "tap", "coords": coords, "target": "Visible control"}
                before = deepcopy(raw)
                mapped = map_normalized_action(raw, (1080, 2400))
                self.assertEqual(mapped["coords"], expected)
                self.assertEqual(raw, before)
                self.assertNotIn("wait_seconds", mapped)
        # [1,1] would become model pixels [0,1], then device [0,1] if rounded twice.

    def test_swipe_and_varied_device_sizes_use_same_denominator(self):
        raw = {"action": "swipe", "coords": [250, 750, 500, 125], "duration_ms": 600}
        before = deepcopy(raw)
        self.assertEqual(map_normalized_action(raw, (1080, 2400)),
                         {"action": "swipe", "coords": [270, 1800, 540, 300], "duration_ms": 600})
        self.assertEqual(raw, before)
        for size, expected in (((2400, 1080), [1200, 540]), ((333, 777), [166, 388]),
                               ((1, 1), [0, 0]), ((200, 200), [100, 100])):
            with self.subTest(size=size):
                self.assertEqual(map_normalized_action({"action": "tap", "coords": [500, 500]},
                                                      size)["coords"], expected)

    def test_invalid_coordinates_are_rejected_without_guessing_or_clamping(self):
        for coords in ([1000, 0], [0, 1000], [-1, 0], [True, 0], [1.0, 0],
                       [float("nan"), 0], [float("inf"), 0], "[500,500]", [], [1],
                       [1, 2, 3, 4], (500, 500), None):
            with self.subTest(coords=coords), self.assertRaises(ValueError):
                map_normalized_action({"action": "tap", "coords": coords}, (1080, 2400))
        for raw in (None, [], {"action": "tap"}, {"action": "swipe", "coords": [1, 2]},
                    {"action": "text", "coords": [1000, 1], "input_text": "text"}):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                map_normalized_action(raw, (1080, 2400))

    def test_nonspatial_and_optional_text_location_preserve_public_semantics(self):
        for action in ("back", "home", "wait", "done", " BACK "):
            raw = {"action": action, "coords": [99999, -1]}
            before = deepcopy(raw)
            self.assertEqual(map_normalized_action(raw, (1080, 2400))["coords"], [])
            self.assertEqual(raw, before)
        text = {"action": "text", "input_text": "Public input"}
        self.assertEqual(map_normalized_action(text, (1080, 2400)), text)
        self.assertEqual(map_normalized_action(dict(text, coords=[500, 250]), (1080, 2400)),
                         dict(text, coords=[540, 600]))


class AdapterEvidenceTests(unittest.TestCase):
    def setUp(self):
        from resumebench.models import api_method_qwen
        self.deployment = api_method_qwen
        self.configuration = api_method_qwen.QwenConfiguration(api_key="offline-test-key")
        self.request = Mock()
        for context in (patch.object(self.deployment, "validate_configuration", return_value=self.configuration),
                        patch.object(self.deployment, "request_action", self.request)):
            context.start()
            self.addCleanup(context.stop)

    def invoke(self, directory, response):
        screenshot = Path(directory) / "screen.png"
        source = Image.new("RGB", (1080, 2400), "white")
        source.paste("blue", (0, 0, 540, 1200))
        source.save(screenshot)
        observation = {"screenshot": str(screenshot), "width": 1080, "height": 2400,
                       "xml": "PRIVATE_XML_SENTINEL", "phase": "resume",
                       "private_checks": {"secret": "PRIVATE_CHECK_SENTINEL"}}
        history = [{"action": "tap", "target": "Search", "coords": [1, 2]}]
        before_history = deepcopy(history)
        self.request.return_value = json.dumps(response) if response is not None else None
        result = QwenAgent().decide(observation, "Public goal", history)
        self.assertEqual(history, before_history)
        return result, json.loads((Path(directory) / "qwen_coordinates.json").read_text()), history

    def test_plain_resized_image_and_public_protocol_only(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = {"action": "tap", "coords": [500, 500]}
            result, audit, history = self.invoke(directory, raw)
            model_input = Path(directory) / "screen_model.png"
            with Image.open(model_input) as image:
                self.assertEqual(image.size, (768, 1696))
                with Image.open(Path(directory) / "screen.png") as original:
                    expected = original.convert("RGB").resize((768, 1696), Image.Resampling.LANCZOS)
                    self.assertEqual(image.tobytes(), expected.tobytes())
            self.assertFalse((Path(directory) / "screen_model_gridded.png").exists())
            self.assertEqual(self.request.call_args.args, (str(model_input), "Public goal", 768, 1696))
            self.assertEqual(self.request.call_args.kwargs["history"], [{"action": "tap", "target": "Search"}])
            self.assertIs(self.request.call_args.kwargs["configuration"], self.configuration)
            self.assertTrue(self.request.call_args.kwargs["allow_long_press"])
            self.assertTrue(self.request.call_args.kwargs["allow_drag"])
            self.assertEqual(result["coords"], [540, 1200])
            self.assertEqual(audit["raw_response"], raw)
            self.assertEqual(audit["model_size"], [768, 1696])
            self.assertEqual(audit["original_size"], [1080, 2400])
            self.assertEqual(audit["mapped_decision"], result)
            self.assertTrue(audit["validation"]["valid"])
            self.assertNotIn("PRIVATE", json.dumps(audit))
            self.assertEqual(audit["adapter"]["adapter_version"], 6)
            self.assertEqual(audit["adapter"]["coordinate_space"], "normalized_1000")
            self.assertEqual(audit["adapter"]["coordinate_denominator"], 1000)
            self.assertEqual(audit["adapter"]["image_overlay"], "none")
            self.assertEqual(audit["model_input_file"], str(model_input))

    def test_invalid_decision_returns_none_and_records_reason(self):
        for raw in (None, {"action": "tap", "coords": [1000, 1]},
                    {"action": "tap", "coords": [-1, 1]},
                    {"action": "tap", "coords": [True, 1]},
                    {"action": "tap", "coords": [1.0, 1]},
                    {"action": "tap", "coords": [float("nan"), 1]},
                    {"action": "unknown"}):
            with self.subTest(raw=raw), tempfile.TemporaryDirectory() as directory:
                result, audit, _ = self.invoke(directory, raw)
                self.assertIsNone(result)
                self.assertFalse(audit["validation"]["valid"])
                self.assertIsInstance(audit["validation"]["reason"], str)
                self.assertIsNone(audit["mapped_decision"])
                json.dumps(audit, allow_nan=False)

    def test_nonspatial_coordinates_are_ignored_with_raw_evidence_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = {"action": "done", "coords": [-1, 1000]}
            result, audit, _ = self.invoke(directory, raw)
            self.assertEqual(result, {"action": "done", "coords": []})
            self.assertEqual(audit["raw_response"], raw)
            self.assertTrue(audit["validation"]["valid"])

    def test_regression_normalized_vlc_menu_point_is_not_interpreted_as_pixels(self):
        with tempfile.TemporaryDirectory() as directory:
            raw = {"action": "tap", "coords": [437, 372], "target": "left playlist menu"}
            result, audit, _ = self.invoke(directory, raw)
            self.assertEqual(result["coords"], [471, 892])
            self.assertEqual(audit["axis_scale"]["x"]["denominator"], 1000)
            self.assertEqual(audit["axis_scale"]["y"]["denominator"], 1000)

    def test_wrong_screenshot_dimensions_fail_before_model_call(self):
        with tempfile.TemporaryDirectory() as directory:
            screenshot = Path(directory) / "screen.png"
            Image.new("RGB", (100, 200)).save(screenshot)
            with self.assertRaisesRegex(ValueError, "dimensions differ"):
                QwenAgent().decide({"screenshot": str(screenshot), "width": 1080,
                                    "height": 2400}, "goal", [])
            self.request.assert_not_called()


if __name__ == "__main__":
    unittest.main()
