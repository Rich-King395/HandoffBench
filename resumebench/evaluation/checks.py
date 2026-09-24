"""Read-only, three-valued checks against Android UI evidence.

The checker never takes a device screenshot, invokes an Agent, or equates a
matching page with task completion. ``applicability`` marks the evidence views
supported by a terminal verifier; an unsupported view is an error, not failure.
"""

from copy import deepcopy
import re
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


class CheckConfigError(ValueError):
    """The check contract cannot be interpreted safely."""


_PRIVATE_SOURCES = frozenset({"android_calendar", "android_contacts", "maps_preferences", "android_files",
                              "android_tasks", "fossify_gallery", "android_vlc", "android_wikipedia",
                              "android_youtube", "android_amazon_sort", "android_amazon_brand",
                              "android_youtube_search_filter", "android_chrome", "android_antennapod", "android_readera", "android_translate", "android_loop", "android_breezy"})


def _object(value, allowed, required, label):
    if not isinstance(value, dict):
        raise CheckConfigError(f"{label} must be an object")
    if set(value) - allowed or required - set(value):
        raise CheckConfigError(f"{label}: unknown or missing fields")


def _string(value, label):
    if not isinstance(value, str) or not value.strip():
        raise CheckConfigError(f"{label} must be a nonempty string")


def _conditions(value, label, *, version=1, depth=0, ancestors=None):
    ancestors = set() if ancestors is None else ancestors
    if depth > 8:
        raise CheckConfigError(f"{label}: condition nesting exceeds 8 levels")
    if id(value) in ancestors:
        raise CheckConfigError(f"{label}: recursive condition cycle")
    if not isinstance(value, list) or not value:
        raise CheckConfigError(f"{label} must contain conditions")
    ancestors = ancestors | {id(value)}
    names = set()
    for cond in value:
        if id(cond) in ancestors:
            raise CheckConfigError(f"{label}: recursive condition cycle")
        allowed = {"name", "equals", "prefixes", "regex", "exactly",
                   "point_inside", "within_resource_id"}
        if version >= 2:
            allowed |= {"descendants", "children", "any_of"}
        _object(cond, allowed, {"name"}, label)
        _string(cond["name"], f"{label}.name")
        if cond["name"] in names:
            raise CheckConfigError(f"{label}: duplicate condition name {cond['name']}")
        names.add(cond["name"])
        nested = {"version": version, "depth": depth + 1,
                  "ancestors": ancestors | {id(cond)}}
        if "any_of" in cond:
            _object(cond, {"name", "any_of"}, {"name", "any_of"}, label)
            _conditions(cond["any_of"], f"{label}.{cond['name']}.any_of", **nested)
            continue
        if not any(cond.get(k) for k in ("equals", "prefixes", "regex")):
            raise CheckConfigError(f"{label}: attribute predicates are required")
        for kind in ("equals", "prefixes", "regex"):
            predicates = cond.get(kind, {})
            if not isinstance(predicates, dict):
                raise CheckConfigError(f"{label}.{kind} must be an object")
            for key, val in predicates.items():
                _string(key, f"{label}.{kind} attribute")
                if not isinstance(val, str):
                    raise CheckConfigError(f"{label}.{kind} values must be strings")
                if kind == "regex":
                    try:
                        re.compile(val)
                    except re.error as exc:
                        raise CheckConfigError(f"{label}: invalid regex {val!r}") from exc
        if "exactly" in cond and (type(cond["exactly"]) is not int or cond["exactly"] < 0):
            raise CheckConfigError(f"{label}.exactly must be a nonnegative integer")
        if "point_inside" in cond:
            point = cond["point_inside"]
            if (not isinstance(point, list) or len(point) != 2
                    or any(type(x) is not int or x < 0 for x in point)
                    or cond.get("exactly") != 1):
                raise CheckConfigError(f"{label}: point_inside requires two nonnegative integers and exactly=1")
        if "within_resource_id" in cond:
            _string(cond["within_resource_id"], f"{label}.within_resource_id")
        for relation in ("descendants", "children"):
            if relation in cond:
                _conditions(cond[relation], f"{label}.{cond['name']}.{relation}", **nested)


def _evaluate(nodes, condition, *, allowed_nodes=None):
    if "any_of" in condition:
        alternatives = [_evaluate(nodes, item, allowed_nodes=allowed_nodes)
                        for item in condition["any_of"]]
        statuses = {item["status"] for item in alternatives}
        # A proven alternative is sufficient. Without one, an unknown
        # alternative must not be silently interpreted as a failed match.
        status = "true" if "true" in statuses else "error" if "error" in statuses else "false"
        return {"name": condition["name"], "status": status, "alternatives": alternatives}
    scope = nodes
    if "within_resource_id" in condition:
        parents = [n for n in nodes if n.get("resource-id") == condition["within_resource_id"]]
        candidate_nodes = set(nodes)
        # Do not let nested containers double count or pull in another package.
        # A children predicate must retain its immediate-child candidate scope.
        scope = list(dict.fromkeys(child for parent in parents for child in parent.iter("node")
                                   if child in candidate_nodes))
    matches = [node for node in scope if (
        all(node.get(k) == v for k, v in condition.get("equals", {}).items())
        and all(node.get(k, "").startswith(v) for k, v in condition.get("prefixes", {}).items())
        and all(re.fullmatch(v, node.get(k, "")) is not None for k, v in condition.get("regex", {}).items())
    )]
    relations = {name: [] for name in ("descendants", "children") if name in condition}
    if relations:
        confirmed = []
        allowed_nodes = set(nodes) if allowed_nodes is None else allowed_nodes
        for index, node in enumerate(matches):
            # Keep matching candidates separate from their allowed subtree:
            # children matches only immediate nodes, while a recursive predicate
            # can still inspect those nodes' descendants in the same package.
            descendants = [child for child in node.iter("node")
                           if child is not node and child in allowed_nodes]
            subtree_nodes = set(descendants)
            candidate_statuses = []
            for relation, evaluations in relations.items():
                candidates = descendants if relation == "descendants" else [
                    child for child in node if child.tag == "node" and child in allowed_nodes]
                details = [_evaluate(candidates, item, allowed_nodes=subtree_nodes)
                           for item in condition[relation]]
                status = _combine(details)
                evaluations.append({"candidate": index, "status": status, "conditions": details})
                candidate_statuses.append(status)
            # Both relation predicates must hold on this same candidate.
            if all(status == "true" for status in candidate_statuses):
                confirmed.append(node)
        matches = confirmed
        for relation, evaluations in relations.items():
            if any(item["status"] == "error" for item in evaluations):
                reason = "descendant_check_error" if relation == "descendants" else "child_check_error"
                return {"name": condition["name"], "status": "error",
                        "reason": reason, "matches": len(matches), **relations}
    passed = len(matches) == condition["exactly"] if "exactly" in condition else bool(matches)
    result = {"name": condition["name"], "status": "true" if passed else "false", "matches": len(matches)}
    result.update(relations)
    if passed and "point_inside" in condition:
        bounds = matches[0].get("bounds", "")
        parsed = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", bounds)
        if not parsed:
            return {**result, "status": "error", "reason": "missing_or_malformed_bounds"}
        left, top, right, bottom = map(int, parsed.groups())
        if right <= left or bottom <= top:
            return {**result, "status": "error", "reason": "empty_or_inverted_bounds"}
        x, y = condition["point_inside"]
        result.update(status="true" if left <= x < right and top <= y < bottom else "false", bounds=bounds)
    return result


def _combine(conditions):
    statuses = {item["status"] for item in conditions}
    return "error" if "error" in statuses else "false" if "false" in statuses else "true"


def _canonical_component(component):
    package, activity = component.split("/", 1)
    return package + "/" + (package + activity if activity.startswith(".") else activity)


_CALENDAR_IDENTITY = {"account_name", "account_type", "name", "calendar_displayName", "calendar_timezone"}
_CALENDAR_INTS = {"_id", "calendar_access_level", "visible", "sync_events"}
_CALENDAR_TEXT = _CALENDAR_IDENTITY | {"ownerAccount"}
_EVENT_INTS = {"_id", "calendar_id", "dtstart", "dtend", "allDay", "original_id", "deleted"}
_EVENT_TEXT = {"title", "description", "eventTimezone", "eventEndTimezone",
               "rrule", "rdate", "exrule", "exdate", "duration"}


def _calendar_rule(rule, name, *, version=3):
    required = {"source", "package", "calendar", "expectation"}
    optional = {"event", "ui_check"} | ({"preserve_initial_identity"} if version >= 4 else set())
    _object(rule, required | optional, required, name)
    if "preserve_initial_identity" in rule and (
            rule["preserve_initial_identity"] is not True or rule["expectation"] != "event"):
        raise CheckConfigError(f"{name}.preserve_initial_identity requires true and an event expectation")
    _object(rule["calendar"], _CALENDAR_IDENTITY, _CALENDAR_IDENTITY, f"{name}.calendar")
    for key, value in rule["calendar"].items():
        _string(value, f"{name}.calendar.{key}")
    if rule["expectation"] not in ("empty", "event"):
        raise CheckConfigError(f"{name}.expectation must be empty or event")
    if "ui_check" in rule:
        _string(rule["ui_check"], f"{name}.ui_check")
    zones = [rule["calendar"]["calendar_timezone"]]
    if rule["expectation"] == "empty":
        if "event" in rule:
            raise CheckConfigError(f"{name}: empty expectation cannot contain event")
    else:
        keys = {"title", "start_ms", "end_ms", "timezone", "all_day", "recurring", "count"}
        event = rule.get("event")
        _object(event, keys | {"description"}, keys, f"{name}.event")
        _string(event["title"], f"{name}.event.title")
        _string(event["timezone"], f"{name}.event.timezone")
        zones.append(event["timezone"])
        for key in ("start_ms", "end_ms"):
            if type(event[key]) is not int or event[key] < 0:
                raise CheckConfigError(f"{name}.event.{key} must be a nonnegative epoch millisecond integer")
        if event["end_ms"] <= event["start_ms"]:
            raise CheckConfigError(f"{name}.event.end_ms must follow start_ms")
        if type(event["count"]) is not int or event["count"] != 1:
            raise CheckConfigError(f"{name}.event.count must be 1")
        for key in ("all_day", "recurring"):
            if event[key] is not False:
                raise CheckConfigError(f"{name}.event.{key} currently supports only false")
        if "description" in event and not isinstance(event["description"], str):
            raise CheckConfigError(f"{name}.event.description must be a string")
    for zone in zones:
        try:
            ZoneInfo(zone)
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise CheckConfigError(f"{name}: invalid IANA timezone") from exc


def _provider_rows(snapshot, key, integers, texts):
    rows = snapshot.get(key)
    count = snapshot.get("calendar_count" if key == "calendars" else "event_count")
    if not isinstance(rows, list) or type(count) is not int or count != len(rows):
        raise ValueError("malformed_calendar_provider_inventory")
    ids = set()
    for row in rows:
        if not isinstance(row, dict) or (integers | texts) - row.keys():
            raise ValueError("malformed_calendar_provider_row")
        for column in integers:
            if row[column] is not None and type(row[column]) is not int:
                raise ValueError("malformed_calendar_provider_column")
        for column in texts:
            if row[column] is not None and not isinstance(row[column], str):
                raise ValueError("malformed_calendar_provider_column")
        if type(row["_id"]) is not int or row["_id"] <= 0 or row["_id"] in ids:
            raise ValueError("malformed_calendar_provider_identity")
        ids.add(row["_id"])
    return rows


def _evaluate_calendar(rule, state):
    snapshot = state.get("calendar_provider") if isinstance(state, dict) else None
    if not isinstance(snapshot, dict):
        raise ValueError("missing_calendar_provider_evidence")
    if snapshot.get("status") != "ok":
        raise ValueError("calendar_provider_read_error")
    if snapshot.get("source_authority") != "content://com.android.calendar":
        raise ValueError("calendar_provider_authority_mismatch")
    calendars = _provider_rows(snapshot, "calendars", _CALENDAR_INTS, _CALENDAR_TEXT)
    events = _provider_rows(snapshot, "events", _EVENT_INTS, _EVENT_TEXT)
    selected = [row for row in calendars if all(row[key] == value for key, value in rule["calendar"].items())]
    if len(selected) != 1:
        raise ValueError("calendar_identity_missing_or_ambiguous")
    calendar_ids = {row["_id"] for row in calendars}
    if any(type(row["calendar_id"]) is not int or row["calendar_id"] not in calendar_ids or row["deleted"] not in (0, 1)
           or row["deleted"] not in (0, 1) for row in events):
        raise ValueError("malformed_calendar_event_membership")
    owned = [row for row in events if row["calendar_id"] == selected[0]["_id"] and row["deleted"] == 0]
    details = [{"name": "live_owned_event_count", "status": "true" if len(owned) == (
        0 if rule["expectation"] == "empty" else rule["event"]["count"]) else "false", "matches": len(owned)}]
    if rule["expectation"] == "event" and len(owned) == 1:
        expected, row = rule["event"], owned[0]
        fields = {"title": expected["title"], "dtstart": expected["start_ms"], "dtend": expected["end_ms"],
                  "eventTimezone": expected["timezone"], "allDay": 0}
        if "description" in expected:
            fields["description"] = expected["description"]
        details.extend({"name": key, "status": "true" if row[key] == value else "false"}
                       for key, value in fields.items())
        details.append({"name": "eventEndTimezone", "status": "true" if row["eventEndTimezone"] in (
            None, expected["timezone"]) else "false"})
        regular = all(row[key] in (None, "") for key in ("rrule", "rdate", "exrule", "exdate", "duration"))
        regular = regular and row["original_id"] is None
        details.append({"name": "nonrecurring_event", "status": "true" if regular else "false"})
    if rule.get("preserve_initial_identity"):
        initial = state.get("initial_calendar_provider")
        if not isinstance(initial, dict) or initial.get("status") != "ok" or initial.get(
                "source_authority") != "content://com.android.calendar":
            raise ValueError("missing_or_invalid_initial_calendar_identity_evidence")
        old_calendars = _provider_rows(initial, "calendars", _CALENDAR_INTS, _CALENDAR_TEXT)
        old_events = _provider_rows(initial, "events", _EVENT_INTS, _EVENT_TEXT)
        old_calendar_ids = {row["_id"] for row in old_calendars}
        if any(type(row["calendar_id"]) is not int or row["calendar_id"] not in old_calendar_ids
               or row["deleted"] not in (0, 1) for row in old_events):
            raise ValueError("invalid_initial_event_calendar_membership")
        old_selected = [row for row in old_calendars if all(
            row[key] == value for key, value in rule["calendar"].items())]
        if len(old_selected) != 1:
            raise ValueError("ambiguous_initial_calendar_identity")
        old_owned = [row for row in old_events if row["calendar_id"] == old_selected[0]["_id"]
                     and row["deleted"] == 0]
        if len(old_owned) != 1:
            raise ValueError("initial_event_identity_requires_one_live_event")
        details.append({"name": "same_initial_calendar_and_event", "status": "true" if (
            len(owned) == 1 and selected[0]["_id"] == old_selected[0]["_id"]
            and owned[0]["_id"] == old_owned[0]["_id"]) else "false"})
    return {"status": _combine(details), "source": "android_calendar", "calendar_id": selected[0]["_id"],
            "conditions": details}


class Checker:
    def __init__(self, config):
        _object(config, {"version", "checks"}, {"version", "checks"}, "checks config")
        if type(config["version"]) is not int or config["version"] not in (1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11):
            raise CheckConfigError("Unsupported checks version")
        rules = config["checks"]
        if not isinstance(rules, dict) or not rules:
            raise CheckConfigError("checks must be a nonempty object")
        for name, rule in rules.items():
            _string(name, "check name")
            if isinstance(rule, dict) and "require_no_toasts" in rule and "source" in rule:
                raise CheckConfigError(f"{name}: require_no_toasts belongs on the referenced UI rule, not a private rule")
            if (isinstance(rule, dict) and rule.get("source") in {"android_chrome", "android_antennapod", "android_readera", "android_translate", "android_loop", "android_breezy"}
                    and config["version"] >= 11):
                if rule["source"] == "android_chrome":
                    from resumebench.evaluation.apps.chrome import validate_chrome_rule as validate_rule
                elif rule["source"] == "android_antennapod":
                    from resumebench.evaluation.apps.antennapod import validate_antennapod_rule as validate_rule
                elif rule["source"] == "android_readera":
                    from resumebench.evaluation.apps.readera import validate_readera_rule as validate_rule
                elif rule["source"] == "android_translate":
                    from resumebench.evaluation.apps.translate import validate_translate_rule as validate_rule
                elif rule["source"] == "android_loop":
                    from resumebench.evaluation.apps.loop import validate_loop_rule as validate_rule
                else:
                    from resumebench.evaluation.apps.breezy import validate_breezy_rule as validate_rule
                try:
                    validate_rule(rule)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                continue
            if isinstance(rule, dict) and "calendar_device_date" in rule:
                from resumebench.evaluation.apps.calendar_instance_date import validate_device_date_rule
                try:
                    rule = validate_device_date_rule(rule)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
            if (isinstance(rule, dict) and rule.get("source") in {
                    "android_youtube", "android_amazon_sort", "android_amazon_brand", "android_youtube_search_filter"}
                    and config["version"] >= 10):
                if rule["source"] == "android_youtube":
                    from resumebench.evaluation.apps.youtube_evidence import validate_youtube_rule as validate_rule
                elif rule["source"] == "android_amazon_brand":
                    from resumebench.evaluation.apps.amazon_brand_evidence import validate_amazon_brand_rule as validate_rule
                elif rule["source"] == "android_youtube_search_filter":
                    from resumebench.evaluation.apps.youtube_filter_evidence import validate_youtube_filter_rule as validate_rule
                else:
                    from resumebench.evaluation.apps.amazon_evidence import validate_amazon_sort_rule as validate_rule
                try:
                    validate_rule(rule)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                continue
            if (isinstance(rule, dict) and rule.get("source") in {"android_vlc", "android_wikipedia"}
                    and config["version"] >= 8):
                if rule["source"] == "android_vlc":
                    from resumebench.evaluation.apps.vlc_evidence import validate_vlc_rule as validate_rule
                else:
                    from resumebench.evaluation.apps.wikipedia_evidence import validate_wikipedia_rule as validate_rule
                try:
                    validate_rule(rule)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                continue
            if isinstance(rule, dict) and rule.get("source") == "android_tasks" and config["version"] >= 7:
                from resumebench.evaluation.apps.tasks_evidence import validate_tasks_rule
                try:
                    validate_tasks_rule(rule)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                continue
            if isinstance(rule, dict) and rule.get("source") == "fossify_gallery" and config["version"] >= 7:
                from resumebench.evaluation.apps.gallery_evidence import validate_gallery_rule
                try:
                    validate_gallery_rule(rule, name)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                continue
            if isinstance(rule, dict) and rule.get("source") == "android_files" and config["version"] >= 6:
                from resumebench.evaluation.apps.file_evidence import validate_files_rule
                try:
                    validate_files_rule(rule, name)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                continue
            if isinstance(rule, dict) and rule.get("source") == "maps_preferences" and config["version"] >= 5:
                from resumebench.evaluation.apps.maps_preferences import validate_maps_preferences_rule
                try:
                    validate_maps_preferences_rule(rule)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                continue
            if isinstance(rule, dict) and rule.get("source") in {"android_calendar", "android_contacts"} and (
                    config["version"] >= (3 if rule["source"] == "android_calendar" else 4)):
                try:
                    if rule["source"] == "android_calendar":
                        if config["version"] >= 5 and rule.get("expectation") in {"events", "event_transition"}:
                            from resumebench.evaluation.apps.calendar_transition_checks import validate_calendar_transition_rule
                            validate_calendar_transition_rule(rule, name)
                        else:
                            _calendar_rule(rule, name, version=config["version"])
                    elif config["version"] >= 5 and rule.get("expectation") == "contact_set":
                        from resumebench.evaluation.apps.contacts_set_checks import validate_contacts_set_rule
                        validate_contacts_set_rule(rule, name)
                    else:
                        from resumebench.evaluation.apps.contacts_checks import validate_contacts_rule
                        validate_contacts_rule(rule, name)
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
                _string(rule["package"], f"{name}.package")
                if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", rule["package"]) is None:
                    raise CheckConfigError(f"{name}.package must be an Android package")
                continue
            ui_fields = {"activity", "package", "conditions", "applicability"}
            if config["version"] >= 9:
                ui_fields.add("calendar_saved_time")
            if config["version"] >= 11:
                ui_fields.add("require_no_toasts")
            _object(rule, ui_fields,
                    {"activity", "package", "conditions"}, name)
            if "require_no_toasts" in rule and type(rule["require_no_toasts"]) is not bool:
                raise CheckConfigError(f"{name}.require_no_toasts must be a boolean")
            _string(rule["activity"], f"{name}.activity")
            _string(rule["package"], f"{name}.package")
            if (rule["package"] != "android"
                    and re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", rule["package"]) is None):
                raise CheckConfigError(f"{name}.package must be an Android package")
            component = re.fullmatch(r"([\w.$]+)/([\w.$]+)", rule["activity"])
            if not component or component.group(1) != rule["package"]:
                raise CheckConfigError(f"{name}.activity must be a component in its declared package")
            if "calendar_saved_time" in rule:
                if rule["package"] != "com.google.android.calendar":
                    raise CheckConfigError(f"{name}: calendar_saved_time requires Google Calendar")
                from resumebench.evaluation.apps.calendar_ui_time import validate_saved_time_spec
                try:
                    validate_saved_time_spec(rule["calendar_saved_time"])
                except ValueError as exc:
                    raise CheckConfigError(str(exc)) from exc
            _conditions(rule["conditions"], name, version=config["version"])
            if "applicability" in rule:
                app = rule["applicability"]
                _object(app, {"conditions", "on_mismatch"}, {"conditions", "on_mismatch"}, f"{name}.applicability")
                _conditions(app["conditions"], f"{name}.applicability", version=config["version"])
                _string(app["on_mismatch"], f"{name}.applicability.on_mismatch")
        for name, rule in rules.items():
            if "ui_check" in rule:
                referenced = rules.get(rule["ui_check"])
                if (not isinstance(referenced, dict) or "source" in referenced
                        or referenced["package"] != rule["package"]):
                    raise CheckConfigError(f"{name}.ui_check must reference a UI check in the same package")
        self.config = deepcopy(config)
        self.names = frozenset(rules)

    def required_evidence(self, names):
        """Declare private verification inputs without performing any I/O."""
        if isinstance(names, str):
            names = [names]
        return {self.config["checks"][name]["source"] for name in names if name in self.names
                and self.config["checks"][name].get("source") in _PRIVATE_SOURCES}

    def check(self, name, state):
        """Return a verdict; unusable evidence and unknown checks are errors."""
        if not isinstance(name, str) or name not in self.names:
            return {"status": "error", "reason": "unknown_check"}
        rule = self.config["checks"][name]
        try:
            if "calendar_device_date" in rule:
                from resumebench.evaluation.apps.calendar_instance_date import resolve_instance_calendar_rule
                rule = resolve_instance_calendar_rule(rule, state)
            if rule.get("source") in _PRIVATE_SOURCES:
                if not isinstance(state, dict):
                    raise ValueError("missing_or_malformed_private_evidence")
                if rule["source"] == "android_chrome":
                    from resumebench.evaluation.apps.chrome import evaluate_chrome
                    result = evaluate_chrome(rule, state)
                elif rule["source"] == "android_antennapod":
                    from resumebench.evaluation.apps.antennapod import evaluate_antennapod
                    result = evaluate_antennapod(rule, state)
                elif rule["source"] == "android_readera":
                    from resumebench.evaluation.apps.readera import evaluate_readera
                    result = evaluate_readera(rule, state)
                elif rule["source"] == "android_translate":
                    from resumebench.evaluation.apps.translate import evaluate_translate
                    result = evaluate_translate(rule, state)
                elif rule["source"] == "android_loop":
                    from resumebench.evaluation.apps.loop import evaluate_loop
                    result = evaluate_loop(rule, state)
                elif rule["source"] == "android_breezy":
                    from resumebench.evaluation.apps.breezy import evaluate_breezy
                    result = evaluate_breezy(rule, state)
                elif rule["source"] == "android_youtube":
                    from resumebench.evaluation.apps.youtube_evidence import evaluate_youtube
                    result = evaluate_youtube(rule, state)
                elif rule["source"] == "android_amazon_sort":
                    from resumebench.evaluation.apps.amazon_evidence import check_amazon_sort
                    result = check_amazon_sort(rule, state)
                elif rule["source"] == "android_amazon_brand":
                    from resumebench.evaluation.apps.amazon_brand_evidence import check_amazon_brand
                    result = check_amazon_brand(rule, state)
                elif rule["source"] == "android_youtube_search_filter":
                    from resumebench.evaluation.apps.youtube_filter_evidence import check_youtube_filter
                    result = check_youtube_filter(rule, state)
                elif rule["source"] == "android_vlc":
                    from resumebench.evaluation.apps.vlc_evidence import evaluate_vlc
                    result = evaluate_vlc(rule, state)
                elif rule["source"] == "android_wikipedia":
                    from resumebench.evaluation.apps.wikipedia_evidence import evaluate_wikipedia
                    result = evaluate_wikipedia(rule, state)
                elif rule["source"] == "android_tasks":
                    from resumebench.evaluation.apps.tasks_evidence import check_tasks
                    result = check_tasks(rule, state)
                elif rule["source"] == "fossify_gallery":
                    from resumebench.evaluation.apps.gallery_evidence import evaluate_gallery
                    result = evaluate_gallery(rule, state)
                elif rule["source"] == "android_files":
                    from resumebench.evaluation.apps.file_evidence import evaluate_files
                    result = evaluate_files(rule, state)
                elif rule["source"] == "maps_preferences":
                    from resumebench.evaluation.apps.maps_preferences import check_maps_preferences
                    result = check_maps_preferences(rule, state)
                elif rule["source"] == "android_calendar":
                    if rule.get("expectation") in {"events", "event_transition"}:
                        from resumebench.evaluation.apps.calendar_transition_checks import evaluate_calendar_transition
                        result = evaluate_calendar_transition(rule, state)
                    else:
                        result = _evaluate_calendar(rule, state)
                elif rule.get("expectation") == "contact_set":
                    from resumebench.evaluation.apps.contacts_set_checks import evaluate_contacts_set
                    result = evaluate_contacts_set(rule, state)
                else:
                    from resumebench.evaluation.apps.contacts_checks import evaluate_contacts
                    result = evaluate_contacts(rule, state)
                # An alternative initial UI entry may replace only the UI
                # guard, never the persisted-data preparation requirement.
                result["provider_status"] = result["status"]
                if "ui_check" in rule:
                    ui = self.check(rule["ui_check"], state)
                    result["ui_check"] = ui
                    result["status"] = _combine([result, ui])
                return result
            if not isinstance(state, dict) or not isinstance(state.get("xml"), str):
                raise ValueError("missing_or_malformed_xml")
            root = ET.fromstring(state["xml"])
            nodes = list(root.iter("node"))
            if root.tag != "hierarchy" or not nodes:
                raise ValueError("missing_ui_hierarchy")
            activity = state.get("activity")
            if (not isinstance(activity, list) or not activity
                    or any(not isinstance(line, str) for line in activity)):
                raise ValueError("missing_or_malformed_activity")
            components = set()
            for line in activity:
                # Appium supplies a canonical component; legacy ADB supplies
                # a dumpsys ActivityRecord. Accept either explicit format.
                found = (re.fullmatch(r"([\w.$]+/[\w.$]+)", line)
                         or re.search(r"\bu\d+\s+([\w.$]+/[\w.$]+)(?=\s|\})", line))
                if not found:
                    raise ValueError("unrecognized_activity_record")
                components.add(_canonical_component(found.group(1)))
            if len(components) != 1:
                raise ValueError("ambiguous_activity_records")
            packages = {node.get("package") for node in nodes if node.get("package")}
            if not packages:
                raise ValueError("missing_xml_package_evidence")
            if components != {_canonical_component(rule["activity"])} or rule["package"] not in packages:
                if "applicability" in rule:
                    return {"status": "error", "reason": rule["applicability"]["on_mismatch"]}
                return {"status": "false", "reason": "foreground_activity_or_package_mismatch"}
            app_nodes = [node for node in nodes if node.get("package") == rule["package"]]
            if "applicability" in rule:
                details = [_evaluate(app_nodes, cond) for cond in rule["applicability"]["conditions"]]
                if _combine(details) != "true":
                    return {"status": "error", "reason": rule["applicability"]["on_mismatch"], "applicability": details}
            details = [_evaluate(app_nodes, cond) for cond in rule["conditions"]]
            if rule.get("require_no_toasts") is True:
                # Toast windows may omit package or belong to Android/GMS.
                # Only this explicit readiness guard inspects the full public
                # hierarchy; ordinary conditions retain their app-only scope.
                count = sum(node.get("class") == "android.widget.Toast"
                            and node.get("displayed") != "false" for node in nodes)
                details.append({"name": "no_visible_toasts",
                                "status": "true" if count == 0 else "false", "matches": count})
            if "calendar_saved_time" in rule:
                from resumebench.evaluation.apps.calendar_ui_time import saved_time_matches
                times = [node for node in app_nodes
                         if node.get("resource-id") == "com.google.android.calendar:id/time"
                         and node.get("class") == "android.widget.TextView"
                         and node.get("displayed") == "true"]
                matched = len(times) == 1 and saved_time_matches(
                    times[0].get("content-desc", ""), state, rule["calendar_saved_time"])
                details.append({"name": "calendar_saved_time", "status": "true" if matched else "false",
                                "matches": len(times)})
            return {"status": _combine(details), "conditions": details}
        except (ValueError, ET.ParseError) as exc:
            result = {"status": "error", "reason": str(exc)}
            if rule.get("source") in _PRIVATE_SOURCES:
                result.update(source=rule["source"], provider_status="error")
            return result
