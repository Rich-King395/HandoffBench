"""Owned deletion and persistent-order contracts for VLC tasks 2028/2029.

The shared reader supplies immutable local media bindings. No decision history,
screen sort order or playlist name alone substitutes for persistent identities.
"""
from __future__ import annotations

from resumebench.evaluation.apps import vlc_evidence as vlc
from resumebench.schemas.vlc import deletion_instance_contracts


CONTRACTS = {
    2028: {"target": "ResumeBench 2028 Finished Lessons", "keep": "ResumeBench 2028 Keep",
           "members": ("rb2028_a.wav", "rb2028_b.wav"), "keep_members": ("rb2028_a.wav",)},
    2029: {"target": "ResumeBench 2029 Morning Lessons", "keep": "ResumeBench 2029 Keep",
           "members": ("rb2029_a.wav", "rb2029_b.wav", "rb2029_c.wav"),
           "keep_members": ("rb2029_a.wav",)},
}
CONTRACTS.update(deletion_instance_contracts())


def playlist(tables, name):
    rows = [row for row in tables["Playlist"] if row["name"] == name]
    return rows[0] if len(rows) == 1 else None


def ordered_members(tables, identity):
    rows = [row for row in tables["PlaylistMediaRelation"] if row["playlist_id"] == identity]
    if len({row["position"] for row in rows}) != len(rows):
        return None
    return [row["media_id"] for row in sorted(rows, key=lambda row: row["position"])]


def protected_inventory(tables, target_id):
    lists = [row for row in tables["Playlist"] if row["id_playlist"] != target_id]
    ids = {row["id_playlist"] for row in lists}
    rows = [row for row in tables["PlaylistMediaRelation"] if row["playlist_id"] in ids]
    return {"playlists": lists, "members": rows,
            "bindings": {row["media_id"]: vlc._media_binding(tables, row["media_id"]) for row in rows}}


def inventory_conditions(snapshot, *, kind="initial"):
    task_id, tables = snapshot["task_id"], snapshot["tables"]
    contract = CONTRACTS[task_id]
    owned = vlc._owned_media(tables, task_id)
    target, keep = playlist(tables, contract["target"]), playlist(tables, contract["keep"])
    names = contract["members"]
    if task_id == 2029 and kind == "checkpoint":
        names = (names[2], names[0], names[1])
    members = [owned[name]["media"]["id_media"] for name in names] if owned else None
    keep_members = [owned[name]["media"]["id_media"] for name in contract["keep_members"]] if owned else None
    return [
        ("exact_task_source_file_inventory", snapshot["files"]["directories"] == ["."]
         and snapshot["files"]["files"] == vlc.FILE_SPECS[task_id]),
        ("source_media_bound_to_local_library", owned is not None),
        ("original_target_members_and_order", target is not None and owned is not None
         and ordered_members(tables, target["id_playlist"]) == members),
        ("protected_keep_members", keep is not None and owned is not None
         and ordered_members(tables, keep["id_playlist"]) == keep_members),
        ("all_playlist_members_have_local_bindings", all(
            vlc._media_binding(tables, row["media_id"]) is not None for row in tables["PlaylistMediaRelation"])),
    ]


def evaluate_collections(rule, state, snapshot):
    task_id, kind = rule["task_id"], rule["kind"]
    if kind in {"initial", "checkpoint"}:
        conditions = inventory_conditions(snapshot, kind=kind)
    else:
        initial = vlc.validate_vlc_snapshot(state.get("initial_vlc_snapshot"), task_id)
        valid_initial = all(value for _, value in inventory_conditions(initial))
        if task_id == 2029:
            valid_initial |= all(value for _, value in inventory_conditions(initial, kind="checkpoint"))
        if not valid_initial:
            raise vlc.VlcEvidenceError("vlc_initial_collection_contract_not_satisfied")
        before, current = initial["tables"], snapshot["tables"]
        contract = CONTRACTS[task_id]
        target = playlist(before, contract["target"])
        identity = target["id_playlist"]
        current_target = next((row for row in current["Playlist"] if row["id_playlist"] == identity), None)
        owned = vlc._owned_media(current, task_id)
        conditions = [
            ("all_task_owned_source_files_preserved", snapshot["files"] == initial["files"]),
            ("owned_media_identity_and_file_binding_preserved", owned is not None
             and owned == vlc._owned_media(before, task_id)),
            ("all_non_target_playlists_and_ordered_members_preserved",
             protected_inventory(current, identity) == protected_inventory(before, identity)),
        ]
        if task_id in vlc.DELETION_TASKS:
            conditions += [
                ("original_target_playlist_deleted", current_target is None),
                ("no_replacement_target_playlist", not any(row["name"] == contract["target"] for row in current["Playlist"])),
            ]
        else:
            expected = [owned[name]["media"]["id_media"] for name in reversed(contract["members"])] if owned else None
            conditions += [
                ("original_playlist_identity_and_fields_preserved", current_target == target),
                ("persistent_order_is_c_b_a", owned is not None and ordered_members(current, identity) == expected),
            ]
    return {"source": vlc.SOURCE, "status": "true" if all(value for _, value in conditions) else "false",
            "conditions": [{"name": name, "status": "true" if value else "false"} for name, value in conditions]}
