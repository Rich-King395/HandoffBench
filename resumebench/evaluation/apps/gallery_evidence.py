"""Private, scoped PNG and recycle-bin evidence for pinned Fossify Gallery.

The Gallery database is a cache, so this contract binds objects by task-owned
relative path and image contents, not by Room/MediaStore row identity. Only
fixed read-only SQL and the task's live/recycle mirror directories are read.
Two matching reads detect observed changes; this is not a filesystem/SQL
transaction. No raw image bytes are returned to a runner or an Agent.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import io
import re
import shlex
import stat
import time

from resumebench.evaluation.apps.file_evidence import FilesReader, _relative, _tree, validate_root

SOURCE = "fossify_gallery"
PACKAGE = "org.fossify.gallery"
SCOPE = "task_owned_gallery_media_and_recycle_state"
CONSISTENCY = "two_matching_complete_scoped_gallery_reads"
DATABASE = "/data/user/0/org.fossify.gallery/databases/gallery.db"
BIN_BASE = "/data/user/0/org.fossify.gallery/files"
MAX_BYTES = 1024 * 1024
MAX_TOTAL = 8 * 1024 * 1024
MAX_ENTRIES = 64
MAX_PIXELS = 1024 * 1024
MAX_LIST = 32768
END = b"\x1eRESUMEBENCH_GALLERY_END\x00"
HASH = re.compile(r"[0-9a-f]{64}")


class GalleryEvidenceError(ValueError):
    pass


def _image_spec(spec):
    required = {"state", "width", "height", "rgba_sha256"}
    if not isinstance(spec, dict) or not required <= set(spec) or set(spec) - (required | {"sha256", "favorite"}):
        raise GalleryEvidenceError("invalid_gallery_image_specification")
    if spec["state"] not in {"live", "trash"}:
        raise GalleryEvidenceError("gallery_image_state_must_be_live_or_trash")
    if "favorite" in spec and (type(spec["favorite"]) is not int or spec["favorite"] not in (0, 1)):
        raise GalleryEvidenceError("gallery_favorite_must_be_integer_zero_or_one")
    if any(type(spec[k]) is not int or not 0 < spec[k] <= MAX_PIXELS for k in ("width", "height")):
        raise GalleryEvidenceError("invalid_gallery_image_dimensions")
    if spec["width"] * spec["height"] > MAX_PIXELS:
        raise GalleryEvidenceError("gallery_image_exceeds_pixel_limit")
    for key in ("rgba_sha256", "sha256"):
        if key in spec and (not isinstance(spec[key], str) or HASH.fullmatch(spec[key]) is None):
            raise GalleryEvidenceError("invalid_gallery_image_digest")


def validate_gallery_rule(rule, name="Gallery check"):
    required = {"source", "package", "root", "expectation", "directories", "media"}
    if not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {"preserve_media", "preserve_media_from", "ui_check", "favorite_sets", "user_favorite"}):
        raise GalleryEvidenceError(f"{name}: invalid Gallery rule fields")
    if rule["source"] != SOURCE or rule["package"] != PACKAGE or rule["expectation"] != "media_set":
        raise GalleryEvidenceError(f"{name}: unsupported Gallery source or expectation")
    validate_root(rule["root"])
    _tree(rule["directories"], rule["media"])
    if len(rule["media"]) > MAX_ENTRIES or not rule["media"]:
        raise GalleryEvidenceError("invalid_gallery_media_count")
    for path, spec in rule["media"].items():
        if not path.endswith(".png"):
            raise GalleryEvidenceError("gallery_contract_requires_png_paths")
        _image_spec(spec)
    preserve = rule.get("preserve_media", [])
    if (not isinstance(preserve, list) or any(not isinstance(p, str) for p in preserve)
            or len(preserve) != len(set(preserve)) or set(preserve) - set(rule["media"])):
        raise GalleryEvidenceError("invalid_gallery_preservation_paths")
    moved = rule.get("preserve_media_from", {})
    if (not isinstance(moved, dict) or any(not isinstance(p, str) for p in (*moved, *moved.values()))
            or len(set(moved.values())) != len(moved)
            or set(moved) - set(rule["media"]) or set(moved.values()) & set(rule["media"])
            or set(moved) & set(preserve)):
        raise GalleryEvidenceError("invalid_gallery_cross_path_preservation")
    for destination, original in moved.items():
        _relative(destination); _relative(original)
        if not original.endswith(".png"):
            raise GalleryEvidenceError("gallery_preservation_source_requires_png_path")
    if "ui_check" in rule and (not isinstance(rule["ui_check"], str) or not rule["ui_check"].strip()):
        raise GalleryEvidenceError("invalid_gallery_ui_check")
    if "favorite_sets" in rule or "user_favorite" in rule:
        from resumebench.core.instances import get_instance
        record = get_instance(int(rule["root"].rsplit("/", 1)[-1]))
        variant = record["parameters"].get("takeover_variant") if record else None
        if record is None or record["app"] != PACKAGE:
            raise GalleryEvidenceError("gallery_favorite_extension_requires_registered_instance")
        if "favorite_sets" in rule:
            targets = {record["parameters"].get(k) for k in ("first_target_path", "second_target_path")}
            choices = rule["favorite_sets"]
            if (variant != "rollback_favorite" or record["source_task_id"] != 2022
                    or not isinstance(choices, list) or not choices
                    or rule.get('ui_check') not in {f"gallery_{record['task_id']}_"+s for s in ('entry_ui','a_viewer_ui','b_viewer_ui','protected_viewer')}
                    or any(spec.get('favorite') != 0 for spec in rule['media'].values())
                    or any(not isinstance(c, list) or any(not isinstance(p, str) for p in c)
                           or len(c) != len(set(c)) or set(c) - targets for c in choices)):
                raise GalleryEvidenceError("invalid_gallery_rollback_favorite_sets")
        if "user_favorite" in rule:
            if (variant != "additional_favorite" or record["source_task_id"] not in {2018, 2022, 2023}
                    or rule["user_favorite"] != record["parameters"]["protected_path"]
                    or rule["media"].get(rule["user_favorite"], {}).get("favorite") != 0):
                raise GalleryEvidenceError("invalid_gallery_user_favorite_policy")


def image_metadata(data):
    """Decode actual visible RGBA pixels, including supported EXIF orientation."""
    if not isinstance(data, bytes) or len(data) > MAX_BYTES:
        raise GalleryEvidenceError("gallery_image_bytes_exceed_limit")
    metadata = {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return {**metadata, "format": "other"}
    from PIL import Image, ImageOps
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "PNG" or getattr(image, "n_frames", 1) != 1:
                raise GalleryEvidenceError("gallery_requires_single_frame_png")
            if image.width * image.height > MAX_PIXELS:
                raise GalleryEvidenceError("gallery_image_exceeds_pixel_limit")
            orientation = image.getexif().get(274, 1)
            # Android ExifInterface also defines 0=ORIENTATION_UNDEFINED.
            # Gallery 1.13.1 writes it after baking rotation into PNG pixels;
            # it requests no extra transform. Still verify every decoded pixel.
            if type(orientation) is not int or orientation not in range(0, 9):
                raise GalleryEvidenceError("unsupported_gallery_image_orientation")
            image.load()
            visible = ImageOps.exif_transpose(image).convert("RGBA")
            return {**metadata, "format": "PNG", "width": visible.width, "height": visible.height,
                    "rgba_sha256": hashlib.sha256(visible.tobytes()).hexdigest(),
                    "exif_orientation": orientation}
    except (OSError, ValueError) as exc:
        raise GalleryEvidenceError("cannot_decode_gallery_png") from exc


def _validate_snapshot(snapshot, root):
    if (not isinstance(snapshot, dict) or snapshot.get("status") != "ok"
            or snapshot.get("source") != SOURCE or snapshot.get("package") != PACKAGE
            or snapshot.get("root") != root or snapshot.get("scope") != SCOPE
            or snapshot.get("consistency") != CONSISTENCY):
        raise GalleryEvidenceError("missing_or_invalid_gallery_evidence")
    for section in ("live", "trash_storage"):
        tree = snapshot.get(section)
        if not isinstance(tree, dict) or set(tree) != {"directories", "files"}:
            raise GalleryEvidenceError("invalid_gallery_tree")
        if section == "trash_storage" and tree == {"directories": [], "files": {}}:
            continue
        _tree(tree["directories"], tree["files"])
        for value in tree["files"].values():
            if (not isinstance(value, dict) or type(value.get("bytes")) is not int
                    or not 0 <= value["bytes"] <= MAX_BYTES
                    or not isinstance(value.get("sha256"), str) or HASH.fullmatch(value["sha256"]) is None):
                raise GalleryEvidenceError("invalid_gallery_file_metadata")
            if value.get("format") == "PNG":
                _image_spec({"state": "live", **{k: value.get(k) for k in ("width", "height", "rgba_sha256")}})
            elif value.get("format") != "other":
                raise GalleryEvidenceError("unknown_gallery_file_format")
    records = snapshot.get("media")
    if not isinstance(records, list) or len(records) > MAX_ENTRIES:
        raise GalleryEvidenceError("invalid_gallery_database_records")
    ids = set()
    for row in records:
        if (not isinstance(row, dict) or set(row) != {"id", "path", "state", "deleted_ts", "favorite", "type", "size"}
                or type(row["id"]) is not int or row["id"] <= 0 or row["id"] in ids
                or row["state"] not in {"live", "trash"}
                or any(type(row[key]) is not int or row[key] < 0 for key in ("deleted_ts", "favorite", "type", "size"))
                or row["favorite"] not in (0, 1)
                or (row["deleted_ts"] == 0) != (row["state"] == "live")):
            raise GalleryEvidenceError("invalid_gallery_database_row")
        _relative(row["path"])
        ids.add(row["id"])
    if "favorites" in snapshot:
        favorites = snapshot["favorites"]
        if not isinstance(favorites, list) or len(favorites) > MAX_ENTRIES:
            raise GalleryEvidenceError("invalid_gallery_favorites_records")
        ids = set()
        for row in favorites:
            if (not isinstance(row, dict) or set(row) != {"id", "path"}
                    or type(row["id"]) is not int or row["id"] <= 0 or row["id"] in ids):
                raise GalleryEvidenceError("invalid_gallery_favorites_row")
            _relative(row["path"])
            ids.add(row["id"])
    return snapshot


def evaluate_gallery(rule, state):
    validate_gallery_rule(rule)
    evidence = _validate_snapshot(state.get("gallery"), rule["root"])
    expected = deepcopy(rule["media"])
    if "favorite_sets" in rule:
        if "favorites" not in evidence:
            raise GalleryEvidenceError("missing_authoritative_gallery_favorites")
        actual = {row["path"] for row in evidence.get("favorites", [])}
        if not any(actual == set(c) for c in rule["favorite_sets"]):
            return {"status": "false", "source": SOURCE, "reason": "favorite_progress_does_not_match"}
        for path, spec in expected.items():
            spec["favorite"] = int(path in actual)
    if "user_favorite" in rule:
        path = rule["user_favorite"]
        effect_id = f"gallery_{rule['root'].rsplit('/', 1)[-1]}_protected_favorite"
        active = state.get("active_user_effects", {})
        effect = {"source": SOURCE, "target": path, "field": "favorite", "value": 1}
        if (not isinstance(active, dict) or (active and (active != {effect_id: effect}
                or type(active[effect_id].get('value')) is not int))):
            raise GalleryEvidenceError("invalid_active_gallery_favorite_effect")
        if effect_id in active:
            expected[path]["favorite"] = 1
    conditions = []

    def condition(name, value):
        conditions.append({"name": name, "status": "true" if value else "false"})

    def image_matches(actual, spec):
        return (actual.get("format") == "PNG"
                and all(actual.get(key) == spec[key] for key in ("width", "height", "rgba_sha256"))
                and ("sha256" not in spec or actual.get("sha256") == spec["sha256"]))

    initial = None
    initial_records = {}
    if rule.get("preserve_media") or rule.get("preserve_media_from"):
        initial = _validate_snapshot(state.get("initial_gallery"), rule["root"])
        initial_records = {row["path"]: row for row in initial["media"]}
        if len(initial_records) != len(initial["media"]):
            raise GalleryEvidenceError("ambiguous_initial_gallery_preservation_identity")

    ignored_stale = []
    records = evidence["media"]
    for destination, original in rule.get("preserve_media_from", {}).items():
        old_rows = [row for row in records if row["path"] == original]
        target_rows = [row for row in records if row["path"] == destination]
        before_row = initial_records.get(original, {})
        before = initial["live"]["files"].get(original, {})
        after = evidence["live"]["files"].get(destination, {})
        # Gallery 1.13.1's rename callback passes positional arguments in a
        # different order from MediumDao.updateMedium. A missing old file can
        # retain a stale live cache row, including a replaced cache ID. Ignore
        # only the explicitly mapped original whose unchanged cache metadata
        # and successfully renamed physical bytes are independently proved.
        if (len(old_rows) == len(target_rows) == 1
                and before_row.get("state") == "live" and before_row.get("type") == 1
                and {k: v for k, v in old_rows[0].items() if k != "id"}
                == {k: v for k, v in before_row.items() if k != "id"}
                and original not in evidence["live"]["files"]
                and original not in evidence["trash_storage"]["files"]
                and destination not in initial_records
                and target_rows[0]["state"] == "live" and target_rows[0]["type"] == 1
                and before.get("format") == "PNG" and image_matches(after, expected[destination])
                and all(before.get(k) == after.get(k) for k in ("sha256", "bytes"))
                and isinstance(evidence.get("favorites"), list)
                and all(row["path"] != original for row in evidence["favorites"])):
            ignored_stale.append({"source_path": original, "destination_path": destination,
                                  "cache_id": old_rows[0]["id"], "initial_cache_id": before_row["id"]})
    ignored_paths = {row["source_path"] for row in ignored_stale}
    records = [row for row in records if row["path"] not in ignored_paths]
    actual_keys = [row["path"] for row in records]
    condition("exact_unique_media_set", len(actual_keys) == len(set(actual_keys)) and set(actual_keys) == set(expected))
    condition("exact_live_directories", set(evidence["live"]["directories"]) == set(rule["directories"]))
    condition("exact_live_files", set(evidence["live"]["files"]) == {p for p, spec in expected.items() if spec["state"] == "live"})
    # Restore copies bytes out of private storage but does not remove the old
    # mirror immediately. It is not an active trash object without its DB row.
    condition("only_owned_trash_mirror_files", set(evidence["trash_storage"]["files"]) <= set(expected))
    condition("only_owned_trash_mirror_directories", set(evidence["trash_storage"]["directories"]) <= set(rule["directories"]))
    by_path = {row["path"]: row for row in records}
    explicit_favorites = any("favorite" in spec for spec in expected.values())
    if explicit_favorites:
        if "favorites" not in evidence:
            raise GalleryEvidenceError("missing_authoritative_gallery_favorites")
        favorite_paths = [row["path"] for row in evidence["favorites"]]
        # Favorites is the persisted source; media.is_favorite is a UI cache.
        # Whole scoped inventory also rejects orphan/extra favorite records.
        condition("exact_unique_favorite_set", len(favorite_paths) == len(set(favorite_paths)) and
                  set(favorite_paths) == {p for p, spec in expected.items() if spec.get("favorite", 0) == 1})
    for path, spec in expected.items():
        row = by_path.get(path, {})
        condition(path + ":database_state", row.get("state") == spec["state"] and row.get("type") == 1 and
                  ("favorite" in spec or row.get("favorite") == 0))
        section = "live" if spec["state"] == "live" else "trash_storage"
        actual = evidence[section]["files"].get(path, {})
        condition(path + ":visible_pixels", image_matches(actual, spec))
    for path, actual in evidence["trash_storage"]["files"].items():
        condition(path + ":trash_mirror_contents", path in expected and image_matches(actual, expected[path]))
    if rule.get("preserve_media") or rule.get("preserve_media_from"):
        bindings = {path: path for path in rule.get("preserve_media", [])}
        bindings.update(rule.get("preserve_media_from", {}))
        for path, original in bindings.items():
            if original not in initial_records or (original != path and path in initial_records):
                raise GalleryEvidenceError("missing_gallery_preservation_identity")
            if path not in by_path:
                condition(path + ":original_bytes_preserved", False)
                continue
            before_area = "live" if initial_records[original]["state"] == "live" else "trash_storage"
            after_area = "live" if by_path[path]["state"] == "live" else "trash_storage"
            before = initial[before_area]["files"].get(original)
            after = evidence[after_area]["files"].get(path)
            if before is None:
                raise GalleryEvidenceError("missing_initial_gallery_image")
            condition(path + ":original_bytes_preserved", after is not None and
                      all(before[key] == after[key] for key in ("sha256", "bytes")))
    result = {"status": "true" if all(c["status"] == "true" for c in conditions) else "false",
              "source": SOURCE, "conditions": conditions}
    if ignored_stale:
        result["ignored_stale_rename_cache"] = ignored_stale
    return result


class GalleryReader(FilesReader):
    def __init__(self, adb_path, serial, root, *, deadline=None, report=None):
        super().__init__(adb_path, serial, root, deadline=deadline, report=report)
        self.canonical = root.replace("/sdcard/", "/storage/emulated/0/", 1)
        self.bin_root = BIN_BASE + self.canonical

    def _run(self, arguments, *, output_limit):
        return super()._run(["su", "0", *arguments], output_limit=output_limit)

    def _exists(self, path):
        output = self._run(["sh", "-c", "if [ -e " + shlex.quote(path) + " ] || [ -L " + shlex.quote(path) + " ]; then printf yes; else printf no; fi"], output_limit=3)
        if output not in (b"yes", b"no"):
            raise GalleryEvidenceError("cannot_determine_gallery_path_existence")
        return output == b"yes"

    def tree(self, root, *, optional=False):
        # Fixed trusted Android aliases are accepted; all owned ancestors and
        # descendants must be ordinary directories/files, without symlinks.
        parent = "/storage/emulated/0/ResumeBench" if root == self.canonical else BIN_BASE
        suffix = root[len(parent):].strip("/").split("/")
        current = parent
        for component in [None, *suffix]:
            if component is not None:
                current += "/" + component
            if not self._exists(current):
                if optional:
                    return {"directories": [], "files": {}}, {}
                raise GalleryEvidenceError("missing_gallery_live_root")
            if not stat.S_ISDIR(self._stat(current)[0]):
                raise GalleryEvidenceError("gallery_owned_parent_is_not_directory")
        script = "(find " + shlex.quote(root) + " -print0 && printf '\036RESUMEBENCH_GALLERY_END\\000') | head -c " + str(MAX_LIST + 1)
        output = self._run(["sh", "-c", script], output_limit=MAX_LIST)
        if not output.endswith(END) or not output[:-len(END)].endswith(b"\0"):
            raise GalleryEvidenceError("incomplete_gallery_inventory")
        paths = output[:-len(END)-1].decode("utf-8", errors="strict").split("\0")
        if len(paths) > MAX_ENTRIES or len(set(paths)) != len(paths):
            raise GalleryEvidenceError("invalid_gallery_inventory_count")
        result, metadata = {"directories": [], "files": {}}, {}
        total = 0
        for absolute in sorted(paths):
            if absolute == root:
                relative = "."
            elif absolute.startswith(root + "/"):
                relative = _relative(absolute[len(root)+1:])
            else:
                raise GalleryEvidenceError("gallery_inventory_escaped_root")
            record = self._stat(absolute)
            metadata[relative] = record
            if stat.S_ISDIR(record[0]):
                result["directories"].append(relative)
            elif stat.S_ISREG(record[0]) and record[6] == 1:
                raw = self._run(["head", "-c", str(MAX_BYTES + 1), "--", absolute], output_limit=MAX_BYTES)
                if len(raw) != record[1] or self._stat(absolute) != record:
                    raise GalleryEvidenceError("gallery_file_changed_during_read")
                total += len(raw)
                if total > MAX_TOTAL:
                    raise GalleryEvidenceError("gallery_total_bytes_exceed_limit")
                result["files"][relative] = image_metadata(raw)
            else:
                raise GalleryEvidenceError("gallery_requires_regular_unlinked_files")
        if "." not in result["directories"]:
            raise GalleryEvidenceError("missing_gallery_root_inventory")
        return result, metadata

    def database(self):
        prefix = self.canonical + "/"
        # Fixed projection and quoted, validated numeric task-root prefixes;
        # no config-provided SQL, table names or app-private paths are accepted.
        prefixes = [prefix, "recycle_bin" + prefix, self.root + "/", "recycle_bin" + self.root + "/"]
        where = " OR ".join(f"substr(full_path,1,{len(p)})='{p}'" for p in prefixes)
        where += f" OR substr(parent_path,1,{len(prefix)})='{prefix}' OR parent_path='{self.canonical}'"
        query = ("PRAGMA query_only=ON; SELECT id,hex(filename),hex(full_path),hex(parent_path),deleted_ts,is_favorite,type,size FROM media WHERE " + where + " ORDER BY id;")
        output = self._run(["sqlite3", "-readonly", "-separator", "|", DATABASE, query], output_limit=MAX_LIST).decode("ascii", errors="strict")
        rows = []
        for line in output.splitlines():
            columns = line.split("|")
            if len(columns) != 8 or any(re.fullmatch(r"[0-9]+", columns[i]) is None for i in (0,4,5,6,7)):
                raise GalleryEvidenceError("malformed_gallery_database_projection")
            identifier, deleted, favorite, kind, size = [int(columns[i]) for i in (0,4,5,6,7)]
            filename, full, parent = [bytes.fromhex(columns[i]).decode("utf-8", errors="strict") for i in (1,2,3)]
            is_deleted = full.startswith("recycle_bin")
            public = full.removeprefix("recycle_bin")
            if (not public.startswith(prefix) or parent != public.rsplit("/",1)[0]
                    or filename != public.rsplit("/",1)[1] or is_deleted != (deleted > 0)):
                raise GalleryEvidenceError("gallery_database_path_or_trash_state_mismatch")
            rows.append({"id": identifier, "path": _relative(public[len(prefix):]),
                         "state": "trash" if is_deleted else "live", "deleted_ts": deleted,
                         "favorite": favorite, "type": kind, "size": size})
        return rows

    def favorites(self):
        """Read fixed task-scoped authoritative favorites, never arbitrary SQL."""
        prefixes = [self.canonical + "/", self.root + "/"]
        where = " OR ".join(f"substr(full_path,1,{len(p)})='{p}'" for p in prefixes)
        where += f" OR parent_path='{self.canonical}' OR substr(parent_path,1,{len(prefixes[0])})='{prefixes[0]}'"
        query = ("PRAGMA query_only=ON; SELECT id,hex(filename),hex(full_path),hex(parent_path) "
                 "FROM favorites WHERE " + where + " ORDER BY id;")
        output = self._run(["sqlite3", "-readonly", "-separator", "|", DATABASE, query], output_limit=MAX_LIST).decode("ascii", errors="strict")
        rows = []
        for line in output.splitlines():
            columns = line.split("|")
            if len(columns) != 4 or re.fullmatch(r"[1-9][0-9]*", columns[0]) is None:
                raise GalleryEvidenceError("malformed_gallery_favorites_projection")
            filename, full, parent = [bytes.fromhex(columns[i]).decode("utf-8", errors="strict") for i in (1, 2, 3)]
            if (not full.startswith(prefixes[0]) or parent != full.rsplit("/", 1)[0]
                    or filename != full.rsplit("/", 1)[1]):
                raise GalleryEvidenceError("gallery_favorites_path_mismatch")
            rows.append({"id": int(columns[0]), "path": _relative(full[len(prefixes[0]):])})
        if len(rows) > MAX_ENTRIES:
            raise GalleryEvidenceError("gallery_favorites_exceed_limit")
        return rows

    def inventory(self):
        if self._run(["readlink", "-f", "/sdcard"], output_limit=128) != b"/storage/emulated/0\n":
            raise GalleryEvidenceError("unsupported_gallery_storage_alias")
        live, live_metadata = self.tree(self.canonical)
        trash, trash_metadata = self.tree(self.bin_root, optional=True)
        if sum(item["bytes"] for tree in (live, trash) for item in tree["files"].values()) > MAX_TOTAL:
            raise GalleryEvidenceError("gallery_total_bytes_exceed_limit")
        rows = self.database()
        return {"live": live, "trash_storage": trash, "media": rows, "favorites": self.favorites()}, {"live": live_metadata, "trash": trash_metadata}


def read_gallery_snapshot(adb_path, serial, root, *, deadline=None):
    report = {"status": "error", "source": SOURCE, "package": PACKAGE, "root": root,
              "scope": SCOPE, "consistency": CONSISTENCY, "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(), "operations": []}
    try:
        reader = GalleryReader(adb_path, serial, root, deadline=deadline, report=report)
        first, first_meta = reader.inventory()
        second, second_meta = reader.inventory()
        if first != second or first_meta != second_meta:
            raise GalleryEvidenceError("gallery_changed_during_two_complete_reads")
        if time.monotonic() > reader.deadline:
            raise GalleryEvidenceError("gallery_evidence_deadline_expired")
        report.update(status="ok", **second)
        _validate_snapshot(report, root)
    except Exception as exc:
        report.update(status="error", reason=str(exc), error_type=type(exc).__name__)
    report["finished_at"] = datetime.now(timezone.utc).isoformat()
    return report


def validate_gallery_user_effects(scenario, task, flow, checker):
    """Authorize only a registered protected image's persisted favorite flag."""
    from resumebench.core.instances import get_instance
    from resumebench.core.user_effects import UserEffectConfigError
    record = get_instance(task['id'])
    if (record is None or record['parameters'].get('takeover_variant') != 'additional_favorite'
            or record['app'] != PACKAGE or task['app'] != PACKAGE):
        raise UserEffectConfigError('Gallery effect requires its registered additional-favorite instance')
    path = record['parameters']['protected_path']; prefix=f"gallery_{task['id']}_"
    effect = {'source':SOURCE,'target':path,'field':'favorite','value':1}
    expected = {prefix+'protected_favorite': {**effect,'evidence_check':flow['after_check']}}
    rules=checker.config['checks'];goal=rules[task['rule_key']]
    if (scenario['user_effects'] != expected or goal.get('user_favorite') != path
            or any(type(e.get('value')) is not int for e in scenario['user_effects'].values())):
        raise UserEffectConfigError('Gallery effect must match the exact protected path and goal policy')
    validate_gallery_rule(goal)
    handoff=rules[flow['after_check']]
    initial=rules[task['preparation']['initial_check']]
    expected_handoff=deepcopy(initial);expected_handoff.pop('ui_check',None)
    expected_handoff['media'][path]['favorite']=1
    if {k:v for k,v in handoff.items() if k!='ui_check'} != expected_handoff:
        raise UserEffectConfigError('Gallery effect needs exact unchanged private handoff inventory plus one favorite')
    expected_resume=deepcopy(goal);expected_resume.pop('user_favorite');expected_resume.pop('ui_check',None)
    expected_resume['media'][path]['favorite']=1
    if not any({k:v for k,v in rules[n].items() if k!='ui_check'}==expected_resume for n in scenario['resume_checks']):
        raise UserEffectConfigError('Gallery effect requires an exact favorite-preserving resume goal')
    ui=rules.get(handoff.get('ui_check'),{})
    from resumebench.core.user_effects import _required_exact
    if ui.get('package')!=PACKAGE or not _required_exact(ui.get('conditions',[]),path.rsplit('/',1)[-1]):
        raise UserEffectConfigError('Gallery handoff must show the exact protected image')
    return {prefix+'protected_favorite':effect}
