"""Offline GUI-Owl date, native-envelope, SDK wire and runner regressions."""
from datetime import date, datetime
import base64
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from resumebench.agents.gui_owl import GUIOwlAgent, map_mobile_use_action, parse_tool_call
from resumebench.models import api_method_gui_owl as api
from tests.core import test_resumebench_runner as runner_fakes


def native_reply(target="Tap the next control.", action="click", **arguments):
    if action == "click" and not arguments:
        arguments = {"coordinate": [500, 500]}
    call = {"name": "mobile_use", "arguments": {"action": action, **arguments}}
    return f"Action: {target}\n<tool_call>{json.dumps(call)}</tool_call>"


def images(messages):
    return [part["image_url"]["url"] for message in messages for part in message["content"]
            if part["type"] == "image_url"]


def instruction(goal, previous="None"):
    return ("Please generate the next move according to the UI screenshot, "
            "instruction and previous actions.\n\n"
            f"Instruction: {goal}\n\nPrevious actions:\n{previous}")


class GUIOwlEnvelopeCompatibilityTests(unittest.TestCase):
    def test_action_description_accepts_ordinary_angle_brackets(self):
        for target in ("Tap < Back.", "Choose the > button.", "Select 1 < 2 > 0.",
                       "Type <draft> into the field."):
            with self.subTest(target=target):
                call, description = parse_tool_call(native_reply(target))
                self.assertEqual(description, target)
                self.assertEqual(map_mobile_use_action(call, (1080, 2400))["coords"], [540, 1200])

    def test_tool_call_tags_inside_json_strings_are_literal_text(self):
        values = ("<tool_call>", "</tool_call>", "<tool_call></tool_call>",
                  "</tool_call><tool_call></tool_call><tool_call>",
                  'Type "</tool_call>" then \\ and {"tag":"<tool_call>"}.')
        for value in values:
            with self.subTest(value=value):
                call, description = parse_tool_call(native_reply("Type the literal text.", "type", text=value))
                self.assertEqual(description, "Type the literal text.")
                self.assertEqual(call["arguments"]["text"], value)
                self.assertEqual(map_mobile_use_action(call, (1080, 2400)),
                                 {"action": "text", "coords": [], "input_text": value})

    def test_surrounding_whitespace_preserves_native_call(self):
        call = {"name": "mobile_use", "arguments": {"action": "wait", "time": 1}}
        text = " \nAction: Wait > continue.\r\n <tool_call> \n" + json.dumps(call, indent=2)
        self.assertEqual(parse_tool_call(text + "\n\t</tool_call> \n"), (call, "Wait > continue."))

    def test_second_real_call_and_text_outside_envelope_are_rejected(self):
        native = native_reply("Type a closing tag.", "type", text="</tool_call>")
        second = native_reply("Wait.", "wait", time=1)
        bare_call = second.split("\n", 1)[1]
        invalid = (native + second, native + bare_call, native + " trailing prose",
                   "Leading prose\n" + native, native + "</tool_call>",
                   native + "<tool_call>",
                   native[:-len("</tool_call>")] + " extra </tool_call>",
                   native[:-len("</tool_call>")] + '{} </tool_call>')
        for text in invalid:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_tool_call(text)

    def test_empty_action_cannot_swallow_a_first_real_call(self):
        first = native_reply("Wait.", "wait", time=1).split("\n", 1)[1]
        second = native_reply("Wait again.", "wait", time=2).split("\n", 1)[1]
        invalid = ("Action:" + first, "Action: " + first,
                   "Action:" + first + "\n" + second,
                   "Action:" + first + second,
                   "Action: \t" + first + " " + second)
        for text in invalid:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_tool_call(text)

    def test_truncated_json_and_missing_real_closing_tag_are_rejected(self):
        native = native_reply("Type the literal tags.", "type", text="<tool_call></tool_call>")
        invalid = (native[:-len("</tool_call>")], native.split("\n", 1)[1],
                   native.replace("Action:", "Thought:", 1),
                   'Action: Type.\n<tool_call>{"name":"mobile_use","arguments":{"action":"type",'
                   '"text":"</tool_call>"}</tool_call>',
                   'Action: Type.\n<tool_call>{"name":"mobile_use","arguments":{"action":"type",'
                   '"text":"</tool_call></tool_call>',
                   "Action: \n<tool_call>{}</tool_call>",
                   "Action: First line.\nSecond line.\n<tool_call>{}</tool_call>")
        for text in invalid:
            with self.subTest(text=text), self.assertRaises(ValueError):
                parse_tool_call(text)

    def test_duplicate_keys_and_nonfinite_numbers_stay_invalid(self):
        bodies = [
            '{"name":"mobile_use","name":"mobile_use","arguments":{"action":"wait","time":1}}',
            '{"name":"mobile_use","arguments":{"action":"type","text":"<tool_call>","text":"</tool_call>"}}',
            '{"name":"mobile_use","arguments":{"action":"wait","time":1,"time":2}}',
        ]
        bodies.extend('{"name":"mobile_use","arguments":{"action":"wait","time":' + number + '}}'
                      for number in ("NaN", "Infinity", "-Infinity", "1e999", "-1e999"))
        for body in bodies:
            with self.subTest(body=body), self.assertRaises(ValueError):
                parse_tool_call(f"Action: Wait.\n<tool_call>{body}</tool_call>")

    def test_wrong_json_shapes_and_unsupported_tools_stay_invalid(self):
        bodies = ("null", "[]", '"</tool_call>"',
                  '{"name":"mobile_use","arguments":[]}',
                  '{"name":"mobile_use","arguments":{},"extra":1}',
                  '{"name":"mobile_drag","arguments":{}}')
        for body in bodies:
            with self.subTest(body=body), self.assertRaises(ValueError):
                parse_tool_call(f"Action: Tap.\n<tool_call>{body}</tool_call>")


class GUIOwlMessageCompatibilityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.frames = []
        for index in range(7):
            path = self.directory / f"frame-{index}.png"
            Image.new("RGB", (56, 112), (index * 30, 10, 20)).save(path)
            self.frames.append(api.encode_screenshot(path))

    def test_default_and_explicit_none_use_only_public_goal(self):
        goals = ("Open Clock.", "Today's date is: 2024-02-29 Thursday. Add a reminder for tomorrow.",
                 "当前任务日期为2024年2月29日。设置明天的提醒。")
        for goal in goals:
            for options in ({}, {"today": None}):
                with self.subTest(goal=goal, options=options):
                    messages = api.build_messages(self.frames[-1], goal, **options)
                    self.assertEqual(messages[1]["content"][0]["text"], instruction(goal))
                    self.assertEqual(images(messages), [self.frames[-1].url])

    def test_explicit_date_and_datetime_keep_native_date_format(self):
        for today in (date(2024, 2, 29), datetime(2024, 2, 29, 23, 59, 58)):
            with self.subTest(today=today):
                messages = api.build_messages(self.frames[-1], "Open Clock.", today=today)
                self.assertEqual(messages[1]["content"][0]["text"],
                                 instruction("Today's date is: 2024-02-29 Thursday.Open Clock."))

    def test_adapter_version_records_public_date_policy(self):
        descriptor = GUIOwlAgent().descriptor
        self.assertEqual(descriptor["adapter_version"], 4)
        self.assertEqual(descriptor["date_source"], "public_goal_only_no_host_date")
        self.assertIn("key supports one API31 key", descriptor["upstream_differences"]["unsupported"])
        self.assertEqual(descriptor["history_image_limit"], 5)
        self.assertEqual(descriptor["coordinate_denominator"], 1000)
        self.assertFalse(descriptor["drag_enabled"])

    def test_real_sdk_preserves_public_date_native_history_and_images(self):
        import httpx
        from openai import OpenAI

        received = []
        reply = native_reply("Type <tag> text.", "type", text="<tool_call></tool_call><tool_call></tool_call>")

        def handler(request):
            received.append(request)
            return httpx.Response(200, json={
                "id": "mock-gui-owl", "object": "chat.completion", "created": 1,
                "model": api.DEFAULT_MODEL,
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": reply}}],
            })

        def factory(**kwargs):
            return OpenAI(http_client=httpx.Client(transport=httpx.MockTransport(handler), trust_env=False), **kwargs)

        goal = "Today's date is: 2024-02-29 Thursday. Add a reminder for tomorrow."
        history = [{"output": native_reply(f"Own action {index}: choose < Next >."),
                    "image": frame if index >= 2 else None}
                   for index, frame in enumerate(self.frames[:-1])]
        configuration = api.GUIOwlConfiguration(api_key="offline-test-key")
        with patch.object(api, "_openai_class", return_value=factory), \
                patch("sys.stdout", new_callable=io.StringIO):
            result = api.request_action(self.frames[-1].path, goal, configuration=configuration,
                                        history=history, current_image=self.frames[-1])
        self.assertEqual(result, reply)
        self.assertEqual(parse_tool_call(result)[0]["arguments"]["text"],
                         "<tool_call></tool_call><tool_call></tool_call>")
        self.assertEqual(len(received), 1)
        self.assertEqual(str(received[0].url), api.DEFAULT_BASE_URL + "/chat/completions")
        self.assertEqual(received[0].headers["authorization"], "Bearer offline-test-key")
        payload = json.loads(received[0].content)
        self.assertEqual((payload["temperature"], payload["top_p"], payload["top_k"], payload["max_tokens"]),
                         (0.6, 0.95, 40, 2048))
        self.assertFalse(payload["stream"])
        self.assertNotIn("tools", payload)
        self.assertNotIn("response_format", payload)
        messages = payload["messages"]
        self.assertEqual(messages[0], {"role": "system", "content": [{"type": "text", "text": api.system_prompt()}]})
        self.assertEqual([message["role"] for message in messages],
                         ["system", "user", "assistant", "user", "assistant", "user", "assistant", "user", "assistant", "user"])
        self.assertEqual(messages[1]["content"][0]["text"], instruction(
            goal, "Step 1: Own action 0: choose < Next >.\nStep 2: Own action 1: choose < Next >."))
        self.assertEqual([message["content"][0]["text"] for message in messages if message["role"] == "assistant"],
                         [item["output"] for item in history[-4:]])
        self.assertEqual(images(messages), [frame.url for frame in self.frames[-5:]])
        self.assertEqual(len(messages[-1]["content"]), 1)
        for url, frame in zip(images(messages), self.frames[-5:]):
            self.assertEqual(base64.b64decode(url.split(",", 1)[1]), Path(frame.path).read_bytes())


class FakePNGDevice(runner_fakes.FakeDevice):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.pngs = {}
        for state, color in (("start", "white"), ("entry", "red"), ("handoff", "blue")):
            buffer = io.BytesIO()
            Image.new("RGB", (1080, 2400), color).save(buffer, format="PNG")
            self.pngs[state] = buffer.getvalue()

    def capture(self, *args, **kwargs):
        observation = super().capture(*args, **kwargs)
        Path(observation["screenshot"]).write_bytes(self.pngs[self.state])
        return observation


class GUIOwlRunnerCompatibilityTests(unittest.TestCase):
    run_case = runner_fakes.RunnerTests.run_case

    def setUp(self):
        runner_fakes.RunnerTests.setUp(self)
        self.flow["states"]["end"]["timeout_seconds"] = 2

    def test_takeover_retains_own_native_history_and_same_goal_next_task_resets(self):
        agent = GUIOwlAgent()
        agent._configuration = api.GUIOwlConfiguration()
        prefix = native_reply("Prefix own action < Next >.")
        with patch.object(api, "request_action", side_effect=[prefix,
                native_reply("Finish resumed task.", "terminate", status="success"),
                native_reply("Finish fresh task.", "terminate", status="success")]) as request:
            result = self.run_case(agent=agent, device=FakePNGDevice("start", ["entry", "handoff"]),
                mode="takeover", checker=runner_fakes.FakeChecker(
                    runner_fakes.RunnerTests.successful_takeover_checks()))
            self.assertTrue(result["task_success"])
            self.assertEqual(result["takeover_status"], "VALID")
            self.assertEqual(result["counts"]["decisions"], {"task": 0, "prefix": 1, "resume": 1})
            self.assertEqual(request.call_args_list[0].kwargs["history"], [])
            resumed = request.call_args_list[1]
            self.assertEqual([item["output"] for item in resumed.kwargs["history"]], [prefix])
            self.assertNotEqual(resumed.kwargs["history"][0]["image"].url, resumed.kwargs["current_image"].url)
            messages = api.build_messages(resumed.kwargs["current_image"], resumed.args[1], resumed.kwargs["history"])
            self.assertEqual(messages[2]["content"][0]["text"], prefix)
            self.assertNotIn("private_takeover", json.dumps(messages))
            self.assertNotIn("resume_guard", json.dumps(messages))
            result = self.run_case(agent=agent, device=FakePNGDevice(), checker=runner_fakes.FakeChecker(
                {("task_target", "start"): "true"}))
            self.assertTrue(result["task_success"])
            self.assertEqual(request.call_args_list[2].kwargs["history"], [])

    def test_invalid_native_output_counts_toward_shared_twenty_decisions_in_both_modes(self):
        for mode in ("no_takeover", "takeover"):
            with self.subTest(mode=mode):
                agent = GUIOwlAgent()
                agent._configuration = api.GUIOwlConfiguration()
                device = FakePNGDevice("start", ["entry", "handoff"]) if mode == "takeover" else FakePNGDevice()
                replies = ["Action: Incomplete.\n<tool_call>{"] + [native_reply(f"Own action {index}.") for index in range(1, 21)]
                with patch.object(api, "request_action", side_effect=replies) as request:
                    result = self.run_case(agent=agent, device=device, mode=mode,
                        max_decisions=20,
                        checker=runner_fakes.FakeChecker(runner_fakes.RunnerTests.successful_takeover_checks()),
                        **({"prefix_max_decisions": 20, "resume_max_decisions": 20} if mode == "takeover" else {}))
                self.assertEqual(result["termination_reason"], "budget_exhausted")
                self.assertEqual(sum(result["counts"]["decisions"].values()), 20)
                self.assertEqual(request.call_count, 20)
                self.assertEqual(result["counts"]["agent_gui_actions"], 19)
                self.assertEqual(request.call_args_list[1].kwargs["history"], [])
                self.assertEqual(len(request.call_args_list[-1].kwargs["history"]), 18)
                self.assertEqual(sum(item["image"] is not None for item in agent._context), 4)
                self.assertNotIn("Incomplete", repr(agent._context))
                if mode == "takeover":
                    self.assertEqual(result["takeover_status"], "VALID")
                    self.assertEqual(result["counts"]["takeover_actions"], 1)


if __name__ == "__main__":
    unittest.main()
