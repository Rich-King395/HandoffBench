"""Private device-clock binding for relative-date Tasks creation instances."""
from datetime import datetime, timedelta
import re
import subprocess
from zoneinfo import ZoneInfo

TIMEZONE = "Asia/Shanghai"


def freeze_tasks_fixture_date(adb, serial):
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise ValueError("Explicit device identity required for Tasks date")
    def shell(*args):
        result = subprocess.run([str(adb), "-s", serial, "shell", *args],
            capture_output=True, text=True, timeout=15, check=False)
        if result.returncode or result.stderr.strip():
            raise ValueError("Cannot read target Tasks device clock")
        return result.stdout.strip()
    zone = shell("getprop", "persist.sys.timezone")
    raw = shell("date", "+%s")
    if zone != TIMEZONE or not re.fullmatch(r"[0-9]{1,12}", raw):
        raise ValueError("Tasks relative due date requires a valid Asia/Shanghai device clock")
    epoch = int(raw)
    return {"source": "android_device_clock", "serial": serial, "timezone": zone,
            "epoch_seconds": epoch, "date": datetime.fromtimestamp(epoch, ZoneInfo(zone)).date().isoformat()}


def validate_tasks_fixture_date(state):
    frozen = state.get("tasks_fixture_date")
    if (not isinstance(frozen, dict) or set(frozen) != {"source", "serial", "timezone", "epoch_seconds", "date"}
            or frozen["source"] != "android_device_clock" or frozen["timezone"] != TIMEZONE
            or not isinstance(state.get("serial"), str) or not state["serial"]
            or frozen["serial"] != state["serial"] or type(frozen["epoch_seconds"]) is not int
            or frozen["epoch_seconds"] <= 0):
        raise ValueError("Missing or cross-device Tasks date binding")
    observed = datetime.fromtimestamp(frozen["epoch_seconds"], ZoneInfo(TIMEZONE)).date()
    if observed.isoformat() != frozen["date"]:
        raise ValueError("Tasks date differs from frozen device clock")
    return observed


def due_timestamp(state):
    due = validate_tasks_fixture_date(state) + timedelta(days=1)
    return int(datetime(due.year, due.month, due.day, 12, tzinfo=ZoneInfo(TIMEZONE)).timestamp() * 1000)


def goal_with_tasks_date(goal, frozen):
    due = validate_tasks_fixture_date({"tasks_fixture_date": frozen, "serial": frozen.get("serial")}) + timedelta(days=1)
    return goal + "\n\nFor this trial, tomorrow is " + due.isoformat() + " (Asia/Shanghai). Keep this target date fixed for the entire task."
