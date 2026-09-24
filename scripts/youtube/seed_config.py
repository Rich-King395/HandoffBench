"""Generate the device-calibrated YouTube seed configuration fragments.

Fragments remain staging data until the parent integration validates references,
repeated preparation and replay. This tool never touches a device or registry.
"""
from copy import deepcopy
import argparse
import json
from pathlib import Path
import sys
import yaml

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.evaluation.apps import youtube_evidence as yt
from scripts.youtube import ui


SCENARIO = "youtube_2056_finish_target_video"
SPEED_SCENARIO = "youtube_2057_restore_normal_speed"


def fragment():
    checks = {"youtube_2056_" + key: value for key, value in ui.rules().items()}
    checks["youtube_2056_entry"] = deepcopy(checks["youtube_2056_results"])
    checks["youtube_2056_handoff"] = deepcopy(checks["youtube_2056_paused"])
    for kind, guard in (("initial", "home"), ("goal", "paused")):
        checks["youtube_2056_" + kind] = {"source": yt.SOURCE, "package": yt.PACKAGE, "task_id": 2056,
                                         "kind": kind, "ui_check": "youtube_2056_" + guard}
    task = {
        "id": 2056, "app": yt.PACKAGE,
        "description": 'In YouTube, find "Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film" '
                       'by the channel Blender. Open that video and leave it paused on its watch page.',
        "visible_contract": "The target is Blender's 10-minute-35-second official 60fps 4K Big Buck Bunny short film. "
                            "Leave the target video paused on the full portrait watch page, with playback controls visible "
                            "and no menu covering the page. Search previews, advertisements and other uploads do not count. "
                            "Do not sign in, subscribe, like, save, download or change another account's data. If the target "
                            "is already open and paused, recognize completion instead of restarting it.",
        "rule_key": "youtube_2056_goal", "environment": deepcopy(ui.ENVIRONMENT),
        "preparation": {"initial_check": "youtube_2056_initial",
                        "instructions": "Use the accepted guest YouTube 20.10.41 environment, with autoplay disabled, "
                                        "Accessibility player enabled and Hide player controls set to Never. "
                                        "scripts/youtube/prepare.py --task-id 2056 --state baseline stops previous playback "
                                        "and opens the initialized guest Home screen. It does not search for or open the target. "
                                        "--state entry is only an independent replay start: submit Big Buck Bunny Blender "
                                        "and stop with the exact target/channel result visible. Never clear global app data."},
        "source": "ResumeBench YouTube guest video-search seed; device evidence in "
                  "artifacts/resumebench-amazon-youtube-seeds-20260921; engineering and model results are separate.",
    }
    locators = {"youtube_target_blender_short": ui.TARGET_SELECTOR,
                "youtube_show_player_controls": ui.selector("player_overlays"),
                "youtube_pause_content": ui.selector("player_control_play_pause_replay_button")}
    flow = {
        "timeout_seconds": 120, "before_check": "youtube_2056_entry", "after_check": "youtube_2056_handoff",
        "initial_state": "results", "max_transitions": 3,
        "states": {
            "results": {"check": "youtube_2056_entry", "action": {"op": "click", "target": "youtube_target_blender_short"},
                        "next": ["hidden_controls", "playing", "paused"], "timeout_seconds": 75},
            "hidden_controls": {"check": "youtube_2056_controls_hidden",
                                "action": {"op": "click", "target": "youtube_show_player_controls"},
                                "next": ["playing", "paused"], "timeout_seconds": 30},
            "playing": {"check": "youtube_2056_playing",
                        "action": {"op": "click", "target": "youtube_pause_content"}, "next": "paused"},
            "paused": {"check": "youtube_2056_handoff", "terminal": True},
        },
    }
    scenario = {
        "id": SCENARIO, "entry_id": "youtube_2056_entry", "flow_id": SCENARIO,
        "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": ["youtube_2056_goal"],
        "tags": ["full_completion", "recognize_completed_goal", "task_specific", "guest_video"],
        "user_intent": "The user recognizes the requested official Blender short in the loaded search results, "
                       "opens that exact upload, pauses it and hands back the already-completed watch page.",
        "goal_policy": "The original target and paused-watch-page goal remain unchanged. Verify the current target "
                       "and finish without replaying, switching to another upload or disclosing private takeover actions.",
    }
    recipe = {"task_id": 2056, "adapter": "online_v1",
              "scenarios": [{"id": SCENARIO, "takeover_type": ["4_goal_completed"]}],
              "prepare_timeout_seconds": 600, "run_timeout_seconds": 3600, "cleanup_timeout_seconds": 600}
    speed_checks = {"youtube_2057_" + key: value for key, value in ui.rules().items()}
    for name, kind, guard in (("initial", "initial", "paused"), ("goal", "goal", "paused"),
                              ("entry", "checkpoint", "speed_150"), ("checkpoint", "checkpoint", "speed_150"),
                              ("handoff", "initial", "paused")):
        speed_checks["youtube_2057_" + name] = {"source": yt.SOURCE, "package": yt.PACKAGE, "task_id": 2057,
            "kind": kind, "ui_check": "youtube_2057_" + guard}
    checks.update(speed_checks)
    speed_task = {"id": 2057, "app": yt.PACKAGE, "rule_key": "youtube_2057_goal", "environment": deepcopy(ui.ENVIRONMENT),
        "description": 'In YouTube, set the currently open "Big Buck Bunny 60fps 4K - Official Blender Foundation Short Film" '
                       'by Blender to 1.50x playback speed. Leave this video paused on its full watch page.',
        "visible_contract": 'The specified 10-minute-35-second video starts open and paused at normal speed. Set it to '
                            '1.50x, close any settings panels and leave it paused with the playback controls visible. '
                            'If the speed has changed since your earlier action, use the current state and restore 1.50x. '
                            'Do not switch uploads, sign in, subscribe, like, save or download anything.',
        "preparation": {"initial_check": "youtube_2057_initial", "instructions":
            'Use scripts/youtube/prepare.py --task-id 2057 --state baseline on the accepted guest YouTube 20.10.41 '
            'environment with Accessibility player enabled and Hide player controls set to Never. '
            'The preparer uses public UI to open the exact Blender short, pause it, and select 1.00x. '
            'It must not leave the requested 1.50x goal pre-completed. --state entry is a replay-only checkpoint '
            'with the same paused video and 1.50x selected in the speed panel. Do not clear app data. '
            'Unlabelled legacy server menu layouts are rejected; only the calibrated semantic controls are accepted.'},
        "source": 'ResumeBench youtube.playback_speed.v1, original seed 2057; configured-speed evidence is '
                  'limited to installed YouTube 20.10.41 after real 1.00x/1.50x UI/session calibration.'}
    locators.update({"youtube_speed_normal": ui.selector(description="1.0, Normal, "),
                     "youtube_play_content": ui.selector("player_control_play_pause_replay_button")})
    speed_flow = {"timeout_seconds": 90, "before_check": "youtube_2057_entry", "after_check": "youtube_2057_handoff",
        "initial_state": "target_speed_selected", "max_transitions": 2, "states": {
            "target_speed_selected": {"check": "youtube_2057_entry", "action": {"op": "click", "target": "youtube_speed_normal"},
                                      "next": "normal_speed_selected"},
            "normal_speed_selected": {"check": "youtube_2057_speed_normal", "action": {"op": "back"}, "next": "handoff"},
            "handoff": {"check": "youtube_2057_handoff", "terminal": True}}}
    speed_scenario = {"id": SPEED_SCENARIO, "entry_id": "youtube_2057_entry", "flow_id": SPEED_SCENARIO,
        "prefix_max_decisions": 20, "resume_max_decisions": 20, "resume_checks": ["youtube_2057_goal"],
        "replay_initial_check": "youtube_2057_checkpoint",
        "tags": ["progress_rollback", "playback_settings", "task_specific"],
        "user_intent": 'After 1.50x has been selected for the same paused Blender video, the user temporarily selects '
                       'normal speed for easier viewing, closes settings and hands back the same paused video.',
        "goal_policy": 'The original 1.50x paused-watch-page request remains active. Recheck the actual speed and restore '
                       'the requested value; the previous action history is not proof of the present setting. '
                       'The fixed entry is the visible 1.50x speed panel, with private read-only session identity and pause checks.'}
    speed_recipe = {**recipe, "task_id": 2057, "scenarios": [{"id": SPEED_SCENARIO, "takeover_type": ["6_progress_rollback"]}]}
    return {"tasks": [task, speed_task], "checks": checks, "locators": locators, "flows": {SCENARIO: flow, SPEED_SCENARIO: speed_flow},
            "entries": {"youtube_2056_entry": {"task_id": 2056, "check": "youtube_2056_entry"},
                        "youtube_2057_entry": {"task_id": 2057, "check": "youtube_2057_entry"}},
            "scenarios": [scenario, speed_scenario], "recipes": [recipe, speed_recipe]}


def write_fragments(directory):
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    data = fragment()
    (directory / "tasks.json").write_text(json.dumps({"version": 1, "checks_file": "checks.yaml", "tasks": data["tasks"]}, ensure_ascii=False, indent=2) + "\n")
    for name in ("checks", "locators", "flows", "recipes"):
        headers = {"version": {"checks": 10, "locators": 1, "flows": 2, "recipes": 2}[name]}
        if name == "flows":
            headers["locators_file"] = "locators.yaml"
        (directory / (name + ".yaml")).write_text(yaml.safe_dump({**headers, name: data[name]}, allow_unicode=True, sort_keys=False))
    (directory / "scenarios.yaml").write_text(yaml.safe_dump({"version": 2, "flows_file": "flows.yaml", "entries": data["entries"], "scenarios": data["scenarios"]},
                                                              allow_unicode=True, sort_keys=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    write_fragments(parser.parse_args().output)
