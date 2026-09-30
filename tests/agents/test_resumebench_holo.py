"""Offline Holo protocol, Android mapping, own-history and privacy contracts."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from PIL import Image

from resumebench.agents.holo import HoloAgent, map_holo_action, parse_completion, parse_tool_call
from resumebench.models import api_method_holo as api


def call(name="click", **arguments):
    return {"name": name, "arguments": arguments or ({"element": "Continue", "x": 500, "y": 750} if name == "click" else {})}


def completion(name="click", *, reasoning="", content="", **arguments):
    native = call(name, **arguments)
    parameters = "\n".join(f"<parameter={key}>{value if isinstance(value, str) else json.dumps(value)}</parameter>"
                           for key, value in native["arguments"].items())
    return (reasoning + "</think>\n" if reasoning else "") + content + (
        f"<tool_call>\n<function={name}>\n{parameters}\n</function>\n</tool_call>")


def image_urls(messages):
    return [part["image_url"]["url"] for message in messages if isinstance(message["content"], list)
            for part in message["content"] if part["type"] == "image_url"]


class HoloProtocolTests(unittest.TestCase):
    def test_native_xml_and_generation_prefix_reasoning(self):
        native = completion()
        for prefix in ("", "<think>consider the target</think>\n", "consider the target</think>\n"):
            with self.subTest(prefix=prefix):
                result = parse_completion(prefix + native + "<|im_end|>")
                self.assertEqual(result.call, call())
                self.assertEqual(result.content, "")
                self.assertEqual(result.reasoning, "consider the target" if prefix else "")
        result = parse_completion(completion(reasoning="Private thought", content="Remember this visible fact.\n"))
        self.assertEqual(result.content, "Remember this visible fact.")
        self.assertEqual(result.reasoning, "Private thought")

    def test_reasoning_tool_examples_are_never_executable(self):
        result = parse_completion("<think>Example " + completion() + "</think>" + completion("back"))
        self.assertEqual(result.call, call("back"))
        self.assertIsNone(parse_completion("<think>" + completion() + "</think>").call)

    def test_one_call_strict_envelope_no_repairs(self):
        native = completion()
        bad = (None, native + native, native + " prose", native[:-6],
               native.replace("<parameter=y>", "<parameter=x>"),
               "<think>" + native, "text<think>x</think>" + native,
               "x</think></think>" + native, "<think><think>x</think>" + native,
               "<tool_call>{\"name\":\"back\",\"arguments\":{}}</tool_call>",
               "<tool_call><function=back></function></tool_call><tool_call>",
               native.replace("</parameter>", "</parameter>unexpected", 1))
        for text in bad:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_completion(text)

    def test_structured_calls_and_duplicate_json_keys(self):
        function = call()
        native = {"id": "call_source", "type": "function", "function": function}
        for arguments in (function["arguments"], json.dumps(function["arguments"])):
            value = deepcopy(native)
            value["function"]["arguments"] = arguments
            parsed = parse_completion(api.Completion("Visible fact.", [value], "private reasoning"))
            self.assertEqual(parsed.call, function)
            self.assertEqual(parsed.content, "Visible fact.")
        for arguments in ('{"x":1,"x":2}', '{"seconds":NaN}', '{"seconds":1e999}', "[]"):
            value = deepcopy(native)
            value["function"]["arguments"] = arguments
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                parse_completion(api.Completion("", [value]))
        for value in (api.Completion("", [native, native]), api.Completion(completion(), [native])):
            with self.assertRaises(ValueError):
                parse_completion(value)

    def test_plaintext_is_nonterminal_noop_not_done(self):
        parsed = parse_completion("Task complete.")
        self.assertIsNone(parsed.call)
        self.assertEqual(parsed.content, "Task complete.")
        with self.assertRaises(ValueError):
            parse_tool_call("Task complete.")

    def test_xml_literal_text_preserves_whitespace_quotes_tags_and_entities(self):
        for text in ("  alpha beta  ", 'x "quoted" &amp; y', "<tool_call></tool_call>", "line one\nline two"):
            parsed = parse_completion(completion("type", text=text))
            self.assertEqual(parsed.call["arguments"]["text"], text)
        with self.assertRaises(ValueError):
            parse_completion(completion("type", text="literal </parameter> suffix"))

    def test_integer_coordinate_mapping_original_size_and_endpoints(self):
        cases = [((1080, 2400), (0, 0), [0, 0]), ((1080, 2400), (500, 750), [540, 1800]),
                 ((1080, 2400), (1000, 1000), [1079, 2399]), ((333, 777), (250, 750), [83, 582]),
                 ((2400, 1080), (250, 750), [600, 810]), ((1, 1), (1000, 999), [0, 0])]
        for size, (x, y), expected in cases:
            value = call(element="button", x=x, y=y)
            saved = deepcopy(value)
            self.assertEqual(map_holo_action(value, size), {"action": "tap", "coords": expected, "target": "button"})
            self.assertEqual(value, saved)

    def test_coordinates_never_coerced_repaired_or_guessed(self):
        for value in (True, "500", 500.0, -1, 1001, float("nan"), float("inf"), None, 10**400):
            with self.subTest(value=value), self.assertRaises(ValueError):
                map_holo_action(call(element="button", x=value, y=500), (1080, 2400))
        for text in ("500.0", "true", '"500"', "NaN", "1e999"):
            with self.subTest(text=text), self.assertRaises(ValueError):
                native, _ = parse_tool_call(completion().replace("<parameter=x>500", "<parameter=x>" + text))
                map_holo_action(native, (1080, 2400))

    def test_all_native_and_local_android_actions(self):
        cases = [
            (call("type", text="  notes  "), {"action": "text", "coords": [], "input_text": "  notes  "}),
            (call("answer", content="Unable to finish."), {"action": "done", "coords": [], "reason": "Unable to finish."}),
            (call("long_press", element="card", x=500, y=500, duration_ms=1250),
             {"action": "long_press", "coords": [540, 1200], "target": "card", "duration_ms": 1250}),
            (call("swipe", x1=500, y1=750, x2=500, y2=250, duration_ms=600),
             {"action": "swipe", "coords": [540, 1800, 540, 600], "duration_ms": 600}),
            (call("drag", x1=500, y1=750, x2=500, y2=250, duration_ms=600, hold_ms=800),
             {"action": "drag", "coords": [540, 1800, 540, 600], "duration_ms": 600, "hold_ms": 800}),
            (call("scroll", direction="down"), {"action": "swipe", "coords": [540, 1800, 540, 600], "duration_ms": 500}),
            (call("scroll", direction="up"), {"action": "swipe", "coords": [540, 600, 540, 1800], "duration_ms": 500}),
            (call("back"), {"action": "back", "coords": []}), (call("home"), {"action": "home", "coords": []}),
            (call("press_key", key="ENTER"), {"action": "keyevent", "coords": [], "key": "ENTER"}),
            (call("press_key", key="APP_SWITCH"), {"action": "keyevent", "coords": [], "key": "APP_SWITCH"}),
            (call("open_app", package="Clock"), {"action": "launch_app", "coords": [], "package": "com.google.android.deskclock"}),
            (call("wait", seconds=1.5), {"action": "wait", "coords": [], "seconds": 1.5}),
        ]
        for native, expected in cases:
            with self.subTest(native=native):
                self.assertEqual(map_holo_action(native, (1080, 2400)), expected)

    def test_invalid_fields_units_text_and_tools_fail(self):
        invalid = [call("goto", url="https://example.org"), call("type", text="ok", press_enter=True),
                   call("click", x=1, y=2), call("click", element=1, x=1, y=2),
                   call("press_key", key="POWER"), call("scroll", direction="left"),
                   call("open_app", package="private guessed app"), call("answer", content=None),
                   call("drag", x1=1, y1=1, x2=1, y2=1, duration_ms=500, hold_ms=500)]
        invalid += [call("wait", seconds=n) for n in (0, -1, 31, True, "1", float("inf"), 10**400)]
        invalid += [call("long_press", element="button", x=1, y=2, duration_ms=n)
                    for n in (0, -1, 10001, 1.5, True, "500")]
        invalid += [call("type", text=text) for text in ("", "line\nbreak", "中文", "%s")]
        for native in invalid:
            with self.subTest(native=native), self.assertRaises(ValueError):
                map_holo_action(native, (1080, 2400))


class HoloHistoryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = self.directory / "screenshot.png"
        Image.new("RGB", (108, 240), "red").save(self.path)
        self.observation = {"screenshot": str(self.path), "width": 108, "height": 240,
                            "xml": "PRIVATE_XML", "takeover": "PRIVATE_TAKEOVER"}
        self.requests = []
        self.reply = completion()

        def request(path, goal, **kwargs):
            self.requests.append({"messages": api.build_messages(kwargs["current_image"], goal, kwargs["history"]), **kwargs})
            return self.reply

        self.agent = HoloAgent(configuration=api.HoloConfiguration(), requester=request)

    def decide(self, history=None, goal="Open Clock."):
        return self.agent.decide(self.observation, goal, [] if history is None else history)

    def test_prompt_and_schema_are_pinned_assets(self):
        self.assertEqual(hashlib.sha256(api.PROMPT_FILE.read_bytes()).hexdigest(), api.PROMPT_SHA256)
        self.assertEqual(hashlib.sha256(api.TOOLS_FILE.read_bytes()).hexdigest(), api.TOOLS_SHA256)
        source = json.loads(api.PROMPT_FILE.with_name("holo_source.json").read_text())
        self.assertEqual(source["files"][api.TOOLS_FILE.name], api.TOOLS_SHA256)
        names = {tool["function"]["name"] for tool in api.tools_schema()}
        self.assertEqual(names, {"click", "type", "scroll", "answer", "long_press", "swipe", "drag",
                                 "back", "home", "press_key", "open_app", "wait"})

    def test_original_png_snapshot_is_immutable(self):
        first = api.encode_screenshot(self.path, expected_size=(108, 240))
        old_url = first.url
        Image.new("RGB", (108, 240), "blue").save(self.path)
        second = api.encode_screenshot(self.path)
        self.assertEqual(first.url, old_url)
        self.assertNotEqual(first.url, second.url)
        self.assertEqual(first.request_size, (108, 240))
        with self.assertRaises(ValueError):
            api.encode_screenshot(self.path, expected_size=(240, 108))

    def test_all_own_text_two_prior_images_no_reasoning_or_private_fields(self):
        for index in range(7):
            Image.new("RGB", (108, 240), (index * 30, 10, 20)).save(self.path)
            self.reply = completion(reasoning=f"SECRET_REASONING_{index}", content=f"Visible fact {index}.\n")
            self.decide([{"xml": "PRIVATE_HISTORY_XML", "takeover": "PRIVATE_USER_ACTION", "score": "PRIVATE_SCORE"}])
        messages = self.requests[-1]["messages"]
        self.assertEqual(messages[0], {"role": "system", "content": api.system_prompt()})
        self.assertEqual(messages[1], {"role": "user", "content": "Open Clock."})
        self.assertEqual(len(image_urls(messages)), 3)
        self.assertEqual(sum(m["role"] == "tool" for m in messages), 6)
        self.assertIn("Visible fact 0.", json.dumps(messages))
        self.assertNotIn("SECRET_REASONING", json.dumps(messages))
        self.assertNotIn("PRIVATE_", json.dumps(messages))
        self.assertEqual(sum(item["image"] is not None for item in self.agent._context), 2)
        evicted = [m for m in messages if m["role"] == "user" and "[screenshot evicted]" in str(m["content"])]
        self.assertEqual(len(evicted), 4)
        self.assertEqual(evicted[0]["content"][0]["text"], "<observation>")
        self.assertEqual(evicted[0]["content"][-1]["text"], "</observation>")
        for assistant in (m for m in messages if m["role"] == "assistant"):
            self.assertIsInstance(assistant["tool_calls"][0]["function"]["arguments"], dict)

    def test_noop_preserved_with_empty_runner_history_and_reset_is_explicit(self):
        self.reply = "Visible first fact."
        self.assertIsNone(self.decide([]))
        self.reply = "Visible second fact."
        self.assertIsNone(self.decide([]))
        self.assertEqual(len(self.agent._context), 2)
        self.assertIn("Visible first fact.", json.dumps(self.requests[-1]["messages"]))
        audit = json.loads((self.directory / "holo_coordinates.json").read_text())
        self.assertEqual(audit["validation"], {"valid": True, "reason": None, "kind": "nonterminal_noop"})
        self.assertEqual(sum(m["role"] == "tool" for m in self.requests[-1]["messages"]), 0)
        self.agent.reset()
        self.decide([])
        self.assertEqual(len(self.requests[-1]["messages"]), 3)
        self.decide([], goal="A different task.")
        self.assertEqual(len(self.requests[-1]["messages"]), 3)

    def test_invalid_actions_do_not_enter_context_and_audit_has_no_image_payload(self):
        self.decide()
        self.reply = completion(x=1001, y=500, element="button")
        self.assertIsNone(self.decide([{}]))
        self.assertEqual(len(self.agent._context), 1)
        text = (self.directory / "holo_coordinates.json").read_text()
        audit = json.loads(text)
        self.assertFalse(audit["validation"]["valid"])
        self.assertEqual(audit["native_call"]["arguments"]["x"], 1001)
        self.assertNotIn("data:image", text)
        self.assertNotIn("PRIVATE_", text)

    def test_history_rejects_hidden_fields_in_native_records(self):
        image = api.encode_screenshot(self.path)
        value = {"assistant": {"role": "assistant", "content": "Visible fact."}, "image": image}
        for record in ({**value, "xml": "PRIVATE"}, {**value, "assistant": {**value["assistant"], "reasoning_content": "private"}}):
            with self.assertRaises(ValueError):
                api.build_messages(image, "Open Clock", [record])


if __name__ == "__main__":
    unittest.main()
