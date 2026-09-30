"""PhoneBuddy protocol, request and hidden-takeover memory regression tests."""
from copy import deepcopy
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

from PIL import Image

from tests.paths import PROJECT_ROOT
from resumebench.agents.phonebuddy import (
    APP_PACKAGES, PhoneBuddyAgent, history_entry, map_phonebuddy_action, parse_tool_call,
)
from resumebench.models import api_method_phonebuddy as api


def call(name, **arguments):
    return {"name": name, "arguments": arguments}


def completion(name="click", thought="I see the control.", **arguments):
    return ("<think>" + thought + "</think>\n<tool_call>"
            + json.dumps(call(name, **arguments)) + "</tool_call>")


class PhoneBuddyProtocolTests(unittest.TestCase):
    def test_json_and_checkpoint_xml_parse_the_same_action(self):
        raw = completion(points=[[500, 750]])
        xml = ('I see the control.</think>\n<tool_call>\n<function=click>\n'
               '<parameter=points>[[500, 750]]</parameter>\n</function>\n</tool_call><|im_end|>')
        for text in (raw, xml):
            self.assertEqual(parse_tool_call(text), (call("click", points=[[500, 750]]), "I see the control."))

    def test_reasoning_examples_are_not_executable_actions(self):
        raw = completion(points=[[500, 750]], thought='The example <tool_call>{"name":"wait"}</tool_call> is irrelevant.')
        self.assertEqual(parse_tool_call(raw)[0], call("click", points=[[500, 750]]))

    def test_only_single_complete_strict_call_without_repair(self):
        valid = completion(points=[[1, 2]])
        for raw in (None, "", "plain text", valid + valid, valid + " trailing",
                    '<think>unfinished ' + valid.split('</think>', 1)[1],
                    '<tool_call>{"name":"wait","arguments":{"time":1},}</tool_call>',
                    '<tool_call>{"name":"wait","name":"finish","arguments":{}}</tool_call>',
                    '<tool_call>{"name":"wait","arguments":{"time":NaN}}</tool_call>',
                    '<tool_call>{"name":"wait","arguments":{},"extra":1}</tool_call>',
                    '<tool_call><function=wait><parameter=time>1</parameter><parameter=time>2</parameter></function></tool_call>',
                    '<tool_call><function=wait>junk<parameter=time>1</parameter></function></tool_call>',
                    '<tool_call><function=wait><parameter=time>1</parameter>junk</function></tool_call>',
                    '<tool_call><function=wait><parameter=time>1</function></tool_call>',
                    '<tool_call><function=wait/><parameter=time>1</parameter></tool_call>'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_tool_call(raw)

    def test_xml_string_payload_is_not_json_or_html_unescaped(self):
        text = '<tool_call><function=type><parameter=text>\n  Fish &amp; Chips  \n</parameter></function></tool_call>'
        self.assertEqual(parse_tool_call(text)[0], call("type", text="  Fish &amp; Chips  "))

    def test_normalized_width_mapping_endpoints_midpoints_and_rotation(self):
        cases = [((1080, 2400), [0, 0], [0, 0]), ((1080, 2400), [1000, 1000], [1079, 2399]),
                 ((1080, 2400), [500, 500], [540, 1200]), ((333, 777), [250, 750], [83, 582]),
                 ((2400, 1080), [250, 750], [600, 810]), ((1, 1), [1000, 999], [0, 0]),
                 ((1080, 2400), [500.5, 750.5], [540, 1801])]
        for size, point, expected in cases:
            with self.subTest(size=size, point=point):
                value = call("click", points=[point])
                before = deepcopy(value)
                self.assertEqual(map_phonebuddy_action(value, size), {"action": "tap", "coords": expected})
                self.assertEqual(value, before)

    def test_invalid_points_are_never_clipped_coerced_or_swapped(self):
        for points in (None, [], [1, 2], [[1]], [[1, 2, 3]], [[1, 2], [3, 4]],
                       [[-1, 1]], [[1001, 1]], [[True, 1]], [[1, "1"]],
                       [[float("nan"), 1]], [[1, float("inf")]], [[10**400, 1]]):
            with self.subTest(points=points), self.assertRaises(ValueError):
                map_phonebuddy_action(call("click", points=points), (1080, 2400))
        for size in ((0, 2400), (1080, True), (1080.0, 2400)):
            with self.assertRaises(ValueError):
                map_phonebuddy_action(call("click", points=[[1, 2]]), size)

    def test_native_gestures_keep_millisecond_durations(self):
        for name, action in (("scroll", "swipe"), ("drag", "drag")):
            self.assertEqual(map_phonebuddy_action(call(name, points=[[250, 750], [750, 250]], duration=900), (1080, 2400)),
                             {"action": action, "coords": [270, 1800, 810, 600], "duration_ms": 900})
        self.assertEqual(map_phonebuddy_action(call("long_press", points=[[500, 500]], duration=700), (1080, 2400)),
                         {"action": "long_press", "coords": [540, 1200], "duration_ms": 700})
        self.assertEqual(map_phonebuddy_action(call("double_click", points=[[500, 500]], interval=150), (1080, 2400)),
                         {"action": "double_tap", "coords": [540, 1200], "interval_ms": 150})
        self.assertEqual(map_phonebuddy_action(call("wait", time=750), (1080, 2400)),
                         {"action": "wait", "coords": [], "seconds": 0.75})
        for duration in (0, -1, True, 1.2, "1000", 60_001, 10**400):
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                map_phonebuddy_action(call("wait", time=duration), (1080, 2400))
        with self.assertRaises(ValueError):
            map_phonebuddy_action(call("double_click", points=[[1, 2]], interval=1001), (1080, 2400))

    def test_public_app_aliases_and_package_shell_validation(self):
        self.assertEqual(len(set(APP_PACKAGES.values())), 18)
        for tool, action in (("open_app", "launch_app"), ("close_app", "close_app")):
            for name in ("Clock", "com.google.android.deskclock"):
                self.assertEqual(map_phonebuddy_action(call(tool, package=name), (1080, 2400)),
                                 {"action": action, "coords": [], "package": "com.google.android.deskclock"})
            for name in ("Clock; id", "bad package", "$(id)", "com.example;id", "", None, []):
                with self.subTest(tool=tool, name=name), self.assertRaises(ValueError):
                    map_phonebuddy_action(call(tool, package=name), (1080, 2400))

    def test_buttons_text_and_only_explicit_finish(self):
        expected = {"back": {"action": "back"}, "home": {"action": "home"},
                    "menu": {"action": "keyevent", "key": "APP_SWITCH"},
                    "enter": {"action": "keyevent", "key": "ENTER"}}
        for button, action in expected.items():
            self.assertEqual(map_phonebuddy_action(call("button_press", type=button), (1080, 2400)),
                             {**action, "coords": []})
        self.assertEqual(map_phonebuddy_action(call("type", text="Hello"), (1080, 2400)),
                         {"action": "text", "coords": [], "input_text": "Hello"})
        self.assertEqual(map_phonebuddy_action(call("finish", text="Done"), (1080, 2400)),
                         {"action": "done", "coords": [], "reason": "Done"})
        for value in (call("output", text="An answer"), call("answer", text="An answer"),
                      call("button_press", type="Back"), call("type", text="你好"),
                      call("type", text=""), call("type", text="literal %s"),
                      call("click", points=[[1, 2]], target="guessed"), call("wait"),
                      call("finish", text=3), call("click", coordinate=[1, 2])):
            with self.subTest(value=value), self.assertRaises(ValueError):
                map_phonebuddy_action(value, (1080, 2400))

    def test_released_native_history_field_order_and_app_spelling(self):
        self.assertEqual(history_entry(call("double_click", points=[[1, 2]], interval=100), "thinking"),
                         {"thought": "thinking", "action_str": 'double_click({"points": [[1, 2]]})'})
        self.assertEqual(history_entry(call("long_press", duration=700, points=[[1, 2]]), "")['action_str'],
                         'long_press({"points": [[1, 2]], "duration": 700})')
        self.assertEqual(history_entry(call("open_app", package="Clock"), "")['action_str'],
                         'open_app({"app": "Clock"})')


class PhoneBuddyAgentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.environment = self.directory / ".env"
        self.environment.write_text("")
        self.prompt = self.directory / "prompt.txt"
        self.prompt.write_text("Test-only public tool protocol\n", encoding="utf-8")
        self.client = MagicMock()
        self.factory = MagicMock()
        self.factory.return_value.__enter__.return_value = self.client
        for context in (patch.object(api, "ENV_FILE", self.environment),
                        patch.dict(os.environ, {"PHONEBUDDY_PROMPT_PATH": str(self.prompt)}, clear=True),
                        patch.object(api, "PROMPT_SHA256", hashlib.sha256(self.prompt.read_bytes()).hexdigest()),
                        patch.object(api, "_openai_class", return_value=self.factory)):
            context.start()
            self.addCleanup(context.stop)
        self.screenshot = self.directory / "screenshot.png"
        Image.new("RGB", (1080, 2400), "white").save(self.screenshot)
        self.observation = {"screenshot": str(self.screenshot), "width": 1080, "height": 2400,
                            "xml": "PRIVATE_XML", "takeover": "PRIVATE_TAKEOVER"}
        self.reply(completion(points=[[500, 500]]))

    def reply(self, text, **fields):
        self.client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text, **fields))])

    def decide(self, agent=None, history=None, goal="Open Clock"):
        with patch("sys.stdout", new_callable=io.StringIO):
            return (agent or PhoneBuddyAgent()).decide(self.observation, goal, history or [])

    def test_import_and_descriptor_are_dependency_and_credential_lazy(self):
        code = '''
import builtins
original = builtins.__import__
def guard(name, *args, **kwargs):
    if name in ("openai", "dotenv", "dashscope"):
        raise RuntimeError("Unexpected optional import " + name)
    return original(name, *args, **kwargs)
builtins.__import__ = guard
from resumebench.agents.phonebuddy import PhoneBuddyAgent
assert PhoneBuddyAgent().descriptor["configuration_validated"] is False
'''
        result = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_default_configuration_is_local_secret_free_and_snapshotted(self):
        agent = PhoneBuddyAgent()
        agent.validate()
        self.assertEqual(agent._configuration.model, "PhoneBuddy-4B")
        self.assertEqual(agent._configuration.base_url, "http://127.0.0.1:8001/v1")
        self.assertEqual(agent._configuration.max_tokens, 8192)
        self.assertEqual(agent._configuration.api_key, "EMPTY")
        self.factory.assert_not_called()
        os.environ.update(PHONEBUDDY_MODEL="other", PHONEBUDDY_API_KEY="secret-token")
        agent.validate()
        self.assertEqual(agent.descriptor["model"], "PhoneBuddy-4B")
        self.assertNotIn("secret-token", repr(agent._configuration) + json.dumps(agent.descriptor))

    def test_bad_configuration_and_changed_prompt_fail_before_network(self):
        cases = {"PHONEBUDDY_MODEL": ["", "bad model"],
                 "PHONEBUDDY_BASE_URL": ["ftp://host", "http://secret:token@host", "http://host?secret", "http://host:bad"],
                 "PHONEBUDDY_TIMEOUT_SECONDS": ["0", "-1", "NaN", "inf", "invalid"],
                 "PHONEBUDDY_MAX_TOKENS": ["0", "-1", "1.1", "invalid"]}
        for name, values in cases.items():
            for value in values:
                with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                    with self.assertRaises(ValueError) as error:
                        api.validate_configuration()
                    self.assertNotIn("secret", str(error.exception))
        agent = PhoneBuddyAgent()
        agent.validate()
        self.prompt.write_text("Changed")
        with self.assertRaisesRegex(ValueError, "pinned upstream"):
            self.decide(agent)
        self.factory.assert_not_called()

    def test_native_prompt_original_dimension_jpeg_generation_and_audit(self):
        os.environ["PHONEBUDDY_API_KEY"] = "test-secret"
        agent = PhoneBuddyAgent()
        with patch("sys.stdout", new_callable=io.StringIO) as stdout:
            decision = agent.decide(self.observation, "Open Clock", [])
        self.assertEqual(decision["coords"], [540, 1200])
        self.assertIn("<tool_call>", stdout.getvalue())
        self.assertNotIn("test-secret", stdout.getvalue())
        self.factory.assert_called_once_with(api_key="test-secret", base_url=api.DEFAULT_BASE_URL,
                                            timeout=api.DEFAULT_TIMEOUT_SECONDS, max_retries=0)
        payload = self.client.chat.completions.create.call_args.kwargs
        self.assertEqual(payload["max_completion_tokens"], 8192)
        self.assertEqual((payload["temperature"], payload["top_p"]), (0.0, 1.0))
        self.assertEqual(payload["extra_body"], {"top_k": -1, "repetition_penalty": 1.0,
                                               "skip_special_tokens": False,
                                               "chat_template_kwargs": {"enable_thinking": True}})
        self.assertEqual(payload["messages"][0], {"role": "system", "content": ""})
        content = payload["messages"][1]["content"]
        self.assertEqual(content[0]["text"], self.prompt.read_text())
        self.assertEqual(content[2]["text"], "# Instruction\nOpen Clock")
        self.assertNotIn("PRIVATE_", json.dumps(payload))
        image = Image.open(io.BytesIO(base64.b64decode(content[1]["image_url"]["url"].split(",", 1)[1])))
        self.assertEqual((image.size, image.format), ((1080, 2400), "JPEG"))
        audit = json.loads((self.directory / "phonebuddy_coordinates.json").read_text())
        self.assertEqual(audit["mapped_decision"], decision)
        self.assertEqual(audit["native_history"], [])
        self.assertTrue(audit["validation"]["valid"])
        self.assertNotIn("test-secret", json.dumps(audit))

    def test_full_own_history_survives_runner_truncation_and_hidden_takeover(self):
        agent = PhoneBuddyAgent()
        own = []
        for index in range(7):
            self.reply(completion(points=[[10 + index, 20]], thought=f"Own thought {index}"))
            decision = self.decide(agent, own[-5:])
            own.append(decision)
        # The runner supplies exactly the same own history after user takeover;
        # extra XML/private fields in a future record must never reach the model.
        injected = [{**item, "takeover": "PRIVATE_USER_STEPS", "xml": "PRIVATE_OLD_XML"} for item in own[-5:]]
        self.decide(agent, injected)
        text = self.client.chat.completions.create.call_args.kwargs["messages"][1]["content"][2]["text"]
        self.assertIn("- Step 7:", text)
        self.assertIn("Own thought 0", text)
        self.assertIn('click({"points": [[10, 20]]})', text)
        self.assertNotIn("PRIVATE_", text)
        self.assertNotIn('"coords"', text)

    def test_invalid_decisions_do_not_pollute_context_and_same_goal_task_resets(self):
        agent = PhoneBuddyAgent()
        self.reply("invalid first decision")
        self.assertIsNone(self.decide(agent))
        self.reply(completion(points=[[100, 200]], thought="old task"))
        own = self.decide(agent)
        self.reply("invalid middle decision")
        self.assertIsNone(self.decide(agent, [own]))
        self.reply(completion(points=[[300, 400]], thought="continuation"))
        self.decide(agent, [own])
        text = self.client.chat.completions.create.call_args.kwargs["messages"][1]["content"][2]["text"]
        self.assertIn("old task", text)
        self.assertNotIn("invalid", text)
        self.assertNotIn("Step 2", text)
        self.decide(agent, [])
        text = self.client.chat.completions.create.call_args.kwargs["messages"][1]["content"][2]["text"]
        self.assertNotIn("History", text)
        config = agent._configuration
        agent.reset()
        self.assertEqual(agent._context, [])
        self.assertIs(agent._configuration, config)

    def test_invalid_replies_return_none_and_preserve_failure_audit(self):
        self.reply(completion(points=[[1001, 0]]))
        self.assertIsNone(self.decide())
        audit = json.loads((self.directory / "phonebuddy_coordinates.json").read_text())
        self.assertFalse(audit["validation"]["valid"])
        self.assertEqual(audit["raw_response"]["arguments"]["points"], [[1001, 0]])
        self.assertIsNone(audit["mapped_decision"])
        self.assertEqual(self.client.chat.completions.create.call_count, 1)

    def test_split_reasoning_and_reasoning_only_server_compatibility(self):
        raw = '<tool_call>{"name":"finish","arguments":{"text":"Done"}}</tool_call>'
        self.reply(raw, reasoning_content="I have finished.")
        self.assertEqual(self.decide()["action"], "done")
        self.reply(None, reasoning=completion(points=[[1, 2]]))
        self.assertEqual(self.decide()["action"], "tap")
        self.reply(raw, reasoning_content='An example <tool_call>{}</tool_call> is not my action.')
        self.assertEqual(self.decide()["action"], "done")
        self.reply(raw, reasoning="Conflicting", reasoning_content="Other")
        with self.assertRaisesRegex(RuntimeError, "conflicting reasoning"):
            self.decide()

    def test_request_errors_never_echo_secret_or_retry(self):
        self.client.chat.completions.create.side_effect = RuntimeError("secret-token image-base64")
        with self.assertRaises(RuntimeError) as error:
            self.decide()
        self.assertEqual(str(error.exception), "PhoneBuddy request failed (RuntimeError)")
        self.assertEqual(self.client.chat.completions.create.call_count, 1)

    def test_wrong_image_dimensions_or_format_fail_before_model_call(self):
        Image.new("RGB", (10, 20), "white").save(self.screenshot)
        with self.assertRaisesRegex(ValueError, "original public PNG"):
            self.decide()
        self.factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
