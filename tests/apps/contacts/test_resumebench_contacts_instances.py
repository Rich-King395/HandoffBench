"""Contacts parameter instances preserve original identities and task isolation."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

import yaml

from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance
from resumebench.evaluation.apps.contacts_set_checks import evaluate_contacts_set
from resumebench.evaluation.apps.contacts_provider import TABLES, COUNTS
from scripts.contacts import instance_config, prepare_contacts_2009 as prep
from tests.apps.contacts.test_resumebench_contacts_provider import synthetic_snapshot
from tests.apps.contacts.test_resumebench_contacts_favorite_preparation import recorded
from tests.paths import PROJECT_ROOT


def base_config():
    directory = PROJECT_ROOT / "resumebench/configs"
    return {name: yaml.safe_load((directory / (name + (".json" if name == "tasks" else ".yaml"))).read_text())
            for name in ("tasks", "scenarios", "flows", "locators", "checks", "recipes")}


def provider_state(record, target_starred=0, protected_starred=0):
    contacts = record["parameters"]["contacts"]
    target = synthetic_snapshot(contacts["target"])
    other = synthetic_snapshot(contacts["protected"])
    target["contacts"][0]["starred"] = target_starred
    other["contacts"][0].update(_id=11, starred=protected_starred)
    other["raw_contacts"][0].update(_id=21, contact_id=11)
    for row in other["data"]:
        row.update(_id=row["_id"] + 3, raw_contact_id=21, contact_id=11)
    for table in TABLES:
        target[table].extend(other[table])
        target[COUNTS[table]] = len(target[table])
    target["fixture_scope"] = "synthetic_contacts_parameter_instance"
    return target


class ContactsInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Explicit historical inputs preserve parameter/provider isolation coverage.
        # The active catalog no longer registers these favorite-contact variants.
        fixture = json.loads((PROJECT_ROOT / "tests/fixtures/retired-parameter-rendering.json").read_text())
        cls.records = tuple(fixture[str(tid)] for tid in (2036, 2037))
        assert all(get_instance(row["task_id"]) is None for row in cls.records)
        cls.base = base_config()
        cls.fragment = instance_config.build(cls.base, cls.records)

    def test_parameter_render_does_not_mutate_source_or_alias_instances(self):
        base = deepcopy(self.base)
        result = instance_config.build(self.base, self.records)
        self.assertEqual(self.base, base)
        for record, task, recipe in zip(self.records, result["tasks"], result["recipes"]):
            tid = record["task_id"]
            self.assertEqual(task["id"], tid)
            self.assertEqual(recipe["task_id"], tid)
            self.assertEqual(task["description"], record["description"])
            self.assertEqual(result["checks"][f"contacts_{tid}_home"]["contacts"], record["parameters"]["contacts"])
            self.assertTrue(result["checks"][f"contacts_{tid}_goal"]["preserve_initial_identity"])
        returned = prep.instance_contract(self.records[0])[1]
        returned["target"]["display_name"] = "Changed"
        self.assertNotEqual(self.records[0]["parameters"]["contacts"]["target"]["display_name"], "Changed")
        self.assertEqual(prep.instance_contract()[0], 2009)

    def test_correct_original_target_only_is_success(self):
        for record in self.records:
            rule = self.fragment["checks"][f"contacts_{record['task_id']}_goal"]
            for target, protected, expected in ((0, 0, "false"), (0, 1, "false"), (1, 1, "false"), (1, 0, "true")):
                with self.subTest(task=record["task_id"], target=target, protected=protected):
                    result = evaluate_contacts_set(rule, {"contacts_provider": provider_state(record, target, protected),
                                                        "initial_contacts_provider": provider_state(record)})
                    self.assertEqual(result["status"], expected, result)

    def test_same_name_recreated_target_and_foreign_instance_cannot_pass(self):
        for record in self.records:
            rule = self.fragment["checks"][f"contacts_{record['task_id']}_goal"]
            recreated = provider_state(record, 1)
            recreated["contacts"][0]["_id"] = 100
            recreated["raw_contacts"][0].update(_id=200, contact_id=100)
            for row in recreated["data"][:3]:
                row.update(raw_contact_id=200, contact_id=100)
            other = next(row for row in self.records if row != record)
            for current in (recreated, provider_state(other, 1)):
                self.assertEqual(evaluate_contacts_set(rule, {"contacts_provider": current,
                    "initial_contacts_provider": provider_state(record)})["status"], "false")

    def test_unknown_contact_inventory_is_refused_before_mutation(self):
        for record in self.records:
            other = next(row for row in self.records if row != record)
            with tempfile.TemporaryDirectory() as folder:
                device = Mock()
                helper = prep.ContactsFavoritePreparer(device, Path(folder), {}, Mock(return_value=provider_state(other)), instance=record)
                with self.assertRaises(prep.PreparationError):
                    helper.run("baseline", seed_test_contacts=True, reset_test_contacts=True)
                device.execute_control.assert_not_called()
                device.capture.assert_not_called()

    def test_ui_list_binding_reuses_calibrated_structure_with_new_names(self):
        for record in self.records:
            state = recorded("home")
            names = record["parameters"]["contacts"]
            state["xml"] = state["xml"].replace("ResumeBench Alex", names["target"]["display_name"]).replace(
                "ResumeBench Taylor", names["protected"]["display_name"])
            state["fixture_scope"] = "synthetic_names_on_recorded_contacts_ui"
            self.assertEqual(prep.inspect_list(state, names)["count"], 2)

    def test_transaction_and_reference_keep_real_instance_identity(self):
        for record in self.records:
            tid = record["task_id"]
            with tempfile.TemporaryDirectory() as folder:
                helper = prep.ContactsFavoritePreparer(Mock(), Path(folder), {}, Mock(), instance=record)
                helper.transaction("initial_verified")
                self.assertEqual(json.loads((Path(folder) / "transaction.json").read_text())["task_id"], tid)
            for mode in ("no_takeover", "takeover"):
                plan = instance_config.reference_plan(record, mode)
                validate_plan(plan)
                self.assertEqual(json.loads((PROJECT_ROOT / f"scripts/contacts/reference/{tid}-{mode}.json").read_text()), plan)
                self.assertLessEqual(len(plan["steps"]), 5)
                self.assertNotIn("2009", json.dumps(plan))
                self.assertNotIn("coords", json.dumps(plan))


if __name__ == "__main__":
    unittest.main()
