"""Contacts 2004 checks on real UI/Provider evidence and explicit mutations.

Recorded fixtures are offline evidence. Mutations are negative examples, never
presented as device trials. Nothing calls ADB, Appium, a model, or the network.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.core.config import load_suite
from resumebench.evaluation.apps.contacts_checks import EMAIL_MIME, NAME_MIME, PHONE_MIME
from resumebench.evaluation.ui_bindings import compare_preserved_fields

ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/contacts_2004"
PACKAGE = "com.android.contacts"
PREFIX = PACKAGE + ":id/"
PEOPLE = PACKAGE + "/com.android.contacts.activities.PeopleActivity"
EDITOR = PACKAGE + "/com.android.contacts.activities.ContactEditorActivity"
DETAIL = PACKAGE + "/com.android.contacts.quickcontact.QuickContactActivity"


def ui(name):
    metadata = FIXTURES / (name + ".json")
    state = json.loads(metadata.read_text()) if metadata.exists() else {
        "activity": [EDITOR if name == "handoff" else DETAIL], "fixture_scope": "recorded_device_evidence"}
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


def provider(name):
    return json.loads((FIXTURES / ("provider_" + name + ".json")).read_text())


def evidence(ui_name="final", provider_name="final", *, initial=True):
    result = ui(ui_name)
    result["contacts_provider"] = provider(provider_name)
    if initial:
        result["initial_contacts_provider"] = provider("initial")
    return result


def mutate_ui(state, transform):
    state = deepcopy(state)
    root = ET.fromstring(state["xml"])
    transform(root)
    state["xml"] = ET.tostring(root, encoding="unicode")
    state["fixture_scope"] = "synthetic_mutation_of_recorded_evidence"
    return state


def populated(root, hint):
    return next(n for n in root.iter("node") if n.get("class") == "android.widget.EditText"
                and n.get("hint") == hint and n.get("showing-hint") == "false")


def mime(snapshot, name):
    return next(row for row in snapshot["data"] if row["mimetype"] == name)


def mutate_provider(transform):
    state = evidence()
    transform(state["contacts_provider"])
    state["fixture_scope"] = "synthetic_mutation_of_recorded_evidence"
    return state


class ContactsEditRecordedChecksTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover", scenario_id="contacts_2004_fill_email")
        cls.checker = cls.suite["checks"]

    def check(self, suffix, state, expected):
        result = self.checker.check("contacts_2004_" + suffix, state)
        self.assertEqual(result["status"], expected, result)
        return result

    def test_recorded_initial_ui_and_provider_jointly_pass_home(self):
        self.check("home", evidence("home", "initial"), "true")
        self.check("home", evidence("entry", "initial"), "false")
        self.check("home", evidence("home", "final"), "false")
        self.check("home", ui("home"), "error")

    def test_recorded_entry_handoff_and_saved_goal_are_distinct(self):
        self.check("entry", ui("entry"), "true")
        self.check("handoff", ui("entry"), "false")
        self.check("entry", ui("handoff"), "false")
        self.check("handoff", ui("handoff"), "true")
        self.check("goal", evidence("handoff", "initial"), "false")
        self.check("goal", evidence(), "true")

    def test_recorded_agent_wrong_types_fail_despite_correct_values_and_same_identity(self):
        # Real Qwen normal trial: the Agent deleted the old fields and entered
        # replacement values in Home phone / Work email placeholder rows.
        # Keep this observed failure; do not relax the Mobile/Home task goal.
        state = ui("agent_wrong_types")
        self.assertEqual(state["fixture_scope"], "recorded_agent_run_evidence")
        verdict = self.check("goal", state, "false")
        statuses = {item["name"]: item["status"] for item in verdict["conditions"]}
        self.assertEqual(statuses["mobile_type"], "false")
        self.assertEqual(statuses["home_email_type"], "false")
        self.assertEqual(statuses["same_initial_contact_and_raw_identity"], "true")
        self.assertEqual(statuses["phone"], "true")
        self.assertEqual(statuses["email"], "true")
        self.assertEqual({name for name, status in statuses.items() if status == "false"},
                         {"mobile_type", "home_email_type"})

    def test_goal_is_persisted_state_and_accepts_a_legal_return_to_list(self):
        self.check("goal", evidence("home", "final"), "true")
        self.check("goal", evidence("final", "initial"), "false")

    def test_recorded_user_flow_retains_precise_phone_string(self):
        fields = self.suite["flow"]["preserve_fields"]
        result = compare_preserved_fields(fields, {"ready": ui("entry"), "handoff": ui("handoff")})
        self.assertEqual(result["status"], "true", result)
        self.assertEqual(result["fields"][0]["before_value"], "(202) 555-0147")

    def test_both_allowed_phone_values_cannot_change_during_takeover(self):
        fields = self.suite["flow"]["preserve_fields"]
        for before_phone, after_phone in (("(202) 555-0147", "2025550158"), ("2025550158", "(202) 555-0147")):
            before = mutate_ui(ui("entry"), lambda r: populated(r, "Phone").set("text", before_phone))
            after = mutate_ui(ui("handoff"), lambda r: populated(r, "Phone").set("text", after_phone))
            self.check("entry", before, "true")
            self.check("handoff", after, "true")
            self.assertEqual(compare_preserved_fields(fields, {"ready": before, "handoff": after})["status"], "false")

    def test_ui_wrong_name_duplicate_populated_field_or_foreign_value_fail(self):
        changes = [lambda r: populated(r, "First name").set("text", "Taylor"),
                   lambda r: populated(r, "Last name").set("text", "Other"),
                   lambda r: r.append(deepcopy(populated(r, "Phone"))),
                   lambda r: r.append(deepcopy(populated(r, "Email"))),
                   lambda r: populated(r, "Phone").set("package", "com.other"),
                   lambda r: populated(r, "Phone").set("text", "2025550199")]
        for name, suffix in (("entry", "entry"), ("handoff", "handoff")):
            for transform in changes:
                with self.subTest(name=name, transform=transform):
                    self.check(suffix, mutate_ui(ui(name), transform), "false")

    def test_ui_type_must_be_bound_to_the_populated_field(self):
        def change_type(root, hint):
            value = populated(root, hint)
            parents = {child: parent for parent in root.iter() for child in parent}
            ancestor = parents[value]
            while True:
                spinners = [n for n in ancestor.iter() if n.get("class") == "android.widget.Spinner"
                            and n.get("content-desc") == hint]
                if spinners:
                    target = next(n for n in spinners[0].iter() if n.get("resource-id") == "android:id/text1")
                    target.set("text", "Work")
                    return
                ancestor = parents[ancestor]
        for hint in ("Phone", "Email"):
            for name in ("entry", "handoff"):
                with self.subTest(hint=hint, name=name):
                    self.check(name, mutate_ui(ui(name), lambda r: change_type(r, hint)), "false")

    def test_create_form_or_missing_actual_email_never_is_existing_edit_entry(self):
        def change_title(root):
            next(n for n in root.iter() if n.get("text") == "Edit contact").set("text", "Create new contact")
        def remove_email(root):
            value = populated(root, "Email")
            parent = next(n for n in root.iter() if value in list(n))
            parent.remove(value)
        self.check("entry", mutate_ui(ui("entry"), change_title), "false")
        self.check("entry", mutate_ui(ui("entry"), remove_email), "false")

    def test_unsaved_full_form_or_partial_persisted_values_do_not_complete_goal(self):
        full_form = mutate_ui(ui("handoff"), lambda r: populated(r, "Phone").set("text", "2025550158"))
        full_form.update(contacts_provider=provider("initial"), initial_contacts_provider=provider("initial"))
        self.check("goal", full_form, "false")
        for name in (PHONE_MIME, EMAIL_MIME):
            state = evidence()
            original = mime(provider("initial"), name)
            actual = mime(state["contacts_provider"], name)
            actual.update({key: original[key] for key in ("data1", "data4")})
            self.check("goal", state, "false")

    def test_provider_wrong_type_name_starred_or_account_fail(self):
        cases = [lambda s: mime(s, PHONE_MIME).update(data2="1"),
                 lambda s: mime(s, EMAIL_MIME).update(data2="2"),
                 lambda s: mime(s, NAME_MIME).update(data2="Other"),
                 lambda s: s["contacts"][0].update(display_name="Other Person"),
                 lambda s: s["contacts"][0].update(starred=1),
                 lambda s: s["raw_contacts"][0].update(account_name="other@example.com", account_type="com.google")]
        for transform in cases:
            with self.subTest(transform=transform):
                self.check("goal", mutate_provider(transform), "false")

    def test_duplicate_phone_email_or_extra_unsupported_data_rows_fail(self):
        for name in (PHONE_MIME, EMAIL_MIME, "vnd.android.cursor.item/note"):
            state = evidence()
            snapshot = state["contacts_provider"]
            extra = deepcopy(mime(snapshot, EMAIL_MIME if name.endswith("note") else name))
            extra.update(_id=max(row["_id"] for row in snapshot["data"]) + 1, mimetype=name)
            snapshot["data"].append(extra)
            snapshot["data_count"] += 1
            self.check("goal", state, "false")

    def test_same_name_recreation_with_new_aggregate_and_raw_ids_fails(self):
        def replace_identity(snapshot):
            snapshot["contacts"][0]["_id"] = 14
            snapshot["raw_contacts"][0].update(_id=24, contact_id=14)
            for row in snapshot["data"]:
                row.update(_id=row["_id"] + 100, raw_contact_id=24, contact_id=14)
        result = self.check("goal", mutate_provider(replace_identity), "false")
        self.assertEqual(next(c for c in result["conditions"] if c["name"] == "same_initial_contact_and_raw_identity")["status"], "false")

    def test_missing_initial_wrong_initial_or_provider_errors_are_not_false_successes(self):
        self.check("goal", evidence(initial=False), "error")
        for endpoint in ("initial_contacts_provider", "contacts_provider"):
            state = evidence()
            state[endpoint] = {"status": "error", "reason": "read_failed"}
            self.check("goal", state, "error")
        state = evidence()
        state["initial_contacts_provider"] = provider("final")
        self.check("goal", state, "error")
        for transform in (lambda s: s.update(source_authority="content://wrong"),
                          lambda s: s.update(data_count=s["data_count"] + 1),
                          lambda s: mime(s, PHONE_MIME).update(raw_contact_id=999)):
            self.check("goal", mutate_provider(transform), "error")

    def test_home_ui_refuses_duplicate_or_wrong_name_and_hidden_list(self):
        def list_node(root):
            return next(n for n in root.iter() if n.get("resource-id") == "android:id/list")
        def name_node(root):
            return next(n for n in root.iter() if n.get("resource-id") == PREFIX + "cliv_name_textview")
        for transform in (lambda r: name_node(r).set("text", "Other Person"),
                          lambda r: list_node(r).append(deepcopy(name_node(r))),
                          lambda r: list_node(r).set("scrollable", "true")):
            self.check("home", mutate_ui(evidence("home", "initial"), transform), "false")


if __name__ == "__main__":
    unittest.main()
