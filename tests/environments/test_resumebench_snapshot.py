"""Offline emulator console, immutable baseline and fresh-session tests."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import shlex
import subprocess
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from resumebench.environments import baseline, snapshot
from tests.paths import PROJECT_ROOT


def completed(stdout=b"OK\n", stderr=b"", code=0):
    return SimpleNamespace(stdout=stdout, stderr=stderr, returncode=code)


def recorded(folder, name="baseline"):
    root = PROJECT_ROOT / "tests/fixtures" / folder
    state = json.loads((root / f"{name}.json").read_text())
    state["xml"] = (root / f"{name}.xml").read_text()
    return state


class FakeDevice:
    def __init__(self, *args, **kwargs):
        self.package = None
        self.closed = False
        self._driver = SimpleNamespace(session_id="fresh-verification-session")
        self.markor_captures = 0
        self.preflight_packages = []

    def preflight(self, task, **kwargs):
        self.preflight_packages.append(task["app"])
        return {**task["environment"], "app": task["app"]}

    def execute_control(self, action, **kwargs):
        if action["op"] == "activate_app":
            self.package = action["package"]

    def capture(self, directory, **kwargs):
        if self.package == baseline.PACKAGES[2013]:
            self.markor_captures += 1
            if self.markor_captures == 1:
                # Real app transition: activity switched but XML is still Clock.
                value = recorded("clock_2001")
                value["activity"] = ["net.gsantner.markor/net.gsantner.markor.activity.MainActivity"]
                return value
            return {"activity": ["net.gsantner.markor/net.gsantner.markor.activity.MainActivity"], "xml":
                '<hierarchy><node package="net.gsantner.markor" resource-id="net.gsantner.markor:id/fab_add_new_item"/>'
                '<node package="net.gsantner.markor" resource-id="net.gsantner.markor:id/ui__filesystem_dialog__list"/></hierarchy>'}
        return recorded("clock_2001" if self.package == baseline.PACKAGES[2001] else "contacts_2002")

    def close(self):
        self.closed = True


class RuntimeDevice:
    """Only connection/readiness methods exist: app inspection is forbidden."""
    def __init__(self):
        self._driver = None
        self.calls = []
        self.close_error = None
        self.connect_error = None
        self.read_error = None
        self.session_id = "new-runtime-session"
        self.size = {"width": 1080, "height": 2400}

    def _connect(self, deadline):
        self.calls.append("connect")
        self._driver = SimpleNamespace(session_id=self.session_id, get_window_size=lambda: self.size)
        if self.connect_error:
            raise self.connect_error

    def _rpc(self, name, operation, deadline):
        self.calls.append(name)
        if self.read_error:
            raise self.read_error
        return operation()

    def close(self):
        self.calls.append("close")
        if self.close_error:
            raise self.close_error


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.avd = self.root / "ResumeBench_Pilot.avd"; self.avd.mkdir()
        (self.avd / "config.ini").write_text("AvdId=ResumeBench_Pilot\nimage.sysdir.1=system-images/android-31/default/x86_64/\n")
        self.snapdir = self.avd / "snapshots/pilot_v1"; self.snapdir.mkdir(parents=True)
        (self.snapdir / "ram.img").write_bytes(b"frozen-ram")
        (self.snapdir / "snapshot.pb").write_bytes(b"mutable-load-counter")
        self.identity = {"avd_name": "ResumeBench_Pilot", "avd_config_sha256": snapshot.hash_file(self.avd / "config.ini"),
            "image_sysdir": "system-images/android-31/default/x86_64/", "android_fingerprint": "android/api31/test",
            "emulator_version": "Android emulator version 36.2.12.0 (build_id 14214601)"}
        self.manifest = {"schema_version": 1, "backend": "android_emulator_snapshot", "baseline_id": "pilot-v1",
            "device_serial": "emulator-5556", "avd_name": "ResumeBench_Pilot", "snapshot_name": "pilot_v1",
            "allowed_task_ids": [2001, 2002, 2013], "avd_dir": str(self.avd), "emulator_binary": str(self.root / "emulator"),
            "created_at": datetime.now(timezone.utc).isoformat(), "dedicated_for_resumebench": True,
            "identity": self.identity, "environment": dict(baseline.ENVIRONMENT), "app_versions": dict(baseline.APP_VERSIONS),
            "verification": dict(baseline.VERIFICATION), "snapshot_files": snapshot.snapshot_payloads(self.avd, "pilot_v1"),
            "integrity_scope": baseline.INTEGRITY_SCOPE, "creation_evidence": str(self.root / "creation")}
        self.manifest["manifest_sha256"] = baseline.manifest_digest(self.manifest)

    def backend(self, **kwargs):
        return snapshot.SnapshotBackend(self.manifest, adb_path="adb-test", appium_url="http://localhost:4723", **kwargs)

    def catalog_backend(self, *, profile="catalog_v1", **kwargs):
        value = {**deepcopy(self.manifest), **baseline.profile_contract(profile)}
        value["manifest_sha256"] = baseline.manifest_digest(value)
        return snapshot.SnapshotBackend(value, adb_path="adb-test", appium_url="http://localhost:4723", **kwargs)

    def test_wait_ready_recovers_only_target_transport_after_a_short_wait(self):
        stalled = True
        calls = []

        def transport(argv, **kwargs):
            nonlocal stalled
            calls.append((argv, kwargs["timeout"]))
            self.assertEqual(argv[:3], ["adb-test", "-s", "emulator-5556"])
            if argv[3:] == ["wait-for-device"] and stalled:
                raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
            if argv[3:] == ["reconnect"]:
                stalled = False
            if argv[3:] == ["shell", "getprop sys.boot_completed"]:
                return completed(b"1\n")
            if argv[3:] == ["shell", "pm path com.google.android.deskclock"]:
                return completed(b"package:/fake/base.apk\n")
            return completed()

        backend = self.backend(transport=transport)
        with patch.object(snapshot.time, "sleep"):
            backend.wait_ready()
        self.assertEqual([argv[3:] for argv, _ in calls], [
            ["wait-for-device"], ["reconnect"], ["wait-for-device"],
            ["shell", "getprop sys.boot_completed"], ["shell", "pm path com.google.android.deskclock"]])
        self.assertLessEqual(calls[0][1], 5)
        self.assertEqual(sum(item["argv"][3:] == ["reconnect"] for item in backend.operations), 1)

    def test_wait_ready_reconnects_offline_shell_but_not_a_guest_boot_delay(self):
        backend = self.backend()
        with patch.object(backend, "adb") as adb, patch.object(backend, "shell", side_effect=[
                snapshot.SnapshotError("ADB/host command failed: device offline"), "1", "package:/base.apk"]), \
                patch.object(snapshot.time, "sleep"):
            backend.wait_ready()
        self.assertEqual([call.args for call in adb.call_args_list],
                         [("wait-for-device",), ("reconnect",), ("wait-for-device",)])
        with patch.object(backend, "adb") as adb, patch.object(backend, "shell", side_effect=[
                "0", "package:/base.apk", "1", "package:/base.apk"]), patch.object(snapshot.time, "sleep"):
            backend.wait_ready()
        self.assertEqual([call.args for call in adb.call_args_list], [("wait-for-device",), ("wait-for-device",)])

    def test_wait_ready_bounds_reconnect_attempts_and_every_command_by_one_deadline(self):
        elapsed = [0.0]
        calls = []

        def transport(argv, **kwargs):
            calls.append(argv)
            self.assertGreater(kwargs["timeout"], 0)
            self.assertLessEqual(kwargs["timeout"], 10 - elapsed[0])
            elapsed[0] += .5
            if argv[3:] == ["reconnect"]:
                raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
            return completed(stderr=b"error: device offline", code=1)

        backend = self.backend(transport=transport, timeout=10)
        with patch.object(snapshot.time, "monotonic", side_effect=lambda: elapsed[0]), \
                patch.object(snapshot.time, "sleep", side_effect=lambda seconds: elapsed.__setitem__(0, elapsed[0] + seconds)):
            with self.assertRaisesRegex(snapshot.SnapshotError, "deadline"):
                backend.wait_ready()
        self.assertEqual(sum(argv[3:] == ["reconnect"] for argv in calls), 2)
        self.assertTrue(all(argv[:3] == ["adb-test", "-s", "emulator-5556"] for argv in calls))
        self.assertLessEqual(elapsed[0], 10)

    def test_catalog_normalization_only_changes_declared_clock_and_location_inputs(self):
        backend = self.catalog_backend()
        with patch.object(backend, "shell") as shell, patch.object(backend, "console") as console:
            result = backend.normalize_catalog_environment()
        self.assertEqual(result["scope"], "public_baseline_before_trial")
        epoch = int(datetime.fromisoformat("2026-09-20T04:00:00+00:00").timestamp())
        self.assertEqual([call.args for call in shell.call_args_list], [
            ("settings", "put", "global", "auto_time", "0"),
            ("settings", "put", "global", "auto_time_zone", "0"),
            ("su", "0", "date", "-u", "@" + str(epoch)),
        ])
        console.assert_called_once_with("geo", "fix", "-122.4194", "37.7749")
        self.assertIsInstance(backend.environment_normalized_monotonic, float)
        pilot = self.backend()
        with patch.object(pilot, "shell") as shell, patch.object(pilot, "console") as console:
            self.assertEqual(pilot.normalize_catalog_environment()["status"], "not_applicable")
            shell.assert_not_called(); console.assert_not_called()

    def test_catalog_v2_preserves_fixed_clock_and_location_normalization(self):
        backend = self.catalog_backend(profile="catalog_v2")
        with patch.object(backend, "shell") as shell, patch.object(backend, "console") as console:
            result = backend.normalize_catalog_environment()
        self.assertEqual(result["status"], "applied")
        self.assertEqual(result["profile"], "catalog_v2")
        epoch = int(datetime.fromisoformat("2026-09-20T04:00:00+00:00").timestamp())
        self.assertEqual([call.args for call in shell.call_args_list], [
            ("settings", "put", "global", "auto_time", "0"),
            ("settings", "put", "global", "auto_time_zone", "0"),
            ("su", "0", "date", "-u", "@" + str(epoch)),
        ])
        console.assert_called_once_with("geo", "fix", "-122.4194", "37.7749")

    def test_catalog_restore_normalizes_only_after_load_and_identity_before_fresh_verification(self):
        backend = self.catalog_backend()
        order = []
        with patch.object(backend, "identity", side_effect=lambda: order.append("identity") or self.identity), \
             patch.object(backend, "close_sessions", return_value=[]), \
             patch.object(backend, "console", side_effect=lambda *a: order.append("load") or "OK"), \
             patch.object(backend, "wait_ready", side_effect=lambda: order.append("ready")), \
             patch.object(backend, "normalize_catalog_environment", side_effect=lambda: order.append("normalize") or {"status": "applied"}), \
             patch.object(backend, "verify_public_baseline", side_effect=lambda p: order.append("verify") or {"passed": True}), \
             patch.object(backend, "sessions", return_value=[]):
            report = backend.restore(self.root / "catalog-restore")
        self.assertTrue(report["passed"])
        self.assertEqual(order, ["identity", "load", "ready", "identity", "normalize", "verify"])

    def test_light_restores_actual_snapshot_and_probes_one_session_without_app_inventory(self):
        fake = RuntimeDevice()
        factory = Mock(return_value=fake)
        backend = self.catalog_backend(device_factory=factory)
        order = []
        with patch.object(backend, "identity", side_effect=lambda: order.append("identity") or self.identity), \
             patch.object(backend, "close_sessions", side_effect=lambda: order.append("close_old") or ["old-session"]), \
             patch.object(backend, "console", side_effect=lambda *args: order.append(args) or "OK") as console, \
             patch.object(backend, "wait_ready", side_effect=lambda: order.append("ready")), \
             patch.object(backend, "normalize_catalog_environment", side_effect=lambda: order.append("normalize") or {"status": "applied"}), \
             patch.object(backend, "verify_public_baseline") as full, \
             patch.object(backend, "sessions", return_value=[]):
            report = backend.restore(self.root / "light", verification_level="light")
        self.assertTrue(report["passed"])
        self.assertEqual(report["verification_level"], "light")
        self.assertEqual(report["verification"]["scope"], "emulator_runtime_ready")
        self.assertFalse(report["verification"]["business_state_verified"])
        self.assertEqual(report["verification"]["fresh_session_id"], "new-runtime-session")
        self.assertEqual(report["verification"]["session_cleanup"], {"status": "ok"})
        self.assertTrue(report["snapshot_identity_and_payloads_verified"])
        self.assertTrue(report["restored_identity_verified"])
        self.assertTrue(report["adb_ready"])
        console.assert_called_once_with("avd", "snapshot", "load", "pilot_v1")
        self.assertEqual(order, ["identity", "close_old", ("avd", "snapshot", "load", "pilot_v1"), "ready", "identity", "normalize"])
        self.assertEqual(fake.calls, ["connect", "get_window_size", "close"])
        full.assert_not_called()
        self.assertEqual(factory.call_count, 1)

    def test_runtime_readiness_never_passes_failed_or_missing_session_or_bad_display(self):
        for key, value in (("connect_error", RuntimeError("late session response")),
                           ("read_error", RuntimeError("instrumentation down")),
                           ("close_error", RuntimeError("delete failed")),
                           ("session_id", None), ("session_id", " "),
                           ("size", {"width": 1080, "height": 1920}),
                           ("size", {"width": True, "height": 2400}), ("size", None)):
            with self.subTest(key=key, value=value), tempfile.TemporaryDirectory(dir=self.root) as directory:
                fake = RuntimeDevice(); setattr(fake, key, value)
                backend = self.catalog_backend(device_factory=lambda *a, **kw: fake)
                path = Path(directory) / "verification"
                with self.assertRaises(snapshot.SnapshotError):
                    backend.verify_runtime_ready(path)
                evidence = json.loads((path / "result.json").read_text())
                self.assertFalse(evidence["passed"])
                self.assertEqual(evidence["scope"], "emulator_runtime_ready")
                self.assertEqual(fake.calls[-1], "close")
                self.assertLessEqual(fake.calls.count("get_window_size"), 1)

    def test_light_rejects_altered_snapshot_before_sessions_or_load(self):
        (self.snapdir / "ram.img").write_bytes(b"changed-frozen-ram")
        backend = self.catalog_backend()
        with patch.object(backend, "identity", return_value=self.identity), \
             patch.object(backend, "close_sessions") as close, patch.object(backend, "console") as console, \
             patch.object(backend, "verify_runtime_ready") as ready:
            report = backend.restore(self.root / "changed", verification_level="light")
        self.assertFalse(report["passed"])
        self.assertEqual(report["verification_level"], "light")
        close.assert_not_called(); console.assert_not_called(); ready.assert_not_called()

    def test_light_failure_at_each_restore_boundary_stays_failed_without_business_checks(self):
        for failure in ("identity_before", "load", "adb", "identity_after", "normalize", "session", "leftover"):
            with self.subTest(failure=failure):
                backend = self.catalog_backend()
                identities = [{}, self.identity] if failure == "identity_before" else [self.identity, {} if failure == "identity_after" else self.identity]
                with patch.object(backend, "identity", side_effect=identities), \
                     patch.object(backend, "close_sessions", return_value=[]), \
                     patch.object(backend, "console", side_effect=snapshot.SnapshotError("load failed") if failure == "load" else None, return_value="OK"), \
                     patch.object(backend, "wait_ready", side_effect=snapshot.SnapshotError("ADB failed") if failure == "adb" else None), \
                     patch.object(backend, "normalize_catalog_environment", side_effect=snapshot.SnapshotError("normalization failed") if failure == "normalize" else None, return_value={"status": "applied"}), \
                     patch.object(backend, "verify_runtime_ready", side_effect=snapshot.SnapshotError("session failed") if failure == "session" else None, return_value={"passed": True}), \
                     patch.object(backend, "sessions", return_value=["leaked-session"] if failure == "leftover" else []), \
                     patch.object(backend, "verify_public_baseline") as full:
                    result = backend.restore(self.root / failure, verification_level="light")
                self.assertFalse(result["passed"])
                self.assertEqual(result["status"], "error")
                full.assert_not_called()

    def test_invalid_verification_level_has_no_host_or_device_side_effects(self):
        backend = self.catalog_backend()
        for level in (None, "LIGHT", "catalog", True, []):
            with self.subTest(level=level), patch.object(backend, "identity") as identity:
                with self.assertRaises(snapshot.SnapshotError):
                    backend.restore(self.root / "bad-level", verification_level=level)
                identity.assert_not_called()
                self.assertFalse((self.root / "bad-level").exists())

    def test_default_full_restoration_does_not_use_runtime_only_probe(self):
        backend = self.backend()
        with patch.object(backend, "identity", return_value=self.identity), \
             patch.object(backend, "close_sessions", return_value=[]), patch.object(backend, "console", return_value="OK"), \
             patch.object(backend, "wait_ready"), patch.object(backend, "sessions", return_value=[]), \
             patch.object(backend, "verify_public_baseline", return_value={"passed": True, "scope": "pilot_public_baseline"}) as full, \
             patch.object(backend, "verify_runtime_ready") as light:
            result = backend.restore(self.root / "default-full")
        self.assertTrue(result["passed"])
        self.assertEqual(result["verification_level"], "full")
        full.assert_called_once(); light.assert_not_called()

    def test_catalog_identity_or_normalization_failure_never_verifies_business_state(self):
        for failed_identity in (True, False):
            backend = self.catalog_backend()
            with self.subTest(failed_identity=failed_identity), \
                 patch.object(backend, "identity", return_value={} if failed_identity else self.identity), \
                 patch.object(backend, "close_sessions", return_value=[]), patch.object(backend, "console", return_value="OK"), \
                 patch.object(backend, "wait_ready"), \
                 patch.object(backend, "normalize_catalog_environment", side_effect=snapshot.SnapshotError("clock failed")) as normalize, \
                 patch.object(backend, "verify_public_baseline") as verify:
                report = backend.restore(self.root / ("catalog-failure-" + str(failed_identity)))
                self.assertFalse(report["passed"])
                verify.assert_not_called()
                if failed_identity:
                    normalize.assert_not_called()

    def test_catalog_verification_checks_ten_versions_and_reuses_fresh_session(self):
        fake = FakeDevice()
        backend = self.catalog_backend(device_factory=lambda *a, **k: fake)
        with patch.object(backend, "shell", return_value="MANAGE_EXTERNAL_STORAGE: allow"), \
             patch.object(backend, "animation_settings", return_value={"window_animation_scale": "0.0"}), \
             patch.object(backend, "clock_onboarding", return_value={"passed": True}), \
             patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value={"status": "ok", "contact_count": 0, "raw_contact_count": 0, "data_count": 0}), \
             patch.object(backend, "markor_files", return_value={"status": "absent"}), \
             patch("resumebench.environments.catalog_verification.verify_catalog", return_value={"passed": True}) as verify, \
             patch.object(snapshot.time, "sleep"):
            result = backend.verify_public_baseline(self.root / "catalog-verification")
        self.assertTrue(result["passed"])
        self.assertEqual(result["scope"], "catalog_public_baseline")
        self.assertEqual(set(fake.preflight_packages), set(baseline.CATALOG_APP_VERSIONS))
        self.assertEqual(len(fake.preflight_packages), 10)
        verify.assert_called_once_with(backend, self.root / "catalog-verification/catalog", fake)
        self.assertTrue(fake.closed)

    def test_catalog_create_normalizes_then_verifies_before_publishing_schema_two(self):
        order = []
        def console(*arguments):
            if arguments[:3] == ("avd", "snapshot", "save"):
                order.append("save")
                target = self.avd / "snapshots" / arguments[3]
                target.mkdir()
                (target / "ram.img").write_bytes(b"fixed-ram")
                (target / "snapshot.pb").write_bytes(b"metadata")
            return "OK"
        with patch.object(snapshot._Controller, "identity", return_value=self.identity), \
             patch.object(snapshot._Controller, "console", side_effect=console), \
             patch.object(snapshot._Controller, "close_sessions", side_effect=lambda: order.append("close")), \
             patch.object(snapshot._Controller, "normalize_catalog_environment", side_effect=lambda: order.append("normalize") or {"status": "applied"}), \
             patch.object(snapshot._Controller, "verify_public_baseline", side_effect=lambda p: order.append("verify") or {"passed": True}), \
             patch.object(snapshot._Controller, "sessions", return_value=[]):
            result = snapshot.create_baseline(device="emulator-5556", baseline_id="catalog-v1", snapshot_name="catalog_v1",
                output=self.root / "catalog.json", avd_dir=self.avd, adb_path="adb", appium_url="http://localhost:4723",
                emulator_binary=self.root / "emulator", profile="catalog_v1")
        self.assertEqual(order, ["close", "normalize", "verify", "save"])
        self.assertEqual(result["schema_version"], 2)
        self.assertEqual(result["profile"], "catalog_v1")
        self.assertEqual(baseline.load_baseline(self.root / "catalog.json", task_ids=list(baseline.CATALOG_TASK_IDS)), result)

    def test_baseline_publication_is_exclusive_readonly_and_offline_bound(self):
        path = self.root / "baseline.json"
        baseline.write_baseline(path, self.manifest)
        self.assertEqual(path.stat().st_mode & 0o777, 0o444)
        self.assertEqual(baseline.load_baseline(path, device="emulator-5556", task_ids=[2013]), self.manifest)
        with self.assertRaises(FileExistsError):
            baseline.write_baseline(path, self.manifest)
        for kwargs in ({"device": "emulator-5554"}, {"task_ids": [2026]}):
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(path, **kwargs)

    def test_manifest_rejects_altered_environment_unknown_fields_and_task_scope(self):
        for edit in (lambda m: m.update(backend="adb_restart"), lambda m: m.update(unknown=True),
                     lambda m: m["environment"].update(density=440), lambda m: m.update(allowed_task_ids=[2001]),
                     lambda m: m.update(snapshot_name="../escape"), lambda m: m.update(device_serial="physical-phone")):
            altered = deepcopy(self.manifest); edit(altered)
            altered["manifest_sha256"] = baseline.manifest_digest(altered)
            with self.assertRaises(baseline.BaselineError):
                baseline.validate_baseline(altered)
        altered = deepcopy(self.manifest); altered["baseline_id"] = "edited-without-digest"
        with self.assertRaises(baseline.BaselineError):
            baseline.validate_baseline(altered)

    def test_duplicate_manifest_keys_and_nonfinite_json_are_rejected(self):
        path = self.root / "invalid.json"
        for value in ('{"baseline_id":"a","baseline_id":"b"}', '{"value":NaN}'):
            path.write_text(value)
            with self.assertRaises(baseline.BaselineError):
                baseline.load_baseline(path)

    def test_snapshot_payload_traversal_symlinks_and_missing_ram_are_rejected(self):
        altered = deepcopy(self.manifest); altered["snapshot_files"][0]["path"] = "../outside"
        altered["manifest_sha256"] = baseline.manifest_digest(altered)
        with self.assertRaises(baseline.BaselineError):
            baseline.validate_baseline(altered)
        (self.snapdir / "bad").symlink_to(self.root / "outside")
        with self.assertRaises(snapshot.SnapshotError):
            snapshot.snapshot_payloads(self.avd, "pilot_v1")

    def test_console_zero_exit_ko_error_or_missing_ok_is_failure(self):
        for response in (completed(b"KO: snapshot not found\n"), completed(b"OK\nKO: invalid\n"),
                         completed(b"error: snapshot save failed\nOK\n"), completed(b""),
                         completed(b"OK\n", code=1)):
            with self.assertRaises(snapshot.SnapshotError):
                snapshot.console_response(response)
        self.assertEqual(snapshot.console_response(completed(b"Saved snapshot\nOK\n")), "Saved snapshot\nOK")

    def test_load_stats_metadata_is_mutable_but_payload_changes_are_detected(self):
        original = snapshot.snapshot_payloads(self.avd, "pilot_v1")
        (self.snapdir / "snapshot.pb").write_bytes(b"successful loads incremented")
        self.assertEqual(snapshot.snapshot_payloads(self.avd, "pilot_v1"), original)
        (self.snapdir / "ram.img").write_bytes(b"different-snapshot")
        self.assertNotEqual(snapshot.snapshot_payloads(self.avd, "pilot_v1"), original)

    def test_emulator_37_ram_bin_payload_is_supported_and_bound(self):
        (self.snapdir / "ram.img").rename(self.snapdir / "ram.bin")
        files = snapshot.snapshot_payloads(self.avd, "pilot_v1")
        changed = deepcopy(self.manifest); changed["snapshot_files"] = files
        changed["manifest_sha256"] = baseline.manifest_digest(changed)
        self.assertEqual(baseline.validate_baseline(changed), changed)
        self.assertEqual([item["path"] for item in files], ["ram.bin"])
        (self.snapdir / "ram.img").write_bytes(b"ambiguous-second-payload")
        with self.assertRaises(snapshot.SnapshotError):
            snapshot.snapshot_payloads(self.avd, "pilot_v1")

    def test_commands_inherit_device_lock_so_child_survives_parent_lock_release(self):
        transport = Mock(return_value=completed())
        backend = self.backend(transport=transport, lock_fd=17)
        backend.console("avd", "snapshot", "load", "pilot_v1")
        self.assertEqual(transport.call_args.kwargs["pass_fds"], (17,))

    def test_only_this_devices_explicit_sessions_are_deleted(self):
        sessions = [{"id": "old-target", "capabilities": {"udid": "emulator-5556"}},
                    {"id": "other-device", "capabilities": {"appium:udid": "emulator-5554"}}]
        calls = []
        def http(method, url, timeout):
            calls.append((method, url))
            if method == "DELETE":
                sessions.pop(0)
                return {"value": None}
            return {"value": deepcopy(sessions)}
        backend = self.backend(http=http)
        self.assertEqual(backend.close_sessions(), ["old-target"])
        self.assertEqual([url for method, url in calls if method == "DELETE"], ["http://localhost:4723/session/old-target"])
        self.assertEqual(sessions[0]["id"], "other-device")

    def test_ambiguous_session_identity_blocks_restore_without_deleting_anything(self):
        http = Mock(return_value={"value": [{"id": "unknown", "capabilities": {}}]})
        with self.assertRaises(snapshot.SnapshotError):
            self.backend(http=http).close_sessions()
        self.assertTrue(all(call.args[0] == "GET" for call in http.call_args_list))

    def test_appium_three_discovery_uses_extension_endpoint(self):
        http = Mock(return_value={"value": []})
        self.assertEqual(self.backend(http=http).sessions(), [])
        http.assert_called_once_with("GET", "http://localhost:4723/appium/sessions", 20)

    def test_legacy_session_endpoint_is_only_used_for_missing_new_route(self):
        http = Mock(side_effect=[HTTPError("url", 404, "unknown command", {}, None), {"value": []}])
        self.assertEqual(self.backend(http=http).sessions(), [])
        self.assertEqual([call.args[1] for call in http.call_args_list],
                         ["http://localhost:4723/appium/sessions", "http://localhost:4723/sessions"])

    def test_disabled_or_failed_discovery_does_not_assume_empty_or_delete(self):
        for code in (401, 403, 500):
            http = Mock(side_effect=HTTPError("url", code, "session discovery disabled", {}, None))
            with self.assertRaisesRegex(snapshot.SnapshotError, "session_discovery"):
                self.backend(http=http).close_sessions()
            self.assertEqual(http.call_count, 1)
            self.assertEqual(http.call_args.args[0], "GET")

    def test_restore_identity_mismatch_never_calls_load_or_closes_sessions(self):
        backend = self.backend(transport=Mock(), http=Mock())
        with patch.object(backend, "identity", return_value={**self.identity, "avd_name": "wrong"}):
            report = backend.restore(self.root / "restore")
        self.assertFalse(report["passed"])
        backend.transport.assert_not_called(); backend.http.assert_not_called()

    def test_restore_closes_old_sessions_before_load_and_verifies_new_session(self):
        backend = self.backend()
        order = []
        with patch.object(backend, "identity", side_effect=lambda: order.append("identity") or self.identity), \
             patch.object(backend, "close_sessions", side_effect=lambda: order.append("close_old") or ["old"]), \
             patch.object(backend, "console", side_effect=lambda *a: order.append(a) or "OK"), \
             patch.object(backend, "wait_ready", side_effect=lambda: order.append("ready")), \
             patch.object(backend, "verify_public_baseline", side_effect=lambda p: order.append("fresh_verify") or {"passed": True}), \
             patch.object(backend, "sessions", return_value=[]):
            report = backend.restore(self.root / "restore")
        self.assertTrue(report["passed"])
        self.assertLess(order.index("close_old"), order.index(("avd", "snapshot", "load", "pilot_v1")))
        self.assertLess(order.index("ready"), order.index("fresh_verify"))

    def test_restore_failed_console_reply_does_not_reach_verification(self):
        transport = Mock(return_value=completed(b"KO: failed to load\n"))
        backend = self.backend(transport=transport)
        with patch.object(backend, "identity", return_value=self.identity), patch.object(backend, "close_sessions", return_value=[]), \
             patch.object(backend, "verify_public_baseline") as verify:
            report = backend.restore(self.root / "restore")
        self.assertFalse(report["passed"]); verify.assert_not_called()
        self.assertEqual(transport.call_args.args[0], ["adb-test", "-s", "emulator-5556", "emu", "avd", "snapshot", "load", "pilot_v1"])

    def test_public_baseline_uses_fresh_session_waits_for_app_xml_and_closes(self):
        fake = FakeDevice()
        backend = self.backend(device_factory=lambda *a, **k: fake)
        with patch.object(backend, "shell", return_value="MANAGE_EXTERNAL_STORAGE: allow"), \
             patch.object(backend, "animation_settings", return_value={"window_animation_scale": "0.0"}), \
             patch.object(backend, "clock_onboarding", return_value={"passed": True}), \
             patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value={"status": "ok", "contact_count": 0, "raw_contact_count": 0, "data_count": 0}), \
             patch.object(backend, "markor_files", return_value={"status": "absent"}), \
             patch.object(snapshot.time, "sleep"):
            result = backend.verify_public_baseline(self.root / "verification")
        self.assertTrue(result["passed"])
        self.assertGreaterEqual(fake.markor_captures, 2)
        self.assertTrue(fake.closed)
        self.assertEqual(result["fresh_session_id"], "fresh-verification-session")

    def test_public_baseline_rejects_previous_task_directory_and_closes_session(self):
        fake = FakeDevice(); backend = self.backend(device_factory=lambda *a, **k: fake)
        with patch.object(backend, "shell", return_value="MANAGE_EXTERNAL_STORAGE: allow"), \
             patch.object(backend, "animation_settings", return_value={"window_animation_scale": "0.0"}), \
             patch.object(backend, "clock_onboarding", return_value={"passed": True}), \
             patch.object(backend, "markor_files", return_value={"status": "ok"}), \
             self.assertRaises(snapshot.SnapshotError):
            backend.verify_public_baseline(self.root / "verification")
        self.assertTrue(fake.closed)

    def test_clock_first_use_overlay_requires_both_calibrated_persistent_markers(self):
        valid = '<map><int name="music_alert_version" value="7"/><int name="music_promo_version" value="7"/></map>'
        backend = self.backend()
        with patch.object(backend, "shell", return_value=valid):
            self.assertTrue(backend.clock_onboarding()["passed"])
        invalid = ["", "Permission denied", "<map/>", valid.replace('value="7"', 'value="6"', 1),
                   valid.replace('<int name="music_alert_version"', '<string name="music_alert_version"'),
                   valid.replace('</map>', '<int name="music_alert_version" value="7"/></map>')]
        for payload in invalid:
            with self.subTest(payload=payload), patch.object(backend, "shell", return_value=payload), \
                    self.assertRaises(snapshot.SnapshotError):
                backend.clock_onboarding()

    def test_animation_settings_must_be_explicitly_disabled_not_missing_or_unreadable(self):
        backend = self.backend()
        with patch.object(backend, "shell", side_effect=["0.0", "0", "0.0"]):
            self.assertEqual(len(backend.animation_settings()), 3)
        for value in ("null", "", "1.0", "NaN", "Permission denied"):
            with self.subTest(value=value), patch.object(backend, "shell", return_value=value), \
                    self.assertRaises(snapshot.SnapshotError):
                backend.animation_settings()

    def test_new_snapshot_manifest_cannot_overwrite_existing_snapshot(self):
        with patch.object(snapshot._Controller, "identity") as identity, self.assertRaises(baseline.BaselineError):
            snapshot.create_baseline(device="emulator-5556", baseline_id="new", snapshot_name="pilot_v1",
                output=self.root / "new.json", avd_dir=self.avd, adb_path="adb", appium_url="http://localhost:4723",
                emulator_binary=self.root / "emulator")
        identity.assert_not_called()

    def test_create_verifies_then_closes_then_saves_before_publishing_manifest(self):
        order = []
        def console(*arguments):
            order.append(arguments)
            if arguments[:3] == ("avd", "snapshot", "save"):
                target = self.avd / "snapshots" / arguments[3]
                target.mkdir()
                (target / "ram.img").write_bytes(b"fixed-ram")
                (target / "snapshot.pb").write_bytes(b"metadata")
            return "OK"
        with patch.object(snapshot._Controller, "identity", return_value=self.identity), \
             patch.object(snapshot._Controller, "console", side_effect=console), \
             patch.object(snapshot._Controller, "close_sessions", side_effect=lambda: order.append("close_old")), \
             patch.object(snapshot._Controller, "verify_public_baseline", side_effect=lambda p: order.append("verified_and_closed") or {"passed": True}), \
             patch.object(snapshot._Controller, "sessions", return_value=[]):
            result = snapshot.create_baseline(device="emulator-5556", baseline_id="fresh-v1", snapshot_name="fresh_v1",
                output=self.root / "new.json", avd_dir=self.avd, adb_path="adb", appium_url="http://localhost:4723",
                emulator_binary=self.root / "emulator")
        self.assertLess(order.index("verified_and_closed"), order.index(("avd", "snapshot", "save", "fresh_v1")))
        self.assertEqual(baseline.load_baseline(self.root / "new.json"), result)

    def test_create_failed_business_verification_never_saves_snapshot(self):
        with patch.object(snapshot._Controller, "identity", return_value=self.identity), \
             patch.object(snapshot._Controller, "console", return_value="OK") as console, \
             patch.object(snapshot._Controller, "close_sessions"), \
             patch.object(snapshot._Controller, "verify_public_baseline", side_effect=snapshot.SnapshotError("dirty")), \
             self.assertRaises(snapshot.SnapshotError):
            snapshot.create_baseline(device="emulator-5556", baseline_id="failed-v1", snapshot_name="failed_v1",
                output=self.root / "new.json", avd_dir=self.avd, adb_path="adb", appium_url="http://localhost:4723",
                emulator_binary=self.root / "emulator")
        self.assertFalse(any(call.args[:3] == ("avd", "snapshot", "save") for call in console.call_args_list))
        self.assertFalse((self.root / "new.json").exists())

    def test_capture_does_not_mutate_or_close_sessions_and_partial_reads_are_reported(self):
        backend = self.backend(transport=Mock(return_value=completed(b"\x89PNG\r\n\x1a\nfake")), http=Mock())
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", side_effect=RuntimeError("offline")), \
             patch.object(backend, "markor_files", return_value={"status": "absent"}):
            result = backend.capture_evidence(self.root / "incident")
        self.assertEqual(result["status"], "partial")
        self.assertIn("screenshot", result["evidence"])
        backend.http.assert_not_called()
        self.assertEqual(backend.transport.call_args.args[0][-3:], ["exec-out", "screencap", "-p"])

    def test_capture_host_write_failure_propagates_before_any_restore(self):
        backend = self.backend(transport=Mock(return_value=completed(b"\x89PNG\r\n\x1a\nfake")))
        with patch.object(Path, "write_bytes", side_effect=OSError("disk full")), self.assertRaises(OSError):
            backend.capture_evidence(self.root / "incident")

    def test_catalog_capture_retains_other_app_evidence_and_explicit_partial_coverage(self):
        backend = self.catalog_backend(transport=Mock(return_value=completed(b"\x89PNG\r\n\x1a\nfake")))
        with patch("resumebench.evaluation.apps.contacts_provider.read_contacts_snapshot", return_value={"status": "ok"}), \
             patch.object(backend, "markor_files", return_value={"status": "absent"}), \
             patch("resumebench.evaluation.apps.calendar_provider.read_calendar_snapshot", return_value={"status": "ok", "event_count": 2}), \
             patch("resumebench.evaluation.apps.tasks_evidence.read_tasks_snapshot", side_effect=RuntimeError("provider offline")), \
             patch("resumebench.evaluation.apps.wikipedia_evidence.read_wikipedia_snapshot", return_value={"status": "ok"}), \
             patch.object(backend, "incident_business_counts", return_value={"status": "ok", "counts": {"rows": 3}}), \
             patch.object(backend, "incident_shared_storage", return_value={"status": "ok", "entries": 4}), \
             patch.object(backend, "close_sessions") as close, patch.object(backend, "restore") as restore:
            result = backend.capture_evidence(self.root / "catalog-incident")
        self.assertFalse(result["passed"])
        self.assertEqual(result["status"], "partial")
        self.assertFalse(result["coverage"]["complete"])
        self.assertEqual(result["errors"]["tasks"]["message"], "provider offline")
        self.assertIn("org.tasks", result["coverage"]["missing_inventory_packages"])
        self.assertIn("com.google.android.apps.maps", result["coverage"]["missing_inventory_packages"])
        self.assertIn("org.fossify.gallery", result["coverage"]["partial_inventory_packages"])
        self.assertEqual(json.loads((self.root / "catalog-incident/calendar.json").read_text())["event_count"], 2)
        close.assert_not_called(); restore.assert_not_called()

    def test_incident_counts_preserve_nonzero_rows_and_reject_partial_output(self):
        backend = self.catalog_backend()
        value = "TABLE|media|5\nTABLE|favorites|1\nEND|INCIDENT"
        with patch.object(backend, "shell", return_value=value) as shell:
            result = backend.incident_business_counts("gallery")
        self.assertEqual(result["counts"], {"media": 5, "favorites": 1})
        self.assertFalse(result["complete_business_evidence"])
        self.assertIn("-readonly", shell.call_args.args)
        self.assertIn("BEGIN;", shell.call_args.args[-1])
        for bad in ("", value.replace("5", "-1"), value.replace("5", "05"), value.replace("END|INCIDENT", "")):
            with self.subTest(bad=bad), patch.object(backend, "shell", return_value=bad), self.assertRaises(snapshot.SnapshotError):
                backend.incident_business_counts("gallery")

    def test_incident_storage_distinguishes_absence_empty_nonempty_and_unreadable(self):
        backend = self.catalog_backend()
        for payload, state, entries in (("RB_INCIDENT_STORAGE:absent", "absent", 0),
                                         ("RB_INCIDENT_STORAGE:entries:0", "present", 0),
                                         ("RB_INCIDENT_STORAGE:entries:4", "present", 4)):
            with self.subTest(payload=payload), patch.object(backend, "shell", return_value=payload):
                result = backend.incident_shared_storage()
                self.assertEqual((result["state"], result["entries"]), (state, entries))
        with patch.object(backend, "shell", return_value="Permission denied"), self.assertRaises(snapshot.SnapshotError):
            backend.incident_shared_storage()

    def test_vlc_incident_uses_host_reader_and_keeps_dirty_counts_without_private_rows(self):
        backend = self.catalog_backend()
        value = {"status": "ok", "schema_version": 38, "counts": {"Playlist": 2, "PlaylistMediaRelation": 3, "Media": 4, "File": 4},
                 "tables": {"Playlist": [{"name": "private name must not be retained"}]},
                 "consistency": "matching_db_wal_fingerprints_around_host_readonly_transaction", "database_copy": {"db": "digest"}}
        with patch("resumebench.environments.catalog_verification.read_vlc_catalog_snapshot", return_value=value) as reader, \
             patch.object(backend, "shell", side_effect=AssertionError("Android SQLite must not read VLC")):
            result = backend.incident_business_counts("vlc")
        reader.assert_called_once_with(backend)
        self.assertEqual(result["counts"], value["counts"])
        self.assertNotIn("tables", result)
        self.assertFalse(result["complete_business_evidence"])
        for broken in ({"status": "error"}, {**value, "schema_version": 37}, {**value, "counts": {"Media": 0}}):
            with patch("resumebench.environments.catalog_verification.read_vlc_catalog_snapshot", return_value=broken), \
                 self.assertRaises(snapshot.SnapshotError):
                backend.incident_business_counts("vlc")

    def test_vlc_incident_host_reader_failure_is_not_an_empty_database(self):
        with patch("resumebench.environments.catalog_verification.read_vlc_catalog_snapshot", side_effect=RuntimeError("inconsistent WAL")), \
             self.assertRaisesRegex(RuntimeError, "inconsistent WAL"):
            self.catalog_backend().incident_business_counts("vlc")

    def test_markor_absence_requires_exact_probe_and_never_uses_present_tree_reader(self):
        backend = self.backend(transport=Mock(return_value=completed(b"RB_ENV_MARKOR_ROOT_V1:absent\n")))
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot") as reader:
            result = backend.markor_files()
        self.assertEqual(result["status"], "absent")
        self.assertTrue(result["mount_verified"])
        reader.assert_not_called()
        command = backend.transport.call_args.args[0]
        self.assertEqual(command[:4], ["adb-test", "-s", "emulator-5556", "shell"])
        self.assertIn("/proc/mounts", command[4])
        self.assertIn("[ ! -L /sdcard/ResumeBench ]", command[4])
        self.assertIn("[ ! -L /sdcard/ResumeBench/2013 ]", command[4])

    def test_markor_probe_error_or_symlink_rejection_is_never_absence(self):
        for response in (completed(b"", code=1), completed(b"", stderr=b"Permission denied", code=1),
                         completed(b"RB_ENV_MARKOR_ROOT_V1:absent\n", code=1),
                         completed(b"stat: no such file\n"), completed(b"")):
            with self.subTest(response=response), self.assertRaises(snapshot.SnapshotError):
                self.backend(transport=Mock(return_value=response)).markor_files()

    def test_present_markor_root_retains_failed_tree_evidence_without_relabeling_absent(self):
        backend = self.backend(transport=Mock(return_value=completed(b"RB_ENV_MARKOR_ROOT_V1:present\n")))
        with patch("resumebench.evaluation.apps.file_evidence.read_files_snapshot",
                   return_value={"status": "error", "reason": "unsafe_tree"}):
            result = backend.markor_files()
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["presence_probe"]["status"], "present")

    def test_markor_probe_shell_rejects_links_unmounted_storage_and_non_directory_parent(self):
        sdcard = self.root / "sdcard"; sdcard.mkdir()
        mounts = self.root / "mounts"; mounts.write_text("/dev/fuse /storage/emulated fuse rw 0 0\n")
        def local_transport(argv, **kwargs):
            script = shlex.split(argv[-1])[2]
            script = script.replace("readlink -f /sdcard", "printf '%s' /storage/emulated/0")
            script = script.replace("/sdcard", str(sdcard)).replace("/proc/mounts", str(mounts))
            return subprocess.run(["sh", "-c", script], **kwargs)
        backend = self.backend(transport=local_transport)
        self.assertEqual(backend.markor_files()["status"], "absent")
        parent = sdcard / "ResumeBench"
        parent.write_text("unexpected regular file")
        with self.assertRaises(snapshot.SnapshotError):
            backend.markor_files()
        parent.unlink(); parent.mkdir()
        self.assertEqual(backend.markor_files()["status"], "absent")
        root = parent / "2013"; root.symlink_to(self.root / "missing")
        with self.assertRaises(snapshot.SnapshotError):
            backend.markor_files()
        root.unlink(); parent.rmdir(); parent.symlink_to(self.root)
        with self.assertRaises(snapshot.SnapshotError):
            backend.markor_files()
        parent.unlink(); mounts.write_text("")
        with self.assertRaises(snapshot.SnapshotError):
            backend.markor_files()


if __name__ == "__main__":
    unittest.main()
