"""Checked Android I/O for ResumeBench, independent of the legacy executor.

Deadlines are absolute ``time.monotonic()`` values. This module does not connect
to ADB, read credentials, or import an agent until a caller requests an action.
"""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET

from .keycodes import KEYEVENTS as _KEYEVENTS, normalize_key


class DeviceError(RuntimeError):
    """A device operation failed, including a timeout or unusable observation."""


_PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")
_METADATA = {"target", "thought", "reason", "meaning"}


def _number(value, name, *, positive=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a finite number")
    if not math.isfinite(value) or value < 0 or (positive and value == 0):
        raise ValueError(f"{name} must be finite and {'positive' if positive else 'nonnegative'}")
    return value


def validate_action(action: dict, width: int, height: int, allow_done=False) -> dict:
    """Validate the entire action before any device mutation and normalize aliases.

    Device-specific execution fields are strict; optional descriptive strings
    are retained for agent history. Script check fields belong to the runner.
    Text is printable ASCII; literal ``%s`` is rejected because Android's input
    command would silently translate that sequence into a space.
    """
    for name, value in (("width", width), ("height", height)):
        if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
            raise ValueError(f"{name} must be a positive integer")
    if not isinstance(action, dict) or not isinstance(action.get("action"), str):
        raise ValueError("Action must be an object with a string action field")
    kind = action["action"].strip().lower()
    kind = {"click": "tap", "input": "text", "type": "text"}.get(kind, kind)
    fields = {
        "tap": {"coords"}, "text": {"coords", "input_text"},
        "replace_text": {"coords", "input_text"}, "save_screenshot": {"coords"},
        "type_and_enter": {"coords", "input_text"},
        "append_text": {"coords", "input_text"},
        "double_tap": {"coords", "interval_ms"},
        "swipe": {"coords", "duration_ms"}, "back": {"coords"},
        "drag": {"coords", "duration_ms", "hold_ms"},
        "long_press": {"coords", "duration_ms"}, "keyevent": {"coords", "key"},
        "home": {"coords"}, "wait": {"coords", "seconds"},
        "launch_app": {"coords", "package"},
        "close_app": {"coords", "package"},
    }
    if allow_done:
        fields["done"] = {"coords"}
        fields["fail"] = {"coords"}
    if kind not in fields:
        raise ValueError(f"Unsupported action: {kind}")
    extra = set(action) - fields[kind] - _METADATA - {"action", "wait_seconds"}
    if extra:
        raise ValueError(f"Unexpected fields for {kind}: {sorted(extra)}")
    result = {"action": kind}
    for key in _METADATA & action.keys():
        if not isinstance(action[key], str):
            raise ValueError(f"{key} must be a string")
        result[key] = action[key]
    result["wait_seconds"] = _number(action.get("wait_seconds", 0), "wait_seconds")
    coords = action.get("coords", [])
    count = {"tap": 2, "double_tap": 2, "long_press": 2, "swipe": 4, "drag": 4}.get(kind, 0)
    if kind == "text" and coords:
        count = 2
    if not isinstance(coords, (list, tuple)) or len(coords) != count:
        raise ValueError(f"{kind} requires {count} coordinates")
    for index, value in enumerate(coords):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("Coordinates must be integers")
        bound = width if index % 2 == 0 else height
        if not 0 <= value < bound:
            raise ValueError(f"Coordinate {index} is outside the {width}x{height} display")
    result["coords"] = list(coords)
    if kind in {"replace_text", "type_and_enter", "append_text"}:
        if not isinstance(action.get("input_text"), str):
            raise ValueError(f"{kind} requires string input_text")
        result["input_text"] = action["input_text"]
    elif kind == "text":
        text = action.get("input_text")
        if not isinstance(text, str) or not text:
            raise ValueError("text requires nonempty input_text")
        if any(not 32 <= ord(char) <= 126 for char in text):
            raise ValueError("ADB text supports printable ASCII only; Unicode requires another input backend")
        if "%s" in text:
            raise ValueError("Literal %s is unsupported by Android input text")
        result["input_text"] = text
    elif kind in ("swipe", "long_press", "drag"):
        default_duration = {"long_press": 1000, "swipe": 500, "drag": 600}[kind]
        duration = _number(action.get("duration_ms", default_duration), "duration_ms", positive=True)
        if not isinstance(duration, int):
            raise ValueError("duration_ms must be a positive integer")
        result["duration_ms"] = duration
        if kind == "drag":
            hold = action.get("hold_ms", 600)
            if type(hold) is not int or not 0 <= hold <= 60_000 or duration > 60_000:
                raise ValueError("drag duration_ms must be 1..60000 and hold_ms must be 0..60000 integers")
            if result["coords"][:2] == result["coords"][2:]:
                raise ValueError("drag requires distinct start and end points")
            result["hold_ms"] = hold
    elif kind == "double_tap":
        interval = action.get("interval_ms", 100)
        if type(interval) is not int or not 1 <= interval <= 1000:
            raise ValueError("double_tap interval_ms must be an integer from 1 to 1000")
        result["interval_ms"] = interval
    elif kind == "keyevent":
        result["key"] = normalize_key(action.get("key"))
    elif kind == "wait":
        result["seconds"] = _number(action.get("seconds", 1), "seconds", positive=True)
    elif kind in ("launch_app", "close_app"):
        package = action.get("package")
        if not isinstance(package, str) or not _PACKAGE.fullmatch(package):
            raise ValueError(f"{kind} requires a valid dotted package name")
        result["package"] = package
    return result


def _now():
    return datetime.now(timezone.utc).isoformat()


class AndroidDevice:
    """One explicit ADB target, with bounded operations and evidence capture.

    ``event_callback`` receives a single JSON-serializable event dictionary.
    The runner owns actor attribution; this backend never labels an event as an
    agent or takeover action. ADB shell arguments are also quoted for Android's
    remote shell, not merely protected from the host shell.
    """

    COMMAND_TIMEOUT_SECONDS = 30.0
    DEFAULT_OPERATION_SECONDS = 90.0
    TEXT_FOCUS_SECONDS = 0.5

    def __init__(self, serial, adb_path="adb", width=1080, height=2400, event_callback=None):
        if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
            raise ValueError("An explicit device serial without whitespace is required")
        if not isinstance(adb_path, (str, Path)) or not str(adb_path):
            raise ValueError("adb_path must be a nonempty path")
        validate_action({"action": "wait"}, width, height)
        self.serial, self.adb_path = serial, str(adb_path)
        self.width, self.height = width, height
        self.event_callback = event_callback

    def _emit(self, event, **details):
        if self.event_callback:
            self.event_callback({"event": event, "at": _now(), **details})

    def _deadline(self, deadline):
        if deadline is None:
            return time.monotonic() + self.DEFAULT_OPERATION_SECONDS
        if isinstance(deadline, bool) or not isinstance(deadline, (int, float)) or not math.isfinite(deadline):
            raise ValueError("deadline must be a finite absolute monotonic timestamp")
        self._remaining(deadline)
        return deadline

    @staticmethod
    def _remaining(deadline):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise DeviceError("Device operation deadline exceeded")
        return remaining

    def _adb(self, *args, deadline):
        timeout = min(self.COMMAND_TIMEOUT_SECONDS, self._remaining(deadline))
        argv = [self.adb_path, "-s", self.serial, *map(str, args)]
        started = time.monotonic()
        try:
            proc = subprocess.run(argv, capture_output=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired as exc:
            self._emit("adb_command", argv=argv, success=False, timeout_seconds=timeout,
                       elapsed_seconds=time.monotonic() - started)
            raise DeviceError(f"ADB command timed out after {timeout:.3f}s") from exc
        except OSError as exc:
            self._emit("adb_command", argv=argv, success=False, error=str(exc))
            raise DeviceError(f"Cannot execute ADB: {exc}") from exc
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        reported_error = re.search(r"(?im)(?:^\s*(?:error\b|adb:\s*error\b)|\b(?:Security|IllegalArgument|Runtime)Exception\b)", stderr)
        self._emit("adb_command", argv=argv, returncode=proc.returncode,
                   success=proc.returncode == 0 and not bool(reported_error),
                   elapsed_seconds=time.monotonic() - started,
                   **({"stderr": stderr} if proc.returncode or reported_error else {}))
        if proc.returncode:
            raise DeviceError(f"ADB exited with status {proc.returncode}: {stderr[:1000]}")
        # Some Android shell utilities print an exception but return zero.
        if reported_error:
            raise DeviceError(f"Android shell reported an error: {stderr[:1000]}")
        self._remaining(deadline)
        return proc.stdout  # Empty stdout is normal for successful input commands.

    def _shell(self, *args, deadline):
        return self._adb("shell", shlex.join([str(arg) for arg in args]), deadline=deadline)

    def _wait(self, seconds, deadline):
        if seconds > self._remaining(deadline):
            raise DeviceError("Remaining deadline is too short for the requested wait")
        if seconds:
            time.sleep(seconds)
        self._remaining(deadline)

    def execute(self, action: dict, *, deadline=None) -> dict:
        action = validate_action(action, self.width, self.height)
        deadline = self._deadline(deadline)
        started = time.monotonic()
        kind, coords = action["action"], action["coords"]
        minimum_seconds = action["wait_seconds"]
        if kind == "wait":
            minimum_seconds += action["seconds"]
        elif kind in ("swipe", "long_press"):
            minimum_seconds += action["duration_ms"] / 1000
        elif kind == "drag":
            minimum_seconds += (action["duration_ms"] + action["hold_ms"]) / 1000
        elif kind == "double_tap":
            minimum_seconds += (action["interval_ms"] + 100) / 1000
        elif kind == "text" and coords:
            minimum_seconds += self.TEXT_FOCUS_SECONDS
        if minimum_seconds > self._remaining(deadline):
            raise DeviceError("Remaining deadline is too short for this action and its wait")
        if kind == "tap":
            self._shell("input", "tap", *coords, deadline=deadline)
        elif kind == "double_tap":
            self._execute_double_tap(action, deadline)
        elif kind == "text":
            if coords:
                self._shell("input", "tap", *coords, deadline=deadline)
                # Focus and IME activation are asynchronous on Android.
                self._wait(self.TEXT_FOCUS_SECONDS, deadline)
            self._shell("input", "text", action["input_text"].replace(" ", "%s"), deadline=deadline)
        elif kind == "replace_text":
            self._execute_replace_text(action, deadline)
        elif kind == "type_and_enter":
            self._execute_type_and_enter(action, deadline)
        elif kind == "append_text":
            self._execute_append_text(action, deadline)
        elif kind == "save_screenshot":
            remote = f"/sdcard/DCIM/Camera/resumebench_{uuid.uuid4().hex}.png"
            self._shell("mkdir", "-p", "/sdcard/DCIM/Camera", deadline=deadline)
            self._shell("screencap", "-p", remote, deadline=deadline)
            self._shell("am", "broadcast", "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE",
                        "-d", "file://" + remote, deadline=deadline)
        elif kind in ("swipe", "long_press"):
            if action["duration_ms"] / 1000 > min(self.COMMAND_TIMEOUT_SECONDS, self._remaining(deadline)):
                raise DeviceError(f"Remaining deadline is too short for the requested {kind}")
            swipe_coords = coords + coords if kind == "long_press" else coords
            self._shell("input", "swipe", *swipe_coords, action["duration_ms"], deadline=deadline)
        elif kind == "drag":
            self._execute_drag(action, deadline)
        elif kind == "keyevent":
            self._shell("input", "keyevent", _KEYEVENTS[action["key"]], deadline=deadline)
        elif kind in ("back", "home"):
            self._shell("input", "keyevent", "KEYCODE_BACK" if kind == "back" else "KEYCODE_HOME", deadline=deadline)
        elif kind == "wait":
            self._wait(action["seconds"], deadline)
        elif kind == "close_app":
            output = self._shell("am", "force-stop", action["package"], deadline=deadline).decode("utf-8", errors="replace")
            if re.search(r"(?im)^\s*(?:error\b|exception\b|failure\b)", output):
                raise DeviceError(f"App close failed: {output[:1000]}")
        elif kind == "launch_app":
            output = self._shell("cmd", "package", "resolve-activity", "--brief", "-a",
                                 "android.intent.action.MAIN", "-c", "android.intent.category.LAUNCHER",
                                 action["package"], deadline=deadline).decode("utf-8", errors="replace")
            components = [line.strip() for line in output.splitlines()
                          if re.fullmatch(r"[A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+", line.strip())]
            if len(components) != 1 or not components[0].startswith(action["package"] + "/"):
                raise DeviceError(f"Cannot resolve launcher activity for {action['package']}")
            output = self._shell("am", "start", "-W", "-n", components[0], deadline=deadline).decode("utf-8", errors="replace")
            if re.search(r"(?im)^\s*(?:error\b|exception\b|failure\b)", output):
                raise DeviceError(f"App launch failed: {output[:1000]}")
            if not re.search(r"(?im)^\s*Status:\s*ok\s*$", output):
                raise DeviceError("App launch did not report Status: ok")
        self._wait(action["wait_seconds"], deadline)
        result = {"success": True, "action": action, "elapsed_seconds": time.monotonic() - started}
        self._emit("device_action", **result)
        return result

    def _execute_append_text(self, action, deadline):
        if action["input_text"]:
            raise DeviceError("append_text requires the Appium backend")

    def _execute_type_and_enter(self, action, deadline):
        if action["input_text"]:
            raise DeviceError("type_and_enter requires the Appium backend focused-element input")

    def _execute_replace_text(self, action, deadline):
        raise DeviceError("replace_text requires the Appium backend focused-element input")

    def _execute_double_tap(self, action, deadline):
        # Separate ADB input processes cannot guarantee the inter-tap timing.
        raise DeviceError("double_tap requires the Appium backend's timed pointer action")

    def _execute_drag(self, action, deadline):
        # A stationary long_press followed by swipe lifts the finger between
        # actions. Only the Appium backend provides our continuous touch path.
        raise DeviceError("drag requires the Appium backend's continuous pointer action")

    def capture(self, directory: Path, *, deadline=None) -> dict:
        deadline = self._deadline(deadline)
        directory = Path(directory).resolve()
        started, monotonic_start = _now(), time.monotonic()
        remote = f"/sdcard/resumebench_{uuid.uuid4().hex}.xml"
        remote_attempted = False
        original_error = None
        try:
            directory.mkdir(parents=True, exist_ok=False)
            screenshot = self._adb("exec-out", "screencap", "-p", deadline=deadline)
            from PIL import Image
            with Image.open(BytesIO(screenshot)) as image:
                if image.format != "PNG" or image.size != (self.width, self.height):
                    raise DeviceError(f"Screenshot must be PNG at {self.width}x{self.height}")
                image.verify()
            (directory / "screen.png").write_bytes(screenshot)
            remote_attempted = True
            dump = self._shell("uiautomator", "dump", remote, deadline=deadline).decode("utf-8", errors="replace")
            if "dumped to" not in dump.lower():
                raise DeviceError(f"UI dump did not report success: {dump[:500]}")
            xml = self._adb("exec-out", "cat", remote, deadline=deadline).decode("utf-8")
            root = ET.fromstring(xml)
            if root.tag != "hierarchy" or next(root.iter("node"), None) is None:
                raise DeviceError("UI dump is not a populated Android hierarchy")
            (directory / "ui.xml").write_text(xml, encoding="utf-8")
            activity_dump = self._shell("dumpsys", "activity", "activities", deadline=deadline).decode("utf-8", errors="replace")
            activity = [line.strip() for line in activity_dump.splitlines()
                        if ("mResumedActivity:" in line or "topResumedActivity=" in line)
                        and re.search(r"[A-Za-z0-9_.]+/[A-Za-z0-9_.$]+", line)]
            if not activity:
                raise DeviceError("No resumed activity found in device observation")
            state = {"xml": xml, "activity": activity, "screenshot": str(directory / "screen.png"),
                     "directory": str(directory), "width": self.width, "height": self.height,
                     "serial": self.serial, "capture_started": started, "capture_finished": _now(),
                     "elapsed_seconds": time.monotonic() - monotonic_start}
        except Exception as exc:
            original_error = exc
            if isinstance(exc, DeviceError):
                raise
            raise DeviceError(f"Observation capture failed: {exc}") from exc
        finally:
            if remote_attempted:
                if deadline <= time.monotonic():
                    self._emit("capture_cleanup_skipped", remote_path=remote, reason="deadline_exceeded")
                else:
                    try:
                        self._shell("rm", "-f", remote, deadline=deadline)
                    except DeviceError as exc:
                        if original_error is None:
                            raise
                        self._emit("capture_cleanup_failed", remote_path=remote, error=str(exc))
        self._remaining(deadline)
        state["capture_finished"] = _now()
        state["elapsed_seconds"] = time.monotonic() - monotonic_start
        try:
            (directory / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            raise DeviceError(f"Cannot save observation metadata: {exc}") from exc
        self._remaining(deadline)
        self._emit("device_capture", directory=str(directory), elapsed_seconds=time.monotonic() - monotonic_start)
        return state

    def preflight(self, task: dict, *, deadline=None) -> dict:
        """Read and verify the configured environment; never reset or launch apps."""
        deadline = self._deadline(deadline)
        environment = task.get("environment", {})
        package = task.get("app")
        if not isinstance(package, str) or not _PACKAGE.fullmatch(package):
            raise ValueError("Task app must be a valid dotted package name")

        def shell(*args):
            return self._shell(*args, deadline=deadline).decode("utf-8", errors="replace").strip()

        if self._adb("get-state", deadline=deadline).decode().strip() != "device":
            raise DeviceError("ADB target is not in the device state")
        size_text = shell("wm", "size")
        sizes = re.findall(r"(?:Physical|Override) size:\s*(\d+)x(\d+)", size_text)
        density_text = shell("wm", "density")
        densities = re.findall(r"(?:Physical|Override) density:\s*(\d+)", density_text)
        if not sizes or not densities:
            raise DeviceError("Cannot read device display size or density")
        width, height = map(int, sizes[-1])
        display_dump = shell("dumpsys", "input")
        rotations = re.findall(r"SurfaceOrientation:\s*([0-3])\b", display_dump)
        if not rotations:
            raise DeviceError("Cannot read current display orientation")
        rotation = int(rotations[0])
        if rotation in (1, 3):
            width, height = height, width
        sdk_text = shell("getprop", "ro.build.version.sdk")
        if not sdk_text.isdigit():
            raise DeviceError("Cannot read Android API version")
        locales = shell("settings", "get", "system", "system_locales")
        if locales in ("", "null", "undefined"):
            locales = shell("getprop", "persist.sys.locale")
        if not locales:
            locales = shell("getprop", "ro.product.locale")
        locale = locales.split(",")[0].replace("_", "-")
        package_dump = shell("dumpsys", "package", package)
        versions = re.findall(r"(?m)^\s*versionName=([^\s]+)", package_dump)
        if not versions:
            raise DeviceError(f"Cannot read installed app version for {package}")
        observed = {"serial": self.serial, "app": package, "android_api": int(sdk_text),
                    "app_version": versions[0], "width": width, "height": height,
                    "density": int(densities[-1]), "locale": locale,
                    "orientation": "portrait" if height >= width else "landscape",
                    "rotation": rotation, "at": _now()}
        if "timezone" in environment:
            observed["timezone"] = shell("getprop", "persist.sys.timezone")
        for dimension in ("width", "height"):
            if dimension in environment and environment[dimension] != getattr(self, dimension):
                raise DeviceError(f"Device configuration and task disagree on {dimension}")
        expected = {**environment, "width": self.width, "height": self.height}
        for key in ("android_api", "app_version", "width", "height", "density", "locale", "orientation", "timezone"):
            if key in expected and observed[key] != expected[key]:
                raise DeviceError(f"Environment mismatch for {key}: expected {expected[key]!r}, observed {observed[key]!r}")
        if environment.get("location") is not None:
            location = environment["location"]
            dump = shell("dumpsys", "location")
            records = re.findall(r"last location=Location\[(gps|fused)\s+(-?\d+(?:\.\d+)?),\s*(-?\d+(?:\.\d+)?)", dump)
            if not records:
                raise DeviceError("No GPS/fused last-location evidence available")
            observed["location"] = []
            for provider, lat, lon in records:
                latitude, longitude = float(lat), float(lon)
                if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                    raise DeviceError("Invalid GPS/fused coordinates in device evidence")
                distance = _distance_m(latitude, longitude, location["latitude"], location["longitude"])
                observed["location"].append({"provider": provider, "latitude": latitude,
                                              "longitude": longitude, "distance_m": distance})
                if distance > location["tolerance_m"]:
                    raise DeviceError(f"{provider} location is {distance:.1f}m from the configured task location")
        self._emit("device_preflight", environment=observed)
        return observed


def _distance_m(latitude, longitude, target_latitude, target_longitude):
    lat1, lat2 = math.radians(latitude), math.radians(target_latitude)
    delta_lat, delta_lon = lat2 - lat1, math.radians(target_longitude - longitude)
    value = math.sin(delta_lat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(delta_lon / 2) ** 2
    return 6_371_000 * 2 * math.asin(min(1, math.sqrt(value)))
