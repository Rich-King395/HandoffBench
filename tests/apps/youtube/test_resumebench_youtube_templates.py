"""Task-specific UI, immutable reader, and guest autoplay regression checks."""
from copy import deepcopy
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import youtube_filter_evidence as f
from resumebench.evaluation.checks import Checker
from resumebench.core.config import load_suite
from scripts.youtube import templates_config as config

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures/youtube_templates"


def page(name):
    return {"xml": (FIXTURES / (name + ".xml")).read_text(), "activity": [config.SETTINGS_ACTIVITY if name.startswith("autoplay") else f.ACTIVITY]}


def type_options(value):
    state = page("type-choices-all")
    root = ET.fromstring(state["xml"])
    for node in root.iter("node"):
        if node.get("resource-id") == f.PREFIX + "spinner_dropdown_item":
            node.set("checked", str(node.get("text") == value).lower())
    state["xml"] = ET.tostring(root, encoding="unicode")
    return state


class ReadDevice:
    def __init__(self, value):
        dialog = page("filter-all" if value == "All" else "filter-videos")
        self.states = iter([page("results"), page("more"), dialog, type_options(value), dialog, page("results")])
        self.actions = []
    def capture(self, directory, deadline=None):
        return next(self.states)
    def execute_control(self, action, deadline=None):
        self.actions.append(deepcopy(action))
        return {"success": True}


class YoutubeTemplateTests(unittest.TestCase):
    def setUp(self):
        self.fragment = config.fragment()
        self.checker = Checker({"version": 10, "checks": self.fragment["checks"]})

    def test_autoplay_goal_does_not_mistake_other_off_switches_for_autoplay(self):
        self.assertEqual(self.checker.check("youtube_2061_goal", page("autoplay-on"))["status"], "false")
        self.assertEqual(self.checker.check("youtube_2061_goal", page("autoplay-off"))["status"], "true")
        self.assertEqual(self.checker.check("youtube_2061_entry", page("autoplay-on"))["status"], "true")
        self.assertEqual(self.checker.check("youtube_2061_entry", page("autoplay-off"))["status"], "false")

    def test_foreign_preference_title_and_wrong_activity_do_not_count(self):
        original = page("autoplay-off")
        changed = {**original, "xml": original["xml"].replace('text="Autoplay next video"', 'text="Another preference"')}
        self.assertEqual(self.checker.check("youtube_2061_goal", changed)["status"], "false")
        self.assertEqual(self.checker.check("youtube_2061_goal", {**original, "activity": [f.ACTIVITY]})["status"], "false")

    def test_takeover_entry_requires_exact_query_results_not_filter_dialog(self):
        for filename, expected in (("filter-all", "false"), ("type-choices-all", "false"), ("filter-videos", "false"), ("results", "true")):
            with self.subTest(filename=filename):
                self.assertEqual(self.checker.check("youtube_2060_entry", page(filename))["status"], expected)

    def test_reader_requires_actual_checked_choice_and_cancels_without_applying(self):
        for selected, expected in (("All", "false"), ("Videos", "true")):
            with self.subTest(selected=selected), tempfile.TemporaryDirectory() as temp:
                device = ReadDevice(selected)
                snapshot = f.read_youtube_filter_snapshot(device, Path(temp) / "read")
                state = {f.SOURCE: snapshot}
                result = f.check_youtube_filter(self.fragment["checks"]["youtube_2060_goal"], state)
                self.assertEqual(result["status"], expected, result)
                self.assertEqual(device.actions, f.READ_ACTIONS)
                self.assertTrue(snapshot["restored"])
                self.assertNotIn('"value": "' + f.PREFIX + 'apply"', repr(device.actions))

    def test_missing_private_proof_is_error_even_if_result_page_looks_correct(self):
        self.assertEqual(self.checker.check("youtube_2060_goal", page("results"))["status"], "error")

    def test_undeclared_mutation_unrestored_page_and_tampered_checked_choice_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            snapshot = f.read_youtube_filter_snapshot(ReadDevice("Videos"), Path(temp) / "read")
        mutants = []
        changed = deepcopy(snapshot); changed["restored"] = False; mutants.append(changed)
        changed = deepcopy(snapshot); changed["actions"][-1]["action"] = {"op": "click", "target": {"by": "id", "value": f.PREFIX + "apply"}}; mutants.append(changed)
        changed = deepcopy(snapshot); changed["selection"]["choices"]["All"] = True; mutants.append(changed)
        changed = deepcopy(snapshot); changed["captures"][-1]["query"] = "another query"; mutants.append(changed)
        for changed in mutants:
            self.assertEqual(f.check_youtube_filter(self.fragment["checks"]["youtube_2060_goal"], {f.SOURCE: changed})["status"], "error")

    def test_dropdown_must_expose_exactly_one_checked_choice(self):
        state = type_options("Videos")
        state["xml"] = state["xml"].replace('checked="true"', 'checked="false"')
        with self.assertRaises(f.YoutubeFilterEvidenceError):
            f.classify_youtube_filter(state)

    def test_fragments_load_both_modes_without_relaxing_legacy_private_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            config.write_fragments(temp)
            for mode, scenario in (("no_takeover", None), ("takeover", config.FILTER_SCENARIO), ("takeover", config.AUTOPLAY_SCENARIO)):
                suite = load_suite(Path(temp) / "tasks.json", mode=mode, scenario_id=scenario)
                self.assertEqual([task["id"] for task in suite["tasks"]], [2060, 2061])


if __name__ == "__main__":
    unittest.main()
