"""Current subtitle selection and owned-video contract for VLC task 2030.

SLAVES_table records a remembered attachment, not the currently selected track.
Success therefore requires the exact attachment, the visible selected English
track, and the paused target video's media session together.
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.evaluation.apps.vlc_subtitle_reader import validate_bindings

ROOT = "file:///storage/emulated/0/ResumeBench/2030/"
TITLE, VIDEO = "rb2030_lesson", "rb2030_lesson.mp4"
ENGLISH = "Track 1 - [English]"
GOAL_BINDING = {"slave_media_mrl": ROOT + VIDEO, "slave_type": 0,
                "slave_priority": 2, "slave_uri": ROOT + "rb2030_english.srt"}
ACTIVITY = "org.videolan.vlc/org.videolan.vlc.gui.video.VideoPlayerActivity"
BROWSER_ACTIVITY = "org.videolan.vlc/org.videolan.vlc.gui.SecondaryActivity"


def _bindings(snapshot):
    return validate_bindings(snapshot.get("subtitle_bindings"))


def private_conditions(snapshot, *, initial):
    tables, session = snapshot["tables"], snapshot["session"]
    owned = vlc._owned_media(tables, 2030)
    named = [row for row in tables["Media"] if row["title"] == TITLE]
    target_paused = session is not None and session["state"] == 2 and session["title"] == TITLE
    return [
        ("exact_video_and_subtitle_source_files", snapshot["files"]["directories"] == ["."]
         and snapshot["files"]["files"] == vlc.FILE_SPECS[2030]),
        ("unique_target_title_bound_to_original_local_video", owned is not None and len(named) == 1
         and named[0]["id_media"] == owned[VIDEO]["media"]["id_media"]
         and named[0]["filename"] == VIDEO),
        ("initial_playback_idle_or_target_paused" if initial else "active_target_video_session_paused",
         (session is None or target_paused) if initial else target_paused),
        ("no_initial_subtitle_attachments" if initial else "exact_target_english_subtitle_attachment",
         _bindings(snapshot) == ([] if initial else [GOAL_BINDING])),
        ("all_playlist_members_have_local_bindings", all(vlc._media_binding(tables, row["media_id"]) is not None
         for row in tables["PlaylistMediaRelation"])),
    ]


def ui_conditions(state, *, initial):
    xml = state.get("xml")
    if (not isinstance(xml, str) or len(xml.encode("utf-8")) > 1024 * 1024
            or "<!DOCTYPE" in xml or "<!ENTITY" in xml):
        raise vlc.VlcEvidenceError("missing_or_invalid_vlc_subtitle_ui")
    try:
        tree = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise vlc.VlcEvidenceError("invalid_vlc_subtitle_ui") from exc
    if tree.tag != "hierarchy" or len(list(tree.iter())) > 8192:
        raise vlc.VlcEvidenceError("invalid_vlc_subtitle_hierarchy")

    def visible(node):
        rect = re.fullmatch(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", node.get("bounds", ""))
        return (node.get("package") == vlc.PACKAGE and node.get("displayed", "true") == "true"
                and node.get("enabled", "true") == "true" and rect is not None
                and int(rect[3]) > int(rect[1]) and int(rect[4]) > int(rect[2]))

    nodes = []
    def walk(node, ancestors_visible=True):
        shown = ancestors_visible and (node.tag == "hierarchy" or visible(node))
        if shown and node.tag == "node":
            nodes.append(node)
        for child in node:
            walk(child, shown)
    walk(tree)
    visible_ids = {id(node) for node in nodes}
    def matches(name, within=None):
        candidates = nodes if within is None else [node for node in within.iter("node") if id(node) in visible_ids]
        return [node for node in candidates if node.get("resource-id") == vlc.PACKAGE + ":id/" + name]

    panels = matches("subtitle_tracks")
    valid_panel = len(panels) == 1
    rows = matches("track_title", panels[0]) if valid_panel else []
    headings = [row for row in rows if row.get("text") == "Subtitles"
                and row.get("content-desc") == "Subtitle tracks"]
    tracks = [row for row in rows if row not in headings]
    empty = matches("empty_view", panels[0]) if valid_panel else []
    track_lists = matches("track_list", panels[0]) if valid_panel else []
    selected = [row for row in tracks if row.get("selected") == "true"]
    selected_english = (valid_panel and len(headings) == 1 and len(track_lists) == 1 and not empty
                        and len(tracks) == 2 and len(selected) == 1
                        and selected[0].get("text") == ENGLISH
                        and selected[0].get("content-desc") == "Subtitle track: " + ENGLISH + ". Selected"
                        and all(row.get("selected") == "false" and row.get("text") == "Disable track"
                                and row.get("content-desc") == "Subtitle track: Disable track. "
                                for row in tracks if row is not selected[0]))
    players = matches("player_root")
    titles = matches("player_overlay_title", players[0]) if len(players) == 1 else []
    buttons = matches("player_overlay_play", players[0]) if len(players) == 1 else []
    initial_player = (state.get("activity") == [ACTIVITY] and len(players) == 1 and not panels
                      and len(titles) == 1 and titles[0].get("text") == TITLE
                      and len(buttons) == 1 and buttons[0].get("content-desc") == "Play")
    breadcrumbs, files = matches("ariane"), matches("network_list")
    folder_path = ([node.get("content-desc") for node in breadcrumbs[0].iter("node")
                    if id(node) in visible_ids and node.get("content-desc", "").startswith("Folder: ")]
                   if len(breadcrumbs) == 1 else [])
    folder_titles = matches("title", files[0]) if len(files) == 1 else []
    initial_folder = (state.get("activity") == [BROWSER_ACTIVITY] and not players and not panels
                      and len(breadcrumbs) == 1 and len(files) == 1
                      and folder_path == ["Folder: Browser", "Folder: Internal memory", "Folder: ResumeBench", "Folder: 2030"]
                      and sorted(node.get("text", "") for node in folder_titles) == sorted(vlc.FILE_SPECS[2030]))
    if initial:
        return [("initial_owned_folder_or_paused_target_player", initial_folder or initial_player)]
    return [("current_video_player_activity", state.get("activity") == [ACTIVITY]),
            ("current_english_subtitle_selected", selected_english)]


def evaluate_subtitles(rule, state, snapshot):
    initial_kind = rule["kind"] == "initial"
    conditions = private_conditions(snapshot, initial=initial_kind) + ui_conditions(state, initial=initial_kind)
    if initial_kind and state.get("activity") == [ACTIVITY]:
        conditions.append(("visible_initial_player_has_active_target_session", snapshot["session"] is not None))
    if not initial_kind:
        initial = vlc.validate_vlc_snapshot(state.get("initial_vlc_snapshot"), 2030)
        if not all(passed for _, passed in private_conditions(initial, initial=True)):
            raise vlc.VlcEvidenceError("vlc_initial_subtitle_contract_not_satisfied")
        conditions += [
            ("all_original_playlists_members_and_bindings_preserved",
             vlc._protected_playlists(snapshot["tables"], all_playlists=True)
             == vlc._protected_playlists(initial["tables"], all_playlists=True)),
            ("all_owned_video_identities_and_bindings_preserved", vlc._owned_media(snapshot["tables"], 2030)
             == vlc._owned_media(initial["tables"], 2030)),
            ("all_owned_video_and_subtitle_files_preserved", snapshot["files"] == initial["files"]),
        ]
    return {"source": vlc.SOURCE, "status": "true" if all(passed for _, passed in conditions) else "false",
            "conditions": [{"name": name, "status": "true" if passed else "false"} for name, passed in conditions]}
