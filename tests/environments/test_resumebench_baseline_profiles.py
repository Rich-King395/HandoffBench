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

    def test_catalog_v6_adds_only_eight_instances_without_changing_public_state(self):
        old, new = self.manifest("catalog_v5"), self.manifest("catalog_v6")
        self.assertEqual(len(old["allowed_task_ids"]), 66)
        self.assertEqual(len(new["allowed_task_ids"]), 74)
        self.assertEqual(set(new["allowed_task_ids"]) - set(old["allowed_task_ids"]), set(range(2122, 2130)))
        for key in ("environment", "app_versions", "verification", "snapshot_name", "snapshot_files"):
            self.assertEqual(new[key], old[key])
        expected = {2122: "net.gsantner.markor", 2123: "net.gsantner.markor",
                    2124: "com.android.contacts", 2125: "com.android.contacts",
                    2126: "com.google.android.deskclock", 2127: "com.google.android.deskclock",
                    2128: "com.google.android.calendar", 2129: "com.google.android.calendar"}
        self.assertEqual({tid: baseline.CATALOG_V6_PACKAGES[tid] for tid in expected}, expected)
        self.assertEqual(baseline.validate_baseline(new, task_ids=list(expected)), new)
        for task_id in expected:
            with self.subTest(task=task_id), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(old, task_ids=[task_id])
        old["allowed_task_ids"] = new["allowed_task_ids"]
        self.assert_rejected(old)

    def test_catalog_v6_rejects_partial_extra_and_cross_app_scope(self):
        for scope in ([*baseline.CATALOG_V5_TASK_IDS, 2122], [*baseline.CATALOG_V6_TASK_IDS, 2130],
                      [*baseline.CATALOG_V6_TASK_IDS[:-1], 2118]):
            value = self.manifest("catalog_v6")
            value["allowed_task_ids"] = scope
            with self.subTest(scope=scope):
                self.assert_rejected(value)

    def test_catalog_v8_only_adds_four_seed_operations_with_same_public_state(self):
        old, new = self.manifest('catalog_v7'), self.manifest('catalog_v8')
        self.assertEqual(len(new['allowed_task_ids']), 84)
        self.assertEqual(set(new['allowed_task_ids'])-set(old['allowed_task_ids']), set(range(2142,2146)))
        for key in ('environment', 'app_versions', 'verification', 'snapshot_name', 'snapshot_files'):
            self.assertEqual(old[key], new[key])
        self.assertEqual(baseline.validate_baseline(new, task_ids=list(range(2142,2146))), new)
        for tid in range(2142,2146):
            with self.subTest(task=tid), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(old, task_ids=[tid])
        old['allowed_task_ids']=new['allowed_task_ids']
        self.assert_rejected(old)
        for scope in ([*baseline.CATALOG_V7_TASK_IDS, 2142], [*new['allowed_task_ids'], 2146]):
            modified=self.manifest('catalog_v8');modified['allowed_task_ids']=scope
            self.assert_rejected(modified)

    def test_catalog_v7_admits_only_six_media_reading_instances_with_same_public_state(self):
        old, new = self.manifest("catalog_v6"), self.manifest("catalog_v7")
        expected = {2136: "org.fossify.gallery", 2137: "org.fossify.gallery",
                    2138: "org.videolan.vlc", 2139: "org.videolan.vlc",
                    2140: "org.wikipedia", 2141: "org.wikipedia"}
        self.assertEqual(len(old["allowed_task_ids"]), 74)
        self.assertEqual(len(new["allowed_task_ids"]), 80)
        self.assertEqual(new["allowed_task_ids"], sorted([*old["allowed_task_ids"], *expected]))
        self.assertEqual(baseline.CATALOG_V7_PACKAGES, {**baseline.CATALOG_V6_PACKAGES, **expected})
        for key in ("schema_version", "environment", "app_versions", "verification", "snapshot_name", "snapshot_files"):
            self.assertEqual(new[key], old[key])
        self.assertEqual(baseline.validate_baseline(new, task_ids=list(expected)), new)
        for profile in ("catalog_v1", "catalog_v2", "catalog_v3", "catalog_v4", "catalog_v5", "catalog_v6"):
            previous = self.manifest(profile)
            for tid in expected:
                with self.subTest(profile=profile, task=tid), self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(previous, task_ids=[tid])
        old["allowed_task_ids"] = new["allowed_task_ids"]
        self.assert_rejected(old)
        for tid in (2130, 2131, 2132, 2133, 2134, 2135, 2142):
            with self.subTest(excluded=tid), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(new, task_ids=[tid])

    def test_catalog_v7_rejects_partial_extra_cross_app_and_reordered_scope(self):
        canonical = self.manifest("catalog_v7")["allowed_task_ids"]
        for scope in ([*baseline.CATALOG_V6_TASK_IDS, 2136], [*canonical, 2142],
                      [*canonical[:-1], 2134], list(reversed(canonical))):
            value = self.manifest("catalog_v7")
            value["allowed_task_ids"] = scope
            with self.subTest(scope=scope): self.assert_rejected(value)

    def test_balance_parameter_profiles_expand_only_new_instances_and_preserve_public_state(self):
        cases = (
            ('catalog_v12', 'catalog_v13', 121, 131, list(range(2187,2197)), 2197),
            ('habit_weather_v6', 'habit_weather_v7', 18, 22, list(range(2197,2201)), 2187),
            ('catalog_v11', 'catalog_v12', 109, 121, list(range(2175,2187)), 2170),
            ('catalog_v10', 'catalog_v11', 100, 109, [2163,2164,2165,2166,2167,2168,2169,2173,2174], 2170),
            ('habit_weather_v5', 'habit_weather_v6', 15, 18, [2170,2171,2172], 2163),
        )
        for old_profile, new_profile, old_count, new_count, added, foreign in cases:
            with self.subTest(profile=new_profile):
                old, new = self.manifest(old_profile), self.manifest(new_profile)
                self.assertEqual(len(old['allowed_task_ids']), old_count)
                self.assertEqual(len(new['allowed_task_ids']), new_count)
                self.assertEqual(new['allowed_task_ids'], sorted([*old['allowed_task_ids'], *added]))
                for key in ('schema_version', 'environment', 'app_versions', 'verification',
                            'identity', 'snapshot_name', 'snapshot_files'):
                    self.assertEqual(new[key], old[key])
                self.assertEqual(baseline.validate_baseline(new, task_ids=added), new)
                for task_id in added:
                    with self.subTest(old_profile_task=task_id), self.assertRaises(baseline.BaselineError):
                        baseline.validate_baseline(old, task_ids=[task_id])
                with self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(new, task_ids=[foreign])
                # A new signature cannot silently rewrite an old profile's scope.
                enlarged = deepcopy(old)
                enlarged['allowed_task_ids'] = new['allowed_task_ids']
                self.assert_rejected(enlarged)
                for scope in ([*old['allowed_task_ids'], added[0]],
                              [*new['allowed_task_ids'], 2201],
                              [*new['allowed_task_ids'][:-1], foreign],
                              list(reversed(new['allowed_task_ids']))):
                    changed = deepcopy(new); changed['allowed_task_ids'] = scope
                    self.assert_rejected(changed)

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
                               (["--profile", "catalog_v4"], "catalog_v4"),
                               (["--profile", "catalog_v7"], "catalog_v7"),
                               (["--profile", "habit_weather_v4"], "habit_weather_v4"),
                               (["--profile", "catalog_v11"], "catalog_v11"),
                               (["--profile", "catalog_v12"], "catalog_v12"),
                               (["--profile", "habit_weather_v6"], "habit_weather_v6"),
                               (["--profile", "catalog_v13"], "catalog_v13"),
                               (["--profile", "habit_weather_v7"], "habit_weather_v7")):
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
