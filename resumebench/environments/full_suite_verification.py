"""One eighteen-App snapshot with the existing five strict state contracts.

Declared device inputs are normalized; offline-only apps are stopped before
network access resumes. App business data is verified by the original component
verifiers, never repaired.
"""
from __future__ import annotations

from copy import copy, deepcopy
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET

from resumebench.environments.baseline import (
    CATALOG_PROFILES, FULL_SUITE_PROFILES, full_suite_components,
    READING_TRANSLATION_PROFILES, profile_contract,
)


def component_view(controller, component=None):
    """Share transport and operation evidence without changing manifest identity."""
    if controller.profile not in FULL_SUITE_PROFILES:
        raise ValueError("Full-suite verification requires a full-suite controller")
    selected = component is None
    component = component or controller.task_context["component"]
    if component not in full_suite_components(controller.profile):
        raise ValueError("Unknown full-suite component")
    view = copy(controller)
    view.profile = component
    view.profile_contract = controller.profile_contract["verification"]["components"][component]
    online_clock = controller.profile_contract["verification"].get("online_catalog_clock", {})
    if selected and controller.task_context["task_id"] in online_clock.get("task_ids", []):
        view.profile_contract = deepcopy(view.profile_contract)
        view.profile_contract["verification"]["time_policy"] = deepcopy(online_clock["time_policy"])
    return view


def _network_contract(view):
    if view.profile in READING_TRANSLATION_PROFILES:
        return view.profile_contract["verification"]["network"]
    return profile_contract("habit_weather_v7")["verification"]["network"]


def verify_component_network(view):
    from resumebench.environments.snapshot import SnapshotError
    expected = _network_contract(view)
    observed = {key: view.shell("settings", "get", "global", key, timeout=15)
                for key in ("airplane_mode_on", "wifi_on", "mobile_data")}
    networks = re.findall(r"(?m)^[ \t]*Active default network:[ \t]*([^\r\n]+?)[ \t]*$",
                          view.shell("dumpsys", "connectivity", timeout=20))
    network_ok = (networks == ["none"] if expected["active_default_network"] == "none"
                  else len(networks) == 1 and re.fullmatch(r"[0-9]+", networks[0]) is not None)
    if any(observed[key] != expected[key] for key in observed) or not network_ok:
        raise SnapshotError("Full-suite component radio/default-network state differs: " + view.profile)
    proxy = profile_contract("habit_weather_v7")["verification"]["proxy"]
    observed_proxy = {key: view.shell("settings", "get", "global", key, timeout=15) for key in proxy}
    if observed_proxy != proxy:
        raise SnapshotError("Full-suite component proxy differs from its declared input")
    return {"passed": True, "settings": observed, "active_default_network": networks[0],
            "proxy": observed_proxy, "scope": "target_android_only"}


def normalize_component(controller, component=None):
    """Apply one component's inputs before any fixture or Agent work begins."""
    from resumebench.environments.snapshot import SnapshotError
    view = component_view(controller, component)
    expected = _network_contract(view)
    offline = expected["active_default_network"] == "none"
    stopped = []
    if not offline:
        # Translate can migrate a protected saved phrase into its cloud table
        # when the offline verifier leaves it running and Android reconnects.
        # Stop it before any radio change, including an already-online restore;
        # this preserves business data without clearing or rewriting a store.
        for package, policy in controller.profile_contract["verification"]["offline_apps_online_policy"].items():
            if policy != "force_stop_before_enabling_network":
                raise SnapshotError("Unsupported full-suite offline-app lifecycle policy")
            view.shell("am", "force-stop", package, timeout=30)
            stopped.append(package)
    # The connectivity service broadcasts the airplane-mode change; settings
    # alone would not establish that the radios actually changed state.
    view.shell("cmd", "connectivity", "airplane-mode", "enable" if offline else "disable", timeout=30)
    view.shell("svc", "data", "disable", timeout=30)
    view.shell("svc", "wifi", "disable" if offline else "enable", timeout=30)
    for key in ("airplane_mode_on", "wifi_on", "mobile_data"):
        view.shell("settings", "put", "global", key, expected[key], timeout=30)
    for key, value in profile_contract("habit_weather_v7")["verification"]["proxy"].items():
        view.shell("settings", "put", "global", key, value, timeout=30)
    deadline = time.monotonic() + min(controller.timeout, 45)
    while True:
        try:
            network = verify_component_network(view)
            break
        except SnapshotError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(.5)
    if view.profile in READING_TRANSLATION_PROFILES:
        # Its historical contract allows host wall-clock time without fixing a
        # date. Explicitly undo a preceding catalog component's fixed clock.
        for key in ("auto_time", "auto_time_zone"):
            view.shell("settings", "put", "global", key, "0", timeout=30)
        epoch = int(time.time())
        view.shell("su", "0", "date", "-u", "@" + str(epoch), timeout=30)
        clock = {"status": "applied", "kind": "host_wall_clock_no_fixed_calendar_date", "reference_epoch": epoch}
    else:
        clock = view.normalize_catalog_environment()
    # The catalog verifier accounts for elapsed time using these anchors.
    for name in ("environment_normalized_epoch", "environment_normalized_monotonic"):
        if hasattr(view, name):
            setattr(controller, name, getattr(view, name))
    return {"status": "applied", "component": view.profile, "network": network, "clock": clock,
            "offline_apps_stopped": stopped, "scope": "full_suite_component_before_trial"}


def verify_component_inputs(controller):
    from resumebench.environments.snapshot import SnapshotError
    view = component_view(controller)
    report = {"passed": True, "component": view.profile, "network": verify_component_network(view)}
    if view.profile in CATALOG_PROFILES:
        from resumebench.environments.catalog_verification import verify_environment
        report["environment"] = verify_environment(view)
    else:
        observed = view.shell("date", "+%s", timeout=15)
        if not observed.isdigit() or abs(int(observed) - time.time()) > 120:
            raise SnapshotError("Full-suite selected component clock is not current")
        report["device_epoch"] = int(observed)
    return report


TRANSLATE = "com.google.android.apps.translate"
TRANSLATE_STARTUP_POLICY = "offline_known_history_backup_cancel_once_preserve_business"
TRANSLATE_HOME_STABILITY_SECONDS = 5.0


def translate_startup_page(state):
    """Recognize only the visible owned backup prompt or strict empty home."""
    from resumebench.environments.reading_translation_verification import initialized_page
    from resumebench.environments.snapshot import SnapshotError
    if not isinstance(state, dict):
        return "loading"
    try:
        root = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError):
        return "loading"
    if root.tag != "hierarchy":
        return "loading"
    visible = []
    for node in root.iter():
        if node.get("displayed") != "true":
            continue
        bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
        if not bounds:
            continue
        left, top, right, bottom = map(int, bounds.groups())
        if min(right, 1080) <= max(left, 0) or min(bottom, 2400) <= max(top, 0):
            continue
        if node.get("package") not in {TRANSLATE, "com.android.systemui"}:
            raise SnapshotError("Foreign visible UI during offline Translate startup")
        if node.get("package") == TRANSLATE:
            visible.append(node)
    if state.get("activity") != [TRANSLATE + "/" + TRANSLATE + ".TranslateActivity"]:
        return "loading"
    prefix = TRANSLATE + ":id/"
    modal = [node for node in visible if node.get("resource-id") == prefix + "express_sign_in_modal"]
    if modal:
        required = [
            {"resource-id": prefix + "express_sign_in_modal"},
            {"resource-id": prefix + "esi_custom_header_title", "text": "Back up your translation history"},
            {"resource-id": prefix + "secondary_action_button", "text": "Cancel",
             "class": "android.widget.Button", "enabled": "true", "clickable": "true"},
            {"resource-id": prefix + "sign_in_button", "text": "Sign In", "class": "android.widget.Button"},
        ]
        if all(sum(all(node.get(key) == value for key, value in attributes.items()) for node in visible) == 1
               for attributes in required):
            return "backup_prompt"
        raise SnapshotError("Unknown Translate sign-in prompt; no startup action allowed")
    if any("Dialog" in node.get("class", "") or node.get("resource-id") in
           {"android:id/alertTitle", "android:id/parentPanel", prefix + "secondary_action_button"}
           for node in visible):
        raise SnapshotError("Unknown Translate startup dialog; no startup action allowed")
    return "home" if initialized_page(state, TRANSLATE) else "loading"


def initialize_offline_translate(controller, output):
    """Cancel one known cold-start prompt offline, proving business invariance."""
    from resumebench.devices.appium import AppiumDevice
    from resumebench.environments.reading_translation_verification import verify_offline_network
    from resumebench.environments.snapshot import SnapshotError, _write
    from resumebench.evaluation.apps.translate import read_translate_snapshot, validate_translate_snapshot, business_rows
    if controller.profile_contract["verification"].get("translate_startup_policy") != TRANSLATE_STARTUP_POLICY:
        raise SnapshotError("Unsupported full-suite Translate startup policy")
    view = component_view(controller, "reading_translation_offline_v4")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    report = {"passed": False, "scope": "offline_translate_public_startup", "model_calls": 0,
              "policy": TRANSLATE_STARTUP_POLICY, "cancel_count": 0}
    device = None
    deadline = time.monotonic() + min(controller.timeout, 120)

    def inventory(label):
        snapshot = read_translate_snapshot(controller.adb_path, controller.serial, 2100, deadline=deadline)
        _write(output / ("business-" + label + ".json"), snapshot)
        tables = validate_translate_snapshot(snapshot)
        if tables["cloud"]:
            raise SnapshotError("Offline Translate startup requires an empty cloud inventory")
        return {name: business_rows(rows) for name, rows in tables.items()}

    try:
        report["offline_before"] = verify_offline_network(view)
        before = inventory("before")
        factory = controller.device_factory or AppiumDevice
        device = factory(controller.serial, adb_path=controller.adb_path,
                         appium_url=controller.appium_url, width=1080, height=2400)
        report["environment"] = device.preflight({"app": TRANSLATE,
            "environment": {**view.profile_contract["environment"],
                            "app_version": view.profile_contract["app_versions"][TRANSLATE]}}, deadline=deadline)
        verify_offline_network(view)
        device.execute_control({"op": "activate_app", "package": TRANSLATE}, deadline=deadline)
        captures = 0
        home_since = None
        home_captures = 0
        while time.monotonic() < deadline:
            captures += 1
            state = device.capture(output / f"{captures:03d}-startup", deadline=deadline)
            page = translate_startup_page(state)
            observed_at = time.monotonic()
            if observed_at >= deadline:
                raise SnapshotError("Offline Translate startup exceeded its verification deadline")
            if page == "home":
                # Translate can render home before asynchronously presenting its
                # backup prompt. Require a continuous interval of strict home,
                # including after Cancel, rather than accepting that first frame.
                if home_since is None:
                    home_since = observed_at
                home_captures += 1
                if home_captures >= 2 and observed_at - home_since >= TRANSLATE_HOME_STABILITY_SECONDS:
                    report["initialized_page"] = "empty_english_to_spanish_home"
                    report["home_stability"] = {"required_seconds": TRANSLATE_HOME_STABILITY_SECONDS,
                        "observed_seconds": observed_at - home_since, "captures": home_captures}
                    break
            else:
                home_since = None
                home_captures = 0
            if page == "backup_prompt":
                if report["cancel_count"]:
                    # A second prompt is never another action opportunity. The
                    # next frame can still be the animation after one click.
                    time.sleep(.25)
                    continue
                report["offline_before_cancel"] = verify_offline_network(view)
                device.execute_control({"op": "click", "target": {"by": "id",
                    "value": TRANSLATE + ":id/secondary_action_button"}}, deadline=deadline)
                report["cancel_count"] = 1
            time.sleep(.25)
        else:
            raise SnapshotError("Offline Translate startup did not reach its strict initialized home")
        after = inventory("after")
        if before != after:
            raise SnapshotError("Offline Translate startup changed its complete business inventory")
        report["business_inventory_unchanged"] = True
        report["offline_after"] = verify_offline_network(view)
        report["fresh_session_id"] = getattr(getattr(device, "_driver", None), "session_id", None)
        if not report["fresh_session_id"]:
            raise SnapshotError("No fresh Appium session for offline Translate startup")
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
        raise SnapshotError("Offline Translate startup verification failed; inspect translate-startup/result.json")
    return report


def verify_full_suite_runtime(controller, output):
    from resumebench.environments.snapshot import SnapshotError, _write
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    report = {"passed": False, "scope": "emulator_runtime_ready", "verification_level": "light",
              "business_state_verified": False, "task_context": controller.task_context, "model_calls": 0}
    try:
        if controller.task_context["component"] in READING_TRANSLATION_PROFILES:
            report["translate_startup"] = initialize_offline_translate(controller, output / "translate-startup")
        readiness = component_view(controller).verify_runtime_ready(output / "runtime-ready")
        report.update(readiness)
        if report.get("passed") is not True:
            raise SnapshotError("Full-suite runtime readiness did not pass")
        report["component_inputs"] = verify_component_inputs(controller)
    except Exception as exc:
        report.update(passed=False, error={"type": type(exc).__name__, "message": str(exc)})
        raise
    finally:
        _write(output / "result.json", report)
    return report


def verify_full_suite_baseline(controller, output):
    from resumebench.environments.snapshot import SnapshotError, _write
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    report = {"passed": False, "scope": "full_suite_public_baseline", "model_calls": 0,
              "profile": controller.profile, "task_context": controller.task_context, "components": {}}
    try:
        for component in full_suite_components(controller.profile):
            entry = report["components"][component] = {}
            entry["normalization"] = normalize_component(controller, component)
            if component in READING_TRANSLATION_PROFILES:
                entry["translate_startup"] = initialize_offline_translate(controller, output / "translate-startup")
            entry["verification"] = component_view(controller, component).verify_public_baseline(output / component)
            if entry["verification"].get("passed") is not True:
                raise SnapshotError("Full-suite component verification failed: " + component)
        report["selected_context_normalization"] = normalize_component(controller)
        if controller.task_context["component"] in READING_TRANSLATION_PROFILES:
            # The intervening online component stopped Translate. A full
            # reading restore must initialize it again under the final offline
            # inputs before returning control to the task preparer.
            report["selected_translate_startup"] = initialize_offline_translate(
                controller, output / "selected-translate-startup")
        report["selected_context_verification"] = verify_component_inputs(controller)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        _write(output / "result.json", report)
    if not report["passed"]:
        raise SnapshotError("Full-suite baseline verification failed; inspect verification/result.json")
    return report
