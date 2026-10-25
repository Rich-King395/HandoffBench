"""Opt-in ownership guards for batch calls to the calibrated legacy helpers.

Standalone helpers retain their original explicit flags.  The batch wrapper
activates this context only while one helper runs, before it can modify owned
business objects.  No evidence from this module is passed to a GUI Agent.
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy

from resumebench.core.instances import source_task_id

_CONTEXT = ContextVar("resumebench_legacy_fixture_context", default=None)


class OwnershipError(ValueError):
    pass


@contextmanager
def ownership_context(task_id, *, owner, device, adb):
    context = {"task_id": task_id, "owner": owner, "device": device, "adb": adb,
               "initial_guard": None}
    token = _CONTEXT.set(context)
    try:
        yield context
    finally:
        _CONTEXT.reset(token)


def _fail(message):
    raise OwnershipError(message)


def _calendar_guard(task_id, inventory, previous):
    events = inventory.get("events")
    calendars = inventory.get("calendars")
    if not isinstance(events, list) or not isinstance(calendars, list):
        _fail("Complete Calendar provider evidence is required before lifecycle mutation")
    if previous is None:
        if events:
            _fail("A fresh batch cannot adopt existing Calendar events; supply their original batch owner manifest")
        return
    old = previous.get("final_inventory", previous.get("baseline_inventory"))
    if not isinstance(old, dict) or calendars != old.get("calendars"):
        _fail("Calendar container identity changed since preparation")
    # Creation task 2003 starts without an event; its existing strict helper
    # proves the one allowed title/time/description and exact deletion predicate.
    if source_task_id(task_id) == 2003:
        return
    owned_ids = {row.get("_id") for row in old.get("events", [])}
    if any(row.get("_id") not in owned_ids for row in events):
        _fail("Calendar event ID is not bound by the original preparation")


def guard_initial(task_id, inventory):
    """Called by helpers after their first complete read, before mutations."""
    context = _CONTEXT.get()
    if context is None:
        return
    # Clock 2008 deliberately reuses the verified 2001 creation routine after
    # its own guard, but only while the entire list is the two original alarms.
    if task_id == 2001 and context["task_id"] == 2008 and context["initial_guard"]:
        from scripts.clock.prepare_clock_2001 import BASELINE
        if isinstance(inventory, dict) and set(inventory) == set(BASELINE):
            return
        _fail("Nested Clock creation no longer has the proven empty fixture baseline")
    if context["task_id"] != task_id or context["initial_guard"] is not None:
        _fail("Lifecycle inventory guard was invoked for an unexpected task or more than once")
    owner = context["owner"]
    previous = owner.get("helper_report") if owner else None
    if owner is not None and not isinstance(previous, dict):
        _fail("The original helper evidence is missing from the ownership manifest")
    operation = source_task_id(task_id)
    if operation in (2001, 2005, 2008):
        from scripts.clock.prepare_clock_2001 import BASELINE
        if previous is None and set(inventory) != set(BASELINE):
            _fail("A fresh batch cannot adopt an existing test alarm; supply its original batch owner manifest")
        # The helper proves every visible row, all original values, and the
        # task-specific allowed target states. Clock has no persisted ID proof.
    elif operation == 2002:
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
        inventory = read_contacts_snapshot(context["adb"], context["device"])
        if inventory.get("status") != "ok":
            _fail("Cannot prove complete Contacts storage before creation-task setup")
        if previous is None and any(inventory.get(name) != 0 for name in
                                    ("contact_count", "raw_contact_count", "data_count")):
            _fail("A fresh Contacts creation trial requires completely empty provider storage")
        # For cleanup, the existing helper additionally verifies the exact
        # saved synthetic contact and refuses unrelated/partial contacts.
    elif operation == 2004:
        if previous is None:
            if inventory.get("kind") != "empty":
                _fail("A fresh batch cannot adopt an existing Contacts edit fixture")
        elif inventory.get("kind") != "empty":
            expected = previous.get("final_provider_fixture", {}).get("identity")
            if not expected or inventory.get("identity") != expected:
                _fail("Contact/raw/data identities differ from the original preparation")
    elif operation == 2009:
        if previous is None:
            if inventory.get("objects") or inventory.get("bindings"):
                _fail("A fresh batch cannot adopt an existing favorite-contact duo")
        elif inventory.get("bindings"):
            expected = previous.get("final_provider_fixture", {}).get("bindings")
            if not expected or inventory["bindings"] != expected:
                _fail("Favorite-contact identities differ from the original preparation")
    elif operation in (2003, 2006, 2010):
        _calendar_guard(task_id, inventory, previous)
    elif operation == 2011:
        if previous is None and inventory.get("distance_units") != "miles":
            _fail("Initial Maps units must already be miles; do not adopt or overwrite an unrelated preference")
    else:
        _fail("No lifecycle ownership guard is registered for this task")
    context["initial_guard"] = {"task_id": task_id, "passed": True,
                                "initialization": previous is None,
                                "inventory": deepcopy(inventory)}
