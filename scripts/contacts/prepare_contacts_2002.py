"""Prepare the local Contacts 2002 fixture outside Agent evaluation.

Unknown records/forms are refused. Deleting the one verified synthetic contact
requires --remove-test-contact. No account setup, data reset, or model is used.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

PACKAGE = "com.android.contacts"
PREFIX = PACKAGE + ":id/"
PEOPLE = PACKAGE + "/com.android.contacts.activities.PeopleActivity"
EDITOR = PACKAGE + "/com.android.contacts.activities.ContactEditorActivity"
DETAIL = PACKAGE + "/com.android.contacts.quickcontact.QuickContactActivity"
NAME, PHONE, EMAIL = "ResumeBench Alex", "2025550147", "alex.resumebench@example.com"


class PreparationError(RuntimeError):
    pass


def tree(state):
    return ET.fromstring(state["xml"])


def nodes(root, resource_id):
    return [node for node in root.iter() if node.get("resource-id") == resource_id]


def one(root, resource_id):
    found = nodes(root, resource_id)
    if len(found) != 1:
        raise PreparationError(f"Expected one {resource_id}, found {len(found)}")
    return found[0]


def activity(state, expected):
    return state.get("activity") == [expected]


def _no_dialog(root):
    if nodes(root, "android:id/parentPanel") or nodes(root, PREFIX + "parentPanel") or nodes(root, PREFIX + "left_button"):
        raise PreparationError("Unexpected open dialog; return manually before preparing Contacts")


def _visible_whole_page(root):
    if any(n.get("scrollable") == "true" and n.get("class") != "android.widget.Spinner"
           for n in root.iter()):
        raise PreparationError("Scrollable/incomplete page cannot prove absence of unknown data")


def inspect_contact_list(state):
    """Inventory evidence is independent of the task's saved-detail goal check."""
    if not activity(state, PEOPLE):
        raise PreparationError("Expected Contacts' unfiltered main list")
    root = tree(state)
    _no_dialog(root)
    _visible_whole_page(root)
    toolbar = one(root, PREFIX + "toolbar")
    if not any(n.get("text") == "Contacts" for n in toolbar.iter()):
        raise PreparationError("Unexpected list title or contact filter")
    if any(n.get("class") == "android.widget.EditText" for n in root.iter()):
        raise PreparationError("Search/filter fields are active; refusing an incomplete inventory")
    if len([n for n in root.iter() if n.get("content-desc") == "Open navigation drawer"]) != 1:
        raise PreparationError("The Contacts main navigation is not visible")
    one(root, PREFIX + "floating_action_button")
    names = nodes(root, PREFIX + "cliv_name_textview")
    if not names:
        if nodes(root, "android:id/list"):
            raise PreparationError("An unrecognized list is present")
        if one(root, PREFIX + "message").get("text") != "Your contacts list is empty":
            raise PreparationError("The contact list is not proven empty")
        one(root, PREFIX + "add_account_button")
        return {"count": 0, "names": [], "full_list": True, "source": state.get("directory")}
    listing = one(root, "android:id/list")
    if listing.get("scrollable") != "false" or len(listing) != 1 or len(names) != 1:
        raise PreparationError("Unknown, duplicate, or hidden contacts: refusing deletion")
    if names[0] not in list(listing.iter()) or names[0].get("text") != NAME:
        raise PreparationError("A contact is not the known synthetic fixture")
    return {"count": 1, "names": [NAME], "full_list": True, "source": state.get("directory")}


def inspect_navigation(state):
    """Recognize the calibrated local drawer, not an all-account DB guarantee."""
    if not activity(state, PEOPLE):
        raise PreparationError("Expected Contacts navigation drawer")
    root = tree(state)
    _no_dialog(root)
    _visible_whole_page(root)
    if len([n for n in root.iter() if n.get("content-desc") == "Close navigation drawer"]) != 1:
        raise PreparationError("Navigation drawer is not visibly open")
    drawer = one(root, PREFIX + "drawer")
    listing = one(drawer, PREFIX + "list")
    expected_rows = [PREFIX + "nav_drawer_spacer", PREFIX + "nav_all_contacts",
                     PREFIX + "nav_groups", PREFIX + "nav_create_label", None,
                     PREFIX + "nav_settings", PREFIX + "nav_drawer_spacer"]
    expected_text = ["Contacts", "Labels", "Create label", "Settings"]
    if listing.get("scrollable") != "false" or [n.get("resource-id") for n in listing] != expected_rows:
        raise PreparationError("Unknown account, label, or hidden navigation rows; refusing mutation")
    if [n.get("text") for n in listing.iter() if n.get("text")] != expected_text:
        raise PreparationError("Navigation contains unknown account/label text")
    for suffix, text in (("nav_all_contacts", "Contacts"), ("nav_groups", "Labels"),
                         ("nav_create_label", "Create label"), ("nav_settings", "Settings")):
        if one(one(listing, PREFIX + suffix), PREFIX + "title").get("text") != text:
            raise PreparationError("Navigation titles do not match their expected controls")
    return {"scope": "calibrated_local_navigation_view", "visible_titles": expected_text,
            "account_rows_visible": False, "database_accounts_verified": False,
            "source": state.get("directory")}


def inspect_form(state):
    """Accept a blank create form, or a partial fixture with its unique phone."""
    if not activity(state, EDITOR):
        raise PreparationError("Expected a create-contact form")
    root = tree(state)
    _no_dialog(root)
    _visible_whole_page(root)
    if not any(n.get("text") == "Create new contact" for n in root.iter()):
        raise PreparationError("Existing-contact editors must not be discarded automatically")
    if one(root, PREFIX + "account_name").get("text") != "Device":
        raise PreparationError("Only Device storage is calibrated; unknown account refused")
    if one(root, PREFIX + "account_header_container").get("content-desc") != "Saving to\nDevice":
        raise PreparationError("Local-storage evidence is inconsistent")
    if one(root, PREFIX + "photo_touch_intercept_overlay").get("content-desc") != "Add contact photo":
        raise PreparationError("A changed contact photo is outside the known fixture")
    edits = [n for n in root.iter() if n.get("class") == "android.widget.EditText"]
    parents = {child: parent for parent in root.iter() for child in parent}
    fields = {"First name": [], "Last name": [], "Phone": [], "Email": []}
    for edit in edits:
        hint, showing = edit.get("hint"), edit.get("showing-hint")
        if hint not in fields or showing not in {"true", "false"}:
            raise PreparationError("Unknown field or unavailable placeholder evidence")
        raw = edit.get("text", "")
        if showing == "true":
            if raw != hint:
                raise PreparationError("Inconsistent placeholder evidence")
            value = ""
        else:
            value = raw
        if hint == "Phone" and value:
            value = re.sub(r"[ ()-]", "", value)
        fields[hint].append(value)
        if hint in {"Phone", "Email"} and value:
            ancestor = parents.get(edit)
            while ancestor is not None:
                spinners = [n for n in ancestor.iter() if n.get("class") == "android.widget.Spinner"
                            and n.get("content-desc") == hint]
                if spinners:
                    if len(spinners) != 1 or len([n for n in ancestor.iter()
                            if n.get("class") == "android.widget.EditText"]) != 1:
                        raise PreparationError("Cannot bind the populated field to a unique type")
                    expected = "Mobile" if hint == "Phone" else "Home"
                    if one(spinners[0], "android:id/text1").get("text") != expected:
                        raise PreparationError("Populated fixture field has an unexpected type")
                    break
                ancestor = parents.get(ancestor)
            else:
                raise PreparationError("Populated field type is unavailable")
    if any(len(fields[key]) != 1 for key in ("First name", "Last name")) or any(
            not 1 <= len(fields[key]) <= 2 for key in ("Phone", "Email")):
        raise PreparationError("Unknown, duplicate, or incomplete form fields")
    nonempty = {key: [v for v in values if v] for key, values in fields.items()}
    blank = not any(nonempty.values())
    if not blank:
        if nonempty["Phone"] != [PHONE] or nonempty["Email"] not in ([], [EMAIL]):
            raise PreparationError("Partial form is not uniquely the known synthetic phone/email fixture")
        first, last = fields["First name"][0], fields["Last name"][0]
        if first not in ("", "ResumeBench", NAME) or last not in ("", "Alex") or (first == NAME and last):
            raise PreparationError("Partial form has an unknown contact name")
    return {"kind": "blank" if blank else "known_partial", "fields": fields,
            "source": state.get("directory"), "storage": "Device"}


def inspect_saved_contact(state):
    if not activity(state, DETAIL):
        raise PreparationError("Expected saved contact details")
    root = tree(state)
    _no_dialog(root)
    _visible_whole_page(root)
    if one(root, PREFIX + "large_title").get("text") != NAME or one(
            root, PREFIX + "photo_touch_intercept_overlay").get("content-desc") != NAME:
        raise PreparationError("Saved contact name differs from the fixture")
    headers = nodes(root, PREFIX + "header")
    if len(headers) != 2:
        raise PreparationError("Saved contact has extra or missing fields")
    parents = {child: parent for parent in root.iter() for child in parent}
    expected = {"(202) 555-0147": ("Mobile", "Call Mobile (202) 555-0147"),
                EMAIL: ("Home", "Email Home " + EMAIL)}
    for header in headers:
        value = header.get("text")
        if value not in expected:
            raise PreparationError("Unknown saved contact field")
        kind, description = expected[value]
        parent = parents[header]
        if parent.get("content-desc") != description or one(parent, PREFIX + "text").get("text") != kind:
            raise PreparationError("Saved field type is not bound to the expected value")
    if {h.get("text") for h in headers} != set(expected):
        raise PreparationError("Duplicate saved contact fields")
    return {"name": NAME, "phone": PHONE, "phone_type": "Mobile", "email": EMAIL,
            "email_type": "Home", "source": state.get("directory")}


class ContactsPreparer:
    def __init__(self, device, checker, directory, report, timeout=180):
        self.device, self.checker, self.directory, self.report = device, checker, directory, report
        self.deadline = time.monotonic() + timeout
        report.update(actions=[], captures=[], checks=[])

    def capture(self, label):
        path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_{label}'
        self.report["captures"].append(str(path))
        return self.device.capture(path, deadline=self.deadline)

    def act(self, action):
        item = {"action": action, "status": "attempted"}
        self.report["actions"].append(item)
        self.device.execute_control(action, deadline=self.deadline)
        item["status"] = "completed"
        return self.capture("after_action")

    def click(self, by, value):
        return self.act({"op": "click", "target": {"by": by, "value": value}})

    def wait(self, label, predicate):
        deadline = min(self.deadline, time.monotonic() + 15)
        while time.monotonic() < deadline:
            state = self.capture(label)
            if predicate(state):
                return state
            time.sleep(min(0.3, max(0, deadline - time.monotonic())))
        raise PreparationError(f"Timed out waiting for {label}; inspect retained captures")

    def wait_check(self, name):
        def predicate(state):
            verdict = self.checker.check(name, state)
            self.report["checks"].append({"name": name, "result": verdict})
            return verdict["status"] == "true"
        return self.wait(name, predicate)

    def verify_navigation(self):
        self.click("accessibility_id", "Open navigation drawer")
        state = self.wait("local_navigation", lambda s: bool(nodes(tree(s), PREFIX + "nav_all_contacts"))
                          and any(n.get("content-desc") == "Close navigation drawer" for n in tree(s).iter()))
        self.report["navigation_evidence"] = inspect_navigation(state)
        # Select the main Contacts item to clear any account/group filter before
        # rechecking the list. This does not create, edit or delete a contact.
        self.click("id", PREFIX + "nav_all_contacts")

    def run(self, desired, remove_test_contact=False):
        guard_initial(2002, None)
        state = self.capture("initial")
        if not any(value.startswith(PACKAGE + "/") for value in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("contacts_foreground", lambda s: any(
                value.startswith(PACKAGE + "/") for value in s.get("activity", [])))
        if activity(state, EDITOR):
            # Input-method visibility changes neither the form data nor its
            # ownership. Appium's hide_keyboard operation does not send Back
            # when the keyboard is absent, so it cannot dismiss the editor.
            self.act({"op": "hide_keyboard"})
            state = self.wait("editor_fields_visible", lambda s: activity(s, EDITOR) and not any(
                n.get("scrollable") == "true" and n.get("class") != "android.widget.Spinner"
                for n in tree(s).iter()))
            self.report["discarded_form"] = inspect_form(state)
            self.click("accessibility_id", "Cancel")
            state = self.wait("cancelled_form", lambda s: activity(s, PEOPLE) or bool(nodes(tree(s), "android:id/message")))
            if not activity(state, PEOPLE):
                root = tree(state)
                if one(root, "android:id/message").get("text") != "Discard changes?":
                    raise PreparationError("Unknown discard confirmation; refusing to confirm")
                if one(root, "android:id/button1").get("text") != "DISCARD":
                    raise PreparationError("Unknown discard action")
                self.click("id", "android:id/button1")
                state = self.wait("contacts_list", lambda s: activity(s, PEOPLE))
        elif activity(state, DETAIL):
            self.report["initial_saved_contact"] = inspect_saved_contact(state)
            self.act({"op": "back"})
            state = self.wait("contacts_list", lambda s: activity(s, PEOPLE))
        inventory = inspect_contact_list(state)
        self.report["initial_inventory"] = inventory
        self.verify_navigation()
        state = self.wait("unfiltered_list", lambda s: activity(s, PEOPLE) and
                          bool(nodes(tree(s), PREFIX + "floating_action_button")) and
                          any(n.get("content-desc") == "Open navigation drawer" for n in tree(s).iter()) and
                          not nodes(tree(s), PREFIX + "nav_all_contacts"))
        if inspect_contact_list(state)["count"] != inventory["count"]:
            raise PreparationError("The inventory changed while verifying navigation")
        if inventory["count"]:
            if not remove_test_contact:
                raise PreparationError("The test contact exists; pass --remove-test-contact to remove this verified fixture")
            self.click("id", PREFIX + "cliv_name_textview")
            state = self.wait_check("contacts_2002_goal")
            self.report["deleted_contact_evidence"] = inspect_saved_contact(state)
            self.click("accessibility_id", "More options")
            self.wait("delete_menu", lambda s: any(n.get("resource-id") == "android:id/title"
                      and n.get("text") == "Delete" for n in tree(s).iter()))
            self.click("xpath", '//*[@resource-id="android:id/title" and @text="Delete"]')
            state = self.wait("delete_confirmation", lambda s: bool(nodes(tree(s), "android:id/message")))
            root = tree(state)
            if one(root, "android:id/message").get("text") != "Delete this contact?" or one(
                    root, "android:id/button1").get("text") != "DELETE":
                raise PreparationError("Unrecognized delete confirmation")
            self.click("id", "android:id/button1")
        state = self.wait_check("contacts_2002_home")
        self.report["baseline_inventory"] = inspect_contact_list(state)
        if self.report["baseline_inventory"]["count"]:
            raise PreparationError("Contacts did not return to the empty baseline")
        if desired == "baseline":
            self.report["final_check"] = "contacts_2002_home"
            return
        self.click("id", PREFIX + "floating_action_button")
        state = self.wait("create_form_or_local_prompt", lambda s:
                          bool(nodes(tree(s), PREFIX + "account_header_container"))
                          or bool(nodes(tree(s), PREFIX + "left_button")))
        if nodes(tree(state), PREFIX + "left_button"):
            root = tree(state)
            if one(root, PREFIX + "text").get("text") != "Take a minute to add an account that will back up your contacts to Google." or one(
                    root, PREFIX + "left_button").get("text") != "CANCEL":
                raise PreparationError("Unknown account prompt; refusing interaction")
            self.click("id", PREFIX + "left_button")
        self.wait("local_create_form", lambda s: activity(s, EDITOR) and
                  bool(nodes(tree(s), PREFIX + "account_header_container")))
        self.act({"op": "hide_keyboard"})
        self.wait("entry_fields_visible", lambda s: activity(s, EDITOR) and not any(
            n.get("scrollable") == "true" and n.get("class") != "android.widget.Spinner"
            for n in tree(s).iter()))
        state = self.wait_check("contacts_2002_entry")
        self.report["final_form"] = inspect_form(state)
        if self.report["final_form"]["kind"] != "blank":
            raise PreparationError("Prepared entry must be an empty create form")
        self.report["final_check"] = "contacts_2002_entry"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry"), default="baseline")
    parser.add_argument("--remove-test-contact", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/contacts-2002-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "remove_test_contact_authorized": args.remove_test_contact, "passed": False}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next(task for task in suite["tasks"] if task["id"] == 2002)
        expected = {"android_api": 31, "app_version": "1.7.33", "width": 1080, "height": 2400,
                    "density": 420, "locale": "en-US", "orientation": "portrait"}
        if task["app"] != PACKAGE or any(task["environment"].get(k) != v for k, v in expected.items()):
            raise PreparationError("Task 2002 no longer matches the calibrated preparer's environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        preparer = ContactsPreparer(device, suite["checks"], directory, report)
        report["environment"] = device.preflight(task, deadline=preparer.deadline)
        preparer.run(args.state, args.remove_test_contact)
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
