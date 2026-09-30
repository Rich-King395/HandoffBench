"""Separate seed baseline, Android input checks and observational invariants."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.environments import baseline
from resumebench.environments import habit_weather_verification as verifier
from resumebench.environments.snapshot import SnapshotError, _Controller
from tests.cli.environment_fixtures import baseline_file


class HabitWeatherBaselineTests(unittest.TestCase):
    def controller(self):
        return _Controller(serial="emulator-5558", adb_path="adb", appium_url="http://localhost:4727",
            avd_dir="/tmp/habit-weather.avd", emulator_binary="/tmp/emulator", profile="habit_weather_v1")

    def test_profile_separate_admission_and_fixed_settings(self):
        contract = baseline.profile_contract("habit_weather_v1")
        self.assertEqual(contract["allowed_task_ids"], [2102, 2103, 2104, 2105])
        self.assertEqual(contract["app_versions"], {verifier.LOOP: "2.3.1", verifier.BREEZY: "6.2.2"})
        self.assertEqual(contract["verification"]["time_policy"]["kind"], "host_before_trial")
        with tempfile.TemporaryDirectory() as directory:
            value = baseline.load_baseline(baseline_file(Path(directory), profile="habit_weather_v1"),
                                           task_ids=[2102, 2103, 2104, 2105])
        for profile in baseline.BASELINE_PROFILES:
            if profile not in (*baseline.HABIT_WEATHER_PROFILES, *baseline.FULL_SUITE_PROFILES):
                self.assertFalse(set(baseline.profile_contract(profile)["allowed_task_ids"]) & {2102, 2103, 2104, 2105})
        for task in [2098, 157, 2106]:
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value, task_ids=[task])
        for mutate in [lambda v: v["verification"]["breezy"].update(temperature_unit="c"),
                       lambda v: v["verification"]["network"].update(wifi_on="0"),
                       lambda v: v["allowed_task_ids"].append(2098)]:
            changed = deepcopy(value); mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_v2_adds_exact_four_tasks_without_mutating_public_seed_or_v1(self):
        old = baseline.profile_contract("habit_weather_v1")
        new = baseline.profile_contract("habit_weather_v2")
        self.assertEqual(old["allowed_task_ids"], [2102, 2103, 2104, 2105])
        self.assertEqual(new["allowed_task_ids"], [2102, 2103, 2104, 2105, 2110, 2111, 2112, 2113])
        for key in ("schema_version", "environment", "app_versions", "verification"):
            self.assertEqual(old[key], new[key])
        self.assertEqual(new["verification"]["breezy"]["locations"], "london_only")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = baseline_file(root, profile="habit_weather_v2")
            value = baseline.load_baseline(manifest, task_ids=new["allowed_task_ids"])
            for task_id in (2001, 2098, 2101, 2106, 2109, 2114):
                with self.subTest(task_id=task_id), self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(value, task_ids=[task_id])
            manifest = baseline_file(root, profile="habit_weather_v1")
            before = manifest.read_bytes()
            for task_id in (2110, 2111, 2112, 2113):
                with self.subTest(old_profile_task=task_id), self.assertRaises(baseline.BaselineError):
                    baseline.load_baseline(manifest, task_ids=[task_id])
            self.assertEqual(manifest.read_bytes(), before)

    def test_v2_cannot_adopt_prepared_paris_or_settings_even_with_new_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="habit_weather_v2"))
        for mutate in (
                lambda v: v["verification"]["breezy"].update(locations="london_and_paris"),
                lambda v: v["verification"]["breezy"].update(temperature_unit="c"),
                lambda v: v["verification"]["loop"]["habits"][2].update(completed_records=0),
                lambda v: v["verification"]["network"].update(wifi_on="0"),
                lambda v: v["app_versions"].update({verifier.BREEZY: "unmeasured"}),
                lambda v: v["allowed_task_ids"].append(2114),
                lambda v: v["allowed_task_ids"].remove(2113)):
            changed = deepcopy(value)
            mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_v3_admits_exact_parameter_instances_without_changing_public_state(self):
        previous = baseline.profile_contract("habit_weather_v2")
        current = baseline.profile_contract("habit_weather_v3")
        self.assertEqual(current["allowed_task_ids"],
                         [2102, 2103, 2104, 2105, 2110, 2111, 2112, 2113, 2118, 2119, 2120, 2121])
        for key in ("schema_version", "environment", "app_versions", "verification"):
            self.assertEqual(current[key], previous[key])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = baseline_file(root, profile="habit_weather_v3")
            value = baseline.load_baseline(manifest, task_ids=current["allowed_task_ids"])
            for task_id in (157, 2098, 2101, 2106, 2109, 2114, 2117, 2122):
                with self.subTest(task_id=task_id), self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(value, task_ids=[task_id])
            for profile, expected in (
                    ("habit_weather_v1", [2102, 2103, 2104, 2105]),
                    ("habit_weather_v2", [2102, 2103, 2104, 2105, 2110, 2111, 2112, 2113])):
                manifest = baseline_file(root, profile=profile)
                before = manifest.read_bytes()
                self.assertEqual(baseline.load_baseline(manifest)["allowed_task_ids"], expected)
                for task_id in (2118, 2119, 2120, 2121):
                    with self.subTest(profile=profile, task_id=task_id), self.assertRaises(baseline.BaselineError):
                        baseline.load_baseline(manifest, task_ids=[task_id])
                self.assertEqual(manifest.read_bytes(), before)

    def test_v3_rejects_task_prepared_state_or_changed_admission_even_with_new_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="habit_weather_v3"))
        for mutate in (
                lambda v: v["verification"]["breezy"].update(temperature_unit="c"),
                lambda v: v["verification"]["breezy"].update(locations="london_and_paris"),
                lambda v: v["verification"]["loop"]["habits"][2].update(completed_records=0),
                lambda v: v["verification"]["network"].update(wifi_on="0"),
                lambda v: v["app_versions"].update({verifier.BREEZY: "unmeasured"}),
                lambda v: v["allowed_task_ids"].append(2117),
                lambda v: v["allowed_task_ids"].remove(2121)):
            changed = deepcopy(value)
            mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_v4_adds_only_archive_delete_instances_without_adopting_prepared_targets(self):
        previous = baseline.profile_contract("habit_weather_v3")
        current = baseline.profile_contract("habit_weather_v4")
        self.assertEqual(len(previous["allowed_task_ids"]), 12)
        self.assertEqual(current["allowed_task_ids"],
                         [2102, 2103, 2104, 2105, 2110, 2111, 2112, 2113, 2118, 2119, 2120, 2121, 2134, 2135])
        for key in ("schema_version", "environment", "app_versions", "verification"):
            self.assertEqual(current[key], previous[key])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            value = baseline.load_baseline(baseline_file(root, profile="habit_weather_v4"), task_ids=[2134, 2135])
            for tid in (2130, 2131, 2132, 2133, 2136, 2137, 2138, 2139, 2140, 2141):
                with self.subTest(excluded=tid), self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(value, task_ids=[tid])
            for profile in ("habit_weather_v1", "habit_weather_v2", "habit_weather_v3"):
                manifest = baseline_file(root, profile=profile)
                before = manifest.read_bytes()
                for tid in (2134, 2135):
                    with self.subTest(profile=profile, tid=tid), self.assertRaises(baseline.BaselineError):
                        baseline.load_baseline(manifest, task_ids=[tid])
                self.assertEqual(manifest.read_bytes(), before)

    def test_v4_rejects_changed_scope_or_prepared_habit_even_after_resigning(self):
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="habit_weather_v4"))
        for mutate in (
                lambda v: v["allowed_task_ids"].remove(2135),
                lambda v: v["allowed_task_ids"].append(2136),
                lambda v: v["allowed_task_ids"].reverse(),
                lambda v: v["verification"]["loop"]["habits"][2].update(name="Morning Stretch"),
                lambda v: v["verification"]["loop"]["habits"][2].update(completed_records=0)):
            changed = deepcopy(value); mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError): baseline.validate_baseline(changed)

    def valid_shell(self, controller, overrides=None):
        values = {("settings", "get", "global", k): str(v)
                  for source in (controller.profile_contract["verification"]["network"],
                                 controller.profile_contract["verification"]["proxy"])
                  for k, v in source.items()}
        values[("dumpsys", "connectivity")] = "NetworkFactories for:\nActive default network: 101\n"
        values[("dumpsys", "package", verifier.BREEZY)] = "\n".join(
            " android.permission." + name + ": granted=false, flags=[]" for name in verifier.LOCATION_PERMISSIONS)
        values[("sh", "-c", "dumpsys account | awk '/^[[:space:]]*Accounts:/{print $2}'")] = "0"
        values.update(overrides or {})
        return Mock(side_effect=lambda *args, **kw: values[args])

    def test_android_environment_read_only_and_fails_closed(self):
        c = self.controller(); c.shell = self.valid_shell(c)
        report = verifier.verify_android_environment(c)
        self.assertTrue(report["passed"])
        self.assertFalse(report["remote_service_availability_verified"])
        self.assertEqual(report["android_account_count"], 0)
        self.assertTrue(all(call.args[:3] == ("settings", "get", "global") or
                            call.args[0] in {"dumpsys", "sh"} for call in c.shell.call_args_list))
        failures = [{("settings", "get", "global", "wifi_on"): "0"},
                    {("settings", "get", "global", "mobile_data"): "1"},
                    {("settings", "get", "global", "http_proxy"): "other:123"}] + [
            {("dumpsys", "connectivity"): text} for text in
            ("", "Active default network: none", "Active default network: 1\nActive default network: 2")]
        failures += [{("dumpsys", "package", verifier.BREEZY): ""},
                     {("dumpsys", "package", verifier.BREEZY):
                      "\n".join(" android.permission." + name + ": granted=true, flags=[]"
                                for name in verifier.LOCATION_PERMISSIONS)}]
        for failure in failures:
            with self.subTest(failure=failure):
                c.shell = self.valid_shell(c, failure)
                with self.assertRaises(SnapshotError): verifier.verify_android_environment(c)

    def test_wait_readiness_uses_loop_and_clock_normalization_is_target_bound(self):
        c = self.controller(); c.adb = Mock()
        c.shell = Mock(side_effect=["1", "package:/loop/base.apk"])
        c.wait_ready()
        self.assertEqual(c.shell.call_args_list[1].args, ("pm", "path", verifier.LOOP))
        with patch("resumebench.environments.online_verification.normalize_online_clock", return_value={"passed": True}) as normalize:
            self.assertEqual(c.normalize_catalog_environment(), {"passed": True})
            normalize.assert_called_once_with(c)
        with patch.object(verifier, "verify_habit_weather_baseline", return_value={"passed": True}) as full:
            self.assertEqual(c.verify_public_baseline("/tmp/unused"), {"passed": True})
            full.assert_called_once_with(c, "/tmp/unused")

    def state(self, package, specs):
        root = ET.Element("hierarchy")
        for spec in specs:
            ET.SubElement(root, "android.widget.TextView", {"package": package, "displayed": "true",
                "bounds": "[10,100][1000,200]", **spec})
        return {"activity": [verifier.COMPONENTS[package]], "xml": ET.tostring(root, encoding="unicode")}

    def test_initialized_controls_reject_hidden_ambiguous_foreign_and_wrong_pages(self):
        cases = [(verifier.LOOP, [{"text": "Habits"}, {"resource-id": verifier.LOOP + ":id/actionCreateHabit"},
                 *[{"text": text} for text in ("ResumeBench Read Daily", "Water Plants", "Evening Walk")]]),
                 (verifier.BREEZY, [{"text": "London"}, {"content-desc": "Location list"},
                   {"resource-id": verifier.BREEZY + ":id/action_edit"}])]
        for package, specs in cases:
            self.assertTrue(verifier.initialized_page(self.state(package, specs), package))
            for change in [{"displayed": "false"}, {"bounds": "[0,2400][100,2500]"},
                           {"package": "com.android.permissioncontroller"}]:
                bad = deepcopy(specs); bad[0].update(change)
                self.assertFalse(verifier.initialized_page(self.state(package, bad), package))
            self.assertFalse(verifier.initialized_page(self.state(package, specs + [specs[0]]), package))
            self.assertFalse(verifier.initialized_page(self.state(package, specs[1:]), package))
            state = self.state(package, specs); state["activity"] = ["other.app/.Main"]
            self.assertFalse(verifier.initialized_page(state, package))
        self.assertFalse(verifier.initialized_page({"xml": "broken"}, verifier.LOOP))

    def test_full_verification_preserves_inventory_and_closes_fresh_session(self):
        for failure in (None, "missing_session", "changed_inventory", "cleanup", "business", "environment"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as directory:
                c = self.controller(); c.shell = Mock(return_value="Status: ok")
                c.animation_settings = Mock(return_value={"scales": "zero"})
                device = Mock(); device._driver = SimpleNamespace(session_id=None if failure == "missing_session" else "fresh-session")
                device.preflight.return_value = {"passed": True}
                if failure == "cleanup": device.close.side_effect = RuntimeError("cleanup failed")
                c.device_factory = Mock(return_value=device)
                before = {"stable": 1}; after = {"stable": 2 if failure == "changed_inventory" else 1}
                output = Path(directory) / "verification"
                with patch.object(verifier, "verify_android_environment", side_effect=SnapshotError("radios") if failure == "environment" else None,
                                  return_value={"passed": True}), \
                     patch.object(verifier, "read_business_inventory", side_effect=[before, after]), \
                     patch.object(verifier, "business_baseline", return_value={"passed": failure != "business"}), \
                     patch.object(verifier, "business_projection", side_effect=lambda v: v), \
                     patch.object(verifier, "initialized_page", return_value=True):
                    if failure:
                        with self.assertRaises(SnapshotError): verifier.verify_habit_weather_baseline(c, output)
                    else: self.assertTrue(verifier.verify_habit_weather_baseline(c, output)["passed"])
                report = json.loads((output / "result.json").read_text())
                self.assertEqual(report["passed"], failure is None)
                if failure in {"environment", "business"}: c.device_factory.assert_not_called()
                else:
                    self.assertEqual(device.preflight.call_count, 2)
                    device.close.assert_called_once()
                    c.device_factory.assert_called_once()
                    self.assertEqual(device.execute_control.call_args_list,
                        [unittest.mock.call({"op": "home"}, deadline=unittest.mock.ANY)] if failure not in
                        {"missing_session", "changed_inventory"} else [])

    def test_public_seed_rejects_prior_results_missing_history_and_additional_cities(self):
        from tests.apps.loop.test_resumebench_loop_evidence import prepared
        from resumebench.schemas import breezy as schema
        from resumebench.evaluation.apps import breezy as weather
        row = {key: (0.0 if typ is float else 0 if typ is int else "")
               for key, typ in schema.SCHEMA["locations"].items()}
        row.update(schema.LONDON)
        row.update(formatted_id="51.508530&-0.125740&metno", list_order=1,
                   weather_source="metno", current_position=0)
        inventory = {"loop": prepared(), "breezy": {"status": "ok", "source": schema.SOURCE,
            "package": schema.PACKAGE, "task_id": 2104, "schema_version": schema.SCHEMA_VERSION,
            "contract_sha256": schema.contract_sha256(2104), "scope": weather.SCOPE,
            "consistency": weather.CONSISTENCY,
            "tables": {"locations": [row], "location_parameters": []},
            "preferences": {"temperature_unit": {"type": "string", "value": "f"}}}}
        # No physical device or live geocoding is needed to test that a fixed
        # Paris identity is absent. Its real coordinates are schema calibration.
        with patch.object(weather, "PARIS", {"city": "Paris", "country_code": "FR"}):
            self.assertTrue(verifier.business_baseline(inventory)["passed"])
            self.assertTrue(verifier.business_baseline(inventory, profile="habit_weather_v2")["passed"])
            with self.assertRaises(ValueError):
                verifier.business_baseline(inventory, profile="reading_translation_offline_v2")
            mutations = [lambda v: v["loop"]["tables"]["Habits"][2].update(name="Walk 15 Minutes"),
                         lambda v: v["loop"]["tables"]["Habits"][2].update(archived=1),
                         lambda v: v["loop"]["tables"]["Habits"][0].update(reminder_hour=9, reminder_min=0),
                         lambda v: v["loop"]["tables"]["Repetitions"].pop(),
                         lambda v: v["loop"]["tables"]["Repetitions"][0].update(value=0),
                         lambda v: v["breezy"]["preferences"]["temperature_unit"].update(value="c"),
                         lambda v: v["breezy"]["tables"]["locations"][0].update(current_position=1),
                         lambda v: v["breezy"]["tables"]["locations"][0].update(city="London", country_code="US"),
                         lambda v: v["breezy"]["tables"]["locations"].append(
                             {**row, "formatted_id": "second-city", "list_order": 2, "city": "Oxford"})]
            for mutate in mutations:
                changed = deepcopy(inventory); mutate(changed)
                self.assertFalse(verifier.business_baseline(changed)["passed"])
                self.assertFalse(verifier.business_baseline(changed, profile="habit_weather_v2")["passed"])
            changed = deepcopy(inventory)
            changed["loop"]["tables"]["Repetitions"][0]["notes"] = "changed history"
            self.assertNotEqual(verifier.business_projection(inventory), verifier.business_projection(changed))
            for app in ("loop", "breezy"):
                changed = deepcopy(inventory); changed.pop(app)
                with self.assertRaises(ValueError): verifier.business_baseline(changed)

    def test_light_readiness_refuses_bad_android_inputs_without_appium_or_business(self):
        c = self.controller(); c.device_factory = Mock()
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(verifier, "verify_android_environment", side_effect=SnapshotError("wrong network")), \
             patch.object(verifier, "read_business_inventory") as read:
            with self.assertRaises(SnapshotError): c.verify_runtime_ready(Path(directory) / "verification")
            c.device_factory.assert_not_called(); read.assert_not_called()
