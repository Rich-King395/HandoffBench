"""Appium UiAutomator2 observations and private, selector-based user actions.

The evaluated Agent still uses ``AndroidDevice.execute``. Only takeover flows
call ``execute_control``; this module never calls an Agent or guesses a target.
Appium is imported and connected lazily, so offline validation needs neither an
installed client nor a running server. A single session owns UI instrumentation;
do not mix its observations with ``adb shell uiautomator dump``.
"""
from __future__ import annotations

from io import BytesIO
import json
import math
from pathlib import Path
import re
import time
from urllib.parse import urlsplit
import xml.etree.ElementTree as ET

from resumebench.devices.android import AndroidDevice, DeviceError, _PACKAGE, _now, validate_action
from resumebench.devices.geometry import point_in_rect, validate_destination_anchor


class TargetUnavailableError(DeviceError):
    """No displayed, enabled element matched a selector."""


class TargetAmbiguousError(DeviceError):
    """More than one displayed, enabled element matched a selector."""


_STRATEGIES = {"id": "id", "accessibility_id": "accessibility id",
               "android_uiautomator": "-android uiautomator", "xpath": "xpath"}


def validate_selector(selector, *, depth=0):
    """Validate a concrete selector before contacting the device."""
    if not isinstance(selector, dict) or set(selector) - {"by", "value", "within"}:
        raise ValueError("Selector must contain by, value and optional within")
    if selector.get("by") not in _STRATEGIES:
        raise ValueError("Unsupported selector strategy")
    if not isinstance(selector.get("value"), str) or not selector["value"].strip():
        raise ValueError("Selector value must be a nonempty string")
    if depth > 8:
        raise ValueError("Selector nesting exceeds 8 levels")
    if "within" in selector:
        validate_selector(selector["within"], depth=depth + 1)
        if selector["by"] == "xpath" and not selector["value"].startswith("."):
            raise ValueError("A scoped XPath must be relative (start with '.')")
    return selector


def validate_control(action):
    """Private user actions intentionally have no coordinates or fixed sleeps."""
    if not isinstance(action, dict) or not isinstance(action.get("op"), str):
        raise ValueError("Control action requires op")
    fields = {"click": {"target"}, "long_click": {"target", "duration_ms"},
              "input": {"target", "text", "clear"},
              "replace_text": {"target", "text"},
              "swipe": {"target", "direction", "percent", "duration_ms"},
              "drag": {"target", "destination", "duration_ms", "hold_ms", "destination_anchor"},
              "back": set(), "home": set(), "hide_keyboard": set(),
              "activate_app": {"package"}}
    op = action["op"]
    if op not in fields or set(action) - fields[op] - {"op"}:
        raise ValueError("Unsupported fields in control action")
    if op in {"click", "long_click", "input", "replace_text", "swipe", "drag"}:
        validate_selector(action.get("target"))
    if op == "drag":
        validate_selector(action.get("destination"))
        if action["target"] == action["destination"]:
            raise ValueError("drag source and destination selectors must differ")
        if "destination_anchor" in action:
            validate_destination_anchor(action["destination_anchor"])
        validate_action({"action": "drag", "coords": [0, 0, 1, 1],
                         **{key: action[key] for key in ("duration_ms", "hold_ms") if key in action}}, 2, 2)
    if op == "long_click":
        duration = action.get("duration_ms", 600)
        if type(duration) is not int or not 0 < duration <= 60_000:
            raise ValueError("long_click duration_ms must be a positive integer no greater than 60000")
    if op == "input":
        if not isinstance(action.get("text"), str):
            raise ValueError("input requires text string")
        if "clear" in action and not isinstance(action["clear"], bool):
            raise ValueError("input clear must be boolean")
    if op == "replace_text" and (not isinstance(action.get("text"), str)
                                  or action["text"].endswith("\\n")):
        raise ValueError("replace_text requires text without an implicit Enter suffix")
    if op == "swipe":
        if action.get("direction") not in {"up", "down", "left", "right"}:
            raise ValueError("swipe requires a direction")
        percent = action.get("percent")
        if (isinstance(percent, bool) or not isinstance(percent, (int, float))
                or not math.isfinite(percent) or not 0 < percent <= 1):
            raise ValueError("swipe percent must be in (0, 1]")
        duration = action.get("duration_ms", 500)
        if type(duration) is not int or not 0 < duration <= 60_000:
            raise ValueError("swipe duration_ms must be a positive integer no greater than 60000")
    if op == "activate_app" and (not isinstance(action.get("package"), str)
                                  or not _PACKAGE.fullmatch(action["package"])):
        raise ValueError("activate_app requires a dotted package name")
    return action


def normalize_source(source):
    """Preserve attributes/tree while converting Appium class tags to <node>."""
    try:
        root = ET.fromstring(source)
    except (ET.ParseError, TypeError) as exc:
        raise DeviceError("Appium returned malformed UI XML") from exc
    if root.tag != "hierarchy" or not list(root):
        raise DeviceError("Appium UI source is not a populated Android hierarchy")
    for node in root.iter():
        if node is root:
            continue
        if node.tag != "node":
            node.attrib.setdefault("class", node.tag)
            node.tag = "node"
    return ET.tostring(root, encoding="unicode")


def _load_client():
    try:
        from appium import webdriver
        from appium.options.android import UiAutomator2Options
        from appium.webdriver.client_config import AppiumClientConfig
        from urllib3.util import Retry, Timeout
    except ImportError as exc:
        raise DeviceError("Appium client is unavailable; install requirements.txt in the active Python environment") from exc
    return webdriver, UiAutomator2Options, AppiumClientConfig, Retry, Timeout


class AppiumDevice(AndroidDevice):
    """A lazy, non-resetting UiAutomator2 session on an explicit ADB serial."""

    # A WebView lookup plus displayed/enabled checks can exceed two seconds.
    # One bounded window covers the entire scope chain, capped by the caller.
    SELECTOR_READY_SECONDS = 10.0
    SELECTOR_POLL_SECONDS = 0.1

    def __init__(self, serial, appium_url="http://127.0.0.1:4723", adb_path="adb",
                 width=1080, height=2400, event_callback=None, include_system_windows=False):
        if type(include_system_windows) is not bool:
            raise ValueError("include_system_windows must be a boolean")
        self.include_system_windows = include_system_windows
        super().__init__(serial, adb_path=adb_path, width=width, height=height,
                         event_callback=event_callback)
        parsed = urlsplit(appium_url) if isinstance(appium_url, str) else None
        if (not parsed or parsed.scheme not in {"http", "https"} or not parsed.hostname
                or parsed.username or parsed.password or parsed.query or parsed.fragment):
            raise ValueError("appium_url must be an HTTP(S) URL without credentials, query or fragment")
        self.appium_url = appium_url.rstrip("/")
        self._driver = None
        self._client_config = None
        self._timeout_class = None

    def _set_timeout(self, deadline, *, startup=False):
        budget = self._remaining(deadline)
        if not startup:
            budget = min(self.COMMAND_TIMEOUT_SECONDS, budget)
        # A total timeout also accounts for connection establishment. No retry is
        # allowed: a failed response does not prove a mutation was not applied.
        if self._client_config is not None:
            self._client_config.timeout = self._timeout_class(total=budget, connect=budget, read=budget)
        return budget

    def _rpc(self, name, operation, deadline, *, startup=False):
        budget = self._set_timeout(deadline, startup=startup)
        started = time.monotonic()
        try:
            result = operation()
            self._remaining(deadline)
        except Exception as exc:
            # Appium exception messages may contain entered text, server paths or
            # a remote stack. Event evidence needs only operation and error type.
            self._emit("appium_command", command=name, success=False,
                       error_type=type(exc).__name__, timeout_seconds=budget,
                       elapsed_seconds=time.monotonic() - started)
            if isinstance(exc, DeviceError):
                raise
            raise DeviceError(f"Appium {name} failed ({type(exc).__name__})") from exc
        self._emit("appium_command", command=name, success=True,
                   elapsed_seconds=time.monotonic() - started)
        return result

    def _connect(self, deadline):
        if self._driver is not None:
            return
        webdriver, options_class, config_class, retry_class, self._timeout_class = _load_client()
        caps = {"platformName": "Android", "appium:automationName": "UiAutomator2",
                "appium:udid": self.serial, "appium:noReset": True,
                "appium:fullReset": False, "appium:autoLaunch": False,
                "appium:forceAppLaunch": False, "appium:dontStopAppOnReset": True,
                "appium:shouldTerminateApp": False, "appium:skipUnlock": True,
                "appium:skipDeviceInitialization": True, "appium:skipLogcatCapture": True,
                "appium:newCommandTimeout": 600,
                "appium:settings[enableMultiWindows]": self.include_system_windows,
                "appium:settings[waitForIdleTimeout]": 0,
                "appium:settings[waitForSelectorTimeout]": 0}
        options = options_class().load_capabilities(caps)
        self._client_config = config_class(
            remote_server_addr=self.appium_url, direct_connection=False, keep_alive=False,
            timeout=self._remaining(deadline),
            init_args_for_pool_manager={"init_args_for_pool_manager": {
                "retries": retry_class(total=False, connect=False, read=False, redirect=0)}})
        def create_session():
            # Retain a successfully created session even if its response arrives
            # just after our deadline, so the caller's finally block can close it.
            self._driver = webdriver.Remote(options=options, client_config=self._client_config)
            return self._driver

        self._rpc("create_session", create_session, deadline, startup=True)
        self._rpc("implicit_wait", lambda: self._driver.implicitly_wait(0), deadline)
        self._emit("appium_session", session_id=self._driver.session_id,
                   server=self.appium_url, automation="UiAutomator2",
                   include_system_windows=self.include_system_windows)

    def _resolve(self, selector, deadline):
        """Wait briefly for a unique target, before issuing any mutation.

        XML capture and native element lookup can observe different frames of
        a dialog/IME transition. Only an empty eligible set warrants another
        read; ambiguity, stale elements and transport errors remain failures.
        The whole scoped selector shares one budget, including its parents.
        """
        ready_deadline = min(deadline, time.monotonic() + self.SELECTOR_READY_SECONDS)
        unavailable = None
        while True:
            self._remaining(deadline)
            if unavailable is not None and time.monotonic() >= ready_deadline:
                raise unavailable
            try:
                return self._resolve_once(selector, ready_deadline)
            except TargetUnavailableError as exc:
                self._remaining(deadline)
                remaining = ready_deadline - time.monotonic()
                if remaining <= 0:
                    raise
                unavailable = exc
                time.sleep(min(self.SELECTOR_POLL_SECONDS, remaining))

    def _resolve_once(self, selector, deadline):
        context = self._driver
        if "within" in selector:
            context = self._resolve_once(selector["within"], deadline)
        matches = self._rpc("find_elements", lambda: context.find_elements(
            by=_STRATEGIES[selector["by"]], value=selector["value"]), deadline)
        eligible = []
        eligible_ids = set()
        for element in matches:
            # UiAutomator2 can repeat the same remote element in one XPath
            # response. It is one target, even when wrapped twice by the SDK.
            # Only an already eligible, valid opaque ID may be coalesced;
            # distinct or missing identities retain the ambiguity guard.
            element_id = getattr(element, "id", None)
            valid_id = isinstance(element_id, str) and bool(element_id.strip())
            if valid_id and element_id in eligible_ids:
                continue
            if (self._rpc("element_displayed", element.is_displayed, deadline)
                    and self._rpc("element_enabled", element.is_enabled, deadline)):
                eligible.append(element)
                if valid_id:
                    eligible_ids.add(element_id)
                if len(eligible) > 1:
                    raise TargetAmbiguousError("Selector matched multiple displayed, enabled elements")
        if not eligible:
            raise TargetUnavailableError("Selector matched no displayed, enabled element")
        return eligible[0]

    def execute_control(self, action, *, deadline=None):
        """Execute exactly one declared private user action; never retry it."""
        validate_control(action)
        deadline = self._deadline(deadline)
        self._connect(deadline)
        started, op = time.monotonic(), action["op"]
        details = {}
        element = self._resolve(action["target"], deadline) if "target" in action else None
        if op == "click":
            self._rpc("element_click", element.click, deadline)
        elif op == "long_click":
            duration = action.get("duration_ms", 600)
            if duration / 1000 > min(self.COMMAND_TIMEOUT_SECONDS, self._remaining(deadline)):
                raise DeviceError("Remaining deadline is too short for the requested long_click duration")
            self._rpc("long_click_gesture", lambda: self._driver.execute_script(
                "mobile: longClickGesture", {"elementId": element.id, "duration": duration}), deadline)
        elif op == "input":
            if action.get("clear", False):
                self._rpc("element_clear", element.clear, deadline)
            if action["text"]:
                self._rpc("element_send_keys", lambda: element.send_keys(action["text"]), deadline)
        elif op == "replace_text":
            # One UiAutomator2 replacement keeps an existing optional row alive;
            # clearing first can remove that row before send_keys reaches it.
            self._rpc("replace_element_value", lambda: self._driver.execute_script(
                "mobile: replaceElementValue", {"elementId": element.id, "text": action["text"]}), deadline)
        elif op == "drag":
            destination = self._resolve(action["destination"], deadline)
            if element.id == destination.id:
                raise DeviceError("drag source and destination resolve to the same element")
            source_bounds = self._element_bounds(element, deadline)
            destination_bounds = self._element_bounds(destination, deadline)
            start = point_in_rect(source_bounds, [0.5, 0.5])
            if start == point_in_rect(destination_bounds, [0.5, 0.5]):
                raise DeviceError("drag source and destination centers must differ")
            anchor = action.get("destination_anchor", [0.5, 0.5])
            end = point_in_rect(destination_bounds, anchor)
            gesture = validate_action({"action": "drag", "coords": start + end,
                **{key: action[key] for key in ("duration_ms", "hold_ms") if key in action}},
                self.width, self.height)
            self._execute_drag(gesture, deadline)
            details = {"destination_element_id": destination.id, "coords": gesture["coords"],
                       "destination_anchor": list(anchor),
                       "hold_ms": gesture["hold_ms"], "duration_ms": gesture["duration_ms"]}
        elif op == "swipe":
            rect = self._rpc("element_rect", lambda: element.rect, deadline)
            if not isinstance(rect, dict) or any(
                    isinstance(rect.get(key), bool)
                    or not isinstance(rect.get(key), (int, float))
                    or not math.isfinite(rect[key]) or rect[key] <= 0
                    for key in ("width", "height")):
                raise DeviceError("Swipe target must have positive finite width and height")
            duration_seconds = action.get("duration_ms", 500) / 1000
            if duration_seconds > min(self.COMMAND_TIMEOUT_SECONDS, self._remaining(deadline)):
                raise DeviceError("Remaining deadline is too short for the requested swipe duration")
            extent = rect["height"] if action["direction"] in {"up", "down"} else rect["width"]
            # UiAutomator2 takes integer pixels/second; the flow declares only
            # relative distance and duration, so resolution never enters YAML.
            speed = max(1, round(extent * action["percent"] / duration_seconds))
            gesture = {"elementId": element.id, "direction": action["direction"],
                       "percent": action["percent"], "speed": speed}
            self._rpc("swipe_gesture", lambda: self._driver.execute_script(
                "mobile: swipeGesture", gesture), deadline)
        elif op in {"back", "home"}:
            self._rpc("press_keycode", lambda: self._driver.press_keycode(4 if op == "back" else 3), deadline)
        elif op == "activate_app":
            self._rpc("activate_app", lambda: self._driver.activate_app(action["package"]), deadline)
        elif op == "hide_keyboard":
            details = self._hide_keyboard(deadline)
        result = {"success": True, "op": op, "elapsed_seconds": time.monotonic() - started, **details}
        if element is not None:
            result["element_id"] = element.id
        self._emit("device_control", **result)
        return result

    def _element_center(self, element, deadline):
        return point_in_rect(self._element_bounds(element, deadline), [0.5, 0.5])

    def _element_bounds(self, element, deadline):
        rect = self._rpc("element_rect", lambda: element.rect, deadline)
        if not isinstance(rect, dict) or any(type(rect.get(k)) is not int for k in ("x", "y", "width", "height")):
            raise DeviceError("drag element rectangle must contain integer screen coordinates")
        x, y, width, height = (rect[k] for k in ("x", "y", "width", "height"))
        if not (0 <= x < x + width <= self.width and 0 <= y < y + height <= self.height):
            raise DeviceError("drag elements must be fully visible within the current screen")
        return (x, y, x + width, y + height)

    def _execute_append_text(self, action, deadline):
        if not action["input_text"]:
            return
        self._connect(deadline)
        element = self._rpc("active_element", lambda: self._driver.switch_to.active_element, deadline)
        self._rpc("append_active_text", lambda: element.send_keys(action["input_text"]), deadline)

    def _execute_type_and_enter(self, action, deadline):
        if not action["input_text"]:
            return
        self._connect(deadline)
        element = self._rpc("active_element", lambda: self._driver.switch_to.active_element, deadline)
        # AndroidWorld treats every newline, and the final submit, as Enter.
        for line in action["input_text"].split("\n"):
            if line:
                self._rpc("append_active_text", lambda: element.send_keys(line), deadline)
            self._rpc("submit_active_text", lambda: self._driver.press_keycode(66), deadline)

    def _execute_replace_text(self, action, deadline):
        self._connect(deadline)
        element = self._rpc("active_element", lambda: self._driver.switch_to.active_element, deadline)
        self._rpc("clear_active_text", element.clear, deadline)
        if action["input_text"]:
            self._rpc("replace_active_text", lambda: element.send_keys(action["input_text"]), deadline)

    def _execute_double_tap(self, action, deadline):
        """Keep both taps in one timed W3C sequence and one Agent decision."""
        required = (action["interval_ms"] + 100) / 1000
        if required > min(self.COMMAND_TIMEOUT_SECONDS, self._remaining(deadline)):
            raise DeviceError("Remaining deadline is too short for double tap")
        self._connect(deadline)
        if required + action.get("wait_seconds", 0) > self._remaining(deadline):
            raise DeviceError("Remaining deadline is too short for double tap and its wait")
        x, y = action["coords"]
        actions = [{"type": "pointer", "id": "resumebench_touch", "parameters": {"pointerType": "touch"},
                    "actions": [{"type": "pointerMove", "duration": 0, "origin": "viewport", "x": x, "y": y},
                                {"type": "pointerDown", "button": 0},
                                {"type": "pause", "duration": 50},
                                {"type": "pointerUp", "button": 0},
                                {"type": "pause", "duration": action["interval_ms"]},
                                {"type": "pointerDown", "button": 0},
                                {"type": "pause", "duration": 50},
                                {"type": "pointerUp", "button": 0}]}]
        self._rpc("double_tap_gesture", lambda: self._driver.execute("actions", {"actions": actions}), deadline)

    def _execute_drag(self, action, deadline):
        """One W3C touch sequence shared by public and private drag actions."""
        required = (action["hold_ms"] + action["duration_ms"]) / 1000
        if required > min(self.COMMAND_TIMEOUT_SECONDS, self._remaining(deadline)):
            raise DeviceError("Remaining deadline is too short for drag hold and movement")
        self._connect(deadline)
        if required + action.get("wait_seconds", 0) > self._remaining(deadline):
            raise DeviceError("Remaining deadline is too short for drag and its wait")
        x1, y1, x2, y2 = action["coords"]
        actions = [{"type": "pointer", "id": "resumebench_touch", "parameters": {"pointerType": "touch"},
                    "actions": [{"type": "pointerMove", "duration": 0, "origin": "viewport", "x": x1, "y": y1},
                                {"type": "pointerDown", "button": 0},
                                {"type": "pause", "duration": action["hold_ms"]},
                                {"type": "pointerMove", "duration": action["duration_ms"],
                                 "origin": "viewport", "x": x2, "y": y2},
                                {"type": "pointerUp", "button": 0}]}]
        self._rpc("drag_gesture", lambda: self._driver.execute("actions", {"actions": actions}), deadline)

    def _hide_keyboard(self, deadline):
        """Dismiss only a verified visible keyboard, then confirm it is hidden.

        Never fall back to Back: on an already hidden keyboard that could
        navigate away from an unsaved form. Retry only the read, never the
        dismissal, and use the flow's existing deadline for all requests/polls.
        """
        initially_shown = None

        def is_shown():
            shown = self._rpc("is_keyboard_shown", self._driver.is_keyboard_shown, deadline)
            if type(shown) is not bool:
                raise DeviceError("Appium keyboard visibility must be boolean")
            return shown

        try:
            initially_shown = is_shown()
            if initially_shown:
                self._rpc("hide_keyboard", self._driver.hide_keyboard, deadline)
                while is_shown():
                    time.sleep(min(0.2, self._remaining(deadline)))
            return {"keyboard_initially_shown": initially_shown,
                    "keyboard_finally_shown": False,
                    "keyboard_effect": "hidden" if initially_shown else "already_hidden"}
        except Exception as exc:
            self._emit("keyboard_control", success=False,
                       keyboard_initially_shown=initially_shown,
                       keyboard_effect="unconfirmed", error_type=type(exc).__name__)
            raise

    def capture(self, directory, *, deadline=None):
        deadline = self._deadline(deadline)
        self._connect(deadline)
        directory = Path(directory).resolve()
        started, monotonic_start = _now(), time.monotonic()
        try:
            directory.mkdir(parents=True, exist_ok=False)
            screenshot = self._rpc("screenshot", self._driver.get_screenshot_as_png, deadline)
            from PIL import Image
            with Image.open(BytesIO(screenshot)) as image:
                if image.format != "PNG" or image.size != (self.width, self.height):
                    raise DeviceError(f"Screenshot must be PNG at {self.width}x{self.height}")
                image.verify()
            source = self._rpc("page_source", lambda: self._driver.page_source, deadline)
            xml = normalize_source(source)
            package = self._rpc("current_package", lambda: self._driver.current_package, deadline)
            activity = self._rpc("current_activity", lambda: self._driver.current_activity, deadline)
            # Framework activities (for example the system app resolver) use
            # the literal package "android". Keep every other package dotted;
            # this exception concerns observations, not app launch targets.
            if (not isinstance(package, str) or (package != "android" and not _PACKAGE.fullmatch(package))
                    or not isinstance(activity, str) or not re.fullmatch(r"[A-Za-z0-9_.$]+", activity)):
                raise DeviceError("Appium returned invalid foreground activity")
            if activity.startswith("."):
                activity = package + activity
            elif "." not in activity:
                activity = package + "." + activity
            (directory / "screen.png").write_bytes(screenshot)
            (directory / "ui.xml").write_text(xml, encoding="utf-8")
            (directory / "appium-source.xml").write_text(source, encoding="utf-8")
            state = {"xml": xml, "activity": [f"{package}/{activity}"],
                     "screenshot": str(directory / "screen.png"), "directory": str(directory),
                     "width": self.width, "height": self.height, "serial": self.serial,
                     "capture_started": started, "capture_finished": _now(),
                     "elapsed_seconds": time.monotonic() - monotonic_start}
            self._remaining(deadline)
            (directory / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except DeviceError:
            raise
        except Exception as exc:
            raise DeviceError(f"Appium observation capture failed ({type(exc).__name__})") from exc
        self._remaining(deadline)
        self._emit("device_capture", directory=str(directory), backend="appium_uiautomator2",
                   elapsed_seconds=time.monotonic() - monotonic_start)
        return state

    def close(self, *, deadline=None):
        """Delete only the instrumentation session, preserving foreground app."""
        if self._driver is None:
            return
        deadline = self._deadline(deadline)
        driver, self._driver = self._driver, None
        self._rpc("delete_session", driver.quit, deadline)
