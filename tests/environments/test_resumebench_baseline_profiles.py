"""Versioned baseline scope must include the complete business-state contract."""
from contextlib import nullcontext, redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.environments import baseline
from scripts import manage_resumebench_environment as cli
from scripts import run_resumebench_batch as batch
from tests.paths import PROJECT_ROOT


class BaselineProfileTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def manifest(self, profile="pilot_v1"):
        value = {
            **baseline.profile_contract(profile),
            "backend": "android_emulator_snapshot", "baseline_id": "baseline-v1",
            "device_serial": "emulator-5556", "avd_name": "Dedicated", "snapshot_name": "baseline_v1",
            "avd_dir": str(self.root / "Dedicated.avd"), "emulator_binary": str(self.root / "emulator"),
            "created_at": "2026-09-20T00:00:00+00:00", "dedicated_for_resumebench": True,
            "identity": {"avd_name": "Dedicated", "avd_config_sha256": "a" * 64,
                         "image_sysdir": "system-images/android-31/google_apis/x86_64/",
                         "android_fingerprint": "pinned-fingerprint", "emulator_version": "pinned-version"},
            "snapshot_files": [{"path": "ram.bin", "size": 10, "sha256": "b" * 64}],
            "integrity_scope": baseline.INTEGRITY_SCOPE, "creation_evidence": str(self.root / "creation"),
        }
        value["manifest_sha256"] = baseline.manifest_digest(value)
        return value

    def assert_rejected(self, value):
        # Re-signing an edit must not turn an uncalibrated contract into a valid profile.
        value["manifest_sha256"] = baseline.manifest_digest(value)
        with self.assertRaises(baseline.BaselineError):
            baseline.validate_baseline(value)

    def test_schema_one_keeps_original_field_set_versions_and_scope(self):
        value = self.manifest()
        self.assertEqual(set(value), baseline.FIELDS)
        self.assertNotIn("profile", value)
        self.assertEqual(value["allowed_task_ids"], [2001, 2002, 2013])
        self.assertEqual(value["verification"], baseline.VERIFICATION)
        path = self.root / "pilot.json"
        baseline.write_baseline(path, value)
        self.assertEqual(baseline.load_baseline(path, task_ids=[2002]), value)
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(path, task_ids=[2026])

    def test_original_catalog_keeps_its_task_app_and_version_inventory(self):
        tasks = json.loads((PROJECT_ROOT / "resumebench/configs/tasks.json").read_text())["tasks"]
        tasks = [task for task in tasks if task["id"] in baseline.CATALOG_TASK_IDS]
        self.assertEqual(len(tasks), 28)
        self.assertEqual({task["id"]: task["app"] for task in tasks}, baseline.CATALOG_PACKAGES)
        self.assertEqual(len(baseline.CATALOG_APP_VERSIONS), 10)
        for task in tasks:
            self.assertEqual(task["environment"]["app_version"], baseline.CATALOG_APP_VERSIONS[task["app"]])
            for key in ("android_api", "width", "height", "density", "locale", "orientation"):
                self.assertEqual(task["environment"][key], baseline.ENVIRONMENT[key])

    def test_catalog_manifest_roundtrips_all_registered_tasks(self):
        value = self.manifest("catalog_v1")
        path = self.root / "catalog.json"
        baseline.write_baseline(path, value)
        loaded = baseline.load_baseline(path, device="emulator-5556", task_ids=list(baseline.CATALOG_TASK_IDS))
        self.assertEqual(loaded, value)
        self.assertEqual(loaded["schema_version"], 2)
        self.assertEqual(loaded["profile"], "catalog_v1")
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(path, task_ids=[2028])

    def test_extending_only_the_legacy_task_whitelist_is_rejected(self):
        value = self.manifest()
        value["allowed_task_ids"] = list(baseline.CATALOG_TASK_IDS)
        self.assert_rejected(value)

    def test_media_extension_is_a_separate_immutable_profile(self):
        old = self.manifest("catalog_v1")
        new = self.manifest("catalog_v2")
        self.assertEqual(set(new["allowed_task_ids"]) - set(old["allowed_task_ids"]), set(range(2028, 2034)))
        self.assertEqual(new["app_versions"], old["app_versions"])
        self.assertEqual(new["verification"], old["verification"])
        self.assertEqual(baseline.validate_baseline(new, task_ids=[2029, 2033]), new)
        with self.assertRaises(baseline.BaselineError):
            baseline.validate_baseline(old, task_ids=[2029])
        old["allowed_task_ids"] = new["allowed_task_ids"]
        self.assert_rejected(old)
        # A profile name cannot silently expand the old snapshot's task scope.
        new["allowed_task_ids"] = list(baseline.CATALOG_TASK_IDS)
        self.assert_rejected(new)

    def test_schema_two_cannot_use_legacy_versions_or_business_contract(self):
        for key in ("app_versions", "verification"):
            value = self.manifest("catalog_v1")
            value[key] = baseline.profile_contract()[key]
            with self.subTest(key=key):
                self.assert_rejected(value)

    def test_partial_extra_or_reordered_task_scope_is_rejected(self):
        for task_ids in ([2001], [*baseline.CATALOG_TASK_IDS, 2028], list(reversed(baseline.CATALOG_TASK_IDS))):
            value = self.manifest("catalog_v1")
            value["allowed_task_ids"] = task_ids
            with self.subTest(task_ids=task_ids):
                self.assert_rejected(value)

    def test_unknown_missing_or_cross_schema_profile_is_rejected(self):
        for schema, profile in ((1, "catalog_v1"), (2, "pilot_v1"), (2, "catalog_v4"), (3, "catalog_v1")):
            value = self.manifest("catalog_v1")
            value.update(schema_version=schema, profile=profile)
            with self.subTest(schema=schema, profile=profile):
                self.assert_rejected(value)
        value = self.manifest("catalog_v1")
        del value["profile"]
        self.assert_rejected(value)

    def test_every_app_version_and_business_rule_is_mandatory(self):
        template = self.manifest("catalog_v1")
        for section in ("app_versions", "verification"):
            for key in template[section]:
                value = deepcopy(template)
                del value[section][key]
                with self.subTest(section=section, key=key):
                    self.assert_rejected(value)
        value = deepcopy(template)
        value["app_versions"]["org.wikipedia"] = "latest"
        self.assert_rejected(value)

    def test_catalog_rejects_relaxed_business_rules_or_type_confusion(self):
        edits = (
            lambda v: v["verification"]["shared_storage"].update(state="any"),
            lambda v: v["verification"]["maps"].update(signed_in=0),
            lambda v: v["verification"]["calendar"].update(events="any"),
            lambda v: v["verification"]["tasks"].update(tasks="any"),
            lambda v: v["verification"]["wikipedia"].update(lists="any"),
            lambda v: v["environment"].update(android_api=31.0),
            lambda v: v.update(schema_version=True),
        )
        for edit in edits:
            value = self.manifest("catalog_v1")
            edit(value)
            self.assert_rejected(value)

    def test_profile_contract_returns_independent_copies_and_rejects_unknown_profiles(self):
        copy = baseline.profile_contract("catalog_v1")
        copy["verification"]["calendar"]["events"] = "changed"
        copy["allowed_task_ids"].clear()
        self.assertEqual(baseline.profile_contract("catalog_v1")["verification"]["calendar"]["events"], "empty")
        self.assertEqual(len(baseline.profile_contract("catalog_v1")["allowed_task_ids"]), 28)
        for name in (None, {}, "all", "catalog_v999"):
            with self.assertRaises(baseline.BaselineError):
                baseline.profile_contract(name)

    def test_create_cli_uses_explicit_profile_and_preserves_legacy_default(self):
        arguments = ["create", "--device", "emulator-5556", "--baseline-id", "baseline-v1",
                     "--snapshot-name", "baseline_v1", "--avd-dir", str(self.root / "Dedicated.avd"),
                     "--output", str(self.root / "new.json")]
        for extra, profile in (([], "pilot_v1"), (["--profile", "catalog_v1"], "catalog_v1"),
                               (["--profile", "catalog_v2"], "catalog_v2"),
                               (["--profile", "catalog_v3"], "catalog_v3"),
                               (["--profile", "catalog_v4"], "catalog_v4")):
            with self.subTest(profile=profile), patch.object(cli, "create_baseline", return_value=self.manifest(profile)) as create, \
                    patch.object(batch, "device_lock", return_value=nullcontext(17)), redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(arguments + extra), 0)
                self.assertEqual(create.call_args.kwargs["profile"], profile)
                self.assertEqual(create.call_args.kwargs["lock_fd"], 17)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as error:
            cli.parser().parse_args(arguments + ["--profile", "all"])
        self.assertEqual(error.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
