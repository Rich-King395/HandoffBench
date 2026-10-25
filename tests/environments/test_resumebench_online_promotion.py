"""Promotion reuses payloads after full restore without claiming task acceptance."""
from contextlib import nullcontext, redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.environments import baseline, manager, promotion
from resumebench.environments.journal import atomic_write_json
from scripts import manage_resumebench_environment as cli
from scripts import run_resumebench_batch as batch
from tests.cli.environment_fixtures import baseline_file


class OnlinePromotionTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = baseline_file(self.root, profile="online_v1")
        self.original = baseline.load_baseline(self.source)
        self.output = self.root / "online-v2.json"
        self.backend = Mock()
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value = {
            "passed": True, "status": "ok", "scope": "whole_emulator_baseline",
            "baseline_id": self.original["baseline_id"], "device_serial": self.original["device_serial"],
            "verification_level": "full", "verification": {"passed": True},
        }
        self.backend_patch = patch.object(promotion, "SnapshotBackend", return_value=self.backend)
        self.backend_constructor = self.backend_patch.start()
        self.addCleanup(self.backend_patch.stop)
        payload_patch = patch.object(promotion, "snapshot_payloads", return_value=self.original["snapshot_files"])
        self.payloads = payload_patch.start()
        self.addCleanup(payload_patch.stop)
        journal_patch = patch.object(manager, "ROOT", self.root)
        journal_patch.start()
        self.addCleanup(journal_patch.stop)

    def promote(self, **kwargs):
        return promotion.promote_baseline(**{
            "source": self.source, "device": self.original["device_serial"], "profile": "online_v2",
            "baseline_id": "online-v2", "output": self.output, "adb_path": "offline-adb",
            "appium_url": "http://localhost:1", "lock_fd": 17, **kwargs,
        })

    def receipt(self):
        return json.loads((self.root / "online-v2.promotion/result.json").read_text())

    def test_full_v6_reuses_v5_payloads_with_only_declared_runtime_clock_change(self):
        self.source = baseline_file(self.root, profile="full_suite_v5")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value.update(baseline_id=self.original["baseline_id"])
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        value = self.promote(profile="full_suite_v6", baseline_id="full-v6")
        self.assertEqual(value, baseline.load_baseline(self.output, task_ids=[2007,2033]))
        self.assertEqual(value["allowed_task_ids"], self.original["allowed_task_ids"])
        for key in ("snapshot_name", "snapshot_files", "identity", "app_versions", "environment"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(self.source.read_bytes(), before)
        self.assertFalse(self.receipt()["snapshot_saved"])
        self.assertEqual(self.receipt()["new_task_ids"], [])
        self.backend.restore.assert_called_once()

    def test_reuses_verified_snapshot_preserves_source_and_marks_scope_honestly(self):
        before = self.source.read_bytes()
        value = self.promote()
        self.assertEqual(value, baseline.load_baseline(self.output, task_ids=[2058, 2061]))
        self.assertEqual(value["profile"], "online_v2")
        self.assertEqual(value["allowed_task_ids"], list(range(2054, 2062)))
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(self.output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        self.assertEqual(self.backend_constructor.call_args.kwargs["lock_fd"], 17)
        receipt = self.receipt()
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])
        self.assertEqual(receipt["new_task_ids"], [2058, 2059, 2060, 2061])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        journal = manager.EnvironmentManager(self.original, backend=self.backend).state
        self.assertEqual(journal["phase"], "BASELINE_VERIFIED")
        self.assertFalse(journal["needs_recovery"])
        # The next batch may switch only at this clean boundary, and it still
        # has to restore its own baseline before preparing a task.
        new_backend = Mock()
        new_backend.restore.return_value = {**self.backend.restore.return_value, "baseline_id": value["baseline_id"]}
        new_manager = manager.EnvironmentManager(value, backend=new_backend)
        with self.assertRaisesRegex(manager.EnvironmentError, "Restore and verify"):
            new_manager.begin_trial("new-task", directory=self.root / "new-trial")
        new_restore = new_manager.restore(self.root / "new-restore", reason="first_v2_trial")
        self.assertTrue(new_restore["passed"])
        self.assertEqual(new_manager.state["baseline_id"], "online-v2")
        binding = new_manager.begin_trial("new-task", directory=self.root / "new-trial")
        self.assertEqual(binding["baseline_id"], "online-v2")
        self.assertEqual(binding["generation"], new_restore["generation"])

    def unfinished_trial(self):
        instance = manager.EnvironmentManager(self.original, backend=self.backend)
        self.assertTrue(instance.restore(self.root / "old-restore", reason="old_trial")["passed"])
        directory = self.root / "old-trial"
        directory.mkdir()
        (directory / "run-log.json").write_text('{"task_success":null}')
        instance.begin_trial("unfinished", directory=directory)
        self.backend.reset_mock()
        self.backend.capture_evidence.return_value = {"passed": True, "status": "ok"}
        return instance, directory

    def test_promotion_seals_unfinished_source_trial_before_loading_snapshot(self):
        instance, directory = self.unfinished_trial()
        def restore_after_seal(output):
            state = json.loads(instance.journal_path.read_text())
            self.assertTrue(state["trial"]["result_saved"])
            sealed = json.loads((directory / "environment/result-seal.json").read_text())
            self.assertEqual(sealed["result"]["status"], "interrupted")
            self.assertIsNone(sealed["result"]["task_success"])
            self.assertIn(str(directory / "run-log.json"), [item["path"] for item in sealed["evidence"]])
            return self.backend.restore.return_value
        self.backend.restore.side_effect = restore_after_seal
        self.promote()
        self.backend.capture_evidence.assert_called_once()
        self.backend.restore.assert_called_once()
        self.assertTrue(self.receipt()["restore"]["interrupted_seal"])

    def test_failure_to_persist_old_trial_evidence_blocks_promotion_restore(self):
        instance, directory = self.unfinished_trial()
        self.backend.capture_evidence.side_effect = OSError("cannot persist screenshot")
        with self.assertRaisesRegex(OSError, "cannot persist"):
            self.promote()
        self.backend.restore.assert_not_called()
        self.assertFalse(self.output.exists())
        self.assertFalse(instance.state["trial"]["result_saved"])
        self.assertTrue((directory / "run-log.json").exists())

    def test_failed_full_restore_never_publishes_a_manifest(self):
        self.backend.restore.return_value["passed"] = False
        with self.assertRaisesRegex(promotion.SnapshotError, "full restoration failed"):
            self.promote()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.receipt()["passed"])
        self.assertTrue(manager.EnvironmentManager(self.original, backend=self.backend).state["needs_recovery"])

    def test_altered_payload_or_identity_is_rejected_after_restore(self):
        self.payloads.return_value = [{**self.original["snapshot_files"][0], "sha256": "3" * 64}]
        with self.assertRaisesRegex(promotion.SnapshotError, "identity or payload"):
            self.promote()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.receipt()["passed"])

    def test_source_changed_during_restore_is_rejected(self):
        def changed_source(output):
            self.source.write_text(self.source.read_text() + "\n")
            return {"passed": True, "status": "ok", "scope": "whole_emulator_baseline",
                    "baseline_id": self.original["baseline_id"], "device_serial": self.original["device_serial"],
                    "verification_level": "full"}
        self.backend.restore.side_effect = changed_source
        with self.assertRaisesRegex(baseline.BaselineError, "changed during"):
            self.promote()
        self.assertFalse(self.output.exists())

    def test_invalid_transition_existing_output_or_identity_never_restores(self):
        cases = ({"profile": "catalog_v4"}, {"profile": "online_v3"}, {"baseline_id": self.original["baseline_id"]},
                 {"device": "emulator-5996"}, {"output": self.source},
                 {"output": Path(self.original["avd_dir"]) / "new.json"})
        for kwargs in cases:
            with self.subTest(kwargs=kwargs), self.assertRaises(baseline.BaselineError):
                self.promote(**kwargs)
        self.backend.restore.assert_not_called()
        self.assertFalse((self.root / "online-v2.promotion").exists())

    def test_full_suite_v1_to_v2_reuses_snapshot_with_new_component_admission(self):
        directory=self.root/"source-full";directory.mkdir()
        self.source=baseline_file(directory,profile="full_suite_v1")
        self.original=baseline.load_baseline(self.source)
        self.backend.identity.return_value=self.original["identity"]
        self.backend.restore.return_value["baseline_id"]=self.original["baseline_id"]
        self.payloads.return_value=self.original["snapshot_files"]
        before=self.source.read_bytes()
        value=self.promote(profile="full_suite_v2",baseline_id="full-v2",output=self.root/"full-v2.json")
        self.assertEqual(set(value["allowed_task_ids"])-set(self.original["allowed_task_ids"]),{2201,2202})
        for key in ("snapshot_name","snapshot_files","identity","app_versions","environment"):
            self.assertEqual(value[key],self.original[key])
        self.assertEqual(self.source.read_bytes(),before)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        self.assertEqual(value["verification"],baseline.profile_contract("full_suite_v2")["verification"])

    def test_full_suite_v1_or_v2_to_v3_reuses_only_verified_unchanged_payload(self):
        for source in ("full_suite_v1", "full_suite_v2"):
            with self.subTest(source=source):
                directory=self.root/source;directory.mkdir()
                self.source=baseline_file(directory,device="emulator-5996" if source=="full_suite_v2" else "emulator-5998",profile=source)
                self.original=baseline.load_baseline(self.source)
                self.backend.identity.return_value=self.original["identity"]
                self.backend.restore.return_value["baseline_id"]=self.original["baseline_id"]
                self.backend.restore.return_value["device_serial"]=self.original["device_serial"]
                self.payloads.return_value=self.original["snapshot_files"]
                value=self.promote(profile="full_suite_v3",baseline_id=source+"-v3",output=self.root/(source+"-v3.json"))
                self.assertEqual(set(value["allowed_task_ids"])-set(self.original["allowed_task_ids"]),
                                 set(range(2201 if source=="full_suite_v1" else 2203,2210)))
                self.assertEqual(value["snapshot_files"],self.original["snapshot_files"])
                contract=baseline.profile_contract("full_suite_v3")
                contract["verification"]["components"]["catalog_v15"]["verification"]["maps"]["distance_units"]="kilometers"
                with patch.object(promotion,"profile_contract",return_value=contract):
                    with self.assertRaisesRegex(baseline.BaselineError,"public snapshot state"):
                        self.promote(profile="full_suite_v3",baseline_id="bad-v3",output=self.root/(source+"-bad.json"))

    def test_full_suite_v3_to_v4_changes_only_browser_component_admission(self):
        directory=self.root/'source-full-v3';directory.mkdir()
        self.source=baseline_file(directory,profile='full_suite_v3');self.original=baseline.load_baseline(self.source)
        self.backend.identity.return_value=self.original['identity']
        self.backend.restore.return_value['baseline_id']=self.original['baseline_id']
        self.payloads.return_value=self.original['snapshot_files']
        before=self.source.read_bytes()
        value=self.promote(profile='full_suite_v4',baseline_id='full-v4',output=self.root/'full-v4.json')
        self.assertEqual(set(value['allowed_task_ids'])-set(self.original['allowed_task_ids']),set(range(2210,2217)))
        self.assertEqual(value['snapshot_files'],self.original['snapshot_files']);self.assertEqual(self.source.read_bytes(),before)
        contract=baseline.profile_contract('full_suite_v4')
        contract['verification']['components']['browser_podcast_v5']['verification']['scope']='changed'
        self.backend.restore.reset_mock()
        with patch.object(promotion,'profile_contract',return_value=contract):
            with self.assertRaisesRegex(baseline.BaselineError,'public snapshot state'):
                self.promote(profile='full_suite_v4',baseline_id='bad-v4',output=self.root/'bad-v4.json')
        self.backend.restore.assert_not_called()

    def test_full_suite_promotion_cannot_hide_changed_business_contract(self):
        directory=self.root/"source-full";directory.mkdir()
        self.source=baseline_file(directory,profile="full_suite_v1")
        self.original=baseline.load_baseline(self.source)
        contract=baseline.profile_contract("full_suite_v2")
        contract["verification"]["components"]["catalog_v14"]["verification"]["maps"]["distance_units"]="kilometers"
        with patch.object(promotion,"profile_contract",return_value=contract):
            with self.assertRaisesRegex(baseline.BaselineError,"public snapshot state"):
                self.promote(profile="full_suite_v2",baseline_id="full-v2",output=self.root/"full-v2.json")
        self.backend.restore.assert_not_called()

    def test_breezy_full_v4_to_v5_promotes_without_resaving_or_mutating_old_contract(self):
        (self.root/'source-full-v4').mkdir()
        self.source = baseline_file(self.root/'source-full-v4', profile='full_suite_v4')
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original['identity']
        self.backend.restore.return_value['baseline_id'] = self.original['baseline_id']
        self.payloads.return_value = self.original['snapshot_files']
        before = self.source.read_bytes()
        value = self.promote(profile='full_suite_v5', baseline_id='full-v5', output=self.root/'full-v5.json')
        self.assertEqual(self.source.read_bytes(), before)
        self.assertEqual(set(value['allowed_task_ids'])-set(self.original['allowed_task_ids']), set(range(2217,2224)))
        self.assertEqual(value['snapshot_files'], self.original['snapshot_files'])
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()

    def test_breezy_promotion_rejects_business_contract_change_before_restore(self):
        (self.root/'source-full-v4').mkdir()
        self.source = baseline_file(self.root/'source-full-v4', profile='full_suite_v4')
        self.original = baseline.load_baseline(self.source)
        changed = baseline.profile_contract('full_suite_v5')
        changed['verification']['components']['habit_weather_v8']['verification']['network']['wifi_on']='0'
        with patch.object(promotion,'profile_contract',return_value=changed):
            with self.assertRaisesRegex(baseline.BaselineError,'public snapshot state'):
                self.promote(profile='full_suite_v5',baseline_id='full-v5',output=self.root/'full-v5.json')
        self.backend.restore.assert_not_called()

    def test_v2_to_v3_reuses_payloads_and_keeps_old_allowlist_immutable(self):
        directory = self.root / "source-v2"
        directory.mkdir()
        self.source = baseline_file(directory, profile="online_v2")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        value = self.promote(profile="online_v3", baseline_id="online-v3", output=self.root / "online-v3.json")
        self.assertEqual(value["allowed_task_ids"], list(range(2054, 2070)))
        self.assertEqual(self.source.read_bytes(), before)
        for key in ("snapshot_name", "snapshot_files", "identity", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "online-v3.promotion/result.json").read_text())
        self.assertTrue(receipt["passed"])
        self.assertEqual(receipt["new_task_ids"], list(range(2062, 2070)))
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_another_dirty_baseline_is_not_silently_recovered(self):
        instance = manager.EnvironmentManager(self.original, backend=self.backend)
        value = instance.state
        value.update(baseline_id="another-baseline", baseline_sha256="different", phase="RESTORE_FAILED")
        atomic_write_json(instance.journal_path, value)
        with self.assertRaisesRegex(manager.EnvironmentError, "Another baseline owns"):
            self.promote()
        self.backend.restore.assert_not_called()
        self.assertFalse((self.root / "online-v2.promotion").exists())

    def test_catalog_v4_to_v5_preserves_snapshot_and_excludes_online_tasks(self):
        directory = self.root / "source-catalog-v4"
        directory.mkdir()
        self.source = baseline_file(directory, profile="catalog_v4")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        value = self.promote(profile="catalog_v5", baseline_id="catalog-v5",
                             output=self.root / "catalog-v5.json")
        self.assertEqual(len(value["allowed_task_ids"]), 66)
        self.assertEqual(set(value["allowed_task_ids"]) - set(self.original["allowed_task_ids"]),
                         set(range(2070, 2082)))
        self.assertTrue(set(value["allowed_task_ids"]).isdisjoint(range(2054, 2070)))
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(self.source, task_ids=[2070])
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(self.root / "catalog-v5.json", task_ids=[2054])
        self.assertEqual(self.source.read_bytes(), before)
        for key in ("snapshot_name", "snapshot_files", "identity", "verification", "app_versions"):
            self.assertEqual(value[key], self.original[key])
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "catalog-v5.promotion/result.json").read_text())
        self.assertTrue(receipt["passed"])
        self.assertEqual(receipt["new_task_ids"], list(range(2070, 2082)))
        self.assertFalse(receipt["task_acceptance_performed"])
        self.assertFalse(receipt["snapshot_saved"])

    def test_online_profile_cannot_be_promoted_to_catalog_v5(self):
        with self.assertRaises(baseline.BaselineError):
            self.promote(profile="catalog_v5", baseline_id="catalog-v5")
        self.backend.restore.assert_not_called()

    def test_browser_podcast_promotion_reuses_snapshot_without_adopting_task_fixtures(self):
        directory = self.root / "source-browser-podcast"
        directory.mkdir()
        self.source = baseline_file(directory, profile="browser_podcast_v1")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "browser-podcast-v3.json"
        value = self.promote(profile="browser_podcast_v2", baseline_id="browser-podcast-v3", output=output)
        self.assertEqual(value["allowed_task_ids"], list(range(2082, 2090)))
        self.assertEqual(self.source.read_bytes(), before)
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(self.source, task_ids=[2086])
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(output, task_ids=[2090])
        for key in ("snapshot_name", "snapshot_files", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "browser-podcast-v3.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2086, 2087, 2088, 2089])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_browser_podcast_operation_release_promotes_only_v2_without_new_snapshot(self):
        directory = self.root / "source-browser-podcast-v2"
        directory.mkdir()
        self.source = baseline_file(directory, profile="browser_podcast_v2")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "browser-podcast-v4.json"
        value = self.promote(profile="browser_podcast_v3", baseline_id="browser-podcast-v4", output=output)
        self.assertEqual(value["allowed_task_ids"], list(range(2082, 2094)))
        self.assertEqual(self.source.read_bytes(), before)
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(self.source, task_ids=[2090])
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(output, task_ids=[2094])
        for key in ("snapshot_name", "snapshot_files", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "browser-podcast-v4.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2090, 2091, 2092, 2093])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_browser_podcast_new_operation_instances_promote_v3_without_resaving_payload(self):
        directory = self.root / "source-browser-podcast-v3"
        directory.mkdir()
        self.source = baseline_file(directory, profile="browser_podcast_v3")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "browser-podcast-v5.json"
        value = self.promote(profile="browser_podcast_v4", baseline_id="browser-podcast-v5", output=output)
        self.assertEqual(value["allowed_task_ids"], list(range(2082, 2098)))
        self.assertEqual(self.source.read_bytes(), before)
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(self.source, task_ids=[2094])
        with self.assertRaises(baseline.BaselineError):
            baseline.load_baseline(output, task_ids=[2098])
        for key in ("snapshot_name", "snapshot_files", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "browser-podcast-v5.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2094, 2095, 2096, 2097])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_browser_podcast_v4_cannot_skip_source_versions(self):
        for profile in ("browser_podcast_v1", "browser_podcast_v2"):
            directory = self.root / ("skip-" + profile)
            directory.mkdir()
            self.source = baseline_file(directory, profile=profile)
            self.original = baseline.load_baseline(self.source)
            with self.subTest(profile=profile), self.assertRaises(baseline.BaselineError):
                self.promote(profile="browser_podcast_v4", baseline_id="browser-podcast-v5")
        self.backend.restore.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_new_instance_profile_cli_preserves_lock_and_explicit_profile(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "browser_podcast_v4", "--baseline-id", "browser-podcast-v5", "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "browser-podcast-v5"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "browser_podcast_v4")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)

    def test_browser_podcast_v1_cannot_skip_the_instance_release(self):
        directory = self.root / "source-browser-podcast-v1"
        directory.mkdir()
        self.source = baseline_file(directory, profile="browser_podcast_v1")
        self.original = baseline.load_baseline(self.source)
        with self.assertRaises(baseline.BaselineError):
            self.promote(profile="browser_podcast_v3", baseline_id="browser-podcast-v4")
        self.backend.restore.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_operation_profile_promotion_cli_holds_the_device_lock(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "browser_podcast_v3", "--baseline-id", "browser-podcast-v4", "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "browser-podcast-v4"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "browser_podcast_v3")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)

    def test_unrelated_source_cannot_promote_to_browser_podcast_profile(self):
        for target in ("browser_podcast_v1", "browser_podcast_v2", "browser_podcast_v3", "browser_podcast_v4"):
            with self.subTest(target=target), self.assertRaises(baseline.BaselineError):
                self.promote(profile=target, baseline_id="browser-podcast-v3")
        self.backend.restore.assert_not_called()

    def test_browser_podcast_cli_explicitly_selects_the_new_profile(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "browser_podcast_v2", "--baseline-id", "browser-podcast-v3", "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "browser-podcast-v3"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "browser_podcast_v2")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)

    def test_reading_translation_v1_to_v2_reuses_exact_payload_and_retains_old_allowlist(self):
        directory = self.root / "source-reading-translation-v1"
        directory.mkdir()
        self.source = baseline_file(directory, profile="reading_translation_offline_v1")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "reading-translation-v2.json"
        value = self.promote(profile="reading_translation_offline_v2", baseline_id="reading-translation-v2", output=output)
        self.assertEqual(value["allowed_task_ids"], [2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109])
        self.assertEqual(self.source.read_bytes(), before)
        for tid in (2106, 2107, 2108, 2109):
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(self.source, task_ids=[tid])
        baseline.load_baseline(output, task_ids=[2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109])
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "reading-translation-v2.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2106, 2107, 2108, 2109])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_reading_translation_v2_rejects_other_source_profiles_before_restore(self):
        for profile in ("online_v3", "browser_podcast_v4", "catalog_v5", "habit_weather_v1", "reading_translation_offline_v2"):
            directory = self.root / ("wrong-reading-source-" + profile)
            directory.mkdir()
            self.source = baseline_file(directory, profile=profile)
            self.original = baseline.load_baseline(self.source)
            with self.subTest(profile=profile), self.assertRaises(baseline.BaselineError):
                self.promote(profile="reading_translation_offline_v2", baseline_id="reading-translation-v2")
        self.backend.restore.assert_not_called()
        self.backend_constructor.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_reading_translation_v2_cli_passes_explicit_profile_and_device_lock(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "reading_translation_offline_v2", "--baseline-id", "reading-translation-v2",
                     "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "reading-translation-v2"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "reading_translation_offline_v2")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)
        self.assertEqual(promote.call_args.kwargs["source"], self.source)
        self.assertEqual(json.loads(stream.getvalue())["scope"], "baseline_profile_promotion_not_task_acceptance")

    def test_reading_translation_v2_to_v3_preserves_payload_and_old_scope(self):
        directory = self.root / "source-reading-translation-v2"
        directory.mkdir()
        self.source = baseline_file(directory, profile="reading_translation_offline_v2")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "reading-translation-v3.json"
        value = self.promote(profile="reading_translation_offline_v3", baseline_id="reading-translation-v3", output=output)
        expected = [2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109, 2114, 2115, 2116, 2117]
        self.assertEqual(value["allowed_task_ids"], expected)
        self.assertEqual(self.source.read_bytes(), before)
        baseline.load_baseline(output, task_ids=expected)
        for tid in (2114, 2115, 2116, 2117):
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(self.source, task_ids=[tid])
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "reading-translation-v3.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2114, 2115, 2116, 2117])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_reading_translation_v3_rejects_unrelated_skipped_and_same_profiles(self):
        for profile in ("online_v3", "browser_podcast_v4", "catalog_v5", "habit_weather_v2",
                        "reading_translation_offline_v1", "reading_translation_offline_v3"):
            directory = self.root / ("wrong-reading-v3-source-" + profile)
            directory.mkdir()
            self.source = baseline_file(directory, profile=profile)
            self.original = baseline.load_baseline(self.source)
            with self.subTest(profile=profile), self.assertRaises(baseline.BaselineError):
                self.promote(profile="reading_translation_offline_v3", baseline_id="reading-translation-v3")
        self.backend.restore.assert_not_called()
        self.backend_constructor.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_reading_translation_v3_cli_passes_profile_and_holds_device_lock(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "reading_translation_offline_v3", "--baseline-id", "reading-translation-v3",
                     "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "reading-translation-v3"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "reading_translation_offline_v3")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)
        self.assertEqual(promote.call_args.kwargs["source"], self.source)
        self.assertEqual(json.loads(stream.getvalue())["scope"], "baseline_profile_promotion_not_task_acceptance")

    def test_reading_translation_v3_to_v4_preserves_payload_and_old_scope(self):
        directory = self.root / "source-reading-translation-v3"
        directory.mkdir()
        self.source = baseline_file(directory, profile="reading_translation_offline_v3")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "reading-translation-v4.json"
        value = self.promote(profile="reading_translation_offline_v4", baseline_id="reading-translation-v4", output=output)
        expected = [2098, 2099, 2100, 2101, 2106, 2107, 2108, 2109, 2114, 2115, 2116, 2117, 2130, 2131, 2132, 2133]
        self.assertEqual(value["allowed_task_ids"], expected)
        self.assertEqual(self.source.read_bytes(), before)
        baseline.load_baseline(output, task_ids=expected)
        for tid in (2130, 2131, 2132, 2133):
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(self.source, task_ids=[tid])
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "reading-translation-v4.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2130, 2131, 2132, 2133])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_reading_translation_v4_rejects_unrelated_skipped_and_same_profiles(self):
        for profile in ("online_v3", "browser_podcast_v4", "catalog_v6", "habit_weather_v3",
                        "reading_translation_offline_v1", "reading_translation_offline_v2", "reading_translation_offline_v4"):
            directory = self.root / ("wrong-reading-v4-source-" + profile)
            directory.mkdir()
            self.source = baseline_file(directory, profile=profile)
            self.original = baseline.load_baseline(self.source)
            with self.subTest(profile=profile), self.assertRaises(baseline.BaselineError):
                self.promote(profile="reading_translation_offline_v4", baseline_id="reading-translation-v4")
        self.backend.restore.assert_not_called()
        self.backend_constructor.assert_not_called()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.output.with_suffix(".promotion").exists())

    def test_reading_translation_v4_cli_passes_profile_and_holds_device_lock(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "reading_translation_offline_v4", "--baseline-id", "reading-translation-v4",
                     "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "reading-translation-v4"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "reading_translation_offline_v4")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)
        self.assertEqual(promote.call_args.kwargs["source"], self.source)
        self.assertEqual(json.loads(stream.getvalue())["scope"], "baseline_profile_promotion_not_task_acceptance")

    def test_habit_weather_v1_to_v2_reuses_cold_payload_without_adopting_task_results(self):
        directory = self.root / "source-habit-weather-v1"
        directory.mkdir()
        self.source = baseline_file(directory, profile="habit_weather_v1")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "habit-weather-v2.json"
        value = self.promote(profile="habit_weather_v2", baseline_id="habit-weather-v2", output=output)
        self.assertEqual(value["allowed_task_ids"], [2102, 2103, 2104, 2105, 2110, 2111, 2112, 2113])
        self.assertEqual(self.source.read_bytes(), before)
        for task_id in (2110, 2111, 2112, 2113):
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(self.source, task_ids=[task_id])
        baseline.load_baseline(output, task_ids=value["allowed_task_ids"])
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "habit-weather-v2.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2110, 2111, 2112, 2113])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_habit_weather_v2_rejects_unrelated_or_same_version_before_restore(self):
        for profile in ("online_v3", "browser_podcast_v4", "catalog_v5", "reading_translation_offline_v2", "habit_weather_v2"):
            directory = self.root / ("wrong-habit-source-" + profile)
            directory.mkdir()
            self.source = baseline_file(directory, profile=profile)
            self.original = baseline.load_baseline(self.source)
            with self.subTest(profile=profile), self.assertRaises(baseline.BaselineError):
                self.promote(profile="habit_weather_v2", baseline_id="habit-weather-v2")
        self.backend.restore.assert_not_called()
        self.backend_constructor.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_habit_weather_v2_cli_preserves_explicit_profile_and_device_lock(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "habit_weather_v2", "--baseline-id", "habit-weather-v2", "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "habit-weather-v2"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "habit_weather_v2")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)
        self.assertEqual(promote.call_args.kwargs["source"], self.source)
        self.assertEqual(json.loads(stream.getvalue())["scope"], "baseline_profile_promotion_not_task_acceptance")

    def test_habit_weather_v2_to_v3_reuses_cold_payload_and_preserves_old_manifest(self):
        directory = self.root / "source-habit-weather-v2"
        directory.mkdir()
        self.source = baseline_file(directory, profile="habit_weather_v2")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "habit-weather-v3.json"
        value = self.promote(profile="habit_weather_v3", baseline_id="habit-weather-v3", output=output)
        expected = [2102, 2103, 2104, 2105, 2110, 2111, 2112, 2113, 2118, 2119, 2120, 2121]
        self.assertEqual(value["allowed_task_ids"], expected)
        self.assertEqual(self.source.read_bytes(), before)
        baseline.load_baseline(output, task_ids=expected)
        for task_id in (2118, 2119, 2120, 2121):
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(self.source, task_ids=[task_id])
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "habit-weather-v3.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], [2118, 2119, 2120, 2121])
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_habit_weather_v3_rejects_unrelated_skipped_and_same_profiles(self):
        for profile in ("online_v3", "browser_podcast_v4", "catalog_v5", "reading_translation_offline_v3",
                        "habit_weather_v1", "habit_weather_v3"):
            directory = self.root / ("wrong-habit-v3-source-" + profile)
            directory.mkdir()
            self.source = baseline_file(directory, profile=profile)
            self.original = baseline.load_baseline(self.source)
            with self.subTest(profile=profile), self.assertRaises(baseline.BaselineError):
                self.promote(profile="habit_weather_v3", baseline_id="habit-weather-v3")
        self.backend.restore.assert_not_called()
        self.backend_constructor.assert_not_called()
        self.assertFalse(self.output.exists())

    def test_habit_weather_v3_cli_passes_explicit_profile_and_holds_device_lock(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "habit_weather_v3", "--baseline-id", "habit-weather-v3", "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "habit-weather-v3"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["profile"], "habit_weather_v3")
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)
        self.assertEqual(promote.call_args.kwargs["source"], self.source)
        self.assertEqual(json.loads(stream.getvalue())["scope"], "baseline_profile_promotion_not_task_acceptance")

    def test_catalog_v5_to_v6_reuses_payload_without_claiming_instance_acceptance(self):
        directory = self.root / "source-catalog-v5"
        directory.mkdir()
        self.source = baseline_file(directory, profile="catalog_v5")
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        output = self.root / "catalog-v6.json"
        value = self.promote(profile="catalog_v6", baseline_id="catalog-v6", output=output)
        self.assertEqual(value["allowed_task_ids"], list(baseline.CATALOG_V6_TASK_IDS))
        self.assertEqual(self.source.read_bytes(), before)
        baseline.load_baseline(output, task_ids=list(range(2122, 2130)))
        for task_id in range(2122, 2130):
            with self.subTest(task_id=task_id), self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(self.source, task_ids=[task_id])
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / "catalog-v6.promotion/result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], list(range(2122, 2130)))
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_catalog_v6_rejects_skipped_same_and_unrelated_source_profiles(self):
        for profile in ("catalog_v4", "catalog_v6", "online_v3", "browser_podcast_v4", "habit_weather_v3"):
            directory = self.root / ("wrong-catalog-v6-source-" + profile)
            directory.mkdir()
            self.source = baseline_file(directory, profile=profile)
            self.original = baseline.load_baseline(self.source)
            with self.subTest(profile=profile), self.assertRaises(baseline.BaselineError):
                self.promote(profile="catalog_v6", baseline_id="catalog-v6")
        self.backend.restore.assert_not_called()
        self.backend_constructor.assert_not_called()
        self.assertFalse(self.output.exists())

    def assert_parameter_batch_profile_promotion(self, source_profile, target_profile, new_ids, total):
        directory = self.root / ("source-" + source_profile)
        directory.mkdir()
        self.source = baseline_file(directory, profile=source_profile)
        self.original = baseline.load_baseline(self.source)
        self.backend.identity.return_value = self.original["identity"]
        self.backend.restore.return_value["baseline_id"] = self.original["baseline_id"]
        self.payloads.return_value = self.original["snapshot_files"]
        before = self.source.read_bytes()
        baseline_id = target_profile.replace("_", "-")
        output = self.root / (baseline_id + ".json")
        value = self.promote(profile=target_profile, baseline_id=baseline_id, output=output)
        self.assertEqual(value["allowed_task_ids"], sorted([*self.original["allowed_task_ids"], *new_ids]))
        self.assertEqual(len(value["allowed_task_ids"]), total)
        self.assertEqual(value, baseline.load_baseline(output, task_ids=new_ids))
        self.assertEqual(self.source.read_bytes(), before)
        for tid in new_ids:
            with self.subTest(old_profile_task=tid), self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(self.source, task_ids=[tid])
        for key in ("snapshot_name", "snapshot_files", "avd_dir", "identity", "environment", "app_versions", "verification"):
            self.assertEqual(value[key], self.original[key])
        self.assertEqual(output.stat().st_mode & 0o777, 0o444)
        self.backend.restore.assert_called_once()
        self.backend.console.assert_not_called()
        receipt = json.loads((self.root / (baseline_id + ".promotion") / "result.json").read_text())
        self.assertEqual(receipt["new_task_ids"], new_ids)
        self.assertEqual(receipt["source_profile"], source_profile)
        self.assertEqual(receipt["target_profile"], target_profile)
        self.assertEqual(receipt["restore"]["verification_level"], "full")
        self.assertTrue(receipt["passed"])
        self.assertFalse(receipt["snapshot_saved"])
        self.assertFalse(receipt["task_acceptance_performed"])

    def test_catalog_v8_to_v9_preserves_snapshot_and_old_admission(self):
        self.assert_parameter_batch_profile_promotion("catalog_v8", "catalog_v9", list(range(2146, 2158)), 96)

    def test_catalog_v7_to_v8_reuses_payload_for_four_new_operations(self):
        self.assert_parameter_batch_profile_promotion('catalog_v7', 'catalog_v8', list(range(2142,2146)), 84)

    def test_catalog_v6_to_v7_reuses_payload_and_only_expands_six_instance_ids(self):
        self.assert_parameter_batch_profile_promotion("catalog_v6", "catalog_v7", list(range(2136, 2142)), 80)

    def test_habit_weather_v3_to_v4_reuses_payload_and_only_expands_two_instance_ids(self):
        self.assert_parameter_batch_profile_promotion("habit_weather_v3", "habit_weather_v4", [2134, 2135], 14)

    def test_balance_batch5_catalog_promotes_v12_to_v13_without_resaving_snapshot(self):
        self.assert_parameter_batch_profile_promotion(
            "catalog_v12", "catalog_v13", list(range(2187,2197)), 131)

    def test_balance_batch5_habit_weather_promotes_v6_to_v7_without_resaving_snapshot(self):
        self.assert_parameter_batch_profile_promotion(
            "habit_weather_v6", "habit_weather_v7", list(range(2197,2201)), 22)

    def test_balance_batch4_catalog_promotes_v11_to_v12_without_resaving_snapshot(self):
        self.assert_parameter_batch_profile_promotion('catalog_v11', 'catalog_v12', list(range(2175,2187)), 121)

    def test_balance_batch3_catalog_promotes_v10_to_v11_without_resaving_snapshot(self):
        self.assert_parameter_batch_profile_promotion(
            'catalog_v10', 'catalog_v11', [2163,2164,2165,2166,2167,2168,2169,2173,2174], 109)

    def test_balance_batch3_habit_weather_promotes_v5_to_v6_without_resaving_snapshot(self):
        self.assert_parameter_batch_profile_promotion('habit_weather_v5', 'habit_weather_v6', [2170,2171,2172], 18)

    def test_parameter_batch_profiles_reject_skipped_same_and_cross_family_promotion(self):
        pairs = (("catalog_v13", ("catalog_v11", "catalog_v13", "habit_weather_v7", "online_v3")),
                 ("habit_weather_v7", ("habit_weather_v5", "habit_weather_v7", "catalog_v13", "reading_translation_offline_v4")),
                 ("catalog_v12", ("catalog_v10", "catalog_v12", "habit_weather_v6", "online_v3")),
                 ("catalog_v11", ("catalog_v9", "catalog_v11", "habit_weather_v5", "online_v3")),
                 ("habit_weather_v6", ("habit_weather_v4", "habit_weather_v6", "catalog_v10", "reading_translation_offline_v4")),
                 ("catalog_v9", ("catalog_v7", "catalog_v9", "habit_weather_v4", "online_v3")),
                 ("catalog_v8", ("catalog_v6", "catalog_v8", "habit_weather_v4", "online_v3")),
                 ("catalog_v7", ("catalog_v5", "catalog_v7", "habit_weather_v3", "online_v3")),
                 ("habit_weather_v4", ("habit_weather_v2", "habit_weather_v4", "catalog_v6", "reading_translation_offline_v4")))
        for target, sources in pairs:
            for source in sources:
                directory = self.root / (target + "-from-" + source)
                directory.mkdir()
                self.source = baseline_file(directory, profile=source)
                self.original = baseline.load_baseline(self.source)
                with self.subTest(source=source, target=target), self.assertRaises(baseline.BaselineError):
                    self.promote(profile=target, baseline_id=target.replace("_", "-"))
        self.backend.restore.assert_not_called()
        self.backend_constructor.assert_not_called()
        self.assertFalse(self.output.exists())
        self.assertFalse(self.output.with_suffix(".promotion").exists())

    def test_parameter_batch_promotion_cli_passes_new_profiles_and_device_lock(self):
        for profile in ("catalog_v7", "catalog_v8", "catalog_v9", "habit_weather_v4", "catalog_v11", "catalog_v12", "habit_weather_v6", "catalog_v13", "habit_weather_v7"):
            arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                         "--profile", profile, "--baseline-id", profile.replace("_", "-"), "--output", str(self.output)]
            with self.subTest(profile=profile), patch.object(cli, "promote_baseline", return_value={"baseline_id": profile}) as promote, \
                    patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()) as stream:
                self.assertEqual(cli.main(arguments), 0)
            self.assertEqual(promote.call_args.kwargs["profile"], profile)
            self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)
            self.assertEqual(promote.call_args.kwargs["source"], self.source)
            self.assertEqual(json.loads(stream.getvalue())["scope"], "baseline_profile_promotion_not_task_acceptance")

    def test_promote_cli_holds_device_lock_and_requires_explicit_new_profile(self):
        arguments = ["promote", "--baseline", str(self.source), "--device", self.original["device_serial"],
                     "--profile", "online_v2", "--baseline-id", "online-v2", "--output", str(self.output)]
        with patch.object(cli, "promote_baseline", return_value={"baseline_id": "online-v2"}) as promote, \
                patch.object(batch, "device_lock", return_value=nullcontext(31)), redirect_stdout(io.StringIO()) as stream:
            self.assertEqual(cli.main(arguments), 0)
        self.assertEqual(promote.call_args.kwargs["lock_fd"], 31)
        self.assertEqual(promote.call_args.kwargs["profile"], "online_v2")
        self.assertEqual(json.loads(stream.getvalue())["scope"], "baseline_profile_promotion_not_task_acceptance")


if __name__ == "__main__":
    unittest.main()
