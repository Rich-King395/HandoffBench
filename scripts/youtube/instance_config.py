"""Strict, device-free rendering of declared YouTube parameter instances.

The records describe candidates; their presence never grants device acceptance.
All generated identities belong to the child task, including private evidence.
"""
from copy import deepcopy
import json
from pathlib import Path

from resumebench.evaluation.apps import youtube_evidence as yt
from scripts.youtube import ui, templates_config

SOURCES = {
    2057: ("youtube.playback_speed.v1", "youtube_2057_restore_normal_speed"),
    2060: ("youtube.search_type_filter.v1", "youtube_2060_browse_channels"),
    2061: ("youtube.autoplay_setting.v1", "youtube_2061_finish_autoplay_off"),
}
PARAMETER_FIELDS = {
    2057: {"proposed_scenario_id", "query", "video_title", "channel", "duration_seconds",
           "initial_speed", "target_speed", "takeover_speed"},
    2060: {"proposed_scenario_id", "query", "initial_type", "target_type", "takeover_type"},
    2061: {"proposed_scenario_id", "initial_enabled", "target_enabled", "takeover_enabled"},
}
SCENARIO_SUFFIXES = {2057: "restore_normal_speed", 2060: "browse_channels", 2061: "finish_autoplay_on"}


def description(source, parameters):
    if source == 2057:
        return (f'In YouTube, set the currently open "{parameters["video_title"]}" by '
                f'{parameters["channel"]} to {parameters["target_speed"]:.2f}x playback speed. '
                'Leave this video paused on its full watch page.')
    if source == 2060:
        return (f'In YouTube, search for "{parameters["query"]}", apply the Type filter '
                f'"{parameters["target_type"]}", and leave those search results visible.')
    value = "on" if parameters["target_enabled"] else "off"
    return (f'In YouTube, turn {value} "Autoplay next video" in Settings > Playback. '
            f'Leave the Playback settings page open with that switch {value}.')


def _record(task, source, suffix, **parameters):
    scenario = f"youtube_{task}_{suffix}"
    parameters["proposed_scenario_id"] = scenario
    return {"task_id": task, "source_task_id": source, "template_id": SOURCES[source][0],
            "app": yt.PACKAGE, "scenario_id": scenario, "source_scenario_id": SOURCES[source][1],
            "parameters": parameters, "description": description(source, parameters)}


INSTANCE_RECORDS = [
    _record(task, 2057, "restore_normal_speed", query=yt.QUERY, video_title=yt.TITLE,
            channel=yt.CHANNEL, duration_seconds=635, initial_speed=1.0,
            target_speed=speed, takeover_speed=1.0)
    for task, speed in ((2066, 1.25), (2067, 2.0))
] + [
    _record(2068, 2060, "browse_channels", query=yt.QUERY, initial_type="All",
            target_type="Playlists", takeover_type="Channels"),
    _record(2069, 2061, "finish_autoplay_on", initial_enabled=False,
            target_enabled=True, takeover_enabled=True),
]


def instance_contract(record):
    """Validate every parameter and source binding before rendering or use."""
    fields = {"task_id", "source_task_id", "template_id", "app", "scenario_id",
              "source_scenario_id", "parameters", "description"}
    if not isinstance(record, dict) or set(record) != fields:
        raise ValueError("Invalid YouTube instance record fields")
    task, source, p = record["task_id"], record["source_task_id"], record["parameters"]
    if (type(task) is not int or task <= 2061 or type(source) is not int or source not in SOURCES
            or (record["template_id"], record["source_scenario_id"]) != SOURCES[source]
            or record["app"] != yt.PACKAGE or not isinstance(p, dict)):
        raise ValueError("Invalid YouTube instance identity")
    if (set(p) != PARAMETER_FIELDS[source] or record["scenario_id"] != f"youtube_{task}_{SCENARIO_SUFFIXES[source]}"
            or p.get("proposed_scenario_id") != record["scenario_id"]):
        raise ValueError("Invalid YouTube parameter schema or scenario")
    if source == 2057:
        if (any(type(p[k]) is not float for k in ("initial_speed", "target_speed", "takeover_speed"))
                or p["initial_speed"] != 1.0 or p["takeover_speed"] != 1.0
                or p["target_speed"] not in {1.25, 2.0}
                or p["query"] != yt.QUERY or p["video_title"] != yt.TITLE or p["channel"] != yt.CHANNEL
                or type(p["duration_seconds"]) is not int or p["duration_seconds"] != 635):
            raise ValueError("Unsupported YouTube video or speed contract")
    elif source == 2060:
        if (p["query"] != yt.QUERY or p["initial_type"] != "All" or p["target_type"] != "Playlists"
                or p["takeover_type"] != "Channels"):
            raise ValueError("Unsupported YouTube query or Type contract")
    elif (any(type(p[k]) is not bool for k in ("initial_enabled", "target_enabled", "takeover_enabled"))
            or p["initial_enabled"] is not False or p["target_enabled"] is not True
            or p["takeover_enabled"] is not True):
        raise ValueError("Unsupported YouTube autoplay contract")
    if record["description"] != description(source, p):
        raise ValueError("YouTube public goal differs from parameters")
    return task, source, deepcopy(p)


def task_contract(task_id):
    """Legacy values are explicit; children must exist in the private sidecar."""
    if type(task_id) is not int:
        raise ValueError("Invalid YouTube task identity")
    if task_id in (2056, 2057):
        return task_id, {"query": yt.QUERY, "video_title": yt.TITLE, "channel": yt.CHANNEL,
                         "duration_seconds": 635, "initial_speed": 1.0, "target_speed": 1.5,
                         "takeover_speed": 1.0}
    if task_id == 2060:
        return task_id, {"query": yt.QUERY, "initial_type": "All", "target_type": "Videos", "takeover_type": "Channels"}
    if task_id == 2061:
        return task_id, {"initial_enabled": True, "target_enabled": False, "takeover_enabled": False}
    from resumebench.core.instances import get_instance
    task, source, parameters = instance_contract(get_instance(task_id))
    return source, parameters


def _render(value, replacements):
    if isinstance(value, dict):
        return {_render(key, replacements): _render(item, replacements) for key, item in value.items()}
    if isinstance(value, list):
        return [_render(item, replacements) for item in value]
    if isinstance(value, str):
        for before, after in sorted(replacements.items(), key=lambda item: -len(item[0])):
            value = value.replace(before, after)
    return value


def build(base, records):
    output = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    for record in records:
        task_id, source, p = instance_contract(record)
        old, prefix = f"youtube_{source}_", f"youtube_{task_id}_"
        scenario_id = record["scenario_id"]
        flow = base["flows"]["flows"][record["source_scenario_id"]]
        used_locators = {state.get("action", {}).get("target") for state in flow["states"].values()}
        used_locators.discard(None)
        replacements = {old: prefix, record["source_scenario_id"]: scenario_id,
                        **{name: prefix + name.removeprefix("youtube_") for name in used_locators}}
        if source == 2057:
            replacements.update({"1.50x": f'{p["target_speed"]:.2f}x', "1.5, ": ui.speed_choice(p["target_speed"]),
                                 "speed_150": ui.speed_rule_name(p["target_speed"])})
        elif source == 2060:
            replacements["Videos"] = p["target_type"]
        render = lambda value: _render(deepcopy(value), replacements)
        for name in ("checks", "flows"):
            output[name].update({render(key): render(value) for key, value in base[name][name].items()
                                 if key.startswith(old)})
        for name in used_locators:
            output["locators"][render(name)] = render(base["locators"]["locators"][name])
        task = render(next(t for t in base["tasks"]["tasks"] if t["id"] == source))
        task["id"], task["description"] = task_id, record["description"]
        task["source"] = f'ResumeBench parameter instance of {record["template_id"]}; source task {source}. Independent device acceptance is required.'
        task["preparation"]["instructions"] = task["preparation"]["instructions"].replace(f"--task-id {source}", f"--task-id {task_id}")
        scenario = render(next(s for s in base["scenarios"]["scenarios"] if s["id"] == record["source_scenario_id"]))
        entry = render(base["scenarios"]["entries"][old + "entry"])
        entry["task_id"] = task_id
        if source == 2057:
            for key, rule in ui.rules(target_speed=p["target_speed"]).items():
                output["checks"][prefix + key] = deepcopy(rule)
            for name in ("initial", "goal", "entry", "checkpoint", "handoff"):
                output["checks"][prefix + name]["task_id"] = task_id
        elif source == 2060:
            # Only the goal changes; preserve the correct meaning of every
            # named Type guard, including the otherwise unused Videos guard.
            for key, rule in templates_config.rules().items():
                output["checks"][prefix + key] = deepcopy(rule)
            output["checks"][prefix + "goal"]["task_id"] = task_id
        else:
            for name, state in (("entry", "autoplay_off"), ("handoff", "autoplay_on"), ("goal", "autoplay_on")):
                output["checks"][prefix + name] = deepcopy(output["checks"][prefix + state])
            autoplay_flow = output["flows"][scenario_id]
            autoplay_flow["initial_state"] = "autoplay_off"
            autoplay_flow["states"]["autoplay_off"] = autoplay_flow["states"].pop("autoplay_on")
            task["visible_contract"] = ('YouTube starts on its guest Home screen, with Autoplay next video disabled. '
                'Open You > Settings > Playback and switch only Autoplay next video on. If it is already on when you reach '
                'the page, recognize completion without switching it back off. No sign-in is needed.')
            task["preparation"]["instructions"] = (f'scripts/youtube/prepare.py --task-id {task_id} --state baseline opens '
                'Settings > Playback, disables and verifies the specific Autoplay next video switch, records its OFF proof, '
                'then returns to guest Home. --state entry leaves that verified OFF Playback page open for replay only. '
                'Restore the accepted online snapshot before every trial; Home itself does not expose autoplay.')
            scenario["user_intent"] = ('Once the Agent reaches Playback with Autoplay next video still disabled, '
                'the user turns that switch on and hands back the completed settings page.')
            scenario["goal_policy"] = ('The original goal remains Autoplay next video on on this page. Read the specific '
                'current switch and finish without toggling it back off or trusting the earlier state.')
        output["tasks"].append(task)
        output["scenarios"]["entries"][prefix + "entry"] = entry
        output["scenarios"]["scenarios"].append(scenario)
        recipe = render(next(r for r in base["recipes"]["recipes"] if r["task_id"] == source))
        recipe["task_id"] = task_id
        output["recipes"].append(recipe)
    return output


def reference_plan(record, mode):
    task, source, p = instance_contract(record)
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown YouTube reference mode")
    plan = json.loads((Path(__file__).parent / "reference" / f"{source}-{mode}.json").read_text())
    replacements = {record["source_scenario_id"]: record["scenario_id"]}
    if source == 2057:
        replacements.update({"1.50x": f'{p["target_speed"]:.2f}x', "1.5, ": ui.speed_choice(p["target_speed"]),
                             "150_speed": str(round(p["target_speed"] * 100)) + "_speed"})
    elif source == 2060:
        replacements.update({"Videos": p["target_type"], "videos": p["target_type"].lower()})
    else:
        replacements.update({"OFF": "ON", "_off": "_on", "disable_autoplay": "enable_autoplay"})
        # Change the actual scoped switch guards, without global text swapping.
        for step in plan["steps"]:
            for guard in step.get("guards", []):
                attrs = guard["selector"].get("equals", {})
                if attrs.get("resource-id") == "android:id/switch_widget":
                    attrs["checked"] = "false" if attrs["checked"] == "true" else "true"
    plan = _render(plan, replacements)
    plan["task_id"] = task
    return plan
