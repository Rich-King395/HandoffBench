"""Scoped GUI preparation for owned VLC deletion and reordering fixtures."""
from copy import deepcopy
import json
from pathlib import Path
import time

from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.evaluation.apps.vlc_collections import CONTRACTS, ordered_members, playlist, protected_inventory
from resumebench.core.instances import semantic_digest
from resumebench.schemas.vlc import deletion_parameters
from scripts.vlc.fixture import playlist_inventory, prepare_media_files, write_json
from scripts.vlc.prepare import VlcPreparer, PreparationError, PREFIX, MAIN, DETAIL, condition, rule, selector


def row_description(name):
    return f"Audio track: {name}, Duration: 2 minutes , Album: , Artist: "


def move_selector(name):
    return {"by": "xpath", "value": f"//*[@resource-id='{PREFIX}songs']/*[.//*[@resource-id='{PREFIX}title' and @text='{name}']]//*[@resource-id='{PREFIX}item_move']"}


def collection_ui_rules(task_id):
    contract = CONTRACTS[task_id]
    home = [condition("audio_navigation", "nav_audio"), condition("playlist_navigation", "nav_playlists"),
            condition("no_create_dialog", "dialog_playlist_save", count=0),
            condition("no_context_menu", "ctx_title", count=0), condition("no_selection", "action_mode_bar", count=0)]
    rules = {"home": rule(home), "audio": rule([*home, condition("tracks_tab", "tab_title", text="TRACKS")]),
             "tracks": rule([*home, condition("tracks_selected", "tab_title", text="TRACKS", selected="true"),
                 *[condition(name, "title", text=name, within="audio_list") for name in vlc.FILE_SPECS[task_id]]]),
             "playlists": rule([*home, condition("selected_nav", "nav_playlists", selected="true")]),
             "selection_menu": rule([condition("add", "title", text="Add to playlist")]),
             "dialog": rule([condition("one_name_field", **{"class": "android.widget.EditText"}),
                 condition("create", "dialog_playlist_create"), condition("save", "dialog_playlist_save"),
                 condition("not_replacing", "replaceSwitch", checked="false")])}
    for index in range(1, len(contract["members"]) + 1):
        rules[f"selected_{index}"] = rule([condition("selection", "action_bar_title", text=f"{index} selected"),
                                            condition("selection_bar", "action_mode_bar")])
    for name in (contract["target"], contract["keep"]):
        rules["created_" + name] = rule([*rules["dialog"]["conditions"],
            condition("new_list_selected", "textView16", text=name, selected="true")])
        rules["listed_" + name] = rule([*rules["playlists"]["conditions"], condition("list", "title", text=name)])
        rules["absent_" + name] = rule([*rules["playlists"]["conditions"], condition("list_absent", "title", text=name, count=0)])
        rules["delete_menu_" + name] = rule([condition("right_list", "ctx_title", text=name),
                                           condition("delete", "context_option_title", text="Delete")])
        rules["delete_confirm_" + name] = rule([condition("right_list", "title", text=f"Delete playlist '{name}'?"),
            condition("confirm", "delete_button", text="DELETE FOREVER", enabled="true")])
    detail = [condition("right_list", "header_list_title", text=contract["target"]),
              condition("exact_members", "title", count=len(contract["members"]), within="songs"),
              *[condition(name, "title", text=name, within="songs") for name in contract["members"]],
              condition("no_menu", "ctx_title", count=0), condition("no_undo", "snackbar_action", count=0)]
    rules["detail"] = rule(detail, activity=DETAIL)
    rules["keep_detail"] = rule([condition("right_list", "header_list_title", text=contract["keep"]),
        condition("one_member", "title", count=1, within="songs"),
        condition("shared_media_preserved", "title", text=contract["keep_members"][0], within="songs"),
        condition("no_menu", "ctx_title", count=0)], activity=DETAIL)
    if task_id == 2029:
        a, b, c = contract["members"]
        for order, names in (("abc", (a, b, c)), ("cab", (c, a, b)), ("cba", (c, b, a))):
            rules["order_" + order] = rule([*detail, *[condition(f"position_{index}", within="songs",
                **{"class": "android.view.ViewGroup", "index": str(index), "content-desc": row_description(name)})
                for index, name in enumerate(names)]], activity=DETAIL)
    return rules


class VlcCollectionPreparer(VlcPreparer):
    def __init__(self, device, task_id, directory, report, *, checker=None, timeout=600):
        if task_id not in CONTRACTS or type(task_id) is not int:
            raise PreparationError("unsupported_vlc_collection_task")
        self.device, self.task_id, self.directory, self.report = device, task_id, Path(directory), report
        self.deadline, self.official_checker = time.monotonic() + timeout, checker
        self.contract = CONTRACTS[task_id]
        self.parameters_sha256 = (semantic_digest(deletion_parameters(task_id))
                                  if task_id in vlc.DELETION_TASKS and task_id != 2028 else None)
        report.update(actions=[], captures=[], checks=[], evidence=[])
        self.checker = Checker({"version": 8, "checks": collection_ui_rules(task_id)})

    def add_playlist(self, name, tracks):
        permitted = {self.contract["target"]: self.contract["members"], self.contract["keep"]: self.contract["keep_members"]}
        if permitted.get(name) != tuple(tracks):
            raise PreparationError("unsupported_owned_playlist_creation")
        self.tracks()
        self.control({"op": "long_click", "target": selector("title", tracks[0], within="audio_list"), "duration_ms": 600},
                     before="tracks", after="selected_1")
        for index, track in enumerate(tracks[1:], 2):
            self.click(selector("title", track, within="audio_list"), before=f"selected_{index - 1}", after=f"selected_{index}")
        self.click({"by": "xpath", "value": f"//*[@resource-id='{PREFIX}action_mode_bar']//*[@content-desc='More options']"},
                   before=f"selected_{len(tracks)}", after="selection_menu")
        self.click(selector("title", "Add to playlist"), before="selection_menu", after="dialog")
        self.control({"op": "input", "target": {"by": "xpath", "value": "//android.widget.EditText"},
                      "text": name, "clear": True}, before="dialog", after="dialog")
        self.click(selector("dialog_playlist_create"), before="dialog", after="created_" + name)
        self.click(selector("dialog_playlist_save"), before="created_" + name, after="tracks")

    def delete_confirmation(self, name):
        if name not in {self.contract["target"], self.contract["keep"]}:
            raise PreparationError("refuse_nonfixture_playlist_deletion")
        self.playlists()
        target = {"by": "xpath", "value": f"//*[@resource-id='{PREFIX}container'][.//*[@text='{name}']]//*[@resource-id='{PREFIX}item_more']"}
        self.click(target, before="listed_" + name, after="delete_menu_" + name)
        return self.click(selector("context_option_title", "Delete"), before="delete_menu_" + name, after="delete_confirm_" + name)

    def delete_playlist(self, name):
        self.delete_confirmation(name)
        return self.click(selector("delete_button"), before="delete_confirm_" + name, after="absent_" + name)

    def open_target(self):
        self.playlists()
        return self.click(selector("title", self.contract["target"]), before="listed_" + self.contract["target"], after="detail")

    def reorder(self, names):
        """At most n-1 semantic drags; confirm persisted order after each move."""
        self.wait("detail")
        snapshot = self.read("before-reorder")
        target = playlist(snapshot["tables"], self.contract["target"])
        owned = vlc._owned_media(snapshot["tables"], self.task_id)
        if target is None or owned is None or set(names) != set(self.contract["members"]):
            raise PreparationError("invalid_owned_reorder_request")
        lookup = {item["media"]["id_media"]: name for name, item in owned.items()}
        ordered = ordered_members(snapshot["tables"], target["id_playlist"])
        current = [lookup.get(identity) for identity in ordered] if ordered is not None else []
        if len(current) != len(names) or set(current) != set(names):
            raise PreparationError("cannot_reorder_unknown_or_duplicate_members")
        for index, name in enumerate(names):
            if current[index] == name:
                continue
            source, destination = move_selector(name), move_selector(current[index])
            expected = list(current)
            expected.remove(name)
            expected.insert(index, name)
            self.control({"op": "drag", "target": source, "destination": destination,
                          "destination_anchor": [0.5, 0.25],
                          "duration_ms": 650, "hold_ms": 300}, before="detail", after="detail")
            snapshot = self.read("reorder-committed", predicate=lambda value: ordered_members(
                value["tables"], target["id_playlist"]) == [owned[n]["media"]["id_media"] for n in expected])
            current = expected
        return snapshot

    def validate_manifest(self, manifest):
        if (not isinstance(manifest, dict) or manifest.get("version") != 1 or manifest.get("stage") != "applied"
                or manifest.get("owner") != "resumebench-vlc-collections" or manifest.get("task_id") != self.task_id
                or manifest.get("serial") != self.device.serial or manifest.get("package") != vlc.PACKAGE
                or not isinstance(manifest.get("media_manifest"), str)):
            raise PreparationError("invalid_collection_ownership_manifest")
        if self.parameters_sha256 is not None and manifest.get("parameters_sha256") != self.parameters_sha256:
            raise PreparationError("collection_parameters_differ_from_ownership_manifest")
        baseline = vlc.validate_vlc_snapshot(manifest.get("baseline_snapshot"), self.task_id)
        if vlc.evaluate_vlc({"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": self.task_id, "kind": "initial"},
                            {"vlc_snapshot": baseline})["status"] != "true":
            raise PreparationError("manifest_baseline_contract_invalid")
        vlc.validate_vlc_snapshot(manifest.get("original_snapshot"), self.task_id)
        if playlist_inventory(manifest["original_snapshot"]) != manifest.get("original_playlists"):
            raise PreparationError("manifest_original_inventory_invalid")
        names = {self.contract["target"], self.contract["keep"]}
        if (any(row["name"] in names for row in manifest["original_snapshot"]["tables"]["Playlist"])
                or playlist_inventory(baseline, exclude=names) != manifest["original_playlists"]
                or baseline["files"] != manifest["original_snapshot"]["files"]
                or vlc._owned_media(baseline["tables"], self.task_id)
                   != vlc._owned_media(manifest["original_snapshot"]["tables"], self.task_id)):
            raise PreparationError("manifest_cannot_adopt_preexisting_or_changed_objects")
        return manifest

    def assert_owned_scope(self, current, manifest):
        baseline = manifest["baseline_snapshot"]
        if current["files"] != baseline["files"] or vlc._owned_media(current["tables"], self.task_id) != vlc._owned_media(baseline["tables"], self.task_id):
            raise PreparationError("owned_media_changed")
        old = playlist(baseline["tables"], self.contract["target"])
        if protected_inventory(current["tables"], old["id_playlist"]) != protected_inventory(baseline["tables"], old["id_playlist"]):
            raise PreparationError("protected_playlists_changed")
        target = playlist(current["tables"], self.contract["target"])
        same_id = next((row for row in current["tables"]["Playlist"] if row["id_playlist"] == old["id_playlist"]), None)
        if target is None:
            if self.task_id not in vlc.DELETION_TASKS or same_id is not None:
                raise PreparationError("owned_target_missing_or_renamed")
        elif target != old:
            raise PreparationError("owned_target_identity_or_fields_changed")
        else:
            ids = ordered_members(current["tables"], target["id_playlist"])
            expected = ordered_members(baseline["tables"], old["id_playlist"])
            if ids is None or sorted(ids) != sorted(expected):
                raise PreparationError("owned_target_members_changed")
        return target

    def assert_prepared_preservation(self, current, manifest, *, recreated=False):
        """A post-reset baseline must not adopt incidental GUI side effects."""
        baseline = manifest["baseline_snapshot"]
        before_target = playlist(baseline["tables"], self.contract["target"])
        after_target = playlist(current["tables"], self.contract["target"])
        if (after_target is None or current["files"] != baseline["files"]
                or vlc._owned_media(current["tables"], self.task_id) != vlc._owned_media(baseline["tables"], self.task_id)
                or protected_inventory(current["tables"], after_target["id_playlist"])
                   != protected_inventory(baseline["tables"], before_target["id_playlist"])):
            raise PreparationError("preparation_changed_protected_objects")
        if recreated:
            if self.task_id not in vlc.DELETION_TASKS:
                raise PreparationError("invalid_recreated_owned_target")
        elif after_target != before_target:
            raise PreparationError("preparation_changed_original_target_identity")

    def run(self, state, *, reset_owned_files=False, fixture_manifest=None, calibration_media_manifest=None):
        if state not in {"baseline", "entry", "clean"} or calibration_media_manifest is not None:
            raise PreparationError("invalid_collection_preparation_request")
        if (reset_owned_files or state == "clean" or fixture_manifest is not None) and not (reset_owned_files and fixture_manifest is not None):
            raise PreparationError("reset_and_cleanup_require_original_manifest_and_explicit_reset")
        manifest_path = Path(fixture_manifest) if fixture_manifest else self.directory / "vlc-ownership.json"
        if manifest_path.is_symlink():
            raise PreparationError("refuse_symlink_fixture_manifest")
        manifest = self.validate_manifest(json.loads(manifest_path.read_text())) if fixture_manifest else None
        files = prepare_media_files(self.device.adb_path, self.device.serial, self.directory / "media", task_id=self.task_id,
                    manifest_path=manifest["media_manifest"] if manifest else None, deadline=self.deadline)
        self.report.update(media=files, fixture_manifest=str(manifest_path.resolve()))
        self.restart()
        self.tracks()
        current = self.read("before", predicate=lambda value: vlc._owned_media(value["tables"], self.task_id) is not None)
        if manifest is None:
            names = {self.contract["target"], self.contract["keep"]}
            if any(row["name"] in names for row in current["tables"]["Playlist"]):
                raise PreparationError("named_playlist_exists_without_original_ownership")
            manifest = {"version": 1, "owner": "resumebench-vlc-collections", "task_id": self.task_id,
                "serial": self.device.serial, "package": vlc.PACKAGE, "stage": "seeding",
                "media_manifest": files["manifest_path"], "original_snapshot": deepcopy(current),
                "original_playlists": playlist_inventory(current)}
            if self.parameters_sha256 is not None:
                manifest["parameters_sha256"] = self.parameters_sha256
            write_json(manifest_path, manifest, exclusive=True)
            self.add_playlist(self.contract["keep"], self.contract["keep_members"])
            self.add_playlist(self.contract["target"], self.contract["members"])
            current = self.read("created", predicate=lambda value: vlc.evaluate_vlc(
                {"source": vlc.SOURCE, "package": vlc.PACKAGE, "task_id": self.task_id, "kind": "initial"},
                {"vlc_snapshot": value})["status"] == "true")
            if playlist_inventory(current, exclude=names) != manifest["original_playlists"]:
                raise PreparationError("creation_changed_original_playlists")
            if (current["files"] != manifest["original_snapshot"]["files"]
                    or vlc._owned_media(current["tables"], self.task_id)
                       != vlc._owned_media(manifest["original_snapshot"]["tables"], self.task_id)):
                raise PreparationError("creation_changed_original_media")
            manifest.update(stage="applied", baseline_snapshot=deepcopy(current))
            write_json(manifest_path, manifest)
        target = self.assert_owned_scope(current, manifest)
        if state == "clean":
            manifest["stage"] = "cleaning"
            write_json(manifest_path, manifest)
            if target:
                self.delete_playlist(self.contract["target"])
            self.delete_playlist(self.contract["keep"])
            current = self.read("owned-lists-removed")
            if playlist_inventory(current) != manifest["original_playlists"]:
                raise PreparationError("cleanup_changed_original_playlists")
            ids = {binding["media"]["id_media"] for binding in vlc._owned_media(current["tables"], self.task_id).values()}
            if any(row["media_id"] in ids for row in current["tables"]["PlaylistMediaRelation"]):
                raise PreparationError("surviving_playlist_references_owned_media")
            self.device._shell("am", "force-stop", vlc.PACKAGE, deadline=self.deadline)
            self.report["media_cleanup"] = prepare_media_files(self.device.adb_path, self.device.serial, self.directory / "cleanup",
                task_id=self.task_id, manifest_path=manifest["media_manifest"], cleanup=True, deadline=self.deadline)
            manifest["stage"] = "cleaned"
        else:
            manifest["stage"] = "preparing_" + state
            write_json(manifest_path, manifest)
            if target is None:
                self.add_playlist(self.contract["target"], self.contract["members"])
            if self.task_id == 2029:
                self.open_target()
                current = self.reorder(self.contract["members"])
                self.control({"op": "back"}, before="order_abc", after="playlists")
            page = self.playlists()
            current = self.read("baseline")
            self.private_check("initial", current, page)
            self.assert_prepared_preservation(current, manifest, recreated=target is None)
            manifest["baseline_snapshot"] = deepcopy(current)
            if state == "entry":
                if self.task_id in vlc.DELETION_TASKS:
                    page = self.delete_confirmation(self.contract["target"])
                else:
                    self.open_target()
                    a, b, c = self.contract["members"]
                    current = self.reorder((c, a, b))
                    page = self.wait("order_cab")
                    self.private_check("checkpoint", current, page)
            self.official_page(state, page, current)
            manifest["stage"] = "applied"
        write_json(manifest_path, manifest)
        return current
