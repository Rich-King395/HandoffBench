"""Restore only the two measured Contacts 2004 field-type deviations.

This external fixture repair is never part of Agent evaluation. It requires both
--reset-test-contact and --restore-known-field-types. Only Mobile/Home phone and
Home/Work email types on the complete owned synthetic record are accepted. It
never deletes/recreates contacts or changes field values. Run the normal 2004
preparation helper separately afterward to restore old phone/email values.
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
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.contacts.prepare_contacts_2004 import (  # noqa: E402
    ContactsPreparer, PACKAGE, PREFIX, PEOPLE, EDITOR, DETAIL, ENVIRONMENT,
    PreparationError, activity, tree, nodes, one, inspect_provider,
    inspect_contact_list, inspect_editor, inspect_detail, _same_values,
)
from resumebench.evaluation.apps.contacts_checks import PHONE_MIME, EMAIL_MIME, validate_contacts_inventory  # noqa: E402

TYPE_TEXT = {"Phone": {"Mobile": 2, "Home": 1}, "Email": {"Home": 1, "Work": 2}}
EXPECTED = {"Phone": "Mobile", "Email": "Home"}


def _type(value):
    if type(value) is int and value in (1, 2):
        return value
    if type(value) is str and value in ("1", "2"):
        return int(value)
    raise PreparationError("Type is outside the two measured values")


def _mime(tables, name):
    rows = [row for row in tables["data"] if row["mimetype"] == name]
    if len(rows) != 1:
        raise PreparationError("Exactly one phone and one email MIME row are required")
    return rows[0]


def inspect_repair_provider(snapshot):
    try:
        tables = validate_contacts_inventory(snapshot)
    except (ValueError, KeyError, TypeError) as exc:
        raise PreparationError("Complete Contacts Provider evidence is unavailable") from exc
    kinds = {"Phone": _type(_mime(tables, PHONE_MIME)["data2"]),
             "Email": _type(_mime(tables, EMAIL_MIME)["data2"])}
    # Validate the *unchanged* remaining record with the ordinary strict owned
    # fixture checker. This is an in-memory inspection copy, never a DB write.
    normalized = deepcopy(snapshot)
    _mime(normalized, PHONE_MIME)["data2"] = "2"
    _mime(normalized, EMAIL_MIME)["data2"] = "1"
    owned = inspect_provider(normalized)
    if owned["kind"] != "owned":
        raise PreparationError("Repair requires one saved owned contact")
    return {**owned, "types": kinds}


def compare_repair(before, after):
    """Require equal projected records except the declared type corrections.

    Data-row IDs are recorded but may change when the App saves field edits.
    Aggregate/raw IDs and all other projected attributes must remain identical.
    """
    old, new = inspect_repair_provider(before), inspect_repair_provider(after)
    if new["types"] != {"Phone": 2, "Email": 1}:
        raise PreparationError("The field types were not restored to Mobile/Home")
    if old["identity"] != new["identity"] or old["contact"] != new["contact"]:
        raise PreparationError("Contact identity or values changed during type repair")
    for table in ("contacts", "raw_contacts"):
        if before[table] != after[table]:
            raise PreparationError("Protected aggregate/raw fields changed during type repair")
    old_rows = {row["mimetype"]: row for row in before["data"]}
    new_rows = {row["mimetype"]: row for row in after["data"]}
    if set(old_rows) != set(new_rows):
        raise PreparationError("Data membership changed during type repair")
    data_ids = {}
    for mime, row in old_rows.items():
        allowed = {"_id"} | ({"data2"} if mime in (PHONE_MIME, EMAIL_MIME) else set())
        if {k: v for k, v in row.items() if k not in allowed} != {
                k: v for k, v in new_rows[mime].items() if k not in allowed}:
            raise PreparationError("Protected data fields changed during type repair")
        data_ids[mime] = {"before": row["_id"], "after": new_rows[mime]["_id"]}
    return {"identity": new["identity"], "before_types": old["types"], "after_types": new["types"],
            "all_other_projected_fields_unchanged": True, "data_row_ids": data_ids}


def inspect_repair_editor(state):
    root = tree(state)
    parents = {child: parent for parent in root.iter() for child in parent}
    kinds = {}
    for hint, labels in TYPE_TEXT.items():
        edits = [n for n in root.iter() if n.get("class") == "android.widget.EditText" and
                 n.get("hint") == hint and n.get("showing-hint") == "false"]
        if len(edits) != 1:
            raise PreparationError("Repair editor must contain exactly one populated phone/email")
        parent = parents[edits[0]]
        while parent is not None:
            spinners = [n for n in parent.iter() if n.get("class") == "android.widget.Spinner"
                        and n.get("content-desc") == hint]
            if spinners:
                if len(spinners) != 1:
                    raise PreparationError("Ambiguous populated field type")
                selected = one(spinners[0], "android:id/text1")
                if selected.get("text") not in labels:
                    raise PreparationError("Unknown UI field type; refusing repair")
                kinds[hint] = labels[selected.get("text")]
                selected.set("text", EXPECTED[hint])
                break
            parent = parents.get(parent)
        else:
            raise PreparationError("Missing populated field type")
    normalized = {**state, "xml": ET.tostring(root, encoding="unicode")}
    return {**inspect_editor(normalized), "types": kinds}


def inspect_repair_detail(state):
    root = tree(state)
    parents = {child: parent for parent in root.iter() for child in parent}
    headers = nodes(root, PREFIX + "header")
    kinds = {}
    for header in headers:
        raw = header.get("text", "")
        hint = "Email" if "@" in raw else "Phone"
        selected = one(parents[header], PREFIX + "text")
        label = selected.get("text")
        if hint in kinds or label not in TYPE_TEXT[hint]:
            raise PreparationError("Unknown or duplicate detail field/type")
        verb = "Email" if hint == "Email" else "Call"
        if parents[header].get("content-desc") != f"{verb} {label} {raw}":
            raise PreparationError("Detail field type is not bound to the value")
        kinds[hint] = TYPE_TEXT[hint][label]
        selected.set("text", EXPECTED[hint])
        parents[header].set("content-desc", f"{verb} {EXPECTED[hint]} {raw}")
    normalized = {**state, "xml": ET.tostring(root, encoding="unicode")}
    return {**inspect_detail(normalized), "types": kinds}


def inspect_type_menu(state, selected_type):
    if not activity(state, EDITOR):
        raise PreparationError("Type menu is outside the controlled contact editor")
    root = tree(state)
    listings = [n for n in root.iter() if n.get("class") == "android.widget.ListView"]
    if len(listings) != 1 or listings[0].get("package") != PACKAGE:
        raise PreparationError("Type menu is missing, ambiguous, or foreign")
    options = [n for n in listings[0].iter() if n.get("class") == "android.widget.CheckedTextView"]
    if not options or any(n.get("package") != PACKAGE for n in options):
        raise PreparationError("Type menu options are unavailable")
    texts = [n.get("text") for n in options]
    if len(texts) != len(set(texts)) or any(not isinstance(value, str) or not value for value in texts):
        raise PreparationError("Type menu has ambiguous options")
    selected = [n.get("text") for n in options if n.get("checked") == "true"]
    if selected != [selected_type]:
        raise PreparationError("Type menu selection differs from the verified field")
    return texts


class ContactsTypeRepair(ContactsPreparer):
    def __init__(self, device, checker, directory, report, provider_reader, timeout=360):
        super().__init__(device, checker, directory, report, timeout)
        self.provider_reader = provider_reader
        report["provider_snapshots"] = []

    def provider(self, label):
        snapshot = self.provider_reader(deadline=self.deadline)
        path = self.directory / f'{len(self.report["provider_snapshots"]):03d}_{label}_contacts_provider.json'
        path.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.report["provider_snapshots"].append(str(path))
        return snapshot, inspect_repair_provider(snapshot)

    def visible_editor(self):
        self.act({"op": "hide_keyboard"})
        state = self.wait("controlled_editor", lambda s: activity(s, EDITOR) and
                          {n.get("hint") for n in tree(s).iter() if n.get("class") == "android.widget.EditText"}
                          >= {"First name", "Last name", "Phone", "Email"})
        return state, inspect_repair_editor(state)

    def change_type(self, hint, expected, current):
        selector = f'//*[@class="android.widget.Spinner" and @content-desc="{hint}" and ../*//*[@hint="{hint}" and @showing-hint="false"]]'
        self.click("xpath", selector)
        state = self.wait("type_menu", lambda s: any(n.get("class") == "android.widget.ListView" for n in tree(s).iter()))
        options = inspect_type_menu(state, current)
        if expected not in options and hint == "Phone":
            self.act({"op": "swipe", "target": {"by": "xpath", "value": "//android.widget.ListView"},
                      "direction": "down", "percent": 0.7})
            state = self.wait("phone_menu_scrolled", lambda s: any(n.get("class") == "android.widget.CheckedTextView"
                              and n.get("text") == expected for n in tree(s).iter()))
            options = inspect_type_menu(state, current)
        if expected not in options:
            raise PreparationError("The measured target type is not visible; no further scrolling is authorized")
        self.click("xpath", f'//android.widget.CheckedTextView[@text="{expected}"]')
        state, form = self.visible_editor()
        if form["types"][hint] != TYPE_TEXT[hint][expected]:
            raise PreparationError("Selected field type did not change as requested")
        return state, form

    def run(self, *, reset_test_contact=False, restore_known_field_types=False):
        if not reset_test_contact or not restore_known_field_types:
            raise PreparationError("Both --reset-test-contact and --restore-known-field-types are required")
        before, expected = self.provider("before")
        self.report["original_owned_fixture"] = expected
        state = self.capture("initial")
        if not any(component.startswith(PACKAGE + "/") for component in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("contacts_foreground", lambda s: any(v.startswith(PACKAGE + "/") for v in s.get("activity", [])))
        if activity(state, EDITOR):
            raise PreparationError("An existing or unsaved editor is never repaired; return to saved detail/list first")
        if activity(state, PEOPLE):
            if inspect_contact_list(state)["count"] != 1:
                raise PreparationError("Expected one complete visible owned contact")
            self.click("id", PREFIX + "cliv_name_textview")
            state = self.wait("owned_detail", lambda s: activity(s, DETAIL))
        detail = inspect_repair_detail(state)
        if not _same_values(detail, expected["contact"]) or detail["types"] != expected["types"]:
            raise PreparationError("Saved detail and private Provider disagree")
        if expected["types"] == {"Phone": 2, "Email": 1}:
            self.report["repair"] = compare_repair(before, before)
            self.report["changed"] = False
            return
        self.click("id", PREFIX + "menu_edit")
        state, form = self.visible_editor()
        if not _same_values(form, expected["contact"]) or form["types"] != expected["types"]:
            raise PreparationError("Opened editor differs from the saved owned fixture")
        for hint in ("Phone", "Email"):
            target = EXPECTED[hint]
            if form["types"][hint] == TYPE_TEXT[hint][target]:
                continue
            current = next(label for label, code in TYPE_TEXT[hint].items() if code == form["types"][hint])
            state, form = self.change_type(hint, target, current)
            if not _same_values(form, expected["contact"]):
                raise PreparationError("Type selection changed another visible field")
        presave, presave_owned = self.provider("before_save")
        if presave_owned != expected or any(presave[table] != before[table] for table in ("contacts", "raw_contacts", "data")):
            raise PreparationError("Stored data changed before the controlled save")
        self.click("id", PREFIX + "editor_menu_save_button")
        state = self.wait("saved_repaired_detail", lambda s: activity(s, DETAIL))
        if not _same_values(inspect_detail(state), expected["contact"]):
            raise PreparationError("Saved repaired values differ from the original fixture")
        after, _ = self.provider("after")
        self.report["repair"] = compare_repair(before, after)
        self.report["changed"] = True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reset-test-contact", action="store_true")
    parser.add_argument("--restore-known-field-types", action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/contacts-2004-type-repair")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="repair-", dir=args.output_dir.resolve()))
    report = {"scope": "external_fixture_type_repair_not_agent_evaluation", "task_id": 2004, "model_calls": 0,
              "reset_test_contact_authorized": args.reset_test_contact,
              "restore_known_field_types_authorized": args.restore_known_field_types,
              "started_at": datetime.now(timezone.utc).isoformat(), "passed": False}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        if not args.reset_test_contact or not args.restore_known_field_types:
            raise PreparationError("Both --reset-test-contact and --restore-known-field-types are required")
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next((item for item in suite["tasks"] if item["id"] == 2004), None)
        if task is None or task["app"] != PACKAGE or any(task["environment"].get(k) != v for k, v in ENVIRONMENT.items()):
            raise PreparationError("Task 2004 is absent or differs from the measured environment")
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        helper = ContactsTypeRepair(device, suite["checks"], directory, report,
                                    partial(read_contacts_snapshot, args.adb, args.device))
        report["environment"] = device.preflight(task, deadline=helper.deadline)
        helper.run(reset_test_contact=args.reset_test_contact, restore_known_field_types=args.restore_known_field_types)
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
