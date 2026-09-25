"""Explicit single-contact create/edit contracts; no device access or global mutation."""

from copy import deepcopy
import re
from scripts.contacts.prepare_contacts_2002 import PACKAGE, PreparationError
from scripts.contacts.prepare_contacts_2004 import ENVIRONMENT
from resumebench.evaluation.apps.contacts_checks import validate_contacts_rule

ACCOUNT = {"account_name": None, "account_type": None}
SCENARIOS = {2002: "fill_phone", 2004: "fill_email"}


def instance_contract(record):
    if (
        not isinstance(record, dict)
        or record.get("source_task_id") not in SCENARIOS
        or record.get("app") != PACKAGE
        or type(record.get("task_id")) is not int
        or record["task_id"] <= 2033
    ):
        raise PreparationError(
            "Not an explicit Contacts create/edit parameter instance"
        )
    source, tid = record["source_task_id"], record["task_id"]
    if (
        record.get("template_id") != f"task_{source}.v1"
        or record.get("source_scenario_id") != f"contacts_{source}_{SCENARIOS[source]}"
        or record.get("scenario_id") != f"contacts_{tid}_{SCENARIOS[source]}"
    ):
        raise PreparationError("Contacts operation or scenario identity differs")
    params = record.get("parameters", {})
    required = {"environment", "account", "contact", "proposed_scenario_id"}
    if source == 2004:
        required.add("initial_contact")
    if (
        not isinstance(params, dict)
        or set(params) != required
        or params.get("environment") != ENVIRONMENT
        or params.get("account") != ACCOUNT
        or params.get("proposed_scenario_id") != record["scenario_id"]
    ):
        raise PreparationError(
            "Contacts operation parameters differ from the explicit contract"
        )
    goal = deepcopy(params["contact"])
    initial = deepcopy(params.get("initial_contact"))
    rule = {
        "source": "android_contacts",
        "package": PACKAGE,
        "expectation": "contact",
        "account": ACCOUNT,
        "contact": goal,
    }
    if initial is not None:
        rule.update(preserve_initial_identity=True, initial_contact=initial)
    try:
        validate_contacts_rule(rule)
    except (ValueError, TypeError, KeyError) as exc:
        raise PreparationError("Invalid Contacts operation fields") from exc
    for spec in (goal,) if initial is None else (initial, goal):
        if (
            spec["given_name"] != "ResumeBench"
            or not re.fullmatch(r"[A-Za-z]+", spec["family_name"])
            or spec["display_name"] != "ResumeBench " + spec["family_name"]
            or not re.fullmatch(r"202555[0-9]{4}", spec["phone"])
            or not re.fullmatch(r"[a-z.]+@example\.com", spec["email"])
        ):
            raise PreparationError(
                "Contact values leave the calibrated synthetic domain"
            )
    if source == 2004 and (
        goal["phone"] == initial["phone"] or goal["email"] == initial["email"]
    ):
        raise PreparationError("Editing requires a different phone and email")
    return tid, source, initial, goal
