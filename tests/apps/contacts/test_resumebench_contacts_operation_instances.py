"""Single-contact instances reject duplicates, replaced identities and foreign state."""

from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from scripts.contacts import instance_config
from scripts.contacts.operation_contract import instance_contract
from scripts.contacts.prepare_contacts_operation import (
    ContactsOperationPreparer,
    inspect_provider,
)
from scripts.contacts.prepare_contacts_2002 import PreparationError
from resumebench.evaluation.apps.contacts_checks import evaluate_contacts
from resumebench.agents.reference import validate_plan, matching_nodes
from tests.apps.contacts.test_resumebench_contacts_instances import base_config
from tests.apps.contacts.test_resumebench_contacts_provider import synthetic_snapshot

RECORDS = json.loads(
    (Path(__file__).parent / "fixtures/operation-instance-records.json").read_text()
)


class ContactsOperationInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_config()
        cls.fragment = instance_config.build(cls.base, RECORDS)

    def test_render_isolated_and_partial_scenario_only(self):
        untouched = deepcopy(self.base)
        result = instance_config.build(self.base, RECORDS)
        self.assertEqual(self.base, untouched)
        self.assertEqual(
            [s["id"] for s in result["scenarios"]["scenarios"]],
            ["contacts_2124_fill_phone", "contacts_2125_fill_email"],
        )
        self.assertEqual(len(result["scenarios"]["entries"]), 2)
        self.assertFalse(
            any("rollback" in k or "discard_update" in k for k in result["checks"])
        )
        self.assertFalse(any("2002" in k or "2004" in k for k in result["checks"]))
        self.assertNotIn("ResumeBench Alex", json.dumps(result))
        self.assertNotIn("(?:47|58)", json.dumps(result))
        for row, recipe in zip(RECORDS, result["recipes"]):
            self.assertEqual(
                recipe["scenarios"],
                [{"id": row["scenario_id"], "takeover_type": ["3_partial_completion"]}],
            )

    def test_goal_requires_one_persisted_exact_contact(self):
        for record in RECORDS:
            tid, source, initial, goal = instance_contract(record)
            rule = self.fragment["checks"][f"contacts_{tid}_goal"]
            state = {"contacts_provider": synthetic_snapshot(goal)}
            if initial:
                state["initial_contacts_provider"] = synthetic_snapshot(initial)
            self.assertEqual(evaluate_contacts(rule, state)["status"], "true")
            for kind in (
                "wrong_phone",
                "wrong_email",
                "extra_contact",
                "wrong_field_type",
                "missing_save",
            ):
                broken = deepcopy(state)
                current = broken["contacts_provider"]
                if kind == "wrong_phone":
                    current["data"][1]["data1"] = "2025550000"
                elif kind == "wrong_email":
                    current["data"][2]["data1"] = "other@example.com"
                elif kind == "wrong_field_type":
                    current["data"][1]["data2"] = 1
                elif kind == "missing_save":
                    current = synthetic_snapshot(
                        initial or {**goal, "phone": "2025550000"}
                    )
                    broken["contacts_provider"] = current
                else:
                    current["contacts"].append({**current["contacts"][0], "_id": 99})
                    current["contact_count"] = 2
                with self.subTest(task=tid, mutation=kind):
                    self.assertNotEqual(
                        evaluate_contacts(rule, broken)["status"], "true"
                    )

    def test_edit_recreated_same_name_cannot_pass(self):
        row = RECORDS[1]
        rule = self.fragment["checks"]["contacts_2125_goal"]
        final = synthetic_snapshot(row["parameters"]["contact"])
        final["contacts"][0]["_id"] = 101
        final["raw_contacts"][0].update(_id=201, contact_id=101)
        for data in final["data"]:
            data.update(contact_id=101, raw_contact_id=201)
        verdict = evaluate_contacts(
            rule,
            {
                "contacts_provider": final,
                "initial_contacts_provider": synthetic_snapshot(
                    row["parameters"]["initial_contact"]
                ),
            },
        )
        self.assertEqual(verdict["status"], "false")

    def test_contract_rejects_unmeasured_names_and_fields(self):
        for key, value in [
            ("phone", "+12025550116"),
            ("display_name", "Unrelated"),
            ("phone_type", 1),
        ]:
            row = deepcopy(RECORDS[0])
            row["parameters"]["contact"][key] = value
            with self.assertRaises(PreparationError):
                instance_contract(row)
        row = deepcopy(RECORDS[1])
        row["parameters"]["contact"]["phone"] = row["parameters"]["initial_contact"][
            "phone"
        ]
        with self.assertRaises(PreparationError):
            instance_contract(row)

    def test_foreign_provider_refused_before_ui_mutation(self):
        for row in RECORDS:
            foreign = {
                **row["parameters"]["contact"],
                "display_name": "ResumeBench Stranger",
                "family_name": "Stranger",
            }
            with tempfile.TemporaryDirectory() as d:
                device = Mock()
                helper = ContactsOperationPreparer(
                    device,
                    Path(d),
                    {},
                    Mock(return_value=synthetic_snapshot(foreign)),
                    instance=row,
                )
                with self.assertRaises(PreparationError):
                    helper.run(
                        "baseline",
                        seed_test_contact=True,
                        reset_test_contact=True,
                        remove_test_contact=True,
                    )
                device.execute_control.assert_not_called()
                device.capture.assert_not_called()

    def test_edit_all_known_partial_saved_combinations_retain_identity(self):
        row = RECORDS[1]
        params = row["parameters"]
        initial = params["initial_contact"]
        goal = params["contact"]
        for phone in (initial["phone"], goal["phone"]):
            for email in (initial["email"], goal["email"]):
                state = inspect_provider(
                    synthetic_snapshot({**initial, "phone": phone, "email": email}), row
                )
                self.assertEqual(state["kind"], "owned")
                self.assertEqual(
                    state["identity"], {"contact_id": 10, "raw_contact_id": 20}
                )

    def test_create_reference_handles_recorded_local_account_prompt(self):
        xml = (
            Path(__file__).parent / "fixtures/create-local-account-prompt.xml"
        ).read_text()
        row = next(row for row in RECORDS if row["source_task_id"] == 2002)
        for mode in ("no_takeover", "takeover"):
            step = instance_config.reference_plan(row, mode)["steps"][1]
            nodes = matching_nodes(xml, step["selector"])
            self.assertEqual(len(nodes), 1)
            self.assertEqual(nodes[0].get("text"), "CANCEL")
            self.assertEqual(len(matching_nodes(xml, step["guards"][0]["selector"])), 1)
            self.assertFalse(
                matching_nodes(
                    xml.replace('text="CANCEL"', 'text="ADD ACCOUNT"'), step["selector"]
                )
            )

    def test_edit_reference_includes_public_floating_selection_toolbar(self):
        folder = Path(__file__).parent / "fixtures"
        active = (folder / "phone-selection-active-window.xml").read_text()
        complete = (folder / "phone-selection-all-windows.xml").read_text()
        row = next(row for row in RECORDS if row["source_task_id"] == 2004)
        for mode in ("no_takeover", "takeover"):
            plan = instance_config.reference_plan(row, mode)
            self.assertTrue(plan["include_system_windows"])
            step = next(
                step for step in plan["steps"] if step["name"] == "select_all_phone"
            )
            self.assertEqual(matching_nodes(active, step["selector"]), [])
            self.assertEqual(len(matching_nodes(complete, step["selector"])), 1)
            write = next(
                step for step in plan["steps"] if step["name"] == "write_phone"
            )
            self.assertNotIn("selector", write)
            self.assertNotIn("coords", write["action"])

    def test_email_replacement_requires_recorded_complete_public_selection(self):
        xml = (Path(__file__).parent / "fixtures/email-full-selection.xml").read_text()
        row = next(row for row in RECORDS if row["source_task_id"] == 2004)
        plan = instance_config.reference_plan(row, "no_takeover")
        self.assertNotIn("select_all_email", [step["name"] for step in plan["steps"]])
        write = next(step for step in plan["steps"] if step["name"] == "write_email")
        guard = write["guards"][0]["selector"]
        self.assertEqual(len(matching_nodes(xml, guard)), 1)
        self.assertEqual(
            matching_nodes(
                xml.replace('selection-start="0"', 'selection-start="1"'), guard
            ),
            [],
        )
        self.assertNotIn("selector", write)
        self.assertNotIn("coords", write["action"])

    def test_reference_budget_and_data_reuse(self):
        for row in RECORDS:
            for mode in ("no_takeover", "takeover"):
                plan = instance_config.reference_plan(row, mode)
                validate_plan(plan)
                self.assertLessEqual(len(plan["steps"]), 20)
                text = json.dumps(plan)
                self.assertNotIn("coords", text)
                if mode == "takeover":
                    filled = row["parameters"]["contact"][
                        "phone" if row["source_task_id"] == 2002 else "email"
                    ]
                    self.assertNotIn(filled, text)


if __name__ == "__main__":
    unittest.main()
