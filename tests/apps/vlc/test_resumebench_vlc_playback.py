"""Calibrated Android session + visible full-player playback evidence."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import yaml

from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.evaluation.checks import Checker
from tests.paths import PROJECT_ROOT
from tests.apps.vlc.test_resumebench_vlc_evidence import initial_snapshot, rule


def lesson_snapshot():
    value = initial_snapshot()
    value.update(task_id=2025, session_consistency=vlc.SESSION_CONSISTENCY,
                 session={"package": vlc.PACKAGE, "active": True, "state": 2, "title": "lesson.wav", "reported_speed": 0.0})
    value["files"] = {"root": "/sdcard/ResumeBench/2025", "directories": ["."], "files": deepcopy(vlc.FILE_SPECS[2025])}
    tables = value["tables"]
    tables["Folder"].append({**tables["Folder"][0], "id_folder": 2, "path": "file:///storage/emulated/0/ResumeBench/2025/"})
    tables["Media"].append({**tables["Media"][0], "id_media": 4, "title": "lesson.wav", "filename": "lesson.wav", "duration": 600000, "folder_id": 2})
    tables["File"].append({**tables["File"][0], "id_file": 4, "media_id": 4, "folder_id": 2,
                            "size": vlc.FILE_SPECS[2025]["lesson.wav"]["bytes"],
                            "mrl": "file:///storage/emulated/0/ResumeBench/2025/lesson.wav"})
    return value


def player_xml(speed="1.25x", *, paused=True, mini=False, title="lesson.wav", displayed="true", package=vlc.PACKAGE):
    root = ET.Element("hierarchy")
    def node(parent, name, **attrs):
        return ET.SubElement(parent, "node", {"package": package, "resource-id": package + ":id/" + name,
                   "bounds": "[0,0][1080,2400]", "enabled": "true", "displayed": displayed, **attrs})
    player = node(root, "audio_player")
    node(player, "audio_media_switcher", **{"content-desc": "Audio player. Currently playing: Audio track: " + title + ", Duration: 10 minutes , Album: , Artist: "})
    node(player, "header_play_pause" if mini else "play_pause", **{"content-desc": "Play" if paused else "Pause"})
    if speed is not None:
        node(player, "playback_speed_quick_action", text=speed)
    return ET.tostring(root, encoding="unicode")


def panel_xml(speed="1.00x", this_track="true", all_tracks="false"):
    root = ET.Element("hierarchy")
    for name, attrs in [("playback_speed_value", {"text": speed}), ("this_media", {"checked": this_track}),
                        ("all_media", {"checked": all_tracks})]:
        ET.SubElement(root, "node", {"package": vlc.PACKAGE, "resource-id": vlc.PACKAGE + ":id/" + name,
                                    "bounds": "[0,0][100,100]", "displayed": "true", **attrs})
    return ET.tostring(root, encoding="unicode")


def advanced_xml(speed=None, *, title="lesson.wav", paused=True):
    root = ET.fromstring(player_xml(speed, title=title, paused=paused))
    options = ET.SubElement(root[0], "node", {"package": vlc.PACKAGE, "resource-id": vlc.PACKAGE + ":id/options_list",
                                            "bounds": "[500,500][1080,2000]", "displayed": "true"})
    ET.SubElement(options, "node", {"package": vlc.PACKAGE, "resource-id": vlc.PACKAGE + ":id/option_title",
                                    "bounds": "[600,650][1000,750]", "text": "Playback speed", "enabled": "true"})
    return ET.tostring(root, encoding="unicode")


def session_block(package=vlc.PACKAGE, active="true", state=2, speed="0.0", title="lesson.wav"):
    return f"""    VLC {package}/VLC (userId=0)
      ownerPid=21198, ownerUid=10151, userId=0
      package={package}
      launchIntent=PendingIntent{{do-not-persist}}
      active={active}
      state=PlaybackState {{state={state}, position=69000, buffered position=0, speed={speed}, updated=177628786, actions=4472669, custom actions=[], active item id=0, error=null}}
      metadata: size=10, description={title}, null, null
      queueTitle=Now Playing, size=1
"""


def dump(*blocks):
    return ("MEDIA SESSION SERVICE (dumpsys media_session)\n\nUser Records:\nRecord for full_user=0\n"
            + "".join(blocks or [session_block()])
            + "Media session config:\n  media_session_callback_fgs_while_in_use_temp_allow_duration_ms: [cur: 10000, def: 10000]\n")


class VlcMediaSessionTests(unittest.TestCase):
    def test_paused_zero_is_diagnostic_not_configured_speed(self):
        session = vlc.parse_media_session(dump())
        self.assertEqual(session, lesson_snapshot()["session"])
        self.assertNotIn("PendingIntent", repr(session))
        playing = vlc.parse_media_session(dump(session_block(state=3, speed="1.25")))
        self.assertEqual(playing["state"], 3)
        self.assertEqual(playing["reported_speed"], 1.25)

    def test_only_one_active_exact_package_session_is_accepted(self):
        valid = dump(session_block(package="other.player", title="private-other-title"), session_block(active="false"), session_block())
        self.assertEqual(vlc.parse_media_session(valid)["title"], "lesson.wav")
        self.assertNotIn("private-other-title", repr(vlc.parse_media_session(valid)))
        for output in (dump(session_block(), session_block()), dump(session_block(active="false")),
                       dump(session_block(package="org.videolan.vlc.spoof"))):
            with self.subTest(output=output), self.assertRaisesRegex(vlc.VlcReadError, "exactly_one"):
                vlc.parse_media_session(output)

    def test_truncated_unsupported_and_ambiguous_records_fail_closed(self):
        mutations = [lambda s: s[:200], lambda s: s.replace("active=true", "active=unknown"),
                     lambda s: s.replace("state=PlaybackState", "state=null\n      unused=PlaybackState"),
                     lambda s: s.replace("speed=0.0", "speed=NaN"),
                     lambda s: s.replace("description=lesson.wav, null", "description=lesson.wav, spoof, null"),
                     lambda s: s.replace("userId=0", "userId=10"),
                     lambda s: s.replace("active=true", "active=true\n      active=true"),
                     lambda s: s.replace("MEDIA SESSION SERVICE", "UNKNOWN SERVICE")]
        for mutate in mutations:
            with self.subTest(mutate=mutate), self.assertRaises((vlc.VlcReadError, vlc.VlcEvidenceError)):
                vlc.parse_media_session(mutate(dump()))

    def test_reader_requires_matching_session_projections_around_database_read(self):
        sample = lesson_snapshot()
        inventory = {**sample["files"], "metadata": {}, "parent_metadata": ()}
        fingerprint = {"db": {**sample["database_copy"]["db"], "stat": (1,)}, "wal": None}
        with patch.object(vlc, "VlcReader") as reader, patch.object(vlc, "_read_database", return_value=sample["tables"]):
            reader.return_value.database_fingerprint.return_value = fingerprint
            reader.return_value.inventory.return_value = inventory
            changed = {**sample["session"], "state": 3, "reported_speed": 1.25}
            reader.return_value.session.side_effect = [changed, sample["session"], sample["session"], sample["session"]]
            result = vlc.read_vlc_snapshot("adb", "emulator-5554", 2025)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["database_copy"]["attempts"], 2)
        self.assertEqual(result["session"], sample["session"])


class VlcLessonScorerTests(unittest.TestCase):
    def score(self, current=None, initial=None, xml=None, kind="goal"):
        return vlc.evaluate_vlc(rule(kind, 2025), {"vlc_snapshot": current or lesson_snapshot(),
                               "initial_vlc_snapshot": initial or lesson_snapshot(),
                               "xml": player_xml() if xml is None else xml})["status"]

    def test_calibrated_visible_goal_and_equivalent_normal_speed_entry(self):
        self.assertEqual(self.score(), "true")
        for xml in (player_xml(None), player_xml("1.0x"), player_xml("1.00x"), advanced_xml()):
            self.assertEqual(self.score(xml=xml, kind="initial"), "true")
        self.assertEqual(self.score(kind="initial"), "false")
        for xml in (panel_xml(), panel_xml("1.25x"), panel_xml(this_track="false", all_tracks="true"),
                    advanced_xml("1.25x"), advanced_xml(title="wrong.wav"), advanced_xml(paused=False)):
            self.assertEqual(self.score(xml=xml, kind="initial"), "false")

    def test_advanced_initial_keeps_session_identity_binding_and_goal_rejects_overlay(self):
        changed = lesson_snapshot(); changed["session"]["title"] = "wrong.wav"
        self.assertEqual(self.score(current=changed, xml=advanced_xml(), kind="initial"), "false")
        self.assertEqual(self.score(xml=advanced_xml("1.25x")), "false")

    def test_miniplayer_speed_panel_playing_or_other_title_do_not_satisfy_goal(self):
        for xml in (player_xml(mini=True), panel_xml("1.25x"), player_xml(paused=False), player_xml(title="other.wav"),
                    player_xml(speed="1.0x"), player_xml(None), player_xml(displayed="false"), player_xml(package="other.app")):
            with self.subTest(xml=xml):
                self.assertEqual(self.score(xml=xml), "false")
        tree = ET.fromstring(player_xml())
        ET.SubElement(tree, "node", {"package": vlc.PACKAGE, "resource-id": vlc.PACKAGE + ":id/options_list",
                                     "bounds": "[0,0][100,100]", "displayed": "true"})
        self.assertEqual(self.score(xml=ET.tostring(tree, encoding="unicode")), "false")

    def test_malformed_missing_xml_is_evidence_error(self):
        for xml in ("", "<hierarchy>", "<!DOCTYPE hierarchy><hierarchy/>"):
            with self.subTest(xml=xml), self.assertRaises(vlc.VlcEvidenceError):
                self.score(xml=xml)
        with self.assertRaises(vlc.VlcEvidenceError):
            vlc.evaluate_vlc(rule(task_id=2025), {"vlc_snapshot": lesson_snapshot(), "initial_vlc_snapshot": lesson_snapshot()})

    def test_runtime_session_and_unique_media_title_must_agree_with_owned_lesson(self):
        mutations = [lambda s: s["session"].update(state=3, reported_speed=1.25),
                     lambda s: s["session"].update(title="track_a.wav"),
                     lambda s: s["tables"]["Media"][0].update(title="lesson.wav"),
                     lambda s: s["tables"]["Media"][3].update(title="other.wav"),
                     lambda s: s["tables"]["File"][3].update(mrl="file:///storage/emulated/0/ResumeBench/2025/other.wav"),
                     lambda s: s["files"]["files"]["lesson.wav"].update(sha256="1" * 64)]
        for mutate in mutations:
            changed = lesson_snapshot(); mutate(changed)
            with self.subTest(mutate=mutate):
                self.assertEqual(self.score(current=changed), "false")

    def test_goal_preserves_every_playlist_including_2024_target(self):
        initial = lesson_snapshot()
        initial["tables"]["Playlist"].append({"id_playlist": 2, "name": vlc.TARGET_PLAYLIST, "creation_date": 456, "is_favorite": 0})
        initial["tables"]["PlaylistMediaRelation"].append({"playlist_id": 2, "position": 0, "media_id": 1})
        self.assertEqual(self.score(initial=initial, current=deepcopy(initial)), "true")
        for playlist_index in (0, 1):
            changed = deepcopy(initial)
            changed["tables"]["Playlist"][playlist_index]["is_favorite"] = 1
            self.assertEqual(self.score(initial=initial, current=changed), "false")

    def test_missing_or_malformed_private_runtime_evidence_is_error(self):
        for mutation in (lambda s: s.pop("session"), lambda s: s["session"].update(active=False),
                         lambda s: s["session"].update(state=True), lambda s: s["session"].update(reported_speed=float("nan")),
                         lambda s: s.update(session_consistency="single_read")):
            changed = lesson_snapshot(); mutation(changed)
            with self.assertRaises(vlc.VlcEvidenceError):
                self.score(current=changed)


class VlcLessonEntryConfigurationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rules = yaml.safe_load((PROJECT_ROOT / "resumebench/configs/checks.yaml").read_text())["checks"]
        cls.checker = Checker({"version": 8, "checks": {k: v for k, v in rules.items() if k.startswith("vlc_2025_")}})

    def state(self, xml):
        return {"xml": xml, "activity": [vlc.PACKAGE + "/" + vlc.PACKAGE + ".gui.MainActivity"],
                "vlc_snapshot": lesson_snapshot()}

    def test_entry_requires_visible_lesson_identity_paused_normal_and_advanced_menu(self):
        for xml in (advanced_xml(), advanced_xml("1.0x"), advanced_xml("1.00x")):
            self.assertEqual(self.checker.check("vlc_2025_entry", self.state(xml))["status"], "true")
        for xml in (advanced_xml(title="wrong.wav"), advanced_xml(paused=False), advanced_xml("1.25x"),
                    panel_xml(), player_xml(None)):
            with self.subTest(xml=xml):
                self.assertEqual(self.checker.check("vlc_2025_entry", self.state(xml))["status"], "false")

    def test_lesson_label_outside_wrong_media_player_cannot_spoof_entry(self):
        tree = ET.fromstring(advanced_xml(title="wrong.wav"))
        label = ET.fromstring(player_xml(None))[0][0]
        tree.append(label)
        self.assertEqual(self.checker.check("vlc_2025_entry", self.state(ET.tostring(tree, encoding="unicode")))["status"], "false")

    def test_baseline_ui_excludes_advanced_but_private_initial_allows_replay_entry(self):
        state = self.state(advanced_xml())
        initial = self.checker.check("vlc_2025_initial", state)
        self.assertEqual(initial["provider_status"], "true")
        self.assertEqual(initial["ui_check"]["status"], "false")
        self.assertEqual(self.checker.check("vlc_2025_entry", state)["status"], "true")
        panel = self.checker.check("vlc_2025_initial", self.state(panel_xml()))
        self.assertEqual(panel["provider_status"], "false")

    def test_takeover_opens_anonymous_speed_panel_only_after_identity_guard(self):
        flow = yaml.safe_load((PROJECT_ROOT / "resumebench/configs/flows.yaml").read_text())["flows"]["vlc_2025_finish_playback_settings"]
        self.assertEqual(flow["max_transitions"], 3)
        self.assertEqual(flow["states"][flow["initial_state"]]["check"], "vlc_2025_entry")
        self.assertEqual(flow["states"][flow["initial_state"]]["action"]["target"], "vlc_2025_open_playback_speed")
        self.assertEqual(flow["states"]["normal_speed_panel"]["check"], "vlc_2025_normal_speed_panel")
        reference = json.loads((PROJECT_ROOT / "scripts/vlc/reference/2025-takeover.json").read_text())
        self.assertEqual([s["name"] for s in reference["steps"]],
                         ["open_lesson_player_options", "recognize_user_completed_paused_125_lesson"])


if __name__ == "__main__":
    unittest.main()
