"""Private, pure checks for exactly two owned local Contacts objects.

All three tables are validated before scoping any object. A final rule binds
each semantic role to its verified initial contact/raw IDs, never to a fresh
name match in the final inventory. This module performs no device or model I/O.
"""
from __future__ import annotations

import re

from resumebench.evaluation.apps.contacts_checks import (
    ACCOUNT_FIELDS, CONTACT_FIELDS, ContactsCheckConfigError, _condition,
    _contact_spec, _object, _single_contact, validate_contacts_inventory,
)

SET_FIELDS = CONTACT_FIELDS | {"starred"}


def _account(value, label):
    _object(value, ACCOUNT_FIELDS, ACCOUNT_FIELDS, label)
    if any(value[key] is not None for key in ACCOUNT_FIELDS):
        raise ContactsCheckConfigError(f"{label}: only the null Device account is supported")


def _objects(value, label):
    if not isinstance(value, dict) or len(value) != 2:
        raise ContactsCheckConfigError(f"{label}: exactly two semantic roles are required")
    for key, contact in value.items():
        if not isinstance(key, str) or re.fullmatch(r"[a-z][a-z0-9_]*", key) is None:
            raise ContactsCheckConfigError(f"{label}: role keys must be nonempty lowercase identifiers")
        _object(contact, SET_FIELDS, SET_FIELDS, f"{label}.{key}")
        _contact_spec({field: contact[field] for field in CONTACT_FIELDS}, f"{label}.{key}")
        if type(contact["starred"]) is not int or contact["starred"] not in (0, 1):
            raise ContactsCheckConfigError(f"{label}.{key}.starred must be integer 0 or 1")
    for field in ("display_name", "phone", "email"):
        if len({contact[field] for contact in value.values()}) != 2:
            raise ContactsCheckConfigError(f"{label}: the two {field} values must be distinct")


def validate_contacts_set_rule(rule, name="contacts set check"):
    required = {"source", "package", "expectation", "account", "contacts"}
    _object(rule, required | {"ui_check", "preserve_initial_identity", "initial_contacts"}, required, name)
    if rule["source"] != "android_contacts" or rule["expectation"] != "contact_set":
        raise ContactsCheckConfigError(f"{name}: only android_contacts/contact_set is supported")
    if not isinstance(rule["package"], str) or re.fullmatch(
            r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", rule["package"]) is None:
        raise ContactsCheckConfigError(f"{name}.package must be an Android package")
    _account(rule["account"], f"{name}.account")
    _objects(rule["contacts"], f"{name}.contacts")
    if "ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()):
        raise ContactsCheckConfigError(f"{name}.ui_check must be a nonempty check name")
    preserve = rule.get("preserve_initial_identity", False)
    if type(preserve) is not bool:
        raise ContactsCheckConfigError(f"{name}.preserve_initial_identity must be boolean")
    if preserve:
        initial = rule.get("initial_contacts")
        _objects(initial, f"{name}.initial_contacts")
        if set(initial) != set(rule["contacts"]):
            raise ContactsCheckConfigError(f"{name}: initial and final roles must match")
        for role, target in rule["contacts"].items():
            if initial[role]["starred"] != 0:
                raise ContactsCheckConfigError(f"{name}: both initial contacts must be unstarred")
            if any(initial[role][field] != target[field] for field in CONTACT_FIELDS):
                raise ContactsCheckConfigError(f"{name}: the favorite operation must preserve all contact fields")
        if sum(contact["starred"] for contact in rule["contacts"].values()) != 1:
            raise ContactsCheckConfigError(f"{name}: exactly one contact must change from unstarred to starred")
    elif "initial_contacts" in rule:
        raise ContactsCheckConfigError(f"{name}.initial_contacts requires preserve_initial_identity=true")
    elif any(contact["starred"] != 0 for contact in rule["contacts"].values()):
        raise ContactsCheckConfigError(f"{name}: an initial contact set must have both contacts unstarred")


def _evaluate_objects(tables, expected, account, *, initial_bindings=None):
    contacts, raws, data = tables["contacts"], tables["raw_contacts"], tables["data"]
    details = [
        _condition("aggregate_contact_count", len(contacts) == 2, matches=len(contacts)),
        _condition("live_raw_contact_count", sum(row["deleted"] == 0 for row in raws) == 2),
        _condition("exact_raw_contact_count", len(raws) == 2, matches=len(raws)),
        _condition("exact_data_count", len(data) == 6, matches=len(data)),
    ]
    objects, bindings = {}, {}
    # No filtering can hide a third contact, a tombstone, or an unknown data row.
    if not all(item["status"] == "true" for item in details):
        return {"status": "false", "conditions": details, "objects": objects, "bindings": None}
    for role, spec in expected.items():
        if initial_bindings is None:
            candidates = [row for row in contacts if row["display_name"] == spec["display_name"]]
            role_raws = [row for row in raws if candidates and row["contact_id"] == candidates[0]["_id"]] if len(candidates) == 1 else []
        else:
            identity = initial_bindings[role]
            candidates = [row for row in contacts if row["_id"] == identity["contact_id"]]
            role_raws = [row for row in raws if row["_id"] == identity["raw_contact_id"]]
        raw_ids = {row["_id"] for row in role_raws}
        role_data = [row for row in data if row["raw_contact_id"] in raw_ids]
        scoped = {"contacts": candidates, "raw_contacts": role_raws, "data": role_data}
        checks, identity = _single_contact(scoped, spec, account, starred=spec["starred"])
        if initial_bindings is not None:
            checks.append(_condition("same_initial_contact_and_raw_identity", identity == initial_bindings[role]))
        passed = all(item["status"] == "true" for item in checks)
        objects[role] = {"status": "true" if passed else "false", "conditions": checks, "identity": identity}
        if passed:
            bindings[role] = identity
        details.append(_condition("verified_" + role, passed))
    if len(bindings) == 2:
        details.append(_condition("roles_have_distinct_contact_and_raw_ids",
            len({value["contact_id"] for value in bindings.values()}) == 2 and
            len({value["raw_contact_id"] for value in bindings.values()}) == 2))
    passed = all(item["status"] == "true" for item in details)
    return {"status": "true" if passed else "false", "conditions": details, "objects": objects,
            "bindings": bindings if passed else None}


def bind_contacts_set(snapshot, expected_objects, account=None):
    """Prove exact ownership before returning both role-to-ID bindings.

    Unlike an initial rule, this preparation interface accepts any explicit
    0/1 favorite combination. Profile/complete-inventory requirements are equal.
    It confers no permission to modify records and never accepts partial sets.
    """
    try:
        account = {key: None for key in ACCOUNT_FIELDS} if account is None else account
        _account(account, "account")
        _objects(expected_objects, "contacts")
        return _evaluate_objects(validate_contacts_inventory(snapshot), expected_objects, account)
    except (ValueError, TypeError, KeyError) as exc:
        return {"status": "error", "reason": str(exc), "bindings": None}


def evaluate_contacts_set(rule, state):
    """Read only supplied private initial/terminal snapshots; never UI/history."""
    try:
        validate_contacts_set_rule(rule)
        if not isinstance(state, dict):
            raise ValueError("missing_contacts_evidence_state")
        bindings = None
        if rule.get("preserve_initial_identity", False):
            initial = bind_contacts_set(state.get("initial_contacts_provider"), rule["initial_contacts"], rule["account"])
            if initial["status"] != "true":
                return {"status": "error", "source": "android_contacts", "reason": "initial_contacts_binding_unavailable",
                        "initial_binding_check": initial}
            bindings = initial["bindings"]
        verdict = _evaluate_objects(validate_contacts_inventory(state.get("contacts_provider")), rule["contacts"],
                                    rule["account"], initial_bindings=bindings)
        return {**verdict, "source": "android_contacts", **({"initial_bindings": bindings} if bindings is not None else {})}
    except (ValueError, TypeError, KeyError) as exc:
        return {"status": "error", "source": "android_contacts", "reason": str(exc)}
