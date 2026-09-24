"""Reject accessibility preference drift before capturing an online baseline."""
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import youtube_evidence as yt
from scripts.youtube.environment import read_accessibility_settings, SETTINGS_ACTIVITY
from scripts.youtube.prepare import PreparationError


def state(*, checked="true", timeout="Never", unrelated_never=False):
    root = ET.Element("hierarchy")
    def node(parent, **attrs):
        return ET.SubElement(parent, "node", {"package": yt.PACKAGE, "bounds": "[1,1][100,100]", **attrs})
    player_row = node(root)
    title_container = node(player_row)
    node(title_container, **{"resource-id": "android:id/title", "text": "Accessibility player"})
    node(player_row, **{"resource-id": "android:id/switch_widget", "checkable": "true", "checked": checked})
    hide_row = node(root)
    node(hide_row, **{"resource-id": "android:id/title", "text": "Hide player controls"})
    node(hide_row, **{"resource-id": "android:id/summary", "text": timeout})
    if unrelated_never:
        node(root, **{"resource-id": "android:id/summary", "text": "Never"})
    return {"xml": ET.tostring(root, encoding="unicode"), "activity": [SETTINGS_ACTIVITY]}


class YoutubeAccessibilityBaselineTests(unittest.TestCase):
    def test_both_declared_preferences_are_required(self):
        self.assertEqual(read_accessibility_settings(state()),
                         {"accessibility_player": True, "hide_player_controls": "Never"})
        for data in (state(checked="false"), state(timeout="3 seconds"),
                     state(timeout="3 seconds", unrelated_never=True)):
            with self.assertRaises(PreparationError):
                read_accessibility_settings(data)

    def test_an_unrelated_or_hidden_page_does_not_prove_settings(self):
        other = state(); other["activity"] = [yt.ACTIVITY]
        hidden = state(); hidden["xml"] = hidden["xml"].replace('text="Never"', 'text="Never" displayed="false"')
        for data in (other, hidden):
            with self.assertRaises(PreparationError):
                read_accessibility_settings(data)


if __name__ == "__main__":
    unittest.main()
