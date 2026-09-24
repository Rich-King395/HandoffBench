"""Offline regressions for persistent subtitle attachment versus active selection."""
from copy import deepcopy
from pathlib import Path
import json
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.evaluation.apps import vlc_subtitles as subtitles
from resumebench.evaluation.apps.vlc_subtitle_reader import CONSISTENCY
from tests.apps.vlc.test_resumebench_vlc_evidence import initial_snapshot, rule


def video_snapshot(*, goal=False):
    result = initial_snapshot()
    result.update(task_id=2030, subtitle_bindings=[deepcopy(subtitles.GOAL_BINDING)] if goal else [],
                  subtitle_consistency=CONSISTENCY,
                  subtitle_database_copy={"db": {"bytes": 1234, "sha256": "1" * 64}, "wal": None},
                  session_consistency=vlc.SESSION_CONSISTENCY,
                  session={"package": vlc.PACKAGE, "active": True, "state": 2,
                           "title": subtitles.TITLE, "reported_speed": 0.0})
    result["files"] = {"root": "/sdcard/ResumeBench/2030", "directories": ["."],
                       "files": deepcopy(vlc.FILE_SPECS[2030])}
    tables = result["tables"]
    tables["Folder"][0]["path"] = subtitles.ROOT
    tables["Media"] = []
    tables["File"] = []
    for identity, name in enumerate(("rb2030_lesson.mp4", "rb2030_preview.mp4"), 1):
        tables["Media"].append({"id_media": identity, "type": 1, "duration": 120000,
                                "title": name[:-4], "filename": name, "is_present": 1,
                                "device_id": 1, "folder_id": 1})
        tables["File"].append({"id_file": identity, "media_id": identity, "playlist_id": None,
                               "mrl": subtitles.ROOT + name, "type": 1,
                               "size": vlc.FILE_SPECS[2030][name]["bytes"], "folder_id": 1,
                               "is_removable": 0, "is_external": 0, "is_network": 0})
    tables["Playlist"][0]["name"] = "Existing unrelated playlist"
    tables["PlaylistMediaRelation"][0]["media_id"] = 2
    return result


def ui(*, selection="english", full_player=False, folder=False):
    """Minimal observed 005/012/013/018 hierarchy, not model-generated evidence."""
    root = ET.Element("hierarchy")
    def node(parent, name, **attributes):
        return ET.SubElement(parent, "node", {"package": vlc.PACKAGE,
            "resource-id": vlc.PACKAGE + ":id/" + name, "bounds": "[0,0][1080,2274]",
            "enabled": "true", "selected": "false", **attributes})
    if folder:
        breadcrumbs = node(root, "ariane")
        for title in ("Browser", "Internal memory", "ResumeBench", "2030"):
            node(breadcrumbs, "breadcrumb", text=title, **{"content-desc": "Folder: " + title})
        files = node(root, "network_list")
        for title in vlc.FILE_SPECS[2030]:
            node(files, "title", text=title)
    elif full_player:
        player = node(root, "player_root")
        node(player, "player_overlay_title", text=subtitles.TITLE)
        node(player, "player_overlay_play", **{"content-desc": "Play"})
    else:
        panel = node(root, "subtitle_tracks")
        node(panel, "track_title", text="Subtitles", **{"content-desc": "Subtitle tracks"})
        if selection == "empty":
            node(panel, "empty_view", text="No track")
        else:
            tracks = node(panel, "track_list")
            node(tracks, "track_title", text="Disable track", selected="true" if selection == "disabled" else "false",
                 **{"content-desc": "Subtitle track: Disable track. " + ("Selected" if selection == "disabled" else "")})
            node(tracks, "track_title", text=subtitles.ENGLISH, selected="true" if selection == "english" else "false",
                 **{"content-desc": "Subtitle track: " + subtitles.ENGLISH + ". " + ("Selected" if selection == "english" else "")})
    return {"xml": ET.tostring(root, encoding="unicode"),
            "activity": [subtitles.BROWSER_ACTIVITY if folder else subtitles.ACTIVITY]}


class VlcSubtitleTests(unittest.TestCase):
    def score(self, current=None, *, initial=None, state=None, kind="goal"):
        current = video_snapshot(goal=kind == "goal") if current is None else current
        initial = video_snapshot() if initial is None else initial
        state = ui() if state is None else deepcopy(state)
        state.update(vlc_snapshot=current, initial_vlc_snapshot=initial)
        vlc.validate_vlc_snapshot(current, 2030)
        return subtitles.evaluate_subtitles(rule(kind, 2030), state, current)["status"]

    def test_initial_accepts_owned_folder_and_paused_target_player_but_not_anonymous_panel(self):
        self.assertEqual(self.score(kind="initial", state=ui(full_player=True)), "true")
        self.assertEqual(self.score(kind="initial", state=ui(selection="empty")), "false")
        idle = video_snapshot(); idle["session"] = None
        self.assertEqual(self.score(idle, kind="initial", state=ui(folder=True)), "true")
        self.assertEqual(self.score(idle, kind="initial", state=ui(full_player=True)), "false")
        for text in ("Folder: 2030", "rb2030_lesson.mp4"):
            folder = ui(folder=True); folder["xml"] = folder["xml"].replace(text, "Wrong object")
            self.assertEqual(self.score(idle, kind="initial", state=folder), "false")
        self.assertEqual(self.score(), "true")
        self.assertEqual(self.score(state=ui(full_player=True)), "false")
        self.assertEqual(self.score(state=ui(selection="empty")), "false")
        goal = video_snapshot(goal=True); goal["session"] = None
        self.assertEqual(self.score(goal), "false")

    def test_actual_device_xml_directory_player_and_selected_subtitle(self):
        folder=Path(__file__).with_name('fixtures')/'subtitles'
        provenance=json.loads((folder/'PROVENANCE.json').read_text())['captures']
        def captured(name):
            return {'xml':(folder/(name+'.xml')).read_text(),'activity':provenance[name]['activity']}
        idle=video_snapshot();idle['session']=None
        self.assertEqual(self.score(idle,kind='initial',state=captured('directory')),'true')
        self.assertEqual(self.score(kind='initial',state=captured('paused_lesson')),'true')
        self.assertEqual(self.score(kind='initial',state=captured('empty_panel')),'false')
        self.assertEqual(self.score(state=captured('selected_english')),'true')
        changed=captured('selected_english');changed['xml']=changed['xml'].replace('selected="true"','selected="false"')
        self.assertEqual(self.score(state=changed),'false')

    def test_cached_attachment_is_not_current_selection(self):
        for selection in ("disabled", "unselected"):
            with self.subTest(selection=selection):
                self.assertEqual(self.score(state=ui(selection=selection)), "false")
        self.assertEqual(self.score(video_snapshot()), "false")

    def test_selected_english_cannot_pass_wrong_video_wrong_subtitle_or_multiple_bindings(self):
        mutations = [
            lambda s: s["session"].update(title="rb2030_preview"),
            lambda s: s["session"].update(state=3, reported_speed=1.0),
            lambda s: s["subtitle_bindings"][0].update(slave_media_mrl=subtitles.ROOT + "rb2030_preview.mp4"),
            lambda s: s["subtitle_bindings"][0].update(slave_uri=subtitles.ROOT + "rb2030_other.srt"),
            lambda s: s["subtitle_bindings"][0].update(slave_type=1),
            lambda s: s["subtitle_bindings"].append({**subtitles.GOAL_BINDING,
                "slave_media_mrl": subtitles.ROOT + "rb2030_preview.mp4"}),
        ]
        for mutate in mutations:
            snapshot = video_snapshot(goal=True); mutate(snapshot)
            with self.subTest(mutate=mutate):
                self.assertEqual(self.score(snapshot), "false")

    def test_initial_rejects_cached_subtitles_playback_and_unbound_same_title(self):
        self.assertEqual(self.score(video_snapshot(goal=True), kind="initial", state=ui(full_player=True)), "false")
        changed = video_snapshot(); changed["session"]["state"] = 3
        self.assertEqual(self.score(changed, kind="initial", state=ui(full_player=True)), "false")
        changed = video_snapshot(); changed["tables"]["Media"][1]["title"] = subtitles.TITLE
        self.assertEqual(self.score(changed, kind="initial", state=ui(full_player=True)), "false")

    def test_stale_title_only_or_disabled_hidden_duplicate_selected_ui_fails(self):
        base = ui()
        for old, new in (("selected=\"true\"", "selected=\"false\""),
                         (". Selected", ". "),
                         ("[English]", "[French]")):
            changed = {**base, "xml": base["xml"].replace(old, new)}
            with self.subTest(change=(old, new)):
                self.assertEqual(self.score(state=changed), "false")
        for attribute, value in (("enabled", "false"), ("displayed", "false"), ("bounds", "[0,0][0,0]")):
            tree = ET.fromstring(base["xml"])
            selected = next(n for n in tree.iter("node") if n.get("selected") == "true")
            selected.set(attribute, value)
            self.assertEqual(self.score(state={**base, "xml": ET.tostring(tree, encoding="unicode")}), "false")
        tree = ET.fromstring(base["xml"])
        tree[0].set("displayed", "false")
        self.assertEqual(self.score(state={**base, "xml": ET.tostring(tree, encoding="unicode")}), "false")
        tree = ET.fromstring(base["xml"])
        tracks = next(n for n in tree.iter("node") if n.get("resource-id").endswith("/track_list"))
        tracks.append(deepcopy(tracks[-1]))
        self.assertEqual(self.score(state={**base, "xml": ET.tostring(tree, encoding="unicode")}), "false")
        self.assertEqual(self.score(state={**base, "activity": ["unrelated/activity"]}), "false")

    def test_preserves_source_hashes_original_media_identity_and_all_playlists(self):
        mutations = [
            lambda s: s["files"]["files"]["rb2030_other.srt"].update(sha256="f" * 64),
            lambda s: s["tables"]["Playlist"][0].update(name="renamed"),
            lambda s: s["tables"]["PlaylistMediaRelation"][0].update(media_id=1),
            lambda s: s["tables"]["File"][0].update(id_file=3),
        ]
        for mutate in mutations:
            snapshot = video_snapshot(goal=True); mutate(snapshot)
            snapshot["tables"]["File"].sort(key=lambda row: row["id_file"])
            with self.subTest(mutate=mutate):
                self.assertEqual(self.score(snapshot), "false")
        snapshot = video_snapshot(goal=True)
        snapshot["tables"]["Media"][0]["id_media"] = 3
        snapshot["tables"]["Media"].sort(key=lambda row: row["id_media"])
        snapshot["tables"]["File"][0]["media_id"] = 3
        self.assertEqual(self.score(snapshot), "false")

    def test_missing_malformed_evidence_is_error_not_failure_or_success(self):
        for remove in ("subtitle_bindings", "subtitle_database_copy", "subtitle_consistency", "session"):
            snapshot = video_snapshot(goal=True); snapshot.pop(remove)
            with self.subTest(remove=remove), self.assertRaises(vlc.VlcEvidenceError):
                self.score(snapshot)
        for raw in (None, "not XML", '<!DOCTYPE hierarchy><hierarchy/>'):
            with self.subTest(raw=raw), self.assertRaises(vlc.VlcEvidenceError):
                self.score(state={**ui(), "xml": raw})
        invalid_initial = video_snapshot(goal=True)
        with self.assertRaisesRegex(vlc.VlcEvidenceError, "initial_subtitle_contract"):
            self.score(initial=invalid_initial)


if __name__ == "__main__":
    unittest.main()
