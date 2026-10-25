"""Named emulator snapshots with identity checks and fresh-session verification.

The caller must own the batch device lock and stop its Agent/controller process
before restoring. Only sessions explicitly bound to this serial are closed.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shlex
import subprocess
import time
import xml.etree.ElementTree as ET
from urllib.parse import quote, urlsplit
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from resumebench.environments.baseline import (INTEGRITY_SCOPE, PACKAGES, RAM_PAYLOAD_NAMES,
    VERIFICATION, CATALOG_PROFILES, ONLINE_PROFILES, BROWSER_PODCAST_PROFILES,
    READING_TRANSLATION_PROFILES, HABIT_WEATHER_PROFILES, FULL_SUITE_PROFILES,
    full_suite_component_for_task, BaselineError, _name, profile_contract,
    validate_baseline, write_baseline)


class SnapshotError(RuntimeError):
    pass


def _now():
    return datetime.now(timezone.utc).isoformat()


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _text(value):
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else str(value or "")


def console_response(result):
    """adb emu can exit zero while the emulator reports KO; never accept that."""
    output = _text(result.stdout)
    error = _text(result.stderr)
    combined = output + "\n" + error
    if (result.returncode != 0 or re.search(r"(?im)^\s*(?:KO\b|error\b|adb:\s*error\b|failed\b)", combined)
            or not re.search(r"(?m)^\s*OK\s*$", combined)):
        raise SnapshotError("Emulator console refused command: " + combined.strip()[:1500])
    return output.strip()


def hash_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def snapshot_payloads(avd_dir, name):
    _name(name, "snapshot name")
    root = Path(avd_dir) / "snapshots" / name
    if (root.is_symlink() or not root.is_dir()
            or not root.resolve().is_relative_to(Path(avd_dir).resolve())):
        raise SnapshotError("Named snapshot directory is unavailable")
    metadata = root / "snapshot.pb"
    if metadata.is_symlink() or not metadata.is_file() or metadata.stat().st_size == 0:
        raise SnapshotError("Named snapshot metadata is missing or incomplete")
    payloads = []
    for path in sorted(root.rglob("*")):
        if path.is_symlink():
            raise SnapshotError("Snapshot payload must not contain symbolic links")
        if path.is_file() and path.name != "snapshot.pb":
            payloads.append({"path": path.relative_to(root).as_posix(), "size": path.stat().st_size,
                             "sha256": hash_file(path)})
    ram = [item for item in payloads if item["path"] in RAM_PAYLOAD_NAMES]
    if len(ram) != 1 or ram[0]["size"] <= 0:
        raise SnapshotError("Snapshot does not contain a complete RAM payload")
    # snapshot.pb tracks successful/failed loads and is deliberately mutable.
    # Active qcow2 files also change during trials; the named console snapshot
    # plus restored business checks validate their restored state, not a hash of
    # the entire live disk file. The manifest explicitly records this boundary.
    return payloads


def _http(method, url, timeout):
    request = Request(url, method=method, headers={"Accept": "application/json"})
    with urlopen(request, timeout=timeout) as response:
        return json.loads(response.read(2_097_152).decode())


class _Controller:
    def __init__(self, *, serial, adb_path, appium_url, avd_dir, emulator_binary, timeout=180,
                 transport=None, http=None, device_factory=None, lock_fd=None, profile="pilot_v1"):
        if not re.fullmatch(r"emulator-[0-9]{4,5}", serial):
            raise SnapshotError("Snapshot operations require an explicit emulator serial")
        parsed = urlsplit(appium_url)
        if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
                or parsed.password or parsed.query or parsed.fragment):
            raise SnapshotError("Appium URL must not contain credentials, query or fragment")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 10 <= timeout <= 3600:
            raise SnapshotError("Snapshot timeout must be between 10 and 3600 seconds")
        if lock_fd is not None and (type(lock_fd) is not int or lock_fd < 0):
            raise SnapshotError("Device lock descriptor must be a nonnegative file descriptor")
        self.serial, self.adb_path = serial, str(adb_path)
        self.appium_url = appium_url.rstrip("/")
        self.avd_dir, self.emulator_binary = Path(avd_dir), Path(emulator_binary)
        self.timeout, self.transport, self.http = timeout, transport or subprocess.run, http or _http
        self.device_factory = device_factory
        self.lock_fd = lock_fd
        self.operations = []
        self.profile = profile
        self.profile_contract = profile_contract(profile)
        self.set_task_context(None)

    def set_task_context(self, task_id=None):
        """Bind the next restore to a legacy task without changing the baseline."""
        if task_id is not None and (type(task_id) is not int
                or task_id not in self.profile_contract["allowed_task_ids"]):
            raise BaselineError("Requested task context is outside the accepted baseline profile")
        component = self.profile
        if self.profile in FULL_SUITE_PROFILES:
            component = (full_suite_component_for_task(task_id, self.profile) if task_id is not None
                         else self.profile_contract["verification"]["default_component"])
        self._task_context = {"task_id": task_id, "component": component}
        return self.task_context

    @property
    def task_context(self):
        return dict(self._task_context)

    def normalize_catalog_environment(self):
        """Set only declared clock/location inputs outside task execution.

        Loading an emulator snapshot can inherit host-clock changes.  Calendar
        and Tasks fixtures are calibrated to September 2026, so the catalog
        explicitly establishes that clock before verification and preparation.
        Business records, app settings and TLS validation are not repaired here.
        """
        if self.profile in FULL_SUITE_PROFILES:
            from resumebench.environments.full_suite_verification import normalize_component
            return normalize_component(self)
        if self.profile in (*ONLINE_PROFILES, *BROWSER_PODCAST_PROFILES, *HABIT_WEATHER_PROFILES):
            from resumebench.environments.online_verification import normalize_online_clock
            return normalize_online_clock(self)
        if self.profile not in CATALOG_PROFILES:
            return {"status": "not_applicable", "profile": self.profile}
        verification = self.profile_contract["verification"]
        policy = verification["time_policy"]
        if policy["kind"] == "host_before_trial":
            from resumebench.environments.online_verification import normalize_online_clock
            report = normalize_online_clock(self)
            location = verification["maps"]["location"]
            self.console("geo", "fix", str(location["longitude"]), str(location["latitude"]))
            return {**report, "location": dict(location)}
        epoch = int(datetime.fromisoformat(policy["utc"].replace("Z", "+00:00")).timestamp())
        for key in ("auto_time", "auto_time_zone"):
            self.shell("settings", "put", "global", key, str(policy[key]), timeout=30)
        # Android 31's toybox date accepts a positional @epoch, not GNU -s.
        self.shell("su", "0", "date", "-u", "@" + str(epoch), timeout=30)
        self.environment_normalized_epoch = epoch
        self.environment_normalized_monotonic = time.monotonic()
        location = verification["maps"]["location"]
        self.console("geo", "fix", str(location["longitude"]), str(location["latitude"]))
        return {"status": "applied", "profile": self.profile, "utc": policy["utc"],
                "location": dict(location), "scope": "public_baseline_before_trial"}

    def command(self, argv, *, timeout=None, console=False):
        record = {"argv": list(map(str, argv)), "started_at": _now(), "status": "attempted"}
        self.operations.append(record)
        try:
            inherited = {"pass_fds": (self.lock_fd,)} if self.lock_fd is not None else {}
            result = self.transport(record["argv"], capture_output=True, timeout=timeout or self.timeout, check=False, **inherited)
            record.update(returncode=result.returncode, stdout=_text(result.stdout)[:4000], stderr=_text(result.stderr)[:2000])
            if console:
                console_response(result)
            elif result.returncode != 0 or re.search(r"(?im)^\s*(?:error\b|adb:\s*error\b)|\b(?:Security|Runtime)Exception\b", _text(result.stderr)):
                raise SnapshotError("ADB/host command failed: " + _text(result.stderr)[:1000])
            record["status"] = "ok"
            return result
        except Exception as exc:
            record.update(status="error", error_type=type(exc).__name__)
            raise

    def adb(self, *args, timeout=None, console=False):
        return self.command([self.adb_path, "-s", self.serial, *args], timeout=timeout, console=console)

    def shell(self, *args, timeout=None):
        return _text(self.adb("shell", shlex.join(map(str, args)), timeout=timeout).stdout).strip()

    def console(self, *args):
        return _text(self.adb("emu", *args, console=True).stdout).strip()

    def avd_name(self):
        lines = [line.strip() for line in self.console("avd", "name").splitlines() if line.strip() and line.strip() != "OK"]
        if len(lines) != 1:
            raise SnapshotError("Cannot determine one exact running AVD name")
        _name(lines[0], "AVD name")
        return lines[0]

    def identity(self):
        config = self.avd_dir / "config.ini"
        if self.avd_dir.is_symlink() or config.is_symlink() or not config.is_file():
            raise SnapshotError("AVD configuration must be an existing regular host file")
        settings = dict(line.split("=", 1) for line in config.read_text().splitlines() if "=" in line and not line.lstrip().startswith("#"))
        image = settings.get("image.sysdir.1", "").strip()
        if not image:
            raise SnapshotError("AVD configuration has no Android system image binding")
        name = self.avd_name()
        if settings.get("AvdId", name).strip() != name:
            raise SnapshotError("Running AVD differs from the declared host AVD directory")
        version = _text(self.command([str(self.emulator_binary), "-version"], timeout=30).stdout)
        match = re.search(r"(?m)^Android emulator version[^\r\n]+", version)
        fingerprint = self.shell("getprop", "ro.build.fingerprint", timeout=30)
        if not match or not fingerprint:
            raise SnapshotError("Missing emulator version or Android image fingerprint")
        return {"avd_name": name, "avd_config_sha256": hash_file(config), "image_sysdir": image,
                "android_fingerprint": fingerprint, "emulator_version": match.group(0)}

    def sessions(self):
        # Appium 3 replaced the JSONWP /sessions endpoint with the explicit
        # Appium extension. Both require an actual inventory: unsupported or
        # disabled discovery must never be interpreted as no active sessions.
        try:
            payload = self.http("GET", self.appium_url + "/appium/sessions", 20)
        except HTTPError as exc:
            if exc.code != 404:
                raise SnapshotError("Appium session discovery failed; Appium 3 requires the local server "
                                    "to enable --allow-insecure '*:session_discovery'") from exc
            try:
                payload = self.http("GET", self.appium_url + "/sessions", 20)
            except HTTPError as legacy_exc:
                raise SnapshotError("Appium cannot provide its active session inventory; enable "
                                    "--allow-insecure '*:session_discovery' on Appium 3") from legacy_exc
        sessions = payload.get("value") if isinstance(payload, dict) else None
        if not isinstance(sessions, list):
            raise SnapshotError("Appium cannot provide its active session inventory")
        matched = []
        for session in sessions:
            if not isinstance(session, dict) or not isinstance(session.get("capabilities"), dict):
                raise SnapshotError("Ambiguous Appium session ownership")
            caps = session["capabilities"]
            serial = caps.get("appium:udid", caps.get("udid"))
            if not isinstance(serial, str) or not serial:
                raise SnapshotError("Appium session has no explicit device identity")
            if serial == self.serial:
                identity = session.get("id", session.get("sessionId"))
                if not isinstance(identity, str) or not re.fullmatch(r"[A-Za-z0-9_-]+", identity):
                    raise SnapshotError("Malformed Appium session ID")
                matched.append(identity)
        return matched

    def close_sessions(self):
        sessions = self.sessions()
        for identity in sessions:
            result = self.http("DELETE", self.appium_url + "/session/" + quote(identity, safe=""), 30)
            if (not isinstance(result, dict) or (isinstance(result.get("value"), dict) and result["value"].get("error"))):
                raise SnapshotError("Appium refused to close this emulator's old session")
        if self.sessions():
            raise SnapshotError("An old Appium session still controls this emulator")
        self.operations.append({"operation": "close_target_sessions", "serial": self.serial, "session_ids": sessions, "status": "ok"})
        return sessions

    def wait_ready(self):
        """Wait within one deadline, recovering only this emulator's transport.

        A successful console snapshot load can leave the serial offline while
        the guest is already running. Short waits permit at most two targeted
        reconnect attempts; neither another serial nor the ADB server is reset.
        """
        deadline = time.monotonic() + self.timeout
        ready_package = (next(iter(self.profile_contract["app_versions"]))
                         if self.profile in (*ONLINE_PROFILES, *BROWSER_PODCAST_PROFILES,
                                             *READING_TRANSLATION_PROFILES, *HABIT_WEATHER_PROFILES) else PACKAGES[2001])
        reconnects = 0

        def remaining(limit):
            value = deadline - time.monotonic()
            if value <= 0:
                raise SnapshotError("Restored Android did not become ready within the deadline")
            return min(limit, value)

        while time.monotonic() < deadline:
            try:
                self.adb("wait-for-device", timeout=remaining(5))
                boot = self.shell("getprop", "sys.boot_completed", timeout=remaining(15))
                package = self.shell("pm", "path", ready_package, timeout=remaining(15))
                if boot == "1" and package.startswith("package:") and time.monotonic() < deadline:
                    return
            except (SnapshotError, subprocess.TimeoutExpired) as exc:
                transport_stalled = isinstance(exc, subprocess.TimeoutExpired) or "offline" in str(exc).lower()
                if transport_stalled and reconnects < 2 and time.monotonic() < deadline:
                    reconnects += 1
                    try:
                        self.adb("reconnect", timeout=remaining(5))
                    except (SnapshotError, subprocess.TimeoutExpired):
                        pass
            delay = min(.25, deadline - time.monotonic())
            if delay > 0:
                time.sleep(delay)
        raise SnapshotError("Restored Android did not become ready within the deadline")

    def markor_files(self):
        """Prove absence on mounted storage; file-tree evidence requires presence."""
        from resumebench.evaluation.apps.file_evidence import read_files_snapshot
        # /sdcard is the Android-owned alias. Every path below it must be an
        # ordinary directory; a broken symlink is not an absent task root.
        script = r'''set -eu
[ "$(readlink -f /sdcard)" = /storage/emulated/0 ]
rb_mounted=0
while read -r rb_source rb_mount rb_type rb_options rb_rest; do
    case "$rb_mount:$rb_type" in
        /storage/emulated:fuse|/storage/emulated/0:fuse|/storage/emulated:sdcardfs|/storage/emulated/0:sdcardfs) rb_mounted=1 ;;
    esac
done < /proc/mounts
[ "$rb_mounted" = 1 ]
[ -d /sdcard ]
[ -r /sdcard ]
[ -x /sdcard ]
ls -A /sdcard > /dev/null
[ ! -L /sdcard/ResumeBench ]
if [ -e /sdcard/ResumeBench ]; then
    [ -d /sdcard/ResumeBench ]
    [ -r /sdcard/ResumeBench ]
    [ -x /sdcard/ResumeBench ]
    ls -A /sdcard/ResumeBench > /dev/null
fi
[ ! -L /sdcard/ResumeBench/2013 ]
if [ -e /sdcard/ResumeBench/2013 ]; then
    printf 'RB_ENV_MARKOR_ROOT_V1:present\n'
else
    printf 'RB_ENV_MARKOR_ROOT_V1:absent\n'
fi
'''
        response = self.shell("sh", "-c", script, timeout=30)
        if response not in {"RB_ENV_MARKOR_ROOT_V1:absent", "RB_ENV_MARKOR_ROOT_V1:present"}:
            raise SnapshotError("Cannot independently verify Markor task root presence on mounted storage")
        probe = {"scope": "pilot_markor_root_presence", "root": "/sdcard/ResumeBench/2013",
                 "status": response.rsplit(":", 1)[1], "storage": "/storage/emulated/0",
                 "mount_verified": True, "symlinks_rejected": True, "model_calls": 0, "checked_at": _now()}
        if probe["status"] == "absent":
            return probe
        files = read_files_snapshot(self.adb_path, self.serial, probe["root"], deadline=time.monotonic() + 30)
        return {**files, "presence_probe": probe}

    def animation_settings(self):
        """Read the public baseline's fixed UI timing settings; do not repair."""
        values = {}
        for key in ("window_animation_scale", "transition_animation_scale", "animator_duration_scale"):
            value = self.shell("settings", "get", "global", key, timeout=15)
            if value not in {"0", "0.0"}:
                raise SnapshotError("Public baseline requires disabled Android animations: " + key)
            values[key] = value
        return values

    def clock_onboarding(self):
        """Check the calibrated first-use markers; never dismiss hints during a trial.

        Clock's music coachmark can cover Label without appearing in XML. A
        collapsed alarm inventory alone cannot establish an initialized app.
        API-31's local emulator permits this read through su; physical devices
        and uncalibrated Clock versions are outside this snapshot pilot.
        """
        payload = self.shell("su", "0", "cat",
            "/data/user_de/0/com.google.android.deskclock/shared_prefs/com.google.android.deskclock_preferences.xml",
            timeout=30)
        if len(payload.encode("utf-8")) > 131072:
            raise SnapshotError("Clock preferences exceed the calibrated read limit")
        try:
            root = ET.fromstring(payload)
        except ET.ParseError as exc:
            raise SnapshotError("Clock onboarding preferences are unavailable or malformed") from exc
        if root.tag != "map":
            raise SnapshotError("Clock onboarding preferences are not an Android preference map")
        expected = VERIFICATION["clock_music_onboarding_version"]
        markers = {}
        for name in ("music_alert_version", "music_promo_version"):
            matches = [node for node in root if node.get("name") == name]
            if (len(matches) != 1 or matches[0].tag != "int"
                    or matches[0].get("value") != str(expected)):
                raise SnapshotError("Complete Clock's first-use music onboarding before creating this baseline")
            markers[name] = expected
        return {"passed": True, "source": "clock_device_protected_preferences", "markers": markers}

    def verify_public_baseline(self, output):
        if self.profile in FULL_SUITE_PROFILES:
            from resumebench.environments.full_suite_verification import verify_full_suite_baseline
            return verify_full_suite_baseline(self, output)
        if self.profile in HABIT_WEATHER_PROFILES:
            from resumebench.environments.habit_weather_verification import verify_habit_weather_baseline
            return verify_habit_weather_baseline(self, output)
        if self.profile in READING_TRANSLATION_PROFILES:
            from resumebench.environments.reading_translation_verification import verify_reading_translation_baseline
            return verify_reading_translation_baseline(self, output)
        if self.profile in BROWSER_PODCAST_PROFILES:
            from resumebench.environments.browser_podcast_verification import verify_browser_podcast_baseline
            return verify_browser_podcast_baseline(self, output)
        if self.profile in ONLINE_PROFILES:
            from resumebench.environments.online_verification import verify_online_baseline
            return verify_online_baseline(self, output)
        from resumebench.devices.appium import AppiumDevice
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
        from scripts.clock.prepare_clock_2001 import BASELINE, inspect_alarm_list
        from scripts.contacts.prepare_contacts_2002 import inspect_contact_list
        output = Path(output); output.mkdir(parents=True, exist_ok=False)
        factory = self.device_factory or AppiumDevice
        device = factory(self.serial, adb_path=self.adb_path, appium_url=self.appium_url, width=1080, height=2400)
        report = {"passed": False, "scope": ("catalog_public_baseline" if self.profile in CATALOG_PROFILES
                  else "pilot_public_baseline"), "model_calls": 0, "environments": {}}
        captures = 0

        def wait_capture(label, predicate):
            nonlocal captures
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                captures += 1
                state = device.capture(output / f"{captures:03d}-{label}", deadline=deadline)
                try:
                    if predicate(state):
                        return state
                except (ValueError, RuntimeError):
                    pass
                time.sleep(.25)
            raise SnapshotError("Public baseline did not reach verified GUI state: " + label)

        def package_nodes(state, package):
            return [n for n in ET.fromstring(state["xml"]).iter() if n.get("package") == package]

        def markor_ready(state):
            from scripts.markor.prepare import MAIN, PREFIX
            nodes = package_nodes(state, PACKAGES[2013])
            return (state.get("activity") == [MAIN]
                    and sum(n.get("resource-id") == PREFIX + "fab_add_new_item" for n in nodes) == 1
                    and sum(n.get("resource-id") == PREFIX + "ui__filesystem_dialog__list" for n in nodes) == 1
                    and not any(n.get("resource-id") == PREFIX + "document__fragment__edit__highlighting_editor" for n in nodes))

        def clock_ready(state):
            inventory = inspect_alarm_list(state)
            return set(inventory) == set(BASELINE) and not any(row["expanded"] for row in inventory.values())
        try:
            for package, app_version in self.profile_contract["app_versions"].items():
                report["environments"][package] = device.preflight({"app": package,
                    "environment": {**self.profile_contract["environment"], "app_version": app_version}},
                    deadline=time.monotonic() + 90)
            report["animation_scales"] = self.animation_settings()
            report["clock_onboarding"] = self.clock_onboarding()
            permission = self.shell("cmd", "appops", "get", PACKAGES[2013], "MANAGE_EXTERNAL_STORAGE", timeout=30)
            if not re.search(r"\bMANAGE_EXTERNAL_STORAGE:\s*allow\b", permission):
                raise SnapshotError("Markor lacks the calibrated all-files management permission")
            report["markor_permission"] = permission
            files = self.markor_files()
            _write(output / "markor-files.json", files)
            if files.get("status") != "absent":
                raise SnapshotError("Public baseline must not contain a previous Markor task directory")
            report["markor_task_root"] = "absent"
            contacts = read_contacts_snapshot(self.adb_path, self.serial, deadline=time.monotonic() + 90)
            _write(output / "contacts-provider.json", contacts)
            if contacts.get("status") != "ok" or any(contacts.get(key) != 0 for key in ("contact_count", "raw_contact_count", "data_count")):
                raise SnapshotError("Public baseline Contacts storage is not completely empty")
            report["contacts_provider"] = "empty"
            device.execute_control({"op": "activate_app", "package": PACKAGES[2013]}, deadline=time.monotonic() + 60)
            wait_capture("markor-onboarding-complete", markor_ready)
            report["markor_onboarding"] = "complete_file_browser"
            device.execute_control({"op": "activate_app", "package": PACKAGES[2001]}, deadline=time.monotonic() + 60)
            wait_capture("clock-foreground", lambda s: any(
                n.get("content-desc") == "Alarm" for n in package_nodes(s, PACKAGES[2001])))
            # This control only chooses the tab; it does not repair an alarm.
            device.execute_control({"op": "click", "target": {"by": "accessibility_id", "value": "Alarm"}}, deadline=time.monotonic() + 30)
            clock = wait_capture("clock-baseline", clock_ready)
            inventory = inspect_alarm_list(clock)
            if set(inventory) != set(BASELINE) or any(row["expanded"] for row in inventory.values()):
                raise SnapshotError("Public baseline must contain only the two collapsed original alarms")
            report["clock_inventory"] = inventory
            device.execute_control({"op": "activate_app", "package": PACKAGES[2002]}, deadline=time.monotonic() + 60)
            contacts_ui = wait_capture("contacts-baseline", lambda s: inspect_contact_list(s).get("count") == 0)
            if inspect_contact_list(contacts_ui).get("count") != 0:
                raise SnapshotError("Contacts baseline UI is not the empty unfiltered list")
            if self.profile in CATALOG_PROFILES:
                from resumebench.environments.catalog_verification import verify_catalog
                report["catalog"] = verify_catalog(self, output / "catalog", device)
                if report["catalog"].get("passed") is not True:
                    raise SnapshotError("Catalog business-state verification failed")
            report["fresh_session_id"] = getattr(getattr(device, "_driver", None), "session_id", None)
            if not report["fresh_session_id"]:
                raise SnapshotError("No new Appium verification session was established")
            report["passed"] = True
        except Exception as exc:
            report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__}
            _write(output / "result.json", report)
        if not report["passed"]:
            raise SnapshotError("Fresh-session public baseline verification failed; inspect verification/result.json")
        return report

    def verify_runtime_ready(self, output):
        """Probe one fresh Appium connection without opening or inspecting apps.

        Snapshot identity/load and declared input normalization are checked by
        restore. This only establishes that the new instrumentation connection
        responds on the calibrated display; it makes no business-state claim.
        """
        if self.profile in FULL_SUITE_PROFILES:
            from resumebench.environments.full_suite_verification import verify_full_suite_runtime
            return verify_full_suite_runtime(self, output)
        from resumebench.devices.appium import AppiumDevice
        output = Path(output); output.mkdir(parents=True, exist_ok=False)
        factory = self.device_factory or AppiumDevice
        environment = self.profile_contract["environment"]
        device = None
        report = {"passed": False, "scope": "emulator_runtime_ready", "verification_level": "light",
                  "business_state_verified": False, "device_serial": self.serial, "model_calls": 0}
        try:
            if self.profile in HABIT_WEATHER_PROFILES:
                from resumebench.environments.habit_weather_verification import verify_android_environment
                report["habit_weather_environment"] = verify_android_environment(self)
            if self.profile in READING_TRANSLATION_PROFILES:
                from resumebench.environments.reading_translation_verification import verify_offline_network
                report["offline_network"] = verify_offline_network(self)
            device = factory(self.serial, adb_path=self.adb_path, appium_url=self.appium_url,
                             width=environment["width"], height=environment["height"])
            deadline = time.monotonic() + min(self.timeout, 90)
            device._connect(deadline)
            session_id = getattr(getattr(device, "_driver", None), "session_id", None)
            if not isinstance(session_id, str) or not session_id.strip():
                raise SnapshotError("No new Appium readiness session was established")
            report["fresh_session_id"] = session_id
            size = device._rpc("get_window_size", device._driver.get_window_size, deadline)
            if (not isinstance(size, dict)
                    or any(type(size.get(key)) is not int or size[key] != environment[key] for key in ("width", "height"))):
                raise SnapshotError("Fresh Appium connection returned an unexpected display size")
            report["window_size"] = size
            report["passed"] = True
        except Exception as exc:
            report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        finally:
            if device is not None:
                try:
                    device.close()
                    report["session_cleanup"] = {"status": "ok"}
                except Exception as exc:
                    report["passed"] = False
                    report["session_cleanup"] = {"status": "error", "type": type(exc).__name__}
            _write(output / "result.json", report)
        if not report["passed"]:
            raise SnapshotError("Fresh-session runtime readiness failed; inspect verification/result.json")
        return report


class SnapshotBackend(_Controller):
    def __init__(self, manifest, *, adb_path, appium_url, timeout=180,
                 transport=None, http=None, device_factory=None, lock_fd=None, task_id=None):
        self.manifest = validate_baseline(manifest)
        super().__init__(serial=manifest["device_serial"], adb_path=adb_path, appium_url=appium_url,
            avd_dir=manifest["avd_dir"], emulator_binary=manifest["emulator_binary"], timeout=timeout,
            transport=transport, http=http, device_factory=device_factory, lock_fd=lock_fd,
            profile=manifest.get("profile", "pilot_v1"))
        self.set_task_context(task_id)

    def restore(self, output_dir, *, verification_level="full"):
        if not isinstance(verification_level, str) or verification_level not in {"light", "full"}:
            raise SnapshotError("Restoration verification_level must be light or full")
        output = Path(output_dir).resolve(); output.mkdir(parents=True, exist_ok=False)
        self.operations = []
        report = {"scope": "whole_emulator_baseline", "passed": False, "status": "error",
                  "baseline_id": self.manifest["baseline_id"], "device_serial": self.serial,
                  "snapshot_name": self.manifest["snapshot_name"], "verification_level": verification_level,
                  "model_calls": 0, "started_at": _now()}
        if self.profile in FULL_SUITE_PROFILES:
            report["task_context"] = self.task_context
        try:
            if self.identity() != self.manifest["identity"]:
                raise SnapshotError("AVD, system image, config or emulator version differs from the immutable baseline")
            if snapshot_payloads(self.avd_dir, self.manifest["snapshot_name"]) != self.manifest["snapshot_files"]:
                raise SnapshotError("Named snapshot payloads were altered or replaced")
            report["snapshot_identity_and_payloads_verified"] = True
            report["closed_old_sessions"] = self.close_sessions()
            report["load_response"] = self.console("avd", "snapshot", "load", self.manifest["snapshot_name"])
            self.wait_ready()
            report["adb_ready"] = True
            if self.identity() != self.manifest["identity"]:
                raise SnapshotError("Restored device identity differs from the recorded baseline")
            report["restored_identity_verified"] = True
            if self.profile in (*CATALOG_PROFILES, *ONLINE_PROFILES, *BROWSER_PODCAST_PROFILES, *HABIT_WEATHER_PROFILES, *FULL_SUITE_PROFILES):
                report["normalization"] = self.normalize_catalog_environment()
            verifier = self.verify_public_baseline if verification_level == "full" else self.verify_runtime_ready
            report["verification"] = verifier(output / "verification")
            if not isinstance(report["verification"], dict) or report["verification"].get("passed") is not True:
                raise SnapshotError("Restoration verifier did not return successful evidence")
            if self.sessions():
                raise SnapshotError("Verification left an Appium session active")
            report.update(passed=True, status="ok")
        except Exception as exc:
            report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        report.update(finished_at=_now(), operations=self.operations)
        _write(output / "result.json", report)
        return report

    def incident_business_counts(self, kind):
        """Retain nonempty business counts without names, content or credentials."""
        if kind == "vlc":
            # API 31 SQLite cannot parse VLC schema-38 UPDATE ... FROM triggers.
            # Use the same stable DB/WAL copy and host read-only parser as the
            # baseline verifier, while accepting nonempty interrupted state.
            from resumebench.environments.catalog_verification import read_vlc_catalog_snapshot
            value = read_vlc_catalog_snapshot(self)
            counts = value.get("counts", {})
            if (value.get("status") != "ok" or value.get("schema_version") != 38
                    or set(counts) != {"Playlist", "PlaylistMediaRelation", "Media", "File"}
                    or any(type(number) is not int or number < 0 for number in counts.values())):
                raise SnapshotError("VLC incident inventory is incomplete")
            return {"status": "ok", "package": "org.videolan.vlc", "scope": "business_table_counts_only",
                    "schema_version": 38, "consistency": value["consistency"], "counts": counts,
                    "database_copy": value["database_copy"], "complete_business_evidence": False}
        specifications = {
            "gallery": ("org.fossify.gallery", "/data/user/0/org.fossify.gallery/databases/gallery.db", ("media", "favorites")),
        }
        if kind not in specifications:
            raise SnapshotError("Unsupported incident inventory")
        package, database, tables = specifications[kind]
        statements = ["PRAGMA query_only=ON;", "BEGIN;"]
        statements += [f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";" for table in tables]
        statements += ["SELECT 'END|INCIDENT';", "COMMIT;"]
        payload = self.shell("su", "0", "/system/bin/sqlite3", "-readonly", "-bail", database,
                             "\n".join(statements), timeout=30)
        lines = payload.splitlines()
        if len(lines) != len(tables) + 1 or lines[-1] != "END|INCIDENT":
            raise SnapshotError("Incomplete incident database inventory")
        counts = {}
        for table, line in zip(tables, lines[:-1]):
            fields = line.split("|")
            if len(fields) != 3 or fields[:2] != ["TABLE", table] or not re.fullmatch(r"0|[1-9][0-9]{0,18}", fields[2]):
                raise SnapshotError("Malformed incident database counts")
            counts[table] = int(fields[2])
        return {"status": "ok", "package": package, "scope": "business_table_counts_only",
                "consistency": "single_sqlite_read_transaction", "counts": counts,
                "complete_business_evidence": False}

    def incident_shared_storage(self):
        """Count shared-root entries without following links or reading file bodies."""
        script = r'''set -eu
[ "$(readlink -f /sdcard)" = /storage/emulated/0 ]
rb_mounted=0
while read -r rb_source rb_mount rb_type rb_options rb_rest; do
    case "$rb_mount:$rb_type" in
        /storage/emulated:fuse|/storage/emulated/0:fuse|/storage/emulated:sdcardfs|/storage/emulated/0:sdcardfs) rb_mounted=1 ;;
    esac
done < /proc/mounts
[ "$rb_mounted" = 1 ]
[ -d /sdcard ] && [ -r /sdcard ] && [ -x /sdcard ]
ls -A /sdcard > /dev/null
[ ! -L /sdcard/ResumeBench ]
if [ ! -e /sdcard/ResumeBench ]; then
    printf 'RB_INCIDENT_STORAGE:absent\n'
    exit 0
fi
[ -d /sdcard/ResumeBench ] && [ -r /sdcard/ResumeBench ] && [ -x /sdcard/ResumeBench ]
ls -A /sdcard/ResumeBench > /dev/null
rb_count=0
for rb_item in /sdcard/ResumeBench/* /sdcard/ResumeBench/.[!.]* /sdcard/ResumeBench/..?*; do
    if [ -e "$rb_item" ] || [ -L "$rb_item" ]; then rb_count=$((rb_count + 1)); fi
done
printf 'RB_INCIDENT_STORAGE:entries:%s\n' "$rb_count"
'''
        payload = self.shell("sh", "-c", script, timeout=30)
        result = {"status": "ok", "scope": "shared_root_top_level_count_only", "root": "/sdcard/ResumeBench",
                  "complete_business_evidence": False}
        if payload == "RB_INCIDENT_STORAGE:absent":
            return {**result, "state": "absent", "entries": 0}
        match = re.fullmatch(r"RB_INCIDENT_STORAGE:entries:(0|[1-9][0-9]*)", payload)
        if not match:
            raise SnapshotError("Shared incident storage evidence is unavailable or malformed")
        return {**result, "state": "present", "entries": int(match.group(1))}

    def capture_evidence(self, output_dir):
        """Best-effort reads only; no activation, cleanup, snapshot or reset."""
        from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot
        output = Path(output_dir).resolve(); output.mkdir(parents=True, exist_ok=False)
        report = {"scope": "pre_reset_incident_evidence", "baseline_id": self.manifest["baseline_id"],
                  "device_serial": self.serial, "model_calls": 0, "started_at": _now(), "evidence": {}, "errors": {}}
        try:
            shot = self.adb("exec-out", "screencap", "-p", timeout=20).stdout
            if not isinstance(shot, bytes) or not shot.startswith(b"\x89PNG\r\n\x1a\n"):
                raise SnapshotError("No valid screenshot returned")
        except Exception as exc:
            report["errors"]["screenshot"] = {"type": type(exc).__name__, "message": str(exc)}
        else:
            (output / "screen.png").write_bytes(shot)
            report["evidence"]["screenshot"] = str(output / "screen.png")
        if self.profile in FULL_SUITE_PROFILES:
            # Incident capture can precede recovery of an interrupted prior
            # trial; the next requested task is not evidence of its app owner.
            report.update(passed=False, status="partial", finished_at=_now(),
                          all_attempted_reads_succeeded=not report["errors"])
            report["coverage"] = {"profile": self.profile, "complete": False,
                "scope": "screenshot_only_not_full_suite_business_state"}
            _write(output / "result.json", report)
            return report
        if self.profile in HABIT_WEATHER_PROFILES:
            from resumebench.environments.habit_weather_verification import read_business_inventory
            try:
                inventory = read_business_inventory(self)
                _write(output / "habit-weather-inventory.json", inventory)
                report["evidence"]["business_inventory"] = str(output / "habit-weather-inventory.json")
            except Exception as exc:
                report["errors"]["business_inventory"] = {"type": type(exc).__name__, "message": str(exc)}
            report.update(passed=False, status="partial", finished_at=_now(),
                          all_attempted_reads_succeeded=not report["errors"])
            report["coverage"] = {"profile": self.profile, "complete": False,
                "scope": "habit_records_and_weather_location_preferences_not_complete_app_or_remote_state"}
            _write(output / "result.json", report)
            return report
        if self.profile in READING_TRANSLATION_PROFILES:
            # Until an inventory is captured, a screenshot is partial incident
            # evidence. Never read unrelated pilot/catalog app data.
            report.update(passed=False, status="partial", finished_at=_now(),
                          all_attempted_reads_succeeded=not report["errors"])
            report["coverage"] = {"profile": self.profile, "complete": False,
                                  "scope": "screenshot_only_not_reading_translation_business_state"}
            _write(output / "result.json", report)
            return report
        if self.profile in BROWSER_PODCAST_PROFILES:
            from resumebench.environments.browser_podcast_verification import read_business_inventory
            try:
                evidence = read_business_inventory(self)
                _write(output / "browser-podcast-inventory.json", evidence)
                report["evidence"]["business_inventory"] = str(output / "browser-podcast-inventory.json")
            except Exception as exc:
                report["errors"]["business_inventory"] = {"type": type(exc).__name__, "message": str(exc)}
            report.update(passed=False, status="partial", finished_at=_now(),
                          all_attempted_reads_succeeded=not report["errors"])
            report["coverage"] = {"profile": self.profile, "complete": False,
                "scope": "bookmark_inventory_and_podcast_public_baseline_counts_not_complete_app_state"}
            _write(output / "result.json", report)
            return report
        if self.profile in ONLINE_PROFILES:
            # These guest navigation tasks have no owned business inventory.
            # Do not inspect unrelated contacts/files from other app profiles.
            report.update(passed=not report["errors"],
                          status="partial" if report["errors"] else "ok", finished_at=_now())
            report["coverage"] = {"profile": self.profile, "complete": False,
                                  "scope": "screenshot_only_remote_state_not_captured"}
            _write(output / "result.json", report)
            return report
        readers = [("contacts", lambda: read_contacts_snapshot(self.adb_path, self.serial, deadline=time.monotonic() + 30)),
                   ("markor", self.markor_files)]
        if self.profile in CATALOG_PROFILES:
            from resumebench.evaluation.apps.calendar_provider import read_calendar_snapshot
            from resumebench.evaluation.apps.tasks_evidence import read_tasks_snapshot
            from resumebench.evaluation.apps.wikipedia_evidence import read_wikipedia_snapshot
            readers += [
                ("calendar", lambda: read_calendar_snapshot(self.adb_path, self.serial, deadline=time.monotonic() + 30)),
                ("tasks", lambda: read_tasks_snapshot(self.adb_path, self.serial, deadline=time.monotonic() + 30)),
                ("wikipedia", lambda: read_wikipedia_snapshot(self.adb_path, self.serial, 2026, deadline=time.monotonic() + 30)),
                ("gallery", lambda: self.incident_business_counts("gallery")),
                ("vlc", lambda: self.incident_business_counts("vlc")),
                ("shared_storage", self.incident_shared_storage),
            ]
        for key, reader in readers:
            try:
                evidence = reader()
            except Exception as exc:
                report["errors"][key] = {"type": type(exc).__name__, "message": str(exc)}
            else:
                _write(output / (key + ".json"), evidence)
                report["evidence"][key] = str(output / (key + ".json"))
                if not isinstance(evidence, dict) or evidence.get("status") not in {"ok", "absent"}:
                    report["errors"][key] = {"type": "EvidenceUnavailable", "message": "Reader returned unavailable evidence; see retained JSON"}
        report.update(passed=not report["errors"], status="partial" if report["errors"] else "ok", finished_at=_now())
        if self.profile in CATALOG_PROFILES:
            package_sources = {"com.android.contacts": "contacts", "com.google.android.calendar": "calendar",
                               "org.tasks": "tasks", "org.wikipedia": "wikipedia"}
            available = set(report["evidence"]) - set(report["errors"])
            complete = [package for package, source in package_sources.items() if source in available]
            partial = [package for package, source in (("net.gsantner.markor", "markor"),
                       ("org.fossify.gallery", "gallery"), ("org.videolan.vlc", "vlc"),
                       ("org.fossify.filemanager", "shared_storage")) if source in available]
            report["coverage"] = {"profile": self.profile, "complete": False,
                "scope": "best_effort_business_inventories_not_complete_app_state",
                "business_inventory_packages": complete, "partial_inventory_packages": partial,
                "missing_inventory_packages": sorted(set(self.profile_contract["app_versions"]) - set(complete) - set(partial)),
                "limitations": ["Maps route/preferences and Clock alarm inventory are not captured.",
                                "Gallery/VLC include counts only; Markor covers task 2013 only; shared storage has top-level counts only.",
                                "Read errors and unavailable evidence remain unknown; incident capture is not a task score."]}
            report.update(passed=False, status="partial", all_attempted_reads_succeeded=not report["errors"])
        _write(output / "result.json", report)
        return report


def create_baseline(*, device, baseline_id, snapshot_name, output, avd_dir, adb_path, appium_url,
                    emulator_binary, timeout=180, transport=None, http=None, device_factory=None, lock_fd=None,
                    profile="pilot_v1"):
    """Publish a new baseline after verification; never overwrite named state."""
    contract = profile_contract(profile)
    _name(baseline_id, "baseline ID"); _name(snapshot_name, "snapshot name")
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise BaselineError("Baseline manifest already exists; choose a new immutable version")
    avd_dir = Path(avd_dir).resolve()
    if (avd_dir / "snapshots" / snapshot_name).exists():
        raise BaselineError("Named snapshot already exists; overwriting is forbidden")
    evidence = output.parent / (output.stem + ".creation")
    evidence.mkdir(parents=True, exist_ok=False)
    controller = _Controller(serial=device, adb_path=adb_path, appium_url=appium_url, avd_dir=avd_dir,
        emulator_binary=Path(emulator_binary).resolve(), timeout=timeout, transport=transport, http=http,
        device_factory=device_factory, lock_fd=lock_fd, profile=profile)
    receipt = {"scope": "baseline_creation_not_agent_evaluation", "passed": False, "model_calls": 0, "started_at": _now()}
    try:
        identity = controller.identity()
        listing = controller.console("avd", "snapshot", "list")
        if re.search(r"(?<![A-Za-z0-9_.-])" + re.escape(snapshot_name) + r"(?![A-Za-z0-9_.-])", listing):
            raise BaselineError("Emulator already has a snapshot with this name")
        controller.close_sessions()
        if profile in (*CATALOG_PROFILES, *ONLINE_PROFILES, *BROWSER_PODCAST_PROFILES, *HABIT_WEATHER_PROFILES, *FULL_SUITE_PROFILES):
            receipt["normalization"] = controller.normalize_catalog_environment()
        receipt["verification"] = controller.verify_public_baseline(evidence / "verification")
        if controller.sessions():
            raise SnapshotError("Verification session remains open; refusing to save it in the baseline")
        if (avd_dir / "snapshots" / snapshot_name).exists():
            raise BaselineError("Snapshot appeared during verification; refuse overwrite")
        receipt["save_response"] = controller.console("avd", "snapshot", "save", snapshot_name)
        files = snapshot_payloads(avd_dir, snapshot_name)
        manifest = {**contract, "backend": "android_emulator_snapshot", "baseline_id": baseline_id,
            "device_serial": device, "avd_name": identity["avd_name"], "snapshot_name": snapshot_name,
            "avd_dir": str(avd_dir),
            "emulator_binary": str(Path(emulator_binary).resolve()), "created_at": _now(),
            "dedicated_for_resumebench": True, "identity": identity, "snapshot_files": files,
            "integrity_scope": INTEGRITY_SCOPE, "creation_evidence": str(evidence)}
        manifest = write_baseline(output, manifest)
        receipt.update(passed=True, baseline_manifest=str(output), baseline_id=baseline_id)
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        receipt.update(finished_at=_now(), operations=controller.operations)
        _write(evidence / "result.json", receipt)
    return manifest
