"""Offline GUI-Owl protocol, native history, privacy and transport regressions."""
from copy import deepcopy
from datetime import datetime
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
from resumebench.agents.gui_owl import GUIOwlAgent, map_mobile_use_action, parse_tool_call
from resumebench.models import api_method_gui_owl as api


def call(action="click", **arguments):
    return {"name": "mobile_use", "arguments": {"action": action, **arguments}}


def completion(action="click", target="Tap the visible control.", **arguments):
    return "Action: " + target + "\n<tool_call>" + json.dumps(call(action, **arguments)) + "</tool_call>"


def image_blocks(messages):
    return [part["image_url"]["url"] for message in messages for part in message["content"]
            if part["type"] == "image_url"]


class GUIOwlProtocolTests(unittest.TestCase):
    def test_native_action_layout_and_exactly_one_call(self):
        native = completion(coordinate=[500, 750])
        self.assertEqual(parse_tool_call(native), (call(coordinate=[500, 750]), "Tap the visible control."))
        invalid = (None, "", "Finished", native + native, native + " trailing",
                   native.replace("Action:", "Thought:"), native.split("\n", 1)[1],
                   'Action: Tap.\n<tool_call>{"name":"mobile_use","arguments":{"action":"click","coordinate":[1,2]},}</tool_call>',
                   'Action: Wait.\n<tool_call>{"name":"mobile_use","name":"mobile_use","arguments":{"action":"wait","time":1}}</tool_call>',
                   'Action: Wait.\n<tool_call>{"name":"mobile_use","arguments":{"action":"wait","time":NaN}}</tool_call>',
                   'Action: Wait.\n<tool_call>{"name":"mobile_use","arguments":{"action":"wait","time":1e999}}</tool_call>',
                   'Action: Wait.\n<tool_call><function=mobile_use><parameter=action>wait</parameter></function></tool_call>',
                   'Action: Wait.\n```json\n<tool_call>{"name":"mobile_use","arguments":{"action":"wait","time":1}}</tool_call>\n```',
                   'Action: Wait.\n<tool_call>[{"name":"mobile_use","arguments":{}}]</tool_call>',
                   'Action: Wait.\n<tool_call>{"name":"mobile_use","arguments":{},"extra":1}</tool_call>')
        for value in invalid:
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse_tool_call(value)

    def test_native_1000_scaling_and_explicit_endpoint_mapping(self):
        cases = [((1080, 2400), [0, 0], [0, 0]), ((1080, 2400), [1000, 1000], [1079, 2399]),
                 ((1080, 2400), [500, 500], [540, 1200]), ((333, 777), [250, 750], [83, 582]),
                 ((2400, 1080), [250, 750], [600, 810]), ((1, 1), [1000, 999], [0, 0]),
                 ((1080, 2400), [500.5, 750.5], [540, 1801])]
        for size, coordinates, expected in cases:
            value = call(coordinate=coordinates)
            before = deepcopy(value)
            with self.subTest(size=size, coordinates=coordinates):
                self.assertEqual(map_mobile_use_action(value, size), {"action": "tap", "coords": expected})
                self.assertEqual(value, before)

    def test_bad_coordinates_are_not_repaired_or_coerced(self):
        for point in (None, [], [1], [1, 2, 3], [True, 1], ["1", 2], [-1, 2], [1001, 2],
                      [float("nan"), 1], [1, float("inf")], [10**400, 1]):
            with self.subTest(point=point), self.assertRaises(ValueError):
                map_mobile_use_action(call(coordinate=point), (1080, 2400))
        for size in ((0, 2400), (1080, True), (1080.0, 2400)):
            with self.assertRaises(ValueError):
                map_mobile_use_action(call(coordinate=[1, 2]), size)

    def test_native_actions_preserve_duration_units_and_failure(self):
        self.assertEqual(map_mobile_use_action(call("long_press", coordinate=[500, 750], time=1.25), (1080, 2400)),
                         {"action": "long_press", "coords": [540, 1800], "duration_ms": 1250})
        self.assertEqual(map_mobile_use_action(call("swipe", coordinate=[500, 750], coordinate2=[500, 250]), (1080, 2400)),
                         {"action": "swipe", "coords": [540, 1800, 540, 600], "duration_ms": 800})
        self.assertEqual(map_mobile_use_action(call("wait", time=1.25), (1080, 2400)),
                         {"action": "wait", "coords": [], "seconds": 1.25})
        for status, result in (("success", "done"), ("failure", "fail")):
            self.assertEqual(map_mobile_use_action(call("terminate", status=status), (1080, 2400)),
                             {"action": result, "coords": []})
        for value in (0, -1, True, "1", float("nan"), float("inf"), 10**400):
            with self.subTest(value=value), self.assertRaises(ValueError):
                map_mobile_use_action(call("wait", time=value), (1080, 2400))
        for value in (0.00001, 1e308):
            with self.subTest(value=value), self.assertRaises(ValueError):
                map_mobile_use_action(call("long_press", coordinate=[1, 2], time=value), (1080, 2400))

    def test_buttons_and_deterministic_public_app_names(self):
        for button, action in (("Back", {"action": "back"}), ("Home", {"action": "home"}),
                               ("Menu", {"action": "keyevent", "key": "APP_SWITCH"}),
                               ("Enter", {"action": "keyevent", "key": "ENTER"})):
            self.assertEqual(map_mobile_use_action(call("system_button", button=button), (1080, 2400)),
                             {**action, "coords": []})
        for name in ("Clock", "Google Clock", "com.google.android.deskclock"):
            self.assertEqual(map_mobile_use_action(call("open", text=name), (1080, 2400)),
                             {"action": "launch_app", "coords": [], "package": "com.google.android.deskclock"})
        self.assertEqual(map_mobile_use_action(call("type", text="Hello"), (1080, 2400)),
                         {"action": "text", "coords": [], "input_text": "Hello"})
        for name in ("Clock; id", "bad package", "$(id)", "", None, [], "browser"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                map_mobile_use_action(call("open", text=name), (1080, 2400))

    def test_unsupported_tools_and_wrong_parameters_fail_explicitly(self):
        for action in (call("key", text="not_an_android_key"), call("interact", text="Help"),
                       call("drag", coordinate=[1, 2], coordinate2=[3, 4]),
                       {"name": "mobile_drag", "arguments": {"coordinate": [1, 2], "coordinate2": [3, 4]}},
                       call("click", coordinate=[1, 2], text="extra"), call("wait"),
                       call("system_button", button="back"), call("terminate", status="done"),
                       call("terminate", status=True), call("type", text=""), call("type", text="你好"),
                       call("type", text="literal %s")):
            with self.subTest(action=action), self.assertRaises(ValueError):
                map_mobile_use_action(action, (1080, 2400))

    def test_native_keys_preserve_android_meaning_without_shell_or_macros(self):
        for value, key in (("clear", "CLEAR"), ("KEYCODE_DEL", "DEL"), ("67", "DEL"),
                           ("volume_up", "VOLUME_UP"), ("power", "POWER"),
                           ("camera", "CAMERA"), ("KEYCODE_0", "KEYCODE_0")):
            with self.subTest(value=value):
                self.assertEqual(map_mobile_use_action(call("key", text=value), (1080, 2400)),
                                 {"action": "keyevent", "coords": [], "key": key})
        for value in ("clear;id", "--longpress DEL", "CTRL+A", "67 67", "289", "-1", True, ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                map_mobile_use_action(call("key", text=value), (1080, 2400))

    def test_pinned_prompt_provenance_is_exact_and_contains_no_local_drag(self):
        prompt = api.system_prompt()
        metadata = json.loads(api.PROMPT_FILE.with_name("gui_owl_source.json").read_text())
        self.assertEqual(hashlib.sha256(prompt.encode()).hexdigest(), api.PROMPT_SHA256)
        self.assertEqual(metadata["prompt_sha256"], api.PROMPT_SHA256)
        self.assertEqual(metadata["commit"], api.UPSTREAM_COMMIT)
        self.assertEqual(metadata["checkpoint_revision"], api.MODEL_REVISION)
        self.assertEqual(hashlib.sha256(api.PROMPT_FILE.with_name("GUI_OWL_LICENSE").read_bytes()).hexdigest(),
                         metadata["license_sha256"])
        self.assertFalse(prompt.endswith("\n"))
        self.assertIn("1000x1000", prompt)
        self.assertIn('"interact"', prompt)
        self.assertNotIn("mobile_drag", prompt)
        self.assertNotIn("ResumeBench", prompt)


class GUIOwlAgentTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.environment = self.directory / ".env"
        self.environment.write_text("")
        self.client = MagicMock()
        self.factory = MagicMock()
        self.factory.return_value.__enter__.return_value = self.client
        for context in (patch.object(api, "ENV_FILE", self.environment), patch.dict(os.environ, {}, clear=True),
                        patch.object(api, "_openai_class", return_value=self.factory)):
            context.start()
            self.addCleanup(context.stop)
        self.screenshot = self.directory / "screenshot.png"
        Image.new("RGB", (1080, 2400), "white").save(self.screenshot)
        self.observation = {"screenshot": str(self.screenshot), "width": 1080, "height": 2400,
                            "xml": "PRIVATE_XML", "takeover": "PRIVATE_TAKEOVER", "checks": "PRIVATE_CHECKS"}
        self.reply(completion(coordinate=[500, 500]))

    def reply(self, value, **fields):
        self.client.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=value, **fields))])

    def decide(self, agent=None, history=None, goal="Open Clock"):
        with patch("sys.stdout", new_callable=io.StringIO):
            return (agent or GUIOwlAgent()).decide(self.observation, goal, history or [])

    def payload(self):
        return self.client.chat.completions.create.call_args.kwargs

    def test_import_descriptor_lazy_without_optional_dependencies(self):
        code = '''
import builtins
original = builtins.__import__
def guard(name, *args, **kwargs):
    if name in ("openai", "dotenv", "dashscope", "qwen_vl_utils", "PIL"):
        raise RuntimeError("Unexpected optional import " + name)
    return original(name, *args, **kwargs)
builtins.__import__ = guard
from resumebench.agents.gui_owl import GUIOwlAgent
assert GUIOwlAgent().descriptor["configuration_validated"] is False
'''
        result = subprocess.run([sys.executable, "-c", code], cwd=PROJECT_ROOT,
                                capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_local_configuration_defaults_snapshotted_without_secret_descriptor(self):
        agent = GUIOwlAgent()
        agent.validate()
        self.assertEqual(agent._configuration.model, "GUI-Owl-1.5-4B-Instruct")
        self.assertEqual(agent._configuration.base_url, "http://127.0.0.1:8002/v1")
        self.assertEqual(agent._configuration.timeout_seconds, 180)
        self.assertEqual(agent._configuration.max_tokens, 2048)
        self.assertEqual(agent._configuration.api_key, "EMPTY")
        self.factory.assert_not_called()
        os.environ.update(GUI_OWL_MODEL="other", GUI_OWL_API_KEY="secret-token")
        agent.validate()
        self.assertEqual(agent.descriptor["model"], "GUI-Owl-1.5-4B-Instruct")
        self.assertNotIn("secret-token", repr(agent._configuration) + json.dumps(agent.descriptor))
        self.assertFalse(agent.descriptor["drag_enabled"])
        self.assertEqual(agent.descriptor["history_image_limit"], 5)

    def test_bad_configuration_or_modified_prompt_never_calls_service(self):
        values = {"GUI_OWL_MODEL": ["", "bad model"],
                  "GUI_OWL_BASE_URL": ["ftp://host", "http://secret:token@host", "http://host?secret", "http://host:bad"],
                  "GUI_OWL_TIMEOUT_SECONDS": ["0", "-1", "NaN", "inf", "invalid"],
                  "GUI_OWL_MAX_TOKENS": ["0", "-1", "1.1", "invalid"]}
        for name, invalid in values.items():
            for value in invalid:
                with self.subTest(name=name, value=value), patch.dict(os.environ, {name: value}):
                    with self.assertRaises(ValueError) as error:
                        api.validate_configuration()
                    self.assertNotIn("secret", str(error.exception))
        agent = GUIOwlAgent()
        agent.validate()
        changed = self.directory / "changed.txt"
        changed.write_text("Changed")
        with patch.object(api, "PROMPT_FILE", changed), self.assertRaisesRegex(ValueError, "pinned upstream"):
            self.decide(agent)
        self.factory.assert_not_called()

    def test_native_prompt_resize_request_and_sanitized_audit(self):
        os.environ["GUI_OWL_API_KEY"] = "secret-token"
        self.reply(completion(coordinate=[500, 500], target="Tap. secret-token data:image/png;base64,QUJD"))
        with patch("sys.stdout", new_callable=io.StringIO) as stdout:
            decision = GUIOwlAgent().decide(self.observation, "Open Clock", [])
        self.assertEqual(decision["coords"], [540, 1200])
        self.assertIn("<tool_call>", stdout.getvalue())
        self.assertNotIn("secret-token", stdout.getvalue())
        self.assertNotIn("QUJD", stdout.getvalue())
        self.factory.assert_called_once_with(api_key="secret-token", base_url=api.DEFAULT_BASE_URL,
                                            timeout=180.0, max_retries=0)
        payload = self.payload()
        self.assertEqual((payload["max_tokens"], payload["temperature"], payload["top_p"]), (2048, 0.6, 0.95))
        self.assertEqual(payload["extra_body"], {"top_k": 40})
        self.assertFalse(payload["stream"])
        self.assertEqual(payload["messages"][0]["content"], [{"type": "text", "text": api.system_prompt()}])
        self.assertNotIn("PRIVATE_", json.dumps(payload))
        encoded = image_blocks(payload["messages"])[0]
        image = Image.open(io.BytesIO(base64.b64decode(encoded.split(",", 1)[1])))
        self.assertEqual((image.size, image.format), ((1092, 2408), "PNG"))
        audit_text = (self.directory / "gui_owl_coordinates.json").read_text()
        audit = json.loads(audit_text)
        self.assertTrue(audit["validation"]["valid"])
        self.assertEqual(audit["request_image_size"], [1092, 2408])
        self.assertEqual(audit["original_size"], [1080, 2400])
        self.assertEqual(audit["native_history"], [])
        self.assertNotIn("secret-token", audit_text)
        self.assertNotIn("QUJD", audit_text)
        self.assertNotIn("data:image", audit_text)

    def test_native_date_and_older_summary_message_layout(self):
        image = api.encode_screenshot(self.screenshot)
        history = [{"output": completion("wait", target=f"Own action {index}.", time=1), "image": image}
                   for index in range(6)]
        messages = api.build_messages(image, "Open Clock", history, today=datetime(2026, 9, 26))
        self.assertEqual([m["role"] for m in messages],
                         ["system", "user", "assistant", "user", "assistant", "user", "assistant", "user", "assistant", "user"])
        self.assertEqual(messages[1]["content"][0]["text"],
                         "Please generate the next move according to the UI screenshot, instruction and previous actions.\n\n"
                         "Instruction: Today's date is: 2026-09-26 Saturday.Open Clock\n\n"
                         "Previous actions:\nStep 1: Own action 0.\nStep 2: Own action 1.")
        self.assertEqual(messages[2]["content"][0]["text"], history[2]["output"])
        self.assertEqual(len(image_blocks(messages)), 5)
        self.assertEqual(len(messages[-1]["content"]), 1)

    def test_full_own_history_and_fresh_image_survive_hidden_takeover(self):
        agent = GUIOwlAgent()
        own = []
        for index in range(7):
            Image.new("RGB", (1080, 2400), (index * 20, 0, 0)).save(self.screenshot)
            self.reply(completion(coordinate=[index + 10, 20], target=f"Own action {index}."))
            own.append(self.decide(agent, own[-5:]))
        old_images = [entry["image"].url for entry in agent._context[-4:]]
        Image.new("RGB", (1080, 2400), "blue").save(self.screenshot)
        private_history = [{**record, "xml": "PRIVATE_OLD_XML", "takeover": "PRIVATE_USER_ACTION"} for record in own[-5:]]
        self.decide(agent, private_history)
        messages = self.payload()["messages"]
        self.assertEqual(image_blocks(messages)[:4], old_images)
        self.assertNotIn(image_blocks(messages)[-1], old_images)
        self.assertIn("Step 3: Own action 2.", messages[1]["content"][0]["text"])
        self.assertNotIn("PRIVATE_", json.dumps(messages))
        self.assertEqual(sum(item["image"] is not None for item in agent._context), 4)
        audit_text = (self.directory / "gui_owl_coordinates.json").read_text()
        self.assertEqual(len(json.loads(audit_text)["native_history"]), 7)
        self.assertNotIn("data:image", audit_text)

    def test_invalid_decisions_do_not_enter_memory_and_tasks_reset(self):
        agent = GUIOwlAgent()
        own = self.decide(agent)
        self.reply(completion(coordinate=[1001, 0]))
        self.assertIsNone(self.decide(agent, [own]))
        self.assertEqual(len(agent._context), 1)
        audit = json.loads((self.directory / "gui_owl_coordinates.json").read_text())
        self.assertFalse(audit["validation"]["valid"])
        self.assertEqual(audit["raw_response"]["arguments"]["coordinate"], [1001, 0])
        self.assertIsNone(audit["mapped_decision"])
        self.reply(completion("wait", target="New task action.", time=1))
        self.decide(agent, [])
        self.assertEqual(len(image_blocks(self.payload()["messages"])), 1)
        self.assertEqual(len(agent._context), 1)
        self.decide(agent, [own], goal="Different task")
        self.assertEqual(len(image_blocks(self.payload()["messages"])), 1)
        configuration = agent._configuration
        agent.reset()
        self.assertEqual(agent._context, [])
        self.assertIsNone(agent._goal)
        self.assertIs(agent._configuration, configuration)

    def test_unsupported_calls_are_logged_without_extra_request(self):
        for kind in ("interact", "key"):
            with self.subTest(kind=kind):
                self.reply(completion(kind, text="Unsupported"))
                count = self.client.chat.completions.create.call_count
                self.assertIsNone(self.decide())
                self.assertEqual(self.client.chat.completions.create.call_count, count + 1)
                audit = json.loads((self.directory / "gui_owl_coordinates.json").read_text())
                self.assertIn("unsupported", audit["validation"]["reason"])
                self.assertEqual(audit["raw_response"]["arguments"]["action"], kind)
        self.reply(completion("terminate", status="failure"))
        self.assertEqual(self.decide()["action"], "fail")

    def test_request_error_is_sanitized_without_retry(self):
        error = RuntimeError("secret-token image-base64")
        error.status_code = 503
        self.client.chat.completions.create.side_effect = error
        with self.assertRaisesRegex(RuntimeError, r"^GUI-Owl request failed \(RuntimeError, HTTP 503\)$"):
            self.decide()
        self.assertEqual(self.client.chat.completions.create.call_count, 1)

    def test_wrong_image_or_server_shape_never_becomes_action(self):
        Image.new("RGB", (10, 20), "white").save(self.screenshot)
        with self.assertRaisesRegex(ValueError, "original public PNG"):
            self.decide()
        self.factory.assert_not_called()
        Image.new("RGB", (1080, 2400), "white").save(self.screenshot)
        self.reply([{"text": "bad"}])
        with self.assertRaisesRegex(RuntimeError, "content must be text"):
            self.decide()
        self.reply(completion(coordinate=[1, 2]), tool_calls=[{"function": "hidden"}])
        with self.assertRaisesRegex(RuntimeError, "not API tool_calls"):
            self.decide()


if __name__ == "__main__":
    unittest.main()
