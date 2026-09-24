"""Private Calendar observations bound to the device's local date.

No model receives this clock evidence. Both reads surround the original UI
capture; the XML and screenshot are kept unchanged. Recorded/custom devices
without the Android shell capability may supply their own clock-bound state.
Absent clock evidence never validates a relative saved-event date.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import time

from resumebench.devices.android import DeviceError

PACKAGE = "com.google.android.calendar"


def _read_clock(device, deadline):
    timezone = device._shell("getprop", "persist.sys.timezone", deadline=deadline).decode().strip()
    epoch = device._shell("date", "+%s", deadline=deadline).decode().strip()
    if not re.fullmatch(r"[0-9]{1,12}", epoch) or not timezone:
        raise DeviceError("Calendar device clock evidence is malformed")
    return {"epoch_seconds": int(epoch), "timezone": timezone}


def capture_calendar_state(device, directory, *, deadline=None):
    """Capture unchanged UI with a persisted, private device-clock bracket."""
    if not callable(getattr(type(device), "_shell", None)):
        return device.capture(directory, deadline=deadline)
    if deadline is None:
        deadline = time.monotonic() + device.DEFAULT_OPERATION_SECONDS
    before = _read_clock(device, deadline)
    state = device.capture(directory, deadline=deadline)
    after = _read_clock(device, deadline)
    evidence = {"source": "android_device_clock", "serial": state["serial"],
                "directory": state["directory"], "before": before, "after": after,
                "xml_sha256": hashlib.sha256(state["xml"].encode("utf-8")).hexdigest()}
    state = {**state, "calendar_device_time": evidence}
    output = Path(directory)
    (output / "calendar-device-time.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    (output / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return state
