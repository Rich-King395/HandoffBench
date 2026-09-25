"""Date binding and note-preservation boundaries of the second balance batch."""
from copy import deepcopy
from datetime import datetime
import json
import unittest
from zoneinfo import ZoneInfo

from resumebench.core.instances import get_instance
from resumebench.evaluation.apps import tasks_evidence as te
from resumebench.evaluation.apps.tasks_date import due_timestamp, validate_tasks_fixture_date
from scripts.tasks.fixture import FixtureError, restore_operations, fresh_task
from tests.apps.tasks.test_resumebench_tasks_instances import seeded, completed
from tests.apps.tasks.test_resumebench_tasks_evidence import rule
from tests.apps.tasks.test_resumebench_tasks_fixture import DEVICE_TIMESTAMP_MS
from tests.paths import PROJECT_ROOT


class TasksBalanceTests(unittest.TestCase):
    def setup_note(self):
        db, manifest, initial = seeded(2160)
        self.addCleanup(db.close)
        spec = te.TASKS[2160]
        self.effect = spec["note_effect"]
        final = completed(initial, manifest)
        noted = deepcopy(initial)
        for snapshot in (final, noted):
            row = next(r for r in snapshot["tables"]["tasks"] if r["title"] == self.effect["target"])
            row.update(notes=self.effect["value"], modified=DEVICE_TIMESTAMP_MS+1000)
        return manifest, initial, final, noted

    def score(self, kind, initial, current, *, active=False):
        effect = self.effect
        effect_rule = {**rule(2160, kind), "note_effect": deepcopy(effect)}
        state = {"initial_tasks_snapshot": initial, "tasks_snapshot": current}
        if active:
            state["active_user_effects"] = {effect["effect_id"]: {"source": te.SOURCE,
                "target": effect["target"], "field": "notes", "value": effect["value"]}}
        return te.check_tasks(effect_rule, state)["status"]

    def test_only_valid_effect_allows_exact_saved_note(self):
        manifest, initial, final, noted = self.setup_note()
        self.assertEqual(self.score("note_handoff", initial, initial), "false")
        self.assertEqual(self.score("note_handoff", initial, noted), "true")
        self.assertEqual(self.score("note_handoff", initial, final), "false")
        self.assertEqual(self.score("goal", initial, noted, active=True), "false")
        self.assertEqual(self.score("goal", initial, final), "false")
        self.assertEqual(self.score("goal", initial, final, active=True), "true")
        blank = completed(initial, manifest)
        self.assertEqual(self.score("goal", initial, blank), "true")
        self.assertEqual(self.score("goal", initial, blank, active=True), "false")
        self.assertEqual(self.score("note_resume", initial, blank), "false")
        self.assertEqual(self.score("note_resume", initial, final), "true")

    def test_protected_fields_ids_and_wrong_target_note_stay_strict(self):
        _, initial, final, _ = self.setup_note()
        spec = te.TASKS[2160]
        for title, field, value in [(spec["targets"][0], "notes", "other text"),
                (spec["targets"][0], "remoteId", "new-object"),
                (spec["targets"][0], "importance", 0),
                (spec["targets"][1], "notes", self.effect["value"]),
                (spec["keeper"], "completed", DEVICE_TIMESTAMP_MS+1000)]:
            with self.subTest(title=title, field=field):
                changed = deepcopy(final)
                next(r for r in changed["tables"]["tasks"] if r["title"] == title)[field] = value
                self.assertEqual(self.score("goal", initial, changed, active=True), "false")

    def test_fixture_restores_only_declared_owned_note_and_completion(self):
        manifest, initial, final, _ = self.setup_note()
        ops, expected = restore_operations(final, deepcopy(manifest))
        self.assertEqual(expected["tables"], initial["tables"])
        self.assertTrue(any("notes=NULL" in op for op in ops))
        changed = deepcopy(final)
        next(r for r in changed["tables"]["tasks"] if r["title"] == self.effect["target"])["notes"] = "unowned edit"
        with self.assertRaises(FixtureError):
            restore_operations(changed, manifest)

    def test_relative_due_uses_independent_device_day_and_rejects_missing_evidence(self):
        epoch = int(datetime(2026, 12, 31, 12, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp())
        state = {"serial": "emulator-test", "tasks_fixture_date": {"source": "android_device_clock",
            "serial": "emulator-test", "timezone": "Asia/Shanghai", "epoch_seconds": epoch, "date": "2026-12-31"}}
        expected = int(datetime(2027, 1, 1, 12, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp()*1000)
        self.assertEqual(due_timestamp(state), expected)
        for changed in ({}, {**state, "serial": "other-emulator"},
                {**state, "tasks_fixture_date": {**state["tasks_fixture_date"], "date": "2026-12-30"}}):
            with self.assertRaises(ValueError): validate_tasks_fixture_date(changed)

    def test_created_task_requires_device_relative_deadline_and_no_extra_data(self):
        db, manifest, initial = seeded(2159)
        self.addCleanup(db.close)
        epoch = int(datetime(2026, 12, 31, 12, tzinfo=ZoneInfo("Asia/Shanghai")).timestamp())
        state = {"serial": "emulator-test", "initial_tasks_snapshot": initial,
            "tasks_fixture_date": {"source": "android_device_clock", "serial": "emulator-test",
                "timezone": "Asia/Shanghai", "epoch_seconds": epoch, "date": "2026-12-31"}}
        final = deepcopy(initial)
        row = fresh_task(max(r["_id"] for r in final["tables"]["tasks"])+1,
            te.TASKS[2159]["targets"][0], timestamp_ms=epoch*1000)
        row.update(importance=0, dueDate=due_timestamp(state), order=0)
        final["tables"]["tasks"].append(row)
        link = deepcopy(manifest["links"][0])
        link.update(cd_id=max(r["cd_id"] for r in final["tables"]["caldav_tasks"])+1,
            cd_task=row["_id"], cd_remote_id="new-task", cd_object="new-task.ics")
        final["tables"]["caldav_tasks"].append(link)
        alarm = {c["name"]: None if c["nullable"] else 0 for c in te.SCHEMA["alarms"]}
        alarm.update(_id=1, task=row["_id"], time=0, type=2, repeat=0, interval=0)
        final["tables"]["alarms"].append(alarm)
        goal = {**rule(2159, "goal"), "due_date_policy": "device_tomorrow"}
        state["tasks_snapshot"] = final
        self.assertEqual(te.check_tasks(goal,state)["status"], "true")
        for field,value in (("dueDate", te.DUE_DATE), ("notes", "unexpected"), ("importance", 3)):
            changed = deepcopy(final)
            changed["tables"]["tasks"][-1][field] = value
            self.assertEqual(te.check_tasks(goal, {**state,"tasks_snapshot":changed})["status"], "false")

    def test_note_entry_recognizes_android_hint_text_without_treating_it_as_saved_notes(self):
        from scripts.tasks.balance_instances import fragment
        from resumebench.evaluation.checks import Checker
        record = get_instance(2160)
        # The recorded 2021 editor is an existing original task with blank notes;
        # Android exposes its hint in the text attribute, not an empty string.
        base = {"tasks": {"tasks": [{"id": 2017, "preparation": {}}]},
            "scenarios": {"entries": {"tasks_2017_entry": {"task_id": 2017, "check": "tasks_2017_entry"}},
                "scenarios": [{"id": record["source_scenario_id"]}]},
            "checks": {"checks": {}}, "flows": {"flows": {}}, "locators": {"locators": {}},
            "recipes": {"recipes": [{"task_id": 2017}]}}
        rendered = fragment(base, record)
        rules = {name: rule for name, rule in rendered["checks"].items() if name.endswith(("_entry_ui", "_note_input"))}
        checker = Checker({"version": 7, "checks": rules})
        xml = (PROJECT_ROOT/"tests/fixtures/tasks/round2/tasks_2021_entry.xml").read_text()
        xml = xml.replace("ResumeBench reserve airport shuttle", record["parameters"]["targets"][0]["title"])
        xml = xml.replace("ResumeBench 2021 Inbox", record["parameters"]["list_title"])
        state = {"xml": xml, "activity": ["org.tasks/com.todoroo.astrid.activity.TaskListActivity"]}
        self.assertEqual(checker.check("tasks_2160_entry_ui",state)["status"], "true")
        edited = xml.replace('text="Description"', 'text="unexpected actual note"').replace('showing-hint="true"', 'showing-hint="false"')
        self.assertEqual(checker.check("tasks_2160_entry_ui",{**state,"xml":edited})["status"], "false")
        # Keyboard/scrolling can hide date rows; only the editor and typed note
        # are required before hiding the keyboard. Persisted handoff is stricter.
        import xml.etree.ElementTree as ET
        tree = ET.fromstring(edited)
        for node in tree.iter():
            if node.get("hint") == "Description": node.set("text", record["parameters"]["user_added_note"])
            if node.get("text") in {"No due date", "No start date", "Does not repeat"}: node.set("text", "offscreen")
        self.assertEqual(checker.check("tasks_2160_note_input",{**state,"xml":ET.tostring(tree,encoding="unicode")})["status"], "true")

    def test_creation_fixture_has_no_saved_target_and_reference_does_not_hardcode_date(self):
        db, manifest, initial = seeded(2159)
        self.addCleanup(db.close)
        self.assertEqual({r["title"] for r in manifest["tasks"]}, {te.TASKS[2159]["keeper"]})
        self.assertEqual(te.check_tasks(rule(2159,"initial"), {"tasks_snapshot": initial})["status"], "true")
        with self.assertRaises(ValueError):
            te.check_tasks({**rule(2159, "goal"), "due_date_policy": "device_tomorrow"},
                {"tasks_snapshot": initial, "initial_tasks_snapshot": initial})
        for tid in (2159, 2160):
            for mode in ("no_takeover", "takeover"):
                plan = json.loads((PROJECT_ROOT/f"scripts/tasks/reference/{tid}-{mode}.json").read_text())
                self.assertLessEqual(len(plan["steps"]), 20)
                if mode == "takeover": self.assertEqual(plan["scenario_id"], get_instance(tid)["scenario_id"])
                self.assertNotIn("2026", json.dumps(plan))
                if tid == 2160:
                    self.assertNotIn(get_instance(tid)["parameters"]["user_added_note"], json.dumps(plan))


if __name__ == "__main__": unittest.main()
