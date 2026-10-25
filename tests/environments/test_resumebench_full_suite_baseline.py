"""The complete suite keeps component admission and device inputs explicit."""
from copy import deepcopy
from itertools import chain, repeat
import json
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import xml.etree.ElementTree as ET
import unittest
from unittest.mock import Mock, patch

from resumebench.environments import baseline
from resumebench.core.numbering import retired_instances
from resumebench.environments import full_suite_verification as full
from resumebench.environments.snapshot import _Controller, SnapshotBackend, SnapshotError
from tests.cli.environment_fixtures import baseline_file
from tests.paths import PROJECT_ROOT


class FullSuiteBaselineTests(unittest.TestCase):
    def controller(self):
        return _Controller(serial="emulator-5560", adb_path="adb", appium_url="http://localhost:4729",
            avd_dir="/tmp/full.avd", emulator_binary="/tmp/emulator", profile="full_suite_v1")

    def test_frozen_contract_covers_active_catalog_and_preserves_retired_scope(self):
        contract = baseline.profile_contract("full_suite_v1")
        tasks = [task for task in json.loads((PROJECT_ROOT / "resumebench/configs/tasks.json").read_text())["tasks"]
                 if task["id"] <= 2200]
        active_ids = {task["id"] for task in tasks}
        retired_ids = set(retired_instances())
        self.assertEqual(len(active_ids), 177)
        self.assertEqual(len(retired_ids), 24)
        self.assertFalse(active_ids & retired_ids)
        self.assertEqual(set(contract["allowed_task_ids"]), active_ids | retired_ids)
        self.assertEqual(len(contract["allowed_task_ids"]), 201)
        self.assertEqual(len(contract["app_versions"]), 18)
        for task in tasks:
            self.assertEqual(contract["app_versions"][task["app"]], task["environment"]["app_version"])
            component = baseline.full_suite_component_for_task(task["id"])
            self.assertIn(task["id"], contract["verification"]["components"][component]["allowed_task_ids"])
        for name, component in contract["verification"]["components"].items():
            self.assertEqual(component, baseline.profile_contract(name))
        with tempfile.TemporaryDirectory() as directory:
            manifest = baseline.load_baseline(baseline_file(Path(directory), profile="full_suite_v1"))
        self.assertEqual(baseline.validate_baseline(manifest, task_ids=sorted(active_ids)), manifest)
        # Parsing historical baseline scope remains valid after its instances retire.
        self.assertEqual(baseline.validate_baseline(manifest, task_ids=contract["allowed_task_ids"]), manifest)
        for mutate in (lambda value: value["allowed_task_ids"].pop(),
                       lambda value: value.update(allowed_task_ids=sorted(active_ids)),
                       lambda value: value["app_versions"].pop("org.readera"),
                       lambda value: value["verification"]["offline_apps_online_policy"].clear(),
                       lambda value: value["verification"]["components"]["reading_translation_offline_v4"]
                           ["verification"]["network"].update(wifi_on="1")):
            changed = deepcopy(manifest)
            mutate(changed)
            changed["manifest_sha256"] = baseline.manifest_digest(changed)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(changed)

    def test_v2_adds_only_maps_units_and_keeps_v1_frozen(self):
        old = baseline.profile_contract("full_suite_v1")
        new = baseline.profile_contract("full_suite_v2")
        active = [t for t in json.loads((PROJECT_ROOT / "resumebench/configs/tasks.json").read_text())["tasks"]
                  if t["id"] <= 2202]
        self.assertEqual(set(new["allowed_task_ids"]), {t["id"] for t in active} | set(retired_instances()))
        self.assertEqual(set(new["allowed_task_ids"]) - set(old["allowed_task_ids"]), {2201,2202})
        self.assertEqual(len(old["allowed_task_ids"]),201)
        for key in ("environment","app_versions"):
            self.assertEqual(new[key],old[key])
        before = deepcopy(old)
        controller = _Controller(serial="emulator-5560", adb_path="adb", appium_url="http://localhost:4729",
            avd_dir="/tmp/full.avd", emulator_binary="/tmp/emulator", profile="full_suite_v2")
        for tid in (2011,2201,2202):
            controller.set_task_context(tid)
            self.assertEqual(controller.task_context["component"],"catalog_v14")
            self.assertEqual(full.component_view(controller).profile,"catalog_v14")
        with self.assertRaises(baseline.BaselineError):
            self.controller().set_task_context(2201)
        self.assertEqual(baseline.profile_contract("full_suite_v1"),before)
        with tempfile.TemporaryDirectory() as folder:
            manifest=baseline.load_baseline(baseline_file(Path(folder),profile="full_suite_v2"),task_ids=[2201,2202])
            self.assertEqual(manifest["verification"],new["verification"])
        calls=[]
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(full,"normalize_component",side_effect=lambda c, component=None: calls.append(component) or {"passed":True}), \
                patch.object(full,"initialize_offline_translate",return_value={"passed":True}), \
                patch.object(full,"verify_component_inputs",return_value={"passed":True}), \
                patch.object(_Controller,"verify_public_baseline",return_value={"passed":True}):
            result=full.verify_full_suite_baseline(controller,Path(folder)/"full")
        self.assertTrue(result["passed"])
        self.assertEqual(calls[:-1],list(baseline.full_suite_components("full_suite_v2")))

    def test_v3_adds_only_seven_gallery_instances_and_preserves_v2(self):
        old = baseline.profile_contract("full_suite_v2")
        new = baseline.profile_contract("full_suite_v3")
        active = [t for t in json.loads((PROJECT_ROOT / "resumebench/configs/tasks.json").read_text())["tasks"] if t['id'] <= 2209]
        self.assertEqual(set(new["allowed_task_ids"]), {t["id"] for t in active} | set(retired_instances()))
        self.assertEqual(set(new["allowed_task_ids"]) - set(old["allowed_task_ids"]), set(range(2203,2210)))
        for key in ("environment", "app_versions"):
            self.assertEqual(new[key],old[key])
        with tempfile.TemporaryDirectory() as folder:
            manifest=baseline.load_baseline(baseline_file(Path(folder),profile="full_suite_v3"),task_ids=list(range(2203,2210)))
            self.assertEqual(manifest["verification"],new["verification"])
        controller = _Controller(serial="emulator-5560", adb_path="adb", appium_url="http://localhost:4729",
            avd_dir="/tmp/full.avd", emulator_binary="/tmp/emulator", profile="full_suite_v3")
        for tid in range(2203,2210):
            controller.set_task_context(tid)
            self.assertEqual(full.component_view(controller).profile,"catalog_v15")

    def test_v4_admits_chrome_in_the_browser_component_and_keeps_v3_frozen(self):
        old=baseline.profile_contract('full_suite_v3');new=baseline.profile_contract('full_suite_v4')
        active=[t for t in json.loads((PROJECT_ROOT/'resumebench/configs/tasks.json').read_text())['tasks'] if t['id']<=2216]
        self.assertEqual(set(new['allowed_task_ids']),{t['id'] for t in active}|set(retired_instances()))
        self.assertEqual(set(new['allowed_task_ids'])-set(old['allowed_task_ids']),set(range(2210,2217)))
        self.assertEqual(new['environment'],old['environment']);self.assertEqual(new['app_versions'],old['app_versions'])
        self.assertEqual(new['verification']['default_component'],'catalog_v15')
        for tid in range(2210,2217):
            self.assertEqual(baseline.full_suite_component_for_task(tid,'full_suite_v4'),'browser_podcast_v5')
            with self.assertRaises(baseline.BaselineError):baseline.full_suite_component_for_task(tid,'full_suite_v3')
        with tempfile.TemporaryDirectory() as folder:
            baseline.load_baseline(baseline_file(Path(folder),profile='full_suite_v4'),task_ids=list(range(2210,2217)))

    def test_v5_admits_only_seven_breezy_cities_and_keeps_v4_frozen(self):
        old = baseline.profile_contract('full_suite_v4'); new = baseline.profile_contract('full_suite_v5')
        active = json.loads((PROJECT_ROOT/'resumebench/configs/tasks.json').read_text())['tasks']
        self.assertEqual(set(new['allowed_task_ids']), {t['id'] for t in active} | set(retired_instances()))
        self.assertEqual(set(new['allowed_task_ids']) - set(old['allowed_task_ids']), set(range(2217,2224)))
        self.assertEqual(new['environment'], old['environment'])
        self.assertEqual(new['app_versions'], old['app_versions'])
        for tid in range(2217,2224):
            self.assertEqual(baseline.full_suite_component_for_task(tid,'full_suite_v5'), 'habit_weather_v8')
            with self.assertRaises(baseline.BaselineError): baseline.full_suite_component_for_task(tid,'full_suite_v4')
        for component in baseline.full_suite_components('full_suite_v4'):
            if component != 'habit_weather_v7':
                self.assertEqual(new['verification']['components'][component], old['verification']['components'][component])
        self.assertEqual(baseline.profile_contract('habit_weather_v8')['verification'],
                         baseline.profile_contract('habit_weather_v7')['verification'])
        with tempfile.TemporaryDirectory() as folder:
            baseline.load_baseline(baseline_file(Path(folder),profile='full_suite_v5'),task_ids=list(range(2217,2224)))

    def test_task_context_is_validated_and_cannot_mutate_parent_profile(self):
        controller = self.controller()
        self.assertEqual(controller.task_context, {"task_id": None, "component": "catalog_v13"})
        controller.set_task_context(2100)
        self.assertEqual(controller.task_context, {"task_id": 2100, "component": "reading_translation_offline_v4"})
        controller.task_context["component"] = "bad"
        self.assertEqual(full.component_view(controller).profile, "reading_translation_offline_v4")
        self.assertEqual(controller.profile, "full_suite_v1")
        for task in (True, "2100", 1, 999999):
            with self.assertRaises(baseline.BaselineError):
                controller.set_task_context(task)
        controller.set_task_context(None)
        self.assertEqual(controller.task_context["component"], "catalog_v13")
        with tempfile.TemporaryDirectory() as directory:
            manifest = baseline.load_baseline(baseline_file(Path(directory), profile="full_suite_v1"))
        backend = SnapshotBackend(manifest, adb_path="adb", appium_url="http://localhost:4729", task_id=2054)
        self.assertEqual(backend.task_context, {"task_id": 2054, "component": "online_v3"})

    def test_full_verification_requires_all_components_and_restores_selected_inputs(self):
        controller = self.controller()
        controller.set_task_context(2100)
        order = []
        def verify(view, output):
            order.append(view.profile)
            return {"passed": True, "scope": "existing_strict_component"}
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(_Controller, "verify_public_baseline", verify), \
                patch.object(full, "normalize_component", return_value={"status": "applied"}) as normalize, \
                patch.object(full, "initialize_offline_translate", return_value={"passed": True}) as startup, \
                patch.object(full, "verify_component_inputs", return_value={"passed": True}):
            report = full.verify_full_suite_baseline(controller, Path(directory) / "verification")
        self.assertEqual(order, list(baseline.FULL_SUITE_COMPONENT_PROFILES))
        self.assertTrue(report["passed"])
        self.assertEqual(normalize.call_count, 6)
        self.assertEqual(startup.call_count, 2)
        self.assertEqual(startup.call_args.args[1].name, "selected-translate-startup")
        self.assertEqual(normalize.call_args.args, (controller,))
        self.assertEqual(report["task_context"], controller.task_context)
        self.assertEqual(controller.profile, "full_suite_v1")

    def test_component_failure_never_publishes_full_success(self):
        controller = self.controller()
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(_Controller, "verify_public_baseline", return_value={"passed": False}), \
                patch.object(full, "normalize_component", return_value={"status": "applied"}):
            output = Path(directory) / "verification"
            with self.assertRaises(SnapshotError):
                full.verify_full_suite_baseline(controller, output)
            report = json.loads((output / "result.json").read_text())
            self.assertFalse(report["passed"])
            self.assertEqual(list(report["components"]), ["catalog_v13"])

    def network_shell(self, controller):
        settings = {}
        def shell(*args, **kwargs):
            if args[:3] == ("settings", "put", "global"):
                settings[args[3]] = args[4]
                return ""
            if args[:3] == ("settings", "get", "global"):
                return settings[args[3]]
            if args == ("dumpsys", "connectivity"):
                return "Active default network: " + ("none" if settings["airplane_mode_on"] == "1" else "101")
            if args == ("date", "+%s"):
                return str(int(time.time()))
            return ""
        controller.shell = Mock(side_effect=shell)
        controller.console = Mock(return_value="OK")
        return settings

    def test_offline_then_online_normalizes_radios_proxy_and_clock(self):
        controller = self.controller()
        settings = self.network_shell(controller)
        controller.set_task_context(2100)
        report = full.normalize_component(controller)
        self.assertEqual(report["network"]["active_default_network"], "none")
        self.assertEqual(settings["wifi_on"], "0")
        self.assertEqual(settings["airplane_mode_on"], "1")
        self.assertTrue(full.verify_component_inputs(controller)["passed"])
        controller.set_task_context(2054)
        report = full.normalize_component(controller)
        self.assertEqual(report["network"]["active_default_network"], "101")
        self.assertEqual(settings["wifi_on"], "1")
        self.assertEqual(settings["airplane_mode_on"], "0")
        self.assertEqual(settings["mobile_data"], "0")
        self.assertEqual(settings["http_proxy"], "10.0.2.2:7890")
        self.assertTrue(full.verify_component_inputs(controller)["passed"])
        commands = [call.args for call in controller.shell.call_args_list]
        self.assertIn(("cmd", "connectivity", "airplane-mode", "enable"), commands)
        self.assertIn(("cmd", "connectivity", "airplane-mode", "disable"), commands)
        self.assertFalse(any(args[:2] == ("pm", "clear") for args in commands))

    def test_translate_is_stopped_before_every_online_transition(self):
        controller = self.controller()
        self.network_shell(controller)
        for task in (157, 2054, 2082, 2102):
            controller.shell.reset_mock()
            controller.set_task_context(task)
            report = full.normalize_component(controller)
            self.assertEqual(report["offline_apps_stopped"], ["com.google.android.apps.translate"])
            calls = [call.args for call in controller.shell.call_args_list]
            self.assertEqual(calls[0], ("am", "force-stop", "com.google.android.apps.translate"))
            self.assertEqual(calls[1], ("cmd", "connectivity", "airplane-mode", "disable"))
        controller.shell.reset_mock()
        controller.set_task_context(2100)
        report = full.normalize_component(controller)
        self.assertEqual(report["offline_apps_stopped"], [])
        self.assertFalse(any(call.args[:2] == ("am", "force-stop") for call in controller.shell.call_args_list))

    def test_translate_stop_failure_prevents_enabling_network(self):
        controller = self.controller()
        controller.shell = Mock(side_effect=SnapshotError("force-stop failed"))
        with self.assertRaises(SnapshotError):
            full.normalize_component(controller)
        controller.shell.assert_called_once_with("am", "force-stop", "com.google.android.apps.translate", timeout=30)

    def test_catalog_normalization_retains_elapsed_time_anchor(self):
        controller = self.controller()
        self.network_shell(controller)
        report = full.normalize_component(controller)
        self.assertEqual(report["clock"]["utc"], "2026-09-20T04:00:00Z")
        self.assertIsInstance(controller.environment_normalized_epoch, int)
        self.assertEqual(full.component_view(controller).environment_normalized_epoch,
                         controller.environment_normalized_epoch)
        controller.console.assert_called_once_with("geo", "fix", "-122.4194", "37.7749")

    def test_restore_binds_each_selected_component_to_its_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            manifest = baseline.load_baseline(baseline_file(root, profile="full_suite_v1"))
            backend = SnapshotBackend(manifest, adb_path="adb", appium_url="http://localhost:4729")
            backend.identity = Mock(return_value=manifest["identity"])
            backend.close_sessions = Mock(return_value=[])
            backend.console = Mock(return_value="OK")
            backend.wait_ready = Mock()
            backend.sessions = Mock(return_value=[])
            with patch("resumebench.environments.snapshot.snapshot_payloads", return_value=manifest["snapshot_files"]), \
                    patch.object(full, "normalize_component", return_value={"status": "applied"}) as normalize, \
                    patch.object(full, "verify_full_suite_runtime", return_value={"passed": True,
                        "scope": "emulator_runtime_ready", "business_state_verified": False}):
                for task, component in ((2100, "reading_translation_offline_v4"), (2054, "online_v3")):
                    backend.set_task_context(task)
                    report = backend.restore(root / str(task), verification_level="light")
                    self.assertTrue(report["passed"])
                    self.assertEqual(report["task_context"], {"task_id": task, "component": component})
                self.assertEqual(normalize.call_count, 2)

    def test_light_verification_preserves_readiness_scope_and_fails_bad_context(self):
        controller = self.controller()
        controller.set_task_context(2100)
        with tempfile.TemporaryDirectory() as directory, \
                patch.object(_Controller, "verify_runtime_ready", return_value={"passed": True,
                    "scope": "emulator_runtime_ready", "business_state_verified": False}), \
                patch.object(full, "initialize_offline_translate", return_value={"passed": True}), \
                patch.object(full, "verify_component_inputs", side_effect=SnapshotError("offline mismatch")):
            output = Path(directory) / "verification"
            with self.assertRaises(SnapshotError):
                full.verify_full_suite_runtime(controller, output)
            self.assertFalse(json.loads((output / "result.json").read_text())["passed"])


class OfflineTranslateStartupTests(unittest.TestCase):
    def state(self, page="prompt"):
        package = full.TRANSLATE
        prefix = package + ":id/"
        root = ET.Element("hierarchy")
        def node(resource, **attrs):
            return ET.SubElement(root, "node", {"package": package, "resource-id": prefix + resource,
                "class": "android.widget.TextView", "displayed": "true", "enabled": "true",
                "clickable": "false", "bounds": "[42,100][1038,200]", **attrs})
        if page == "prompt":
            node("express_sign_in_modal", **{"class": "android.widget.FrameLayout"})
            node("esi_custom_header_title", text="Back up your translation history")
            node("secondary_action_button", text="Cancel", clickable="true", **{"class": "android.widget.Button"})
            node("sign_in_button", text="Sign In", clickable="true", **{"class": "android.widget.Button"})
        else:
            for resource, attrs in (("enter_text_label", {"text": "Translate text"}),
                    ("language_button_a", {"text": "English"}), ("language_button_b", {"text": "Spanish"}),
                    ("selected_account_disc", {"content-desc": "Sign in"}),
                    ("phrasebook_button", {"content-desc": "Saved"})):
                node(resource, **attrs)
        return {"activity": [package + "/" + package + ".TranslateActivity"], "xml": ET.tostring(root, encoding="unicode")}

    def setup_startup(self):
        from tests.environments.test_resumebench_reading_translation_baseline import public_inventory
        controller = _Controller(serial="emulator-5560", adb_path="adb", appium_url="http://localhost:4729",
            avd_dir="/tmp/full.avd", emulator_binary="/tmp/emulator", profile="full_suite_v1")
        controller.set_task_context(2100)
        device = Mock()
        device._driver = SimpleNamespace(session_id="translate-startup-session")
        device.preflight.return_value = {"passed": True}
        device.capture.side_effect = chain([self.state()], repeat(self.state("home")))
        controller.device_factory = Mock(return_value=device)
        clock = SimpleNamespace(now=0.0)
        for timer in (patch.object(full.time, "monotonic", lambda: clock.now),
                      patch.object(full.time, "sleep", lambda seconds: setattr(clock, "now", clock.now + seconds))):
            timer.start()
            self.addCleanup(timer.stop)
        return controller, device, public_inventory()["translate"]

    def test_recognizes_only_exact_visible_owned_backup_prompt(self):
        self.assertEqual(full.translate_startup_page(self.state()), "backup_prompt")
        self.assertEqual(full.translate_startup_page(self.state("home")), "home")
        for attrs in ({"text": "Delete all saved translations"}, {"displayed": "false"},
                      {"enabled": "false"}, {"bounds": "[0,2500][1000,2600]"},
                      {"package": "com.other.app"}):
            state = self.state()
            tree = ET.fromstring(state["xml"])
            list(tree)[2].attrib.update(attrs)
            state["xml"] = ET.tostring(tree, encoding="unicode")
            with self.subTest(attrs=attrs), self.assertRaises(SnapshotError):
                full.translate_startup_page(state)
        state = self.state()
        state["xml"] = state["xml"].replace("Back up your translation history", "Sign in to continue")
        with self.assertRaises(SnapshotError):
            full.translate_startup_page(state)

    def test_cancels_once_offline_and_preserves_complete_business_projection(self):
        controller, device, before = self.setup_startup()
        after = deepcopy(before)
        after["tables"]["saved"][0]["accessed"] += 1
        events = []
        def network(*args):
            events.append("offline")
            return {"passed": True}
        device.execute_control.side_effect = lambda action, **kwargs: events.append(action["op"])
        with tempfile.TemporaryDirectory() as folder, \
                patch("resumebench.environments.reading_translation_verification.verify_offline_network", side_effect=network), \
                patch("resumebench.evaluation.apps.translate.read_translate_snapshot", side_effect=[before, after]):
            report = full.initialize_offline_translate(controller, Path(folder) / "startup")
        self.assertTrue(report["passed"])
        self.assertEqual(report["cancel_count"], 1)
        self.assertTrue(report["business_inventory_unchanged"])
        self.assertEqual(events, ["offline", "offline", "activate_app", "offline", "click", "offline"])
        actions = [call.args[0] for call in device.execute_control.call_args_list]
        self.assertEqual(actions[1], {"op": "click", "target": {"by": "id",
            "value": full.TRANSLATE + ":id/secondary_action_button"}})
        self.assertEqual(len(actions), 2)
        device.close.assert_called_once()

    def test_transient_home_then_delayed_prompt_requires_cancel_and_stable_home(self):
        controller, device, before = self.setup_startup()
        device.capture.side_effect = chain([self.state("home"), self.state()], repeat(self.state("home")))
        capture_counts_at_action = []
        device.execute_control.side_effect = lambda action, **kwargs: capture_counts_at_action.append(
            (action["op"], device.capture.call_count))
        with tempfile.TemporaryDirectory() as folder, \
                patch("resumebench.environments.reading_translation_verification.verify_offline_network", return_value={"passed": True}), \
                patch("resumebench.evaluation.apps.translate.read_translate_snapshot", return_value=before):
            report = full.initialize_offline_translate(controller, Path(folder) / "startup")
        self.assertTrue(report["passed"])
        self.assertEqual(report["cancel_count"], 1)
        self.assertEqual(capture_counts_at_action, [("activate_app", 0), ("click", 2)])
        self.assertGreaterEqual(report["home_stability"]["observed_seconds"], 5)
        self.assertGreaterEqual(report["home_stability"]["captures"], 2)
        self.assertGreater(device.capture.call_count, 3)
        device.close.assert_called_once()

    def test_transient_home_cannot_pass_after_shared_deadline(self):
        controller, device, before = self.setup_startup()
        controller.timeout = 3
        device.capture.side_effect = repeat(self.state("home"))
        with tempfile.TemporaryDirectory() as folder, \
                patch("resumebench.environments.reading_translation_verification.verify_offline_network", return_value={"passed": True}), \
                patch("resumebench.evaluation.apps.translate.read_translate_snapshot", return_value=before):
            output = Path(folder) / "startup"
            with self.assertRaises(SnapshotError):
                full.initialize_offline_translate(controller, output)
            report = json.loads((output / "result.json").read_text())
        self.assertFalse(report["passed"])
        self.assertNotIn("initialized_page", report)
        self.assertEqual(report["cancel_count"], 0)
        device.close.assert_called_once()

    def test_online_device_is_rejected_before_session_or_ui_actions(self):
        controller, device, _ = self.setup_startup()
        with tempfile.TemporaryDirectory() as folder, \
                patch("resumebench.environments.reading_translation_verification.verify_offline_network",
                      side_effect=SnapshotError("online")), \
                patch("resumebench.evaluation.apps.translate.read_translate_snapshot") as inventory:
            with self.assertRaises(SnapshotError):
                full.initialize_offline_translate(controller, Path(folder) / "startup")
        controller.device_factory.assert_not_called()
        device.execute_control.assert_not_called()
        inventory.assert_not_called()

    def test_business_mutation_or_cloud_rows_reject_startup_and_close_session(self):
        for failure in ("saved", "history", "cloud", "before_cloud"):
            controller, device, before = self.setup_startup()
            after = deepcopy(before)
            if failure == "saved":
                after["tables"]["saved"][0]["created"] += 1
            elif failure == "history":
                after["tables"]["history"].append(deepcopy(before["tables"]["saved"][0]))
            elif failure == "cloud":
                after["tables"]["cloud"].append(deepcopy(before["tables"]["saved"][0]))
            else:
                before["tables"]["cloud"].append(deepcopy(before["tables"]["saved"][0]))
            with self.subTest(failure=failure), tempfile.TemporaryDirectory() as folder, \
                    patch("resumebench.environments.reading_translation_verification.verify_offline_network", return_value={"passed": True}), \
                    patch("resumebench.evaluation.apps.translate.read_translate_snapshot", side_effect=[before, after]):
                output = Path(folder) / "startup"
                with self.assertRaises(SnapshotError):
                    full.initialize_offline_translate(controller, output)
                self.assertFalse(json.loads((output / "result.json").read_text())["passed"])
            if failure == "before_cloud":
                controller.device_factory.assert_not_called()
            else:
                device.close.assert_called_once()

    def test_unknown_foreign_prompt_never_clicks_any_control(self):
        controller, device, before = self.setup_startup()
        state = self.state()
        state["xml"] = state["xml"].replace(full.TRANSLATE, "com.foreign.app")
        device.capture.side_effect = [state]
        with tempfile.TemporaryDirectory() as folder, \
                patch("resumebench.environments.reading_translation_verification.verify_offline_network", return_value={"passed": True}), \
                patch("resumebench.evaluation.apps.translate.read_translate_snapshot", return_value=before):
            with self.assertRaises(SnapshotError):
                full.initialize_offline_translate(controller, Path(folder) / "startup")
        self.assertEqual([call.args[0]["op"] for call in device.execute_control.call_args_list], ["activate_app"])
        device.close.assert_called_once()

    def test_home_needs_no_cancel_and_reading_runtime_has_separate_evidence_paths(self):
        controller, device, before = self.setup_startup()
        device.capture.side_effect = repeat(self.state("home"))
        with tempfile.TemporaryDirectory() as folder, \
                patch("resumebench.environments.reading_translation_verification.verify_offline_network", return_value={"passed": True}), \
                patch("resumebench.evaluation.apps.translate.read_translate_snapshot", return_value=before):
            report = full.initialize_offline_translate(controller, Path(folder) / "startup")
        self.assertEqual(report["cancel_count"], 0)
        with tempfile.TemporaryDirectory() as folder, \
                patch.object(full, "initialize_offline_translate", return_value={"passed": True}) as startup, \
                patch.object(_Controller, "verify_runtime_ready", return_value={"passed": True,
                    "scope": "emulator_runtime_ready", "business_state_verified": False}) as ready, \
                patch.object(full, "verify_component_inputs", return_value={"passed": True}):
            output = Path(folder) / "verification"
            report = full.verify_full_suite_runtime(controller, output)
            self.assertEqual(startup.call_args.args[1], output / "translate-startup")
            self.assertEqual(ready.call_args.args[0], output / "runtime-ready")
            self.assertEqual(report["scope"], "emulator_runtime_ready")
            self.assertEqual(report["task_context"], controller.task_context)
            self.assertTrue((output / "result.json").is_file())


if __name__ == "__main__":
    unittest.main()
