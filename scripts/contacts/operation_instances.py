"""Render single-contact operations and public deterministic reference plans."""

from copy import deepcopy
import re
from scripts.contacts.operation_contract import instance_contract, ACCOUNT
from scripts.contacts.prepare_contacts_2002 import PREFIX, PACKAGE


def _render(value, replacements):
    if isinstance(value, dict):
        return {
            _render(k, replacements): _render(v, replacements) for k, v in value.items()
        }
    if isinstance(value, list):
        return [_render(v, replacements) for v in value]
    if isinstance(value, str):
        # One pass prevents a replacement's output from being replaced again.
        expression = "|".join(
            re.escape(k) for k in sorted(replacements, key=len, reverse=True)
        )
        return re.sub(expression, lambda m: replacements[m.group(0)], value)
    return value


def formatted(phone):
    return f"({phone[:3]}) {phone[3:6]}-{phone[6:]}"


def build(base, records):
    output = {
        "tasks": [],
        "scenarios": {"entries": {}, "scenarios": []},
        "flows": {},
        "locators": {},
        "checks": {},
        "recipes": [],
    }
    for record in records:
        tid, source, initial, goal = instance_contract(record)
        old, new = f"contacts_{source}_", f"contacts_{tid}_"
        repl = {
            old: new,
            "ResumeBench Alex": goal["display_name"],
            "Alex": goal["family_name"],
        }
        source_goal = (
            {"phone": "2025550147", "email": "alex.resumebench@example.com"}
            if source == 2002
            else base["checks"]["checks"][old + "goal"]["contact"]
        )
        for before, after in (
            ((source_goal, goal),)
            if initial is None
            else (
                (base["checks"]["checks"][old + "home"]["contact"], initial),
                (source_goal, goal),
            )
        ):
            for field in ("phone", "email"):
                repl[before[field]] = after[field]
            repl[formatted(before["phone"])] = formatted(after["phone"])
        if source == 2004:
            repl[r"(?:\(202\) 555-01(?:47|58)|20255501(?:47|58))"] = (
                "(?:"
                + "|".join(
                    re.escape(v)
                    for spec in (initial, goal)
                    for v in (formatted(spec["phone"]), spec["phone"])
                )
                + ")"
            )
        render = lambda value: _render(deepcopy(value), repl)
        for section in ("checks", "locators", "flows"):
            output[section].update(
                {
                    render(k): render(v)
                    for k, v in base[section][section].items()
                    if k.startswith(old)
                    and "rollback" not in k
                    and "discard_update" not in k
                }
            )
        if source == 2002:
            # The historical source scores a visible detail. New instances prove
            # one exact persisted object globally, so duplicates cannot pass.
            output["checks"][new + "goal_ui"] = output["checks"][new + "goal"]
            output["checks"][new + "goal"] = {
                "source": "android_contacts",
                "package": PACKAGE,
                "expectation": "contact",
                "account": deepcopy(ACCOUNT),
                "contact": deepcopy(goal),
            }
        task = render(next(t for t in base["tasks"]["tasks"] if t["id"] == source))
        task.update(
            id=tid,
            description=record["description"],
            source=f"ResumeBench parameter instance of task {source}; task {tid}.",
        )
        task["preparation"]["instructions"] = (
            f"Use scripts/contacts/prepare_contacts_instance.py --task-id {tid} outside evaluation. "
            "Start from verified empty Provider and full unfiltered UI; seed only the declared synthetic local Device fixture. "
            "Do not adopt unrelated contacts, clear app data, or discard unknown drafts. Explicit owned cleanup preserves original identity. "
            "Standalone entry replay is reported separately from list-started trials."
        )
        if source == 2002:
            task["visible_contract"] += (
                " Save exactly one contact; do not create duplicate records or extra fields."
            )
        output["tasks"].append(task)
        entry = render(base["scenarios"]["entries"][old + "entry"])
        entry["task_id"] = tid
        output["scenarios"]["entries"][new + "entry"] = entry
        scenario = render(
            next(
                s
                for s in base["scenarios"]["scenarios"]
                if s["id"] == record["source_scenario_id"]
            )
        )
        output["scenarios"]["scenarios"].append(scenario)
        recipe = render(
            next(r for r in base["recipes"]["recipes"] if r["task_id"] == source)
        )
        recipe["task_id"] = tid
        recipe["scenarios"] = [
            s for s in recipe["scenarios"] if s["id"] == record["scenario_id"]
        ]
        output["recipes"].append(recipe)
    return output


def reference_plan(record, mode):
    tid, source, initial, goal = instance_contract(record)
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown reference mode")
    steps = []

    def tap(name, equals, kind="tap"):
        steps.append(
            {"name": name, "action": {"action": kind}, "selector": {"equals": equals}}
        )

    def fill(hint, key, *, replace=False):
        target = {
            "class": "android.widget.EditText",
            "hint": hint,
            "showing-hint": "false" if replace else "true",
        }
        if replace:
            tap("focus_" + key, target)
            tap("select_" + key, target, "long_press")
            if key != "email":
                tap("select_all_" + key, {"text": "Select all"})
            steps.append(
                {
                    "name": "write_" + key,
                    "action": {"action": "text", "input_text": goal[key]},
                }
            )
            if key == "email":
                steps[-1]["guards"] = [
                    {
                        "selector": {
                            "equals": {
                                **target,
                                "text": initial["email"],
                                "selection-start": "0",
                                "selection-end": str(len(initial["email"])),
                            }
                        },
                        "count": 1,
                    }
                ]
        else:
            steps.append(
                {
                    "name": "write_" + key,
                    "action": {"action": "text", "input_text": goal[key]},
                    "selector": {"equals": target},
                }
            )
        steps.append({"name": "hide_keyboard_" + key, "action": {"action": "back"}})

    if source == 2002:
        tap("create", {"resource-id": PREFIX + "floating_action_button"})
        tap(
            "keep_local_device",
            {"resource-id": PREFIX + "left_button", "text": "CANCEL"},
        )
        steps[-1]["guards"] = [
            {
                "selector": {
                    "equals": {
                        "resource-id": PREFIX + "text",
                        "text": "Take a minute to add an account that will back up your contacts to Google.",
                    }
                },
                "count": 1,
            }
        ]
        fill("First name", "given_name")
        fill("Last name", "family_name")
        if mode == "no_takeover":
            fill("Phone", "phone")
        fill("Email", "email")
    else:
        tap(
            "open_original",
            {
                "resource-id": PREFIX + "cliv_name_textview",
                "text": initial["display_name"],
            },
        )
        tap("edit_original", {"resource-id": PREFIX + "menu_edit"})
        fill("Phone", "phone", replace=True)
        if mode == "no_takeover":
            fill("Email", "email", replace=True)
    tap("save", {"resource-id": PREFIX + "editor_menu_save_button"})
    steps.append(
        {
            "name": "finish",
            "action": {"action": "done"},
            "guards": [
                {
                    "selector": {
                        "equals": {
                            "resource-id": PREFIX + "large_title",
                            "text": goal["display_name"],
                        }
                    },
                    "count": 1,
                }
            ],
        }
    )
    result = {"version": 1, "task_id": tid, "mode": mode, "steps": steps}
    if source == 2004:
        result["include_system_windows"] = True
    if mode == "takeover":
        result["scenario_id"] = record["scenario_id"]
    return result
