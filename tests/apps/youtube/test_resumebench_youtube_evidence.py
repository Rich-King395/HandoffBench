"""YouTube session privacy, ambiguity and false-positive regression checks."""
from copy import deepcopy
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import youtube_evidence as yt


def record(*, package=yt.PACKAGE, state=2, speed=1.0, title=yt.TITLE, channel=yt.CHANNEL, active="true"):
    return f"""    YouTube playerlib {package}/YouTube playerlib (userId=0)
      ownerPid=1, ownerUid=10124, userId=0
      package={package}
      launchIntent=secret-intent
      active={active}
      state=PlaybackState {{state={state}, position=115531, buffered position=0, speed={speed}, updated=10472553, actions=8615, custom actions=[], active item id=-1, error=null}}
      metadata: size=6, description={title}, {channel}, {channel}
      queueTitle=private-queue, size=0
"""


def dump(*records):
    return "MEDIA SESSION SERVICE (dumpsys media_session)\nUser Records:\n" + "".join(records) + "Media session config:\n"


def project(raw):
    command = yt.SESSION_COMMAND.replace("dumpsys media_session |", "cat |", 1)
    result = subprocess.run(["sh", "-c", command], input=raw, text=True, capture_output=True, check=True)
    return result.stdout


def snapshot(task_id=2056, session=None):
    return {"source": yt.SOURCE, "package": yt.PACKAGE, "task_id": task_id, "status": "ok",
            "schema_version": 1, "app_version": yt.VERSION, "scope": yt.SCOPE, "consistency": yt.CONSISTENCY,
            "model_calls": 0, "attempts": 1,
            "session": session if session is not None else yt.parse_session_projection(project(dump(record())))}


def rule(task_id=2056, kind="goal"):
    return {"source": yt.SOURCE, "package": yt.PACKAGE, "task_id": task_id, "kind": kind}


def xml(*, watch=True, search=False, ad=False, displayed="true", playing=False):
    root = ET.Element("hierarchy")
    def node(resource, **attrs):
        return ET.SubElement(root, "node", {"resource-id": yt.PREFIX + resource, "package": yt.PACKAGE,
                             "bounds": "[0,0][100,100]", "displayed": displayed, **attrs})
    if watch:
        node("watch_player", **{"content-desc": "Video player"})
        node("watch_panel")
        node("player_control_play_pause_replay_button", **{"content-desc": "Pause video" if playing else "Play video"})
    if search:
        node("search_query", text=yt.QUERY)
    if ad:
        node("ad_skip_button", **{"content-desc": "Skip ad"})
    return ET.tostring(root, encoding="unicode")


class YoutubeProjectionTests(unittest.TestCase):
    def test_other_packages_account_and_queue_do_not_leave_device(self):
        raw = dump(record(package="other.player", title="secret song"), record())
        projected = project(raw)
        self.assertNotIn("secret", projected)
        self.assertNotIn("private-queue", projected)
        self.assertNotIn("other.player", projected)
        session = yt.parse_session_projection(projected)
        self.assertEqual(session["title"], yt.TITLE)
        self.assertEqual(session["channel"], "Blender")

    def test_missing_and_inactive_sessions_are_known_empty(self):
        self.assertIsNone(yt.parse_session_projection(project(dump())))
        self.assertIsNone(yt.parse_session_projection(project(dump(record(active="false")))))
        self.assertIsNone(yt.parse_session_projection(project(dump(record(package=yt.PACKAGE + ".spoof")))))

    def test_missing_service_truncation_duplicate_active_and_unknown_format_error(self):
        inputs = [project(""), project(dump(record(), record())),
                  project(dump(record())).replace("END_SESSION\n", ""),
                  project(dump(record())).replace("active=true", "active=true\nactive=true"),
                  project(dump(record())).replace("speed=1.0", "speed=NaN"),
                  project(dump(record())).replace(", Blender, Blender", ", Blender, someone")]
        for value in inputs:
            with self.subTest(value=value), self.assertRaises(yt.YoutubeReadError):
                yt.parse_session_projection(value)

    def test_unclear_speed_is_diagnostic(self):
        session = yt.parse_session_projection(project(dump(record(speed=0.0))))
        self.assertEqual(session["reported_speed"], 0.0)
        self.assertNotIn("configured_speed", session)

    def test_two_matching_reads_and_no_raw_output_in_snapshot(self):
        projected = project(dump(record()))
        result = subprocess.CompletedProcess([], 0, projected.encode(), b"")
        version = subprocess.CompletedProcess([], 0, (yt.VERSION + "\n").encode(), b"")
        with patch.object(yt.subprocess, "run", side_effect=[version, result, result]) as execute:
            actual = yt.read_youtube_snapshot("adb", "emulator-5556", 2056)
        self.assertEqual(actual["status"], "ok")
        self.assertEqual(execute.call_count, 3)
        self.assertNotIn("launchIntent", repr(actual))
        changed = subprocess.CompletedProcess([], 0, project(dump(record(state=3))).encode(), b"")
        with patch.object(yt.subprocess, "run", side_effect=[version] + [result, changed] * 3):
            self.assertEqual(yt.read_youtube_snapshot("adb", "emulator-5556", 2056)["reason"],
                             "youtube_session_changed_during_read")

    def test_command_failures_are_errors_without_raw_stderr(self):
        result = subprocess.CompletedProcess([], 1, b"", b"private adb failure")
        with patch.object(yt.subprocess, "run", return_value=result):
            actual = yt.read_youtube_snapshot("adb", "emulator-5556", 2056)
        self.assertEqual(actual["status"], "error")
        self.assertNotIn("private adb failure", repr(actual))

    def test_uncalibrated_installed_version_is_refused_before_media_read(self):
        with patch.object(yt.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, b"16.25.39\n", b"")) as execute:
            actual = yt.read_youtube_snapshot("adb", "emulator-5556", 2057)
        self.assertEqual(actual["reason"], "unsupported_youtube_app_version")
        self.assertEqual(execute.call_count, 1)


class YoutubeScoringTests(unittest.TestCase):
    def test_rule_rejects_unknown_kinds_packages_and_untyped_task_ids(self):
        for value in ({**rule(), "kind": []}, {**rule(), "task_id": True},
                      {**rule(), "package": "other.app"}, rule(2056, "checkpoint"),
                      {**rule(), "ui_check": " "}, {**rule(), "query": "arbitrary"}):
            with self.subTest(value=value), self.assertRaises(yt.YoutubeEvidenceError):
                yt.validate_youtube_rule(value)

    def test_exact_target_paused_in_real_watch_view(self):
        result = yt.evaluate_youtube(rule(), {"youtube_snapshot": snapshot(), "xml": xml()})
        self.assertEqual(result["status"], "true")

    def test_search_preview_wrong_title_channel_playing_ad_and_hidden_are_not_success(self):
        for kind in ("search", "mini", "title", "channel", "playing", "ad", "hidden"):
            value = snapshot()
            page = xml()
            if kind in ("title", "channel"):
                value["session"][kind] = "Other"
            if kind == "playing":
                value["session"]["state"] = 3
            if kind == "search":
                page = xml(search=True)
            if kind == "mini":
                page = xml(watch=False)
            if kind == "ad":
                page = xml(ad=True)
            if kind == "hidden":
                page = xml(displayed="false")
            with self.subTest(kind=kind):
                self.assertEqual(yt.evaluate_youtube(rule(), {"youtube_snapshot": value, "xml": page})["status"], "false")

    def test_initial_requires_no_active_session(self):
        value = snapshot()
        self.assertEqual(yt.evaluate_youtube(rule(kind="initial"), {"youtube_snapshot": value, "xml": xml(watch=False)})["status"], "false")
        value["session"] = None
        self.assertEqual(yt.evaluate_youtube(rule(kind="initial"), {"youtube_snapshot": value, "xml": xml(watch=False)})["status"], "true")

    def test_missing_malformed_or_wrong_task_evidence_errors(self):
        for state in ({}, {"youtube_snapshot": snapshot(2057), "xml": xml()},
                      {"youtube_snapshot": snapshot(), "xml": "<hierarchy>"},
                      {"youtube_snapshot": {**snapshot(), "consistency": "single_read"}, "xml": xml()}):
            with self.subTest(state=state), self.assertRaises(yt.YoutubeEvidenceError):
                yt.evaluate_youtube(rule(), state)

    def test_calibrated_speed_requires_correct_paused_video_and_full_watch_page(self):
        current = snapshot(2057)
        state = {"youtube_snapshot": current, "xml": xml()}
        self.assertEqual(yt.evaluate_youtube(rule(2057, "initial"), state)["status"], "true")
        self.assertEqual(yt.evaluate_youtube(rule(2057), state)["status"], "false")
        current["session"]["reported_speed"] = 1.5
        self.assertEqual(yt.evaluate_youtube(rule(2057), state)["status"], "true")
        self.assertEqual(yt.evaluate_youtube(rule(2057, "initial"), state)["status"], "false")
        for mutation in (lambda d: d["session"].update(title="wrong upload"),
                         lambda d: d["session"].update(state=3),
                         lambda d: d["session"].update(reported_speed=0),
                         lambda d: d["session"].update(reported_speed=1.0)):
            changed = deepcopy(current)
            mutation(changed)
            self.assertEqual(yt.evaluate_youtube(rule(2057), {"youtube_snapshot": changed, "xml": xml()})["status"], "false")

    def test_checkpoint_slider_alone_cannot_spoof_video_identity_or_paused_speed(self):
        current = snapshot(2057)
        current["session"]["reported_speed"] = 1.5
        panel = '<hierarchy><node package="' + yt.PACKAGE + '" resource-id="' + yt.PREFIX + 'slider_seek_bar" content-desc="1.50x" bounds="[0,0][500,100]" /></hierarchy>'
        self.assertEqual(yt.evaluate_youtube(rule(2057, "checkpoint"), {"youtube_snapshot": current, "xml": panel})["status"], "true")
        self.assertEqual(yt.evaluate_youtube(rule(2057), {"youtube_snapshot": current, "xml": panel})["status"], "false")
        for key, value in (("channel", "other"), ("title", "other"), ("state", 3), ("reported_speed", 1.0)):
            changed = deepcopy(current)
            changed["session"][key] = value
            self.assertEqual(yt.evaluate_youtube(rule(2057, "checkpoint"), {"youtube_snapshot": changed, "xml": panel})["status"], "false")


if __name__ == "__main__":
    unittest.main()
