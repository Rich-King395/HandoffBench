"""New App admission never widens a previously frozen emulator manifest."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from resumebench.environments import baseline
from resumebench.environments.browser_podcast_verification import (
    ANTENNAPOD, CHROME, business_baseline, inactive_playback, initialized_page,
)
from resumebench.environments.snapshot import _Controller
from tests.cli.environment_fixtures import baseline_file


class BrowserPodcastBaselineTests(unittest.TestCase):
    def test_previous_contracts_remain_byte_semantically_frozen(self):
        # Digests captured before adding this profile: package versions,
        # account rules, clock policy and the exact task order all matter.
        expected = {
            "pilot_v1": "1023f7cea17cbc3a0da690125dfe192347210b7fddabffd4ea05369cf450f51c",
            "catalog_v1": "2db5f0ffbaadb709af13edda37c06bf57c9bc4acfc7b42faf6b7f9470809183e",
            "catalog_v2": "cc20c401cedc69bc04081c0d925f1dff17a7c6ee7f1601c3df3f415897b9b3c8",
            "catalog_v3": "129a297b0e95f60adeb517b1185f7451a68c810f8df490dd24509d86c92dfe07",
            "catalog_v4": "5af6a3363f98af072b5468d1e5065b5fe0b7f2ab97bc7d7f2758b845f9861c34",
            "catalog_v5": "491a49d0b7bd3a9c3a7370032a34d6b5aefced49789ac6dbd5b90f53f531e2f2",
            "online_v1": "2e819fc5ab91d5a9d87f7c40dd366578a0c78ade35a9fd3078c512d19e0eb63b",
            "online_v2": "a7c19da3e55c4edf3286b414667125af435603bd03cdc118311c1942db7618c5",
            "online_v3": "33160a2cead9c7867eac2938c78e71f27115f0bfe5616dfb2a20dbb3d55e16f7",
            "browser_podcast_v1": "b166acfe9eea8ecb4077214239ea514a3b4b8f8d1f015724973c6db2576b4e59",
            "browser_podcast_v2": "a0f9a19059183bbdc6a1b92f95e41473f8422b6947ff5b7517b0ac998cab7290",
            "browser_podcast_v3": "ef3149a0b48859116fa0bc8a54e6672ff0056911a0fcba0893129eb8bcc4965a",
        }
        for profile, digest in expected.items():
            with self.subTest(profile=profile):
                self.assertEqual(baseline.digest(baseline.profile_contract(profile)), digest)

    def test_new_manifest_admits_only_four_new_seeds(self):
        with tempfile.TemporaryDirectory() as folder:
            path = baseline_file(Path(folder), profile="browser_podcast_v1")
            value = json.loads(path.read_text())
            self.assertEqual(baseline.validate_baseline(value, task_ids=[2082, 2083, 2084, 2085]), value)
            self.assertEqual(value["app_versions"], {CHROME: "91.0.4472.114", ANTENNAPOD: "3.12.2"})
            self.assertEqual(value["verification"]["time_policy"]["kind"], "host_before_trial")
            for ids in ([2081], [2054], [2082, 2086]):
                with self.subTest(ids=ids), self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(value, task_ids=ids)
            for profile in ("online_v3", "catalog_v5"):
                old = json.loads(baseline_file(Path(folder), profile=profile).read_text())
                with self.assertRaises(baseline.BaselineError):
                    baseline.validate_baseline(old, task_ids=[2082])

    def test_resigning_scope_version_or_business_relaxation_does_not_admit_it(self):
        with tempfile.TemporaryDirectory() as folder:
            source = json.loads(baseline_file(Path(folder), profile="browser_podcast_v1").read_text())
        changes = (
            lambda v: v["allowed_task_ids"].append(2086),
            lambda v: v["app_versions"].update({CHROME: "latest"}),
            lambda v: v["verification"]["antennapod"].update(queue="any"),
            lambda v: v["verification"]["proxy"].update(http_proxy=":0"),
            lambda v: v["verification"].update(accounts="any"),
        )
        for change in changes:
            value = deepcopy(source)
            change(value)
            value["manifest_sha256"] = baseline.manifest_digest(value)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value)

    def test_parameter_release_has_exact_scope_without_relaxing_public_state(self):
        previous = baseline.profile_contract("browser_podcast_v1")
        current = baseline.profile_contract("browser_podcast_v2")
        self.assertEqual(current["allowed_task_ids"], list(range(2082, 2090)))
        self.assertEqual(previous["allowed_task_ids"], [2082, 2083, 2084, 2085])
        for key in ("environment", "app_versions", "verification"):
            self.assertEqual(previous[key], current[key])
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="browser_podcast_v2"),
                                           task_ids=[2086, 2087, 2088, 2089])
        for ids in ([2090], [2081], [2057]):
            with self.subTest(ids=ids), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value, task_ids=ids)
        for change in (lambda v: v["allowed_task_ids"].append(2090),
                       lambda v: v["verification"]["antennapod"].update(queue="any"),
                       lambda v: v.update(profile="browser_podcast_v1")):
            altered = deepcopy(value)
            change(altered)
            altered["manifest_sha256"] = baseline.manifest_digest(altered)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(altered)

    def test_operation_release_admits_only_four_seeds_on_the_same_public_baseline(self):
        previous = baseline.profile_contract("browser_podcast_v2")
        current = baseline.profile_contract("browser_podcast_v3")
        self.assertEqual(current["allowed_task_ids"], list(range(2082, 2094)))
        self.assertEqual(previous["allowed_task_ids"], list(range(2082, 2090)))
        for key in ("environment", "app_versions", "verification"):
            self.assertEqual(current[key], previous[key])
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="browser_podcast_v3"),
                                           task_ids=[2090, 2091, 2092, 2093])
        for ids in ([2094], [2081], [2057]):
            with self.subTest(ids=ids), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value, task_ids=ids)
        for change in (lambda v: v["allowed_task_ids"].append(2094),
                       lambda v: v["verification"]["antennapod"].update(queue="any"),
                       lambda v: v.update(profile="browser_podcast_v2")):
            altered = deepcopy(value)
            change(altered)
            altered["manifest_sha256"] = baseline.manifest_digest(altered)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(altered)

    def test_four_new_operation_instances_have_a_separate_exact_profile(self):
        previous = baseline.profile_contract("browser_podcast_v3")
        current = baseline.profile_contract("browser_podcast_v4")
        self.assertEqual(current["allowed_task_ids"], list(range(2082, 2098)))
        self.assertEqual(previous["allowed_task_ids"], list(range(2082, 2094)))
        for key in ("environment", "app_versions", "verification"):
            self.assertEqual(current[key], previous[key])
        with tempfile.TemporaryDirectory() as folder:
            value = baseline.load_baseline(baseline_file(Path(folder), profile="browser_podcast_v4"),
                                           task_ids=[2094, 2095, 2096, 2097])
        for ids in ([2098], [2081], [2057]):
            with self.subTest(ids=ids), self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(value, task_ids=ids)
        for change in (lambda v: v["allowed_task_ids"].append(2098),
                       lambda v: v["verification"]["antennapod"].update(queue="any"),
                       lambda v: v.update(profile="browser_podcast_v3")):
            altered = deepcopy(value)
            change(altered)
            altered["manifest_sha256"] = baseline.manifest_digest(altered)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(altered)

    def test_restore_readiness_does_not_require_an_unrelated_clock_app(self):
        controller = _Controller(serial="emulator-5558", adb_path="adb", appium_url="http://localhost:4727",
                                 avd_dir="/tmp/browser.avd", emulator_binary="/tmp/emulator",
                                 profile="browser_podcast_v1")
        controller.adb = Mock()
        controller.shell = Mock(side_effect=["1", "package:/fake/base.apk"])
        controller.wait_ready()
        self.assertEqual(controller.shell.call_args_list[1].args, ("pm", "path", CHROME))
        controller.shell = Mock(side_effect=["", "", "", "1790000000"])
        with patch("resumebench.environments.online_verification.time.time", return_value=1790000000):
            controller.normalize_catalog_environment()
        writes = [call.args for call in controller.shell.call_args_list]
        self.assertEqual(len(writes), 4)
        self.assertFalse(any("proxy" in str(args) for args in writes))
        self.assertIn(("su", "0", "date", "-u", "@1790000000"), writes)

    def _inventory(self):
        from resumebench.schemas.antennapod import SCHEMA, SCHEMA_VERSION
        roots = [
            {"id": str(i), "guid": f"00000000-0000-4000-a000-{i:012d}", "name": label,
             "type": "folder", "parent": None, "root": root, "position": 0}
            for i, (root, label) in enumerate((("bookmark_bar", "Bookmarks bar"),
                ("other", "Other bookmarks"), ("synced", "Mobile bookmarks")), 1)]
        return {"chrome_rows": roots, "antennapod": {
            "status": "ok", "source": "android_antennapod", "package": ANTENNAPOD,
            "task_id": 2084, "schema_version": SCHEMA_VERSION,
            "scope": "antennapod_subscriptions_favorites_queue",
            "consistency": "single_sqlite_read_transaction", "tables": {key: [] for key in SCHEMA}}}

    def test_real_remote_preview_is_allowed_but_stale_owned_preview_is_rejected(self):
        from resumebench.schemas.antennapod import SCHEMA
        inventory = self._inventory()
        feed = {field: None for field in SCHEMA["Feeds"]}
        feed.update(id=7, title="Planet Money", download_url="https://feeds.npr.org/510289/podcast.xml", state=1)
        inventory["antennapod"]["tables"]["Feeds"] = [feed]
        self.assertTrue(business_baseline(inventory)["passed"])
        feed["state"] = 0
        self.assertFalse(business_baseline(inventory)["passed"])
        feed["state"] = 1
        feed["download_url"] = "http://127.0.0.1:8765/antennapod/2084/feed.xml"
        self.assertFalse(business_baseline(inventory)["passed"])
        feed["download_url"] = "https://feeds.npr.org/510289/podcast.xml"
        feed["title"] = "ResumeBench Daily Audio"
        self.assertFalse(business_baseline(inventory)["passed"])

    def test_protected_non_fixture_bookmarks_are_not_required_to_be_deleted(self):
        inventory = self._inventory()
        row = {"id": "8", "guid": "00000000-0000-4000-a000-000000000008", "name": "My page",
               "type": "url", "parent": "3", "root": "synced", "position": 0, "url": "https://example.org/"}
        inventory["chrome_rows"].append(row)
        self.assertTrue(business_baseline(inventory)["passed"])
        row["url"] = "http://127.0.0.1:8765/travel.html"
        self.assertFalse(business_baseline(inventory)["passed"])
        row["url"] = "https://example.org/"
        row["name"] = "ResumeBench Travel Checklist"
        self.assertFalse(business_baseline(inventory)["passed"])

    def test_media_absence_must_be_proven_and_playback_is_rejected(self):
        empty = "BEGIN_ANTENNAPOD_BASELINE\nAVAILABLE\nEND_ANTENNAPOD_BASELINE\n"
        self.assertTrue(inactive_playback(empty))
        playing = ("BEGIN_ANTENNAPOD_BASELINE\nAVAILABLE\nSESSION\nactive=true\n"
                   "state=PlaybackState {state=3, position=42}\nEND_SESSION\nEND_ANTENNAPOD_BASELINE\n")
        self.assertFalse(inactive_playback(playing))
        self.assertTrue(inactive_playback(playing.replace("state=3", "state=2")))
        for malformed in ("", empty.replace("AVAILABLE\n", ""), playing.replace("END_SESSION\n", "")):
            with self.assertRaises(ValueError):
                inactive_playback(malformed)

    def test_app_name_alone_hidden_controls_and_foreign_activity_are_not_initialization(self):
        xml = ('<hierarchy><node package="com.android.chrome" resource-id="com.android.chrome:id/menu_button" '
               'displayed="true" bounds="[0,63][100,163]" />'
               '<node package="com.android.chrome" resource-id="com.android.chrome:id/tab_switcher_button" '
               'displayed="true" bounds="[100,63][200,163]" /></hierarchy>')
        state = {"activity": [CHROME + "/Main"], "xml": xml}
        self.assertTrue(initialized_page(state, CHROME))
        self.assertFalse(initialized_page({**state, "xml": xml.replace('displayed="true"', 'displayed="false"')}, CHROME))
        self.assertFalse(initialized_page({**state, "activity": ["other/Main"]}, CHROME))
        self.assertFalse(initialized_page({**state, "xml": "<hierarchy><node text='Chrome'/></hierarchy>"}, CHROME))


if __name__ == "__main__":
    unittest.main()
