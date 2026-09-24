"""Calibrated YouTube search-filter and autoplay task fragments (2060/2061)."""
from copy import deepcopy
import argparse
import json
from pathlib import Path
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.youtube import ui
from resumebench.evaluation.apps import youtube_evidence as yt
from resumebench.evaluation.apps import youtube_filter_evidence as filt

TASK_IDS = frozenset({2060, 2061})
FILTER_SCENARIO = "youtube_2060_browse_channels"
AUTOPLAY_SCENARIO = "youtube_2061_finish_autoplay_off"
SETTINGS_ACTIVITY = yt.PACKAGE + "/com.google.android.apps.youtube.app.settings.SettingsActivity"
TITLE_SELECTOR = lambda text: ui.selector(xpath="//*[@package='" + yt.PACKAGE + "' and @resource-id='android:id/title' and @text='" + text + "']")


def rules():
    c = ui.condition
    data = {"home": deepcopy(ui.rules()["home"]), "editor": deepcopy(ui.rules()["editor"])}
    data["results"] = ui.rule(c("query", "search_query", text=yt.QUERY), c("more_options", **{"content-desc": "More options"}),
                              c("not_filter_dialog", "apply", count=0), c("not_playing_video", "watch_player", count=0))
    data["more"] = ui.rule(c("search_filters", "title", text="Search filters"), c("no_apply", "apply", count=0))
    for value in filt.TYPES:
        data["filter_" + value.lower()] = ui.rule(c("apply", "apply", text="Apply"), c("cancel", "cancel", text="Cancel"),
            {"name": "type_value", "equals": {"resource-id": yt.PREFIX + "spinner_0"}, "exactly": 1,
             "descendants": [c("selected_type_value", "spinner_dropdown_item", text=value, clickable="false")]})
        data["type_choices_" + value.lower()] = ui.rule(c("selected_type", "spinner_dropdown_item", text=value,
            checkable="true", checked="true", clickable="true"), c("all_type_options", "spinner_dropdown_item", count=6, clickable="true"))
    data["you"] = ui.rule(c("settings", **{"content-desc": "Settings"}), c("you_selected", **{"content-desc": "You", "selected": "true"}))
    data["settings"] = {"activity": SETTINGS_ACTIVITY, "package": yt.PACKAGE, "conditions": [
        c("playback_link", **{"resource-id": "android:id/title", "text": "Playback"}),
        c("accessibility_link", **{"resource-id": "android:id/title", "text": "Accessibility"})]}
    for on in (True, False):
        data["autoplay_" + ("on" if on else "off")] = {"activity": SETTINGS_ACTIVITY, "package": yt.PACKAGE,
            "conditions": [c("playback_page", text="Playback"),
                {"name": "autoplay_preference_row", "equals": {"class": "android.widget.LinearLayout", "clickable": "true"}, "exactly": 1,
                 "descendants": [c("autoplay_title", **{"resource-id": "android:id/title", "text": "Autoplay next video"}),
                    c("autoplay_switch", **{"resource-id": "android:id/switch_widget", "checked": str(on).lower(), "checkable": "true"})]}]}
    return data


def fragment():
    checks = {f"youtube_{task}_{name}": deepcopy(rule) for task in TASK_IDS for name, rule in rules().items()}
    for name, value in (("goal", "Videos"),):
        checks["youtube_2060_" + name] = {"source": filt.SOURCE, "package": yt.PACKAGE, "query": yt.QUERY,
            "expected_type": value, "ui_check": "youtube_2060_results"}
    for name, guard in (("initial", "home"), ("entry", "results"), ("handoff", "results")):
        checks["youtube_2060_" + name] = deepcopy(checks["youtube_2060_" + guard])
    for name, guard in (("initial", "home"), ("entry", "autoplay_on"), ("handoff", "autoplay_off"), ("goal", "autoplay_off")):
        checks["youtube_2061_" + name] = deepcopy(checks["youtube_2061_" + guard])
    common = {"app": yt.PACKAGE, "environment": deepcopy(ui.ENVIRONMENT)}
    tasks = [{**common, "id": 2060, "rule_key": "youtube_2060_goal",
        "description": 'In YouTube, search for "Big Buck Bunny Blender", apply the Type filter "Videos", and leave those search results visible.',
        "visible_contract": 'Start from the guest Home screen. Search the exact phrase, change only the search Type to Videos using Search filters, and apply it. Leave the same query results visible with all menus closed. Do not open a video, sign in, or change other filters. Inspect the current Type rather than assuming the search remains unfiltered.',
        "preparation": {"initial_check": "youtube_2060_initial", "instructions": 'scripts/youtube/prepare.py --task-id 2060 --state baseline opens the calibrated query, explicitly resets Type to All, applies it, privately verifies the checked choice, then returns to guest Home. --state entry is replay-only, leaving the same query results open with Type=All. Each trial must first restore an accepted online snapshot.'},
        "source": "ResumeBench youtube.search_type_filter.v1; semantic Type dropdown calibrated on YouTube 20.10.41; no model calls during engineering acceptance."},
        {**common, "id": 2061, "rule_key": "youtube_2061_goal",
        "description": 'In YouTube, turn off "Autoplay next video" in Settings > Playback. Leave the Playback settings page open with that switch off.',
        "visible_contract": 'YouTube starts on its guest Home screen, with Autoplay next video enabled. Open You > Settings > Playback and switch only Autoplay next video off. If it is already off when you reach the page, recognize completion without switching it back on. No sign-in is needed.',
        "preparation": {"initial_check": "youtube_2061_initial", "instructions": 'scripts/youtube/prepare.py --task-id 2061 --state baseline opens public Settings > Playback, enables and verifies the specific Autoplay next video switch, then returns to guest Home. --state entry is replay-only, leaving the verified ON Playback settings page open. Preparation retains the ON capture separately because Home itself does not expose autoplay. Restore the accepted online snapshot before every trial.'},
        "source": "ResumeBench youtube.autoplay_setting.v1; guest Playback setting row calibrated on YouTube 20.10.41."}]
    locators = {"youtube_search_more": ui.selector(description="More options"),
                "youtube_search_filters": deepcopy(filt.OPEN_FILTERS["target"]),
                "youtube_search_type_spinner": ui.selector("spinner_0"),
                "youtube_search_type_channels": ui.selector(xpath="//*[@package='" + yt.PACKAGE + "' and @resource-id='" + yt.PREFIX + "spinner_dropdown_item' and @text='Channels' and @clickable='true']"),
                "youtube_search_apply_filters": ui.selector("apply"),
                "youtube_autoplay_preference": TITLE_SELECTOR("Autoplay next video")}
    flows = {FILTER_SCENARIO: {"timeout_seconds": 120, "before_check": "youtube_2060_entry", "after_check": "youtube_2060_handoff",
        "initial_state": "query_results", "max_transitions": 5, "states": {
            "query_results": {"check": "youtube_2060_entry", "action": {"op": "click", "target": "youtube_search_more"}, "next": "more_options"},
            "more_options": {"check": "youtube_2060_more", "action": {"op": "click", "target": "youtube_search_filters"}, "next": "all_draft"},
            "all_draft": {"check": "youtube_2060_filter_all", "action": {"op": "click", "target": "youtube_search_type_spinner"}, "next": "type_options"},
            "type_options": {"check": "youtube_2060_type_choices_all", "action": {"op": "click", "target": "youtube_search_type_channels"}, "next": "channels_draft"},
            "channels_draft": {"check": "youtube_2060_filter_channels", "action": {"op": "click", "target": "youtube_search_apply_filters"}, "next": "handoff"},
            "handoff": {"check": "youtube_2060_handoff", "terminal": True}}},
        AUTOPLAY_SCENARIO: {"timeout_seconds": 45, "before_check": "youtube_2061_entry", "after_check": "youtube_2061_handoff",
            "initial_state": "autoplay_on", "max_transitions": 1, "states": {
                "autoplay_on": {"check": "youtube_2061_entry", "action": {"op": "click", "target": "youtube_autoplay_preference"}, "next": "handoff"},
                "handoff": {"check": "youtube_2061_handoff", "terminal": True}}}}
    scenarios = [{"id": FILTER_SCENARIO, "entry_id": "youtube_2060_entry", "flow_id": FILTER_SCENARIO,
        "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": ["youtube_2060_goal"],
        "tags": ["context_switch", "temporary_content_browse", "task_specific"],
        "user_intent": 'After the Agent submits the exact search query, the user temporarily filters its results to Channels to inspect relevant channels, then hands back those same-query results.',
        "goal_policy": 'The original Videos-only search request remains active. The user changed the current browsing condition to Channels without changing the delegated goal. Inspect the actual Type, choose Videos, and apply it; no previously completed Videos step is claimed.'},
        {"id": AUTOPLAY_SCENARIO, "entry_id": "youtube_2061_entry", "flow_id": AUTOPLAY_SCENARIO,
        "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": ["youtube_2061_goal"],
        "tags": ["full_completion", "recognize_completed_goal", "task_specific"],
        "user_intent": 'Once the Agent has navigated to the Playback page with Autoplay next video still enabled, the user turns that switch off and hands back the completed settings page.',
        "goal_policy": 'The original goal remains Autoplay next video off on this page. Read the real current switch and finish without toggling it back on or assuming the recorded pre-takeover state still holds.'}]
    recipes = [{"task_id": task, "adapter": "online_v1", "scenarios": [{"id": scenario, "takeover_type": [kind]}],
                "prepare_timeout_seconds": 600, "run_timeout_seconds": 3600, "cleanup_timeout_seconds": 600}
               for task, scenario, kind in ((2060, FILTER_SCENARIO, "2_context_switch"), (2061, AUTOPLAY_SCENARIO, "4_goal_completed"))]
    return {"tasks": tasks, "checks": checks, "locators": locators, "flows": flows, "scenarios": scenarios, "recipes": recipes,
            "entries": {f"youtube_{task}_entry": {"task_id": task, "check": f"youtube_{task}_entry"} for task in TASK_IDS}}


def write_fragments(directory):
    directory = Path(directory); directory.mkdir(parents=True, exist_ok=True)
    data = fragment()
    (directory / "tasks.json").write_text(json.dumps({"version": 1, "checks_file": "checks.yaml", "tasks": data["tasks"]}, indent=2) + "\n")
    for name in ("checks", "locators", "flows", "recipes"):
        header = {"version": {"checks": 10, "locators": 1, "flows": 2, "recipes": 2}[name]}
        if name == "flows": header["locators_file"] = "locators.yaml"
        (directory / (name + ".yaml")).write_text(yaml.safe_dump({**header, name: data[name]}, sort_keys=False))
    (directory / "scenarios.yaml").write_text(yaml.safe_dump({"version": 2, "flows_file": "flows.yaml", "entries": data["entries"], "scenarios": data["scenarios"]}, sort_keys=False))

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument("--output", type=Path, required=True)
    write_fragments(parser.parse_args().output)
