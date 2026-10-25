"""Prepare manifest-owned Gallery images and calibrated UI outside task runs.

PNG seed/reset/cleanup delegates to the file fixture. Only Gallery UI moves
2018's two synthetic images into its recycle bin or establishes 2022's single
favorite replay checkpoint. No model, global data clear,
permission changes, preference writes or database completion shortcuts occur.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.gallery_evidence import PACKAGE, read_gallery_snapshot
from scripts.gallery.files import prepare_gallery_files
from scripts.gallery.fixtures import (DIRECTORIES, ENVIRONMENT, PATHS, TASK_IDS, RENAME_TASK_IDS,
    RENAME_SPECS, RESTORE_TASK_IDS, RESTORE_SPECS, FAVORITE_TASK_IDS, FAVORITE_SPECS, TRASH_TASK_IDS, file_rule)

PREFIX = PACKAGE + ":id/"
MAIN = PACKAGE + "/" + PACKAGE + ".activities.MainActivity"
MEDIA = PACKAGE + "/" + PACKAGE + ".activities.MediaActivity"
VIEWER = PACKAGE + "/" + PACKAGE + ".activities.ViewPagerActivity"


class PreparationError(RuntimeError):
    pass


def _task_id(task_id):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise PreparationError("Unsupported Gallery fixture task")
    return task_id


def fixture_task(task_id, registered=None):
    task_id = _task_id(task_id)
    task = {"id": task_id, "app": PACKAGE, "environment": deepcopy(ENVIRONMENT),
            "rule_key": f"gallery_{task_id}_goal",
            "preparation": {"initial_check": f"gallery_{task_id}_initial"}}
    if registered is not None:
        if (not isinstance(registered, dict) or any(registered.get(k) != task[k]
                for k in ("id", "app", "environment", "rule_key"))
                or registered.get("preparation", {}).get("initial_check") != task["preparation"]["initial_check"]):
            raise PreparationError("Registered Gallery task differs from the pinned fixture contract")
        return deepcopy(registered)
    return task


def condition(name, resource=None, *, text=None, count=1, **attributes):
    equals = dict(attributes)
    if resource is not None:
        equals["resource-id"] = resource if ":id/" in resource else PREFIX + resource
    if text is not None:
        equals["text"] = text
    return {"name": name, "equals": equals, "exactly": count}


def ui_rule(activity, conditions):
    return {"package": PACKAGE, "activity": activity, "conditions": conditions}


def main_rule(albums=()):
    return ui_rule(MAIN, [condition("folders", "top_toolbar_search", text="Search folders"),
        condition("directory_grid", "directories_grid", scrollable="false"),
        condition("no_popup", "title", count=0), condition("no_delete_dialog", "delete_remember_title", count=0),
        *[condition("album_" + str(index), "dir_name", text=album) for index, album in enumerate(albums)]])


def album_rule(album, names, *, visibility="visible"):
    conditions = [condition("album", "top_toolbar_search", text="Search in " + album),
        condition("media_grid", "media_grid", scrollable="false"),
        condition("exact_media_count", "media_item_holder", count=len(names)),
        condition("filename_toggle", "toggle_filename", enabled="true", clickable="true"),
        condition("no_popup", "title", count=0), condition("no_delete_dialog", "delete_remember_title", count=0)]
    if visibility == "visible":
        conditions += [condition("exact_filename_count", "medium_name", count=len(names))]
        conditions += [condition("filename_" + str(index), "medium_name", text=name)
                       for index, name in enumerate(names)]
    elif visibility == "hidden":
        conditions += [condition("no_filenames", "medium_name", count=0)]
    elif visibility != "either":
        raise PreparationError("Unsupported filename visibility guard")
    return ui_rule(MEDIA, conditions)


def viewer_rule(name):
    title = condition("exact_title", text=name, **{"class": "android.widget.TextView"})
    title["within_resource_id"] = PREFIX + "medium_viewer_toolbar"
    return ui_rule(VIEWER, [title, condition("rotate", "menu_rotate", enabled="true", clickable="true"),
        condition("delete", "bottom_delete", enabled="true", clickable="true"),
        condition("no_dialog", "delete_remember_title", count=0), condition("no_popup", "title", count=0),
        condition("no_rename_dialog", "rename_item_holder", count=0)])


def favorites_album_rule(favorites, task_id=2022):
    """Bind each visible favorite badge to its own named image row."""
    if task_id not in FAVORITE_TASK_IDS:
        raise PreparationError("Unsupported Gallery favorites task")
    rule = album_rule(FAVORITE_SPECS[task_id]["album"], [Path(path).name for path in PATHS[task_id].values()])
    for name, favorite in favorites.items():
        row = condition("favorite_row_" + name, "media_item_holder")
        row["descendants"] = [condition("named_image", "medium_name", text=name),
                              condition("favorite_badge", "favorite", count=int(favorite))]
        rule["conditions"].append(row)
    return rule


def rename_menu_rule():
    return ui_rule(VIEWER, [condition("rename_option", "title", text="Rename", enabled="true"),
                           condition("no_rename_dialog", "rename_item_holder", count=0)])


def rename_dialog_rule(name):
    return ui_rule(VIEWER, [condition("rename_dialog", "rename_item_holder"),
        condition("rename_title", "alertTitle", text="Rename"),
        condition("exact_basename", "rename_item_name", text=name, enabled="true"),
        condition("unchanged_extension", "rename_item_extension", text="png", enabled="true"),
        condition("confirm", "android:id/button1", text="OK", enabled="true", clickable="true"),
        condition("cancel", "android:id/button2", text="Cancel", enabled="true", clickable="true")])


def delete_rule(name):
    title = condition("correct_file", "delete_remember_title")
    title["regex"] = {"text": 'Are you sure you want to move "' + re.escape(name) + r'" \([^)]+\) into the recycle bin\?'}
    return ui_rule(VIEWER, [title,
        condition("keep_recycle_bin", "skip_the_recycle_bin_checkbox", checked="false", enabled="true"),
        condition("keep_confirmation", "delete_remember_checkbox", checked="false", enabled="true"),
        condition("yes", "android:id/button1", text="Yes", enabled="true", clickable="true"),
        condition("no", "android:id/button2", text="No", enabled="true", clickable="true")])


def album_selector(album):
    return {"by": "xpath", "value": "//*[@resource-id='" + PREFIX + "dir_holder'][.//*[@resource-id='" +
            PREFIX + "dir_name' and @text='" + album + "']]"}


def image_selector(name):
    return {"by": "xpath", "value": "//*[@resource-id='" + PREFIX + "media_item_holder'][.//*[@resource-id='" +
            PREFIX + "medium_name' and @text='" + name + "']]"}


class GalleryPreparer:
    def __init__(self, device, task_id, directory, report, *, checker=None, timeout=420):
        self.task_id = _task_id(task_id)
        self.device, self.directory, self.report = device, Path(directory), report
        self.deadline = time.monotonic() + timeout
        self.official_checker = checker
        report.update(actions=[], captures=[], checks=[], filename_visibility=[])
        self.albums = {album: [Path(path).name for path in PATHS[task_id].values() if Path(path).parent.name == album]
                       for album in DIRECTORIES[task_id] if album != "."}
        home_albums = (RESTORE_SPECS[task_id]["protected_album"], "Recycle bin") if task_id in RESTORE_TASK_IDS else tuple(self.albums)
        recycle_names = ([Path(PATHS[task_id][role]).name for role in ("restore", "keep_deleted")]
                         if task_id in RESTORE_TASK_IDS else [])
        rules = {"main": main_rule(), "baseline": main_rule(home_albums), "initial_media": file_rule(task_id)}
        rules["seed_media"] = file_rule(task_id)
        for spec in rules["seed_media"]["media"].values():
            spec["state"] = "live"
        for album, names in {**self.albums, **({"Recycle bin": recycle_names} if recycle_names else {})}.items():
            rules["main_" + album] = main_rule([album])
            for visibility in ("visible", "hidden", "either"):
                rules["album_" + album + "_" + visibility] = album_rule(album, names, visibility=visibility)
        for name in {"restore.png", "keep_deleted.png", "arrow.png", "trip.png",
                     *(Path(path).name for path in PATHS[task_id].values())}:
            rules["viewer_" + name] = viewer_rule(name)
            rules["delete_" + name] = delete_rule(name)
        if task_id in FAVORITE_TASK_IDS:
            rules["favorites_empty"] = favorites_album_rule(
                {Path(path).name: 0 for path in PATHS[task_id].values()}, task_id)
            rules["favorites_checkpoint"] = favorites_album_rule(
                {Path(path).name: int(role in FAVORITE_SPECS[task_id].get('replay_favorites',['target_a'])) for role, path in PATHS[task_id].items()}, task_id)
            rules["checkpoint_media"] = file_rule(task_id, checkpoint=True)
        elif task_id in RENAME_TASK_IDS:
            rules["rename_menu"] = rename_menu_rule()
            rules["rename_original"] = rename_dialog_rule(RENAME_SPECS[task_id]["source_basename"])
        self.checker = Checker({"version": 7, "checks": rules})

    def shell(self, *arguments):
        item = {"transport": "adb_shell", "arguments": list(arguments), "status": "attempted"}
        self.report["actions"].append(item)
        output = self.device._shell(*arguments, deadline=self.deadline).decode("utf-8", errors="replace")
        if re.search(r"(?im)^\s*(?:Error:|Exception|Status:\s*(?!ok\b)\S+)", output):
            raise PreparationError("Gallery activity launch failed: " + output[:1000])
        item.update(status="completed", stdout=output)

    def check(self, name, state, *, checker=None):
        verdict = (checker or self.checker).check(name, state)
        self.report["checks"].append({"name": name, "result": verdict})
        return verdict

    def wait_page(self, name):
        deadline = min(self.deadline, time.monotonic() + 25)
        while time.monotonic() < deadline:
            path = self.directory / "captures" / f'{len(self.report["captures"]):03d}_{name}'
            captured = self.device.capture(path, deadline=deadline)
            self.report["captures"].append(str(path))
            if self.check(name, captured)["status"] == "true":
                return captured
            time.sleep(min(.25, max(0, deadline - time.monotonic())))
        raise PreparationError("Timed out waiting for Gallery page " + name + "; inspect retained captures")

    def action(self, action, *, before, after):
        self.wait_page(before)
        item = {"transport": "appium_control", "action": deepcopy(action), "before": before,
                "after": after, "status": "attempted"}
        self.report["actions"].append(item)
        item["result"] = self.device.execute_control(action, deadline=self.deadline)
        if item["result"].get("success") is not True:
            raise PreparationError("Gallery preparation action did not report success")
        item["status"] = "completed"
        return self.wait_page(after)

    def show_filenames(self, album):
        prefix = "album_" + album + "_"
        captured = self.wait_page(prefix + "either")
        if self.check(prefix + "visible", captured)["status"] == "true":
            self.report["filename_visibility"].append({"album": album, "toggled": False})
            return captured
        if self.check(prefix + "hidden", captured)["status"] != "true":
            raise PreparationError("Ambiguous or partial Gallery filenames; refusing to toggle")
        captured = self.action({"op": "click", "target": {"by": "id", "value": PREFIX + "toggle_filename"}},
                              before=prefix + "hidden", after=prefix + "visible")
        self.report["filename_visibility"].append({"album": album, "toggled": True})
        return captured

    def open_album(self, album):
        self.action({"op": "click", "target": album_selector(album)}, before="main_" + album,
                    after="album_" + album + "_either")
        return self.show_filenames(album)

    def evidence(self, name, state, label):
        evidence = read_gallery_snapshot(self.device.adb_path, self.device.serial,
            f"/sdcard/ResumeBench/{self.task_id}", deadline=self.deadline)
        self.report[label] = evidence
        state = {**state, "gallery": evidence}
        if self.check(name, state)["status"] != "true":
            raise PreparationError("Gallery persisted inventory failed " + name)
        return state

    def run(self, state, *, reset_owned_files=False, fixture_manifest=None):
        if state not in {"baseline", "entry", "clean"} or type(reset_owned_files) is not bool:
            raise PreparationError("Invalid Gallery preparation state or reset authorization")
        if (state == "clean" and not reset_owned_files) or (reset_owned_files and fixture_manifest is None):
            raise PreparationError("Reset/cleanup require --reset-owned-files and the original --fixture-manifest")
        fixture = prepare_gallery_files(self.device.adb_path, self.device.serial, self.task_id,
            self.directory / "fixture", reset=reset_owned_files and state != "clean", cleanup=state == "clean",
            manifest_path=fixture_manifest, deadline=self.deadline)
        self.report.update(file_fixture=fixture, fixture_manifest=fixture.get("manifest_path"))
        if state == "clean":
            self.report["final_check"] = "manifest_bound_gallery_cleanup"
            return
        self.shell("am", "start", "-W", "-n", MAIN)
        captured = self.wait_page("main")
        # Gallery discovers cache records when albums are browsed. Visit each
        # owned album explicitly, without using a SQL insert as GUI evidence.
        for album in self.albums:
            self.open_album(album)
            captured = self.action({"op": "back"}, before="album_" + album + "_visible", after="main")
        self.evidence("seed_media", captured, "seed_gallery_evidence")
        if self.task_id in RESTORE_TASK_IDS:
            album = RESTORE_SPECS[self.task_id]["recovery_album"]
            restore, keep_deleted = (Path(PATHS[self.task_id][role]).name for role in ("restore", "keep_deleted"))
            self.open_album(album)
            self.action({"op": "click", "target": image_selector(restore)},
                        before="album_" + album + "_visible", after="viewer_" + restore)
            for name, after in ((restore, "viewer_" + keep_deleted), (keep_deleted, "baseline")):
                self.action({"op": "click", "target": {"by": "id", "value": PREFIX + "bottom_delete"}},
                            before="viewer_" + name, after="delete_" + name)
                captured = self.action({"op": "click", "target": {"by": "id", "value": "android:id/button1"}},
                                      before="delete_" + name, after=after)
        if state == "entry":
            if self.task_id in RESTORE_TASK_IDS:
                captured = self.open_album("Recycle bin")
            elif self.task_id == 2019:
                captured = self.open_album("RB2019Rotate")
            elif self.task_id in FAVORITE_TASK_IDS:
                if FAVORITE_SPECS[self.task_id].get('takeover_variant') == 'additional_favorite':
                    captured = self.open_album(FAVORITE_SPECS[self.task_id]['album'])
                else:
                    captured = self.prepare_favorite_checkpoint()
            elif self.task_id in TRASH_TASK_IDS:
                album, name = "RB2145Trash", "travel.png"
                self.open_album(album)
                self.action({"op": "click", "target": image_selector(name)},
                            before="album_" + album + "_visible", after="viewer_" + name)
                captured = self.action({"op": "click", "target": {"by": "id", "value": PREFIX + "bottom_delete"}},
                                       before="viewer_" + name, after="delete_" + name)
            elif self.task_id in RENAME_TASK_IDS:
                spec = RENAME_SPECS[self.task_id]
                album, name = spec["album"], Path(spec["source_path"]).name
                captured = self.open_album(album)
                if spec.get('takeover_variant') != 'additional_favorite':
                    self.action({"op": "click", "target": image_selector(name)},
                                before="album_" + album + "_visible", after="viewer_" + name)
                    self.action({"op": "click", "target": {"by": "accessibility_id", "value": "More options"}},
                                before="viewer_" + name, after="rename_menu")
                    captured = self.action({"op": "click", "target": {"by": "xpath",
                        "value": "//*[@resource-id='" + PREFIX + "title' and @text='Rename']"}},
                        before="rename_menu", after="rename_original")
        else:
            captured = self.wait_page("baseline")
        is_checkpoint = self.task_id in FAVORITE_TASK_IDS and state == "entry" and FAVORITE_SPECS[self.task_id].get('takeover_variant') != 'additional_favorite'
        verified = self.evidence("checkpoint_media" if is_checkpoint else "initial_media", captured, "final_gallery_evidence")
        official_name = f"gallery_{self.task_id}_" + ("replay_initial" if is_checkpoint else "initial" if state == "baseline" else "entry")
        if self.official_checker is not None and self.check(official_name, verified, checker=self.official_checker)["status"] != "true":
            raise PreparationError("Gallery prepared page failed the registered check " + official_name)
        self.report.update(final_check=official_name,
                           final_check_scope="registered_task" if self.official_checker else "pinned_preparation_guards")

    def prepare_favorite_checkpoint(self):
        roles = FAVORITE_SPECS[self.task_id].get('replay_favorites',['target_a'])
        captured = self.open_album(FAVORITE_SPECS[self.task_id]["album"])
        extended = FAVORITE_SPECS[self.task_id].get('takeover_variant') == 'rollback_favorite'
        album_check = 'album_' + FAVORITE_SPECS[self.task_id]['album'] + '_visible'
        for role in roles:
            name = Path(PATHS[self.task_id][role]).name
            viewer = "viewer_" + name
            self.action({"op": "click", "target": image_selector(name)},
                        before=album_check if extended else 'favorites_empty', after=viewer)
            self.action({"op": "click", "target": {"by": "id", "value": PREFIX + "bottom_favorite"}},
                        before=viewer, after=viewer)
            captured = self.action({"op": "back"}, before=viewer,
                                   after=album_check if extended else 'favorites_checkpoint')
        if extended and self.check('favorites_checkpoint', captured)['status'] != 'true':
            raise PreparationError('Favorite checkpoint was not saved')
        return captured


def main(task_id=None, argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    if task_id is None:
        parser.add_argument("--task-id", type=int, choices=TASK_IDS, required=True)
    else:
        task_id = _task_id(task_id)
    parser.add_argument("--state", choices=("baseline", "entry", "clean"), default="baseline")
    parser.add_argument("--reset-owned-files", action="store_true")
    parser.add_argument("--fixture-manifest", type=Path)
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path,
                        help="Registered task/check configuration; final page must pass its official check")
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args(argv)
    task_id = _task_id(args.task_id if task_id is None else task_id)
    args.output_dir = args.output_dir or ROOT / f"artifacts/gallery-{task_id}-preparation"
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "task_id": task_id,
              "fixture_version": "gallery-owned-png-v1", "model_calls": 0, "passed": False,
              "requested_state": args.state, "reset_owned_files_authorized": args.reset_owned_files,
              "started_at": datetime.now(timezone.utc).isoformat()}
    device = None

    def event(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + "\n")

    try:
        if (args.state == "clean" and not args.reset_owned_files) or (args.reset_owned_files and args.fixture_manifest is None):
            raise PreparationError("Reset/cleanup require --reset-owned-files and the original --fixture-manifest")
        registered, checker = None, None
        if args.tasks_config is not None:
            from resumebench.core.config import load_suite
            suite = load_suite(args.tasks_config, mode="no_takeover")
            registered = next((item for item in suite["tasks"] if item["id"] == task_id), None)
            if registered is None:
                raise PreparationError("Requested Gallery task is absent from --tasks-config")
            checker = suite["checks"]
            if args.state == "entry" and f"gallery_{task_id}_entry" not in checker.names:
                raise PreparationError("Registered Gallery entry check is missing")
        task = fixture_task(task_id, registered)
        from resumebench.devices.appium import AppiumDevice
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=event)
        worker = GalleryPreparer(device, task_id, directory, report, checker=checker)
        report["environment"] = device.preflight(task, deadline=worker.deadline)
        worker.run(args.state, reset_owned_files=args.reset_owned_files, fixture_manifest=args.fixture_manifest)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        if getattr(exc, "report", None) is not None:
            report["file_fixture"] = exc.report
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__, "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "task_id": task_id,
                      "fixture_manifest": report.get("fixture_manifest"), "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
