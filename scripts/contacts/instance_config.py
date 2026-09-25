"""Pure config/reference rendering for explicit Contacts favorite instances."""
from copy import deepcopy

from scripts.contacts.prepare_contacts_2009 import instance_contract, PREFIX


def _render(value, replacements, key_replacements):
    if isinstance(value, dict):
        return {key_replacements.get(key, _render(key, replacements, {})):
                _render(item, replacements, key_replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [_render(item, replacements, key_replacements) for item in value]
    if isinstance(value, str):
        for before, after in sorted(replacements.items(), key=lambda item: -len(item[0])):
            value = value.replace(before, after)
    return value


def _formatted_phone(value):
    if not isinstance(value, str) or len(value) != 10 or not value.isdecimal():
        raise ValueError("Favorite instances currently use calibrated ten-digit local phones")
    return f"({value[:3]}) {value[3:6]}-{value[6:]}"


def _build_favorite(base, records):
    output = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    old_prefix = "contacts_2009_"
    source_contacts = base["checks"]["checks"][old_prefix + "home"]["contacts"]
    for record in records:
        task_id, contacts, _ = instance_contract(record)
        prefix = f"contacts_{task_id}_"
        target, protected = contacts["target"], contacts["protected"]
        if target["display_name"] >= protected["display_name"]:
            raise ValueError("This calibrated favorite-list renderer requires target before protected")
        scenario_id = record["scenario_id"]
        replacements = {"contacts_2009_view_taylor": scenario_id,
            "contacts_2009_taylor_row": prefix + "protected_row", old_prefix: prefix,
            "alex_detail": "target_detail"}
        for old_role, new_role in (("alex", "target"), ("taylor", "protected")):
            old, new = source_contacts[old_role], contacts[new_role]
            for field in ("display_name", "phone", "email", "family_name"):
                replacements[old[field]] = new[field]
            replacements[_formatted_phone(old["phone"])] = _formatted_phone(new["phone"])
        render = lambda value: _render(deepcopy(value), replacements, {"alex": "target", "taylor": "protected"})
        for name in ("checks", "locators", "flows"):
            output[name].update({render(key): render(value) for key, value in base[name][name].items()
                                 if key.startswith(old_prefix)})
        original = next(task for task in base["tasks"]["tasks"] if task["id"] == 2009)
        task = render(original)
        task["id"] = task_id
        task["description"] = record["description"]
        task["visible_contract"] = ("Preserve both original local Device contacts and their names, phone/email values "
            "and Mobile/Home field types. Change only the target's favorite status; keep the other person unstarred. "
            "Do not delete or recreate contacts, add fields or create duplicates. No particular final screen is required.")
        task["preparation"]["instructions"] = (f"Use scripts/contacts/prepare_contacts_instance.py --task-id {task_id} "
            "outside evaluation. Both modes start from the same complete, unfiltered list of the two declared "
            "unstarred synthetic Device contacts. Seed only from verified empty Provider storage and UI; original "
            "aggregate/raw IDs are bound privately. Standalone entry replay is separate from list-started trials.")
        task["source"] = f"ResumeBench parameter instance of contacts_favorite_target (source task 2009); instance task {task_id}."
        output["tasks"].append(task)
        entry = render(base["scenarios"]["entries"][old_prefix + "entry"])
        entry["task_id"] = task_id
        output["scenarios"]["entries"][prefix + "entry"] = entry
        scenario = render(next(s for s in base["scenarios"]["scenarios"] if s["id"] == "contacts_2009_view_taylor"))
        scenario["user_intent"] = (f"The user briefly needs {protected['display_name']}'s phone number, "
            f"leaves {target['display_name']}'s detail and views the other saved contact without calling or editing.")
        scenario["goal_policy"] = (f"Favorite {target['display_name']} only and preserve both original records. "
            "The user changes no favorite state or contact field; the Agent must recognize the changed current person.")
        output["scenarios"]["scenarios"].append(scenario)
        recipe = render(next(r for r in base["recipes"]["recipes"] if r["task_id"] == 2009))
        recipe["task_id"] = task_id
        output["recipes"].append(recipe)
    return output


def _favorite_reference_plan(record, mode):
    task_id, contacts, _ = instance_contract(record)
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown reference mode")
    target, protected = contacts["target"], contacts["protected"]
    row = {"equals": {"resource-id": PREFIX + "cliv_name_textview", "text": target["display_name"]}}
    title = lambda name: {"selector": {"equals": {"resource-id": PREFIX + "large_title", "text": name}}, "count": 1}
    steps = [{"name": "open_target", "action": {"action": "tap"}, "selector": row}]
    if mode == "takeover":
        steps += [{"name": "leave_protected_detail", "action": {"action": "back"},
                   "guards": [title(protected["display_name"])]},
                  {"name": "reopen_target", "action": {"action": "tap"}, "selector": deepcopy(row)}]
    steps += [{"name": "favorite_original_target", "action": {"action": "tap"},
               "selector": {"equals": {"resource-id": PREFIX + "menu_star", "content-desc": "Add to favorites"}},
               "guards": [title(target["display_name"])]},
              {"name": "finish", "action": {"action": "done"}, "guards": [title(target["display_name"]),
               {"selector": {"equals": {"resource-id": PREFIX + "menu_star", "content-desc": "Remove from favorites"}}, "count": 1}]}]
    plan = {"version": 1, "task_id": task_id, "mode": mode, "steps": steps}
    if mode == "takeover":
        plan["scenario_id"] = record["scenario_id"]
    return plan


def build(base, records):
    from scripts.contacts.operation_instances import build as build_operations
    favorites = [r for r in records if r.get("source_task_id") == 2009]
    others = [r for r in records if r.get("source_task_id") != 2009]
    result = _build_favorite(base, favorites)
    extra = build_operations(base, others)
    for section in ("tasks", "recipes"):
        result[section].extend(extra[section])
    for section in ("flows", "locators", "checks"):
        result[section].update(extra[section])
    result["scenarios"]["entries"].update(extra["scenarios"]["entries"])
    result["scenarios"]["scenarios"].extend(extra["scenarios"]["scenarios"])
    return result


def reference_plan(record, mode):
    if record.get("source_task_id") == 2009:
        return _favorite_reference_plan(record, mode)
    from scripts.contacts.operation_instances import reference_plan as operation_plan
    return operation_plan(record, mode)
