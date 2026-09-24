"""Public baseline for the fixed Chrome/AntennaPod seed release.

The snapshot contains initialized Apps, not task fixtures or a host HTTP
process. Each prepare establishes its own pages/feed after restoration. This
verifier reads only bookmarks, a bounded podcast business projection and guest
device settings. It neither repairs business state nor changes the proxy.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

CHROME = "com.android.chrome"
ANTENNAPOD = "de.danoeh.antennapod"


def _fixture_url(value):
    if not isinstance(value, str):
        return False
    try:
        parsed = urlsplit(value)
        return (parsed.hostname in {"127.0.0.1", "localhost", "10.0.2.2"}
                or "/ResumeBench/" in parsed.path)
    except ValueError:
        return True


def business_baseline(inventory):
    """Reject prior test data without adopting or deleting unrelated records."""
    if not isinstance(inventory, dict) or set(inventory) != {"chrome_rows", "antennapod"}:
        raise ValueError("Missing browser/podcast business inventory")
    from resumebench.evaluation.apps.chrome import validate_chrome_snapshot
    from resumebench.evaluation.apps.antennapod import validate_antennapod_snapshot

    rows = inventory["chrome_rows"]
    validate_chrome_snapshot({"status": "ok", "source": "android_chrome", "package": CHROME,
                             "task_id": 2082, "consistency": "two_equal_atomic_json_reads", "rows": rows})
    tables = validate_antennapod_snapshot(inventory["antennapod"])
    checks = {
        "chrome_fixture_bookmarks_absent": not any(
            row["name"].startswith("ResumeBench") or _fixture_url(row.get("url")) for row in rows),
        "antennapod_subscribed_feeds_empty": all(row["state"] == 1 for row in tables["Feeds"]),
        "antennapod_fixture_feeds_absent": not any(
            (row["title"] or "").startswith("ResumeBench") or _fixture_url(row["download_url"])
            for row in tables["Feeds"]),
        "antennapod_queue_empty": not tables["Queue"],
        "antennapod_favorites_empty": not tables["Favorites"],
    }
    return {"passed": all(checks.values()), "checks": checks,
            "chrome_bookmark_count": sum(row["type"] == "url" for row in rows),
            "cached_preview_feed_count": sum(row["state"] == 1 for row in tables["Feeds"])}


def read_business_inventory(controller):
    from resumebench.evaluation.apps.chrome import parse_bookmarks, business_inventory
    from resumebench.schemas.chrome import BOOKMARKS
    from resumebench.evaluation.apps.antennapod import read_antennapod_snapshot

    first = parse_bookmarks(controller.shell("su", "0", "cat", BOOKMARKS, timeout=20))
    second = parse_bookmarks(controller.shell("su", "0", "cat", BOOKMARKS, timeout=20))
    if business_inventory(first) != business_inventory(second):
        raise ValueError("Chrome bookmark inventory changed during baseline verification")
    return {"chrome_rows": second, "antennapod": read_antennapod_snapshot(
        controller.adb_path, controller.serial, 2084, deadline=time.monotonic() + 45)}


def initialized_page(state, package):
    """Require the calibrated foreground navigation, not a matching app label."""
    if (not isinstance(state, dict) or not isinstance(state.get("activity"), list)
            or len(state["activity"]) != 1 or not state["activity"][0].startswith(package + "/")):
        return False
    try:
        tree = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError):
        return False
    if tree.tag != "hierarchy":
        return False
    visible = []
    for node in tree.iter("node"):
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
            visible.append(node)
    required = ({"menu_button", "tab_switcher_button"} if package == CHROME else
                {"bottom_navigation_home", "bottom_navigation_queue", "bottom_navigation_subscriptions"}
                if package == ANTENNAPOD else set())
    ids = [node.get("resource-id") for node in visible]
    return bool(required) and all(ids.count(package + ":id/" + name) == 1 for name in required)


# Keep media metadata and other packages on-device. Availability/trailer prove
# a failed dumpsys was not silently interpreted as an absent AntennaPod session.
PLAYBACK_COMMAND = r"""printf 'BEGIN_ANTENNAPOD_BASELINE\n'
dumpsys media_session | while IFS= read -r rb_line; do
case "$rb_line" in
  'MEDIA SESSION SERVICE (dumpsys media_session)') printf 'AVAILABLE\n' ;;
  '      package=de.danoeh.antennapod') rb_collect=1; printf 'SESSION\n' ;;
  '      package='*) rb_collect=0 ;;
  '      active='*|'      state='*) if [ "$rb_collect" = 1 ]; then printf '%s\n' "$rb_line"; fi ;;
  '      queueTitle='*) if [ "$rb_collect" = 1 ]; then printf 'END_SESSION\n'; fi; rb_collect=0 ;;
  '    '[!\ ]*) rb_collect=0 ;;
esac
done
printf 'END_ANTENNAPOD_BASELINE\n'
"""


def inactive_playback(projection):
    lines = projection.splitlines()
    if (len(lines) < 3 or lines[:2] != ["BEGIN_ANTENNAPOD_BASELINE", "AVAILABLE"]
            or lines[-1] != "END_ANTENNAPOD_BASELINE"):
        raise ValueError("Unavailable AntennaPod media-session service")
    records, current = [], None
    for line in lines[2:-1]:
        line = line.strip()
        if line == "SESSION" and current is None:
            current = {}
        elif line == "END_SESSION" and current is not None and set(current) == {"active", "state"}:
            records.append(current)
            current = None
        elif current is not None and "=" in line:
            key, value = line.split("=", 1)
            if key not in {"active", "state"} or key in current:
                raise ValueError("Malformed AntennaPod session projection")
            current[key] = value
        else:
            raise ValueError("Malformed AntennaPod session projection")
    if current is not None:
        raise ValueError("Truncated AntennaPod session projection")
    for record in records:
        if record["active"] not in {"true", "false"}:
            raise ValueError("Invalid AntennaPod session active flag")
        if record["active"] == "true":
            match = re.match(r"PlaybackState \{state=(\d+),", record["state"])
            if not match:
                raise ValueError("Unknown active AntennaPod playback state")
            if int(match[1]) not in {0, 1, 2}:
                return False
    return True


def verify_browser_podcast_baseline(controller, output):
    from resumebench.devices.appium import AppiumDevice
    from resumebench.environments.snapshot import SnapshotError

    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    factory = controller.device_factory or AppiumDevice
    report = {"passed": False, "scope": "browser_podcast_public_baseline", "model_calls": 0,
              "profile": controller.profile, "environments": {}, "host_fixture_service_required": False}
    device, captures = None, 0

    def wait_capture(package):
        nonlocal captures
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            captures += 1
            state = device.capture(output / f"{captures:03d}-{package}", deadline=deadline)
            if initialized_page(state, package):
                return
            time.sleep(.5)
        raise SnapshotError("App first-run/navigation is not ready: " + package)

    def proxy_settings():
        return {key: controller.shell("settings", "get", "global", key, timeout=15)
                for key in controller.profile_contract["verification"]["proxy"]}

    try:
        device = factory(controller.serial, adb_path=controller.adb_path,
                         appium_url=controller.appium_url, width=1080, height=2400)
        for package, version in controller.profile_contract["app_versions"].items():
            report["environments"][package] = device.preflight({"app": package,
                "environment": {**controller.profile_contract["environment"], "app_version": version}},
                deadline=time.monotonic() + 60)
        report["animation_scales"] = controller.animation_settings()
        counts = controller.shell("sh", "-c",
            "dumpsys account | awk '/^[[:space:]]*Accounts:/{print $2}'", timeout=20).splitlines()
        if not counts or any(count.strip() != "0" for count in counts):
            raise SnapshotError("Guest baseline requires empty Android account inventories")
        report["android_account_count"] = 0
        report["proxy_before"] = proxy_settings()
        if report["proxy_before"] != controller.profile_contract["verification"]["proxy"]:
            raise SnapshotError("Browser/podcast baseline proxy differs from its frozen contract")
        observed = controller.shell("date", "+%s", timeout=15)
        if not observed.isdigit() or abs(int(observed) - time.time()) > 120:
            raise SnapshotError("Browser/podcast baseline time is not current")
        if controller.shell("getprop", "persist.sys.timezone", timeout=15) != "Asia/Shanghai":
            raise SnapshotError("Browser/podcast baseline timezone differs")
        report["device_epoch"] = int(observed)
        inventory = read_business_inventory(controller)
        (output / "business-inventory.json").write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + "\n")
        report["business"] = business_baseline(inventory)
        if not report["business"]["passed"]:
            raise SnapshotError("Browser/podcast baseline still contains task business data")
        for package in (CHROME, ANTENNAPOD):
            device.execute_control({"op": "activate_app", "package": package}, deadline=time.monotonic() + 30)
            wait_capture(package)
        report["playback_inactive"] = inactive_playback(controller.shell("sh", "-c", PLAYBACK_COMMAND, timeout=20))
        if not report["playback_inactive"]:
            raise SnapshotError("Browser/podcast baseline still plays audio")
        # Merely opening the Apps must not replace or create business objects.
        after = read_business_inventory(controller)
        if (inventory["chrome_rows"] != after["chrome_rows"]
                or inventory["antennapod"]["tables"] != after["antennapod"]["tables"]):
            raise SnapshotError("Opening baseline Apps changed their business inventories")
        report["proxy_after"] = proxy_settings()
        if report["proxy_after"] != report["proxy_before"]:
            raise SnapshotError("Baseline verification changed the proxy")
        report["fresh_session_id"] = getattr(getattr(device, "_driver", None), "session_id", None)
        if not report["fresh_session_id"]:
            raise SnapshotError("No fresh Appium baseline session")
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
        raise SnapshotError("Browser/podcast baseline verification failed; inspect verification/result.json")
    return report
