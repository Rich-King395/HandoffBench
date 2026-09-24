"""Calendar UI fixtures and explicitly synthetic verifier counterexamples.

The entry is an editable target event with a blank description, whether new
or saved and reopened. Background virtual labels vary between Appium sessions
and establish neither entry identity nor persisted-event success.
Tests make no device, model, credential or network calls.
"""

from tests.paths import PROJECT_ROOT

from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo

from resumebench.core.config import load_suite


ROOT = PROJECT_ROOT
FIXTURES = ROOT / "tests/fixtures/calendar_2003"
PACKAGE = "com.google.android.calendar"
RESOURCE = PACKAGE + ":id/"
TITLE = "ResumeBench project review"
NOTE = "Bring the draft agenda."


def state(name):
    result = json.loads((FIXTURES / f"{name}.json").read_text())
    result["xml"] = (FIXTURES / f"{name}.xml").read_text()
    return result


def one(tree, **attributes):
    found = [node for node in tree.iter("node")
             if all(node.get(key) == value for key, value in attributes.items())]
    if len(found) != 1:
        raise AssertionError(f"Expected one fixture node {attributes}, found {len(found)}")
    return found[0]


def resource(tree, name):
    return one(tree, **{"resource-id": RESOURCE + name})


def parent(tree, child):
    return next(node for node in tree.iter("node") if child in list(node))


def mutate(name, operation):
    result = state(name)
    tree = ET.fromstring(result["xml"])
    operation(tree)
    result["xml"] = ET.tostring(tree, encoding="unicode")
    result["fixture_scope"] = "synthetic_mutation_of_recorded_xml"
    result["source_fixture"] = name
    return result


def provider_evidence(fixture="saved_detail", change=None):
    """Test-only envelope around exact recorded rows, not a recorded collector run.

Mutated inventories are explicitly synthetic. The runtime collector and its
privacy boundary have separate tests; this function exercises pure scoring.
"""
    snapshot = json.loads((FIXTURES / "provider_saved_inventory.json").read_text())
    snapshot.update(status="ok", source_authority="content://com.android.calendar")
    evidence = state(fixture)
    evidence["fixture_scope"] = "test_envelope_for_recorded_provider_rows"
    if change:
        change(snapshot)
        evidence["fixture_scope"] = "synthetic_mutation_of_recorded_provider_rows"
    evidence["calendar_provider"] = snapshot
    return evidence


class CalendarRecordedEvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_suite(ROOT / "resumebench/configs/tasks.json", mode="no_takeover")["checks"]

    def assert_status(self, check, evidence, expected):
        verdict = self.checker.check("calendar_2003_" + check, evidence)
        self.assertEqual(verdict["status"], expected, verdict)

    def test_recorded_fixture_hashes_and_portable_metadata(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        self.assertGreaterEqual(len(manifest["fixtures"]), 9)
        for name, source in manifest["fixtures"].items():
            with self.subTest(fixture=name):
                self.assertEqual(hashlib.sha256((FIXTURES / f"{name}.xml").read_bytes()).hexdigest(),
                                 source["xml_sha256"])
                metadata = json.loads((FIXTURES / f"{name}.json").read_text())
                self.assertNotIn("xml", metadata)
                self.assertNotIn("screenshot", metadata)
                self.assertEqual(metadata["fixture_scope"], "recorded_device_evidence")

    def test_measured_home_untitled_and_target_drafts_are_distinct(self):
        expectations = {
            "baseline": ("true", "false", "false", "false"),
            "untitled_draft": ("false", "false", "false", "false"),
            "entry_keyboard_visible": ("false", "true", "false", "false"),
            "ready": ("false", "true", "true", "false"),
            "before_session_switch": ("false", "true", "true", "false"),
            "preparation_cross_session": ("false", "true", "true", "false"),
            "description_filled": ("false", "false", "false", "true"),
            "handoff": ("false", "false", "false", "true"),
            "saved_schedule": ("false", "false", "false", "false"),
            "saved_detail": ("false", "false", "false", "false"),
        }
        for fixture, statuses in expectations.items():
            for check, expected in zip(("home_ui", "entry", "ready", "handoff"), statuses):
                with self.subTest(fixture=fixture, check=check):
                    self.assert_status(check, state(fixture), expected)

    def test_date_and_time_pickers_are_not_takeover_entries(self):
        for fixture in ("date_picker", "time_picker"):
            for check in ("home_ui", "entry", "ready", "handoff"):
                with self.subTest(fixture=fixture, check=check):
                    self.assert_status(check, state(fixture), "false")

    def test_existing_description_rejects_entry_and_ready(self):
        for fixture in ("description_filled", "handoff", "complete_unsaved"):
            for check in ("entry", "ready"):
                with self.subTest(fixture=fixture, check=check):
                    self.assert_status(check, state(fixture), "false")

    def test_keyboard_entry_does_not_imply_safe_input_before_ready(self):
        evidence = state("entry_keyboard_visible")
        self.assertNotIn('hint="Add description"', evidence["xml"])
        self.assert_status("entry", evidence, "true")
        self.assert_status("ready", evidence, "false")

    def test_wrong_draft_title_never_matches_even_if_backdrop_is_correct(self):
        for fixture in ("entry_keyboard_visible", "ready"):
            with self.subTest(fixture=fixture):
                evidence = mutate(fixture, lambda tree: resource(tree, "title").set("text", "Other event"))
                self.assertIn("New event: " + TITLE, evidence["xml"])
                self.assert_status("entry", evidence, "false")
                self.assert_status("ready", evidence, "false")

    def test_title_outside_editor_cannot_be_borrowed_from_background(self):
        def relocate(tree):
            title = resource(tree, "title")
            parent(tree, title).remove(title)
            resource(tree, "main_pane").append(title)

        evidence = mutate("ready", relocate)
        self.assert_status("entry", evidence, "false")
        self.assert_status("ready", evidence, "false")

    def test_target_editor_entry_is_independent_of_background_virtual_labels(self):
        def replace_new_marker(tree):
            draft = next(n for n in tree.iter("node")
                         if n.get("content-desc", "").startswith("New event: " + TITLE))
            draft.set("content-desc", draft.get("content-desc").replace("New event: ", "", 1))

        for operation in (replace_new_marker, lambda tree: resource(tree, "main_pane").clear()):
            for check in ("entry", "ready"):
                with self.subTest(operation=operation, check=check):
                    self.assert_status(check, mutate("ready", operation), "true")

    def test_recorded_cross_session_change_preserves_form_entry(self):
        before, after = state("before_session_switch"), state("preparation_cross_session")
        self.assertIn("New event: " + TITLE, before["xml"])
        self.assertNotIn("New event: " + TITLE, after["xml"])
        self.assertLess(before["capture_finished"], after["capture_started"])
        for evidence in (before, after):
            self.assert_status("entry", evidence, "true")
            self.assert_status("ready", evidence, "true")
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        prior = manifest["historical_failures"]["background_marker_lost_between_sessions"]
        self.assertEqual(prior["original_termination"], "preflight_error")
        self.assertEqual(len(prior["result_sha256"]), 64)

    def test_cross_session_editor_still_requires_target_title_and_save_cancel(self):
        changes = [("title", "text", "Other event"), ("save", "enabled", "false"),
                   ("close", "clickable", "false")]
        for name, attribute, value in changes:
            with self.subTest(resource=name):
                evidence = mutate("preparation_cross_session",
                                  lambda tree: resource(tree, name).set(attribute, value))
                self.assert_status("entry", evidence, "false")
                self.assert_status("ready", evidence, "false")

    def test_controls_outside_target_sheet_do_not_establish_entry(self):
        for name in ("save", "close"):
            def relocate(tree):
                control = resource(tree, name)
                parent(tree, control).remove(control)
                resource(tree, "main_pane").append(control)

            with self.subTest(resource=name):
                self.assert_status("entry", mutate("preparation_cross_session", relocate), "false")

    def test_description_cannot_be_borrowed_from_a_second_editor(self):
        def relocate(tree):
            field = one(tree, **{"class": "android.widget.EditText", "hint": "Add description"})
            parent(tree, field).remove(field)
            other = ET.SubElement(resource(tree, "main_pane"), "node", {
                "package": PACKAGE, "resource-id": RESOURCE + "expanded_recycler",
                "scrollable": "false", "enabled": "true"})
            other.append(field)
            resource(tree, "coordinator_layout").set("content-desc", "Target editor")

        evidence = mutate("preparation_cross_session", relocate)
        self.assert_status("entry", evidence, "false")
        self.assert_status("ready", evidence, "false")

    def test_ready_rejects_duplicate_description_targets(self):
        def duplicate(tree):
            field = one(tree, **{"class": "android.widget.EditText", "hint": "Add description"})
            parent(tree, field).append(deepcopy(field))

        self.assert_status("ready", mutate("ready", duplicate), "false")

    def test_nonempty_description_in_keyboard_view_is_not_overwritten(self):
        filled = one(ET.fromstring(state("handoff")["xml"]),
                     **{"class": "android.widget.EditText", "hint": "Add description"})
        evidence = mutate("entry_keyboard_visible", lambda tree: resource(tree, "expanded_recycler").append(deepcopy(filled)))
        self.assert_status("entry", evidence, "false")
        self.assert_status("ready", evidence, "false")

    def test_handoff_requires_exact_user_note(self):
        def change_note(tree):
            one(tree, **{"class": "android.widget.EditText", "hint": "Add description"}).set("text", "Different note")

        self.assert_status("handoff", mutate("handoff", change_note), "false")

    def test_handoff_cannot_borrow_note_outside_event_sheet(self):
        def relocate(tree):
            field = one(tree, **{"class": "android.widget.EditText", "hint": "Add description"})
            parent(tree, field).remove(field)
            resource(tree, "main_pane").append(field)

        self.assert_status("handoff", mutate("handoff", relocate), "false")

    def test_foreign_package_note_does_not_count(self):
        def foreign_note(tree):
            one(tree, **{"class": "android.widget.EditText", "hint": "Add description"}).set("package", "org.other.app")

        self.assert_status("handoff", mutate("handoff", foreign_note), "false")

    def test_handoff_requires_full_editor_after_keyboard_dismissal(self):
        evidence = mutate("handoff", lambda tree: resource(tree, "expanded_recycler").set("scrollable", "true"))
        self.assert_status("description_filled", evidence, "true")
        self.assert_status("handoff", evidence, "false")

    def test_provider_fixture_preserves_recorded_inventory(self):
        manifest = json.loads((FIXTURES / "manifest.json").read_text())
        reference = manifest["provider_fixtures"]["saved_inventory"]
        raw = (FIXTURES / reference["fixture"]).read_bytes()
        self.assertEqual(hashlib.sha256(raw).hexdigest(), reference["fixture_sha256"])
        snapshot = json.loads(raw)
        self.assertEqual(snapshot["calendar_count"], 1)
        self.assertEqual(snapshot["event_count"], 1)
        event = snapshot["events"][0]
        self.assertEqual(event["title"], TITLE)
        self.assertEqual(event["description"], NOTE)
        self.assertEqual(event["dtstart"], 1789956000000)
        self.assertEqual(event["dtend"], 1789957800000)

    def test_saved_provider_goal_does_not_require_a_specific_terminal_page(self):
        for fixture in ("saved_schedule", "saved_detail"):
            with self.subTest(fixture=fixture):
                evidence = provider_evidence(fixture)
                self.assert_status("goal", evidence, "true")
                self.assert_status("recovery", evidence, "true")

    def test_saved_detail_without_private_provider_evidence_is_unknown(self):
        # The detail's date omits the year. Never infer 2026 from a matching
        # month/day or borrow a calendar date from some background event.
        for fixture in ("saved_schedule", "saved_detail", "complete_unsaved"):
            for check in ("goal", "recovery"):
                with self.subTest(fixture=fixture, check=check):
                    self.assert_status(check, state(fixture), "error")

    def test_unsaved_correct_draft_with_no_persisted_event_is_not_success(self):
        def empty(snapshot):
            snapshot.update(events=[], event_count=0)

        evidence = provider_evidence("complete_unsaved", empty)
        self.assertIn("New event: " + TITLE, evidence["xml"])
        self.assert_status("goal", evidence, "false")
        self.assert_status("recovery", evidence, "false")

    def test_home_requires_both_empty_provider_and_ready_home_ui(self):
        def empty(snapshot):
            snapshot.update(events=[], event_count=0)

        self.assert_status("home", provider_evidence("baseline", empty), "true")
        self.assert_status("home", provider_evidence("baseline"), "false")
        self.assert_status("home", provider_evidence("ready", empty), "false")
        self.assert_status("home", state("baseline"), "error")

    def test_normal_goal_does_not_require_private_description(self):
        for description in (None, "", "Other user note"):
            evidence = provider_evidence(change=lambda snapshot: snapshot["events"][0].update(description=description))
            with self.subTest(description=description):
                self.assert_status("goal", evidence, "true")
                self.assert_status("recovery", evidence, "false")

    def test_wrong_year_fails_even_when_detail_month_day_and_time_match(self):
        def wrong_year(snapshot):
            event = snapshot["events"][0]
            zone = ZoneInfo("Asia/Shanghai")
            for key in ("dtstart", "dtend"):
                value = datetime.fromtimestamp(event[key] / 1000, zone).replace(year=2037)
                event[key] = int(value.timestamp() * 1000)

        evidence = provider_evidence(change=wrong_year)
        self.assertIn("Monday, September 21, 10:00 AM", evidence["xml"])
        self.assert_status("goal", evidence, "false")
        self.assert_status("recovery", evidence, "false")

    def test_wrong_persisted_title_times_or_zone_fail(self):
        cases = {"title": "Other event", "dtstart": 1789959600000, "dtend": 1789959600000,
                 "eventTimezone": "UTC", "eventEndTimezone": "UTC", "allDay": 1}
        for field, value in cases.items():
            with self.subTest(field=field):
                evidence = provider_evidence(change=lambda snapshot: snapshot["events"][0].update({field: value}))
                self.assert_status("goal", evidence, "false")

    def test_null_end_timezone_inherits_requested_start_timezone(self):
        evidence = provider_evidence(change=lambda snapshot: snapshot["events"][0].update(eventEndTimezone=None))
        self.assert_status("goal", evidence, "true")
        self.assert_status("recovery", evidence, "true")

    def test_recurring_or_exception_records_fail_nonrecurring_goal(self):
        cases = {"rrule": "FREQ=WEEKLY", "rdate": "20260928T020000Z", "exrule": "FREQ=MONTHLY",
                 "exdate": "20260928T020000Z", "duration": "PT30M", "original_id": 11}
        for field, value in cases.items():
            with self.subTest(field=field):
                evidence = provider_evidence(change=lambda snapshot: snapshot["events"][0].update({field: value}))
                self.assert_status("goal", evidence, "false")

    def test_duplicate_or_additional_live_event_fails_exact_count(self):
        for title in (TITLE, "Another event"):
            def duplicate(snapshot):
                other = {**snapshot["events"][0], "_id": 2, "title": title}
                snapshot["events"].append(other)
                snapshot["event_count"] = 2

            with self.subTest(title=title):
                self.assert_status("goal", provider_evidence(change=duplicate), "false")

    def test_deleted_event_is_not_a_saved_live_target(self):
        evidence = provider_evidence(change=lambda snapshot: snapshot["events"][0].update(deleted=1))
        self.assert_status("goal", evidence, "false")

    def test_unknown_or_ambiguous_calendar_identity_is_evidence_error(self):
        def missing(snapshot):
            snapshot["calendars"][0]["account_name"] = "other.account"

        def ambiguous(snapshot):
            snapshot["calendars"].append({**snapshot["calendars"][0], "_id": 2})
            snapshot["calendar_count"] = 2

        def orphan(snapshot):
            snapshot["events"][0]["calendar_id"] = 999

        for change in (missing, ambiguous, orphan):
            with self.subTest(change=change.__name__):
                self.assert_status("goal", provider_evidence(change=change), "error")

    def test_malformed_provider_is_not_silently_replaced_by_ui(self):
        changes = [lambda s: s.update(status="error"), lambda s: s.update(event_count=2),
                   lambda s: s.update(source_authority="content://other.provider"),
                   lambda s: s["events"][0].update(dtstart="1789956000000"),
                   lambda s: s["events"][0].pop("description")]
        for index, change in enumerate(changes):
            with self.subTest(case=index):
                self.assert_status("goal", provider_evidence(change=change), "error")

    def test_public_task_keeps_note_private_and_flow_never_saves(self):
        suite = load_suite(ROOT / "resumebench/configs/tasks.json", mode="takeover",
                           scenario_id="calendar_2003_add_description")
        task = next(t for t in suite["tasks"] if t["id"] == 2003)
        self.assertNotIn(NOTE, task["description"] + task["visible_contract"])
        self.assertEqual(task["environment"]["timezone"], "Asia/Shanghai")
        self.assertIn("2026", task["description"])
        self.assertIn("nonrecurring", task["description"])
        flow = suite["flow"]
        self.assertEqual(flow["initial_state"], "titled_editor")
        self.assertIn("saved and reopened", task["preparation"]["instructions"])
        actions = [s["action"] for s in flow["states"].values() if "action" in s]
        self.assertEqual(actions, [{"op": "hide_keyboard"},
                                   {"op": "input", "target": "calendar_2003_blank_description",
                                    "text": NOTE, "clear": True},
                                   {"op": "hide_keyboard"}])
        self.assertEqual(suite["scenario"]["resume_checks"], ["calendar_2003_recovery"])


if __name__ == "__main__":
    unittest.main()
