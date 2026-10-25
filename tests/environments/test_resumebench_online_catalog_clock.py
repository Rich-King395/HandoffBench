from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.environments import baseline, full_suite_verification as full
from resumebench.environments.snapshot import _Controller
from resumebench.environments import catalog_verification as catalog
from tests.cli.environment_fixtures import baseline_file
from tests.environments import test_resumebench_full_suite_baseline as full_tests
from tests.environments import test_resumebench_catalog_verification as catalog_tests


class OnlineCatalogClockTests(unittest.TestCase):
    def test_version_changes_only_explicit_runtime_clock_and_keeps_old_contract(self):
        old = baseline.profile_contract('full_suite_v5'); frozen = deepcopy(old)
        new = baseline.profile_contract('full_suite_v6')
        policy = new['verification'].pop('online_catalog_clock')
        new['profile'] = 'full_suite_v5'
        self.assertEqual(old, new)
        self.assertIn(2007, policy['task_ids']); self.assertIn(2033, policy['task_ids'])
        self.assertNotIn(2003, policy['task_ids']); self.assertNotIn(2010, policy['task_ids'])
        self.assertEqual(baseline.profile_contract('full_suite_v5'), frozen)
        with tempfile.TemporaryDirectory() as directory:
            baseline.load_baseline(baseline_file(Path(directory), profile='full_suite_v6'), task_ids=[2007,2033,2003])

    def test_only_selected_online_tasks_use_host_time_full_business_check_stays_fixed(self):
        controller = _Controller(serial='emulator-5998', adb_path='adb', appium_url='http://localhost:4723',
            avd_dir='/tmp/test.avd', emulator_binary='/tmp/emulator', profile='full_suite_v6')
        for tid in (2007, 2033, 2201, 2202):
            controller.set_task_context(tid)
            self.assertEqual(full.component_view(controller).profile_contract['verification']['time_policy']['kind'], 'host_before_trial')
            self.assertEqual(full.component_view(controller, 'catalog_v15').profile_contract['verification']['time_policy']['kind'], 'fixed_before_trial')
        for tid in (None, 2001, 2003, 2010):
            controller.set_task_context(tid)
            self.assertEqual(full.component_view(controller).profile_contract['verification']['time_policy']['kind'], 'fixed_before_trial')
        controller.set_task_context(2033)
        full_tests.FullSuiteBaselineTests().network_shell(controller)
        report = full.normalize_component(controller)
        self.assertEqual(report['clock']['kind'], 'host_before_trial')
        controller.console.assert_called_once_with('geo', 'fix', '-122.4194', '37.7749')
        self.assertEqual(controller.profile_contract, baseline.profile_contract('full_suite_v6'))

    def test_current_clock_verification_retains_location_checks_and_rejects_stale_time(self):
        controller, epoch = catalog_tests.CatalogVerificationTests().environment_controller()
        controller.profile_contract = {'verification': {'time_policy': {'kind':'host_before_trial',
            'auto_time':0,'auto_time_zone':0,'tolerance_seconds':120}}}
        with patch('resumebench.environments.catalog_verification.time.time', return_value=epoch):
            self.assertEqual(catalog.verify_environment(controller)['observed_epoch'], epoch)
        with patch('resumebench.environments.catalog_verification.time.time', return_value=epoch+121):
            with self.assertRaises(catalog.CatalogVerificationError):
                catalog.verify_environment(controller)
