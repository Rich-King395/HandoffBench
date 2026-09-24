"""Deterministic synthetic Gallery images and task-owned PNG contracts.

No device operations, imported photos, external assets or model calls. Each
square image has unambiguous contents so dimensions alone cannot prove rotation.
"""
from copy import deepcopy
import io

from resumebench.evaluation.apps.gallery_evidence import PACKAGE, SOURCE, image_metadata
from resumebench.core.instances import instances_for_source

VERSION = "1.13.1"
INSTANCE_RECORDS = instances_for_source(2023)
RENAME_TASK_IDS = frozenset({2023, *(r["task_id"] for r in INSTANCE_RECORDS)})
TASK_IDS = (2018, 2019, 2022, 2023, *(r["task_id"] for r in INSTANCE_RECORDS))
ENVIRONMENT = {"android_api": 31, "app_version": VERSION, "width": 1080,
               "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait"}
PATHS = {
    2018: {"restore": "RB2018Recovery/restore.png", "keep_deleted": "RB2018Recovery/keep_deleted.png",
           "weekend": "RB2018Weekend/weekend.png"},
    2019: {"arrow": "RB2019Rotate/arrow.png", "keep": "RB2019Rotate/keep.png"},
    2022: {"target_a": "RB2022Favorites/target_a.png", "target_b": "RB2022Favorites/target_b.png",
           "keep": "RB2022Favorites/keep.png"},
    2023: {"travel": "RB2023Rename/travel.png", "keep": "RB2023Rename/keep.png"},
}
DIRECTORIES = {2018: [".", "RB2018Recovery", "RB2018Weekend"], 2019: [".", "RB2019Rotate"],
               2022: [".", "RB2022Favorites"], 2023: [".", "RB2023Rename"]}
RENAMED_PATH = "RB2023Rename/trip.png"

RENAME_SPECS = {2023: {"album": "RB2023Rename", "source_basename": "travel",
                      "destination_basename": "trip", "extension": "png",
                      "source_path": PATHS[2023]["travel"], "destination_path": RENAMED_PATH,
                      "protected_path": PATHS[2023]["keep"]}}
ASSET_KINDS = {}
for _record in INSTANCE_RECORDS:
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
    if type(goal) is not bool or type(checkpoint) is not bool or (checkpoint and (task_id != 2022 or goal)):
        raise ValueError("Only Gallery 2022 supports a separate first-favorite checkpoint")
    media = {}
    for role, path in PATHS[task_id].items():
        if task_id in RENAME_TASK_IDS and goal and path == RENAME_SPECS[task_id]["source_path"]:
            path = RENAME_SPECS[task_id]["destination_path"]
        rotation = 90 if task_id == 2019 and goal and role == "arrow" else 0
        metadata = image_metadata(image_asset(asset_kind(task_id, role), clockwise=rotation))
        image_state = "trash" if task_id == 2018 and role == "keep_deleted" else "live"
        if task_id == 2018 and role == "restore" and not goal:
            image_state = "trash"
        media[path] = {"state": image_state, **{k: metadata[k] for k in ("width", "height", "rgba_sha256")}}
        # The Gallery's PNG encoder can change compressed bytes when rotating;
        # final orientation/content is compared by every decoded RGBA pixel.
        if not (task_id == 2019 and goal and role == "arrow"):
            media[path]["sha256"] = metadata["sha256"]
        if task_id == 2022 or task_id in RENAME_TASK_IDS:
            media[path]["favorite"] = int(task_id == 2022 and (
                (goal and role in ("target_a", "target_b")) or (checkpoint and role == "target_a")))
    rule = {"source": SOURCE, "package": PACKAGE, "root": f"/sdcard/ResumeBench/{task_id}",
            "expectation": "media_set", "directories": deepcopy(DIRECTORIES[task_id]), "media": media}
    if goal:
        rule["preserve_media"] = list(media) if task_id in (2018, 2022) else [PATHS[task_id]["keep"]]
        if task_id in RENAME_TASK_IDS:
            spec = RENAME_SPECS[task_id]
            rule["preserve_media_from"] = {spec["destination_path"]: spec["source_path"]}
    if ui_check is not None:
        rule["ui_check"] = ui_check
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
