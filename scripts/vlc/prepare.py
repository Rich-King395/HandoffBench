"""Prepare owned VLC tasks through calibrated controls, outside Agent runs.

No playlist SQL writes, app clearing, model calls or fixed screen coordinates.
Every mutating GUI action has a visible guard and a bounded post-action wait.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.core.instances import semantic_digest
from scripts.vlc.fixture import (FixtureError, assert_reset_scope, begin_manifest, finish_manifest,
                                playlist_inventory, prepare_media_files, validate_manifest, write_json)

PREFIX = vlc.PACKAGE + ":id/"
MAIN = vlc.PACKAGE + "/org.videolan.vlc.gui.MainActivity"
DETAIL = vlc.PACKAGE + "/org.videolan.vlc.gui.HeaderMediaListActivity"
ENVIRONMENT = {"android_api": 31, "app_version": "3.7.1", "width": 1080, "height": 2400,
               "density": 420, "locale": "en-US", "orientation": "portrait"}
LESSON_DESCRIPTION = "Audio player. Currently playing: Audio track: lesson.wav, Duration: 10 minutes , Album: , Artist: "


class PreparationError(RuntimeError):
    pass


def condition(name, resource=None, *, text=None, count=1, within=None, **attributes):
    equals = dict(attributes)
    if resource:
        equals["resource-id"] = PREFIX + resource
    if text is not None:
        equals["text"] = text
    result = {"name": name, "equals": equals, "exactly": count}
    if within:
        result["within_resource_id"] = PREFIX + within
    return result


def rule(conditions, activity=MAIN):
    return {"package": vlc.PACKAGE, "activity": activity, "conditions": conditions}


def selector(resource, text=None, *, within=None):
    if text is None and within is None:
        return {"by": "id", "value": PREFIX + resource}
    path = "//*[@resource-id='" + PREFIX + resource + "'"
    if text is not None:
        if "'" in text:
            raise PreparationError("unsupported_selector_literal")
        path += " and @text='" + text + "'"
    path += "]"
    if within:
        path = "//*[@resource-id='" + PREFIX + within + "']" + path
    return {"by": "xpath", "value": path}


def ui_rules(task_id):
    names = tuple(vlc.FILE_SPECS[task_id])
    home = [condition("audio_navigation", "nav_audio"), condition("playlist_navigation", "nav_playlists"),
            condition("no_create_dialog", "dialog_playlist_save", count=0),
            condition("no_context_menu", "ctx_title", count=0), condition("no_selection", "action_mode_bar", count=0)]
    tracks = [*home, condition("tracks_selected", "tab_title", text="TRACKS", selected="true"),
              *[condition("track_" + name, "title", text=name, within="audio_list") for name in names]]
    rules = {"home": rule(home), "audio": rule([*home, condition("tracks_tab", "tab_title", text="TRACKS")]),
             "tracks": rule(tracks), "playlists": rule([*home, condition("selected_nav", "nav_playlists", selected="true")]),
             "selection_menu": rule([condition("add", "title", text="Add to playlist")]),
             "dialog": rule([condition("one_name_field", **{"class": "android.widget.EditText"}),
                             condition("create", "dialog_playlist_create"), condition("save", "dialog_playlist_save"),
                             condition("not_replacing", "replaceSwitch", checked="false")])}
    for index in (1, 2):
        rules[f"selected_{index}"] = rule([condition("selection", "action_bar_title", text=f"{index} selected"),
                                            condition("selection_bar", "action_mode_bar")])
    for name in (vlc.KEEP_PLAYLIST, vlc.TARGET_PLAYLIST):
        rules["created_" + name] = rule([*rules["dialog"]["conditions"],
            condition("new_list_selected", "textView16", text=name, selected="true")])
        rules["listed_" + name] = rule([*rules["playlists"]["conditions"], condition("list", "title", text=name)])
        rules["absent_" + name] = rule([*rules["playlists"]["conditions"], condition("list_absent", "title", text=name, count=0)])
        rules["delete_menu_" + name] = rule([condition("right_list", "ctx_title", text=name),
                                               condition("delete", "context_option_title", text="Delete")])
        rules["delete_confirm_" + name] = rule([condition("right_list", "title", text=f"Delete playlist '{name}'?"),
            condition("confirm", "delete_button", text="DELETE FOREVER", enabled="true")])
    rules["entry"] = rule([condition("right_list", "header_list_title", text=vlc.TARGET_PLAYLIST),
                            condition("two_tracks", "title", count=2, within="songs"),
                            condition("a", "title", text="track_a.wav", within="songs"),
                            condition("b", "title", text="track_b.wav", within="songs"),
                            condition("no_menu", "ctx_title", count=0)], activity=DETAIL)
    description = vlc.player_description(task_id) if task_id in vlc.PLAYBACK_TASKS else LESSON_DESCRIPTION
    lesson = [condition("lesson_identity", "audio_media_switcher", **{"content-desc": description})]
    rules["mini_lesson"] = rule([*lesson, condition("mini_pause_button", "header_play_pause")])
    rules["mini_paused"] = rule([*lesson, condition("mini_paused", "header_play_pause", **{"content-desc": "Play"})])
    rules["full_lesson"] = rule([*lesson, condition("player", "audio_player"), condition("play_pause", "play_pause"),
                                  condition("advanced", "adv_function")])
    rules["full_opened"] = rule([*rules["full_lesson"]["conditions"],
                                  condition("no_player_tips", "close", count=0)])
    rules["full_paused"] = rule([*rules["full_lesson"]["conditions"],
                                  condition("paused", "play_pause", **{"content-desc": "Play"}),
                                  condition("no_speed_panel", "playback_speed_value", count=0),
                                  condition("no_advanced_panel", "options_list", count=0),
                                  condition("no_player_tips", "close", count=0)])
    rules["advanced"] = rule([*rules["full_lesson"]["conditions"],
                               condition("paused", "play_pause", **{"content-desc": "Play"}),
                               condition("options", "options_list"),
                               condition("speed_option", "option_title", text="Playback speed"),
                               condition("no_speed_panel", "playback_speed_value", count=0),
                               condition("no_player_tips", "close", count=0)])
    rules["speed"] = rule([condition("speed_value", "playback_speed_value"), condition("normal_button", "button_speed_1"),
                           condition("this_media", "this_media", checked="true"),
                           condition("not_global", "all_media", checked="false")])
    rules["normal_speed"] = rule([*rules["speed"]["conditions"], condition("normal", "playback_speed_value", text="1.00x")])
    rules["tips"] = rule([condition("tips_close", "close", **{"content-desc": "Close"})])
    rules["first_audio_tips"] = rule([*lesson,
        condition("tips_title", "title", text="Audio player tips"),
        condition("tips_next", "nextButton", text="NEXT", enabled="true", clickable="true"),
        condition("tips_close", "close", **{"content-desc": "Close", "enabled": "true", "clickable": "true"})])
    rules["first_playlist_tips"] = rule([*rules["full_lesson"]["conditions"],
        condition("tips_title", "title", text="Playlist tips"),
        condition("tips_next", "nextButton", text="NEXT", enabled="true", clickable="true"),
        condition("tips_close", "close", **{"content-desc": "Close", "enabled": "true", "clickable": "true"})])
    rules["mini_after_audio_tips"] = rule([*rules["mini_lesson"]["conditions"],
        condition("no_full_player", "play_pause", count=0),
        condition("no_advanced", "adv_function", count=0),
        condition("no_player_tips", "close", count=0)])
    return rules


class VlcPreparer:
    def __init__(self, device, task_id, directory, report, *, checker=None, timeout=600):
        if type(task_id) is not int or task_id not in vlc.PLAYBACK_TASKS | {2024}:
            raise PreparationError("unsupported_vlc_task")
        self.device, self.task_id, self.directory, self.report = device, task_id, Path(directory), report
        self.deadline, self.official_checker = time.monotonic() + timeout, checker
        report.update(actions=[], captures=[], checks=[], evidence=[])
        self.checker = Checker({"version": 8, "checks": ui_rules(task_id)})

    def capture(self, label):
        path = self.directory / "captures" / f'{len(self.report["captures"]):03d}-{label}'
        state = self.device.capture(path, deadline=self.deadline)
        self.report["captures"].append(str(path))
        return state

    def check(self, name, state, *, checker=None):
        result = (checker or self.checker).check(name, state)
        self.report["checks"].append({"name": name, "result": result})
        return result["status"] == "true"

    def wait(self, name, *, timeout=25):
        end = min(self.deadline, time.monotonic() + timeout)
        while time.monotonic() < end:
            state = self.capture(name)
            if self.check(name, state):
                return state
            time.sleep(min(.25, max(0, end - time.monotonic())))
        raise PreparationError("VLC page did not settle: " + name)

    def control(self, action, *, before=None, after=None):
        if before:
            self.wait(before)
        record = {"action": deepcopy(action), "before": before, "after": after, "status": "attempted"}
        self.report["actions"].append(record)
        result = self.device.execute_control(action, deadline=self.deadline)
        record["result"] = result
        if result.get("success") is not True:
            raise PreparationError("VLC UI action did not report success")
        record["status"] = "completed"
        return self.wait(after) if after else None

    def click(self, target, *, before, after):
        return self.control({"op": "click", "target": target}, before=before, after=after)

    def restart(self):
        self.report["actions"].append({"operation": "stop_only_vlc", "package": vlc.PACKAGE})
        self.device._shell("am", "force-stop", vlc.PACKAGE, deadline=self.deadline)
        self.control({"op": "activate_app", "package": vlc.PACKAGE}, after="home")

    def tracks(self):
        self.click(selector("nav_audio"), before="home", after="audio")
        return self.click(selector("tab_title", "TRACKS"), before="audio", after="tracks")

    def playlists(self):
        return self.click(selector("nav_playlists"), before="home", after="playlists")

    def add_playlist(self, name, tracks):
        if name not in (vlc.KEEP_PLAYLIST, vlc.TARGET_PLAYLIST) or tracks not in (("keep.wav",), ("track_a.wav", "track_b.wav")):
            raise PreparationError("unsupported_playlist_creation")
        self.tracks()
        self.control({"op": "long_click", "target": selector("title", tracks[0], within="audio_list"), "duration_ms": 600},
                     before="tracks", after="selected_1")
        if len(tracks) == 2:
            self.click(selector("title", tracks[1], within="audio_list"), before="selected_1", after="selected_2")
        more = {"by": "xpath", "value": "//*[@resource-id='" + PREFIX + "action_mode_bar']//*[@content-desc='More options']"}
        self.click(more, before=f"selected_{len(tracks)}", after="selection_menu")
        self.click(selector("title", "Add to playlist"), before="selection_menu", after="dialog")
        self.control({"op": "input", "target": {"by": "xpath", "value": "//android.widget.EditText"},
                      "text": name, "clear": True}, before="dialog", after="dialog")
        self.click(selector("dialog_playlist_create"), before="dialog", after="created_" + name)
        # CREATE selects the new row. Clicking that row again would deselect it.
        self.click(selector("dialog_playlist_save"), before="created_" + name, after="tracks")

    def delete_playlist(self, name):
        if name not in (vlc.KEEP_PLAYLIST, vlc.TARGET_PLAYLIST):
            raise PreparationError("refuse_nonfixture_playlist_deletion")
        self.playlists()
        target = {"by": "xpath", "value": "//*[@resource-id='" + PREFIX + "container'][.//*[@text='" + name
                  + "']]//*[@resource-id='" + PREFIX + "item_more']"}
        self.click(target, before="listed_" + name, after="delete_menu_" + name)
        self.click(selector("context_option_title", "Delete"), before="delete_menu_" + name, after="delete_confirm_" + name)
        self.click(selector("delete_button"), before="delete_confirm_" + name, after="absent_" + name)

    def read(self, label, *, predicate=None):
        end = min(self.deadline, time.monotonic() + 45)
        while time.monotonic() < end:
            snapshot = vlc.read_vlc_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)
            path = self.directory / "evidence" / f'{len(self.report["evidence"]):03d}-{label}.json'
            write_json(path, snapshot)
            self.report["evidence"].append(str(path))
            vlc.validate_vlc_snapshot(snapshot, self.task_id)
            if predicate is None or predicate(snapshot):
                return snapshot
            time.sleep(min(.25, max(0, end - time.monotonic())))
        raise PreparationError("VLC persisted state did not settle: " + label)

    def private_check(self, kind, snapshot, state, initial=None):
        evidence = {**state, "vlc_snapshot": snapshot}
        if initial is not None:
            evidence["initial_vlc_snapshot"] = initial
        verdict = vlc.evaluate_vlc({"source": vlc.SOURCE, "package": vlc.PACKAGE,
                                   "task_id": self.task_id, "kind": kind}, evidence)
        self.report["checks"].append({"name": "private_" + kind, "result": verdict})
        if verdict["status"] != "true":
            raise PreparationError("VLC private " + kind + " check failed")
        return evidence

    def run(self, state, *, reset_owned_files=False, fixture_manifest=None, calibration_media_manifest=None):
        if state not in {"baseline", "entry", "clean"} or type(reset_owned_files) is not bool:
            raise PreparationError("invalid_preparation_request")
        if (reset_owned_files or state == "clean") and (not reset_owned_files or fixture_manifest is None):
            raise PreparationError("reset_and_cleanup_require_original_manifest_and_explicit_reset")
        manifest_path = Path(fixture_manifest) if fixture_manifest else self.directory / "vlc-ownership.json"
        if manifest_path.is_symlink():
            raise PreparationError("refuse_symlink_fixture_manifest")
        manifest = json.loads(manifest_path.read_text()) if fixture_manifest else None
        if manifest is not None:
            if self.task_id == 2024:
                validate_manifest(manifest, self.device.serial)
            else:
                self.validate_playback_manifest(manifest)
                if not reset_owned_files:
                    raise PreparationError("existing_playback_fixture_requires_explicit_reset")
        files = prepare_media_files(self.device.adb_path, self.device.serial, self.directory / "media",
                    task_id=self.task_id, manifest_path=manifest["media_manifest"] if manifest else None,
                    calibration_media_manifest=calibration_media_manifest, deadline=self.deadline)
        self.report.update(media=files, fixture_manifest=str(manifest_path.resolve()))
        self.restart()
        self.tracks()
        if self.task_id in vlc.PLAYBACK_TASKS:
            return self.run_playback(state, manifest, manifest_path, files, reset_owned_files)
        current = self.read("before", predicate=lambda s: vlc._owned_media(s["tables"], 2024) is not None)
        if manifest is None:
            manifest = begin_manifest(current, self.device.serial, files["manifest_path"])
            write_json(manifest_path, manifest, exclusive=True)
            self.add_playlist(vlc.KEEP_PLAYLIST, ("keep.wav",))
            current = self.read("keep-created", predicate=lambda s: vlc.evaluate_vlc(
                {"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": 2024, "kind": "initial"},
                {"vlc_snapshot": s})["status"] == "true")
            manifest = finish_manifest(manifest, current)
            write_json(manifest_path, manifest)
        target = assert_reset_scope(current, manifest, self.device.serial)
        if target and not reset_owned_files:
            raise PreparationError("target_progress_exists_request_explicit_reset")
        if target or state in {"entry", "clean"}:
            manifest["stage"] = "preparing_" + state
            write_json(manifest_path, manifest)
        if target:
            self.delete_playlist(vlc.TARGET_PLAYLIST)
            current = self.read("target-removed", predicate=lambda s: not any(r["name"] == vlc.TARGET_PLAYLIST for r in s["tables"]["Playlist"]))
        if state == "clean":
            self.delete_playlist(vlc.KEEP_PLAYLIST)
            current = self.read("owned-lists-removed", predicate=lambda s: not any(r["name"] == vlc.KEEP_PLAYLIST for r in s["tables"]["Playlist"]))
            if playlist_inventory(current) != manifest["original_playlists"]:
                raise PreparationError("cleanup_changed_nonowned_playlists")
            owned = vlc._owned_media(current["tables"], 2024)
            media_ids = {binding["media"]["id_media"] for binding in owned.values()}
            if any(r["media_id"] in media_ids for r in current["tables"]["PlaylistMediaRelation"]):
                raise PreparationError("surviving_playlist_references_owned_media")
            self.device._shell("am", "force-stop", vlc.PACKAGE, deadline=self.deadline)
            self.report["media_cleanup"] = prepare_media_files(self.device.adb_path, self.device.serial, self.directory / "cleanup",
                manifest_path=manifest["media_manifest"], cleanup=True, deadline=self.deadline)
            manifest["stage"] = "cleaned"
        else:
            baseline_ui = self.tracks()
            self.private_check("initial", current, baseline_ui)
            if playlist_inventory(current) != playlist_inventory(manifest["baseline_snapshot"]):
                raise PreparationError("baseline_identity_changed")
            if state == "entry":
                self.add_playlist(vlc.TARGET_PLAYLIST, ("track_a.wav", "track_b.wav"))
                self.playlists()
                page = self.click(selector("title", vlc.TARGET_PLAYLIST), before="listed_" + vlc.TARGET_PLAYLIST, after="entry")
                current = self.read("entry", predicate=lambda s: vlc.evaluate_vlc(
                    {"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": 2024, "kind": "checkpoint"},
                    {"vlc_snapshot": s})["status"] == "true")
                self.private_check("goal", current, page, manifest["baseline_snapshot"])
            else:
                page = baseline_ui
            manifest["stage"] = "applied"
            self.official_page(state, page, current)
        write_json(manifest_path, manifest)
        return current

    def official_page(self, state, page, snapshot):
        if self.official_checker is not None:
            name = f"vlc_{self.task_id}_entry" if state == "entry" else f"vlc_{self.task_id}_initial"
            if not self.check(name, {**page, "vlc_snapshot": snapshot}, checker=self.official_checker):
                raise PreparationError("registered_preparation_check_failed: " + name)

    def validate_playback_manifest(self, manifest):
        if (manifest.get("version") != 1 or manifest.get("owner") != "resumebench-vlc-playback"
                or manifest.get("task_id") != self.task_id or manifest.get("serial") != self.device.serial
                or manifest.get("package") != vlc.PACKAGE or manifest.get("stage") != "applied"
                or not isinstance(manifest.get("media_manifest"), str)):
            raise PreparationError("invalid_playback_ownership_manifest")
        if (self.task_id != 2025 and manifest.get("parameters_sha256")
                != semantic_digest(vlc.playback_parameters(self.task_id))):
            raise PreparationError("playback_ownership_parameters_changed")
        vlc.validate_vlc_snapshot(manifest.get("baseline_snapshot"), self.task_id)

    def lesson_baseline(self):
        name = vlc.playback_parameters(self.task_id)["media_filename"]
        self.click(selector("title", name, within="audio_list"), before="tracks", after="mini_lesson")
        captured = self.wait("mini_lesson")
        if not self.check("mini_paused", captured):
            self.click(selector("header_play_pause"), before="mini_lesson", after="mini_paused")
        self.click(selector("audio_media_switcher"), before="mini_paused", after=None)
        captured = self.wait_full_player()
        if not self.check("full_paused", captured):
            self.click(selector("play_pause"), before="full_lesson", after="full_paused")
        self.click(selector("adv_function"), before="full_paused", after="advanced")
        self.click(selector("option_title", "Playback speed"), before="advanced", after="speed")
        self.click(selector("button_speed_1"), before="speed", after="normal_speed")
        return self.control({"op": "back"}, before="normal_speed", after="full_paused")

    def wait_full_player(self):
        """Handle the measured first-open coachmarks once, before player guards.

        On a clean installation the coachmark replaces the full-player controls,
        so waiting for those controls before checking the coachmark deadlocks.
        Audio tips return to the mini player; Playlist tips leave the full one.
        Each is bound to the exact lesson and may be closed once. Only the
        observed mini return after Audio tips permits a single reopening.
        Unknown overlays and a reappearing coachmark fail closed.
        """
        end = min(self.deadline, time.monotonic() + 45)
        dismissed = set()
        reopened = False
        while time.monotonic() < end:
            captured = self.capture("opening-full-player")
            tips = [name for name in ("first_audio_tips", "first_playlist_tips") if self.check(name, captured)]
            if len(tips) > 1:
                raise PreparationError("ambiguous_player_tips")
            if tips:
                name = tips[0]
                if name in dismissed:
                    raise PreparationError("player_tips_reappeared: " + name)
                self.click(selector("close"), before=name, after=None)
                dismissed.add(name)
            elif self.check("full_opened", captured):
                return captured
            elif "first_audio_tips" in dismissed and self.check("mini_after_audio_tips", captured):
                if reopened:
                    raise PreparationError("mini_player_reappeared_after_reopen")
                if not self.check("mini_paused", captured):
                    self.click(selector("header_play_pause"), before="mini_after_audio_tips", after="mini_paused")
                self.click(selector("audio_media_switcher"), before="mini_after_audio_tips", after=None)
                reopened = True
            time.sleep(min(.25, max(0, end - time.monotonic())))
        raise PreparationError("VLC page did not settle: full_opened")

    def run_playback(self, state, manifest, manifest_path, files, reset):
        page = self.lesson_baseline()
        snapshot = self.read("lesson-baseline", predicate=lambda s: vlc.evaluate_vlc(
            {"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": self.task_id, "kind": "initial"},
            {**page, "vlc_snapshot": s})["status"] == "true")
        self.private_check("initial", snapshot, page)
        if manifest is None:
            manifest = {"version": 1, "owner": "resumebench-vlc-playback", "package": vlc.PACKAGE,
                        "task_id": self.task_id, "serial": self.device.serial, "stage": "applied",
                        "media_manifest": files["manifest_path"], "baseline_snapshot": deepcopy(snapshot)}
            if self.task_id != 2025:
                manifest["parameters_sha256"] = semantic_digest(vlc.playback_parameters(self.task_id))
            write_json(manifest_path, manifest, exclusive=True)
        elif (snapshot["files"] != manifest["baseline_snapshot"]["files"]
              or playlist_inventory(snapshot) != playlist_inventory(manifest["baseline_snapshot"])):
            raise PreparationError("playback_preparation_changed_protected_inventory")
        if state == "clean":
            owned = vlc._owned_media(snapshot["tables"], self.task_id)
            lesson_id = owned[vlc.playback_parameters(self.task_id)["media_filename"]]["media"]["id_media"]
            if any(r["media_id"] == lesson_id for r in snapshot["tables"]["PlaylistMediaRelation"]):
                raise PreparationError("surviving_playlist_references_lesson")
            manifest["stage"] = "cleaning"
            write_json(manifest_path, manifest)
            self.device._shell("am", "force-stop", vlc.PACKAGE, deadline=self.deadline)
            self.report["media_cleanup"] = prepare_media_files(self.device.adb_path, self.device.serial, self.directory / "cleanup",
                task_id=self.task_id, manifest_path=manifest["media_manifest"], cleanup=True, deadline=self.deadline)
            manifest["stage"] = "cleaned"
            write_json(manifest_path, manifest)
        else:
            if state == "entry":
                page = self.click(selector("adv_function"), before="full_paused", after="advanced")
            self.official_page(state, page, snapshot)
        return snapshot


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", type=int, choices=tuple(sorted(vlc.FILE_SPECS)), required=True)
    parser.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    parser.add_argument("--fixture-manifest", type=Path)
    parser.add_argument("--reset-owned-files", action="store_true")
    parser.add_argument("--calibration-media-manifest", type=Path)
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/vlc-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=f"vlc-{args.task_id}-", dir=args.output_dir))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "model_calls": 0, "passed": False,
              "task_id": args.task_id, "requested_state": args.state, "started_at": datetime.now(timezone.utc).isoformat()}
    device = None
    try:
        checker = None
        task = {"id": args.task_id, "app": vlc.PACKAGE, "environment": deepcopy(ENVIRONMENT)}
        if args.tasks_config:
            from resumebench.core.config import load_suite
            suite = load_suite(args.tasks_config, mode="no_takeover")
            registered = next((t for t in suite["tasks"] if t["id"] == args.task_id), None)
            if registered is None or any(registered[k] != task[k] for k in task):
                raise PreparationError("registered_task_differs_from_calibrated_environment")
            checker, task = suite["checks"], registered
        from resumebench.devices.appium import AppiumDevice
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url, width=1080, height=2400)
        if args.task_id == 2030:
            from scripts.vlc.prepare_subtitles import VlcSubtitlePreparer
            worker = VlcSubtitlePreparer(device, args.task_id, directory, report, checker=checker)
        elif args.task_id in vlc.COLLECTION_TASKS:
            from scripts.vlc.prepare_collections import VlcCollectionPreparer
            worker = VlcCollectionPreparer(device, args.task_id, directory, report, checker=checker)
        else:
            worker = VlcPreparer(device, args.task_id, directory, report, checker=checker)
        report["environment"] = device.preflight(task, deadline=worker.deadline)
        worker.run(args.state, reset_owned_files=args.reset_owned_files, fixture_manifest=args.fixture_manifest,
                   calibration_media_manifest=args.calibration_media_manifest)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_json(directory / "result.json", report)
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "task_id": args.task_id,
                      "fixture_manifest": report.get("fixture_manifest"), "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
