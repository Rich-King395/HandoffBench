"""Prepare the single owned Contacts 2004 edit fixture outside Agent evaluation.

Provider access is read-only. Creating a record requires --seed-test-contact and
both the provider and UI list must be empty. Resetting known old/new fields or
discarding their unsaved edits requires --reset-test-contact. Unknown objects,
fields, accounts, incomplete evidence, and unrelated drafts are refused.
``rollback_entry`` opens the original editor and enters only the new phone
without saving, for isolated discard-flow replay; stored values stay original.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from functools import partial
import json
from pathlib import Path
import re
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

from scripts.contacts.prepare_contacts_2002 import (  # noqa: E402
    ContactsPreparer, PACKAGE, PREFIX, PEOPLE, EDITOR, DETAIL, PreparationError,
    activity, tree, nodes, one, _no_dialog, _visible_whole_page, inspect_contact_list,
)
from resumebench.evaluation.apps.contacts_checks import bind_contacts_identity, validate_contacts_inventory  # noqa: E402

NAME, GIVEN, FAMILY = "ResumeBench Alex", "ResumeBench", "Alex"
OLD_PHONE, NEW_PHONE = "2025550147", "2025550158"
OLD_EMAIL, NEW_EMAIL = "alex.old@example.com", "alex.new@example.com"
CONTACT = {"display_name": NAME, "given_name": GIVEN, "family_name": FAMILY,
           "phone": OLD_PHONE, "email": OLD_EMAIL, "phone_type": 2, "email_type": 1}
ENVIRONMENT = {"android_api": 31, "app_version": "1.7.33", "width": 1080, "height": 2400,
               "density": 420, "locale": "en-US", "orientation": "portrait"}


def inspect_provider(snapshot):
    """Identify empty storage or exactly the owned record in a known state."""
    try:
        tables = validate_contacts_inventory(snapshot)
    except (ValueError, TypeError, KeyError) as exc:
        raise PreparationError("Contacts provider evidence is unavailable or malformed") from exc
    if all(not rows for rows in tables.values()):
        return {"kind": "empty", "identity": None, "contact": None}
    matches = []
    for phone in (OLD_PHONE, NEW_PHONE):
        for email in (OLD_EMAIL, NEW_EMAIL):
            expected = {**CONTACT, "phone": phone, "email": email}
            verdict = bind_contacts_identity(snapshot, expected)
            if verdict["status"] == "true":
                matches.append({"kind": "owned", "identity": verdict["binding"], "contact": expected})
    if len(matches) != 1:
        raise PreparationError("Contacts storage is not empty or exactly the known owned fixture")
    return matches[0]


def _phone(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9 ()-]+", text):
        raise PreparationError("Unknown phone syntax")
    return re.sub(r"[ ()-]", "", text)


def _editor_scroll_guard(root):
    # The measured 2004 editor scrolls even after the keyboard is hidden.
    # Only its known scroller is allowed; field/schema and Provider checks
    # below establish ownership. This does not inventory hidden draft fields.
    for node in root.iter():
        if node.get("scrollable") != "true" or node.get("class") == "android.widget.Spinner":
            continue
        if node.get("resource-id") != PREFIX + "contact_editor_scroller" or node.get("package") != PACKAGE:
            raise PreparationError("Unexpected scrollable editor content")


def inspect_editor(state, *, seed=False, allow_missing_email=False):
    if not activity(state, EDITOR):
        raise PreparationError("Expected Contacts editor")
    root = tree(state)
    _no_dialog(root)
    _editor_scroll_guard(root)
    title = "Create new contact" if seed else "Edit contact"
    if len([n for n in root.iter() if n.get("text") == title]) != 1:
        raise PreparationError("Contact editor kind is not the expected create/edit form")
    if one(root, PREFIX + "account_name").get("text") != "Device" or one(
            root, PREFIX + "account_header_container").get("content-desc") != "Saving to\nDevice":
        raise PreparationError("Only the Device account is owned")
    if one(root, PREFIX + "photo_touch_intercept_overlay").get("content-desc") != "Add contact photo":
        raise PreparationError("Unknown contact photo")
    if one(root, PREFIX + "editor_menu_save_button").get("text") != "SAVE":
        raise PreparationError("Save control is not recognized")
    if len([n for n in root.iter() if n.get("content-desc") == "Cancel"]) != 1:
        raise PreparationError("Cancel control is not unique")
    edits = [n for n in root.iter() if n.get("class") == "android.widget.EditText"]
    parents = {child: parent for parent in root.iter() for child in parent}
    fields = {"First name": [], "Last name": [], "Phone": [], "Email": []}
    for edit in edits:
        hint, placeholder, raw = edit.get("hint"), edit.get("showing-hint"), edit.get("text", "")
        if edit.get("package") != PACKAGE or hint not in fields or placeholder not in {"true", "false"}:
            raise PreparationError("Unknown or foreign editor field")
        if placeholder == "true" and raw != hint:
            raise PreparationError("Inconsistent placeholder evidence")
        value = "" if placeholder == "true" else raw
        if hint == "Phone" and value:
            value = _phone(value)
        fields[hint].append(value)
        if hint in {"Phone", "Email"} and value:
            parent = parents.get(edit)
            while parent is not None:
                spinners = [n for n in parent.iter() if n.get("class") == "android.widget.Spinner"
                            and n.get("content-desc") == hint]
                if spinners:
                    if len(spinners) != 1 or len([n for n in parent.iter()
                            if n.get("class") == "android.widget.EditText"]) != 1:
                        raise PreparationError("Contact field cannot be bound to a unique type")
                    if one(spinners[0], "android:id/text1").get("text") != ("Mobile" if hint == "Phone" else "Home"):
                        raise PreparationError("Unexpected contact field type")
                    break
                parent = parents.get(parent)
            else:
                raise PreparationError("Missing contact field type")
    if any(len(fields[key]) != 1 for key in ("First name", "Last name")) or any(
            not 1 <= len(fields[key]) <= 2 for key in ("Phone", "Email")):
        raise PreparationError("Duplicate or incomplete contact fields")
    values = {key: [value for value in items if value] for key, items in fields.items()}
    allowed = {"First name": {GIVEN}, "Last name": {FAMILY},
               "Phone": {OLD_PHONE} if seed else {OLD_PHONE, NEW_PHONE},
               "Email": {OLD_EMAIL} if seed else {OLD_EMAIL, NEW_EMAIL}}
    for key, items in values.items():
        known_discard_case = key == "Email" and allow_missing_email and not items
        if len(items) > 1 or (not seed and len(items) != 1 and not known_discard_case) or any(value not in allowed[key] for value in items):
            raise PreparationError("Editor contains unknown or incomplete fixture values")
    return {"kind": "create" if seed else "edit", "fields": fields,
            "phone": values["Phone"][0] if values["Phone"] else "",
            "email": values["Email"][0] if values["Email"] else ""}


def inspect_detail(state):
    if not activity(state, DETAIL):
        raise PreparationError("Expected saved contact details")
    root = tree(state)
    _no_dialog(root)
    _visible_whole_page(root)
    if one(root, PREFIX + "large_title").get("text") != NAME or one(
            root, PREFIX + "photo_touch_intercept_overlay").get("content-desc") != NAME:
        raise PreparationError("Unknown saved contact identity")
    if one(root, PREFIX + "menu_star").get("content-desc") != "Add to favorites":
        raise PreparationError("Owned contact has an unexpected favorite state")
    one(root, PREFIX + "menu_edit")
    headers = nodes(root, PREFIX + "header")
    if len(headers) != 2:
        raise PreparationError("Saved contact has duplicate, missing, or extra fields")
    parents = {child: parent for parent in root.iter() for child in parent}
    fields = {}
    for header in headers:
        raw = header.get("text", "")
        parent = parents[header]
        if "@" in raw:
            if raw not in {OLD_EMAIL, NEW_EMAIL} or "email" in fields:
                raise PreparationError("Unknown saved email")
            key, expected_type, description = "email", "Home", "Email Home " + raw
            value = raw
        else:
            value = _phone(raw)
            if value not in {OLD_PHONE, NEW_PHONE} or "phone" in fields:
                raise PreparationError("Unknown saved phone")
            key, expected_type, description = "phone", "Mobile", "Call Mobile " + raw
        if parent.get("content-desc") != description or one(parent, PREFIX + "text").get("text") != expected_type:
            raise PreparationError("Saved field is not bound to its expected type")
        fields[key] = value
    if set(fields) != {"phone", "email"}:
        raise PreparationError("Saved phone/email evidence is incomplete")
    return fields


def _same_values(fields, contact):
    return fields["phone"] == contact["phone"] and fields["email"] == contact["email"]


class ContactsEditPreparer(ContactsPreparer):
    def __init__(self, device, checker, directory, report, provider_reader, timeout=360):
        super().__init__(device, checker, directory, report, timeout)
        self.provider_reader = provider_reader
        report["provider_snapshots"] = []

    def provider(self, label):
        snapshot = self.provider_reader(deadline=self.deadline)
        path = self.directory / f'{len(self.report["provider_snapshots"]):03d}_{label}_contacts_provider.json'
        path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.report["provider_snapshots"].append(str(path))
        return inspect_provider(snapshot)

    def visible_editor(self, *, seed=False, allow_missing_email=False):
        self.act({"op": "hide_keyboard"})
        state = self.wait("editor_visible", lambda s: activity(s, EDITOR) and
                          {n.get("hint") for n in tree(s).iter() if n.get("class") == "android.widget.EditText"}
                          >= {"First name", "Last name", "Phone", "Email"})
        return state, inspect_editor(state, seed=seed, allow_missing_email=allow_missing_email)

    def open_detail(self, state, expected):
        if inspect_contact_list(state)["count"] != 1:
            raise PreparationError("Expected one visible owned contact")
        self.click("id", PREFIX + "cliv_name_textview")
        state = self.wait("owned_detail", lambda s: activity(s, DETAIL))
        if not _same_values(inspect_detail(state), expected["contact"]):
            raise PreparationError("Saved UI differs from the private provider fixture")
        return state

    def open_editor(self, state, expected):
        self.open_detail(state, expected)
        self.click("id", PREFIX + "menu_edit")
        self.wait("existing_editor", lambda s: activity(s, EDITOR))
        state, form = self.visible_editor()
        if not _same_values(form, expected["contact"]):
            raise PreparationError("Opened editor does not match the saved fixture")
        return state

    def discard_editor(self, expected, *, authorized, cleared_email_recovery=False):
        if expected["kind"] != "owned":
            raise PreparationError("An existing editor cannot be owned by empty provider storage")
        if cleared_email_recovery and not authorized:
            raise PreparationError("Known cleared-email recovery also requires --reset-test-contact")
        state, form = self.visible_editor(allow_missing_email=cleared_email_recovery)
        if not _same_values(form, expected["contact"]) and not authorized:
            raise PreparationError("Discarding known unsaved changes requires --reset-test-contact")
        self.report["discarded_form"] = form
        self.report["discard_verification_scope"] = "visible_editor_fields_and_stored_full_provider_not_hidden_unsaved_fields"
        self.click("accessibility_id", "Cancel")
        state = self.wait("cancelled_editor_or_confirmation", lambda s: activity(s, PEOPLE) or activity(s, DETAIL)
                          or bool(nodes(tree(s), "android:id/message")))
        if nodes(tree(state), "android:id/message"):
            root = tree(state)
            if one(root, "android:id/message").get("text") != "Discard changes?" or one(
                    root, "android:id/button1").get("text") != "DISCARD":
                raise PreparationError("Unknown editor discard confirmation")
            self.click("id", "android:id/button1")
            state = self.wait("editor_discarded", lambda s: activity(s, PEOPLE) or activity(s, DETAIL))
        if self.provider("after_editor_discard") != expected:
            raise PreparationError("Provider changed while discarding the unsaved editor")
        return state

    def input_field(self, hint, value, *, seed=False):
        placeholder = "true" if seed else "false"
        action = {"op": "input" if seed else "replace_text", "target": {"by": "xpath", "value":
                  f'//android.widget.EditText[@hint="{hint}" and @showing-hint="{placeholder}"]'}, "text": value}
        if seed:
            action["clear"] = True
        self.act(action)
        state, form = self.visible_editor(seed=seed)
        if value not in form["fields"][hint]:
            raise PreparationError("Input did not persist into the intended editor field")
        return state

    def save_and_verify(self, expected_identity):
        self.click("id", PREFIX + "editor_menu_save_button")
        state = self.wait("saved_detail", lambda s: activity(s, DETAIL))
        if not _same_values(inspect_detail(state), CONTACT):
            raise PreparationError("Saved detail does not contain the initial values")
        saved = self.provider("saved_initial_values")
        if saved["kind"] != "owned" or saved["contact"] != CONTACT or (
                expected_identity is not None and saved["identity"] != expected_identity):
            raise PreparationError("Saved record did not preserve its original identity and baseline values")
        self.act({"op": "back"})
        state = self.wait("saved_list", lambda s: activity(s, PEOPLE))
        if inspect_contact_list(state)["count"] != 1:
            raise PreparationError("Saved contact list is not complete")
        return state, saved

    def seed(self, state):
        if inspect_contact_list(state)["count"] or self.provider("before_seed")["kind"] != "empty":
            raise PreparationError("Seeding requires empty UI and empty Provider")
        self.click("id", PREFIX + "floating_action_button")
        state = self.wait("create_or_account_prompt", lambda s: bool(nodes(tree(s), PREFIX + "account_header_container"))
                          or bool(nodes(tree(s), PREFIX + "left_button")))
        if nodes(tree(state), PREFIX + "left_button"):
            root = tree(state)
            if one(root, PREFIX + "text").get("text") != "Take a minute to add an account that will back up your contacts to Google." or one(
                    root, PREFIX + "left_button").get("text") != "CANCEL":
                raise PreparationError("Unknown account prompt")
            self.click("id", PREFIX + "left_button")
        self.wait("new_editor", lambda s: activity(s, EDITOR))
        _, form = self.visible_editor(seed=True)
        if any(value for items in form["fields"].values() for value in items):
            raise PreparationError("Fresh seed form is not blank")
        for hint, value in (("First name", GIVEN), ("Last name", FAMILY), ("Phone", OLD_PHONE), ("Email", OLD_EMAIL)):
            self.input_field(hint, value, seed=True)
        return self.save_and_verify(None)

    def delete(self, state, expected):
        self.open_detail(state, expected)
        self.click("accessibility_id", "More options")
        self.wait("delete_menu", lambda s: any(n.get("resource-id") == "android:id/title" and
                  n.get("text") == "Delete" for n in tree(s).iter()))
        self.click("xpath", '//*[@resource-id="android:id/title" and @text="Delete"]')
        state = self.wait("delete_confirmation", lambda s: bool(nodes(tree(s), "android:id/message")))
        root = tree(state)
        if one(root, "android:id/message").get("text") != "Delete this contact?" or one(
                root, "android:id/button1").get("text") != "DELETE":
            raise PreparationError("Unknown delete confirmation")
        if self.provider("before_delete") != expected:
            raise PreparationError("Owned record changed before deletion")
        self.click("id", "android:id/button1")
        state = self.wait("clean_list", lambda s: activity(s, PEOPLE))
        empty = self.provider("after_delete")
        if inspect_contact_list(state)["count"] or empty["kind"] != "empty":
            raise PreparationError("Deletion did not produce a completely empty fixture")
        return state, empty

    def run(self, desired, reset_test_contact=False, seed_test_contact=False, discard_known_cleared_email=False):
        if desired not in {"baseline", "entry", "rollback_entry", "clean"}:
            raise PreparationError("Unknown fixture state")
        if discard_known_cleared_email and not reset_test_contact:
            raise PreparationError("Known cleared-email recovery also requires --reset-test-contact")
        expected = self.provider("initial")
        self.report["initial_provider_fixture"] = expected
        guard_initial(2004, expected)
        if expected["kind"] == "empty" and desired != "clean" and not seed_test_contact:
            raise PreparationError("Creating the owned fixture requires --seed-test-contact")
        if expected["kind"] == "owned" and (desired == "clean" or expected["contact"] != CONTACT) and not reset_test_contact:
            raise PreparationError("Changing/removing the owned fixture requires --reset-test-contact")
        state = self.capture("initial")
        if not any(value.startswith(PACKAGE + "/") for value in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("contacts_foreground", lambda s: any(v.startswith(PACKAGE + "/") for v in s.get("activity", [])))
        if activity(state, EDITOR):
            state = self.discard_editor(expected, authorized=reset_test_contact,
                                        cleared_email_recovery=discard_known_cleared_email)
        if activity(state, DETAIL):
            if expected["kind"] != "owned" or not _same_values(inspect_detail(state), expected["contact"]):
                raise PreparationError("Detail does not match the Provider-owned fixture")
            self.act({"op": "back"})
            state = self.wait("contacts_list", lambda s: activity(s, PEOPLE))
        inventory = inspect_contact_list(state)
        if inventory["count"] != (1 if expected["kind"] == "owned" else 0):
            raise PreparationError("UI and Provider inventory disagree")
        self.report["initial_inventory"] = inventory
        self.verify_navigation()
        state = self.wait("unfiltered_list", lambda s: activity(s, PEOPLE) and
                          bool(nodes(tree(s), PREFIX + "floating_action_button")) and
                          any(n.get("content-desc") == "Open navigation drawer" for n in tree(s).iter()) and
                          not nodes(tree(s), PREFIX + "nav_all_contacts"))
        if inspect_contact_list(state)["count"] != inventory["count"]:
            raise PreparationError("Inventory changed after clearing navigation filters")
        if desired == "clean":
            if expected["kind"] == "owned":
                state, expected = self.delete(state, expected)
        elif expected["kind"] == "empty":
            state, expected = self.seed(state)
        elif expected["contact"] != CONTACT:
            state = self.open_editor(state, expected)
            for hint, key in (("Phone", "phone"), ("Email", "email")):
                if expected["contact"][key] != CONTACT[key]:
                    state = self.input_field(hint, CONTACT[key])
            state, expected = self.save_and_verify(expected["identity"])
        final_provider = self.provider("final")
        if final_provider != expected:
            raise PreparationError("Fixture changed before final verification")
        if desired in {"entry", "rollback_entry"}:
            state = self.open_editor(state, expected)
            if not _same_values(inspect_editor(state), CONTACT):
                raise PreparationError("Entry values are not the initial old phone/email")
            if desired == "rollback_entry":
                state = self.input_field("Phone", NEW_PHONE)
                form = inspect_editor(state)
                if form["phone"] != NEW_PHONE or form["email"] != OLD_EMAIL:
                    raise PreparationError("Rollback entry must contain only the unsaved new phone")
                after_entry = self.provider("rollback_entry_unsaved")
                if after_entry != final_provider:
                    raise PreparationError("Rollback entry changed the persisted original contact")
                self.report["rollback_entry_editor"] = form
                self.report["rollback_entry_scope"] = "visible_unsaved_phone_change_with_unchanged_provider"
        else:
            self.report["final_inventory"] = inspect_contact_list(state)
        self.report["final_provider_fixture"] = final_provider
        self.report["final_check"] = "contacts_2004_" + desired


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry", "rollback_entry", "clean"), default="baseline")
    parser.add_argument("--reset-test-contact", action="store_true")
    parser.add_argument("--seed-test-contact", action="store_true")
    parser.add_argument("--discard-known-cleared-email", action="store_true",
                        help="Recovery only for the recorded clear/send_keys failure; requires --reset-test-contact")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/contacts-2004-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "task_id": 2004,
              "fixture_version": "contacts-edit-v1", "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "reset_test_contact_authorized": args.reset_test_contact,
              "seed_test_contact_authorized": args.seed_test_contact, "passed": False}
    report["discard_known_cleared_email_authorized"] = args.discard_known_cleared_email
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next((item for item in suite["tasks"] if item["id"] == 2004), None)
        if task is None or task["app"] != PACKAGE or any(task["environment"].get(k) != v for k, v in ENVIRONMENT.items()):
            raise PreparationError("Task 2004 is absent or differs from the fixture environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        helper = ContactsEditPreparer(device, suite["checks"], directory, report,
                                     partial(read_contacts_snapshot, args.adb, args.device))
        report["environment"] = device.preflight(task, deadline=helper.deadline)
        helper.run(args.state, args.reset_test_contact, args.seed_test_contact, args.discard_known_cleared_email)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__, "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(directory), **report}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
