"""Contacts v4 evidence scheduling, initial identity, and Agent isolation."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.evaluation.checks import CheckConfigError, Checker
from resumebench.core.runner import run_task
from tests.apps.contacts.test_resumebench_contacts_provider import FINAL_CONTACT, INITIAL_CONTACT, rule, synthetic_snapshot
from tests.core.test_resumebench_runner import FakeAgent, FakeDevice

PACKAGE = "com.android.contacts"


def checks_config():
    checks = {name: {"package": PACKAGE, "activity": PACKAGE + "/.Main",
                     "conditions": [{"name": "state", "equals": {"text": marker}}]}
              for name, marker in (("home_ui", "start"), ("entry", "entry"), ("handoff", "handoff"))}
    checks["home"] = {**rule(), "contact": deepcopy(INITIAL_CONTACT), "ui_check": "home_ui"}
    checks["goal"] = rule(preserve=True)
    checks["recovery"] = rule(preserve=True)
    return {"version": 4, "checks": checks}


class ContactsDevice(FakeDevice):
    adb_path = "fake-adb"
    serial = "fake-contacts-device"

    def capture(self, directory, deadline=None):
        state = super().capture(directory, deadline)
        state["activity"] = [PACKAGE + "/.Main"]
        state["xml"] = state["xml"].replace("<node ", '<node package="' + PACKAGE + '" ')
        return state


class SpyChecker(Checker):
    def __init__(self):
        super().__init__(checks_config())
        self.states = []

    def check(self, name, state):
        self.states.append((name, deepcopy(state)))
        return super().check(name, state)


class ContactsProviderRunnerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.sequence = 0
        self.task = {"id": 2004, "description": "Update an existing local contact.",
                     "visible_contract": "Preserve the existing contact.", "app": PACKAGE, "rule_key": "goal",
                     "environment": {"width": 1080, "height": 2400},
                     "preparation": {"initial_check": "home", "instructions": "Prepare the contact list."}}
        self.scenario = {"id": "private_scenario", "task_id": 2004, "entry_check": "entry", "flow_id": "private_flow",
                         "prefix_max_decisions": 3, "resume_max_decisions": 3, "resume_checks": ["recovery"]}
        self.flow = {"timeout_seconds": 30, "before_check": "entry", "after_check": "handoff",
                     "initial_state": "entry", "max_transitions": 1,
                     "locators": {"email": {"by": "id", "value": "public_email"}},
                     "states": {"entry": {"check": "entry", "action": {"op": "replace_text", "target": "email",
                                          "text": "PRIVATE_TAKEOVER_EMAIL"}, "next": "end"},
                                "end": {"check": "handoff", "terminal": True}}}

    def run_case(self, device, agent, **kwargs):
        self.sequence += 1
        options = {"task": deepcopy(self.task), "mode": "no_takeover", "device": device, "agent": agent,
                   "checker": Checker(checks_config()), "run_dir": Path(self.temp.name) / str(self.sequence),
                   "max_decisions": 3, "settle_seconds": 0}
        options.update(kwargs)
        return run_task(**options)

    def test_initial_and_terminal_only_snapshots_never_reach_agent_entry_or_takeover_checks(self):
        checker = SpyChecker()
        device = ContactsDevice(transitions=["entry", "handoff"])
        agent = FakeAgent([{"action": "tap", "coords": [1, 2]}, {"action": "done"}])
        read_states = []

        def read(adb, serial, *, deadline):
            self.assertEqual((adb, serial), (device.adb_path, device.serial))
            self.assertIsInstance(deadline, float)
            read_states.append(device.state)
            return synthetic_snapshot(INITIAL_CONTACT if device.state == "start" else FINAL_CONTACT)

        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", side_effect=read) as reader:
            result = self.run_case(device, agent, checker=checker, mode="takeover", scenario=self.scenario,
                                   flow=self.flow, preflight=True)
        self.assertEqual(reader.call_count, 2)
        self.assertEqual(read_states, ["start", "handoff"])
        self.assertTrue(result["task_success"], result)
        self.assertTrue(result["recovery_success"], result)
        self.assertEqual(result["takeover_status"], "VALID")
        self.assertEqual(len(agent.requests), 2)
        for request in agent.requests:
            text = json.dumps(request)
            for forbidden in ("contacts_provider", "raw_contact_id", "alex.old@example.com", "PRIVATE_TAKEOVER_EMAIL"):
                self.assertNotIn(forbidden, text)
        for name, state in checker.states:
            if name in ("entry", "handoff"):
                self.assertNotIn("contacts_provider", state)
                self.assertNotIn("initial_contacts_provider", state)
        terminal = [state for name, state in checker.states if name in ("goal", "recovery")]
        self.assertEqual(len(terminal), 2)
        for state in terminal:
            self.assertEqual(state["initial_contacts_provider"], synthetic_snapshot())
            self.assertEqual(state["contacts_provider"], synthetic_snapshot(FINAL_CONTACT))
        directory = Path(result["run_dir"])
        self.assertEqual(len(list(directory.glob("private/*/contacts_provider.json"))), 2)
        self.assertFalse(list(directory.glob("observations/*/contacts_provider.json")))
        events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
        evidence = [event for event in events if event["event"] == "verification_evidence"]
        self.assertEqual([event["phase"] for event in evidence], ["preflight", "resume"])
        self.assertTrue(all(event["actor"] == "evaluator" for event in evidence))
        self.assertNotIn("PRIVATE_TAKEOVER_EMAIL", (directory / "agent_trace.jsonl").read_text())

    def test_missing_initial_snapshot_cannot_bind_current_identity(self):
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value=synthetic_snapshot(FINAL_CONTACT)) as reader:
            result = self.run_case(ContactsDevice(), FakeAgent([{"action": "done"}]), preflight=False)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(result["termination_reason"], "agent_done")
        self.assertEqual(result["evaluation_status"], "error")
        self.assertEqual(result["task_check"]["reason"], "initial_contact_binding_unavailable")
        self.assertIsNone(result["task_success"])

    def test_recreated_lookalike_after_valid_initial_binding_is_task_failure(self):
        replacement = synthetic_snapshot(FINAL_CONTACT)
        replacement["contacts"][0]["_id"] = 99
        replacement["raw_contacts"][0].update(_id=88, contact_id=99)
        for row in replacement["data"]:
            row.update(raw_contact_id=88, contact_id=99)
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", side_effect=[synthetic_snapshot(), replacement]):
            result = self.run_case(ContactsDevice(), FakeAgent([{"action": "done"}]), preflight=True)
        self.assertEqual(result["task_check"]["status"], "false")
        self.assertFalse(result["task_success"])
        self.assertNotEqual(result["evaluation_status"], "error")

    def test_failed_initial_read_prevents_all_agent_calls(self):
        agent = FakeAgent([])
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value={"status": "error"}) as reader:
            result = self.run_case(ContactsDevice(), agent, preflight=True)
        self.assertEqual(reader.call_count, 1)
        self.assertEqual(agent.requests, [])
        self.assertEqual(result["termination_reason"], "preflight_error")
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "error")

    def test_alternative_entry_only_replaces_ui_guard_and_never_receives_provider(self):
        checker = SpyChecker()
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value=synthetic_snapshot()) as reader:
            result = self.run_case(ContactsDevice(state="entry"), None, mode="takeover", scenario=self.scenario,
                                   flow=self.flow, checker=checker, preflight=True, preflight_only=True)
        self.assertEqual(reader.call_count, 1)
        self.assertTrue(result["preflight"]["passed"])
        self.assertEqual(result["preflight"]["initial_check"]["status"], "false")
        self.assertEqual(result["preflight"]["initial_check"]["provider_status"], "true")
        entry_checks = [state for name, state in checker.states if name == "entry"]
        self.assertEqual(len(entry_checks), 1)
        self.assertNotIn("contacts_provider", entry_checks[0])
        self.assertNotIn("initial_contacts_provider", entry_checks[0])

    def test_matching_entry_cannot_bypass_wrong_contact_or_failed_provider(self):
        for snapshot in (synthetic_snapshot(FINAL_CONTACT), {"status": "error"}):
            with self.subTest(snapshot=snapshot.get("status")), patch(
                    "resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value=snapshot):
                result = self.run_case(ContactsDevice(state="entry"), None, mode="takeover", scenario=self.scenario,
                                       flow=self.flow, preflight=True, preflight_only=True)
            self.assertFalse(result["preflight"]["passed"])
            self.assertEqual(result["termination_reason"], "preflight_error")

    def test_terminal_read_failure_is_private_unknown_evidence_not_false_task(self):
        for failure in ({"status": "error", "reason": "permission_denied"}, RuntimeError("private SDK diagnostic")):
            with self.subTest(failure=failure), patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot",
                                                    side_effect=[synthetic_snapshot(), failure]):
                result = self.run_case(ContactsDevice(), FakeAgent([{"action": "done"}]), preflight=True)
            self.assertEqual(result["termination_reason"], "agent_done")
            self.assertEqual(result["evaluation_status"], "error")
            self.assertIsNone(result["task_success"])
            saved = sorted(Path(result["run_dir"]).glob("private/*/contacts_provider.json"))
            self.assertEqual(len(saved), 2)
            self.assertEqual(json.loads(saved[-1].read_text())["status"], "error")
            self.assertNotIn("private SDK diagnostic", saved[-1].read_text())

    def test_contacts_requires_checks_v4_and_declares_private_evidence_dependency(self):
        for version in (1, 2, 3):
            config = checks_config()
            config["version"] = version
            with self.subTest(version=version), self.assertRaises(CheckConfigError):
                Checker(config)
        checker = Checker(checks_config())
        self.assertEqual(checker.required_evidence(["home", "goal", "recovery"]), {"android_contacts"})
        self.assertEqual(checker.required_evidence(["entry", "handoff"]), set())


if __name__ == "__main__":
    unittest.main()
