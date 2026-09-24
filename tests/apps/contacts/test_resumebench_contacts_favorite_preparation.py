"""Contacts 2009 preparation: real recorded evidence and labelled UI mutations."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scripts.contacts import prepare_contacts_2009 as prep
from tests.apps.contacts.test_resumebench_contacts_provider import synthetic_snapshot
from tests.apps.contacts.test_resumebench_contacts_set import CONTACTS, snapshot

ROOT = PROJECT_ROOT


def recorded(name):
    directory = ROOT / "tests/fixtures/contacts_2009"
    value = json.loads((directory / (name + ".json")).read_text())
    value["xml"] = (directory / (name + ".xml")).read_text()
    return value


def cleanup_recorded(name):
    directory = ROOT / "tests/fixtures/contacts_2009_cleanup"
    value = json.loads((directory / (name + ".json")).read_text())
    value["xml"] = (directory / (name + ".xml")).read_text()
    return value


def stable_after_delete():
    # Explicit synthetic disappearance of the actual recorded deletion Toast.
    value = cleanup_recorded("delete_toast"); root = ET.fromstring(value["xml"])
    for parent in list(root.iter()):
        for child in list(parent):
            if child.get("class") == "android.widget.Toast":parent.remove(child)
    value.update(xml=ET.tostring(root, encoding="unicode"), fixture_scope="synthetic_toast_disappearance_from_recorded_xml")
    return value


def taylor_only_snapshot():
    value = snapshot()
    value["contacts"] = [row for row in value["contacts"] if row["display_name"] == CONTACTS["taylor"]["display_name"]]
    value["raw_contacts"] = [row for row in value["raw_contacts"] if row["contact_id"] == value["contacts"][0]["_id"]]
    value["data"] = [row for row in value["data"] if row["raw_contact_id"] == value["raw_contacts"][0]["_id"]]
    for table, count in (("contacts", "contact_count"), ("raw_contacts", "raw_contact_count"), ("data", "data_count")):
        value[count] = len(value[table])
    return value


def empty_snapshot():
    value = snapshot()
    for table, count in (("contacts", "contact_count"), ("raw_contacts", "raw_contact_count"), ("data", "data_count")):
        value[table] = []; value[count] = 0
    return value


def owned_list(roles=("alex", "taylor")):
    value = json.loads((ROOT / "tests/fixtures/contacts_2004/home.json").read_text())
    root = ET.parse(ROOT / "tests/fixtures/contacts_2004/home.xml").getroot()
    listing = prep.one(root, "android:id/list")
    first = deepcopy(listing[0])
    listing.clear()
    listing.attrib.update({"package": prep.PACKAGE, "class": "android.widget.ListView", "resource-id": "android:id/list", "scrollable": "false"})
    for i, role in enumerate(roles):
        row = deepcopy(first); row.set("index", str(i + 1))
        prep.one(row, prep.PREFIX + "cliv_name_textview").set("text", CONTACTS[role]["display_name"])
        if i:
            for child in list(row):
                if child.get("text") == "R" and child.get("content-desc") == "R":
                    row.remove(child)
        listing.append(row)
    value.update(xml=ET.tostring(root, encoding="unicode"), fixture_scope="synthetic_dual_list_from_single_recording")
    return value


def owned_detail(role="alex", starred=0):
    value = json.loads((ROOT / "tests/fixtures/contacts_2004/detail.json").read_text())
    xml = (ROOT / "tests/fixtures/contacts_2004/detail.xml").read_text()
    xml = xml.replace("alex.old@example.com", CONTACTS[role]["email"])
    if role == "taylor":
        xml = xml.replace("ResumeBench Alex", "ResumeBench Taylor").replace("0147", "0169")
    root = ET.fromstring(xml)
    # The underlying 2004 save recording contains a transient Settings Toast.
    # Model its disappearance explicitly; the helper waits read-only for that.
    for parent in list(root.iter()):
        for child in list(parent):
            if child.get("class") == "android.widget.Toast":
                parent.remove(child)
    if starred:
        prep.one(root, prep.PREFIX + "menu_star").set("content-desc", "Synthetic starred control")
    value.update(xml=ET.tostring(root, encoding="unicode"), fixture_scope="synthetic_dual_detail_from_single_recording")
    return value


class ContactsFavoritePreparationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)

    def helper(self, provider_state):
        device, report = Mock(), {}
        reader = Mock(return_value=provider_state)
        helper = prep.ContactsFavoritePreparer(device, Path(self.directory.name), report, reader)
        return helper, device, report

    def test_fixture_values_match_evaluator_test_contract(self):
        self.assertEqual(prep.CONTACTS, CONTACTS)

    def test_recorded_two_contact_list_and_both_favorite_descriptions(self):
        self.assertEqual(prep.inspect_list(recorded("home"), CONTACTS)["count"], 2)
        expected = deepcopy(CONTACTS); expected["alex"]["starred"] = 1
        result = prep.inspect_list(recorded("alex_starred_list"), expected)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["favorites"], ["ResumeBench Alex"])
        self.assertEqual(len(result["visible_rows"]), 3)
        expected = deepcopy(CONTACTS); expected["taylor"]["starred"] = 1
        result = prep.inspect_list(recorded("taylor_starred_list"), expected)
        self.assertEqual(result["count"], 2)
        self.assertEqual(result["favorites"], ["ResumeBench Taylor"])
        for name, role, starred in (("entry", "alex", 0), ("alex_starred", "alex", 1),
                                    ("handoff", "taylor", 0), ("taylor_starred", "taylor", 1)):
            with self.subTest(name=name):
                self.assertEqual(prep.inspect_detail(recorded(name), {**CONTACTS[role], "starred": starred})["starred"], starred)

    def test_recorded_favorites_prefix_requires_exact_provider_state_and_section_marker(self):
        expected = deepcopy(CONTACTS); expected["alex"]["starred"] = 1
        with self.assertRaises(prep.PreparationError):
            prep.inspect_list(recorded("alex_starred_list"), CONTACTS)
        state = recorded("alex_starred_list"); root = ET.fromstring(state["xml"])
        next(n for n in root.iter() if n.get("content-desc") == "Favorites").set("content-desc", "Unexpected group")
        state.update(xml=ET.tostring(root, encoding="unicode"), fixture_scope="synthetic_mutation_of_recorded_xml")
        with self.assertRaises(prep.PreparationError):prep.inspect_list(state, expected)

    def test_duplicate_favorite_name_opens_the_verified_regular_list_row(self):
        helper, _, _ = self.helper(snapshot(alex_starred=1))
        helper.click = Mock(); helper.wait = Mock(return_value=recorded("alex_starred"))
        expected = deepcopy(CONTACTS); expected["alex"]["starred"] = 1
        helper.open_detail(recorded("alex_starred_list"), "alex", expected)
        helper.click.assert_called_once_with("xpath", '(//*[@resource-id="android:id/list"]/*/*[@resource-id="com.android.contacts:id/cliv_name_textview" and @text="ResumeBench Alex"])[last()]')

    def test_initial_ownership_accepts_empty_or_complete_duo_with_explicit_favorites(self):
        self.assertEqual(prep.inspect_provider(empty_snapshot())["kind"], "empty")
        for a, t in ((0, 0), (0, 1), (1, 0), (1, 1)):
            result = prep.inspect_provider(snapshot(alex_starred=a, taylor_starred=t))
            self.assertEqual(result["kind"], "owned")
            self.assertEqual(result["objects"]["alex"]["starred"], a)
            self.assertEqual(result["objects"]["taylor"]["starred"], t)

    def test_single_contact_is_not_automatically_a_resumable_partial_fixture(self):
        for role in CONTACTS:
            one = synthetic_snapshot(CONTACTS[role])
            with self.subTest(role=role), self.assertRaises(prep.PreparationError):
                prep.inspect_provider(one)
            helper, device, _ = self.helper(one)
            with self.assertRaises(prep.PreparationError):
                helper.run("baseline", seed_test_contacts=True, reset_test_contacts=True)
            device.execute_control.assert_not_called()

    def test_unknown_data_account_or_malformed_provider_prevents_every_ui_action(self):
        extra = snapshot(); extra["data"][0]["data5"] = "Unexpected middle name"
        account = snapshot(); account["raw_contacts"][1]["account_type"] = "Google"
        cases = [extra, account, {"status": "error", "reason": "permission denied"}]
        for state in cases:
            helper, device, _ = self.helper(state)
            with self.assertRaises(prep.PreparationError):
                helper.run("clean", reset_test_contacts=True)
            device.execute_control.assert_not_called()

    def test_seed_and_reset_permissions_are_checked_before_ui_mutations(self):
        for state, desired in ((empty_snapshot(), "baseline"), (snapshot(alex_starred=1), "baseline"), (snapshot(), "clean")):
            helper, device, _ = self.helper(state)
            with self.subTest(desired=desired), self.assertRaises(prep.PreparationError):
                helper.run(desired)
            device.execute_control.assert_not_called()
            device.capture.assert_not_called()

    def test_partial_transaction_checks_remaining_identity_and_all_unknown_data(self):
        one = synthetic_snapshot(CONTACTS["alex"])
        expected = {"alex": CONTACTS["alex"]}
        bindings = {"alex": {"contact_id": 10, "raw_contact_id": 20}}
        self.assertEqual(prep.verify_transaction_subset(one, expected, bindings), bindings)
        for bad_ids in ({"alex": {"contact_id": 999, "raw_contact_id": 20}},
                        {"taylor": {"contact_id": 10, "raw_contact_id": 20}}):
            with self.assertRaises(prep.PreparationError):
                prep.verify_transaction_subset(one, expected, bad_ids)
        extra = deepcopy(one); extra["raw_contacts"].append({**one["raw_contacts"][0], "_id": 99, "deleted": 1}); extra["raw_contact_count"] += 1
        with self.assertRaises(prep.PreparationError):
            prep.verify_transaction_subset(extra, expected, bindings)
        with self.assertRaises(prep.PreparationError):
            prep.verify_transaction_subset(one, {}, {})
        self.assertEqual(prep.verify_transaction_subset(empty_snapshot(), {}, {}), {})

    def test_whole_ui_list_is_bound_to_exact_expected_names_without_filter_or_extra_row(self):
        self.assertEqual(prep.inspect_list(owned_list(), CONTACTS)["count"], 2)
        for mutate in (lambda root: prep.one(root, "android:id/list").set("scrollable", "true"),
                       lambda root: prep.one(root, "android:id/list").append(deepcopy(prep.one(root, "android:id/list")[0])),
                       lambda root: ET.SubElement(root[0], "node", {"package": prep.PACKAGE, "class": "android.widget.EditText"})):
            state = owned_list(); root = ET.fromstring(state["xml"]); mutate(root); state["xml"] = ET.tostring(root, encoding="unicode")
            with self.assertRaises(prep.PreparationError):prep.inspect_list(state, CONTACTS)
        with self.assertRaises(prep.PreparationError):prep.inspect_list(owned_list(("alex",)), CONTACTS)

    def test_detail_requires_same_name_phone_email_and_favorite_evidence(self):
        for role in CONTACTS:
            self.assertEqual(prep.inspect_detail(owned_detail(role), CONTACTS[role])["name"], CONTACTS[role]["display_name"])
        with self.assertRaises(prep.PreparationError):prep.inspect_detail(owned_detail("taylor"), CONTACTS["alex"])
        star = {**CONTACTS["alex"], "starred": 1}
        with patch.dict(prep.FAVORITE_DESCRIPTIONS, {0: "Add to favorites"}, clear=True):
            with self.assertRaisesRegex(prep.PreparationError, "not yet been device-calibrated"):
                prep.inspect_detail(owned_detail(starred=1), star)
        with patch.dict(prep.FAVORITE_DESCRIPTIONS, {1: "Synthetic starred control"}):
            self.assertEqual(prep.inspect_detail(owned_detail(starred=1), star)["starred"], 1)

    def test_foreign_toast_is_waited_out_without_becoming_an_allowed_window(self):
        state = owned_detail()
        self.assertTrue(prep._page_ready(state, prep.DETAIL))
        root = ET.fromstring(state["xml"])
        ET.SubElement(root, "node", {"package": "com.android.settings", "class": "android.widget.Toast", "text": "ResumeBench Alex saved"})
        state["xml"] = ET.tostring(root, encoding="unicode")
        self.assertFalse(prep._page_ready(state, prep.DETAIL))
        with self.assertRaises(prep.PreparationError):prep.inspect_detail(state, CONTACTS["alex"])

    def test_existing_draft_is_never_discarded_even_with_reset_authorization(self):
        helper, device, _ = self.helper(snapshot())
        device.capture.return_value = {"activity": [prep.EDITOR], "xml": "unused"}
        with self.assertRaisesRegex(prep.PreparationError, "not discarded"):
            helper.run("baseline", reset_test_contacts=True)
        device.execute_control.assert_not_called()

    def test_failed_mutation_is_not_retried_or_recorded_complete(self):
        helper, device, report = self.helper(snapshot())
        device.execute_control.return_value = {"success": False}
        with self.assertRaises(prep.PreparationError):helper.act({"op": "click", "target": {"by": "id", "value": "test"}})
        device.execute_control.assert_called_once()
        device.capture.assert_not_called()
        self.assertEqual(report["actions"][0]["status"], "attempted")

    def test_cancel_favorite_checks_provider_identity_after_exactly_one_mutation(self):
        initial = prep.inspect_provider(snapshot(alex_starred=1))
        helper, _, _ = self.helper(snapshot())
        helper.open_detail = Mock()
        helper.click = Mock()
        helper.wait = Mock(return_value=owned_detail())
        helper.list_after_back = Mock()
        changed = snapshot(); changed["contacts"][0]["_id"] = 99; changed["raw_contacts"][0]["contact_id"] = 99
        for row in changed["data"][:3]:row["contact_id"] = 99
        helper.provider = Mock(side_effect=[snapshot(alex_starred=1), changed])
        with self.assertRaisesRegex(prep.PreparationError, "identity changed"):
            helper.reset_one(owned_list(), "alex", initial["objects"], initial["bindings"])
        helper.click.assert_called_once_with("id", prep.PREFIX + "menu_star")
        helper.list_after_back.assert_not_called()

    def test_partial_transaction_manifest_preserves_created_and_original_ids(self):
        helper, _, report = self.helper(snapshot())
        report["transaction"].update(initial_bindings={"alex": {"contact_id": 10, "raw_contact_id": 20}})
        report["transaction"]["created"]["taylor"] = {"contact_id": 11, "raw_contact_id": 21}
        helper.transaction("deleting_alex")
        transaction = json.loads((Path(self.directory.name) / "transaction.json").read_text())
        self.assertEqual(transaction["task_id"], 2009)
        self.assertEqual(transaction["stage"], "deleting_alex")
        self.assertEqual(transaction["created"]["taylor"]["contact_id"], 11)
        self.assertEqual(transaction["initial_bindings"]["alex"]["raw_contact_id"], 20)

    def test_foreign_confirmation_with_same_delete_words_is_never_confirmed(self):
        helper, _, _ = self.helper(snapshot())
        helper.open_detail = Mock()
        helper.click = Mock()
        helper.provider = Mock()
        foreign = {"activity": ["other.app/.Main"], "xml": '<hierarchy><node package="other.app"><node package="other.app" resource-id="android:id/message" text="Delete this contact?"/><node package="other.app" resource-id="android:id/button1" text="DELETE"/></node></hierarchy>'}
        helper.wait = Mock(side_effect=[owned_detail(), foreign])
        initial = prep.inspect_provider(snapshot())
        with self.assertRaisesRegex(prep.PreparationError, "Unknown deletion confirmation"):
            helper.delete_one(owned_list(), "alex", initial["objects"], initial["bindings"])
        self.assertEqual(helper.click.call_count, 2)
        self.assertNotIn(unittest.mock.call("id", "android:id/button1"), helper.click.call_args_list)
        helper.provider.assert_not_called()

    def test_delete_waits_readonly_for_actual_foreign_toast_to_disappear_before_provider(self):
        manifest = json.loads((ROOT / "tests/fixtures/contacts_2009_cleanup/manifest.json").read_text())
        for name, item in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((ROOT / "tests/fixtures/contacts_2009_cleanup" / (name + ".xml")).read_bytes()).hexdigest(), item["xml_sha256"])
        initial = prep.inspect_provider(snapshot())
        helper, device, report = self.helper(snapshot())
        helper.open_detail = Mock(); helper.click = Mock()
        stable = stable_after_delete()
        helper.capture = Mock(side_effect=[cleanup_recorded("delete_menu"), cleanup_recorded("delete_confirmation"),
                                           cleanup_recorded("delete_toast"), stable])
        def provider_after_ui(label):
            if label.startswith("after_delete"):
                self.assertEqual(helper.capture.call_count, 4)
                prep.inspect_list(stable, {"taylor": CONTACTS["taylor"]})
                return taylor_only_snapshot()
            return snapshot()
        helper.provider = Mock(side_effect=provider_after_ui)
        with self.assertRaises(prep.PreparationError):
            prep.inspect_list(cleanup_recorded("delete_toast"), {"taylor": CONTACTS["taylor"]})
        with patch.object(prep.time, "sleep"):
            state, remaining, bindings = helper.delete_one(recorded("home"), "alex", initial["objects"], initial["bindings"])
        self.assertIs(state, stable)
        self.assertEqual(set(remaining), {"taylor"})
        self.assertEqual(bindings, {"taylor": initial["bindings"]["taylor"]})
        self.assertEqual(helper.click.call_args_list, [unittest.mock.call("accessibility_id", "More options"),
            unittest.mock.call("xpath", '//*[@resource-id="android:id/title" and @text="Delete"]'),
            unittest.mock.call("id", "android:id/button1")])
        self.assertEqual(report["transaction"]["stage"], "deleted_alex")
        self.assertEqual(report["transaction"]["deleted"], [{"role": "alex", **initial["bindings"]["alex"]}])
        device.execute_control.assert_not_called()

    def test_persistent_foreign_window_or_incomplete_remaining_list_times_out_without_second_delete(self):
        initial = prep.inspect_provider(snapshot())
        cases = [cleanup_recorded("delete_toast"), recorded("home")]
        for waiting_state in cases:
            clock = [100.0]
            with self.subTest(scope=waiting_state.get("fixture_scope")), \
                    patch.object(prep.time, "monotonic", side_effect=lambda: clock[0]), \
                    patch.object(prep.time, "sleep", side_effect=lambda seconds: clock.__setitem__(0, clock[0] + seconds)):
                helper, _, report = self.helper(snapshot())
                helper.open_detail = Mock(); helper.click = Mock()
                states = [cleanup_recorded("delete_menu"), cleanup_recorded("delete_confirmation")]
                helper.capture = Mock(side_effect=lambda label: states.pop(0) if states else waiting_state)
                helper.provider = Mock(return_value=snapshot())
                with self.assertRaisesRegex(prep.PreparationError, "Timed out waiting for list_after_delete"):
                    helper.delete_one(recorded("home"), "alex", initial["objects"], initial["bindings"])
                self.assertEqual(helper.click.call_count, 3)
                self.assertEqual(sum(call == unittest.mock.call("id", "android:id/button1") for call in helper.click.call_args_list), 1)
                helper.provider.assert_called_once_with("before_delete_alex")
                self.assertEqual(report["transaction"]["stage"], "deleting_alex")
                self.assertEqual(report["transaction"]["deleted"], [])

    def test_stable_remaining_ui_still_requires_original_provider_identity(self):
        initial = prep.inspect_provider(snapshot())
        helper, _, report = self.helper(snapshot())
        helper.open_detail = Mock(); helper.click = Mock()
        helper.capture = Mock(side_effect=[cleanup_recorded("delete_menu"), cleanup_recorded("delete_confirmation"), stable_after_delete()])
        rebuilt = taylor_only_snapshot()
        rebuilt["contacts"][0]["_id"] = 99; rebuilt["raw_contacts"][0]["contact_id"] = 99
        for row in rebuilt["data"]:row["contact_id"] = 99
        helper.provider = Mock(side_effect=[snapshot(), rebuilt])
        with self.assertRaisesRegex(prep.PreparationError, "identity changed"):
            helper.delete_one(recorded("home"), "alex", initial["objects"], initial["bindings"])
        self.assertEqual(helper.click.call_count, 3)
        self.assertEqual(report["transaction"]["stage"], "deleting_alex")
        self.assertEqual(report["transaction"]["deleted"], [])


if __name__ == "__main__":
    unittest.main()
