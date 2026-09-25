"""Device-relative one-event instances: no host-clock assumptions or identity resets."""

from copy import deepcopy
from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
from zoneinfo import ZoneInfo
from scripts.calendar.operation_contract import (
    validate_record,
    contract_for_date,
    read_device_contract,
)
from scripts.calendar.operation_fixture import assert_fixture, CalendarOperationFixture
from scripts.calendar.instance_config import build, reference_plan
from scripts.calendar.calendar_fixture import FixtureError
from scripts.calendar.prepare_calendar_operation import CalendarOperationPreparer
from resumebench.evaluation.apps.calendar_instance_date import (
    resolve_instance_calendar_rule,
    goal_with_frozen_calendar_date,
    DECLARATION,
)
from resumebench.evaluation.checks import Checker
from resumebench.agents.reference import validate_plan
from tests.apps.contacts.test_resumebench_contacts_instances import base_config
from tests.apps.calendar.test_resumebench_calendar_fixture import owned_inventory
from tests.apps.calendar.test_resumebench_calendar_instances import frozen_state

RECORDS = json.loads(
    (Path(__file__).parent / "fixtures/operation-instance-records.json").read_text()
)


def inventory(record, which="goal", *, device_date="2026-09-20", description=None):
    contract = contract_for_date(record, device_date)
    state = owned_inventory(event=which is not None)
    if which:
        event = state["events"][0]
        time = contract["known"][which]
        event.update(
            title=contract["title"],
            description=contract["note"] if description is None else description,
            dtstart=time.start_ms,
            dtend=time.end_ms,
        )
    state.update(status="ok", source_authority="content://com.android.calendar")
    return state


class CalendarOperationInstancesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = base_config()
        cls.fragment = build(cls.base, RECORDS)
        cls.checker = Checker(
            {"version": cls.base["checks"]["version"], "checks": cls.fragment["checks"]}
        )

    def test_contract_reads_emulator_clock_and_targets_next_day(self):
        for row in RECORDS:
            reader = Mock(device="emulator-fixture")
            epoch = int(
                datetime(2026, 12, 31, 12, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()
            )
            reader.shell.side_effect = ["Asia/Shanghai", str(epoch), str(epoch + 2)]
            c = read_device_contract(reader, row)
            self.assertEqual(c["device_date"], "2026-12-31")
            self.assertEqual(c["event_date"], "2027-01-01")
            self.assertEqual(c["clock"]["device"], "emulator-fixture")

    def test_date_declaration_rejects_boolean_offset(self):
        from resumebench.evaluation.apps.calendar_instance_date import (
            validate_device_date_rule,
        )

        row = deepcopy(RECORDS[0])
        row["parameters"]["date"]["offset_days"] = True
        with self.assertRaises(ValueError):
            validate_record(row)
        with self.assertRaises(ValueError):
            validate_device_date_rule(
                {
                    "package": "com.google.android.calendar",
                    "calendar_device_date": {**DECLARATION, "offset_days": True},
                }
            )

    def test_clock_rejects_midnight_crossing(self):
        reader = Mock(device="emulator-fixture")
        epoch = int(
            datetime(
                2026, 9, 20, 23, 59, 59, tzinfo=ZoneInfo("Asia/Shanghai")
            ).timestamp()
        )
        reader.shell.side_effect = ["Asia/Shanghai", str(epoch), str(epoch + 2)]
        with self.assertRaises(ValueError):
            read_device_contract(reader, RECORDS[0])

    def test_render_preserves_seed_and_only_one_scenario(self):
        before = deepcopy(self.base)
        fragment = build(self.base, RECORDS)
        self.assertEqual(self.base, before)
        self.assertEqual(len(fragment["scenarios"]["scenarios"]), 2)
        creation, editing = fragment["scenarios"]["scenarios"]
        self.assertIn("ResumeBench equipment check", creation["user_intent"])
        self.assertNotIn("project review", creation["user_intent"])
        self.assertIn("2:00 PM", editing["user_intent"])
        self.assertIn("3:00 PM ending", editing["user_intent"])
        self.assertNotIn("4 PM", editing["user_intent"])
        self.assertFalse(any("rollback" in key for key in fragment["checks"]))
        self.assertEqual(
            fragment["locators"]["calendar_2129_hour_target"]["value"], "2"
        )
        for row, recipe in zip(RECORDS, fragment["recipes"]):
            self.assertEqual(
                [s["id"] for s in recipe["scenarios"]], [row["scenario_id"]]
            )

    def test_creation_has_no_stale_seed_times_or_takeover_note(self):
        fragment = build(self.base, [RECORDS[0]])
        encoded = json.dumps(fragment)
        for stale in (
            "ResumeBench project review",
            "Bring the draft agenda.",
            "10:00 AM",
            "10:30 AM",
            "1789956000000",
            "1789957800000",
        ):
            self.assertNotIn(stale, encoded)
        goal = fragment["checks"]["calendar_2128_goal"]["event"]
        expected = contract_for_date(RECORDS[0], DECLARATION["reference_date"])["goal"]
        self.assertEqual(
            (goal["start_ms"], goal["end_ms"]), (expected.start_ms, expected.end_ms)
        )
        self.assertEqual(
            fragment["checks"]["calendar_2128_recovery"]["event"]["description"],
            "Bring the inventory sheet.",
        )

    def test_frozen_goal_date_matches_event_and_survives_later_observations(self):
        for row in RECORDS:
            key = f"calendar_{row['task_id']}_goal"
            rule = self.fragment["checks"][key]
            state = frozen_state()
            resolved = resolve_instance_calendar_rule(rule, state)
            expected = contract_for_date(row, "2026-09-20")["goal"]
            self.assertEqual(resolved["event"]["start_ms"], expected.start_ms)
            goal = goal_with_frozen_calendar_date(
                row["description"], rule, state["calendar_fixture_date"]
            )
            self.assertIn("2026-09-21", goal)
            self.assertNotIn(row["parameters"]["note"], goal)
            self.assertEqual(
                goal_with_frozen_calendar_date(
                    "unchanged", {"calendar_device_date": DECLARATION}, None
                ),
                "unchanged",
            )
            with self.assertRaises(ValueError):
                goal_with_frozen_calendar_date("goal", rule, None)

    def test_wrong_day_duplicate_and_recreated_event_fail(self):
        for row in RECORDS:
            key = f"calendar_{row['task_id']}_goal"
            state = frozen_state()
            state["calendar_provider"] = inventory(row)
            if row["source_task_id"] == 2006:
                state["initial_calendar_provider"] = inventory(row, "initial")
            self.assertEqual(self.checker.check(key, state)["status"], "true")
            for kind in ("day", "duplicate", "name"):
                broken = deepcopy(state)
                events = broken["calendar_provider"]["events"]
                if kind == "day":
                    events[0]["dtstart"] += 86400000
                    events[0]["dtend"] += 86400000
                elif kind == "duplicate":
                    events.append({**events[0], "_id": 999})
                    broken["calendar_provider"]["event_count"] = 2
                else:
                    events[0]["title"] = "ResumeBench other instance"
                self.assertEqual(self.checker.check(key, broken)["status"], "false")
            if row["source_task_id"] == 2006:
                state["calendar_provider"]["events"][0]["_id"] = 999
                self.assertEqual(self.checker.check(key, state)["status"], "false")

    def test_recovery_creation_requires_retained_user_description(self):
        row = RECORDS[0]
        state = frozen_state()
        state["calendar_provider"] = inventory(row, description="")
        self.assertEqual(
            self.checker.check("calendar_2128_goal", state)["status"], "true"
        )
        self.assertEqual(
            self.checker.check("calendar_2128_recovery", state)["status"], "false"
        )
        state["calendar_provider"]["events"][0]["description"] = row["parameters"][
            "note"
        ]
        self.assertEqual(
            self.checker.check("calendar_2128_recovery", state)["status"], "true"
        )

    def test_fixture_rejects_other_instance_and_legacy_seed_names(self):
        for row in RECORDS:
            c = contract_for_date(row, "2026-09-20")
            self.assertIsNotNone(assert_fixture(inventory(row), c)[1])
            for mutation in (
                {"title": "ResumeBench project review"},
                {"description": "Bring the draft agenda."},
                {"dtstart": 1},
            ):
                data = inventory(row)
                data["events"][0].update(mutation)
                with self.assertRaises(FixtureError):
                    assert_fixture(data, c)

    def test_seed_uses_long_timestamps_and_rechecks_calendar_identity(self):
        row = RECORDS[1]
        c = contract_for_date(row, "2026-09-20")
        provider = CalendarOperationFixture("emulator-fixture", contract=c)
        empty = inventory(row, None)
        created = inventory(row, "initial")
        provider.inventory = Mock(
            side_effect=[empty, {**empty, "query_finished_at": "later"}, created]
        )
        provider.shell = Mock(return_value="")
        self.assertEqual(
            provider.seed_operation_event(authorized=True)["events"][0]["title"],
            c["title"],
        )
        args = provider.shell.call_args.args[0]
        self.assertIn("dtstart:l:" + str(c["initial"].start_ms), args)
        self.assertNotIn("dtstart:i:" + str(c["initial"].start_ms), args)

    def test_foreign_fixture_fails_before_ui_mutation(self):
        row = RECORDS[0]
        c = contract_for_date(row, "2026-09-20")
        provider = Mock()
        provider.inventory.return_value = owned_inventory()
        with tempfile.TemporaryDirectory() as d:
            device = Mock()
            helper = CalendarOperationPreparer(
                device, provider, self.checker, Path(d), {}, contract=c
            )
            with self.assertRaises(FixtureError):
                helper.run("baseline", seed_local_calendar=True, remove_test_event=True)
            device.execute_control.assert_not_called()
            device.capture.assert_not_called()

    def test_reference_clock_targets_match_recorded_android_picker_nodes(self):
        from resumebench.agents.reference import matching_nodes
        from tests.paths import PROJECT_ROOT

        plan = reference_plan(RECORDS[1], "no_takeover")
        steps = {step["name"]: step for step in plan["steps"]}
        for name, fixture in (
            ("start_hour", "start_picker"),
            ("end_hour", "start_picker"),
            ("start_minute", "picker_target"),
            ("end_minute", "picker_target"),
        ):
            xml = (
                PROJECT_ROOT / "tests/fixtures/calendar_2006" / (fixture + ".xml")
            ).read_text()
            self.assertEqual(len(matching_nodes(xml, steps[name]["selector"])), 1, name)

    def test_reference_uses_public_controls_with_shared_budget(self):
        for row in RECORDS:
            for mode in ("no_takeover", "takeover"):
                plan = reference_plan(row, mode, device_date="2026-09-20")
                validate_plan(plan)
                self.assertLessEqual(len(plan["steps"]), 20)
                self.assertNotIn("coords", json.dumps(plan))
                if row["source_task_id"] == 2006 and mode == "takeover":
                    self.assertFalse(
                        any(s["name"] == "open_start" for s in plan["steps"])
                    )


if __name__ == "__main__":
    unittest.main()
