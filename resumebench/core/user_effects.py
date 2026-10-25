"""Narrow, private authorization of a validated user edit.

The declaration is an expected change, not proof of persisted data. The final
Calendar snapshot must still prove it. No effect is activated from mode, a
partial flow, or the contents of the final record.
"""
from copy import deepcopy


class UserEffectConfigError(ValueError):
    pass


def _required_exact(conditions, value):
    """A positive conjunct must require the literal value, not just an OR arm."""
    for condition in conditions:
        if "any_of" in condition or condition.get("exactly", 1) == 0:
            continue
        if any(condition.get("equals", {}).get(key) == value for key in ("text", "content-desc")):
            return True
        if _required_exact(condition.get("descendants", []), value):
            return True
    return False


def validate_user_effects(scenario, task, flow, checker):
    """Return only the evaluator's normalized four-field effect declarations."""
    if "user_effects" not in scenario:
        return {}
    effects = scenario["user_effects"]
    if not isinstance(effects, dict) or not effects:
        raise UserEffectConfigError("user_effects must be a nonempty object")
    rules = checker.config["checks"]
    goal = rules[task["rule_key"]]
    if goal.get("source") == "android_breezy":
        from resumebench.evaluation.apps.breezy_takeover import validate_user_effects as validate_breezy_user_effects
        return validate_breezy_user_effects(scenario, task, flow, checker)
    if goal.get("source") == "android_chrome":
        from resumebench.evaluation.apps.chrome_takeover import validate_user_effects as validate_chrome_user_effects
        return validate_chrome_user_effects(scenario, task, flow, checker)
    if goal.get("source") == "fossify_gallery":
        from resumebench.evaluation.apps.gallery_evidence import validate_gallery_user_effects
        return validate_gallery_user_effects(scenario, task, flow, checker)
    if goal.get("source") == "android_loop":
        from resumebench.evaluation.apps.loop import validate_loop_user_effects
        return validate_loop_user_effects(scenario, task, flow, checker)
    if goal.get("source") == "android_tasks":
        from resumebench.evaluation.apps.tasks_evidence import validate_tasks_user_effects
        return validate_tasks_user_effects(scenario, task, flow, checker)
    if goal.get("source") == "android_wikipedia":
        from resumebench.evaluation.apps.wikipedia_evidence import validate_wikipedia_user_effects
        return validate_wikipedia_user_effects(scenario, task, flow, checker)
    if (goal.get("source") != "android_calendar" or goal.get("expectation") != "event_transition"
            or goal.get("package") != task["app"]):
        raise UserEffectConfigError("user_effects requires the task's Calendar event-transition goal")
    policies = {role: spec.get("description", {}) for role, spec in goal["transitions"].items()
                if spec.get("state") == "kept"}
    allowed_fields = {"source", "target", "field", "value", "evidence_check"}
    normalized = {}
    for effect_id, effect in effects.items():
        if not isinstance(effect_id, str) or not effect_id.strip():
            raise UserEffectConfigError("effect id must be a nonempty string")
        if not isinstance(effect, dict) or set(effect) != allowed_fields:
            raise UserEffectConfigError("effect declaration has unknown or missing fields")
        if effect["source"] != "android_calendar" or effect["field"] != "description":
            raise UserEffectConfigError("only Calendar description effects are supported")
        role, value = effect["target"], effect["value"]
        if not isinstance(role, str) or role not in policies:
            raise UserEffectConfigError("effect target must be a kept initial event")
        if not isinstance(value, str) or not value.strip():
            raise UserEffectConfigError("effect value must be nonempty text")
        if policies[role] != {"policy": "initial_or_valid_takeover", "effect_id": effect_id,
                              "allowed_value": value}:
            raise UserEffectConfigError("effect must exactly match the task's allowed note change")
        check_name = effect["evidence_check"]
        if not isinstance(check_name, str) or check_name != flow["after_check"]:
            raise UserEffectConfigError("effect evidence_check must be this flow's after_check")
        evidence = rules.get(check_name)
        if (not isinstance(evidence, dict) or "source" in evidence
                or evidence.get("package") != task["app"]
                or not _required_exact(evidence.get("conditions", []), value)
                or not _required_exact(evidence.get("conditions", []), goal["initial_events"][role]["title"])):
            raise UserEffectConfigError("effect requires UI handoff evidence of the kept event and exact note")
        # The same transition and identities must be verified on resume, with
        # an exact note value. An unrelated title-only check is insufficient.
        expected_resume = deepcopy(goal)
        expected_resume.pop("ui_check", None)
        expected_resume["transitions"][role]["description"] = {"kind": "exact", "value": value}
        if not any({k: v for k, v in rules[name].items() if k != "ui_check"} == expected_resume
                   for name in scenario["resume_checks"]):
            raise UserEffectConfigError("effect requires the same resume transition with the exact saved note")
        normalized[effect_id] = {key: deepcopy(effect[key]) for key in ("source", "target", "field", "value")}
    # Avoid a partially declared set or two competing effects for one object.
    declared = {policy.get("effect_id") for policy in policies.values()
                if policy.get("policy") == "initial_or_valid_takeover"}
    if set(normalized) != declared or len({e["target"] for e in normalized.values()}) != len(normalized):
        raise UserEffectConfigError("scenario must declare the task's exact, non-conflicting effect set")
    return normalized
