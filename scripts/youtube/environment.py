"""Read public YouTube accessibility preferences for the shared online baseline.

This verifier navigates settings and returns Home. It never changes a preference.
Per-trial preparation does not call it or repair a drifted baseline.
"""
from pathlib import Path
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import youtube_evidence as yt
from scripts.youtube import ui
from scripts.youtube.prepare import PreparationError, YoutubePreparer, write_json

SETTINGS_ACTIVITY = yt.PACKAGE + "/com.google.android.apps.youtube.app.settings.SettingsActivity"


def read_accessibility_settings(state):
    if state.get("activity") != [SETTINGS_ACTIVITY]:
        raise PreparationError("youtube_accessibility_wrong_activity")
    xml = state.get("xml")
    visible = yt.visible_nodes(xml)
    # Use one tree for identity comparisons while checking the calibrated
    # controls' visibility and package with the same visible-node contract.
    root = ET.fromstring(xml)
    visible_attributes = [node.attrib for node in visible]
    parents = {child: parent for parent in root.iter() for child in parent}

    def titles(text):
        return [node for node in root.iter() if node.attrib in visible_attributes
                and node.get("resource-id") == "android:id/title" and node.get("text") == text]

    player, hide = titles("Accessibility player"), titles("Hide player controls")
    if len(player) != 1 or len(hide) != 1:
        raise PreparationError("youtube_accessibility_preference_not_unique")
    row = parents.get(parents.get(player[0]))
    switch = [] if row is None else [node for node in row.iter() if node.attrib in visible_attributes
        and node.get("resource-id") == "android:id/switch_widget" and node.get("checkable") == "true"]
    hide_row = parents.get(hide[0])
    summary = [] if hide_row is None else [node for node in hide_row.iter() if node.attrib in visible_attributes
        and node.get("resource-id") == "android:id/summary"]
    if len(switch) != 1 or switch[0].get("checked") != "true" or len(summary) != 1 or summary[0].get("text") != "Never":
        raise PreparationError("youtube_accessibility_player_must_be_enabled_with_never_timeout")
    return {"accessibility_player": True, "hide_player_controls": "Never"}


def verify_guest_player_settings(device, directory, *, timeout=150):
    """Caller owns the session; return preferences plus the verified Home state."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False)
    report = {"scope": "youtube_public_accessibility_baseline_verification", "model_calls": 0, "passed": False}
    worker = YoutubePreparer(device, 2056, directory, report, timeout=timeout)
    try:
        worker.home()
        worker.click(ui.selector(description="You"))
        worker.capture("guest_you")
        worker.click(ui.selector(description="Settings"))
        worker.capture("public_settings")
        worker.click(ui.selector(xpath="//*[@package='" + yt.PACKAGE
                                 + "' and @resource-id='android:id/title' and @text='Accessibility']"))
        state = worker.capture("accessibility_preferences")
        preferences = read_accessibility_settings(state)
        home = worker.home()
        report.update(passed=True, preferences=preferences, final_state_path=home["directory"] + "/state.json")
        return {**preferences, "state": home, "evidence": state["directory"] + "/state.json"}
    finally:
        write_json(directory / "result.json", report)
