"""Strict private evidence checks for one existing local Contacts fixture.

This narrow contract proves a contact edit, including original aggregate/raw
identity. It does not claim support for accounts, groups, photos, arbitrary MIME
rows, or multi-contact tasks. A complete readable mismatch is false; unavailable
or inconsistent evidence is error. UI entry/flow checks remain independent.
"""
from __future__ import annotations

import re

from resumebench.evaluation.apps.contacts_provider import AUTHORITY, COUNTS, MAX_ROWS, TABLES

NAME_MIME = "vnd.android.cursor.item/name"
PHONE_MIME = "vnd.android.cursor.item/phone_v2"
EMAIL_MIME = "vnd.android.cursor.item/email_v2"
CONTACT_FIELDS = {"display_name", "given_name", "family_name", "phone", "email", "phone_type", "email_type"}
ACCOUNT_FIELDS = {"account_name", "account_type"}


class ContactsCheckConfigError(ValueError):
    pass


def _object(value, allowed, required, label):
    if not isinstance(value, dict) or set(value) - allowed or required - set(value):
        raise ContactsCheckConfigError(f"{label}: unknown or missing fields")


def _contact_spec(value, label):
    _object(value, CONTACT_FIELDS, CONTACT_FIELDS, label)
    for key in CONTACT_FIELDS - {"phone_type", "email_type"}:
        if not isinstance(value[key], str) or not value[key].strip():
            raise ContactsCheckConfigError(f"{label}.{key} must be nonempty text")
    if not re.fullmatch(r"[0-9]{7,15}", value["phone"]):
        raise ContactsCheckConfigError(f"{label}.phone must contain 7 to 15 ASCII digits")
    for key, expected in (("phone_type", 2), ("email_type", 1)):
        if type(value[key]) is not int or value[key] != expected:
            raise ContactsCheckConfigError(f"{label}.{key} currently requires {expected}")


def validate_contacts_rule(rule, name="contacts check"):
    required = {"source", "package", "expectation", "contact"}
    allowed = required | {"account", "preserve_initial_identity", "initial_contact", "ui_check"}
    _object(rule, allowed, required, name)
    if rule["source"] != "android_contacts" or rule["expectation"] != "contact":
        raise ContactsCheckConfigError(f"{name}: only android_contacts/contact is supported")
    if not isinstance(rule["package"], str) or not re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", rule["package"]):
        raise ContactsCheckConfigError(f"{name}.package must be an Android package")
    _contact_spec(rule["contact"], f"{name}.contact")
    if "account" in rule:
        _object(rule["account"], ACCOUNT_FIELDS, ACCOUNT_FIELDS, f"{name}.account")
        # Current pilot is device-local and has no account selector or consent
        # protocol. Never silently expand access to synced/address-book data.
        if any(rule["account"][key] is not None for key in ACCOUNT_FIELDS):
            raise ContactsCheckConfigError(f"{name}.account currently requires a null local account")
    if "ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()):
        raise ContactsCheckConfigError(f"{name}.ui_check must be a nonempty check name")
    if "preserve_initial_identity" in rule and type(rule["preserve_initial_identity"]) is not bool:
        raise ContactsCheckConfigError(f"{name}.preserve_initial_identity must be boolean")
    if rule.get("preserve_initial_identity", False):
        _contact_spec(rule.get("initial_contact"), f"{name}.initial_contact")
        for key in ("display_name", "given_name", "family_name", "phone_type", "email_type"):
            if rule["initial_contact"][key] != rule["contact"][key]:
                raise ContactsCheckConfigError(f"{name}: existing-contact edit must preserve {key}")
    elif "initial_contact" in rule:
        raise ContactsCheckConfigError(f"{name}.initial_contact requires preserve_initial_identity=true")


def validate_contacts_inventory(snapshot):
    """Validate complete typed inventory, raising ValueError on unreadable data.

    Preparation helpers may use this read-only boundary before proving that all
    three tables are empty. It does not confer ownership of nonempty records.
    """
    if not isinstance(snapshot, dict) or snapshot.get("status") != "ok":
        raise ValueError("missing_or_failed_contacts_provider_evidence")
    if snapshot.get("source_authority") != AUTHORITY:
        raise ValueError("contacts_provider_authority_mismatch")
    tables = {}
    for table, schema in TABLES.items():
        rows, count = snapshot.get(table), snapshot.get(COUNTS[table])
        if not isinstance(rows, list) or type(count) is not int or count != len(rows) or count > MAX_ROWS:
            raise ValueError("malformed_contacts_inventory_count")
        seen = set()
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(schema):
                raise ValueError("malformed_contacts_inventory_columns")
            for key, kind in schema.items():
                value = row[key]
                if value is None:
                    continue
                if kind == "int" and type(value) is not int:
                    raise ValueError("malformed_contacts_integer")
                if kind == "text" and not isinstance(value, str):
                    raise ValueError("malformed_contacts_text")
                if kind == "scalar" and type(value) not in (int, str):
                    raise ValueError("malformed_contacts_scalar")
                if type(value) is int and not -(2 ** 63) <= value < 2 ** 63:
                    raise ValueError("malformed_contacts_integer_range")
            if type(row["_id"]) is not int or row["_id"] <= 0 or row["_id"] in seen:
                raise ValueError("malformed_contacts_identity")
            seen.add(row["_id"])
        tables[table] = rows
    contacts = {row["_id"]: row for row in tables["contacts"]}
    raw = {row["_id"]: row for row in tables["raw_contacts"]}
    for row in contacts.values():
        if row["starred"] not in (0, 1) or row["has_phone_number"] not in (0, 1):
            raise ValueError("malformed_contacts_boolean")
    for row in raw.values():
        if row["deleted"] not in (0, 1):
            raise ValueError("malformed_raw_contact_deleted_flag")
        if row["deleted"] == 0 and row["contact_id"] not in contacts:
            raise ValueError("orphan_live_raw_contact")
    for row in tables["data"]:
        parent = raw.get(row["raw_contact_id"])
        if parent is None or row["contact_id"] != parent["contact_id"]:
            raise ValueError("malformed_contact_data_membership")
        if row["mimetype"] is None or not row["mimetype"] or row["data15_is_null"] not in (0, 1):
            raise ValueError("malformed_contact_data_type")
    return tables


def _condition(name, passed, **details):
    return {"name": name, "status": "true" if passed else "false", **details}


def _phone_matches(value, expected):
    # Formatting alone may change when the UI saves. Do not erase arbitrary
    # letters, extensions, country codes, or other semantically different data.
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9 ()-]+", value)) and re.sub(r"[ ()-]", "", value) == expected


def _type_matches(value, expected):
    return (type(value) is int and value == expected) or (isinstance(value, str) and value == str(expected))


def _empty(row, fields):
    return all(row[key] in (None, "") for key in fields)


def _single_contact(tables, expected, account, *, starred=0):
    """Check one validated object scope; v4 callers retain unstarred semantics.

    The set evaluator establishes complete inventory and membership before
    passing a per-object scope. This function never discards unknown rows.
    """
    contacts, raws, data = tables["contacts"], tables["raw_contacts"], tables["data"]
    live_raws = [row for row in raws if row["deleted"] == 0]
    details = [_condition("aggregate_contact_count", len(contacts) == 1, matches=len(contacts)),
               _condition("live_raw_contact_count", len(live_raws) == 1, matches=len(live_raws)),
               _condition("no_unsupported_raw_rows", len(raws) == 1, matches=len(raws)),
               _condition("exact_name_phone_email_rows", len(data) == 3, matches=len(data))]
    if len(contacts) != 1 or len(raws) != 1 or len(live_raws) != 1:
        return details, None
    contact, raw = contacts[0], raws[0]
    details.extend([_condition("local_account", all(raw[k] == v for k, v in account.items())),
                    _condition("one_raw_owns_contact", raw["contact_id"] == contact["_id"]),
                    _condition("display_name", contact["display_name"] == expected["display_name"]),
                    _condition("not_starred" if starred == 0 else "starred", contact["starred"] == starred),
                    _condition("has_phone_number", contact["has_phone_number"] == 1)])
    selected = {}
    for label, mime in (("name", NAME_MIME), ("phone", PHONE_MIME), ("email", EMAIL_MIME)):
        matches = [row for row in data if row["mimetype"] == mime]
        details.append(_condition(f"one_{label}_row", len(matches) == 1, matches=len(matches)))
        if len(matches) == 1:
            row = selected[label] = matches[0]
            details.append(_condition(f"{label}_belongs_to_contact", row["raw_contact_id"] == raw["_id"]
                                      and row["contact_id"] == contact["_id"]))
            details.append(_condition(f"{label}_has_no_blob", row["data15_is_null"] == 1))
    if "name" in selected:
        row = selected["name"]
        details.extend([_condition("structured_name", row["data1"] == expected["display_name"]
                                   and row["data2"] == expected["given_name"] and row["data3"] == expected["family_name"]),
                        _condition("name_style", row["data10"] in (None, "", 1, "1")
                                   and row["data11"] in (None, "", 0, "0")),
                        _condition("no_extra_name_fields", _empty(row, [f"data{i}" for i in range(4, 15)
                                                                       if i not in (10, 11)]))])
    if "phone" in selected:
        row = selected["phone"]
        normalized = row["data4"]
        # A normalized US local number may be supplied automatically by Android.
        allowed_normalized = {None, "", expected["phone"], "+" + expected["phone"]}
        if len(expected["phone"]) == 10:
            allowed_normalized.add("+1" + expected["phone"])
        details.extend([_condition("phone", _phone_matches(row["data1"], expected["phone"])),
                        _condition("mobile_type", _type_matches(row["data2"], expected["phone_type"])),
                        _condition("phone_normalization", normalized in allowed_normalized),
                        _condition("no_extra_phone_fields", _empty(row, ["data3"] + [f"data{i}" for i in range(5, 15)]))])
    if "email" in selected:
        row = selected["email"]
        details.extend([_condition("email", row["data1"] == expected["email"]),
                        _condition("home_email_type", _type_matches(row["data2"], expected["email_type"])),
                        _condition("no_extra_email_fields", _empty(row, [f"data{i}" for i in range(3, 15)]))])
    identity = {"contact_id": contact["_id"], "raw_contact_id": raw["_id"]}
    return details, identity


def bind_contacts_identity(snapshot, expected_contact, account=None):
    """Bind verified original object IDs, for private evaluator use only."""
    account = {key: None for key in ACCOUNT_FIELDS} if account is None else account
    try:
        details, binding = _single_contact(validate_contacts_inventory(snapshot), expected_contact, account)
        passed = all(item["status"] == "true" for item in details)
        return {"status": "true" if passed else "false", "conditions": details,
                "binding": binding if passed else None}
    except (ValueError, TypeError, KeyError) as exc:
        return {"status": "error", "reason": str(exc), "binding": None}


def evaluate_contacts(rule, state):
    """Evaluate typed private snapshots; no UI parsing, I/O, or model calls.

    The runner supplies ``contacts_provider`` only to initial/terminal checks.
    With ``preserve_initial_identity``, it also supplies the unchanged private
    ``initial_contacts_provider`` snapshot. Never reconstruct initial IDs from
    terminal state or expose either inventory to the Agent/flow observations.
    """
    try:
        validate_contacts_rule(rule)
        if not isinstance(state, dict):
            raise ValueError("missing_contacts_evidence_state")
        account = rule.get("account", {key: None for key in ACCOUNT_FIELDS})
        details, identity = _single_contact(validate_contacts_inventory(state.get("contacts_provider")), rule["contact"], account)
        if rule.get("preserve_initial_identity", False):
            initial = bind_contacts_identity(state.get("initial_contacts_provider"), rule["initial_contact"], account)
            if initial["status"] != "true":
                return {"status": "error", "source": "android_contacts", "reason": "initial_contact_binding_unavailable",
                        "initial_binding_check": initial}
            details.append(_condition("same_initial_contact_and_raw_identity", identity == initial["binding"]))
        return {"status": "true" if all(item["status"] == "true" for item in details) else "false",
                "source": "android_contacts", "identity": identity, "conditions": details}
    except (ValueError, TypeError, KeyError) as exc:
        return {"status": "error", "source": "android_contacts", "reason": str(exc)}
