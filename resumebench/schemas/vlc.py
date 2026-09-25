"""Exact parameters for the calibrated two-track playlist deletion template."""
from copy import deepcopy
import re

PACKAGE = "org.videolan.vlc"
SOURCE_TASK_ID = 2028
TEMPLATE_ID = "task_2028.v1"
SOURCE_SCENARIO_ID = "vlc_2028_user_deletes_then_views_keep"
ENVIRONMENT = {"android_api": 31, "app_version": "3.7.1", "width": 1080, "height": 2400,
               "density": 420, "locale": "en-US", "orientation": "portrait"}
AUDIO_DIGESTS = {
    330: {"bytes": 1920044, "sha256": "12bf73514fb39500596e30595e1804e9910575a2b481814b30b40d6534a1a92f"},
    440: {"bytes": 1920044, "sha256": "db6475b9819284cc59cc231a8b7e00024ca44335231f32ff5e145fe535d2ad5c"},
    550: {"bytes": 1920044, "sha256": "320792224af97351c692d050d8314bdb479d1202de37ed21d771590dd2432ef0"},
}


def validate_record(record):
    fields = {"task_id", "source_task_id", "template_id", "app", "scenario_id",
              "source_scenario_id", "parameters", "description"}
    if (not isinstance(record, dict) or set(record) != fields
            or type(record["task_id"]) is not int or record["task_id"] <= 2033
            or type(record["source_task_id"]) is not int or record["source_task_id"] != SOURCE_TASK_ID
            or record["template_id"] != TEMPLATE_ID or record["app"] != PACKAGE
            or record["source_scenario_id"] != SOURCE_SCENARIO_ID
            or record["scenario_id"] != f'vlc_{record["task_id"]}_user_deletes_then_views_keep'
            or not isinstance(record["description"], str) or not record["description"].strip()):
        raise ValueError("invalid_vlc_deletion_instance_identity")
    p = record["parameters"]
    required = {"proposed_scenario_id", "root", "target_playlist", "keep_playlist", "members",
                "keep_members", "frequencies_hz", "duration_seconds", "environment"}
    if (not isinstance(p, dict) or set(p) != required
            or p["proposed_scenario_id"] != record["scenario_id"]
            or p["root"] != f'/sdcard/ResumeBench/{record["task_id"]}'
            or p["environment"] != ENVIRONMENT
            or type(p["duration_seconds"]) is not int or p["duration_seconds"] != 120):
        raise ValueError("invalid_vlc_deletion_instance_parameters")
    for key in ("target_playlist", "keep_playlist"):
        if (not isinstance(p[key], str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 ]{0,47}", p[key])
                or p[key] != p[key].strip()):
            raise ValueError("invalid_vlc_deletion_playlist_name")
    if p["target_playlist"] == p["keep_playlist"]:
        raise ValueError("vlc_deletion_target_must_differ_from_keep")
    members, keep, frequencies = p["members"], p["keep_members"], p["frequencies_hz"]
    if (not isinstance(members, list) or len(members) != 2
            or any(not isinstance(name, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}\.wav", name) for name in members)
            or len(set(members)) != 2 or members != sorted(members)
            or not isinstance(keep, list) or len(keep) != 1 or keep[0] not in members
            or not isinstance(frequencies, list) or len(frequencies) != 2
            or any(type(value) is not int or value not in AUDIO_DIGESTS for value in frequencies)
            or len(set(frequencies)) != 2):
        raise ValueError("unsupported_vlc_deletion_media_combination")
    return deepcopy(p)


def deletion_parameters(task_id):
    from resumebench.core.instances import get_instance
    if type(task_id) is not int:
        raise ValueError("invalid_vlc_deletion_task_identity")
    return validate_record(get_instance(task_id))


def deletion_records():
    from resumebench.core.instances import instances_for_source
    records = instances_for_source(SOURCE_TASK_ID)
    for record in records:
        validate_record(record)
    return records


def deletion_instance_files():
    result = {}
    for record in deletion_records():
        p = record["parameters"]
        result[record["task_id"]] = {name: deepcopy(AUDIO_DIGESTS[frequency])
                                   for name, frequency in zip(p["members"], p["frequencies_hz"])}
    return result


def deletion_instance_contracts():
    return {record["task_id"]: {"target": record["parameters"]["target_playlist"],
                               "keep": record["parameters"]["keep_playlist"],
                               "members": tuple(record["parameters"]["members"]),
                               "keep_members": tuple(record["parameters"]["keep_members"])}
            for record in deletion_records()}
