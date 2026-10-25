"""Deterministic synthetic Gallery images and task-owned PNG contracts.

No device operations, imported photos, external assets or model calls. Each
square image has unambiguous contents so dimensions alone cannot prove rotation.
"""
from copy import deepcopy
import io
from pathlib import PurePosixPath
import re

from resumebench.evaluation.apps.gallery_evidence import PACKAGE, SOURCE, image_metadata
from resumebench.core.instances import instances_for_source

VERSION = "1.13.1"
INSTANCE_RECORDS = tuple(record for source in (2018, 2022, 2023)
                         for record in instances_for_source(source))
RESTORE_TASK_IDS = frozenset({2018, *(r["task_id"] for r in INSTANCE_RECORDS if r["source_task_id"] == 2018)})
FAVORITE_TASK_IDS = frozenset({2022, *(r["task_id"] for r in INSTANCE_RECORDS if r["source_task_id"] == 2022)})
RENAME_TASK_IDS = frozenset({2023, *(r["task_id"] for r in INSTANCE_RECORDS if r["source_task_id"] == 2023)})
TRASH_TASK_IDS = frozenset({2145})
TASK_IDS = (2018, 2019, 2022, 2023, 2145, *(r["task_id"] for r in INSTANCE_RECORDS))
ENVIRONMENT = {"android_api": 31, "app_version": VERSION, "width": 1080,
               "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}
PATHS = {
    2018: {"restore": "RB2018Recovery/restore.png", "keep_deleted": "RB2018Recovery/keep_deleted.png",
           "weekend": "RB2018Weekend/weekend.png"},
    2019: {"arrow": "RB2019Rotate/arrow.png", "keep": "RB2019Rotate/keep.png"},
    2022: {"target_a": "RB2022Favorites/target_a.png", "target_b": "RB2022Favorites/target_b.png",
           "keep": "RB2022Favorites/keep.png"},
    2023: {"travel": "RB2023Rename/travel.png", "keep": "RB2023Rename/keep.png"},
    2145: {"travel": "RB2145Trash/travel.png", "keep": "RB2145Trash/keep.png"},
}
DIRECTORIES = {2018: [".", "RB2018Recovery", "RB2018Weekend"], 2019: [".", "RB2019Rotate"],
               2022: [".", "RB2022Favorites"], 2023: [".", "RB2023Rename"], 2145: [".", "RB2145Trash"]}
RENAMED_PATH = "RB2023Rename/trip.png"

RENAME_SPECS = {2023: {"album": "RB2023Rename", "source_basename": "travel",
                      "destination_basename": "trip", "extension": "png",
                      "source_path": PATHS[2023]["travel"], "destination_path": RENAMED_PATH,
                      "protected_path": PATHS[2023]["keep"]}}
RESTORE_SPECS = {2018: {"recovery_album": "RB2018Recovery", "protected_album": "RB2018Weekend"}}
FAVORITE_SPECS = {2022: {"album": "RB2022Favorites"}}
ASSET_KINDS = {}


def operation_paths(source, task_id, params):
    """Validate the complete, scoped image roles before using instance data."""
    if (params["root"] != f"/sdcard/ResumeBench/{task_id}"
            or params["canonical_root"] != f"/storage/emulated/0/ResumeBench/{task_id}"
            or params["extension"] != "png"):
        raise ValueError("Invalid Gallery instance storage root or extension")
    if source == 2018:
        paths = {"restore": params["restore_path"], "keep_deleted": params["deleted_protected_path"],
                 "weekend": params["protected_path"]}
        albums = [params["recovery_album"], params["protected_album"]]
        expected_parents = [albums[0], albums[0], albums[1]]
    elif source == 2022:
        paths = {"target_a": params["first_target_path"], "target_b": params["second_target_path"],
                 "keep": params["protected_path"]}
        albums = [params["album"]]
        expected_parents = albums * 3
    else:
        raise ValueError("Unsupported Gallery parameter operation")
    if (len(set(albums)) != len(albums) or params["directories"] != [".", *albums]
            or any(not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", album) for album in albums)
            or len(set(paths.values())) != len(paths)
            or len({PurePosixPath(path).name for path in paths.values()}) != len(paths)
            or any(str(PurePosixPath(path).parent) != parent
                   or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*\.png", PurePosixPath(path).name)
                   for path, parent in zip(paths.values(), expected_parents))):
        raise ValueError("Invalid Gallery instance image paths")
    declared = {a["logical_role"]: a for a in params["assets"]}
    if (set(declared) != set(paths) or len(params["assets"]) != len(paths)
            or any(declared[role]["relative_path"] != path
                   or declared[role]["state"] != ("trash" if source == 2018 and role != "weekend" else "live")
                   or type(declared[role]["favorite"]) is not int or declared[role]["favorite"] != 0
                   for role, path in paths.items())
            or params["preserve_media"] != list(paths.values())):
        raise ValueError("Invalid Gallery instance assets or preservation contract")
    return paths


for _record in INSTANCE_RECORDS:
    if _record["source_task_id"] != 2023:
        _tid, _params = _record["task_id"], _record["parameters"]
        PATHS[_tid] = operation_paths(_record["source_task_id"], _tid, _params)
        DIRECTORIES[_tid] = list(_params["directories"])
        ASSET_KINDS[_tid] = {a["logical_role"]: a["kind"] for a in _params["assets"]}
        _specs = RESTORE_SPECS if _record["source_task_id"] == 2018 else FAVORITE_SPECS
        _specs[_tid] = deepcopy(_params)
        continue
    _tid, _params = _record["task_id"], _record["parameters"]
    _album = _params["album"]
    _source, _destination, _keeper = (_params[key] for key in ("source_path", "destination_path", "protected_path"))
    if (_params["extension"] != "png" or _params["directories"] != [".", _album]
            or _source != _album + "/" + _params["source_basename"] + ".png"
            or _destination != _album + "/" + _params["destination_basename"] + ".png"
            or _keeper != _album + "/keep.png" or len({_source, _destination, _keeper}) != 3):
        raise ValueError("Invalid Gallery rename instance paths")
    _assets = {a["logical_role"]: a for a in _params["assets"]}
    if (set(_assets) != {"target", "keeper"} or len(_params["assets"]) != 2
            or _assets["target"]["relative_path"] != _source
            or _assets["keeper"]["relative_path"] != _keeper):
        raise ValueError("Invalid Gallery rename instance assets")
    PATHS[_tid] = {"target": _source, "keep": _keeper}
    DIRECTORIES[_tid] = list(_params["directories"])
    ASSET_KINDS[_tid] = {"target": _assets["target"]["kind"], "keep": _assets["keeper"]["kind"]}
    RENAME_SPECS[_tid] = deepcopy(_params)


def asset_kind(task_id, role):
    return ASSET_KINDS.get(task_id, {}).get(role, role)


def image_asset(kind, *, clockwise=0):
    from PIL import Image, ImageDraw
    kind = {"target_a": "restore", "target_b": "weekend", "travel": "weekend"}.get(kind, kind)
    image = Image.new("RGB", (400, 400), "white")
    draw = ImageDraw.Draw(image)
    if kind == "arrow":
        draw.polygon([(160, 330), (240, 330), (240, 155), (310, 155),
                      (200, 40), (90, 155), (160, 155)], fill="#152c58")
        draw.rectangle((20, 20, 45, 45), fill="#e4502f")
    elif kind == "restore":
        draw.polygon([(200, 35), (345, 195), (200, 355), (55, 195)], fill="#e44730")
        draw.line([(200, 355), (160, 380), (240, 390)], fill="#163356", width=5)
    elif kind == "keep_deleted":
        draw.rectangle((65, 65, 335, 335), fill="#ffd14d")
        draw.rectangle((125, 125, 275, 275), fill="#80551b")
    elif kind == "weekend":
        draw.rectangle((0, 0, 399, 399), fill="#e5f6fc")
        draw.ellipse((200, 35, 350, 185), fill="#ffcb38")
        draw.polygon([(0, 330), (140, 100), (285, 330)], fill="#239b56")
        draw.rectangle((0, 330, 399, 399), fill="#2779bd")
    elif kind == "keep":
        draw.ellipse((65, 65, 335, 335), fill="#2b8bb8")
        draw.rectangle((185, 90, 215, 310), fill="white")
        draw.rectangle((90, 185, 310, 215), fill="white")
    else:
        raise ValueError("Unknown synthetic Gallery image")
    if clockwise not in (0, 90, 180, 270):
        raise ValueError("Only orthogonal fixture rotations are supported")
    if clockwise:
        image = image.transpose({90: Image.Transpose.ROTATE_270,
                                 180: Image.Transpose.ROTATE_180,
                                 270: Image.Transpose.ROTATE_90}[clockwise])
    output = io.BytesIO()
    image.save(output, format="PNG", optimize=False)
    return output.getvalue()


def assets(task_id):
    if task_id not in TASK_IDS or type(task_id) is not int:
        raise ValueError("Unsupported Gallery fixture task")
    return {path: image_asset(asset_kind(task_id, role)) for role, path in PATHS[task_id].items()}


def allowed_assets(task_id):
    """Exact original and declared final paths which a manifest may own."""
    original = assets(task_id)
    if task_id in RENAME_TASK_IDS:
        spec = RENAME_SPECS[task_id]
        original[spec["destination_path"]] = original[spec["source_path"]]
    return original


def file_rule(task_id, *, goal=False, checkpoint=False, ui_check=None):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise ValueError("Unsupported Gallery fixture task")
    if type(goal) is not bool or type(checkpoint) is not bool or (checkpoint and (task_id not in FAVORITE_TASK_IDS or goal)):
        raise ValueError("Only Gallery favorites tasks support a separate first-favorite checkpoint")
    media = {}
    for role, path in PATHS[task_id].items():
        if task_id in RENAME_TASK_IDS and goal and path == RENAME_SPECS[task_id]["source_path"]:
            path = RENAME_SPECS[task_id]["destination_path"]
        rotation = 90 if task_id == 2019 and goal and role == "arrow" else 0
        metadata = image_metadata(image_asset(asset_kind(task_id, role), clockwise=rotation))
        image_state = "trash" if task_id in RESTORE_TASK_IDS and role == "keep_deleted" else "live"
        if task_id in RESTORE_TASK_IDS and role == "restore" and not goal:
            image_state = "trash"
        if task_id in TRASH_TASK_IDS and goal and role == "travel":
            image_state = "trash"
        media[path] = {"state": image_state, **{k: metadata[k] for k in ("width", "height", "rgba_sha256")}}
        # The Gallery's PNG encoder can change compressed bytes when rotating;
        # final orientation/content is compared by every decoded RGBA pixel.
        if not (task_id == 2019 and goal and role == "arrow"):
            media[path]["sha256"] = metadata["sha256"]
        if task_id in FAVORITE_TASK_IDS | RENAME_TASK_IDS | TRASH_TASK_IDS | (RESTORE_TASK_IDS - {2018}):
            selected = FAVORITE_SPECS.get(task_id, {}).get('replay_favorites', ['target_a'])
            media[path]["favorite"] = int(task_id in FAVORITE_TASK_IDS and (
                (goal and role in ("target_a", "target_b")) or (checkpoint and role in selected)))
    rule = {"source": SOURCE, "package": PACKAGE, "root": f"/sdcard/ResumeBench/{task_id}",
            "expectation": "media_set", "directories": deepcopy(DIRECTORIES[task_id]), "media": media}
    if goal:
        rule["preserve_media"] = list(media) if task_id in RESTORE_TASK_IDS | FAVORITE_TASK_IDS | TRASH_TASK_IDS else [PATHS[task_id]["keep"]]
        if task_id in RENAME_TASK_IDS:
            spec = RENAME_SPECS[task_id]
            rule["preserve_media_from"] = {spec["destination_path"]: spec["source_path"]}
    if ui_check is not None:
        rule["ui_check"] = ui_check
    if goal:
        from resumebench.core.instances import get_instance
        record = get_instance(task_id)
        if record and record['parameters'].get('takeover_variant') == 'additional_favorite':
            rule['user_favorite'] = record['parameters']['protected_path']
    return rule


# Pin parameter metadata to the generated bytes before any device write.
for _record in INSTANCE_RECORDS:
    for _asset in _record["parameters"]["assets"]:
        _actual = image_metadata(image_asset(_asset["kind"]))
        if any(_actual[key] != _asset[key] for key in ("width", "height", "sha256", "rgba_sha256")):
            raise ValueError("Gallery instance asset fingerprint mismatch")
    _allowed = {path: image_metadata(data)["sha256"] for path, data in allowed_assets(_record["task_id"]).items()}
    if _allowed != _record["parameters"]["allowed_files_sha256"]:
        raise ValueError("Gallery instance ownership fingerprint mismatch")
