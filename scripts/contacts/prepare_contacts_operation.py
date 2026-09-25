"""Prepare explicit single-contact parameter fixtures with read-only Provider evidence.

Only known synthetic records may be created/reset/deleted, with explicit flags.
The inherited UI primitives keep transaction evidence and validate full inventory.
"""

from __future__ import annotations
import argparse
from copy import deepcopy
from datetime import datetime, timezone
from functools import partial
import json
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from scripts.contacts.operation_contract import instance_contract
from scripts.contacts.prepare_contacts_2002 import (
    ContactsPreparer,
    PACKAGE,
    PREFIX,
    PEOPLE,
    EDITOR,
    DETAIL,
    PreparationError,
    activity,
    tree,
    nodes,
    one,
)
from scripts.contacts.prepare_contacts_2004 import ENVIRONMENT
from scripts.contacts.prepare_contacts_2009 import (
    ContactsFavoritePreparer,
    inspect_list,
    inspect_detail,
    inspect_seed_editor,
    verify_transaction_subset,
    _page_ready,
)
from resumebench.evaluation.apps.contacts_checks import (
    bind_contacts_identity,
    validate_contacts_inventory,
)
from resumebench.batch.legacy_guards import guard_initial

ROOT = Path(__file__).resolve().parents[2]


def inspect_provider(snapshot, record):
    _, source, initial, goal = instance_contract(record)
    tables = validate_contacts_inventory(snapshot)
    if not any(tables.values()):
        return {"kind": "empty", "identity": None, "contact": None}
    candidates = (
        [goal]
        if source == 2002
        else [
            {**initial, "phone": phone, "email": email}
            for phone in (initial["phone"], goal["phone"])
            for email in (initial["email"], goal["email"])
        ]
    )
    matches = []
    for spec in candidates:
        verdict = bind_contacts_identity(snapshot, spec)
        if verdict["status"] == "true":
            matches.append(
                {"kind": "owned", "identity": verdict["binding"], "contact": spec}
            )
    if len(matches) != 1:
        raise PreparationError(
            "Storage is neither empty nor exactly the declared single owned contact"
        )
    return matches[0]


def inspect_draft(state, record):
    _, source, initial, goal = instance_contract(record)
    normalized = deepcopy(state)
    root = tree(state)
    if source == 2004:
        titles = [n for n in root.iter() if n.get("text") == "Edit contact"]
        if len(titles) != 1:
            raise PreparationError("Expected the original contact editor")
        titles[0].set("text", "Create new contact")
        normalized["xml"] = ET.tostring(root, encoding="unicode")
    candidates = (
        [goal]
        if source == 2002
        else [
            {**initial, "phone": phone, "email": email}
            for phone in (initial["phone"], goal["phone"])
            for email in (initial["email"], goal["email"])
        ]
    )
    for spec in candidates:
        try:
            fields = inspect_seed_editor(normalized, {**spec, "starred": 0})
        except PreparationError:
            continue
        if source == 2004 and any(
            sum(bool(v) for v in values) != 1 for values in fields.values()
        ):
            continue
        if source == 2002 and any(v for values in fields.values() for v in values):
            if [v for v in fields["Phone"] if v] != [goal["phone"]]:
                raise PreparationError(
                    "A partial create draft needs the unique instance phone before owned discard"
                )
        return fields
    raise PreparationError(
        "Draft contains unknown, incomplete, duplicated or incorrectly typed fields"
    )


class ContactsOperationPreparer(ContactsFavoritePreparer):
    def __init__(
        self, device, directory, report, provider_reader, *, instance, timeout=600
    ):
        self.instance = deepcopy(instance)
        self.task_id, self.source, self.initial, self.goal = instance_contract(instance)
        ContactsPreparer.__init__(self, device, None, Path(directory), report, timeout)
        self.contacts = {"target": {**(self.initial or self.goal), "starred": 0}}
        self.provider_reader = provider_reader
        report.update(
            provider_snapshots=[],
            transaction={"created": {}, "deleted": [], "stage": "initial"},
        )

    def open_blank(self, state):
        inspect_list(state, {})
        self.click("id", PREFIX + "floating_action_button")
        state = self.wait(
            "create_or_account_prompt",
            lambda s: bool(nodes(tree(s), PREFIX + "account_header_container"))
            or bool(nodes(tree(s), PREFIX + "left_button")),
        )
        if nodes(tree(state), PREFIX + "left_button"):
            root = tree(state)
            if (
                one(root, PREFIX + "text").get("text")
                != "Take a minute to add an account that will back up your contacts to Google."
                or one(root, PREFIX + "left_button").get("text") != "CANCEL"
            ):
                raise PreparationError("Unknown account prompt")
            self.click("id", PREFIX + "left_button")
        self.act({"op": "hide_keyboard"})
        state = self.wait(
            "blank_editor",
            lambda s: _page_ready(s, EDITOR)
            and {n.get("hint") for n in tree(s).iter()}
            >= {"First name", "Last name", "Phone", "Email"},
        )
        if any(
            v for values in inspect_draft(state, self.instance).values() for v in values
        ):
            raise PreparationError("Fresh create editor must be blank")
        return state

    def run(
        self,
        desired,
        *,
        seed_test_contact=False,
        reset_test_contact=False,
        remove_test_contact=False,
    ):
        if desired not in {"baseline", "entry", "clean"}:
            raise PreparationError("Unsupported Contacts operation state")
        current = inspect_provider(self.provider("initial"), self.instance)
        self.report["initial_provider_fixture"] = deepcopy(current)
        guard_initial(self.task_id, current)
        expected = (
            {}
            if current["kind"] == "empty"
            else {"target": {**current["contact"], "starred": 0}}
        )
        bindings = {} if not expected else {"target": current["identity"]}
        self.report["transaction"].update(
            initial_objects=deepcopy(expected), initial_bindings=deepcopy(bindings)
        )
        self.transaction("initial_verified")
        authorized = reset_test_contact if self.source == 2004 else remove_test_contact
        changing_owned = bool(expected) and (
            self.source == 2002
            or desired == "clean"
            or current["contact"] != self.initial
        )
        if changing_owned and not authorized:
            raise PreparationError(
                "Changing/removing the exact owned contact requires explicit reset/remove flag"
            )
        if (
            self.source == 2004
            and not expected
            and desired != "clean"
            and not seed_test_contact
        ):
            raise PreparationError(
                "Creating the edit fixture requires --seed-test-contact"
            )
        state = self.capture("initial")
        if not any(v.startswith(PACKAGE + "/") for v in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait(
                "contacts_foreground",
                lambda s: any(
                    v.startswith(PACKAGE + "/") for v in s.get("activity", [])
                ),
            )
        if activity(state, EDITOR):
            if not authorized:
                raise PreparationError(
                    "Discarding an owned draft requires explicit reset/remove flag"
                )
            self.act({"op": "hide_keyboard"})
            state = self.capture("draft")
            self.report["discarded_form"] = inspect_draft(state, self.instance)
            self.click("accessibility_id", "Cancel")
            state = self.wait(
                "cancelled_or_confirmation",
                lambda s: activity(s, PEOPLE)
                or activity(s, DETAIL)
                or bool(nodes(tree(s), "android:id/message")),
            )
            if nodes(tree(state), "android:id/message"):
                if (
                    one(tree(state), "android:id/message").get("text")
                    != "Discard changes?"
                    or one(tree(state), "android:id/button1").get("text") != "DISCARD"
                ):
                    raise PreparationError("Unknown discard confirmation")
                self.click("id", "android:id/button1")
                state = self.wait(
                    "discarded_editor",
                    lambda s: activity(s, PEOPLE) or activity(s, DETAIL),
                )
            if (
                inspect_provider(self.provider("after_discard"), self.instance)
                != current
            ):
                raise PreparationError("Discarding the draft changed saved data")
        if activity(state, DETAIL):
            if not expected:
                raise PreparationError(
                    "Visible detail is not owned by current Provider evidence"
                )
            inspect_detail(state, expected["target"])
            state = self.list_after_back(expected)
        inspect_list(state, expected)
        self.verify_navigation()
        state = self.wait(
            "unfiltered_list",
            lambda s: _page_ready(s, PEOPLE)
            and any(
                n.get("content-desc") == "Open navigation drawer"
                for n in tree(s).iter()
            )
            and not nodes(tree(s), PREFIX + "nav_all_contacts"),
        )
        inspect_list(state, expected)
        if expected and (desired == "clean" or self.source == 2002):
            state, expected, bindings = self.delete_one(
                state, "target", expected, bindings
            )
        elif self.source == 2004 and desired != "clean":
            if not expected:
                state, expected, bindings = self.seed_one(
                    state, "target", expected, bindings
                )
            elif current["contact"] != self.initial:
                self.open_detail(state, "target", expected)
                self.click("id", PREFIX + "menu_edit")
                self.wait("edit_original", lambda s: _page_ready(s, EDITOR))
                for hint, key in (("Phone", "phone"), ("Email", "email")):
                    if expected["target"][key] != self.initial[key]:
                        self.act(
                            {
                                "op": "replace_text",
                                "target": {
                                    "by": "xpath",
                                    "value": '//android.widget.EditText[@hint="'
                                    + hint
                                    + '" and @showing-hint="false"]',
                                },
                                "text": self.initial[key],
                            }
                        )
                self.act({"op": "hide_keyboard"})
                inspect_draft(self.capture("reset_draft"), self.instance)
                self.click("id", PREFIX + "editor_menu_save_button")
                self.wait("saved_reset", lambda s: _page_ready(s, DETAIL))
                expected = deepcopy(self.contacts)
                verify_transaction_subset(
                    self.provider("reset_saved"), expected, bindings
                )
                state = self.list_after_back(expected)
        if desired == "entry":
            if self.source == 2002:
                state = self.open_blank(state)
            else:
                self.open_detail(state, "target", expected)
                self.click("id", PREFIX + "menu_edit")
                self.act({"op": "hide_keyboard"})
                state = self.wait("edit_entry", lambda s: _page_ready(s, EDITOR))
                fields = inspect_draft(state, self.instance)
                if [v for v in fields["Email"] if v] != [self.initial["email"]]:
                    raise PreparationError(
                        "Entry email is not the unsaved original value"
                    )
        else:
            inspect_list(state, expected)
        verify_transaction_subset(self.provider("final"), expected, bindings)
        final = inspect_provider(self.provider("final_fixture"), self.instance)
        self.transaction("complete")
        self.report.update(
            final_provider_fixture=final,
            final_check=f"contacts_{self.task_id}_"
            + ("home" if desired == "baseline" else desired),
        )


def main(argv=None, *, instance):
    task_id, _, _, _ = instance_contract(instance)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state", choices=("baseline", "entry", "clean"), default="baseline"
    )
    for flag in ("seed-test-contact", "reset-test-contact", "remove-test-contact"):
        parser.add_argument("--" + flag, action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument(
        "--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb")
    )
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument(
        "--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / f"artifacts/contacts-{task_id}-preparation",
    )
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(
        tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve())
    )
    report = {
        "scope": "fixture_preparation_not_agent_evaluation",
        "task_id": task_id,
        "model_calls": 0,
        "requested_state": args.state,
        "passed": False,
        "instance": deepcopy(instance),
        "started_at": datetime.now(timezone.utc).isoformat(),
    }
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(payload) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot

        task = next(
            t
            for t in json.loads(args.tasks_config.read_text())["tasks"]
            if t["id"] == task_id
        )
        if task.get("app") != PACKAGE or task.get("environment") != ENVIRONMENT:
            raise PreparationError(
                "Registered environment differs from Contacts contract"
            )
        device = AppiumDevice(
            args.device,
            adb_path=args.adb,
            appium_url=args.appium_url,
            width=1080,
            height=2400,
            event_callback=event,
        )
        helper = ContactsOperationPreparer(
            device,
            directory,
            report,
            partial(read_contacts_snapshot, args.adb, args.device),
            instance=instance,
        )
        report["environment"] = device.preflight(task, deadline=helper.deadline)
        helper.run(
            args.state,
            seed_test_contact=args.seed_test_contact,
            reset_test_contact=args.reset_test_contact,
            remove_test_contact=args.remove_test_contact,
        )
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
                report["session_cleanup"] = {"status": "error", "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        )
    print(json.dumps({"directory": str(directory), **report}, ensure_ascii=False))
    return 0 if report["passed"] else 1
