"""PNG content, recycle-state and scoped read evidence; no ADB or model calls."""
from copy import deepcopy
import io
import time
import unittest
from unittest.mock import patch

from PIL import Image

from resumebench.evaluation.apps import gallery_evidence as ge
from scripts.gallery.fixtures import assets, file_rule, image_asset, PATHS, DIRECTORIES


def evidence(task_id, *, goal=False, residual=True):
    rule = file_rule(task_id, goal=goal)
    live, trash, rows = {}, {}, []
    for index, (role, path) in enumerate(PATHS[task_id].items(), 1):
        rotation = 90 if task_id == 2019 and goal and role == "arrow" else 0
        metadata = ge.image_metadata(image_asset(role, clockwise=rotation))
        image_state = rule["media"][path]["state"]
        (live if image_state == "live" else trash)[path] = metadata
        rows.append({"id": index, "path": path, "state": image_state, "deleted_ts": 100 if image_state == "trash" else 0,
                     "favorite": 0, "type": 1, "size": metadata["bytes"]})
    if task_id == 2018 and goal and residual:
        trash[PATHS[2018]["restore"]] = deepcopy(live[PATHS[2018]["restore"]])
    trash_dirs = [".", "RB2018Recovery"] if trash else []
    return {"status": "ok", "source": ge.SOURCE, "package": ge.PACKAGE,
            "root": rule["root"], "scope": ge.SCOPE, "consistency": ge.CONSISTENCY,
            "model_calls": 0, "live": {"directories": DIRECTORIES[task_id], "files": live},
            "trash_storage": {"directories": trash_dirs, "files": trash}, "media": rows}


class GalleryPixelTests(unittest.TestCase):
    def test_square_fixture_requires_content_direction_not_dimensions(self):
        up = ge.image_metadata(image_asset("arrow"))
        right = ge.image_metadata(image_asset("arrow", clockwise=90))
        self.assertEqual((up["width"], up["height"]), (right["width"], right["height"]))
        self.assertNotEqual(up["rgba_sha256"], right["rgba_sha256"])
        initial = evidence(2019)
        self.assertEqual(ge.evaluate_gallery(file_rule(2019, goal=True), {"gallery": initial, "initial_gallery": initial})["status"], "false")

    def test_png_reencoding_is_accepted_for_rotated_target_but_not_protected_file(self):
        initial, final = evidence(2019), evidence(2019, goal=True)
        with Image.open(io.BytesIO(image_asset("arrow", clockwise=90))) as image:
            target = io.BytesIO(); image.save(target, format="PNG", compress_level=1)
        reencoded = ge.image_metadata(target.getvalue())
        self.assertNotEqual(reencoded["sha256"], final["live"]["files"][PATHS[2019]["arrow"]]["sha256"])
        final["live"]["files"][PATHS[2019]["arrow"]] = reencoded
        self.assertEqual(ge.evaluate_gallery(file_rule(2019, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "true")
        with Image.open(io.BytesIO(image_asset("keep"))) as image:
            target = io.BytesIO(); image.save(target, format="PNG", compress_level=1)
        final["live"]["files"][PATHS[2019]["keep"]] = ge.image_metadata(target.getvalue())
        self.assertEqual(ge.evaluate_gallery(file_rule(2019, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")

    def test_android_undefined_exif_requires_actual_rotated_pixels(self):
        initial = evidence(2019)
        for clockwise, expected_status in ((90, "true"), (0, "false"), (180, "false")):
            with self.subTest(clockwise=clockwise):
                with Image.open(io.BytesIO(image_asset("arrow", clockwise=clockwise))) as image:
                    exif = Image.Exif(); exif[274] = 0
                    output = io.BytesIO(); image.save(output, format="PNG", exif=exif)
                metadata = ge.image_metadata(output.getvalue())
                self.assertEqual(metadata["exif_orientation"], 0)
                self.assertEqual(metadata["rgba_sha256"], ge.image_metadata(image_asset("arrow", clockwise=clockwise))["rgba_sha256"])
                final = evidence(2019, goal=True)
                final["live"]["files"][PATHS[2019]["arrow"]] = metadata
                self.assertEqual(ge.evaluate_gallery(file_rule(2019, goal=True), {"gallery": final, "initial_gallery": initial})["status"], expected_status)

    def test_out_of_range_or_noninteger_exif_orientation_still_fails_closed(self):
        for orientation in (-1, 9, 65535, "0", False, None):
            with self.subTest(orientation=orientation), patch.object(Image.Image, "getexif", return_value={274: orientation}):
                with self.assertRaises(ge.GalleryEvidenceError): ge.image_metadata(image_asset("arrow"))

    def test_wrong_image_double_rotation_or_removed_protection_fails(self):
        initial = evidence(2019)
        for value in (image_asset("arrow", clockwise=180), image_asset("keep"), b"not an image"):
            final = evidence(2019, goal=True)
            final["live"]["files"][PATHS[2019]["arrow"]] = ge.image_metadata(value)
            self.assertEqual(ge.evaluate_gallery(file_rule(2019, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")
        final = evidence(2019, goal=True)
        final["live"]["files"].pop(PATHS[2019]["keep"])
        final["media"] = [r for r in final["media"] if r["path"] != PATHS[2019]["keep"]]
        self.assertEqual(ge.evaluate_gallery(file_rule(2019, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")

    def test_full_pixel_hash_includes_alpha_and_single_pixel_damage(self):
        data = image_asset("arrow", clockwise=90)
        with Image.open(io.BytesIO(data)) as image:
            image = image.convert("RGBA"); image.putpixel((5,5), (255,255,255,1))
            output = io.BytesIO(); image.save(output, format="PNG")
        self.assertNotEqual(ge.image_metadata(data)["rgba_sha256"], ge.image_metadata(output.getvalue())["rgba_sha256"])

    def test_malformed_png_fails_closed_and_non_png_cannot_match(self):
        with self.assertRaises(ge.GalleryEvidenceError):
            ge.image_metadata(b"\x89PNG\r\n\x1a\nmalformed")
        self.assertEqual(ge.image_metadata(b"not-png")["format"], "other")


class GalleryRecycleTests(unittest.TestCase):
    def test_initial_and_restored_goal_with_or_without_internal_residual(self):
        initial = evidence(2018)
        self.assertEqual(ge.evaluate_gallery(file_rule(2018), {"gallery": initial})["status"], "true")
        for residual in (False, True):
            final = evidence(2018, goal=True, residual=residual)
            self.assertEqual(ge.evaluate_gallery(file_rule(2018, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "true")

    def test_copy_without_database_restore_is_not_success(self):
        initial = evidence(2018)
        final = evidence(2018)
        path = PATHS[2018]["restore"]
        final["live"]["files"][path] = deepcopy(final["trash_storage"]["files"][path])
        self.assertEqual(ge.evaluate_gallery(file_rule(2018, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")

    def test_wrong_protected_trash_state_or_changed_residual_fails(self):
        initial = evidence(2018)
        final = evidence(2018, goal=True)
        path = PATHS[2018]["keep_deleted"]
        final["live"]["files"][path] = final["trash_storage"]["files"].pop(path)
        row = next(r for r in final["media"] if r["path"] == path)
        row.update(state="live", deleted_ts=0)
        self.assertEqual(ge.evaluate_gallery(file_rule(2018, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")
        final = evidence(2018, goal=True)
        final["trash_storage"]["files"][PATHS[2018]["restore"]] = ge.image_metadata(image_asset("keep"))
        self.assertEqual(ge.evaluate_gallery(file_rule(2018, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")

    def test_unknown_live_or_trash_file_and_duplicate_record_fail(self):
        initial = evidence(2018)
        for area in ("live", "trash_storage"):
            final = evidence(2018, goal=True)
            final[area]["files"]["extra.png"] = ge.image_metadata(image_asset("keep"))
            self.assertEqual(ge.evaluate_gallery(file_rule(2018, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")
        final = evidence(2018, goal=True)
        row = deepcopy(final["media"][0]); row["id"] = 10; final["media"].append(row)
        self.assertEqual(ge.evaluate_gallery(file_rule(2018, goal=True), {"gallery": final, "initial_gallery": initial})["status"], "false")

    def test_missing_initial_read_error_wrong_root_are_evidence_errors(self):
        for initial in (None, {"status": "error"}, {**evidence(2018), "root": "/sdcard/ResumeBench/2019"}):
            with self.assertRaises(ge.GalleryEvidenceError):
                ge.evaluate_gallery(file_rule(2018, goal=True), {"gallery": evidence(2018, goal=True), "initial_gallery": initial})


class GalleryReaderTests(unittest.TestCase):
    def test_rule_rejects_foreign_package_bad_scope_and_unowned_preserve(self):
        for key, value in (("package", "other.gallery"), ("root", "/sdcard/Pictures"),
                           ("preserve_media", ["outside.png"])):
            rule = file_rule(2019); rule[key] = value
            with self.assertRaises(ValueError): ge.validate_gallery_rule(rule)

    def test_database_reads_only_fixed_scoped_projection(self):
        reader = ge.GalleryReader("adb", "emulator-5554", "/sdcard/ResumeBench/2018")
        full = "/storage/emulated/0/ResumeBench/2018/RB2018Recovery/restore.png"
        def hexed(value): return value.encode().hex()
        raw = f'1|{hexed("restore.png")}|{hexed("recycle_bin"+full)}|{hexed(full.rsplit("/",1)[0])}|123|0|1|3307\n'.encode()
        with patch.object(reader, "_run", return_value=raw) as run:
            rows = reader.database()
        command = run.call_args.args[0]
        self.assertEqual(command[:5], ["sqlite3", "-readonly", "-separator", "|", ge.DATABASE])
        self.assertIn("PRAGMA query_only=ON; SELECT", command[5])
        self.assertNotIn("DELETE", command[5])
        self.assertEqual(rows[0]["state"], "trash")
        self.assertEqual(rows[0]["path"], PATHS[2018]["restore"])
        with patch.object(reader, "_run", return_value=raw.replace(b"|123|", b"|0|")):
            with self.assertRaises(ge.GalleryEvidenceError): reader.database()

    def test_two_complete_reads_must_match_and_no_raw_pixels_returned(self):
        data = {k: deepcopy(evidence(2019)[k]) for k in ("live", "trash_storage", "media")}
        with patch.object(ge.GalleryReader, "inventory", side_effect=[(data, {}), (data, {})]):
            result = ge.read_gallery_snapshot("adb", "emulator-5554", "/sdcard/ResumeBench/2019")
        self.assertEqual(result["status"], "ok")
        self.assertNotIn("pixels", str(result))
        changed = deepcopy(data); changed["media"][0]["size"] += 1
        with patch.object(ge.GalleryReader, "inventory", side_effect=[(data, {}), (changed, {})]):
            result = ge.read_gallery_snapshot("adb", "emulator-5554", "/sdcard/ResumeBench/2019")
        self.assertEqual(result["status"], "error")

    def test_invalid_root_rejected_without_subprocess(self):
        with patch("resumebench.evaluation.apps.file_evidence.subprocess.run") as run:
            result = ge.read_gallery_snapshot("adb", "emulator-5554", "/sdcard/ResumeBench/../Pictures")
        self.assertEqual(result["status"], "error")
        run.assert_not_called()


if __name__ == "__main__": unittest.main()
