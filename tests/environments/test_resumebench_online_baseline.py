from copy import deepcopy
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from resumebench.environments.baseline import profile_contract, validate_baseline, BaselineError
from tests.cli.environment_fixtures import baseline_file
from resumebench.environments.online_verification import normalize_online_clock, amazon_guest_page
from resumebench.environments.snapshot import _Controller
from unittest.mock import Mock


class OnlineBaselineTests(unittest.TestCase):
    def test_amazon_guest_requires_visible_labels_and_selected_own_account_tab(self):
        from tests.paths import PROJECT_ROOT
        path = PROJECT_ROOT / "tests/fixtures/amazon_seeds/guest-account.json"
        state = json.loads(path.read_text())
        state["xml"] = path.with_suffix(".xml").read_text()
        self.assertTrue(amazon_guest_page(state))
        for changed in (
            {**state, "activity": ["other/.Main"]},
            {**state, "xml": state["xml"].replace('displayed="true"', 'displayed="false"')},
            {**state, "xml": state["xml"].replace('text="Create account"', 'text="Account"')},
            {**state, "xml": state["xml"].replace('selected="true"', 'selected="false"')},
            {**state, "xml": state["xml"].replace('package="com.amazon.mShop.android.shopping"', 'package="other"')},
            {**state, "xml": "<broken>"},
        ):
            self.assertFalse(amazon_guest_page(changed))

    def test_online_readiness_has_no_undeclared_clock_app_dependency(self):
        for profile, package in (("online_v1", "com.amazon.mShop.android.shopping"),
                                 ("online_v2", "com.amazon.mShop.android.shopping"),
                                 ("online_v3", "com.amazon.mShop.android.shopping"),
                                 ("catalog_v4", "com.google.android.deskclock")):
            controller = _Controller(serial="emulator-5558", adb_path="adb",
                appium_url="http://localhost:4725", avd_dir="/tmp/test.avd",
                emulator_binary="/tmp/emulator", profile=profile)
            controller.adb = Mock()
            controller.shell = Mock(side_effect=["1", "package:/fake/base.apk"])
            controller.wait_ready()
            self.assertEqual(controller.shell.call_args_list[1].args, ("pm", "path", package))

    def test_new_profile_does_not_expand_any_previous_manifest(self):
        online = profile_contract("online_v1")
        self.assertEqual(online["allowed_task_ids"], [2054, 2055, 2056, 2057])
        self.assertEqual(len(online["app_versions"]), 2)
        for profile, count in (("catalog_v1", 28), ("catalog_v2", 34),
                               ("catalog_v3", 46), ("catalog_v4", 54)):
            prior = profile_contract(profile)
            self.assertEqual(len(prior["allowed_task_ids"]), count)
            self.assertTrue(set(prior["allowed_task_ids"]).isdisjoint(online["allowed_task_ids"]))
            self.assertEqual(prior["verification"]["time_policy"]["kind"], "fixed_before_trial")
        online["app_versions"].clear()
        self.assertEqual(len(profile_contract("online_v1")["app_versions"]), 2)

    def test_online_v2_preserves_seed_scope_and_only_extends_task_admission(self):
        old = profile_contract("online_v1")
        new = profile_contract("online_v2")
        self.assertEqual(old["allowed_task_ids"], [2054, 2055, 2056, 2057])
        self.assertEqual(new["allowed_task_ids"], list(range(2054, 2062)))
        for key in ("environment", "app_versions", "verification"):
            self.assertEqual(old[key], new[key])
        with tempfile.TemporaryDirectory() as directory:
            source = json.loads(baseline_file(Path(directory), profile="online_v1").read_text())
            with self.assertRaisesRegex(BaselineError, "outside.*baseline"):
                validate_baseline(source, task_ids=[2058])
            value = json.loads(baseline_file(Path(directory), profile="online_v2").read_text())
            self.assertEqual(validate_baseline(value, task_ids=list(range(2054, 2062))), value)

    def test_clock_uses_current_host_epoch_and_only_writes_device(self):
        calls = []
        class Controller:
            profile = "online_v1"
            profile_contract = profile_contract("online_v1")
            def shell(self, *args, **kwargs):
                calls.append(args)
                return "1790000000" if args == ("date", "+%s") else ""
        with patch("resumebench.environments.online_verification.time.time", return_value=1790000000):
            report = normalize_online_clock(Controller())
        self.assertEqual(report["kind"], "host_before_trial")
        self.assertIn(("su", "0", "date", "-u", "@1790000000"), calls)
        self.assertEqual(len(calls), 4)

    def test_parameter_profile_preserves_v2_and_requires_new_admission(self):
        old, new = profile_contract("online_v2"), profile_contract("online_v3")
        self.assertEqual(old["allowed_task_ids"], list(range(2054, 2062)))
        self.assertEqual(new["allowed_task_ids"], list(range(2054, 2070)))
        for key in ("environment", "app_versions", "verification"):
            self.assertEqual(old[key], new[key])
        with tempfile.TemporaryDirectory() as directory:
            path = baseline_file(Path(directory), profile="online_v2")
            with self.assertRaisesRegex(BaselineError, "outside.*baseline"):
                validate_baseline(json.loads(path.read_text()), task_ids=[2062, 2069])
            path = baseline_file(Path(directory), profile="online_v3")
            self.assertEqual(validate_baseline(json.loads(path.read_text()), task_ids=[2062, 2069])["profile"], "online_v3")

    def test_clock_mismatch_is_not_accepted(self):
        class Controller:
            profile = "online_v1"
            profile_contract = profile_contract("online_v1")
            def shell(self, *args, **kwargs):
                return "1700000000" if args == ("date", "+%s") else ""
        with self.assertRaisesRegex(ValueError, "normalization failed"):
            normalize_online_clock(Controller())


if __name__ == "__main__":
    unittest.main()
