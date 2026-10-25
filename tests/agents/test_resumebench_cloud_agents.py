"""General-model GUI adapters: offline privacy, mapping and runner contracts."""
from __future__ import annotations

from copy import deepcopy
from contextlib import redirect_stdout
import io
from importlib import import_module
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import httpx
from PIL import Image

from resumebench.agents.cloud import (
    CloudAgentRequestError, IMAGE_MAX_EDGE, IMAGE_PIXEL_BUDGET,
    map_image_pixel_action, model_image_size, parse_action,
)
from resumebench.agents.deepseek import normalize_model_output
from resumebench.agents.qwen import QwenAgent
from resumebench.agents.deepseek import DeepSeekAgent
from resumebench.agents.openai import OpenAIAgent
from resumebench.agents.claude import ClaudeAgent
from tests.core import test_resumebench_runner as fakes
from tests.paths import PROJECT_ROOT


AGENTS = (QwenAgent, DeepSeekAgent, OpenAIAgent, ClaudeAgent)


def configuration(api):
    kind = next(getattr(api, name) for name in (
        "QwenConfiguration", "DeepSeekConfiguration", "OpenAIConfiguration", "ClaudeConfiguration"
    ) if hasattr(api, name))
    options = dict(api_key="unit-test-secret", model="pinned-test-model",
                   base_url="https://example.invalid/v1", timeout_seconds=37,
                   max_output_tokens=1024)
    if kind.__name__ != "QwenConfiguration":
        options.update(total_timeout_seconds=67, proxy_mode="direct")
    return kind(**options)


class PixelActionTests(unittest.TestCase):
    def test_openai_normalization_removes_explicit_thinking_and_keeps_action_only(self):
        from resumebench.agents.openai import normalize_model_output

        diagnostics = {}
        normalized = normalize_model_output(
            '<think>Inspect the visible button and decide one action.</think>\n'
            '{"action":"tap","coords":[100,200],"thought":"Tap Continue."}',
            diagnostics=diagnostics,
        )
        self.assertEqual(json.loads(normalized), {
            "action": "tap", "coords": [100, 200], "thought": "Tap Continue."
        })
        self.assertTrue(diagnostics["openai_thinking_block_removed"])

        with self.assertRaises(ValueError):
            normalize_model_output(
                'analysis before action {"action":"done"} and another '
                '{"action":"back"}'
            )

    def test_deepseek_transport_wrappers_are_normalized_without_action_repair(self):
        diagnostics = {}
        raw = '{"type":"json_object","action":"tap","coords":[100,200]}'
        normalized = normalize_model_output(raw, diagnostics=diagnostics)
        self.assertEqual(parse_action(normalized), {"action": "tap", "coords": [100, 200]})
        self.assertTrue(diagnostics["deepseek_transport_wrapper_removed"])

        diagnostics = {}
        normalized = normalize_model_output(
            "<think>choose the visible control</think>\n"
            '{"action":"done"}', diagnostics=diagnostics)
        self.assertEqual(parse_action(normalized), {"action": "done"})
        self.assertNotIn("<think>", normalized)

    def test_deepseek_normalization_does_not_repair_action_content(self):
        wrapped = normalize_model_output(
            '{"type":"json_object","action":"tap","coords":[100,200],'
            '"corrected_plan":"tap again"}')
        with self.assertRaises(ValueError):
            map_image_pixel_action(parse_action(wrapped), (705, 1568), (705, 1568))

        control = parse_action(normalize_model_output(
            '{"action":"text","input_text":"\\b"}'))
        with self.assertRaises(ValueError):
            map_image_pixel_action(control, (705, 1568), (705, 1568))

    def test_all_commercial_agents_remove_only_explicit_json_transport_wrapper(self):
        raw = '{"type":"json_object","action":"tap","coords":[100,200]}'
        for agent_class in AGENTS:
            with self.subTest(agent=agent_class.__name__):
                diagnostics = {}
                normalized = agent_class.normalize_model_output(raw, diagnostics=diagnostics)
                self.assertEqual(parse_action(normalized), {"action": "tap", "coords": [100, 200]})
                self.assertTrue(diagnostics.get("json_transport_wrapper_removed") or
                                diagnostics.get("deepseek_transport_wrapper_removed"))

    def test_all_commercial_agents_do_not_repair_unknown_fields_or_control_chars(self):
        for agent_class in AGENTS:
            with self.subTest(agent=agent_class.__name__):
                unknown = agent_class.normalize_model_output(
                    '{"type":"json_object","action":"tap","coords":[100,200],'
                    '"corrected_plan":"tap again"}')
                with self.assertRaises(ValueError):
                    map_image_pixel_action(parse_action(unknown), (705, 1568), (705, 1568))
                control = agent_class.normalize_model_output(
                    '{"action":"text","input_text":"\\b"}')
                with self.assertRaises(ValueError):
                    map_image_pixel_action(parse_action(control), (705, 1568), (705, 1568))

    def test_image_limits_cover_portrait_landscape_square_and_never_upscale(self):
        cases = ((1080, 2400), (2400, 1080), (2048, 2048), (1568, 1568),
                 (3840, 2160), (333, 777), (17, 33), (1, 100000))
        for width, height in cases:
            with self.subTest(size=(width, height)):
                mw, mh = model_image_size(width, height)
                self.assertLessEqual(max(mw, mh), IMAGE_MAX_EDGE)
                self.assertLessEqual(mw * mh, IMAGE_PIXEL_BUDGET)
                self.assertTrue(1 <= mw <= width and 1 <= mh <= height)
        self.assertEqual(model_image_size(1080, 2400), (705, 1568))
        self.assertEqual(model_image_size(2400, 1080), (1568, 705))
        self.assertEqual(model_image_size(17, 33), (17, 33))
        for size in ((0, 1), (-1, 2), (True, 1), (1, 2.0), (1, "3")):
            with self.subTest(size=size), self.assertRaises(ValueError):
                model_image_size(*size)

    def test_mapping_uses_each_actual_axis_without_guessing_normalized_values(self):
        raw = {"action": "tap", "coords": [500, 500], "target": "Button"}
        before = deepcopy(raw)
        self.assertEqual(map_image_pixel_action(raw, (705, 1568), (1080, 2400)),
                         {"action": "tap", "coords": [765, 765], "target": "Button"})
        self.assertEqual(raw, before)
        for original, model in (((1080, 2400), (705, 1568)),
                                ((2400, 1080), (1568, 705)), ((17, 33), (17, 33))):
            pixel = [model[0] - 1, model[1] - 1]
            mapped = map_image_pixel_action({"action": "tap", "coords": pixel}, model, original)
            self.assertEqual(mapped["coords"], [pixel[i] * original[i] // model[i] for i in range(2)])
            for invalid in ([model[0], 0], [0, model[1]]):
                with self.assertRaises(ValueError):
                    map_image_pixel_action({"action": "tap", "coords": invalid}, model, original)

    def test_invalid_coordinates_and_actions_are_never_repaired(self):
        for coords in ([True, 1], [1.0, 2], [-1, 0], [705, 0], [0, 1568], [1],
                       [1, 2, 3, 4], [float("nan"), 0], [float("inf"), 0], None, "[1,2]", (1, 2)):
            raw = {"action": "tap", "coords": coords}
            before = repr(raw)
            with self.subTest(coords=coords), self.assertRaises(ValueError):
                map_image_pixel_action(raw, (705, 1568), (1080, 2400))
            self.assertEqual(repr(raw), before)
    def test_nonspatial_actions_ignore_redundant_coordinates_without_mutating_evidence(self):
        for action in ("done", "back", "home", "wait"):
            raw = {"action": action, "coords": [99999, 99999]}
            before = deepcopy(raw)
            with self.subTest(action=action):
                result = map_image_pixel_action(raw, (705, 1568), (1080, 2400))
                self.assertEqual(result["action"], action)
                self.assertEqual(result.get("coords", []), [])
                self.assertEqual(raw, before)
        # Coordinates can be redundant; unrelated executable fields cannot.
        with self.assertRaises(ValueError):
            map_image_pixel_action({"action": "done", "input_text": "unexpected"}, (705, 1568), (1080, 2400))

    def test_single_action_json_accepts_bare_fenced_or_prose_envelopes(self):
        action = {"action": "tap", "coords": [100, 200], "target": "Button {Continue}"}
        encoded = json.dumps(action)
        for raw, kind in ((encoded, "bare_json"),
                          ("  " + encoded + "\n", "bare_json"),
                          ("```json\n" + encoded + "\n```", "fenced_json"),
                          ("The next action is:\n" + encoded + "\nProceed now.", "embedded_json")):
            diagnostics = {}
            with self.subTest(kind=kind, raw=raw):
                self.assertEqual(parse_action(raw, diagnostics=diagnostics), action)
                self.assertEqual(diagnostics["format"], kind)
                self.assertEqual(diagnostics["extracted"], kind != "bare_json")

    def test_json_envelopes_reject_ambiguity_duplicates_truncation_and_nonfinite(self):
        for raw in (None, "null", "[]", '[{"action":"done"}]',
                    '{"action":"done"} {}',
                    'Choose {"action":"done"} or {"action":"back"}',
                    '```json\n{"action":"done"}\n```\n{"action":"back"}',
                    '```json\n{"action":"done"}\n```\n```json\n{"action":"back"}\n```',
                    '{"action":"done","unfinished":',
                    '{"action":"done","unfinished":{"action":"back"}',
                    '{"action":"tap","action":"done"}',
                    '{"action":"tap","coords":[NaN,2]}',
                    '{"action":"tap","coords":[Infinity,2]}',
                    '{"action":"wait","seconds":1e999}',
                    '{"action":"done","target":{"x":1,"x":2}}'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_action(raw)
        for invalid in ('{"action":"tap","action":"done"}',
                        '{"action":"wait","seconds":NaN}',
                        '{"action":"wait","seconds":1e999}',
                        '{"action":"tap","coords":[1,2]'):
            for envelope in ("Result: %s", "```json\n%s\n```"):
                raw = envelope % invalid
                with self.subTest(raw=raw), self.assertRaises(ValueError):
                    parse_action(raw)

    def test_backticks_inside_json_strings_are_data_not_fence_delimiters(self):
        action = {"action": "text", "input_text": "literal ``` marker and {brace}"}
        content = json.dumps(action)
        for raw in (content, "Action: " + content, "```json\n" + content + "\n```"):
            with self.subTest(raw=raw):
                self.assertEqual(parse_action(raw), action)

    def test_prose_coordinate_mentions_are_not_competing_action_objects(self):
        action = {"action": "tap", "coords": [265, 237], "target": "left playlist card"}
        raw = ("The left menu is at [437, 372] and the right at [905, 372]. "
               "I will open the left card.\n" + json.dumps(action))
        diagnostics = {}
        self.assertEqual(parse_action(raw, diagnostics=diagnostics), action)
        self.assertEqual(diagnostics["ignored_coordinate_mentions"], 2)
        self.assertEqual(diagnostics["format"], "embedded_json")
        for bad in ('[{"action":"done"}] ' + json.dumps(action),
                    '[1,2, ' + json.dumps(action),
                    '{"example":{"action":"done"}} ' + json.dumps(action)):
            with self.subTest(raw=bad), self.assertRaises(ValueError):
                parse_action(bad)

    def test_action_contract_keeps_timings_and_maps_all_spatial_points(self):
        for action in (
            {"action": "tap", "coords": [1, 1567]},
            {"action": "long_press", "coords": [704, 0], "duration_ms": 800},
            {"action": "text", "coords": [300, 400], "input_text": "hello"},
            {"action": "swipe", "coords": [1, 1567, 704, 0], "duration_ms": 500},
            {"action": "drag", "coords": [0, 0, 704, 1567], "duration_ms": 700, "hold_ms": 600},
            {"action": "text", "input_text": "existing focus"},
            {"action": "done"}, {"action": "wait", "seconds": 1},
        ):
            before = deepcopy(action)
            result = map_image_pixel_action(action, (705, 1568), (1080, 2400))
            self.assertEqual(action, before)
            self.assertNotIn("wait_seconds", result)
            self.assertEqual({k: v for k, v in action.items() if k != "coords"},
                             {k: v for k, v in result.items() if k != "coords"})


class CloudAgentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.screenshot = self.directory / "screen.png"
        Image.new("RGB", (1080, 2400), "white").save(self.screenshot)
        self.observation = {"screenshot": str(self.screenshot), "width": 1080, "height": 2400,
            "xml": "PRIVATE_XML", "scenario": "PRIVATE_SCENARIO", "phase": "PRIVATE_PHASE",
            "takeover_actions": "PRIVATE_USER_ACTIONS", "private_screenshot": "PRIVATE_IMAGE",
            "unexpected_future_private_field": "PRIVATE_FUTURE"}

    def api(self, agent_class):
        return import_module(agent_class.api_module)

    def audit(self, name):
        return json.loads((self.directory / f"{name}_coordinates.json").read_text())

    def test_import_construction_and_descriptor_do_not_load_dotenv_or_sdks(self):
        script = '''
import builtins, sys
original_import = builtins.__import__
def guarded(name, *args, **kwargs):
    if name.split('.')[0] in {'dotenv', 'openai', 'anthropic', 'httpx', 'dashscope'}:
        raise AssertionError('Import attempted optional SDK, HTTP client or dotenv')
    return original_import(name, *args, **kwargs)
builtins.__import__ = guarded
from resumebench.agents.openai import OpenAIAgent
from resumebench.agents.claude import ClaudeAgent
for kind in (OpenAIAgent, ClaudeAgent):
    agent = kind()
    assert agent.descriptor['configuration_validated'] is False
assert not {'dotenv', 'openai', 'anthropic', 'httpx', 'dashscope'} & set(sys.modules)
'''
        result = subprocess.run([sys.executable, "-c", script], cwd=PROJECT_ROOT,
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_descriptor_defaults_are_explicit_and_credentials_are_absent(self):
        for agent_class, model in ((OpenAIAgent, "gpt-5.6-luna"),
                                   (ClaudeAgent, "claude-haiku-4-5-20251001")):
            descriptor = agent_class().descriptor
            self.assertEqual(descriptor["model"], model)
            self.assertFalse(descriptor["configuration_validated"])
            self.assertFalse(descriptor["enable_thinking"])
            self.assertIsNone(descriptor["history_limit"])
            self.assertEqual(descriptor["coordinate_mapping"], "floor_per_axis")
            self.assertEqual(descriptor["max_retries"], 2)
            self.assertEqual(descriptor["sdk_max_retries"], 0)
            self.assertNotIn("api_key", descriptor)

    def test_effective_configuration_is_frozen_for_requests_and_audit(self):
        for agent_class in AGENTS:
            api = self.api(agent_class)
            config = configuration(api)
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=config) as validate, \
                 patch.object(api, "request_action", return_value='{"action":"done"}') as request:
                agent = agent_class()
                agent.validate()
                agent.validate_configuration()
                # A later process environment change must not silently change
                # the configuration that is already frozen in the descriptor.
                with patch.dict(os.environ, {"OPENAI_MODEL": "changed", "CLAUDE_MODEL": "changed"}):
                    agent.decide(self.observation, "Public goal", [])
                validate.assert_called_once_with()
                self.assertIs(request.call_args.kwargs["configuration"], config)
                descriptor = agent.descriptor
                self.assertEqual(descriptor["model"], config.model)
                self.assertEqual(descriptor["base_url"], config.base_url)
                self.assertEqual(descriptor["timeout_seconds"], 37)
                self.assertEqual(descriptor["total_timeout_seconds"], config.total_timeout_seconds)
                self.assertEqual(descriptor["max_output_tokens"], 1024)
                self.assertEqual(descriptor["proxy_mode"], config.proxy_mode)
                self.assertNotIn(config.api_key, json.dumps(self.audit(agent.name)))

    def test_only_public_image_goal_and_all_own_action_text_fields_are_forwarded(self):
        history = [{"action": "tap", "target": f"target-{i}", "input_text": f"text-{i}",
                    "coords": [1, 2], "thought": "PRIVATE_REASON", "xml": "PRIVATE_HISTORY",
                    "user_action": "PRIVATE_USER_ACTION"} for i in range(7)]
        before = deepcopy(history)
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", return_value='{"action":"tap","coords":[500,500]}') as request:
                action = agent_class().decide(self.observation, "Public goal", history)
                expected_coords = ([540, 1200] if agent_class is QwenAgent else
                                   [703, 707] if agent_class is DeepSeekAgent else [765, 765])
                expected_size = (768, 1696) if agent_class in (QwenAgent, DeepSeekAgent) else (705, 1568)
                self.assertEqual(action["coords"], expected_coords)
                args = request.call_args.args
                self.assertEqual(args[1:], ("Public goal", *expected_size))
                with Image.open(args[0]) as image:
                    self.assertEqual(image.size, expected_size)
                forwarded = request.call_args.kwargs["history"]
                self.assertEqual([item["target"] for item in forwarded], [f"target-{i}" for i in range(7)])
                self.assertNotIn("PRIVATE_", json.dumps(forwarded))
                self.assertTrue(all(set(item) == {"action", "target", "input_text"} for item in forwarded))
                self.assertTrue(request.call_args.kwargs["allow_long_press"])
                self.assertTrue(request.call_args.kwargs["allow_drag"])
                self.assertEqual(self.audit(agent_class.name)["model_size"], list(expected_size))
        self.assertEqual(history, before)

    def test_prompt_hash_changes_only_for_scoped_recovery_context(self):
        context = {
            "scope": "execution",
            "handoff": {
                "remaining_objective": "Finish the visible task",
                "completion_conditions": ["The value is saved"],
            },
        }
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", return_value='{"action":"done"}') as request:
                agent = agent_class()
                agent.decide(self.observation, "Public goal", [])
                baseline_audit = self.audit(agent_class.name)
                self.assertEqual(baseline_audit["baseline_prompt_sha256"],
                                 baseline_audit["request_prompt_sha256"])
                self.assertFalse(baseline_audit["recovery_context_present"])
                self.assertIsNone(baseline_audit["recovery_context_sha256"])
                self.assertEqual(baseline_audit["prompt_hash_delta_source"], "none")

                agent.decide(self.observation, "Public goal", [], recovery_context=context)
                recovery_audit = self.audit(agent_class.name)
                self.assertNotEqual(recovery_audit["baseline_prompt_sha256"],
                                    recovery_audit["request_prompt_sha256"])
                self.assertTrue(recovery_audit["recovery_context_present"])
                self.assertRegex(recovery_audit["recovery_context_sha256"], r"^[0-9a-f]{64}$")
                self.assertEqual(recovery_audit["prompt_hash_delta_source"], "recovery_context")
                self.assertIn("The value is saved", request.call_args.args[1])
                self.assertIn("Before returning done, check every completion_condition", request.call_args.args[1])
                self.assertIn("condition_updates", request.call_args.args[1])
                self.assertIn('status=\"satisfied\"', request.call_args.args[1])
                self.assertIn("Use condition_updates: [] when no condition became satisfied",
                              request.call_args.args[1])
                self.assertNotIn("Recovery context", request.call_args.args[1])

                with self.assertRaises(ValueError):
                    agent.decide(self.observation, "Public goal", [],
                                 recovery_context={"scope": "original"})

    def test_recovery_feedback_is_not_forwarded_and_native_history_is_preserved(self):
        history = [{"action": "tap", "target": "OWN_NATIVE_ACTION", "coords": [10, 20]}]
        for agent_class in AGENTS:
            api = self.api(agent_class)
            for policy in ("conditions", "native"):
                for scope, final in (("execution", False), ("verification", False),
                                     ("verification", True)):
                    context = {"scope": scope, "completion_policy": policy,
                        "condition_status": [{"condition": "The value is saved", "status": "pending"}]}
                    if scope == "execution":
                        context["handoff"] = {"remaining_objective": "Finish saving",
                                              "completion_conditions": ["The value is saved"]}
                    else:
                        context["verification"] = {"objective": "Read the saved value",
                            "required_evidence": ["The value is saved"], "final_confirmation": final}
                    with self.subTest(agent=agent_class.name, policy=policy, scope=scope, final=final), \
                         patch.object(api, "validate_configuration", return_value=configuration(api)), \
                         patch.object(api, "request_action", return_value='{"action":"done"}') as request:
                        agent = agent_class()
                        agent.decide(self.observation, "Public goal", history, recovery_context=context)
                        expected = request.call_args.args[1]
                        expected_history = [{"action": "tap", "target": "OWN_NATIVE_ACTION"}]
                        self.assertEqual(request.call_args.kwargs["history"], expected_history)
                        with_feedback = deepcopy(context)
                        with_feedback["last_action_feedback"] = {
                            "action": "tap", "target": "FEEDBACK_ONLY_TARGET", "result": "success",
                            "state_changed": True}
                        saved_context = deepcopy(with_feedback)
                        agent.decide(self.observation, "Public goal", history, recovery_context=with_feedback)
                        prompt = request.call_args.args[1]
                        self.assertEqual(prompt, expected)
                        self.assertNotIn("Last action feedback:", prompt)
                        self.assertNotIn("FEEDBACK_ONLY_TARGET", prompt)
                        self.assertIn("Public goal", prompt)
                        self.assertIn("[pending] The value is saved", prompt)
                        self.assertEqual(request.call_args.kwargs["history"], expected_history)
                        self.assertEqual(history[0]["coords"], [10, 20])
                        self.assertEqual(with_feedback, saved_context)

    def test_condition_updates_switch_is_independent_of_native_termination(self):
        claims = [{"condition_id": "c1", "status": "satisfied", "evidence": "Saved value visible"}]
        for agent_class in AGENTS:
            api = self.api(agent_class)
            for active in (False, True):
                with self.subTest(agent=agent_class.name, active=active), \
                     patch.object(api, "validate_configuration", return_value=configuration(api)), \
                     patch.object(api, "request_action", return_value=json.dumps(
                         {"action": "done", **({"condition_updates": claims} if active else {})})) as request:
                    context = {"scope": "execution", "completion_policy": "native",
                        "condition_updates_enabled": active,
                        "handoff": {"remaining_objective": "Finish saving", "completion_conditions": ["Saved value visible"]}}
                    action = agent_class().decide(self.observation, "Public goal", [],
                        recovery_context=context, allow_condition_updates=active)
                    self.assertEqual(action["action"], "done")
                    goal = request.call_args.args[1]
                    self.assertIn("diagnostics", goal)
                    self.assertNotIn("Last action feedback", goal)
                    if active:
                        self.assertEqual(action["condition_updates"], claims)
                        self.assertIn("c1 [pending]", goal)
                        self.assertIn('"condition_updates":', goal)
                    else:
                        self.assertNotIn("condition_updates", action)
                        self.assertNotIn('"condition_updates":', goal)

    def test_explicit_switch_keeps_transport_guidance_and_condition_ids_consistent(self):
        conditions = ["Name is saved", "Email is saved"]
        for agent_class in AGENTS:
            api = self.api(agent_class)
            for active, policy in ((False, "conditions"), (True, "native")):
                with self.subTest(agent=agent_class.name, active=active, policy=policy), \
                     patch.object(api, "validate_configuration", return_value=configuration(api)), \
                     patch.object(api, "request_action", return_value='{"action":"done"}') as request:
                    context = {"scope": "execution", "completion_policy": policy,
                        "condition_updates_enabled": active,
                        "condition_status": [{"condition": conditions[0], "status": "satisfied"},
                                             {"condition": conditions[1], "status": "pending"}],
                        "handoff": {"remaining_objective": "Finish saving", "completion_conditions": conditions}}
                    agent = agent_class()
                    agent.decide(self.observation, "Public goal", [], recovery_context=context,
                                 allow_condition_updates=active)
                    kwargs = request.call_args.kwargs
                    self.assertEqual(kwargs["completion_conditions"], conditions if active else [conditions[1]])
                    full_prompt = agent.prompt_builder(request.call_args.args[1], 56, 112, [],
                        coordinate_space=agent.coordinate_space, completion_conditions=kwargs["completion_conditions"],
                        constraints=kwargs["constraints"], recovery_scope=kwargs["recovery_scope"])
                    self.assertNotIn("After a successful action, include condition_updates", full_prompt)
                    if active:
                        self.assertIn("c2 [pending] Email is saved", full_prompt)
                        self.assertNotIn("Return done only when every condition in Completion condition status", full_prompt)
                    else:
                        self.assertIn("Do not output condition_updates", full_prompt)

    def test_explicit_native_completion_keeps_all_provider_action_schemas(self):
        context = {"scope": "execution", "completion_policy": "native",
                   "handoff": {"remaining_objective": "Save the original value",
                               "completion_conditions": ["The value is saved"]}}
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", return_value='{"action":"done"}') as request:
                agent = agent_class()
                agent.decide(self.observation, "Public goal", [])
                baseline = self.audit(agent_class.name)
                self.assertEqual(baseline["baseline_prompt_sha256"], baseline["request_prompt_sha256"])
                result = agent.decide(self.observation, "Public goal", [], recovery_context=context)
                self.assertEqual(result["action"], "done")
                goal = request.call_args.args[1]
                self.assertIn("Public goal", goal)
                self.assertIn("The value is saved", goal)
                self.assertIn("existing done action", goal)
                self.assertNotIn('"condition_updates":', goal)
                self.assertEqual(request.call_args.kwargs["completion_conditions"], ["The value is saved"])
                request.assert_called()
                self.assertEqual(request.call_count, 2)
                broken = {**context, "completion_check_required": True}
                with self.assertRaises(ValueError):
                    agent.decide(self.observation, "Public goal", [], recovery_context=broken)


    def test_nested_values_under_history_allowlisted_keys_are_not_forwarded(self):
        api = self.api(OpenAIAgent)
        with patch.object(api, "validate_configuration", return_value=configuration(api)), \
             patch.object(api, "request_action", return_value='{"action":"done"}') as request:
            OpenAIAgent().decide(self.observation, "Public goal", [
                {"action": "tap", "target": {"private": "PRIVATE_NESTED"}, "input_text": None}])
        self.assertEqual(request.call_args.kwargs["history"], [{"action": "tap"}])

    def test_invalid_response_returns_none_and_keeps_original_response_once(self):
        replies = ('not JSON', '```json\n{"action":"done"} {}\n```', None,
                   '{"action":"tap","coords":[1000,0]}', '{"action":"done","seconds":1}',
                   '{"action":"tap","coords":[NaN,1]}', '{"action":"done","action":"back"}')
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with patch.object(api, "validate_configuration", return_value=configuration(api)):
                for reply in replies:
                    with self.subTest(agent=agent_class.name, reply=reply), \
                         patch.object(api, "request_action", return_value=reply) as request:
                        self.assertIsNone(agent_class().decide(self.observation, "Public goal", []))
                        request.assert_called_once()
                        audit = self.audit(agent_class.name)
                        self.assertEqual(audit["raw_text"], reply)
                        self.assertFalse(audit["validation"]["valid"])
                        self.assertIsNone(audit["mapped_decision"])

    def test_each_agent_extracts_one_action_and_preserves_its_original_response(self):
        action = {"action": "tap", "coords": [500, 500]}
        encoded = json.dumps(action)
        replies = (encoded, "```json\n" + encoded + "\n```",
                   "Tap the visible button.\n" + encoded)
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with patch.object(api, "validate_configuration", return_value=configuration(api)):
                for reply in replies:
                    with self.subTest(agent=agent_class.name, reply=reply), \
                         patch.object(api, "request_action", return_value=reply) as request:
                        result = agent_class().decide(self.observation, "Public goal", [])
                        request.assert_called_once()
                        audit = self.audit(agent_class.name)
                        self.assertEqual(audit["raw_text"], reply)
                        self.assertIsNone(audit["request_error"])
                        # Qwen v7 deliberately requires bare JSON; the other
                        # adapters retain their unambiguous presentation parser.
                        if agent_class is QwenAgent and reply != encoded:
                            self.assertIsNone(result)
                            self.assertIsNone(audit["raw_response"])
                            self.assertEqual(audit["validation"], {
                                "valid": False, "reason": "Qwen completion must be one bare JSON object"})
                            continue
                        expected = ([540, 1200] if agent_class is QwenAgent else
                                    [703, 707] if agent_class is DeepSeekAgent else [765, 765])
                        self.assertEqual(result["coords"], expected)
                        self.assertEqual(audit["raw_response"], action)
                        self.assertTrue(audit["validation"]["valid"])

    def test_claude_transport_wrapper_keeps_strict_validation_and_one_request(self):
        api = self.api(ClaudeAgent)
        replies = (
            ('{"type":"json_object","action":"tap","coords":[100,200]}',
             {"action": "tap", "coords": [153, 306]}),
            ('{"type":"unknown","action":"tap","coords":[100,200]}', None),
            ('{"type":"json_object","action":"done","action":"back"}', None),
            ('{"type":"json_object","action":"tap","coords":[100,200],"corrected_plan":"retry"}', None),
        )
        with patch.object(api, "validate_configuration", return_value=configuration(api)):
            for reply, expected in replies:
                with self.subTest(reply=reply), patch.object(api, "request_action", return_value=reply) as request:
                    self.assertEqual(ClaudeAgent().decide(self.observation, "Public goal", []), expected)
                    request.assert_called_once()
                    audit = self.audit("claude")
                    self.assertEqual(audit["raw_text"], reply)
                    self.assertIs(audit["validation"]["valid"], expected is not None)
                    self.assertIsNone(audit["request_error"])

    def test_coordinate_boundaries_follow_the_declared_protocol_without_inference(self):
        cases = (
            (QwenAgent, [999, 999], [1078, 2397]),
            (QwenAgent, [10, 1000], None),
            (DeepSeekAgent, [767, 1695], [1078, 2398]),
            (DeepSeekAgent, [768, 0], None),
            (DeepSeekAgent, [10, 1000], [14, 1415]),
            (OpenAIAgent, [704, 1567], [1078, 2398]),
            (OpenAIAgent, [705, 0], None),
            (ClaudeAgent, [704, 1567], [1078, 2398]),
            (ClaudeAgent, [705, 0], None),
        )
        for agent_class, coords, expected in cases:
            api = self.api(agent_class)
            reply = json.dumps({"action": "tap", "coords": coords})
            with self.subTest(agent=agent_class.name, coords=coords), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", return_value=reply):
                result = agent_class().decide(self.observation, "Public goal", [])
                if expected is None:
                    self.assertIsNone(result)
                else:
                    self.assertEqual(result["coords"], expected)

    def test_each_agent_ignores_only_redundant_coordinates_on_nonspatial_actions(self):
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with patch.object(api, "validate_configuration", return_value=configuration(api)):
                for kind in ("back", "home", "wait", "done"):
                    raw = {"action": kind, "coords": [1000, 2400]}
                    with self.subTest(agent=agent_class.name, kind=kind), \
                         patch.object(api, "request_action", return_value=json.dumps(raw)):
                        result = agent_class().decide(self.observation, "Public goal", [])
                        self.assertEqual(result["action"], kind)
                        self.assertEqual(result.get("coords", []), [])
                        self.assertEqual(self.audit(agent_class.name)["raw_response"], raw)

    def test_transport_failure_preserves_attempt_audit_and_safe_error_then_raises(self):
        for agent_class in AGENTS:
            api = self.api(agent_class)
            def fail(*_args, **kwargs):
                kwargs["transport_stats"].update(attempts=3, retries=2, elapsed_seconds=6.5)
                error = RuntimeError("Authorization: Bearer unit-test-secret PRIVATE_RAW_REQUEST")
                error.error_kind = "ConnectTimeout"
                error.status_code = 503
                raise error
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", side_effect=fail) as request:
                with self.assertRaises(CloudAgentRequestError) as caught:
                    agent_class().decide(self.observation, "Public goal", [])
                self.assertIn("ConnectTimeout", str(caught.exception))
                self.assertIn("HTTP 503", str(caught.exception))
                self.assertIn("attempts=3", str(caught.exception))
                self.assertIn("retries=2", str(caught.exception))
                self.assertIn("elapsed_seconds=6.5", str(caught.exception))
                self.assertNotIn("unit-test-secret", str(caught.exception))
                self.assertNotIn("PRIVATE_", str(caught.exception))
                request.assert_called_once()
                audit = self.audit(agent_class.name)
                self.assertEqual(audit["transport"]["attempts"], 3)
                self.assertIsNone(audit["validation"]["valid"])
                self.assertEqual(audit["request_error"]["error_kind"], "ConnectTimeout")
                self.assertNotIn("PRIVATE_", json.dumps(audit))
                transport = json.loads((self.directory / f"{agent_class.name}_transport.json").read_text())
                self.assertEqual(transport["retries"], 2)

    def test_api_key_echo_is_redacted_from_saved_audit(self):
        api = self.api(OpenAIAgent)
        with patch.object(api, "validate_configuration", return_value=configuration(api)), \
             patch.object(api, "request_action", return_value='{"action":"done","target":"unit-test-secret"}'):
            OpenAIAgent().decide(self.observation, "Public goal", [])
        encoded = (self.directory / "openai_coordinates.json").read_text()
        self.assertNotIn("unit-test-secret", encoded)
        self.assertIn("[REDACTED]", encoded)

    def test_deeply_nested_model_json_stays_an_invalid_decision_without_audit_failure(self):
        # Valid JSON below Python's normal decoder recursion limit, but much
        # deeper than any GUI action. Audit serialization must not turn this
        # model error into an unavailable/infrastructure score.
        reply = '{"action":"done","thought":' + '[' * 600 + '"nested"' + ']' * 600 + '}'
        json.loads(reply)
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", return_value=reply) as request:
                self.assertIsNone(agent_class().decide(self.observation, "Public goal", []))
                request.assert_called_once()
                audit = self.audit(agent_class.name)
                self.assertIs(audit["validation"]["valid"], False)
                self.assertIn("depth", audit["validation"]["reason"])
                self.assertIsNone(audit["raw_response"])
                self.assertIsNone(audit["mapped_decision"])
                self.assertIsNone(audit["request_error"])
                self.assertEqual(audit["raw_text"], reply)

    def test_unicode_escaped_key_never_enters_returned_action_or_future_history(self):
        for agent_class in AGENTS:
            api = self.api(agent_class)
            config = configuration(api)
            secret = config.api_key
            raw = {"action": "text", "coords": [], "input_text": secret,
                   "target": "Field " + secret, "thought": "Reason " + secret}
            encoded_secret = "".join("\\u%04x" % ord(character) for character in secret)
            reply = json.dumps(raw).replace(secret, encoded_secret)
            self.assertNotIn(secret, reply)
            self.assertEqual(json.loads(reply), raw)
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=config), \
                 patch.object(api, "request_action", side_effect=[reply, '{"action":"done"}']) as request:
                agent = agent_class()
                result = agent.decide(self.observation, "Public goal", [])
                request.assert_called_once()
                self.assertIsNotNone(result)
                self.assertNotIn(secret, json.dumps(result))
                self.assertIn("[REDACTED]", result["input_text"])
                audit = self.audit(agent_class.name)
                self.assertNotIn(secret, json.dumps(audit["raw_response"]))
                self.assertNotIn(secret, json.dumps(json.loads(audit["raw_text"])))
                self.assertNotIn(secret, json.dumps(audit["mapped_decision"]))
                self.assertTrue(audit["validation"]["valid"])
                self.assertEqual(agent.decide(self.observation, "Public goal", [result]), {"action": "done"})
                self.assertEqual(request.call_count, 2)
                forwarded = request.call_args.kwargs["history"]
                self.assertNotIn(secret, json.dumps(forwarded))
                self.assertEqual(forwarded, [{"action": "text", "target": "Field [REDACTED]",
                                              "input_text": "[REDACTED]"}])

    def test_valid_api_without_executable_model_output_is_an_invalid_decision(self):
        for agent_class in AGENTS:
            api = self.api(agent_class)
            def request(*_args, **kwargs):
                kwargs["transport_stats"].update(attempts=1, retries=0, model_output_status="ModelRefusal")
                return None
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", side_effect=request) as mocked:
                self.assertIsNone(agent_class().decide(self.observation, "Public goal", []))
                mocked.assert_called_once()
                audit = self.audit(agent_class.name)
                self.assertEqual(audit["validation"], {"valid": False, "reason": "ModelRefusal"})
                self.assertIsNone(audit["request_error"])

    def test_dimension_mismatch_prevents_request(self):
        for agent_class in AGENTS:
            api = self.api(agent_class)
            with patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action") as request, self.assertRaises(ValueError):
                agent_class().decide(dict(self.observation, width=1081), "Public goal", [])
            request.assert_not_called()


class ImageDevice(fakes.FakeDevice):
    def capture(self, directory, deadline=None):
        state = super().capture(directory, deadline)
        Image.new("RGB", (1080, 2400), "white").save(state["screenshot"])
        return state


class CloudRunnerTests(unittest.TestCase):
    run_case = fakes.RunnerTests.run_case

    def setUp(self):
        fakes.RunnerTests.setUp(self)
        # Unlike the basic fake runner test, this test saves real PNG files.
        # Its private capture needs a realistic bound rather than 20 ms.
        self.flow["states"]["end"]["timeout_seconds"] = 2

    def test_all_agents_use_existing_modes_and_hide_user_actions_during_takeover(self):
        for agent_class in AGENTS:
            api = import_module(agent_class.api_module)
            for mode in ("no_takeover", "takeover"):
                calls = []
                replies = iter(['{"action":"done"}'] if mode == "no_takeover" else
                               ['{"action":"back","target":"Own previous action"}', '{"action":"done"}'])
                def request(*args, **kwargs):
                    calls.append({"args": args, "history": deepcopy(kwargs["history"])})
                    return next(replies)
                checks = ({("task_target", "start"): "true"} if mode == "no_takeover"
                          else fakes.RunnerTests.successful_takeover_checks())
                with self.subTest(agent=agent_class.name, mode=mode), \
                     patch.object(api, "validate_configuration", return_value=configuration(api)), \
                     patch.object(api, "request_action", side_effect=request):
                    result = self.run_case(agent=agent_class(), device=ImageDevice("start", ["entry", "handoff"]),
                                           mode=mode, checker=fakes.FakeChecker(checks))
                self.assertTrue(result["task_success"])
                if mode == "takeover":
                    self.assertEqual(result["takeover_status"], "VALID")
                    self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 1})
                    self.assertEqual(len(calls), 2)
                    self.assertEqual(calls[1]["history"], [{"action": "back", "target": "Own previous action"}])
                    self.assertNotIn("private_takeover", json.dumps(calls))
                    self.assertNotIn("Photo", json.dumps(calls))
                else:
                    self.assertEqual(result["takeover_status"], "NOT_APPLICABLE")
                    self.assertEqual(result["counts"]["decisions"]["task"], 1)

    def test_all_agents_keep_full_history_through_runner_and_clear_identical_next_task(self):
        class CompactImageDevice(fakes.FakeDevice):
            def preflight(self, task):
                return dict(super().preflight(task), width=64, height=128)

            def capture(self, directory, deadline=None):
                state = super().capture(directory, deadline)
                Image.new("RGB", (64, 128), "white").save(state["screenshot"])
                state.update(width=64, height=128)
                return state

        self.task["environment"].update(width=64, height=128)
        for agent_class in AGENTS:
            api = import_module(agent_class.api_module)
            for mode in ("no_takeover", "takeover"):
                agent = agent_class()
                self.assertTrue(agent.retain_full_public_history)
                calls = []
                own_actions = [{"action": "back", "target": f"Own action {index}",
                                "thought": "PRIVATE_REASON"} for index in range(8)]
                replies = [json.dumps(action) for action in own_actions] + ['invalid reply', '{"action":"done"}']
                answers = iter(replies * 2)

                def request(*args, **kwargs):
                    calls.append({"goal": args[1], "history": deepcopy(kwargs["history"])})
                    return next(answers)

                checks = (fakes.RunnerTests.successful_takeover_checks() if mode == "takeover"
                          else {("task_target", "start"): "true"})
                budgets = ({"prefix_max_decisions": 20, "resume_max_decisions": 20}
                           if mode == "takeover" else {})
                with self.subTest(agent=agent_class.name, mode=mode), \
                     patch.object(api, "validate_configuration", return_value=configuration(api)) as validate, \
                     patch.object(api, "request_action", side_effect=request):
                    for repetition in range(2):
                        device = CompactImageDevice("start", ["start"] * 6 + ["entry", "handoff"]
                                                    if mode == "takeover" else [])
                        result = self.run_case(agent=agent, device=device, mode=mode,
                                               checker=fakes.FakeChecker(checks), **budgets)
                        self.assertTrue(result["task_success"])
                        current = calls[repetition * 10:]
                        self.assertEqual(len(current), 10)
                        self.assertEqual(current[0]["history"], [])
                        self.assertEqual(current[7]["history"], [
                            {"action": "back", "target": f"Own action {index}"} for index in range(7)])
                        self.assertEqual(current[-1]["history"], [
                            {"action": "back", "target": f"Own action {index}"} for index in range(8)])
                        self.assertEqual(current[-1]["history"], current[-2]["history"])
                        if mode == "takeover":
                            self.assertEqual(result["takeover_status"], "VALID")
                            self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 7, "resume": 3})
                        else:
                            self.assertEqual(result["counts"]["decisions"]["task"], 10)
                    validate.assert_called_once_with()
                    self.assertEqual(calls[0]["goal"], calls[10]["goal"])
                    self.assertNotIn("PRIVATE_REASON", json.dumps(calls))
                    self.assertNotIn("private_takeover", json.dumps(calls))
                    self.assertNotIn("Photo", json.dumps(calls))

    def test_valid_nonexecutable_api_outputs_remain_scorable_with_shared_twenty_step_budget(self):
        from resumebench.models import cloud_common
        from tests.agents.test_resumebench_cloud_transport import completion, model_output_completion

        for agent_class in (OpenAIAgent, ClaudeAgent):
            api = import_module(agent_class.api_module)
            for mode in ("no_takeover", "takeover"):
                requests = []
                def respond(request):
                    requests.append(request)
                    if len(requests) == 1:
                        body = completion(api, '{"action":"back"}')
                    else:
                        kind = ("refusal", "truncated", "empty")[(len(requests) - 2) % 3]
                        body = model_output_completion(api, kind)
                    return httpx.Response(200, json=body)
                def client(_configuration):
                    return httpx.AsyncClient(transport=httpx.MockTransport(respond), trust_env=False)
                checks = ({} if mode == "no_takeover" else fakes.RunnerTests.successful_takeover_checks())
                budgets = ({"max_decisions": 20} if mode == "no_takeover" else
                           {"max_decisions": 20, "prefix_max_decisions": 20, "resume_max_decisions": 20})
                with self.subTest(agent=agent_class.name, mode=mode), \
                     patch.object(api, "validate_configuration", return_value=configuration(api)), \
                     patch.object(cloud_common, "_http_client", side_effect=client), \
                     redirect_stdout(io.StringIO()):
                    result = self.run_case(agent=agent_class(), device=ImageDevice("start", ["entry", "handoff"]),
                                           mode=mode, checker=fakes.FakeChecker(checks), **budgets)
                self.assertEqual(len(requests), 20)
                self.assertEqual(result["termination_reason"], "budget_exhausted")
                self.assertIs(result["task_success"], False)
                self.assertFalse(result.get("error"))
                self.assertEqual(result["counts"]["agent_gui_actions"], 1)
                expected = ({"task": 20, "prefix": 0, "resume": 0} if mode == "no_takeover"
                            else {"task": 0, "prefix": 1, "resume": 19})
                self.assertEqual(result["counts"]["decisions"], expected)
                if mode == "takeover":
                    self.assertEqual(result["takeover_status"], "VALID")

    def test_invalid_reply_and_transport_retries_never_increase_twenty_decisions(self):
        for agent_class in AGENTS:
            api = import_module(agent_class.api_module)
            calls = []
            def request(*_args, **kwargs):
                kwargs["transport_stats"].update(attempts=3, retries=2)
                calls.append(1)
                return '{"action":"back"}' if len(calls) == 1 else 'invalid response'
            with self.subTest(agent=agent_class.name), \
                 patch.object(api, "validate_configuration", return_value=configuration(api)), \
                 patch.object(api, "request_action", side_effect=request):
                result = self.run_case(agent=agent_class(), device=ImageDevice("start", ["entry", "handoff"]),
                                       mode="takeover", checker=fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()),
                                       prefix_max_decisions=20, resume_max_decisions=20, max_decisions=20)
            self.assertEqual(result["termination_reason"], "budget_exhausted")
            self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 19})
            self.assertEqual(result["counts"]["agent_gui_actions"], 1)
            self.assertEqual(result["counts"]["takeover_actions"], 1)
            self.assertEqual(len(calls), 20)


if __name__ == "__main__":
    unittest.main()
