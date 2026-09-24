"""Validated playback parameters; never substitute an instance's task identity."""
from copy import deepcopy
import re

from resumebench.core.instances import get_instance, instances_for_source

SOURCE_TASK_ID = 2025
MEDIA_DIGEST = {"bytes": 9600044, "sha256": "a92941e91d1b5d41bedc130ad4d4df3d0490545bee2519873d0de17a8b43fc01"}
ENVIRONMENT = {"android_api": 31, "app_version": "3.7.1", "width": 1080, "height": 2400,
               "density": 420, "locale": "en-US", "orientation": "portrait"}
SPEED_BUTTONS = {"1.25x": ("button_speed_125", "1.25"),
                 "1.50x": ("button_speed_15", "1.5"), "2.00x": ("button_speed_2", "2.0")}


def validate_record(record):
    tid = record.get("task_id") if isinstance(record, dict) else None
    if (type(tid) is not int or tid <= 2033 or record.get("source_task_id") != SOURCE_TASK_ID
            or record.get("template_id") != "vlc.playback_speed.v1"
            or record.get("app") != "org.videolan.vlc"
            or record.get("source_scenario_id") != "vlc_2025_finish_playback_settings"
            or record.get("scenario_id") != f"vlc_{tid}_finish_playback_settings"):
        raise ValueError("Invalid VLC playback instance identity")
    p = record.get("parameters")
    required = {"proposed_scenario_id", "root", "media_filename", "target_speed", "speed_button",
                "speed_button_text", "duration_seconds", "frequency_hz", "media_sha256", "media_bytes", "environment"}
    if (not isinstance(p, dict) or set(p) != required or p["proposed_scenario_id"] != record["scenario_id"]
            or p["root"] != f"/sdcard/ResumeBench/{tid}"
            or not isinstance(p["media_filename"], str) or re.fullmatch(r"[a-z][a-z0-9_-]{0,47}\.wav", p["media_filename"]) is None
            or p["target_speed"] not in SPEED_BUTTONS
            or (p["speed_button"], p["speed_button_text"]) != SPEED_BUTTONS[p["target_speed"]]
            or type(p["duration_seconds"]) is not int or p["duration_seconds"] != 600
            or type(p["frequency_hz"]) is not int or p["frequency_hz"] != 220
            or type(p["media_bytes"]) is not int or p["media_bytes"] != MEDIA_DIGEST["bytes"]
            or p["media_sha256"] != MEDIA_DIGEST["sha256"] or p["environment"] != ENVIRONMENT):
        raise ValueError("Unsupported VLC playback instance parameters")
    return deepcopy(p)


def playback_parameters(task_id):
    if type(task_id) is not int:
        raise ValueError("VLC task identity must be an integer")
    if task_id == SOURCE_TASK_ID:
        return {"media_filename": "lesson.wav", "target_speed": "1.25x",
                "speed_button": "button_speed_125", "speed_button_text": "1.25",
                "duration_seconds": 600, "frequency_hz": 220, "media_bytes": MEDIA_DIGEST["bytes"],
                "media_sha256": MEDIA_DIGEST["sha256"], "root": "/sdcard/ResumeBench/2025"}
    return validate_record(get_instance(task_id))


def playback_instance_files():
    result = {}
    for record in instances_for_source(SOURCE_TASK_ID):
        p = validate_record(record)
        result[record["task_id"]] = {p["media_filename"]: deepcopy(MEDIA_DIGEST)}
    return result


def player_description(task_id):
    name = playback_parameters(task_id)["media_filename"]
    return f"Audio player. Currently playing: Audio track: {name}, Duration: 10 minutes , Album: , Artist: "
