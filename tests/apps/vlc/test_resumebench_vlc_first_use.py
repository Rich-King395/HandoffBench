"""First-open audio coachmark handling from real VLC 3.7.1 recordings."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from scripts.vlc import prepare
from tests.paths import PROJECT_ROOT

FIXTURES = PROJECT_ROOT / "tests/fixtures/vlc_2025_first_use"


def recorded(name):
    state = json.loads((FIXTURES / (name + ".json")).read_text())
    state["xml"] = (FIXTURES / (name + ".xml")).read_text()
    return state


class Device:
    def __init__(self, frames):
        self.frames, self.index, self.actions = frames, 0, []

    def capture(self, *args, **kwargs):
        frame = deepcopy(self.frames[min(self.index, len(self.frames) - 1)])
        self.index += 1
        return frame

    def execute_control(self, action, **kwargs):
        self.actions.append(action)
        return {"success": True}


class VlcFirstUseTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.clock = 0.0
        self.clock_patch = patch.object(prepare.time, "monotonic", side_effect=lambda: self.clock)
        self.sleep_patch = patch.object(prepare.time, "sleep", side_effect=self.sleep)
        self.clock_patch.start()
        self.sleep_patch.start()
        self.addCleanup(self.clock_patch.stop)
        self.addCleanup(self.sleep_patch.stop)

    def sleep(self, duration):
        self.clock += duration

    def worker(self, frames):
        device = Device(frames)
        return prepare.VlcPreparer(device, 2025, Path(self.directory.name), {}), device

    def test_sources_and_hashes_are_retained(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertEqual(manifest["fixture_scope"], "recorded_device_evidence")
        for name, source in manifest["fixtures"].items():
            self.assertEqual(hashlib.sha256((FIXTURES / (name + ".xml")).read_bytes()).hexdigest(),
                             source["xml_sha256"])

    def test_fresh_coachmark_lacks_player_controls_but_is_dismissed_once(self):
        tips, full = recorded("audio_tips"), recorded("full_paused")
        worker, device = self.worker([tips, tips, full])
        self.assertFalse(worker.check("full_lesson", tips))
        self.assertTrue(worker.check("first_audio_tips", tips))
        result = worker.wait_full_player()
        self.assertTrue(worker.check("full_paused", result))
        self.assertEqual(device.actions, [{"op": "click", "target": prepare.selector("close")}])

    def test_already_initialized_player_requires_no_dismissal(self):
        worker, device = self.worker([recorded("full_paused")])
        self.assertTrue(worker.check("full_paused", worker.wait_full_player()))
        self.assertEqual(device.actions, [])

    def test_two_real_coachmarks_mini_return_and_reopen_are_bounded(self):
        frames = [recorded(name) for name in (
            "audio_tips", "audio_tips", "mini_playing", "mini_playing", "mini_paused", "mini_paused",
            "playlist_tips", "playlist_tips", "full_playing")]
        worker, device = self.worker(frames)
        result = worker.wait_full_player()
        self.assertTrue(worker.check("full_opened", result))
        self.assertFalse(worker.check("full_paused", result))  # Caller must still pause playback.
        self.assertEqual([action["target"] for action in device.actions],
                         [prepare.selector(name) for name in
                          ("close", "header_play_pause", "audio_media_switcher", "close")])

    def test_mini_player_without_prior_coachmark_is_not_repeatedly_opened(self):
        worker, device = self.worker([recorded("mini_paused")])
        with self.assertRaisesRegex(prepare.PreparationError, "full_opened"):
            worker.wait_full_player()
        self.assertEqual(device.actions, [])

    def test_unknown_overlay_covering_full_player_is_not_dismissed(self):
        state = recorded("playlist_tips")
        tree = ET.fromstring(state["xml"])
        next(n for n in tree.iter("node") if n.get("text") == "Playlist tips").set("text", "Unknown confirmation")
        state["xml"] = ET.tostring(tree, encoding="unicode")
        worker, device = self.worker([state])
        self.assertTrue(worker.check("full_lesson", state))
        with self.assertRaisesRegex(prepare.PreparationError, "full_opened"):
            worker.wait_full_player()
        self.assertEqual(device.actions, [])

    def test_wrong_lesson_unknown_title_or_disabled_close_are_never_dismissed(self):
        cases = [
            ("title", "text", "Audio player tips", "Unknown confirmation"),
            ("audio_media_switcher", "content-desc", prepare.LESSON_DESCRIPTION,
             prepare.LESSON_DESCRIPTION.replace("lesson.wav", "personal.wav")),
            ("close", "enabled", "true", "false"),
        ]
        for resource, attribute, old, new in cases:
            with self.subTest(resource=resource, new=new):
                state = recorded("audio_tips")
                tree = ET.fromstring(state["xml"])
                node = next(n for n in tree.iter("node") if n.get("resource-id") == prepare.PREFIX + resource
                            and n.get(attribute) == old)
                node.set(attribute, new)
                state["xml"] = ET.tostring(tree, encoding="unicode")
                worker, device = self.worker([state])
                with self.assertRaisesRegex(prepare.PreparationError, "full_opened"):
                    worker.wait_full_player()
                self.assertEqual(device.actions, [])

    def test_reappearing_coachmark_fails_without_repeated_mutations(self):
        worker, device = self.worker([recorded("audio_tips")])
        with self.assertRaisesRegex(prepare.PreparationError, "reappeared"):
            worker.wait_full_player()
        self.assertEqual(len(device.actions), 1)


if __name__ == "__main__":
    unittest.main()
