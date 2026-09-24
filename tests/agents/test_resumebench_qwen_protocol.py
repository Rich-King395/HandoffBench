"""Exercise deployment functions without importing SDKs or reading .env."""

from tests.paths import PROJECT_ROOT
import ast
from http import HTTPStatus
import json
import os
from pathlib import Path
import re
import types
import unittest
from unittest.mock import Mock

from resumebench.agents.qwen import QwenAgent


EXPECTED_MODEL_ID = "qwen3.8-max"


class DeploymentCoordinateProtocolTests(unittest.TestCase):
    def setUp(self):
        source = PROJECT_ROOT / "resumebench/models/api_method_qwen.py"
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        functions = ast.Module(body=[node for node in tree.body if isinstance(node, ast.FunctionDef)
                                     and node.name in {"get_action_and_coordinates", "parse_coordinates"}],
                               type_ignores=[])
        response = types.SimpleNamespace(
            status_code=HTTPStatus.OK,
            output=types.SimpleNamespace(choices=[types.SimpleNamespace(
                message=types.SimpleNamespace(content=[{"text": json.dumps({"action": "tap", "coords": [143, 1063]})}])
            )]),
        )
        self.call = Mock(return_value=response)
        self.validate = Mock()
        namespace = {"json": json, "os": os, "re": re, "HTTPStatus": HTTPStatus,
                     "MultiModalConversation": types.SimpleNamespace(call=self.call),
                     "MODEL_ID": EXPECTED_MODEL_ID,
                     "ENABLE_THINKING": False,
                     "dashscope_key": "test-key-not-a-secret", "validate_configuration": self.validate,
                     "print": Mock()}
        exec(compile(functions, str(source), "exec"), namespace)
        self.get_action = namespace["get_action_and_coordinates"]

    def invoke(self, **kwargs):
        result = self.get_action("/tmp/public-model.png", "Public goal", 768, 1696,
                                 [{"private_sentinel": "must-not-be-added-to-prompt"}],
                                 history=[{"action": "tap", "target": "Previous public target"}],
                                 **kwargs)
        content = self.call.call_args.kwargs["messages"][0]["content"]
        self.assertEqual(result, {"action": "tap", "coords": [143, 1063]})
        self.assertEqual(self.call.call_args.kwargs["model"], EXPECTED_MODEL_ID)
        self.assertIs(self.call.call_args.kwargs["enable_thinking"], False)
        self.assertIn("Public goal", content[1]["text"])
        self.assertIn("Previous public target", content[1]["text"])
        self.assertNotIn("private_sentinel", content[1]["text"])
        return content

    def test_legacy_default_has_unchanged_image_payload_and_prompt(self):
        default = self.invoke()
        explicit_false = self.invoke(image_coordinate_contract=False)
        self.assertEqual(default, explicit_false)
        self.assertEqual(default[0], {"image": "file:///tmp/public-model.png"})
        self.assertNotIn("768", default[1]["text"])
        self.assertNotIn("1696", default[1]["text"])
        self.assertEqual(self.validate.call_count, 2)

    def test_opt_in_declares_image_dimensions_and_pins_image_pixels(self):
        legacy = self.invoke()
        opted_in = self.invoke(image_coordinate_contract=True)
        self.assertEqual(opted_in[0], {"image": "file:///tmp/public-model.png",
                                      "min_pixels": 768 * 1696, "max_pixels": 768 * 1696})
        prompt = opted_in[1]["text"]
        self.assertIn("768", prompt)
        self.assertIn("1696", prompt)
        for nonspatial in ("back", "home", "wait", "done"):
            self.assertIn(nonspatial, prompt)
        self.assertIn("[]", prompt)
        self.assertNotEqual(prompt, legacy[1]["text"])

    def test_model_constant_and_adapter_descriptor_agree(self):
        source = PROJECT_ROOT / "resumebench/models/qwen_model.py"
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
        assignments = [node for node in tree.body if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "MODEL_ID"
                               for target in node.targets)]
        self.assertEqual(len(assignments), 1)
        self.assertEqual(ast.literal_eval(assignments[0].value), EXPECTED_MODEL_ID)
        self.assertEqual(QwenAgent().descriptor["model"], EXPECTED_MODEL_ID)

    def test_resumebench_long_press_opt_in_keeps_one_coordinate_protocol(self):
        legacy = self.invoke(coordinate_space="normalized_1000")[1]["text"]
        prompt = self.invoke(coordinate_space="normalized_1000", allow_long_press=True)[1]["text"]
        self.assertNotIn("long_press", legacy)
        self.assertIn("'long_press'", prompt)
        self.assertIn("duration_ms", prompt)
        self.assertIn("[0,999]", prompt)
        self.assertNotIn("绝对整数像素坐标", prompt)
        self.assertTrue(QwenAgent().descriptor["long_press_enabled"])
        self.assertEqual(QwenAgent().descriptor["action_protocol_version"], 3)

    def test_drag_is_explicitly_advertised_only_when_enabled(self):
        default = self.invoke(coordinate_space="normalized_1000")[1]["text"]
        prompt = self.invoke(coordinate_space="normalized_1000", allow_drag=True)[1]["text"]
        self.assertNotIn("'drag'", default)
        self.assertIn("'drag'", prompt)
        self.assertIn("hold_ms", prompt)
        self.assertIn("[x_start,y_start,x_end,y_end]", prompt)

    def test_v4_prompt_uses_one_normalized_protocol_and_valid_json_examples(self):
        opted_in = self.invoke(coordinate_space="normalized_1000")
        self.assertEqual(opted_in[0], {"image": "file:///tmp/public-model.png",
                                      "min_pixels": 768 * 1696, "max_pixels": 768 * 1696})
        prompt = opted_in[1]["text"]
        self.assertIn("[0,999]", prompt)
        self.assertIn("x和y都", prompt)
        self.assertIn("[500,500]", prompt)
        self.assertNotIn("[120, 310]", prompt)
        self.assertNotIn("[500, 1000, 500, 300]", prompt)
        self.assertNotIn("绝对整数像素坐标", prompt)
        examples = [json.loads(line) for line in prompt.splitlines() if line.startswith("{")]
        self.assertEqual({example["action"] for example in examples},
                         {"tap", "swipe", "home", "text", "done"})
        for example in examples:
            self.assertTrue(all(isinstance(value, int) and 0 <= value <= 999
                                for value in example["coords"]))

    def test_v4_preserves_raw_invalid_json_coordinate_values_for_validation(self):
        for coords in ([-1, 10], [True, 10], [1.0, 10], [1000, 10], "[500,500]", None):
            with self.subTest(coords=coords):
                raw = {"action": "tap", "coords": coords}
                self.call.return_value.output.choices[0].message.content[0]["text"] = json.dumps(raw)
                result = self.get_action("/tmp/public-model.png", "Public goal", 768, 1696, [],
                                         coordinate_space="normalized_1000")
                self.assertEqual(result, raw)
                if isinstance(coords, list):
                    self.assertEqual(type(result["coords"][0]), type(coords[0]))

    def test_legacy_coordinates_still_use_legacy_parser(self):
        self.call.return_value.output.choices[0].message.content[0]["text"] = json.dumps(
            {"action": "tap", "coords": "[143,1063]"})
        result = self.get_action("/tmp/public-model.png", "Public goal", 768, 1696, [])
        self.assertEqual(result["coords"], [143, 1063])

    def test_unknown_or_conflicting_protocol_fails_before_api_call(self):
        for kwargs in ({"coordinate_space": "guess"},
                       {"coordinate_space": "normalized_1000", "image_coordinate_contract": True}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.get_action("/tmp/public-model.png", "Public goal", 768, 1696, [], **kwargs)
        self.call.assert_not_called()
        self.validate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
