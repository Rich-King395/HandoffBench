"""Public Loop/Breezy seed verification; no task execution or state repair.

Only the named emulator is observed. Weather cache, wall-clock age and remote
forecast values are intentionally outside the persistent business projection.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET

from resumebench.environments.snapshot import SnapshotError

LOOP = "org.isoron.uhabits"
BREEZY = "org.breezyweather"
COMPONENTS = {LOOP: LOOP + "/.MainActivity", BREEZY: BREEZY + "/.ui.main.MainActivity"}
LOCATION_PERMISSIONS = ("ACCESS_FINE_LOCATION", "ACCESS_COARSE_LOCATION", "ACCESS_BACKGROUND_LOCATION")


def verify_android_environment(controller):
    """Read target radios/proxy/account/location state; never fix an input."""
    expected = controller.profile_contract["verification"]
    settings = {key: controller.shell("settings", "get", "global", key, timeout=15)
                for key in ("airplane_mode_on", "wifi_on", "mobile_data")}
    if any(settings[key] != expected["network"][key] for key in settings):
        raise SnapshotError("Habit/weather baseline requires Wi-Fi on, airplane mode and mobile data off")
    connectivity = controller.shell("dumpsys", "connectivity", timeout=20)
    networks = re.findall(r"(?m)^[ \t]*Active default network:[ \t]*([^\r\n]+?)[ \t]*$", connectivity)
    if len(networks) != 1 or not re.fullmatch(r"[0-9]+", networks[0]):
        raise SnapshotError("Habit/weather baseline has no verified Android default network")
    proxy = {key: controller.shell("settings", "get", "global", key, timeout=15)
             for key in expected["proxy"]}
    if proxy != expected["proxy"]:
        raise SnapshotError("Habit/weather device proxy differs from the calibrated input")
    counts = controller.shell("sh", "-c",
        "dumpsys account | awk '/^[[:space:]]*Accounts:/{print $2}'", timeout=20).splitlines()
    if not counts or any(value.strip() != "0" for value in counts):
        raise SnapshotError("Habit/weather baseline requires empty Android account inventories")
    permissions = controller.shell("dumpsys", "package", BREEZY, timeout=20)
    observed = {}
    for permission in LOCATION_PERMISSIONS:
        grants = re.findall(r"(?m)^\s*android\.permission\." + permission +
                            r": granted=(true|false)(?:[,\s]|$)", permissions)
        if grants != ["false"]:
            raise SnapshotError("Breezy location permission is granted or cannot be verified: " + permission)
        observed[permission] = False
    return {"passed": True, "scope": "target_android_only", "settings": settings,
            "active_default_network": networks[0], "proxy": proxy,
            "android_account_count": 0, "breezy_location_permissions": observed,
            "remote_service_availability_verified": False}


def initialized_page(state, package):
    """Recognize visible calibrated list/weather controls, not a package label."""
    if (not isinstance(state, dict) or not isinstance(state.get("activity"), list)
            or len(state["activity"]) != 1 or not state["activity"][0].startswith(package + "/")):
        return False
    try:
        tree = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError):
        return False
    if tree.tag != "hierarchy":
        return False
    nodes = []
    for node in tree.iter():
        if node.get("displayed") != "true":
            continue
        bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
        if not bounds:
            continue
        left, top, right, bottom = map(int, bounds.groups())
        if min(right, 1080) <= max(left, 0) or min(bottom, 2400) <= max(top, 0):
            continue
        if node.get("package") not in {package, "com.android.systemui"}:
            return False
        if node.get("package") == package:
            nodes.append(node)
    if any("Dialog" in node.get("class", "") or node.get("resource-id") in
           {"android:id/alertTitle", "android:id/parentPanel"} for node in nodes):
        return False
    if package == LOOP:
        required = [{"text": "Habits"}, {"resource-id": LOOP + ":id/actionCreateHabit"}] + [
            {"text": name} for name in ("ResumeBench Read Daily", "Water Plants", "Evening Walk")]
    elif package == BREEZY:
        # No exact temperature, freshness time or forecast content is required.
        # A provider outage is not equivalent to a lost saved city/preferences.
        required = [{"text": "London"}, {"content-desc": "Location list"},
                    {"resource-id": BREEZY + ":id/action_edit"}]
    else:
        return False
    return all(sum(all(node.get(key) == value for key, value in attrs.items()) for node in nodes) == 1
               for attrs in required)


def read_business_inventory(controller):
    from resumebench.evaluation.apps.loop import read_loop_snapshot
    from resumebench.evaluation.apps.breezy import read_breezy_snapshot

    return {"loop": read_loop_snapshot(controller.adb_path, controller.serial, 2102,
                                       deadline=time.monotonic() + 45),
            "breezy": read_breezy_snapshot(controller.adb_path, controller.serial, 2104,
                                           deadline=time.monotonic() + 45)}


def business_projection(inventory):
    from resumebench.evaluation.apps.loop import validate_loop_snapshot
    from resumebench.evaluation.apps.breezy import business_projection as weather_projection

    if not isinstance(inventory, dict) or set(inventory) != {"loop", "breezy"}:
        raise ValueError("Missing habit/weather public business inventory")
    return {"loop": validate_loop_snapshot(inventory["loop"]),
            "breezy": weather_projection(inventory["breezy"])}


def business_baseline(inventory, *, profile="habit_weather_v1"):
    from resumebench.environments.baseline import HABIT_WEATHER_PROFILES, profile_contract
    from resumebench.evaluation.apps.loop import validate_loop_snapshot
    from resumebench.evaluation.apps.breezy import fixture_valid

    if profile not in HABIT_WEATHER_PROFILES:
        raise ValueError("Unsupported habit/weather seed profile")
    business_projection(inventory)  # Validate complete inventories before checks.
    tables = validate_loop_snapshot(inventory["loop"])
    habits, repetitions = tables["Habits"], tables["Repetitions"]
    expected = profile_contract(profile)["verification"]["loop"]["habits"]
    checks = {"loop_exact_seed_names": sorted(row["name"] for row in habits) ==
              sorted(row["name"] for row in expected)}
    for seed in expected:
        matches = [row for row in habits if row["name"] == seed["name"]]
        row = matches[0] if len(matches) == 1 else None
        checks["loop_seed_" + seed["name"]] = bool(row and
            row["question"] == seed["question"] and row["archived"] == 0 and
            row["type"] == 0 and row["freq_num"] == 1 and row["freq_den"] == 1 and
            row["reminder_hour"] is None and row["reminder_min"] is None)
        records = [rep for rep in repetitions if row and rep["habit"] == row["id"]]
        checks["loop_history_" + seed["name"]] = (len(records) == seed["completed_records"] and
                                                 all(rep["value"] == 2 for rep in records))
    checks["breezy_london_fahrenheit_seed"] = (fixture_valid(inventory["breezy"], 2104) and
        len(inventory["breezy"]["tables"]["locations"]) == 1 and
        inventory["breezy"]["tables"]["locations"][0]["current_position"] == 0)
    return {"passed": all(checks.values()), "checks": checks}


def verify_habit_weather_baseline(controller, output):
    """Use one new instrumentation session and prove observation is read-only."""
    from resumebench.devices.appium import AppiumDevice

    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    report = {"passed": False, "scope": "habit_weather_public_baseline", "model_calls": 0,
              "profile": controller.profile, "environments": {}, "remote_forecast_values_pinned": False}
    device, captures = None, 0
    factory = controller.device_factory or AppiumDevice
    try:
        report["android_environment_before"] = verify_android_environment(controller)
        report["animation_scales"] = controller.animation_settings()
        inventory = read_business_inventory(controller)
        (output / "business-inventory-before.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")
        report["business"] = business_baseline(inventory, profile=controller.profile)
        if not report["business"]["passed"]:
            raise SnapshotError("Habit/weather public baseline contains unexpected seed business data")
        device = factory(controller.serial, adb_path=controller.adb_path, appium_url=controller.appium_url,
                         width=1080, height=2400)
        for package, version in controller.profile_contract["app_versions"].items():
            report["environments"][package] = device.preflight({"app": package,
                "environment": {**controller.profile_contract["environment"], "app_version": version}},
                deadline=time.monotonic() + 60)
            # Calibrated explicit activities avoid the packages' unresolved
            # generic MAIN/LAUNCHER intent; no back/save task action is issued.
            controller.shell("am", "force-stop", package, timeout=20)
            launch = controller.shell("am", "start", "-W", "-n", COMPONENTS[package], timeout=30)
            if re.search(r"(?im)^\s*(?:error|exception)\b", launch):
                raise SnapshotError("Habit/weather initialized activity launch failed: " + package)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                captures += 1
                state = device.capture(output / f"{captures:03d}-{package}", deadline=deadline)
                if initialized_page(state, package):
                    break
                time.sleep(.5)
            else:
                raise SnapshotError("Habit/weather initialized list/weather page is not ready: " + package)
        after = read_business_inventory(controller)
        (output / "business-inventory-after.json").write_text(json.dumps(after, ensure_ascii=False, indent=2) + "\n")
        if not business_baseline(after, profile=controller.profile)["passed"] or business_projection(inventory) != business_projection(after):
            raise SnapshotError("Opening habit/weather apps changed their business inventories")
        report["business_inventory_unchanged"] = True
        report["android_environment_after"] = verify_android_environment(controller)
        report["fresh_session_id"] = getattr(getattr(device, "_driver", None), "session_id", None)
        if not isinstance(report["fresh_session_id"], str) or not report["fresh_session_id"].strip():
            raise SnapshotError("No fresh Appium habit/weather baseline session")
        device.execute_control({"op": "home"}, deadline=time.monotonic() + 30)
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
        (output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if not report["passed"]:
        raise SnapshotError("Habit/weather baseline verification failed; inspect verification/result.json")
    return report
