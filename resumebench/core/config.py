"""Strict task/check v1 and declarative takeover-flow v2 registries."""

from copy import deepcopy
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import yaml

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.instances import get_instance, source_task_id
from resumebench.devices.geometry import validate_destination_anchor


class ConfigError(ValueError):
    """A suite is invalid before any device or Agent is created."""


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if not isinstance(key, str):
            raise ConfigError("Configuration object keys must be strings")
        if key in result:
            raise ConfigError(f"Duplicate configuration key: {key}")
        result[key] = value
    return result


class _UniqueLoader(yaml.SafeLoader):
    pass


def _yaml_mapping(loader, node):
    # Reject duplicate keys, including aliases/merge overwrites, rather than
    # silently evaluating a different contract from the visible source.
    loader.flatten_mapping(node)
    return _unique_pairs([(loader.construct_object(key, deep=True),
                           loader.construct_object(value, deep=True))
                          for key, value in node.value])


_UniqueLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _yaml_mapping)


def _read(path):
    try:
        raw = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".json":
            return json.loads(raw, object_pairs_hook=_unique_pairs)
        return yaml.load(raw, Loader=_UniqueLoader)
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        raise ConfigError(f"Cannot load {path}: {exc}") from exc


def _object(value, allowed, required, label):
    if not isinstance(value, dict):
        raise ConfigError(f"{label} must be an object")
    unknown, missing = set(value) - allowed, required - set(value)
    if unknown or missing:
        raise ConfigError(f"{label}: unknown={sorted(unknown)!r}, missing={sorted(missing)!r}")


def _string(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{label} must be a nonempty string")


def _int(value, label, minimum=1):
    if type(value) is not int or value < minimum:
        raise ConfigError(f"{label} must be an integer >= {minimum}")


def _number(value, label, minimum=0, maximum=None, exclusive=False):
    if (type(value) not in (float, int) or not math.isfinite(value)
            or (value <= minimum if exclusive else value < minimum)
            or (maximum is not None and value > maximum)):
        raise ConfigError(f"{label} is outside the allowed numeric range")


def _version(value, allowed, required, label, version=1):
    _object(value, allowed | {"version"}, required | {"version"}, label)
    if type(value["version"]) is not int or value["version"] != version:
        raise ConfigError(f"{label}: unsupported version")


def _path(parent, value, label):
    _string(value, label)
    return (parent / value).resolve()


def _reference(name, names, label):
    _string(name, label)
    if name not in names:
        raise ConfigError(f"{label}: unknown reference {name!r}")


def _additional_edit_variant(task_id, source):
    from resumebench.core.instances import get_instance
    if source == "android_chrome":
        record = get_instance(task_id)
        return bool(record and record['source_task_id'] in {2082,2083,2090}
                    and record['parameters'].get('takeover_variant') == 'additional_title')
    allowed = {"android_tasks": (2017, "additional_note"),
               "android_loop": (2102, "additional_note"),
               "android_wikipedia": (2026, "additional_description")}
    expected = allowed.get(source)
    if expected is None or type(task_id) is not int:
        return False
    record = get_instance(task_id)
    return bool(record and expected and record["source_task_id"] == expected[0]
                and record["parameters"].get("takeover_variant") == expected[1])


def _ui_check_reference(name, checker, label):
    _reference(name, checker.names, label)
    if not checker.required_evidence([name]):
        return
    rule = checker.config["checks"][name]
    if rule.get("source") == "fossify_gallery":
        from resumebench.core.instances import get_instance
        identity = rule.get("root", "").rsplit("/", 1)[-1]
        record = get_instance(int(identity)) if identity.isdigit() else None
        ui = rule.get("ui_check")
        if (record and record["app"] == "org.fossify.gallery" and rule["root"] == f"/sdcard/ResumeBench/{record['task_id']}"
                and record["parameters"].get("takeover_variant") in {"rollback_favorite", "additional_favorite"}
                and ui and ui != name and not checker.required_evidence([ui])
                and checker.config["checks"][ui].get("package") == record["app"]):
            return
    if rule.get('source') == 'android_chrome' and rule.get('kind') in {
            'rollback_checkpoint','rollback_handoff','user_title_handoff'}:
        from resumebench.schemas.chrome import task_spec
        spec = task_spec(rule['task_id'])
        ui = rule.get('ui_check')
        if (spec.get('takeover_variant') and ui and ui != name
                and not checker.required_evidence([ui])
                and checker.config['checks'][ui].get('package') == spec.get('app', 'com.android.chrome')):
            return
    if (rule.get("source") == "android_youtube" and source_task_id(rule.get("task_id")) == 2057
            and rule.get("kind") in {"initial", "checkpoint"}):
        ui = rule.get("ui_check")
        if ui and ui != name and not checker.required_evidence([ui]):
            return
    edit_kinds = {"android_tasks": {"note_entry", "note_handoff"},
                  "android_wikipedia": {"initial", "user_edit_handoff"}}
    if (rule.get("kind") in edit_kinds.get(rule.get("source"), set())
            and _additional_edit_variant(rule.get("task_id"), rule.get("source"))):
        ui = rule.get("ui_check")
        if (ui and ui != name and not checker.required_evidence([ui])
                and checker.config["checks"][ui].get("package") == rule.get("package")):
            return
    boundaries = {"android_chrome": {2082, 2083, 2090, 2091}, "android_antennapod": {2084, 2085, 2092, 2093}, "android_readera": {2098, 2099, 2106, 2107}, "android_translate": {2100, 2101, 2108, 2109}, "android_loop": {2102, 2103, 2110, 2111}, "android_breezy": {2104, 2105, 2112, 2113}}
    if (type(rule.get("task_id")) is int
            and source_task_id(rule["task_id"]) in boundaries.get(rule.get("source"), set())
            and (rule.get("kind") in {"initial", "checkpoint", "handoff", "preserved", "goal"}
                 or (rule.get("source") == "android_chrome" and source_task_id(rule["task_id"]) == 2091
                     and rule.get("kind") == "archived_checkpoint"))):
        ui = rule.get("ui_check")
        if ui and ui != name and not checker.required_evidence([ui]):
            return
    raise ConfigError(f"{label}: must reference a UI-only check or a declared App boundary check")


def _environment(env):
    allowed = {"width", "height", "android_api", "app_version", "density", "locale",
               "orientation", "location", "timezone"}
    _object(env, allowed, {"width", "height"}, "environment")
    for key in ("width", "height", "android_api", "density"):
        if key in env:
            _int(env[key], f"environment.{key}")
    for key in ("app_version", "locale"):
        if key in env:
            _string(env[key], f"environment.{key}")
    if "timezone" in env:
        _string(env["timezone"], "environment.timezone")
        try:
            # ZoneInfo rejects absolute/non-normalized paths and unknown keys.
            # Preserve the configured identifier for an exact device comparison.
            ZoneInfo(env["timezone"])
        except (ValueError, ZoneInfoNotFoundError) as exc:
            raise ConfigError("environment.timezone must be a valid IANA timezone name") from exc
    if "orientation" in env and env["orientation"] not in ("portrait", "landscape"):
        raise ConfigError("environment.orientation must be portrait or landscape")
    if "location" in env:
        loc = env["location"]
        _object(loc, {"latitude", "longitude", "tolerance_m"}, {"latitude", "longitude", "tolerance_m"}, "location")
        _number(loc["latitude"], "latitude", -90, 90)
        _number(loc["longitude"], "longitude", -180, 180)
        _number(loc["tolerance_m"], "tolerance_m", exclusive=True)


def _evidence_environment(task, checker, names):
    if any(checker.config["checks"][name].get("source") == "maps_preferences" for name in names):
        from resumebench.evaluation.apps.maps_preferences import CALIBRATED_ENVIRONMENT, PACKAGE
        if (task["app"] != PACKAGE or any(task["environment"].get(key) != value
                                        for key, value in CALIBRATED_ENVIRONMENT.items())):
            raise ConfigError("Maps private preference evidence requires its exact calibrated environment and app")
    online = {"android_amazon_sort": ("com.amazon.mShop.android.shopping", "32.17.0.100", {2055}),
              "android_amazon_brand": ("com.amazon.mShop.android.shopping", "32.17.0.100", {2058}),
              "android_youtube_search_filter": ("com.google.android.youtube", "20.10.41", {2060}),
              "android_youtube": ("com.google.android.youtube", "20.10.41", {2056, 2057})}
    for source, (package, version, task_ids) in online.items():
        selected = [checker.config["checks"][name] for name in names
                    if checker.config["checks"][name].get("source") == source]
        if not selected:
            continue
        expected = {"android_api": 31, "width": 1080, "height": 2400, "density": 420,
                    "locale": "en-US", "orientation": "portrait", "app_version": version}
        if (source_task_id(task["id"]) not in task_ids or task["app"] != package
                or any(task["environment"].get(key) != value for key, value in expected.items())):
            raise ConfigError("Online private evidence requires its exact calibrated task, app and environment")
        if any(("task_id" in rule or get_instance(task["id"]) is not None)
               and rule.get("task_id") != task["id"] for rule in selected):
            raise ConfigError("Online private evidence must bind the exact task instance identity")


def _file_evidence_binding(task, checker, names):
    """Bind persisted file evidence to this task and its initial inventory."""
    rules = checker.config["checks"]
    initial = rules[task["preparation"]["initial_check"]]
    goal = rules[task["rule_key"]]
    file_rules = [rules[name] for name in names if rules[name].get("source") == "android_files"]
    if not file_rules:
        return
    expected_root = f"/sdcard/ResumeBench/{task['id']}"
    if any(rule.get("source") != "android_files" or rule.get("root") != expected_root
           for rule in (initial, goal)):
        raise ConfigError("File checks require initial and goal inventories in the exact task root")
    if initial.get("preserve_paths"):
        raise ConfigError("An initial file inventory cannot require an earlier preservation binding")
    for rule in file_rules:
        if rule["root"] != expected_root or rule["package"] != task["app"]:
            raise ConfigError("File evidence must use the task's exact root and package")
        if set(rule.get("preserve_paths", [])) - set(initial["files"]):
            raise ConfigError("Preserved file paths must be provided by the task's initial inventory")


def _private_app_evidence_binding(task, checker, names, *, resume=False):
    """Keep new App evidence inside its declared task, including resume checks."""
    rules = checker.config["checks"]
    initial = rules[task["preparation"]["initial_check"]]
    goal = rules[task["rule_key"]]
    scopes = {"android_tasks": ("task_id", task["id"]),
              "fossify_gallery": ("root", f"/sdcard/ResumeBench/{task['id']}"),
              "android_vlc": ("task_id", task["id"]),
              "android_wikipedia": ("task_id", task["id"]),
              "android_chrome": ("task_id", task["id"]),
              "android_antennapod": ("task_id", task["id"]),
              "android_readera": ("task_id", task["id"]),
              "android_translate": ("task_id", task["id"]),
              "android_loop": ("task_id", task["id"]),
              "android_breezy": ("task_id", task["id"]),
              "android_youtube": ("task_id", task["id"])}
    for source, (field, expected) in scopes.items():
        selected = [rules[name] for name in names if rules[name].get("source") == source]
        if not selected:
            continue
        if any(rule.get("source") != source for rule in (initial, goal)):
            raise ConfigError(f"{source} requires initial and goal checks using the same private source")
        for rule in [initial, goal, *selected]:
            if rule.get(field) != expected or rule.get("package") != task["app"]:
                raise ConfigError(f"{source} evidence must bind the task's exact {field} and package")
        if source in {"android_chrome", "android_antennapod", "android_readera", "android_translate", "android_loop", "android_breezy"}:
            package, version, ids = {
                "android_chrome": ("com.android.chrome", "91.0.4472.114", {2082, 2083, 2090, 2091}),
                "android_antennapod": ("de.danoeh.antennapod", "3.12.2", {2084, 2085, 2092, 2093}),
                "android_readera": ("org.readera", "26.05.20+2300", {2098, 2099, 2106, 2107}),
                "android_translate": ("com.google.android.apps.translate", "10.36.61.982514042.1-release", {2100, 2101, 2108, 2109}),
                "android_loop": ("org.isoron.uhabits", "2.3.1", {2102, 2103, 2110, 2111}),
                "android_breezy": ("org.breezyweather", "6.2.2", {2104, 2105, 2112, 2113}),
            }[source]
            expected_env = {"android_api": 31, "width": 1080, "height": 2400,
                            "density": 420, "locale": "en-US", "orientation": "portrait",
                            "app_version": version}
            if (task["app"] != package or source_task_id(task["id"]) not in ids
                    or task["environment"] != expected_env):
                raise ConfigError(f"{source} requires its calibrated task, package and environment")
            if initial.get("kind") != "initial" or goal.get("kind") != "goal":
                raise ConfigError(f"{source} requires initial-kind preflight and goal-kind terminal check")
            if resume and any(rule.get("kind") != "goal" and not (
                    ((source == "android_loop" and rule.get("kind") == "goal_after_note")
                     or (source == "android_chrome" and rule.get("kind") == "user_title_resume"))
                    and _additional_edit_variant(task["id"], source)) for rule in selected):
                raise ConfigError(f"{source} recovery checks must use the goal kind")
        elif source in {"android_vlc", "android_wikipedia", "android_youtube"}:
            from resumebench.core.instances import instances_for_source
            package, task_ids = ({"android_vlc": ("org.videolan.vlc", {2024, 2025, 2028, 2029, 2030}),
                                  "android_wikipedia": ("org.wikipedia", {2026, 2027, 2031, 2032, 2033}),
                                  "android_youtube": ("com.google.android.youtube", {2056, 2057})}[source])
            templates = {"android_vlc": (2025, 2028), "android_wikipedia": (2026, 2031, 2032), "android_youtube": (2057,)}[source]
            task_ids |= {row["task_id"] for template in templates for row in instances_for_source(template)}
            if task["app"] != package or task["id"] not in task_ids:
                raise ConfigError(f"{source} requires its declared package and task identity")
            if initial.get("kind") != "initial" or goal.get("kind") != "goal":
                raise ConfigError(f"{source} requires an initial-kind preflight and goal-kind terminal check")
            if resume and any(rule.get("kind") != "goal" for rule in selected):
                raise ConfigError(f"{source} recovery checks must use the goal kind")
        elif source == "android_tasks":
            if initial.get("kind") != "initial" or goal.get("kind") != "goal":
                raise ConfigError("Tasks requires an initial-kind preflight and goal-kind terminal check")
            if resume and any(rule.get("kind") != "goal" and not (
                    rule.get("kind") == "note_resume" and _additional_edit_variant(task["id"], source))
                    for rule in selected):
                raise ConfigError("Tasks recovery checks must use the goal kind")
        elif source == "fossify_gallery":
            if goal.get('favorite_sets') is not None or initial.get('favorite_sets') is not None or initial.get('user_favorite') is not None:
                raise ConfigError('Gallery ordinary initial/goal cannot use a progress boundary')
            if initial.get("preserve_media") or initial.get("preserve_media_from"):
                raise ConfigError("An initial Gallery inventory cannot require an earlier media binding")
            for rule in selected:
                protected = set(rule.get("preserve_media", []))
                if protected - set(initial.get("media", {})) or protected - set(rule.get("media", {})):
                    raise ConfigError("Preserved Gallery media must appear in both the initial and current inventory")
                moved = rule.get("preserve_media_from", {})
                if (set(moved.values()) - set(initial.get("media", {}))
                        or set(moved) & set(initial.get("media", {}))):
                    raise ConfigError("Renamed Gallery media must bind original source paths and new destination paths")


def _tasks(config, checker):
    tasks = config["tasks"]
    if not isinstance(tasks, list) or not tasks:
        raise ConfigError("tasks must be a nonempty list")
    by_id = {}
    required = {"id", "description", "app", "rule_key", "visible_contract", "environment", "preparation"}
    for task in tasks:
        _object(task, required | {"source"}, required, "task")
        _int(task["id"], "task.id")
        if task["id"] in by_id:
            raise ConfigError(f"Duplicate task id: {task['id']}")
        for key in ("description", "app", "visible_contract", "source"):
            if key in task:
                _string(task[key], f"task.{key}")
        if re.fullmatch(r"[A-Za-z][\w]*(?:\.[A-Za-z][\w]*)+", task["app"]) is None:
            raise ConfigError("task.app must be an Android package")
        _reference(task["rule_key"], checker.names, "task.rule_key")
        _environment(task["environment"])
        prep = task["preparation"]
        _object(prep, {"initial_check", "instructions", "initial_wait_seconds"},
                {"initial_check", "instructions"}, "preparation")
        _reference(prep["initial_check"], checker.names, "preparation.initial_check")
        _string(prep["instructions"], "preparation.instructions")
        if "initial_wait_seconds" in prep:
            _number(prep["initial_wait_seconds"], "preparation.initial_wait_seconds", maximum=60)
            if checker.config["checks"][prep["initial_check"]].get("source", "ui") != "ui":
                raise ConfigError("initial_wait_seconds requires a pure UI initial check")
        for check in (task["rule_key"], prep["initial_check"]):
            if checker.config["checks"][check]["package"] != task["app"]:
                raise ConfigError(f"Check {check} belongs to another task package")
        goal = checker.config["checks"][task["rule_key"]]
        initial = checker.config["checks"][prep["initial_check"]]
        _evidence_environment(task, checker, (task["rule_key"], prep["initial_check"]))
        _file_evidence_binding(task, checker, (task["rule_key"], prep["initial_check"]))
        _private_app_evidence_binding(task, checker, (task["rule_key"], prep["initial_check"]))
        if goal.get("source") == "android_calendar" and goal.get("expectation") == "event_transition":
            if (initial.get("source") != "android_calendar" or initial.get("expectation") != "events"
                    or initial.get("calendar") != goal["calendar"]
                    or initial.get("events") != goal["initial_events"]):
                raise ConfigError("Calendar transition goal must bind the task's exact initial events and calendar")
        if (goal.get("source") == "android_contacts" and goal.get("expectation") == "contact_set"
                and goal.get("preserve_initial_identity")):
            if (initial.get("source") != "android_contacts" or initial.get("expectation") != "contact_set"
                    or initial.get("preserve_initial_identity", False)
                    or initial.get("account") != goal.get("account")
                    or initial.get("contacts") != goal["initial_contacts"]):
                raise ConfigError("Contacts set goal must bind the task's exact initial contacts and account")
        by_id[task["id"]] = task
    return by_id


def _selector(selector, label, ancestors=None, depth=0):
    """Validate selectors without importing Appium or touching a device."""
    ancestors = set() if ancestors is None else ancestors
    if id(selector) in ancestors:
        raise ConfigError(f"{label}: recursive selector cycle")
    if depth > 8:
        raise ConfigError(f"{label}: selector nesting exceeds 8 levels")
    _object(selector, {"by", "value", "within"}, {"by", "value"}, label)
    if selector["by"] not in ("id", "accessibility_id", "android_uiautomator", "xpath"):
        raise ConfigError(f"{label}.by: unsupported selector strategy")
    _string(selector["value"], f"{label}.value")
    if "within" in selector:
        _selector(selector["within"], f"{label}.within", ancestors | {id(selector)}, depth + 1)
        if selector["by"] == "xpath" and not selector["value"].startswith("."):
            raise ConfigError(f"{label}: a scoped XPath must be relative (start with '.')")


def _locators(config):
    _version(config, {"locators"}, {"locators"}, "locators config")
    locators = config["locators"]
    if not isinstance(locators, dict) or not locators:
        raise ConfigError("locators must be a nonempty object")
    for name, locator in locators.items():
        _string(name, "locator id")
        _selector(locator, name)
    return locators


def _flow_action(action, locators, label):
    if not isinstance(action, dict) or "op" not in action:
        raise ConfigError(f"{label} must declare op")
    op = action["op"]
    fields = {
        "click": ({"target"}, {"target"}),
        "long_click": ({"target", "duration_ms"}, {"target"}),
        "input": ({"target", "text", "clear"}, {"target", "text"}),
        "replace_text": ({"target", "text"}, {"target", "text"}),
        "swipe": ({"target", "direction", "percent", "duration_ms"}, {"target", "direction", "percent"}),
        "drag": ({"target", "destination", "duration_ms", "hold_ms", "destination_anchor"}, {"target", "destination"}),
        "back": (set(), set()),
        "home": (set(), set()),
        "hide_keyboard": (set(), set()),
        "activate_app": ({"package"}, {"package"}),
    }
    if not isinstance(op, str) or op not in fields:
        raise ConfigError(f"{label}.op: unsupported operation")
    allowed, required = fields[op]
    _object(action, allowed | {"op"}, required | {"op"}, label)
    if "target" in action:
        _reference(action["target"], locators, f"{label}.target")
    if op == "drag":
        _reference(action["destination"], locators, f"{label}.destination")
        if action["target"] == action["destination"]:
            raise ConfigError(f"{label}: drag source and destination must differ")
        if "destination_anchor" in action:
            try:
                validate_destination_anchor(action["destination_anchor"])
            except ValueError as exc:
                raise ConfigError(f"{label}: {exc}") from exc
        for key, default, minimum in (("duration_ms", 600, 1), ("hold_ms", 600, 0)):
            value = action.get(key, default)
            if type(value) is not int or not minimum <= value <= 60000:
                raise ConfigError(f"{label}.{key} must be an integer in {minimum}..60000")
    if op == "long_click" and "duration_ms" in action:
        _int(action["duration_ms"], f"{label}.duration_ms")
        if action["duration_ms"] > 60000:
            raise ConfigError(f"{label}.duration_ms must be <= 60000")
    if op == "input":
        if not isinstance(action["text"], str):
            raise ConfigError(f"{label}.text must be a string")
        if "clear" in action and type(action["clear"]) is not bool:
            raise ConfigError(f"{label}.clear must be boolean")
    if op == "replace_text" and (not isinstance(action.get("text"), str)
                                  or action["text"].endswith("\\n")):
        raise ConfigError(f"{label}.text must be a string without an implicit Enter suffix")
    if op == "swipe":
        if action["direction"] not in ("up", "down", "left", "right"):
            raise ConfigError(f"{label}.direction must be up, down, left or right")
        _number(action["percent"], f"{label}.percent", maximum=1, exclusive=True)
        if "duration_ms" in action:
            _int(action["duration_ms"], f"{label}.duration_ms")
            if action["duration_ms"] > 60000:
                raise ConfigError(f"{label}.duration_ms must be <= 60000")
    if op == "activate_app":
        _string(action["package"], f"{label}.package")
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+", action["package"]) is None:
            raise ConfigError(f"{label}.package must be an Android package")


def _flows(config, checker, locators):
    _version(config, {"locators_file", "flows"}, {"locators_file", "flows"}, "flows config", version=2)
    flows = config["flows"]
    if not isinstance(flows, dict) or not flows:
        raise ConfigError("flows must be a nonempty object")
    resolved = {}
    for name, flow in flows.items():
        _string(name, "flow id")
        required = {"timeout_seconds", "before_check", "after_check", "initial_state", "states", "max_transitions"}
        _object(flow, required | {"change_check", "preserve_fields"}, required, name)
        _number(flow["timeout_seconds"], f"{name}.timeout_seconds", exclusive=True)
        _int(flow["max_transitions"], f"{name}.max_transitions")
        for key in ("before_check", "after_check"):
            _ui_check_reference(flow[key], checker, f"{name}.{key}")
        states = flow["states"]
        if not isinstance(states, dict) or not states:
            raise ConfigError(f"{name}.states must be a nonempty object")
        _reference(flow["initial_state"], states, f"{name}.initial_state")
        terminal_states = set()
        for state_name, state in states.items():
            _string(state_name, f"{name} state id")
            label = f"{name}.states.{state_name}"
            _object(state, {"check", "action", "next", "terminal", "timeout_seconds", "settle_seconds"}, {"check"}, label)
            _ui_check_reference(state["check"], checker, f"{label}.check")
            if "timeout_seconds" in state:
                _number(state["timeout_seconds"], f"{label}.timeout_seconds",
                        maximum=flow["timeout_seconds"], exclusive=True)
            if "settle_seconds" in state:
                _number(state["settle_seconds"], f"{label}.settle_seconds",
                        maximum=min(10, state.get("timeout_seconds", 15), flow["timeout_seconds"]))
                if state.get("terminal"):
                    raise ConfigError(f"{label}: terminal states cannot have settle_seconds")
            if "terminal" in state and type(state["terminal"]) is not bool:
                raise ConfigError(f"{label}.terminal must be boolean")
            if state.get("terminal", False):
                terminal_states.add(state_name)
                if "action" in state or "next" in state:
                    raise ConfigError(f"{label}: terminal states cannot have actions or next states")
                if state["check"] != flow["after_check"]:
                    raise ConfigError(f"{label}: terminal check must equal flow.after_check")
            else:
                if "action" not in state or "next" not in state:
                    raise ConfigError(f"{label}: nonterminal states require action and next")
                _flow_action(state["action"], locators, f"{label}.action")
                successors = state["next"] if isinstance(state["next"], list) else [state["next"]]
                if not successors:
                    raise ConfigError(f"{label}.next must contain a successor")
                for successor in successors:
                    _reference(successor, states, f"{label}.next")
                if len(set(successors)) != len(successors):
                    raise ConfigError(f"{label}.next contains duplicate successors")
        if states[flow["initial_state"]]["check"] != flow["before_check"]:
            raise ConfigError(f"{name}: initial_state check must equal before_check")
        if not terminal_states:
            raise ConfigError(f"{name}: a terminal state is required")
        reachable, pending = set(), [flow["initial_state"]]
        while pending:
            current = pending.pop()
            if current in reachable:
                continue
            reachable.add(current)
            if current not in terminal_states:
                following = states[current]["next"]
                pending.extend(following if isinstance(following, list) else [following])
        if reachable != set(states):
            raise ConfigError(f"{name}: unreachable states {sorted(set(states) - reachable)}")
        # All branches must terminate without revisiting a state. A cycle with
        # an optional exit is still rejected: no hidden action retry loops.
        distances = {state: 0 for state in terminal_states}
        required_states = {state: {state} for state in terminal_states}
        while len(distances) < len(states):
            previous = len(distances)
            for state_name, state in states.items():
                if state_name in distances:
                    continue
                following = state["next"]
                successors = following if isinstance(following, list) else [following]
                if all(successor in distances for successor in successors):
                    distances[state_name] = 1 + max(distances[successor] for successor in successors)
                    required_states[state_name] = {state_name} | set.intersection(
                        *(required_states[successor] for successor in successors))
            if len(distances) == previous:
                raise ConfigError(f"{name}: states without an acyclic path to a terminal state")
        if flow["max_transitions"] < distances[flow["initial_state"]]:
            raise ConfigError(f"{name}: max_transitions cannot reach the terminal state")
        branching = any(isinstance(state.get("next"), list) for state in states.values())
        if branching and "preserve_fields" in flow:
            raise ConfigError(f"{name}: branching flows cannot use preserve_fields")
        if "change_check" in flow:
            change = flow["change_check"]
            keys = {"type", "before_state", "after_state", "container_resource_id", "min_up_fraction"}
            _object(change, keys, keys, f"{name}.change_check")
            if change["type"] != "thumbnail_scroll":
                raise ConfigError(f"{name}: unsupported change_check type")
            for key in ("before_state", "after_state"):
                _reference(change[key], states, f"{name}.change_check.{key}")
            if change["before_state"] == change["after_state"]:
                raise ConfigError(f"{name}: change_check states must differ")
            # Both observations must exist whichever declared branch matches.
            # Keep the adjacent swipe contract below: branches may lead into
            # or follow this evidence pair, but cannot split it or bypass it.
            evidence_states = {change["before_state"], change["after_state"]}
            if branching and not evidence_states <= required_states[flow["initial_state"]]:
                raise ConfigError(f"{name}: branching flows require change_check states on every terminal path")
            if states[change["before_state"]].get("next") != change["after_state"]:
                raise ConfigError(f"{name}: change_check requires adjacent ordered states")
            if states[change["before_state"]].get("action", {}).get("op") != "swipe":
                raise ConfigError(f"{name}: change_check before_state must execute a swipe")
            _string(change["container_resource_id"], f"{name}.change_check.container_resource_id")
            _number(change["min_up_fraction"], f"{name}.change_check.min_up_fraction", maximum=1, exclusive=True)
        if "preserve_fields" in flow:
            from resumebench.evaluation.ui_bindings import validate_preserve_fields
            try:
                validate_preserve_fields(flow["preserve_fields"], states, flow["initial_state"])
            except ValueError as exc:
                raise ConfigError(f"{name}.preserve_fields: {exc}") from exc
        resolved[name] = {**flow, "locators": deepcopy(locators)}
    return resolved


def _scenarios(config, tasks, checker, flows):
    entries = config["entries"]
    if not isinstance(entries, dict) or not entries:
        raise ConfigError("entries must be a nonempty object")
    for name, entry in entries.items():
        _string(name, "entry id")
        _object(entry, {"task_id", "check"}, {"task_id", "check"}, name)
        _int(entry["task_id"], f"{name}.task_id")
        if entry["task_id"] not in tasks:
            raise ConfigError(f"{name}: unknown task_id")
        _ui_check_reference(entry["check"], checker, f"{name}.check")
        if checker.config["checks"][entry["check"]]["package"] != tasks[entry["task_id"]]["app"]:
            raise ConfigError(f"{name}: entry check belongs to another package")
    scenarios = config["scenarios"]
    if not isinstance(scenarios, list) or not scenarios:
        raise ConfigError("scenarios must be a nonempty list")
    resolved = {}
    required = {"id", "entry_id", "flow_id", "prefix_max_decisions", "resume_max_decisions", "resume_checks"}
    for scenario in scenarios:
        _object(scenario, required | {"tags", "user_intent", "goal_policy", "user_effects", "replay_initial_check"}, required, "scenario")
        name = scenario["id"]
        _string(name, "scenario.id")
        if name in resolved:
            raise ConfigError(f"Duplicate scenario id: {name}")
        _reference(scenario["entry_id"], entries, f"{name}.entry_id")
        _reference(scenario["flow_id"], flows, f"{name}.flow_id")
        for key in ("prefix_max_decisions", "resume_max_decisions"):
            _int(scenario[key], f"{name}.{key}")
        for key in ("user_intent", "goal_policy"):
            if key in scenario:
                _string(scenario[key], f"{name}.{key}")
        if "tags" in scenario:
            tags = scenario["tags"]
            if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag.strip() for tag in tags):
                raise ConfigError(f"{name}.tags must be strings")
            if len(set(tags)) != len(tags):
                raise ConfigError(f"{name}: duplicate tags")
        checks = scenario["resume_checks"]
        if not isinstance(checks, list) or not checks:
            raise ConfigError(f"{name}.resume_checks must be nonempty")
        for check in checks:
            _reference(check, checker.names, f"{name}.resume_checks")
        if len(set(checks)) != len(checks):
            raise ConfigError(f"{name}: duplicate resume checks")
        entry = entries[scenario["entry_id"]]
        _evidence_environment(tasks[entry["task_id"]], checker, checks)
        _file_evidence_binding(tasks[entry["task_id"]], checker, checks)
        _private_app_evidence_binding(tasks[entry["task_id"]], checker, checks, resume=True)
        if "replay_initial_check" in scenario:
            from resumebench.core.replay_checkpoint import validate_replay_checkpoint
            try:
                validate_replay_checkpoint(
                    {**scenario, "task_id": entry["task_id"], "entry_check": entry["check"]},
                    tasks[entry["task_id"]], checker)
            except ValueError as exc:
                raise ConfigError(f"{name}.replay_initial_check: {exc}") from exc
        flow = flows[scenario["flow_id"]]
        flow_checks = [flow["before_check"], flow["after_check"],
                       *(state["check"] for state in flow["states"].values())]
        if any(checker.config["checks"][check].get("source") in {"fossify_gallery", "android_tasks", "android_wikipedia", "android_chrome", "android_antennapod", "android_readera", "android_translate", "android_loop", "android_breezy"}
               for check in [entry["check"], *flow_checks]):
            _private_app_evidence_binding(tasks[entry["task_id"]], checker,
                                          [entry["check"], *flow_checks])
        for check_name in flow_checks:
            rule = checker.config["checks"][check_name]
            if (rule.get("source") == "android_youtube"
                    and (source_task_id(entry["task_id"]) != 2057 or rule["task_id"] != entry["task_id"])):
                raise ConfigError("Private YouTube flow guards require the exact declared speed-template task")
        if flow["before_check"] != entry["check"]:
            raise ConfigError(f"{name}: flow.before_check must equal the entry check")
        if "user_effects" in scenario:
            from resumebench.core.user_effects import validate_user_effects
            try:
                validate_user_effects(scenario, tasks[entry["task_id"]], flow, checker)
            except ValueError as exc:
                raise ConfigError(f"{name}.user_effects: {exc}") from exc
        # Entry identity belongs to the task, but a user can switch apps during
        # a takeover. Each intermediate/handoff/resume check declares its own
        # package and Activity instead of inheriting the task's foreground app.
        resolved[name] = {**scenario, "task_id": entry["task_id"], "entry_check": entry["check"]}
    return resolved


def load_suite(tasks_path, *, mode, scenario_id=None, takeover_path=None, include_all_scenarios=False):
    """Load and validate only the files needed for the requested mode.

    Relative references are resolved from their declaring file. No takeover
    file is read (or needed) for no_takeover; takeover defaults to the sibling
    scenarios.yaml unless takeover_path is supplied explicitly.
    """
    if mode not in ("no_takeover", "takeover"):
        raise ConfigError("mode must be no_takeover or takeover")
    if type(include_all_scenarios) is not bool or (include_all_scenarios and mode != "takeover"):
        raise ConfigError("include_all_scenarios requires takeover mode and a boolean flag")
    if mode == "no_takeover" and (scenario_id is not None or takeover_path is not None):
        raise ConfigError("no_takeover does not accept scenario_id or takeover_path")
    if mode == "takeover":
        _string(scenario_id, "scenario_id")
    tasks_path = Path(tasks_path).expanduser().resolve()
    config = _read(tasks_path)
    _version(config, {"checks_file", "tasks"}, {"checks_file", "tasks"}, "tasks config")
    checks_path = _path(tasks_path.parent, config["checks_file"], "checks_file")
    try:
        checker = Checker(_read(checks_path))
    except CheckConfigError as exc:
        raise ConfigError(f"{checks_path}: {exc}") from exc
    tasks = _tasks(config, checker)
    result = {"tasks": deepcopy(list(tasks.values())), "checks": checker,
              "scenario": None, "flow": None,
              "config_paths": [str(tasks_path), str(checks_path)]}
    from resumebench.core.instances import (
        INSTANCE_PATH, SUITE_BINDINGS_FILE, load_instances, validate_suite_bindings,
    )
    # The original catalog is self-contained. Parameter-instance identities
    # begin above 2033; do not add a sidecar read to legacy-only registries.
    instances = load_instances() if any(task_id > 2033 for task_id in tasks) else {}
    selected_instances = set(tasks) & instances.keys()
    if selected_instances:
        # Preparers and private evaluators use the canonical instance registry.
        # A staged suite must carry an equal sidecar and a rendering receipt,
        # preventing stale UI/goal rules from silently mixing with new fixtures.
        local_instances_path = tasks_path.parent / "instances.json"
        bindings_path = tasks_path.parent / SUITE_BINDINGS_FILE
        try:
            local_instances = load_instances(local_instances_path)
            for task_id in selected_instances:
                if (tasks[task_id]["app"] != instances[task_id]["app"]
                        or local_instances.get(task_id) != instances[task_id]):
                    raise ConfigError(f"Instance {task_id} differs from the canonical parameter registry")
            bindings = _read(bindings_path)
            validate_suite_bindings({"tasks": config, "checks": checker.config},
                                    bindings, local_instances, selected_instances)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise ConfigError(f"Parameter-instance contract is invalid: {exc}") from exc
        result["config_paths"].extend(dict.fromkeys(str(path) for path in (
            INSTANCE_PATH, local_instances_path, bindings_path)))
    if mode == "no_takeover":
        return result
    scenarios_path = (Path(takeover_path).expanduser().resolve() if takeover_path is not None
                      else tasks_path.parent / "scenarios.yaml")
    scenario_config = _read(scenarios_path)
    _version(scenario_config, {"flows_file", "entries", "scenarios"},
             {"flows_file", "entries", "scenarios"}, "scenarios config", version=2)
    flows_path = _path(scenarios_path.parent, scenario_config["flows_file"], "flows_file")
    flow_config = _read(flows_path)
    _version(flow_config, {"locators_file", "flows"}, {"locators_file", "flows"}, "flows config", version=2)
    locators_path = _path(flows_path.parent, flow_config["locators_file"], "locators_file")
    locators_config = _read(locators_path)
    locators = _locators(locators_config)
    flows = _flows(flow_config, checker, locators)
    scenarios = _scenarios(scenario_config, tasks, checker, flows)
    if selected_instances:
        try:
            validate_suite_bindings({"scenarios": scenario_config, "flows": flow_config,
                                     "locators": locators_config}, bindings, local_instances, selected_instances)
        except ValueError as exc:
            raise ConfigError(f"Parameter-instance takeover contract is invalid: {exc}") from exc
    _reference(scenario_id, scenarios, "scenario_id")
    result["scenario"] = deepcopy(scenarios[scenario_id])
    result["flow"] = deepcopy(flows[result["scenario"]["flow_id"]])
    result["config_paths"].extend([str(scenarios_path), str(flows_path), str(locators_path)])
    if include_all_scenarios:
        # Batch planning validates one immutable registry once. Callers select
        # private scenario copies; single-run/Agent contracts remain unchanged.
        result["all_scenarios"] = deepcopy(scenarios)
        result["all_flows"] = deepcopy(flows)
    return result
