"""Offline 2B/4B/8B parity through the real agent, image encoder and SDK wire.

Only HTTP transport is replaced: no model service, device, weights or archived
experiment files are required. These checks establish adapter parity, not
identical model quality or a guarantee about separately launched vLLM servers.
"""
import base64
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx
from openai import OpenAI
from PIL import Image

from resumebench.agents.gui_owl import GUIOwlAgent
from resumebench.models import api_method_gui_owl as api


VARIANTS = ("2B", "4B", "8B")
GOAL = "Delete the Old shopping reminder alarm and preserve all other alarms."


def native_reply(description, action, **arguments):
    call = {"name": "mobile_use", "arguments": {"action": action, **arguments}}
    return f"Action: {description}\n<tool_call>{json.dumps(call, ensure_ascii=False)}</tool_call>"


class GUIOwlScaleParityTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix="gui-owl-scale-parity-")
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)

    def exercise(self, variant, replies):
        """Run public decisions with SDK HTTP intercepted before any network I/O."""
        model = f"GUI-Owl-1.5-{variant}-Instruct"
        endpoint = f"http://gui-owl-{variant.lower()}.invalid/v1"
        requests, client_options, decisions, audits, frames = [], [], [], [], []

        def transport(request):
            index = len(requests)
            self.assertLess(index, len(replies), "Unexpected additional API request or retry")
            requests.append(request)
            return httpx.Response(200, json={
                "id": f"mock-gui-owl-{index}", "object": "chat.completion", "created": 1,
                "model": model,
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": replies[index]}}],
            })

        def factory(**kwargs):
            client_options.append(kwargs)
            return OpenAI(http_client=httpx.Client(
                transport=httpx.MockTransport(transport), trust_env=False), **kwargs)

        settings = {"GUI_OWL_MODEL": model, "GUI_OWL_BASE_URL": endpoint,
                    "GUI_OWL_API_KEY": "offline-test-key", "GUI_OWL_MAX_TOKENS": "2048",
                    "GUI_OWL_TIMEOUT_SECONDS": "180"}
        agent = GUIOwlAgent()
        with patch.dict(os.environ, settings), \
                patch.object(api, "ENV_FILE", self.directory / "absent.env"), \
                patch.object(api, "_openai_class", return_value=factory), \
                patch("sys.stdout", new_callable=io.StringIO):
            agent.validate_configuration()
            history = []
            for index, _reply in enumerate(replies):
                # Separate captures test retained snapshots, not repeated image aliases.
                capture = self.directory / variant / str(index)
                capture.mkdir(parents=True)
                screenshot = capture / "screen.png"
                Image.new("RGB", (108, 240), (index * 29 % 256, 37, 91)).save(screenshot)
                frames.append(screenshot)
                observation = {"screenshot": str(screenshot), "width": 108, "height": 240}
                decision = agent.decide(observation, GOAL, history)
                decisions.append(decision)
                audits.append(json.loads((capture / "gui_owl_coordinates.json").read_text()))
                # Runner metadata must never become native own-action history.
                history.append({"decision": decision, "private_checker_result": "hidden-fixture-value"})
            descriptor = agent.descriptor
        self.assertEqual(len(requests), len(replies))
        for request in requests:
            self.assertEqual(request.method, "POST")
            self.assertEqual(str(request.url), endpoint + "/chat/completions")
            self.assertEqual(request.headers["authorization"], "Bearer offline-test-key")
        for options in client_options:
            self.assertEqual(options, {"api_key": "offline-test-key", "base_url": endpoint,
                                       "timeout": 180.0, "max_retries": 0})
        return {"payloads": [json.loads(request.content) for request in requests],
                "decisions": decisions, "audits": audits, "frames": frames,
                "descriptor": descriptor, "context": agent._context}

    def test_actual_requests_match_except_model_with_six_own_prior_decisions(self):
        prior = [native_reply(f"Own action {index + 1}: open control {index + 1}.",
                              "click", coordinate=[100 + index * 100, 500])
                 for index in range(6)]
        replies = prior + [native_reply("Finish and answer the user.", "answer", text="Done.")]
        normalized = []
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                run = self.exercise(variant, replies)
                payloads = run["payloads"]
                for payload in payloads:
                    self.assertEqual(payload["model"], f"GUI-Owl-1.5-{variant}-Instruct")
                    # Exact allow-list catches model-specific stop/tool/format constraints.
                    self.assertEqual(set(payload), {"model", "messages", "stream", "max_tokens",
                                                     "temperature", "top_p", "top_k"})
                    self.assertEqual((payload["max_tokens"], payload["temperature"],
                                      payload["top_p"], payload["top_k"], payload["stream"]),
                                     (2048, 0.6, 0.95, 40, False))
                    self.assertNotIn("hidden-fixture-value", json.dumps(payload))
                normalized.append([{k: v for k, v in payload.items() if k != "model"}
                                   for payload in payloads])
                messages = payloads[-1]["messages"]
                self.assertEqual([item["role"] for item in messages],
                                 ["system"] + ["user", "assistant"] * 4 + ["user"])
                self.assertEqual(messages[0]["content"], [{"type": "text", "text": api.system_prompt()}])
                instruction = messages[1]["content"][0]["text"]
                self.assertEqual(instruction,
                    "Please generate the next move according to the UI screenshot, "
                    "instruction and previous actions.\n\n"
                    f"Instruction: {GOAL}\n\nPrevious actions:\n"
                    "Step 1: Own action 1: open control 1.\n"
                    "Step 2: Own action 2: open control 2.")
                self.assertEqual([item["content"][0]["text"] for item in messages
                                  if item["role"] == "assistant"], prior[2:])
                urls = [part["image_url"]["url"] for message in messages
                        for part in message["content"] if part["type"] == "image_url"]
                self.assertEqual(urls, [api.encode_screenshot(path).url for path in run["frames"][2:]])
                self.assertEqual(len(set(urls)), 5)
                for url in urls:
                    self.assertTrue(url.startswith("data:image/png;base64,"))
                    with Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1]))) as image:
                        self.assertEqual((image.format, image.size), ("PNG", (112, 252)))
                self.assertEqual(len(run["audits"][-1]["native_history"]), 6)
                self.assertEqual([entry["output"] for entry in run["context"]], replies)
        self.assertEqual(normalized[0], normalized[1])
        self.assertEqual(normalized[1], normalized[2])

    def test_click_answer_and_both_terminate_statuses_map_identically(self):
        answer = "已完成。\nLiteral <tool_call> text stays in the answer; no device typing."
        replies = [native_reply("Tap the right edge.", "click", coordinate=[1000, 250]),
                   native_reply("Answer the user.", "answer", text=answer),
                   native_reply("Complete successfully.", "terminate", status="success"),
                   native_reply("Cannot complete this task.", "terminate", status="failure")]
        expected = [{"action": "tap", "coords": [107, 60], "target": "Tap the right edge."},
                    {"action": "done", "coords": [], "reason": answer, "target": "Answer the user."},
                    {"action": "done", "coords": [], "target": "Complete successfully."},
                    {"action": "fail", "coords": [], "target": "Cannot complete this task."}]
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                run = self.exercise(variant, replies)
                self.assertEqual(run["decisions"], expected)
                self.assertTrue(all(audit["validation"]["valid"] for audit in run["audits"]))
                self.assertEqual([audit["mapped_decision"] for audit in run["audits"]], expected)

    def test_malformed_replies_are_rejected_equally_without_polluting_history(self):
        valid = native_reply("Open the alarm.", "click", coordinate=[500, 500])
        invalid = [valid + valid,
                   native_reply("Invalid answer payload.", "answer", text={"message": "Done"}),
                   native_reply("Out of bounds.", "click", coordinate=[1001, 500]),
                   valid.removesuffix("</tool_call>")]
        finish = native_reply("Answer the user.", "answer", text="Done.")
        rejection_reasons = []
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                run = self.exercise(variant, [valid] + invalid + [finish])
                self.assertEqual(run["decisions"][1:-1], [None] * len(invalid))
                failures = run["audits"][1:-1]
                self.assertTrue(all(not item["validation"]["valid"] for item in failures))
                rejection_reasons.append([item["validation"]["reason"] for item in failures])
                for audit in run["audits"][1:]:
                    self.assertEqual([entry["output"] for entry in audit["native_history"]], [valid])
                self.assertEqual([entry["output"] for entry in run["context"]], [valid, finish])
        self.assertEqual(rejection_reasons[0], rejection_reasons[1])
        self.assertEqual(rejection_reasons[1], rejection_reasons[2])

    def test_validated_descriptors_differ_only_in_model_identity_and_endpoint(self):
        descriptors = []
        for variant in VARIANTS:
            with self.subTest(variant=variant):
                run = self.exercise(variant, [native_reply("Finish.", "answer", text="Done.")])
                descriptor = run["descriptor"]
                self.assertEqual(descriptor["model"], f"GUI-Owl-1.5-{variant}-Instruct")
                self.assertEqual(descriptor["base_url"], f"http://gui-owl-{variant.lower()}.invalid/v1")
                self.assertTrue(descriptor["configuration_validated"])
                self.assertEqual(descriptor["adapter_version"], 4)
                self.assertIsNone(descriptor["history_limit"])
                self.assertEqual(descriptor["history_image_limit"], 5)
                self.assertEqual(descriptor["unsupported_actions"], ["key", "interact", "drag"])
                self.assertNotIn("answer", descriptor["unsupported_actions"])
                self.assertEqual(descriptor["completion_policy"],
                    "native_answer_and_terminate_success_end_with_independent_scoring; terminate_failure_fails")
                descriptors.append({key: value for key, value in descriptor.items()
                                    if key not in {"model", "base_url"}})
        self.assertEqual(descriptors[0], descriptors[1])
        self.assertEqual(descriptors[1], descriptors[2])


if __name__ == "__main__":
    unittest.main()
