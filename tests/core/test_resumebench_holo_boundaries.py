"""Run the real Holo adapter inside the shared runner with a fake device."""
from copy import deepcopy
import json
from pathlib import Path
import unittest

from PIL import Image
from resumebench.agents.holo import HoloAgent
from resumebench.models import api_method_holo as api
from tests.core import test_resumebench_runner as fakes


class ScreenshotDevice(fakes.FakeDevice):
    def capture(self, directory, deadline=None):
        result = super().capture(directory, deadline=deadline)
        Image.new("RGB", (result["width"], result["height"]), "white").save(result["screenshot"])
        return result


def native(name, **arguments):
    return api.Completion("", tool_calls=[{"id": "server-call", "type": "function",
                                          "function": {"name": name, "arguments": arguments}}])


class HoloRunnerBoundaryTests(unittest.TestCase):
    def setUp(self):
        fakes.RunnerTests.setUp(self)
        # Unlike the byte-only fake, this device encodes a full public PNG.
        self.flow["states"]["end"]["timeout_seconds"] = 2

    run_case = fakes.RunnerTests.run_case

    def agent(self, replies):
        responses = iter(replies)
        self.requests = []
        def request(path, goal, *, configuration, history, current_image):
            self.requests.append({"path": path, "history": deepcopy(history),
                                  "messages": api.build_messages(current_image, goal, history)})
            result = next(responses)
            if isinstance(result, Exception):
                raise result
            return result
        return HoloAgent(configuration=api.HoloConfiguration(), requester=request)

    def test_takeover_retains_own_context_without_private_images_or_flow(self):
        agent = self.agent([native("back"), native("answer", content="Done")])
        device = ScreenshotDevice("start", ["entry", "handoff"])
        result = self.run_case(agent=agent, device=device, mode="takeover",
                               checker=fakes.FakeChecker(fakes.RunnerTests.successful_takeover_checks()))
        self.assertTrue(result["task_success"])
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertTrue(result["recovery_success"])
        self.assertEqual(sum(result["counts"]["decisions"].values()), 2)
        self.assertEqual(len(self.requests), 2)
        own = self.requests[1]["history"]
        self.assertEqual(len(own), 1)
        self.assertEqual(own[0]["assistant"]["tool_calls"][0]["function"]["name"], "back")
        self.assertEqual(own[0]["image"].path, self.requests[0]["path"])
        self.assertTrue(all("/observations/" in r["path"] for r in self.requests))
        sent = json.dumps([r["messages"] for r in self.requests])
        for secret in ("private_takeover_scenario", "private_takeover_script", "resume_guard", "Photo", "<hierarchy"):
            self.assertNotIn(secret, sent)
        events = [json.loads(line) for line in (Path(result["run_dir"]) / "events.jsonl").read_text().splitlines()]
        self.assertFalse(any(row["actor"] == "agent" and row["phase"] == "takeover" for row in events))

    def test_twenty_plaintext_noops_exhaust_budget_without_extra_call_or_gui_action(self):
        agent = self.agent(["I am still inspecting the visible interface."] * 20)
        device = ScreenshotDevice()
        result = self.run_case(agent=agent, device=device, checker=fakes.FakeChecker({("home", "start"): "true"}),
                               max_decisions=20)
        self.assertEqual(result["termination_reason"], "budget_exhausted")
        self.assertFalse(result["task_success"])
        self.assertEqual(len(self.requests), 20)
        self.assertEqual([len(r["history"]) for r in self.requests], list(range(20)))
        self.assertEqual(device.actions, [])
        self.assertEqual(sum(result["counts"]["decisions"].values()), 20)
        for index, row in enumerate(self.requests):
            images = sum(part.get("type") == "image_url" for message in row["messages"]
                         if isinstance(message["content"], list) for part in message["content"])
            self.assertEqual(images, min(3, index + 1))

    def test_transport_failure_is_one_decision_and_no_action(self):
        agent = self.agent([ConnectionError("test-only connection failure")])
        device = ScreenshotDevice()
        result = self.run_case(agent=agent, device=device, checker=fakes.FakeChecker({("home", "start"): "true"}))
        self.assertEqual(result["termination_reason"], "agent_error")
        self.assertEqual(len(self.requests), 1)
        self.assertEqual(sum(result["counts"]["decisions"].values()), 1)
        self.assertEqual(device.actions, [])

    def test_same_goal_in_next_task_starts_with_empty_native_history(self):
        agent = self.agent([native("answer", content="Done"), native("answer", content="Done")])
        checker = fakes.FakeChecker({("home", "start"): "true", ("task_target", "start"): "true"})
        for _ in range(2):
            result = self.run_case(agent=agent, device=ScreenshotDevice(), checker=checker)
            self.assertTrue(result["task_success"])
        self.assertEqual([len(row["history"]) for row in self.requests], [0, 0])


if __name__ == "__main__":
    unittest.main()
