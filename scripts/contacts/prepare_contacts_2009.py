"""Prepare the owned two-contact favorite fixture outside Agent evaluation.

UI writes only; Provider access is read-only. Seed requires completely empty
storage and UI. Reset/clean require the exact known duo, then preserve/check
original IDs. An unrelated single contact is never accepted as partial seed.
Interrupted seed/clean leaves a transaction record and is not auto-recovered.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
from functools import partial
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

from scripts.contacts.prepare_contacts_2002 import (
    ContactsPreparer, PACKAGE, PREFIX, PEOPLE, EDITOR, DETAIL, PreparationError,
    activity, tree, nodes, one, _no_dialog, _visible_whole_page,
)
from scripts.contacts.prepare_contacts_2004 import ENVIRONMENT, _phone, _editor_scroll_guard
from resumebench.evaluation.apps.contacts_checks import validate_contacts_inventory, _single_contact
from resumebench.evaluation.apps.contacts_set_checks import bind_contacts_set, validate_contacts_set_rule

CONTACTS = {
    "alex": {"display_name": "ResumeBench Alex", "given_name": "ResumeBench", "family_name": "Alex",
             "phone": "2025550147", "email": "alex.favorite@example.com", "phone_type": 2, "email_type": 1, "starred": 0},
    "taylor": {"display_name": "ResumeBench Taylor", "given_name": "ResumeBench", "family_name": "Taylor",
               "phone": "2025550169", "email": "taylor.favorite@example.com", "phone_type": 2, "email_type": 1, "starred": 0},
}
ACCOUNT = {"account_name": None, "account_type": None}
# Both descriptions were recorded on Alex and Taylor in the P2 calibration.
FAVORITE_DESCRIPTIONS = {0: "Add to favorites", 1: "Remove from favorites"}


def instance_contract(instance=None):
    """Return a private copy of the explicit favorite fixture; never mutate globals."""
    if instance is None:
        return 2009, deepcopy(CONTACTS), "alex"
    if (not isinstance(instance, dict) or instance.get("source_task_id") != 2009
            or instance.get("app") != PACKAGE or type(instance.get("task_id")) is not int
            or instance["task_id"] == 2009):
        raise PreparationError("Not an explicit Contacts favorite parameter instance")
    params = instance.get("parameters", {})
    contacts = deepcopy(params.get("contacts"))
    if (params.get("environment") != ENVIRONMENT or params.get("account") != ACCOUNT
            or params.get("target_role") != "target" or params.get("protected_role") != "protected"
            or not isinstance(contacts, dict) or set(contacts) != {"target", "protected"}):
        raise PreparationError("Contacts instance environment, account or role contract differs")
    try:
        validate_contacts_set_rule({"source": "android_contacts", "package": PACKAGE,
            "expectation": "contact_set", "account": ACCOUNT, "contacts": contacts})
    except (ValueError, TypeError, KeyError) as exc:
        raise PreparationError("Invalid Contacts instance parameters") from exc
    # The measured full-list parser binds the R alphabetical section. Do not
    # silently generalize it to uncalibrated initials or unsafe XPath text.
    if any(not spec["display_name"].startswith("ResumeBench ") or any(
            char in spec["display_name"] for char in ('"', "'", "\n", "\r"))
           for spec in contacts.values()):
        raise PreparationError("Contacts instance names are outside the calibrated R-section domain")
    return instance["task_id"], contacts, "target"


def _page_ready(state, expected_activity):
    """Wait out stale/foreign accessibility windows without dismissing them."""
    allowed = {PACKAGE, "com.android.systemui", "com.google.android.inputmethod.latin"}
    return activity(state, expected_activity) and all(
        n.get("package") in allowed for n in tree(state).iter("node") if n.get("package"))


def _ui_guard(state, expected_activity):
    if not activity(state, expected_activity):
        raise PreparationError("Unexpected Contacts activity")
    root = tree(state)
    if root.tag != "hierarchy":
        raise PreparationError("Contacts XML is not a normalized hierarchy")
    allowed = {PACKAGE, "com.android.systemui", "com.google.android.inputmethod.latin"}
    if any(n.get("package") not in allowed for n in root.iter("node") if n.get("package")):
        raise PreparationError("Foreign window is not part of the owned fixture")
    _no_dialog(root)
    return root


def inspect_list(state, expected_objects):
    root = _ui_guard(state, PEOPLE)
    _visible_whole_page(root)
    if not any(n.get("text") == "Contacts" for n in one(root, PREFIX + "toolbar").iter()):
        raise PreparationError("Expected the full Contacts list title")
    if any(n.get("class") == "android.widget.EditText" for n in root.iter()):
        raise PreparationError("Search or filtering may hide contacts")
    if len([n for n in root.iter() if n.get("content-desc") == "Open navigation drawer"]) != 1:
        raise PreparationError("Full main navigation is not visible")
    one(root, PREFIX + "floating_action_button")
    expected_names = sorted(spec["display_name"] for spec in expected_objects.values())
    favorite_names = sorted(spec["display_name"] for spec in expected_objects.values() if spec["starred"])
    name_nodes = nodes(root, PREFIX + "cliv_name_textview")
    if not expected_names:
        if name_nodes or nodes(root, "android:id/list") or one(root, PREFIX + "message").get("text") != "Your contacts list is empty":
            raise PreparationError("The UI list is not proven empty")
        return {"count": 0, "names": []}
    listing = one(root, "android:id/list")
    if listing.get("scrollable") != "false" or len(listing) != len(expected_names) + len(favorite_names):
        raise PreparationError("Contact rows are hidden, duplicated or unknown")
    names = [n.get("text") for n in name_nodes]
    if names != favorite_names + expected_names or any(n not in list(listing.iter()) for n in name_nodes):
        raise PreparationError("Visible contacts differ from the exact owned set")
    for position, row in enumerate(listing):
        if row.get("class") != "android.view.ViewGroup" or row.get("clickable") != "true" or len(nodes(row, PREFIX + "cliv_name_textview")) != 1:
            raise PreparationError("A list row is not bound to exactly one known name")
        favorites = [n for n in row.iter() if n.get("content-desc") == "Favorites"]
        alphabet = [n for n in row.iter() if n.get("text") == "R" and n.get("content-desc") == "R"]
        if len(favorites) != int(bool(favorite_names) and position == 0) or len(alphabet) != int(position == len(favorite_names)):
            raise PreparationError("Favorite and alphabetical list sections are not bound to the owned rows")
    return {"count": len(expected_names), "names": expected_names, "visible_rows": names, "favorites": favorite_names}


def inspect_detail(state, spec):
    root = _ui_guard(state, DETAIL)
    _visible_whole_page(root)
    if one(root, PREFIX + "large_title").get("text") != spec["display_name"] or one(
            root, PREFIX + "photo_touch_intercept_overlay").get("content-desc") != spec["display_name"]:
        raise PreparationError("Saved detail is not the expected owned contact")
    expected_star = FAVORITE_DESCRIPTIONS.get(spec["starred"])
    if expected_star is None:
        raise PreparationError("The starred UI control has not yet been device-calibrated")
    star = one(root, PREFIX + "menu_star")
    if star.get("content-desc") != expected_star or star.get("clickable") != "true" or star.get("enabled") != "true":
        raise PreparationError("Favorite control differs from the verified provider state")
    one(root, PREFIX + "menu_edit")
    headers = nodes(root, PREFIX + "header")
    if len(headers) != 2:
        raise PreparationError("Saved detail has duplicate, missing or unknown fields")
    parents = {child: parent for parent in root.iter() for child in parent}
    found = {}
    for header in headers:
        raw = header.get("text", "")
        if raw == spec["email"]:
            key, value, kind, desc = "email", raw, "Home", "Email Home " + raw
        else:
            key, value, kind, desc = "phone", _phone(raw), "Mobile", "Call Mobile " + raw
        if key in found or value != spec[key]:
            raise PreparationError("Saved contact fields do not match the fixture")
        parent = parents[header]
        if parent.get("content-desc") != desc or one(parent, PREFIX + "text").get("text") != kind:
            raise PreparationError("Saved field is not bound to its expected type")
        found[key] = value
    if set(found) != {"phone", "email"}:
        raise PreparationError("Saved contact detail is incomplete")
    return {"name": spec["display_name"], "starred": spec["starred"], **found}


def inspect_seed_editor(state, spec):
    root = _ui_guard(state, EDITOR)
    _editor_scroll_guard(root)
    if sum(n.get("text") == "Create new contact" for n in root.iter()) != 1:
        raise PreparationError("Seeding requires a newly created form")
    if one(root, PREFIX + "account_name").get("text") != "Device" or one(
            root, PREFIX + "account_header_container").get("content-desc") != "Saving to\nDevice":
        raise PreparationError("Only Device storage is supported")
    if one(root, PREFIX + "photo_touch_intercept_overlay").get("content-desc") != "Add contact photo":
        raise PreparationError("An unknown contact photo is present")
    if one(root, PREFIX + "editor_menu_save_button").get("text") != "SAVE":
        raise PreparationError("Save control is unavailable")
    expected = {"First name": spec["given_name"], "Last name": spec["family_name"], "Phone": spec["phone"], "Email": spec["email"]}
    fields = {key: [] for key in expected}
    parents = {child: parent for parent in root.iter() for child in parent}
    for edit in (n for n in root.iter() if n.get("class") == "android.widget.EditText"):
        hint, showing, value = edit.get("hint"), edit.get("showing-hint"), edit.get("text", "")
        if edit.get("package") != PACKAGE or hint not in fields or showing not in {"true", "false"}:
            raise PreparationError("Unknown or unsupported form field")
        if showing == "true":
            if value != hint:
                raise PreparationError("Placeholder evidence is inconsistent")
            value = ""
        if hint == "Phone" and value:
            value = _phone(value)
        if value and value != expected[hint]:
            raise PreparationError("The new form contains unrelated data")
        fields[hint].append(value)
        if hint in {"Phone", "Email"} and value:
            parent = parents.get(edit)
            while parent is not None:
                spinners = [n for n in parent.iter() if n.get("class") == "android.widget.Spinner" and n.get("content-desc") == hint]
                if spinners:
                    if len(spinners) != 1 or sum(n.get("class") == "android.widget.EditText" for n in parent.iter()) != 1:
                        raise PreparationError("Cannot bind field type to its unique value")
                    if one(spinners[0], "android:id/text1").get("text") != ("Mobile" if hint == "Phone" else "Home"):
                        raise PreparationError("Unknown field type")
                    break
                parent = parents.get(parent)
            else:
                raise PreparationError("Field type evidence is missing")
    if any(len(fields[k]) != 1 for k in ("First name", "Last name")) or any(not 1 <= len(fields[k]) <= 2 for k in ("Phone", "Email")):
        raise PreparationError("Missing or duplicated form fields")
    if any(sum(bool(v) for v in values) > 1 for values in fields.values()):
        raise PreparationError("Duplicate populated contact fields")
    return fields


def inspect_provider(snapshot, contacts=None):
    """Ordinary entry permits only full empty storage or the complete duo."""
    try:
        tables = validate_contacts_inventory(snapshot)
    except (ValueError, TypeError, KeyError) as exc:
        raise PreparationError("Provider evidence is unavailable or malformed") from exc
    if all(not values for values in tables.values()):
        return {"kind": "empty", "objects": {}, "bindings": {}}
    contacts = CONTACTS if contacts is None else contacts
    roles = tuple(contacts)
    if len(roles) != 2:
        raise PreparationError("Favorite preparation requires exactly two owned roles")
    matches = []
    for a, t in ((0, 0), (0, 1), (1, 0), (1, 1)):
        expected = deepcopy(contacts)
        expected[roles[0]]["starred"], expected[roles[1]]["starred"] = a, t
        verdict = bind_contacts_set(snapshot, expected)
        if verdict["status"] == "true":
            matches.append({"kind": "owned", "objects": expected, "bindings": verdict["bindings"]})
    if len(matches) != 1:
        raise PreparationError("Storage is neither empty nor the exact two owned fixtures")
    return matches[0]


def verify_transaction_subset(snapshot, expected, bindings):
    """Only for an in-progress transaction whose initial full set was proven.

    Callers supply the roles already created or not yet deleted and their IDs.
    This does not recognize arbitrary one-contact starting states as owned.
    """
    tables = validate_contacts_inventory(snapshot)
    if not expected:
        if any(tables.values()):
            raise PreparationError("Expected fully empty storage after owned cleanup")
        return {}
    if len(expected) == 2:
        verdict = bind_contacts_set(snapshot, expected)
        if verdict["status"] != "true":
            raise PreparationError("Complete transaction set is not the expected owned duo")
        found = verdict["bindings"]
    elif len(expected) == 1:
        role, spec = next(iter(expected.items()))
        conditions, identity = _single_contact(tables, spec, ACCOUNT, starred=spec["starred"])
        if not all(item["status"] == "true" for item in conditions):
            raise PreparationError("Partial transaction does not contain exactly its known surviving object")
        found = {role: identity}
    else:
        raise PreparationError("Unexpected transaction size")
    if any(role not in found or found[role] != identity for role, identity in bindings.items()):
        raise PreparationError("A contact/raw identity changed during preparation")
    return found


class ContactsFavoritePreparer(ContactsPreparer):
    def __init__(self, device, directory, report, provider_reader, timeout=600, *, instance=None):
        self.task_id, self.contacts, self.target_role = instance_contract(instance)
        super().__init__(device, None, Path(directory), report, timeout)
        self.provider_reader = provider_reader
        report.update(provider_snapshots=[], transaction={"created": {}, "deleted": [], "stage": "initial"})

    def _time(self):
        if time.monotonic() >= self.deadline:
            raise PreparationError("Contacts preparation exceeded its deadline")

    def act(self, action):
        self._time()
        record = {"action": deepcopy(action), "status": "attempted"}
        self.report["actions"].append(record)
        result = self.device.execute_control(action, deadline=self.deadline)
        self._time()
        if result is False or (isinstance(result, dict) and result.get("success") is False):
            raise PreparationError("Preparation action failed; no retry or fallback")
        record["status"] = "completed"
        return self.capture("after_action")

    def provider(self, label):
        self._time()
        snapshot = self.provider_reader(deadline=min(self.deadline, time.monotonic() + 120))
        path = self.directory / f'{len(self.report["provider_snapshots"]):03d}_{label}_contacts_provider.json'
        path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
        self.report["provider_snapshots"].append(str(path))
        self._time()
        return snapshot

    def transaction(self, stage):
        self.report["transaction"]["stage"] = stage
        (self.directory / "transaction.json").write_text(json.dumps({"task_id": self.task_id, **self.report["transaction"]}, indent=2) + "\n")

    def list_after_back(self, expected):
        self.act({"op": "back"})
        state = self.wait("complete_list", lambda s: activity(s, PEOPLE))
        inspect_list(state, expected)
        return state

    def open_detail(self, state, role, expected):
        inspect_list(state, expected)
        name = expected[role]["display_name"]
        # inspect_list proves the complete, ordered favorite-prefix/regular-list
        # structure. Its last matching name is the one regular row, even when
        # the same owned contact also appears in the favorites section.
        self.click("xpath", '(//*[@resource-id="android:id/list"]/*/*[@resource-id="' + PREFIX + 'cliv_name_textview" and @text="' + name + '"])[last()]')
        state = self.wait("owned_detail", lambda s: _page_ready(s, DETAIL) and any(
            n.get("resource-id") == PREFIX + "large_title" and n.get("text") == name for n in tree(s).iter()))
        inspect_detail(state, expected[role])
        return state

    def seed_one(self, state, role, expected, bindings):
        inspect_list(state, expected)
        verify_transaction_subset(self.provider("before_seed_" + role), expected, bindings)
        self.transaction("creating_" + role)
        self.click("id", PREFIX + "floating_action_button")
        state = self.wait("create_or_account_prompt", lambda s: bool(nodes(tree(s), PREFIX + "account_header_container")) or bool(nodes(tree(s), PREFIX + "left_button")))
        if nodes(tree(state), PREFIX + "left_button"):
            root = tree(state)
            if one(root, PREFIX + "text").get("text") != "Take a minute to add an account that will back up your contacts to Google." or one(root, PREFIX + "left_button").get("text") != "CANCEL":
                raise PreparationError("Unknown account prompt")
            self.click("id", PREFIX + "left_button")
        self.wait("new_editor", lambda s: activity(s, EDITOR))
        self.act({"op": "hide_keyboard"})
        state = self.wait("blank_editor", lambda s: activity(s, EDITOR) and {n.get("hint") for n in tree(s).iter()} >= {"First name", "Last name", "Phone", "Email"})
        spec = self.contacts[role]
        if any(v for values in inspect_seed_editor(state, spec).values() for v in values):
            raise PreparationError("New contact form is not blank")
        for hint, key in (("First name", "given_name"), ("Last name", "family_name"), ("Phone", "phone"), ("Email", "email")):
            self.act({"op": "input", "target": {"by": "xpath", "value": '//android.widget.EditText[@hint="' + hint + '" and @showing-hint="true"]'}, "text": spec[key], "clear": True})
            self.act({"op": "hide_keyboard"})
            state = self.capture("filled_" + key)
            if spec[key] not in inspect_seed_editor(state, spec)[hint]:
                raise PreparationError("Seed value did not enter its unique field")
        self.click("id", PREFIX + "editor_menu_save_button")
        state = self.wait("saved_detail", lambda s: _page_ready(s, DETAIL))
        inspect_detail(state, spec)
        expected = {**expected, role: deepcopy(spec)}
        bindings = verify_transaction_subset(self.provider("after_seed_" + role), expected, bindings)
        self.report["transaction"]["created"][role] = deepcopy(bindings[role])
        self.transaction("created_" + role)
        return self.list_after_back(expected), expected, bindings

    def reset_one(self, state, role, expected, bindings):
        self.open_detail(state, role, expected)
        verify_transaction_subset(self.provider("before_unstar_" + role), expected, bindings)
        self.transaction("unstar_" + role)
        self.click("id", PREFIX + "menu_star")
        target = deepcopy(expected); target[role]["starred"] = 0
        state = self.wait("unstarred_detail", lambda s: _page_ready(s, DETAIL) and any(
            n.get("resource-id") == PREFIX + "menu_star" and n.get("content-desc") == FAVORITE_DESCRIPTIONS[0] for n in tree(s).iter()))
        inspect_detail(state, target[role])
        verify_transaction_subset(self.provider("after_unstar_" + role), target, bindings)
        return self.list_after_back(target), target

    def delete_one(self, state, role, expected, bindings):
        self.open_detail(state, role, expected)
        self.click("accessibility_id", "More options")
        self.wait("delete_menu", lambda s: _page_ready(s, DETAIL) and any(
            n.get("resource-id") == "android:id/title" and n.get("text") == "Delete" for n in tree(s).iter()))
        self.click("xpath", '//*[@resource-id="android:id/title" and @text="Delete"]')
        state = self.wait("delete_confirmation", lambda s: bool(nodes(tree(s), "android:id/message")))
        root = tree(state)
        if not _page_ready(state, DETAIL) or one(root, "android:id/message").get("text") != "Delete this contact?" or one(root, "android:id/button1").get("text") != "DELETE":
            raise PreparationError("Unknown deletion confirmation")
        verify_transaction_subset(self.provider("before_delete_" + role), expected, bindings)
        self.transaction("deleting_" + role)
        self.click("id", "android:id/button1")
        remaining = {key: value for key, value in expected.items() if key != role}
        remaining_ids = {key: value for key, value in bindings.items() if key != role}
        def remaining_list_ready(candidate):
            # A deletion Toast may outlive the Activity transition. Keep the
            # strict whole-list/foreign-window guard, but wait read-only for it
            # to pass. No dismissal or second delete is issued while polling.
            try:
                inspect_list(candidate, remaining)
            except PreparationError:
                return False
            return True
        state = self.wait("list_after_delete", remaining_list_ready)
        inspect_list(state, remaining)
        verify_transaction_subset(self.provider("after_delete_" + role), remaining, remaining_ids)
        self.report["transaction"]["deleted"].append({"role": role, **bindings[role]})
        self.transaction("deleted_" + role)
        return state, remaining, remaining_ids

    def run(self, desired, *, seed_test_contacts=False, reset_test_contacts=False):
        if desired not in {"baseline", "entry", "clean"}:
            raise PreparationError("Unsupported preparation state")
        initial = inspect_provider(self.provider("initial"), self.contacts)
        self.report["initial_provider_fixture"] = deepcopy(initial)
        guard_initial(self.task_id, initial)
        expected, bindings = deepcopy(initial["objects"]), deepcopy(initial["bindings"])
        self.report["transaction"].update(initial_objects=deepcopy(expected), initial_bindings=deepcopy(bindings))
        self.transaction("initial_verified")
        if not expected and desired != "clean" and not seed_test_contacts:
            raise PreparationError("Creating the duo requires --seed-test-contacts")
        if expected and (desired == "clean" or any(spec["starred"] for spec in expected.values())) and not reset_test_contacts:
            raise PreparationError("Changing/deleting the owned duo requires --reset-test-contacts")
        state = self.capture("initial")
        if not any(value.startswith(PACKAGE + "/") for value in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("contacts_foreground", lambda s: any(v.startswith(PACKAGE + "/") for v in s.get("activity", [])) and any(n.get("package") == PACKAGE for n in tree(s).iter()))
        if activity(state, EDITOR):
            raise PreparationError("An existing draft is outside this favorite-only fixture; it is not discarded")
        if activity(state, DETAIL):
            name = one(tree(state), PREFIX + "large_title").get("text")
            roles = [key for key, spec in expected.items() if spec["display_name"] == name]
            if len(roles) != 1:
                raise PreparationError("Initial detail is not an owned object")
            inspect_detail(state, expected[roles[0]])
            state = self.list_after_back(expected)
        inspect_list(state, expected)
        self.verify_navigation()
        state = self.wait("unfiltered_list", lambda s: activity(s, PEOPLE) and any(n.get("content-desc") == "Open navigation drawer" for n in tree(s).iter()) and not nodes(tree(s), PREFIX + "nav_all_contacts"))
        inspect_list(state, expected)
        if desired == "clean":
            for role in list(expected):
                state, expected, bindings = self.delete_one(state, role, expected, bindings)
        elif not expected:
            for role in self.contacts:
                state, expected, bindings = self.seed_one(state, role, expected, bindings)
        else:
            for role in list(expected):
                if expected[role]["starred"]:
                    state, expected = self.reset_one(state, role, expected, bindings)
        verify_transaction_subset(self.provider("final"), expected, bindings)
        inspect_list(state, expected)
        if desired == "entry":
            self.open_detail(state, self.target_role, expected)
        self.transaction("complete")
        self.report.update(final_state=desired, final_provider_fixture={"objects": expected, "bindings": bindings})


def main(argv=None, *, instance=None):
    task_id, _, _ = instance_contract(instance)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    parser.add_argument("--seed-test-contacts", action="store_true")
    parser.add_argument("--reset-test-contacts", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / f"artifacts/contacts-{task_id}-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": f"external_contacts_{task_id}_preparation", "task_id": task_id, "fixture_version": "contacts-favorite-duo-v1",
              "model_calls": 0, "passed": False, "requested_state": args.state,
              "seed_test_contacts_authorized": args.seed_test_contacts, "reset_test_contacts_authorized": args.reset_test_contacts,
              "started_at": datetime.now(timezone.utc).isoformat()}
    if instance is not None:
        report["instance"] = deepcopy(instance)
    device = None
    def event(payload):
        with (directory / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")
    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
        configured = json.loads(args.tasks_config.read_text())
        task = next((item for item in configured["tasks"] if item["id"] == task_id), None)
        if task is None:
            # Seeding is also used to obtain the UI recordings before a task's
            # formal registration; its fixed environment is still preflighted.
            task = {"id": task_id, "app": PACKAGE, "environment": deepcopy(ENVIRONMENT)}
            report["configuration_scope"] = "fixed_external_recipe_before_task_registration"
        elif task.get("app") != PACKAGE or task.get("environment") != ENVIRONMENT:
            raise PreparationError("Registered task differs from the fixed Contacts fixture environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url, width=1080, height=2400, event_callback=event)
        helper = ContactsFavoritePreparer(device, directory, report,
            partial(read_contacts_snapshot, args.adb, args.device), instance=instance)
        report["environment"] = device.preflight(task, deadline=helper.deadline)
        helper.run(args.state, seed_test_contacts=args.seed_test_contacts, reset_test_contacts=args.reset_test_contacts)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if device is not None:
            try:
                device.close(); report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps({"directory": str(directory), **report}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
