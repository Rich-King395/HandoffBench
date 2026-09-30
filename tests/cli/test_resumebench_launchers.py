"""Exercise launcher arguments with temporary runtimes, never real services."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[2]


class LauncherTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.runtime = self.root / ".runtime"
        (self.root / "scripts").mkdir()
        for name in ("start_appium.sh", "start_resumebench_emulator.sh"):
            shutil.copy2(PROJECT_ROOT / "scripts" / name, self.root / "scripts" / name)
        self.record = self.root / "invocation.json"
        self.env = {
            key: value for key, value in os.environ.items()
            if not key.startswith(("APPIUM_", "RESUMEBENCH_", "MOCK_"))
        }
        self.env.update(JAVA_HOME=str(self.root), MOCK_ARGV_FILE=str(self.record))
        recorder = (
            f"#!{sys.executable}\n"
            "import json, os, pathlib, sys\n"
            "pathlib.Path(os.environ['MOCK_ARGV_FILE']).write_text(json.dumps(sys.argv[1:]))\n"
            "print('mock process output')\n"
        )
        self.write_executable("appium-server/node_modules/.bin/appium", recorder)
        self.write_executable("android-sdk/emulator/emulator", recorder)
        self.write_executable(
            "android-sdk/platform-tools/adb",
            "#!/usr/bin/env bash\n"
            "[[ \"$*\" == 'devices' ]] || exit 90\n"
            "printf 'List of devices attached\\n%s\\n' \"${MOCK_ADB_DEVICE:-}\"\n",
        )
        self.avd_name = "ResumeBench_Catalog_Worker3_API31"
        self.avd_dir = self.runtime / "avd" / f"{self.avd_name}.avd"
        self.avd_dir.mkdir(parents=True)
        (self.avd_dir / "config.ini").write_text(f"AvdId={self.avd_name}\n")
        self.avd_ini = self.avd_dir.with_suffix(".ini")
        self.avd_ini.write_text(f"path={self.avd_dir}\n")

    def write_executable(self, relative_path, text):
        path = self.runtime / relative_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        path.chmod(0o755)

    def run_launcher(self, script, *args, **environment):
        self.record.unlink(missing_ok=True)
        return subprocess.run(
            ["bash", str(self.root / "scripts" / script), *args],
            env={**self.env, **environment}, capture_output=True, text=True, timeout=10,
        )

    def recorded_arguments(self, result):
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(self.record.read_text())

    def test_appium_without_optional_environment_retains_existing_arguments(self):
        args = self.recorded_arguments(self.run_launcher("start_appium.sh"))
        self.assertEqual(args, [
            "--address", "127.0.0.1", "--port", "4723", "--log-timestamp",
            "--log-no-colors", "--log", str(self.runtime / "logs" / "appium.log"),
        ])

    def test_appium_parallel_defaults_preserve_discovery_and_separate_log(self):
        args = self.recorded_arguments(self.run_launcher(
            "start_appium.sh", APPIUM_PORT="4729", APPIUM_SYSTEM_PORT="8212",
            APPIUM_DEVICE_UDID="emulator-5560", APPIUM_SESSION_DISCOVERY="1",
        ))
        self.assertEqual(args[args.index("--port") + 1], "4729")
        self.assertEqual(args[args.index("--allow-insecure") + 1], "*:session_discovery")
        self.assertEqual(args[args.index("--log") + 1], str(self.runtime / "logs" / "appium-4729.log"))
        self.assertEqual(json.loads(args[args.index("--default-capabilities") + 1]), {
            "appium:systemPort": 8212, "appium:udid": "emulator-5560",
        })

    def test_appium_defaults_can_be_set_independently(self):
        for environment, expected in (
            ({"APPIUM_SYSTEM_PORT": "8212"}, {"appium:systemPort": 8212}),
            ({"APPIUM_DEVICE_UDID": "127.0.0.1:5555"}, {"appium:udid": "127.0.0.1:5555"}),
        ):
            with self.subTest(environment=environment):
                args = self.recorded_arguments(self.run_launcher("start_appium.sh", **environment))
                self.assertEqual(json.loads(args[args.index("--default-capabilities") + 1]), expected)

    def test_appium_rejects_invalid_defaults_before_starting(self):
        for value in ("0", "65536", "-1", "08212", "8212;true", "9" * 50):
            with self.subTest(port=value):
                result = self.run_launcher("start_appium.sh", APPIUM_SYSTEM_PORT=value)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("APPIUM_SYSTEM_PORT", result.stderr)
                self.assertFalse(self.record.exists())
        for value in ('emulator-5560"}', "emulator 5560", "emulator-5560\n"):
            with self.subTest(udid=value):
                result = self.run_launcher("start_appium.sh", APPIUM_DEVICE_UDID=value)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("APPIUM_DEVICE_UDID", result.stderr)
                self.assertFalse(self.record.exists())

    def test_emulator_catalog_flags_and_independent_log(self):
        result = self.run_launcher("start_resumebench_emulator.sh", self.avd_name, "5560")
        self.assertEqual(self.recorded_arguments(result), [
            "-avd", self.avd_name, "-port", "5560", "-no-window", "-no-audio",
            "-gpu", "lavapipe", "-memory", "2048", "-cores", "4", "-no-boot-anim",
            "-no-snapshot-load", "-no-snapshot-save",
        ])
        log = self.runtime / "logs" / f"emulator-{self.avd_name}-5560.log"
        self.assertEqual(log.read_text(), "mock process output\n")
        self.assertIn(str(log), result.stderr)

    def test_emulator_online_mode_disables_vulkan(self):
        args = self.recorded_arguments(self.run_launcher(
            "start_resumebench_emulator.sh", self.avd_name, "5560", "--disable-vulkan",
        ))
        self.assertEqual(args[-2:], ["-feature", "-Vulkan"])

    def test_emulator_rejects_invalid_name_port_and_options(self):
        cases = [(), (self.avd_name,), ("../escape", "5560"), (self.avd_name, "5561"),
                 (self.avd_name, "5552"), (self.avd_name, "5684"), (self.avd_name, "05560"),
                 (self.avd_name, "5560", "--wipe-data")]
        for args in cases:
            with self.subTest(args=args):
                result = self.run_launcher("start_resumebench_emulator.sh", *args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertFalse(self.record.exists())

    def test_emulator_rejects_registration_that_points_to_another_avd(self):
        self.avd_ini.write_text(f"path={self.root}\n")
        result = self.run_launcher("start_resumebench_emulator.sh", self.avd_name, "5560")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("same AVD", result.stderr)
        self.assertFalse(self.record.exists())

    def test_emulator_rejects_mismatched_config_identity(self):
        (self.avd_dir / "config.ini").write_text("AvdId=Another_AVD\n")
        result = self.run_launcher("start_resumebench_emulator.sh", self.avd_name, "5560")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("same AVD", result.stderr)
        self.assertFalse(self.record.exists())

    def test_emulator_rejects_existing_serial_including_offline_device(self):
        for state in ("device", "offline"):
            with self.subTest(state=state):
                result = self.run_launcher(
                    "start_resumebench_emulator.sh", self.avd_name, "5560",
                    MOCK_ADB_DEVICE=f"emulator-5560\t{state}",
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("already registered", result.stderr)
                self.assertFalse(self.record.exists())

    def test_emulator_rejects_incomplete_android_runtime(self):
        (self.runtime / "android-sdk" / "platform-tools" / "adb").unlink()
        result = self.run_launcher("start_resumebench_emulator.sh", self.avd_name, "5560")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Android runtime is incomplete", result.stderr)
        self.assertFalse(self.record.exists())


if __name__ == "__main__":
    unittest.main()
