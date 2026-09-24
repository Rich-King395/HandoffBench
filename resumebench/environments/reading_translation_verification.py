"""Read-only checks for the dedicated reading/translation offline baseline.

Offline constraints apply to the target Android emulator. This module never
changes the host network, proxy, radios or task business data to repair a check.
"""
from __future__ import annotations

import re

from resumebench.environments.snapshot import SnapshotError


READERA = "org.readera"
TRANSLATE = "com.google.android.apps.translate"


def verify_offline_network(controller):
    """Require all three radio settings and the calibrated API31 network line.

    A missing/default-unavailable connectivity service is unknown, not offline.
    The command is serial-bound by the snapshot controller's shell transport.
    """
    expected = controller.profile_contract["verification"]["network"]
    settings = {key: controller.shell("settings", "get", "global", key, timeout=15)
                for key in ("airplane_mode_on", "wifi_on", "mobile_data")}
    if any(settings[key] != expected[key] for key in settings):
        raise SnapshotError("Reading/translation baseline requires airplane mode on and Wi-Fi/mobile data off")
    connectivity = controller.shell("dumpsys", "connectivity", timeout=20)
    networks = re.findall(r"(?m)^[ \t]*Active default network:[ \t]*([^\r\n]+?)[ \t]*$", connectivity)
    if networks != [expected["active_default_network"]]:
        raise SnapshotError("Reading/translation baseline has an active or unverified default Android network")
    return {"passed": True, "scope": "target_android_only", "settings": settings,
            "active_default_network": networks[0], "source": "android_global_settings_and_connectivity_service"}


def initialized_page(state, package):
    """Recognize the calibrated library/home controls on the visible own page."""
    import xml.etree.ElementTree as ET

    if (not isinstance(state, dict) or not isinstance(state.get("activity"), list)
            or len(state["activity"]) != 1 or not state["activity"][0].startswith(package + "/")):
        return False
    try:
        root = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError):
        return False
    if root.tag != "hierarchy":
        return False
    nodes = []
    for node in root.iter():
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
    if package == READERA:
        from resumebench.schemas.readera import MATERIALS
        if state["activity"] != [READERA + "/com.readera.MainActivity"]:
            return False
        # A cold activation returns to Reading Now even when the last library
        # tab was Books & documents. The complete persistent inventory below
        # proves both assets; a recent-reading subset is not a task initial.
        headers = [node.get("text") for node in nodes
                   if node.get("text") in {"Reading Now", "Books & documents"}]
        titles = [node.get("text") for node in nodes if node.get("resource-id") == READERA + ":id/uk"]
        expected = {item["title"] for item in MATERIALS.values()}
        if (len(headers) != 1 or len(titles) != len(set(titles)) or not set(titles) <= expected
                or (headers == ["Books & documents"] and set(titles) != expected)
                or any("Dialog" in node.get("class", "") or node.get("resource-id") in
                       {"android:id/alertTitle", "android:id/parentPanel"} for node in nodes)):
            return False
        required = [{"content-desc": "Menu"},
                    {"resource-id": READERA + ":id/fe", "content-desc": "Search books & documents"}]
    elif package == TRANSLATE:
        required = [{"resource-id": TRANSLATE + ":id/" + name, key: value}
                    for name, key, value in (
                        ("enter_text_label", "text", "Translate text"),
                        ("language_button_a", "text", "English"),
                        ("language_button_b", "text", "Spanish"),
                        ("selected_account_disc", "content-desc", "Sign in"),
                        ("phrasebook_button", "content-desc", "Saved"))]
        if any(node.get("resource-id") == TRANSLATE + ":id/original_text" for node in nodes):
            return False
    else:
        return False
    return all(sum(all(node.get(key) == value for key, value in attrs.items()) for node in nodes) == 1
               for attrs in required)


def read_business_inventory(controller):
    import time
    from resumebench.evaluation.apps.readera import read_readera_snapshot
    from resumebench.evaluation.apps.translate import read_translate_snapshot

    return {"readera": read_readera_snapshot(controller.adb_path, controller.serial, 2098,
                                             deadline=time.monotonic() + 45),
            "translate": read_translate_snapshot(controller.adb_path, controller.serial, 2100,
                                                  deadline=time.monotonic() + 45)}


def business_baseline(inventory):
    """Prove the shared assets and protection phrase without preparing a task."""
    from resumebench.evaluation.apps.readera import validate_readera_snapshot, bindings
    from resumebench.schemas.readera import MEMBERSHIP_FIELDS
    from resumebench.evaluation.apps.translate import validate_translate_snapshot, exact_phrase
    from resumebench.schemas.translate import PROTECTED

    if not isinstance(inventory, dict) or set(inventory) != {"readera", "translate"}:
        raise ValueError("Missing reading/translation public business inventory")
    readera = validate_readera_snapshot(inventory["readera"])
    translate = validate_translate_snapshot(inventory["translate"])
    def protected(row):
        return exact_phrase(row, PROTECTED)
    checks = {
        "readera_two_intact_original_documents": bindings(inventory["readera"], 2098) is not None
            and len(readera["docs"]) == 2 and len(readera["files"]) == 2,
        "readera_clean_memberships": all(row[field] == 0 for row in readera["docs"] for field in MEMBERSHIP_FIELDS),
        "readera_no_collections": not readera["colls"] and not readera["docs_to_colls"],
        "translate_only_protection_saved": len(translate["saved"]) == 1 and protected(translate["saved"][0]),
        "translate_only_protection_history": all(protected(row) for row in translate["history"]),
        "translate_no_cloud_entries": not translate["cloud"],
    }
    return {"passed": all(checks.values()), "checks": checks}


def verify_reading_translation_baseline(controller, output):
    """Fully verify one fresh session, pinned assets and unchanged inventories."""
    import json
    from pathlib import Path
    import time
    from resumebench.devices.appium import AppiumDevice
    from resumebench.evaluation.apps.translate import business_rows

    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    report = {"passed": False, "scope": "reading_translation_offline_public_baseline",
              "profile": controller.profile, "model_calls": 0, "environments": {}}
    device, captures = None, 0
    factory = controller.device_factory or AppiumDevice
    try:
        report["offline_network_before"] = verify_offline_network(controller)
        counts = controller.shell("sh", "-c",
            "dumpsys account | awk '/^[[:space:]]*Accounts:/{print $2}'", timeout=20).splitlines()
        if not counts or any(count.strip() != "0" for count in counts):
            raise SnapshotError("Reading/translation baseline requires empty Android account inventories")
        report["android_account_count"] = 0
        report["animation_scales"] = controller.animation_settings()
        from scripts.translate.environment import verify_offline_environment
        report["offline_assets"] = verify_offline_environment(controller.adb_path, controller.serial,
                                                              deadline=time.monotonic() + 90)
        if (not isinstance(report["offline_assets"], dict) or report["offline_assets"].get("passed") is not True
                or report["offline_assets"].get("offline_assets") !=
                controller.profile_contract["verification"]["translate"]["offline_assets"]):
            raise SnapshotError("Pinned Translate offline language packs were not verified")
        inventory = read_business_inventory(controller)
        (output / "business-inventory-before.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")
        report["business"] = business_baseline(inventory)
        if not report["business"]["passed"]:
            raise SnapshotError("Reading/translation public baseline contains unclean or mismatched business data")
        device = factory(controller.serial, adb_path=controller.adb_path,
                         appium_url=controller.appium_url, width=1080, height=2400)
        for package, version in controller.profile_contract["app_versions"].items():
            report["environments"][package] = device.preflight({"app": package,
                "environment": {**controller.profile_contract["environment"], "app_version": version}},
                deadline=time.monotonic() + 60)
            device.execute_control({"op": "activate_app", "package": package}, deadline=time.monotonic() + 30)
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                captures += 1
                state = device.capture(output / f"{captures:03d}-{package}", deadline=deadline)
                if initialized_page(state, package):
                    break
                time.sleep(.5)
            else:
                raise SnapshotError("Reading/translation initialized library/home is not ready: " + package)
        after = read_business_inventory(controller)
        (output / "business-inventory-after.json").write_text(json.dumps(after, ensure_ascii=False, indent=2) + "\n")
        if (not business_baseline(after)["passed"]
                or inventory["readera"]["tables"] != after["readera"]["tables"]
                or any(business_rows(inventory["translate"]["tables"][table]) !=
                       business_rows(after["translate"]["tables"][table]) for table in inventory["translate"]["tables"])
                or inventory["readera"]["file_hashes"] != after["readera"]["file_hashes"]):
            raise SnapshotError("Opening baseline apps changed their business inventories")
        report["offline_network_after"] = verify_offline_network(controller)
        report["fresh_session_id"] = getattr(getattr(device, "_driver", None), "session_id", None)
        if not report["fresh_session_id"]:
            raise SnapshotError("No fresh Appium reading/translation baseline session")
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
        raise SnapshotError("Reading/translation baseline verification failed; inspect verification/result.json")
    return report
