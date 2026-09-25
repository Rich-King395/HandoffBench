"""Independent offline profile scope and fail-closed Android network checks."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import json
import tempfile
import xml.etree.ElementTree as ET
import unittest
from unittest.mock import Mock, patch

from resumebench.environments import baseline
from resumebench.environments.snapshot import SnapshotError, _Controller
from resumebench.environments.reading_translation_verification import (
    READERA, TRANSLATE, business_baseline, initialized_page, verify_offline_network, verify_reading_translation_baseline,
)
from tests.cli.environment_fixtures import baseline_file


def public_inventory():
    from tests.apps.readera.test_resumebench_readera import imported
    from resumebench.schemas.translate import PACKAGE, SOURCE, PROTECTED, SCHEMA_VERSION, contract_sha256
    from resumebench.evaluation.apps.translate import SCOPE, CONSISTENCY
    from scripts.translate.environment import offline_assets
    item = PROTECTED
    row = {"id": "protection-1", "sl": item["sl"], "tl": item["tl"], "input": item["input"],
           "translation": item["output"], "created": 123, "accessed": 123, "languageCodeScheme": 1,
           "output": json.dumps({"sourceLanguage": item["sl"], "sentences": [
               {"orig": item["input"], "trans": item["output"]}]})}
    translation = {"status": "ok", "source": SOURCE, "package": PACKAGE, "task_id": 2100,
        "contract_sha256": contract_sha256(2100), "schema_version": SCHEMA_VERSION,
        "scope": SCOPE, "consistency": CONSISTENCY,
        "tables": {"saved": [row], "history": [], "cloud": []},
        "environment": {"airplane_mode_on": 1, "wifi_on": 0, "mobile_data": 0,
                        "default_network": "none", "account_count": 0, "offline_assets": offline_assets()}}
    return {"readera": imported(), "translate": translation}


class ReadingTranslationBaselineTests(unittest.TestCase):
    def controller(self):
        return _Controller(serial="emulator-5558", adb_path="adb", appium_url="http://localhost:4727",
                           avd_dir="/tmp/offline.avd", emulator_binary="/tmp/emulator",
                           profile="reading_translation_offline_v1")

    def test_separate_profile_pins_only_four_tasks_and_two_apps(self):
        contract = baseline.profile_contract("reading_translation_offline_v1")
        self.assertEqual(contract["allowed_task_ids"], [2098, 2099, 2100, 2101])
        self.assertEqual(contract["app_versions"], {"org.readera": "26.05.20+2300",
                         "com.google.android.apps.translate": "10.36.61.982514042.1-release"})
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="reading_translation_offline_v1"),
                                           task_ids=[2098, 2099, 2100, 2101])
        for task_ids in ([2097], [2102], [2057], [2001]):
            with self.subTest(task_ids=task_ids), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value, task_ids=task_ids)
        for profile in (*baseline.ONLINE_PROFILES, *baseline.CATALOG_PROFILES, *baseline.BROWSER_PODCAST_PROFILES):
            self.assertFalse(set(baseline.profile_contract(profile)["allowed_task_ids"]) & set(contract["allowed_task_ids"]))
        for mutate in (lambda v: v["verification"]["network"].update(wifi_on="1"),
                       lambda v: v["verification"]["network"].update(airplane_mode_on=1),
                       lambda v: v["allowed_task_ids"].append(2097),
                       lambda v: v.update(profile="online_v3")):
            changed = deepcopy(value)
            mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_v2_admits_only_the_four_new_templates_and_preserves_offline_state_contract(self):
        old = baseline.profile_contract("reading_translation_offline_v1")
        new = baseline.profile_contract("reading_translation_offline_v2")
        self.assertEqual(old["allowed_task_ids"], [2098, 2099, 2100, 2101])
        self.assertEqual(new["allowed_task_ids"], [2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109])
        for key in ("schema_version", "environment", "app_versions", "verification"):
            self.assertEqual(new[key], old[key])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = baseline_file(root, profile="reading_translation_offline_v2")
            value = baseline.load_baseline(manifest, task_ids=new["allowed_task_ids"])
            for tid in (2097, 2102, 2103, 2104, 2105, 2110, 2057):
                with self.subTest(task_id=tid), self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(value, task_ids=[tid])
            manifest = baseline_file(root, profile="reading_translation_offline_v1")
            before = manifest.read_bytes()
            for tid in (2106, 2107, 2108, 2109):
                with self.subTest(old_profile_task=tid), self.assertRaises(baseline.BaselineError):
                    baseline.load_baseline(manifest, task_ids=[tid])
            self.assertEqual(manifest.read_bytes(), before)

    def test_v2_cannot_claim_online_network_or_mutated_assets_even_with_recomputed_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="reading_translation_offline_v2"))
        for mutate in (lambda v: v["verification"]["network"].update(wifi_on="1"),
                       lambda v: v["verification"]["network"].update(active_default_network="present"),
                       lambda v: v["app_versions"].update({"org.readera": "unmeasured"}),
                       lambda v: v["allowed_task_ids"].append(2105),
                       lambda v: v["allowed_task_ids"].remove(2109)):
            changed = deepcopy(value); mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_v3_admits_only_four_parameter_instances_without_changing_snapshot_state(self):
        previous = baseline.profile_contract("reading_translation_offline_v2")
        current = baseline.profile_contract("reading_translation_offline_v3")
        self.assertEqual(current["allowed_task_ids"],
                         [2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109, 2114, 2115, 2116, 2117])
        for key in ("schema_version", "environment", "app_versions", "verification"):
            self.assertEqual(current[key], previous[key])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            manifest = baseline_file(root, profile="reading_translation_offline_v3")
            value = baseline.load_baseline(manifest, task_ids=current["allowed_task_ids"])
            for tid in (2097, 2102, 2105, 2110, 2113, 2118):
                with self.subTest(task_id=tid), self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(value, task_ids=[tid])
            for profile, expected in (
                    ("reading_translation_offline_v1", [2098, 2099, 2100, 2101]),
                    ("reading_translation_offline_v2", [2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109])):
                manifest = baseline_file(root, profile=profile)
                before = manifest.read_bytes()
                self.assertEqual(baseline.load_baseline(manifest)["allowed_task_ids"], expected)
                for tid in (2114, 2115, 2116, 2117):
                    with self.subTest(profile=profile, new_task=tid), self.assertRaises(baseline.BaselineError):
                        baseline.load_baseline(manifest, task_ids=[tid])
                self.assertEqual(manifest.read_bytes(), before)

    def test_v3_rejects_changed_allowlist_and_offline_contract_even_with_valid_digest(self):
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="reading_translation_offline_v3"))
        for mutate in (lambda v: v["verification"]["network"].update(wifi_on="1"),
                       lambda v: v["verification"]["network"].update(active_default_network="present"),
                       lambda v: v["allowed_task_ids"].append(2118),
                       lambda v: v["allowed_task_ids"].remove(2117),
                       lambda v: v["verification"]["readera"]["documents"][0].update(sha256="0" * 64),
                       lambda v: v["verification"]["translate"]["offline_assets"][0].update(sha256="0" * 64)):
            changed = deepcopy(value)
            mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_v4_adds_only_four_instances_and_keeps_v3_manifest_and_public_state_unchanged(self):
        previous = baseline.profile_contract("reading_translation_offline_v3")
        current = baseline.profile_contract("reading_translation_offline_v4")
        expected_previous = [2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109, 2114, 2115, 2116, 2117]
        self.assertEqual(previous["allowed_task_ids"], expected_previous)
        self.assertEqual(current["allowed_task_ids"], [*expected_previous, 2130, 2131, 2132, 2133])
        for key in ("schema_version", "environment", "app_versions", "verification"):
            self.assertEqual(current[key], previous[key])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = baseline_file(root, profile="reading_translation_offline_v3")
            before = source.read_bytes()
            for tid in (2130, 2131, 2132, 2133):
                with self.subTest(old_profile_task=tid), self.assertRaises(baseline.BaselineError):
                    baseline.load_baseline(source, task_ids=[tid])
            self.assertEqual(source.read_bytes(), before)
            target = root / "v4"
            target.mkdir()
            value = baseline.load_baseline(baseline_file(target, profile="reading_translation_offline_v4"),
                                           task_ids=current["allowed_task_ids"])
        for tid in (2097, 2102, 2118, 2129, 2134):
            with self.subTest(unrelated_task=tid), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value, task_ids=[tid])
        for mutate in (lambda v: v["verification"]["network"].update(wifi_on="1"),
                       lambda v: v["allowed_task_ids"].append(2134),
                       lambda v: v["allowed_task_ids"].remove(2133),
                       lambda v: v["verification"]["readera"]["documents"][0].update(sha256="0" * 64),
                       lambda v: v["verification"]["translate"]["offline_assets"][0].update(sha256="0" * 64)):
            changed = deepcopy(value)
            mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_offline_requires_exact_radio_settings_and_verified_absent_default_network(self):
        controller = self.controller()
        controller.shell = Mock(side_effect=["1", "0", "0", "NetworkFactories for:\nActive default network: none\n"])
        report = verify_offline_network(controller)
        self.assertTrue(report["passed"])
        self.assertEqual(report["scope"], "target_android_only")
        self.assertEqual([call.args for call in controller.shell.call_args_list], [
            ("settings", "get", "global", "airplane_mode_on"),
            ("settings", "get", "global", "wifi_on"),
            ("settings", "get", "global", "mobile_data"), ("dumpsys", "connectivity")])
        for values in (["0", "0", "0"], ["1", "1", "0"], ["1", "0", "1"], ["1", "0", "null"]):
            controller.shell = Mock(side_effect=values)
            with self.subTest(values=values), self.assertRaises(SnapshotError):
                verify_offline_network(controller)
        for connectivity in ("", "Can't find service: connectivity", "Active default network: 102",
                             "Active default network: none\nActive default network: 102",
                             "Active default network:\nnone"):
            controller.shell = Mock(side_effect=["1", "0", "0", connectivity])
            with self.subTest(connectivity=connectivity), self.assertRaises(SnapshotError):
                verify_offline_network(controller)

    def test_readiness_requires_readera_and_never_normalizes_network_or_clock(self):
        controller = self.controller()
        controller.adb = Mock()
        controller.shell = Mock(side_effect=["1", "package:/fake/base.apk"])
        controller.wait_ready()
        self.assertEqual(controller.shell.call_args_list[1].args, ("pm", "path", "org.readera"))
        controller.shell.reset_mock()
        self.assertEqual(controller.normalize_catalog_environment()["status"], "not_applicable")
        controller.shell.assert_not_called()

    def test_public_business_baseline_rejects_previous_task_results_and_wrong_assets(self):
        inventory = public_inventory()
        self.assertTrue(business_baseline(inventory)["passed"])
        edits = [
            lambda v: v["readera"]["tables"]["docs"][0].update(doc_favorites_time=99),
            lambda v: v["readera"]["tables"]["docs"][1].update(doc_to_read_time=99),
            lambda v: v["readera"]["tables"]["docs"][1].update(doc_have_read_time=99),
            lambda v: v["readera"]["tables"]["docs"][0].update(doc_sha1="0" * 40),
            lambda v: v["readera"]["tables"]["colls"].append({"coll_id": 1, "coll_uri": "one", "coll_title": "Old", "coll_child": 0, "coll_active_time": 1}),
            lambda v: v["translate"]["tables"]["saved"].clear(),
            lambda v: v["translate"]["tables"]["saved"][0].update(tl="es"),
            lambda v: v["translate"]["tables"]["saved"][0].update(output="{}"),
            lambda v: v["translate"]["tables"]["saved"].append({**v["translate"]["tables"]["saved"][0], "id": "protection-2"}),
            lambda v: v["translate"]["tables"]["history"].append({**v["translate"]["tables"]["saved"][0], "input": "Old setup test"}),
            lambda v: v["translate"]["tables"]["cloud"].append(v["translate"]["tables"]["saved"][0]),
        ]
        for index, edit in enumerate(edits):
            changed = deepcopy(inventory)
            edit(changed)
            with self.subTest(case=index):
                self.assertFalse(business_baseline(changed)["passed"])
        for edit in (lambda v: v.pop("translate"), lambda v: v["translate"]["tables"].pop("history"),
                     lambda v: v["translate"].pop("environment")):
            changed = deepcopy(inventory)
            edit(changed)
            with self.assertRaises(ValueError):
                business_baseline(changed)

    def test_full_verification_requires_fresh_session_and_unchanged_inventory_and_closes_it(self):
        from resumebench.environments import reading_translation_verification as verifier
        from scripts.translate.environment import offline_assets
        for failure in (None, "missing_session", "changed_inventory", "cleanup"):
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder:
                controller = self.controller()
                device = Mock()
                device._driver = SimpleNamespace(session_id=None if failure == "missing_session" else "fresh-offline-session")
                device.preflight.return_value = {"passed": True}
                device.capture.return_value = {}
                if failure == "cleanup":
                    device.close.side_effect = RuntimeError("cleanup failed")
                controller.device_factory = Mock(return_value=device)
                def shell(*args, **kwargs):
                    if args[:3] == ("settings", "get", "global"):
                        return "1" if args[-1] == "airplane_mode_on" else "0"
                    return "0" if args[0] == "sh" else "Active default network: none"
                controller.shell = Mock(side_effect=shell)
                controller.animation_settings = Mock(return_value={"scales": "zero"})
                before = public_inventory()
                after = deepcopy(before)
                after["translate"]["tables"]["saved"][0]["accessed"] += 1
                if failure == "changed_inventory":
                    after["translate"]["tables"]["saved"][0]["created"] += 1
                output = Path(folder) / "verification"
                with patch.object(verifier, "read_business_inventory", side_effect=[before, after]), \
                     patch.object(verifier, "initialized_page", return_value=True), \
                     patch("scripts.translate.environment.verify_offline_environment",
                           return_value={"passed": True, "offline_assets": offline_assets()}):
                    if failure:
                        with self.assertRaises(SnapshotError):
                            verify_reading_translation_baseline(controller, output)
                    else:
                        self.assertTrue(verify_reading_translation_baseline(controller, output)["passed"])
                report = json.loads((output / "result.json").read_text())
                self.assertEqual(report["passed"], failure is None)
                self.assertEqual(device.preflight.call_count, 2)
                device.close.assert_called_once()
                self.assertEqual(controller.device_factory.call_count, 1)

    def test_initialized_pages_require_visible_exact_navigation_and_both_book_identities(self):
        from resumebench.schemas.readera import MATERIALS
        pages = {
            READERA: [{"content-desc": "Menu"}, {"text": "Books & documents"},
                      {"resource-id": READERA + ":id/fe", "content-desc": "Search books & documents"},
                      *[{"resource-id": READERA + ":id/uk", "text": item["title"]} for item in MATERIALS.values()]],
            TRANSLATE: [{"resource-id": TRANSLATE + ":id/" + name, key: value}
                        for name, key, value in (
                            ("enter_text_label", "text", "Translate text"),
                            ("language_button_a", "text", "English"),
                            ("language_button_b", "text", "Spanish"),
                            ("selected_account_disc", "content-desc", "Sign in"),
                            ("phrasebook_button", "content-desc", "Saved"))],
        }
        for package, attrs in pages.items():
            tree = ET.Element("hierarchy")
            for values in attrs:
                ET.SubElement(tree, "node", {"displayed": "true", "package": package,
                    "bounds": "[0,63][300,163]", **values})
            xml = ET.tostring(tree, encoding="unicode")
            state = {"activity": [package + ("/com.readera.MainActivity" if package == READERA else "/MainActivity")], "xml": xml}
            with self.subTest(package=package):
                self.assertTrue(initialized_page(state, package))
                self.assertFalse(initialized_page({**state, "activity": ["other/Main"]}, package))
                self.assertFalse(initialized_page({**state, "xml": xml.replace('displayed="true"', 'displayed="false"', 1)}, package))
                self.assertFalse(initialized_page({**state, "xml": xml.replace('[0,63][300,163]', '[0,2400][300,2600]', 1)}, package))
                ET.SubElement(tree, "node", {"displayed": "true", "package": "com.android.permissioncontroller",
                    "bounds": "[0,63][300,163]", "text": "Permission required"})
                self.assertFalse(initialized_page({**state, "xml": ET.tostring(tree, encoding="unicode")}, package))

    def test_reading_now_public_page_accepts_only_the_known_recent_subset(self):
        from resumebench.schemas.readera import MATERIALS
        tree = ET.Element("hierarchy")
        for values in ({"content-desc": "Menu"}, {"text": "Reading Now"},
                       {"resource-id": READERA + ":id/fe", "content-desc": "Search books & documents"},
                       {"resource-id": READERA + ":id/uk", "text": MATERIALS["epub"]["title"]}):
            ET.SubElement(tree, "node", {"displayed": "true", "package": READERA,
                          "bounds": "[0,63][300,163]", **values})
        def ready():
            return initialized_page({"activity": [READERA + "/com.readera.MainActivity"],
                                     "xml": ET.tostring(tree, encoding="unicode")}, READERA)
        self.assertTrue(ready())
        tree[-1].set("text", "Unrelated book")
        self.assertFalse(ready())
        tree[-1].set("text", MATERIALS["epub"]["title"])
        tree[1].set("text", "Books & documents")
        self.assertFalse(ready())
        tree[1].set("text", "Reading Now")
        ET.SubElement(tree, "node", {"displayed": "true", "package": READERA,
                      "bounds": "[0,63][300,163]", "resource-id": "android:id/alertTitle"})
        self.assertFalse(ready())

    def test_full_verification_records_offline_rejection_without_session_or_mutation(self):
        import json
        controller = self.controller()
        controller.device_factory = Mock()
        controller.shell = Mock(side_effect=["1", "1", "0"])
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "verification"
            with self.assertRaises(SnapshotError):
                verify_reading_translation_baseline(controller, output)
            report = json.loads((output / "result.json").read_text())
        self.assertFalse(report["passed"])
        self.assertEqual(report["scope"], "reading_translation_offline_public_baseline")
        self.assertEqual(report["error"]["type"], "SnapshotError")
        controller.device_factory.assert_not_called()
        self.assertTrue(all(call.args[:3] == ("settings", "get", "global") for call in controller.shell.call_args_list))

    def test_light_readiness_rejects_online_device_before_creating_appium_session(self):
        controller = self.controller()
        controller.device_factory = Mock()
        controller.shell = Mock(side_effect=["1", "1", "0"])
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(SnapshotError):
                controller.verify_runtime_ready(Path(folder) / "verification")
        controller.device_factory.assert_not_called()


if __name__ == "__main__":
    unittest.main()
