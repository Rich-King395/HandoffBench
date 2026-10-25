"""Narrow baseline contract for the four guest Amazon/YouTube seeds.

The local snapshot does not promise immutable remote catalog or video content.
Task-specific preparation must still validate live availability after restore.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import time
import xml.etree.ElementTree as ET


def amazon_guest_page(state):
    """Recognize the calibrated, visible signed-out account tab only."""
    package = "com.amazon.mShop.android.shopping"
    if state.get("activity") != [package + "/com.amazon.mShop.navigation.MainActivity"]:
        return False
    try:
        root = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError):
        return False
    if root.tag != "hierarchy":
        return False
    visible = []
    for node in root.iter("node"):
        if node.get("displayed") != "true":
            continue
        bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
        if not bounds:
            continue
        x1, y1, x2, y2 = map(int, bounds.groups())
        if min(x2, 1080) <= max(x1, 0) or min(y2, 2400) <= max(y1, 0):
            continue
        if node.get("package") not in {package, "com.android.systemui"}:
            return False
        if node.get("package") == package:
            visible.append(node)
    for label in ("Sign in for the best experience", "Sign in", "Create account"):
        if sum(node.get("text") == label for node in visible) != 1:
            return False
    return sum(node.get("content-desc") == "Your Amazon.com Tab 2 of 4"
               and node.get("selected") == "true" for node in visible) == 1


def normalize_online_clock(controller):
    """Use current host time for online services; never modify the host clock."""
    policy = controller.profile_contract["verification"]["time_policy"]
    if policy["kind"] != "host_before_trial":
        raise ValueError("Unsupported online clock policy")
    epoch = int(time.time())
    for key in ("auto_time", "auto_time_zone"):
        controller.shell("settings", "put", "global", key, str(policy[key]), timeout=30)
    controller.shell("su", "0", "date", "-u", "@" + str(epoch), timeout=30)
    observed = controller.shell("date", "+%s", timeout=15)
    if not re.fullmatch(r"[0-9]{10,11}", observed) or abs(int(observed) - time.time()) > policy["tolerance_seconds"]:
        raise ValueError("Online device clock normalization failed")
    return {"status": "applied", "profile": controller.profile, "kind": policy["kind"],
            "reference_epoch": epoch, "observed_epoch": int(observed),
            "utc": datetime.fromtimestamp(epoch, timezone.utc).isoformat(),
            "scope": "dedicated_online_device_before_trial"}


def verify_online_baseline(controller, output):
    from resumebench.devices.appium import AppiumDevice
    from resumebench.environments.snapshot import SnapshotError
    from resumebench.evaluation.apps.amazon_evidence import classify_amazon, PACKAGE as AMAZON
    from scripts.youtube.ui import rules as youtube_rules
    from resumebench.evaluation.checks import Checker
    from scripts.amazon.startup import guest_welcome, SKIP_TARGET

    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    factory = controller.device_factory or AppiumDevice
    device = factory(controller.serial, adb_path=controller.adb_path,
                     appium_url=controller.appium_url, width=1080, height=2400)
    report = {"passed": False, "scope": "online_guest_apps_public_baseline",
              "model_calls": 0, "profile": controller.profile, "environments": {},
              "remote_content_frozen": False}
    captures = 0

    def wait_capture(label, predicate):
        nonlocal captures
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            captures += 1
            state = device.capture(output / f"{captures:03d}-{label}", deadline=deadline)
            try:
                if predicate(state):
                    return state
            except (ValueError, RuntimeError):
                # Loading frames are not baseline evidence; retain them and
                # wait for one complete, strictly classified page.
                pass
            time.sleep(.5)
        raise SnapshotError("Online baseline UI not ready: " + label)

    try:
        for package, version in controller.profile_contract["app_versions"].items():
            report["environments"][package] = device.preflight({"app": package,
                "environment": {**controller.profile_contract["environment"], "app_version": version}},
                deadline=time.monotonic() + 60)
        report["animation_scales"] = controller.animation_settings()
        # Return only account counts, not names/tokens or the raw account dump.
        account_counts = controller.shell("sh", "-c",
            "dumpsys account | awk '/^[[:space:]]*Accounts:/{print $2}'", timeout=20)
        counts = account_counts.splitlines()
        if not counts or any(count.strip() != "0" for count in counts):
            raise SnapshotError("Guest baseline requires empty Android account inventories")
        report["android_account_count"] = 0
        report["android_account_inventories"] = len(counts)
        observed = controller.shell("date", "+%s", timeout=15)
        if not observed.isdigit() or abs(int(observed) - time.time()) > 120:
            raise SnapshotError("Online baseline device time is not current")
        report["device_epoch"] = int(observed)

        device.execute_control({"op": "activate_app", "package": AMAZON}, deadline=time.monotonic() + 30)
        def home_or_welcome(state):
            return guest_welcome(state) or classify_amazon(state)["page"] == "home"
        state = wait_capture("amazon-startup", home_or_welcome)
        if guest_welcome(state):
            device.execute_control({"op": "click", "target": dict(SKIP_TARGET)}, deadline=time.monotonic() + 30)
            report["amazon_welcome"] = "skip_sign_in_once"
        wait_capture("amazon-home", lambda s: classify_amazon(s)["page"] == "home")
        device.execute_control({"op": "click", "target": {"by": "xpath",
            "value": "//androidx.appcompat.app.ActionBar.Tab[.//*[@content-desc='Your Amazon.com Tab 2 of 4']]"}},
            deadline=time.monotonic() + 30)
        wait_capture("amazon-guest", amazon_guest_page)
        device.execute_control({"op": "click", "target": {"by": "xpath",
            "value": "//androidx.appcompat.app.ActionBar.Tab[.//*[@content-desc='Home Tab 1 of 4']]"}},
            deadline=time.monotonic() + 30)
        wait_capture("amazon-home-restored", lambda s: classify_amazon(s)["page"] == "home")
        report["amazon"] = "initialized_guest_home"

        youtube = "com.google.android.youtube"
        # Resolve the public launcher through Android. This installed version's
        # Shell$HomeActivity name is not reliably launched by activate_app.
        device._shell("am", "start", "-a", "android.intent.action.MAIN", "-c",
                      "android.intent.category.LAUNCHER", "-p", youtube,
                      deadline=time.monotonic() + 30)
        checker = Checker({"version": 10, "checks": youtube_rules()})
        state = wait_capture("youtube-home", lambda s: checker.check("home", s)["status"] == "true")
        from resumebench.evaluation.apps.youtube_evidence import read_youtube_snapshot, evaluate_youtube
        state["youtube_snapshot"] = read_youtube_snapshot(controller.adb_path, controller.serial,
                                                         2056, deadline=time.monotonic() + 30)
        report["youtube_playback"] = evaluate_youtube({"source": "android_youtube", "package": youtube,
                                                   "task_id": 2056, "kind": "initial"}, state)
        if report["youtube_playback"]["status"] != "true":
            raise SnapshotError("YouTube baseline still has an active media session")
        from scripts.youtube.environment import verify_guest_player_settings
        preferences = verify_guest_player_settings(device, output / "youtube-settings")
        expected = controller.profile_contract["verification"]["youtube_accessibility"]
        if any(preferences.get(key) != value for key, value in expected.items()):
            raise SnapshotError("YouTube player accessibility settings differ from the baseline contract")
        report["youtube_accessibility"] = {key: preferences[key] for key in expected}
        report["youtube_accessibility_evidence"] = preferences["evidence"]
        report["youtube"] = "initialized_home_no_android_account"
        report["fresh_session_id"] = device._driver.session_id
        device.execute_control({"op": "home"}, deadline=time.monotonic() + 30)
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
        (output / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    if not report["passed"]:
        raise SnapshotError("Online baseline verification failed; inspect verification/result.json")
    return report
