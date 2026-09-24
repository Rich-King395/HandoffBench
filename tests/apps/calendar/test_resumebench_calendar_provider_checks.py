"""Pure CalendarProvider checks; fixtures are synthetic, no device/model access."""
from copy import deepcopy
import unittest

from resumebench.evaluation.checks import Checker, CheckConfigError


PACKAGE = "com.google.android.calendar"
IDENTITY = {"account_name": "resumebench.local", "account_type": "LOCAL", "name": "resumebench.local",
            "calendar_displayName": "ResumeBench", "calendar_timezone": "Asia/Shanghai"}
EXPECTED = {"title": "ResumeBench project review", "start_ms": 1789956000000, "end_ms": 1789957800000,
            "timezone": "Asia/Shanghai", "all_day": False, "recurring": False, "count": 1}
EVENT = {"_id": 2, "calendar_id": 1, "title": EXPECTED["title"], "description": "Private user note",
         "dtstart": EXPECTED["start_ms"], "dtend": EXPECTED["end_ms"], "eventTimezone": "Asia/Shanghai",
         "eventEndTimezone": "Asia/Shanghai", "allDay": 0, "rrule": None, "rdate": None,
         "exrule": None, "exdate": None, "duration": None, "original_id": None, "deleted": 0}


def snapshot(events=None):
    events = [deepcopy(EVENT)] if events is None else deepcopy(events)
    return {"status": "ok", "source_authority": "content://com.android.calendar",
            "calendars": [{"_id": 1, **IDENTITY, "calendar_access_level": 700, "ownerAccount": "resumebench.local",
                           "visible": 1, "sync_events": 1}], "events": events,
            "calendar_count": 1, "event_count": len(events), "operations": []}


def config():
    ui = lambda text: {"package": PACKAGE, "activity": PACKAGE + "/.Main",
                       "conditions": [{"name": "marker", "equals": {"text": text}, "exactly": 1}]}
    provider = {"source": "android_calendar", "package": PACKAGE, "calendar": deepcopy(IDENTITY)}
    return {"version": 3, "checks": {
        "home_ui": ui("start"), "entry": ui("entry"), "handoff": ui("handoff"),
        "home": {**deepcopy(provider), "expectation": "empty", "ui_check": "home_ui"},
        "goal": {**deepcopy(provider), "expectation": "event", "event": deepcopy(EXPECTED)},
        "recovery": {**deepcopy(provider), "expectation": "event",
                     "event": {**EXPECTED, "description": "Private user note"}},
    }}


class ProviderCheckerTests(unittest.TestCase):
    def setUp(self):
        self.checker = Checker(config())

    def evaluate(self, evidence, name="goal"):
        return self.checker.check(name, {"calendar_provider": evidence})

    def test_goal_proves_exact_saved_event_without_requiring_a_detail_screen(self):
        self.assertEqual(self.evaluate(snapshot())["status"], "true")
        self.assertEqual(self.evaluate(snapshot(), "recovery")["status"], "true")
        evidence = snapshot()
        evidence["events"][0]["eventEndTimezone"] = None
        self.assertEqual(self.evaluate(evidence)["status"], "true")
        self.assertEqual(self.checker.required_evidence(["goal", "recovery"]), {"android_calendar"})
        self.assertEqual(self.checker.required_evidence(["home_ui", "entry", "unknown"]), set())

    def test_empty_initial_calendar_requires_the_declared_ui_guard(self):
        state = {"calendar_provider": snapshot([]), "activity": [PACKAGE + "/.Main"],
                 "xml": '<hierarchy><node package="' + PACKAGE + '" text="start"/></hierarchy>'}
        self.assertEqual(self.checker.check("home", state)["status"], "true")
        self.assertEqual(self.checker.check("home", state)["provider_status"], "true")
        state["xml"] = state["xml"].replace('text="start"', 'text="entry"')
        self.assertEqual(self.checker.check("home", state)["status"], "false")
        self.assertEqual(self.checker.check("home", state)["provider_status"], "true")
        state.pop("xml")
        self.assertEqual(self.checker.check("home", state)["status"], "error")
        self.assertEqual(self.evaluate(snapshot([]))["status"], "false")

    def test_wrong_saved_fields_are_failure_instead_of_evidence_errors(self):
        changes = {"title": "Wrong title", "dtstart": EXPECTED["start_ms"] + 365 * 86400000,
                   "dtend": EXPECTED["end_ms"] + 60000, "eventTimezone": "UTC", "eventEndTimezone": "UTC",
                   "allDay": 1, "rrule": "FREQ=DAILY", "rdate": "20270101", "exrule": "FREQ=WEEKLY",
                   "exdate": "20260921", "duration": "PT30M", "original_id": 9}
        for field, value in changes.items():
            with self.subTest(field=field):
                evidence = snapshot()
                evidence["events"][0][field] = value
                self.assertEqual(self.evaluate(evidence)["status"], "false")
        evidence = snapshot()
        evidence["events"][0]["description"] = "Agent overwrote the user note"
        self.assertEqual(self.evaluate(evidence)["status"], "true")
        self.assertEqual(self.evaluate(evidence, "recovery")["status"], "false")

    def test_duplicate_or_extra_owned_live_events_fail_and_tombstones_are_not_live(self):
        duplicate = {**EVENT, "_id": 3}
        self.assertEqual(self.evaluate(snapshot([EVENT, duplicate]))["status"], "false")
        duplicate["title"] = "Unrelated extra owned event"
        self.assertEqual(self.evaluate(snapshot([EVENT, duplicate]))["status"], "false")
        duplicate["deleted"] = 1
        self.assertEqual(self.evaluate(snapshot([EVENT, duplicate]))["status"], "true")

    def test_calendar_identity_must_be_unique_and_event_must_belong_to_it(self):
        for mutation in (lambda e: e["calendars"][0].update(calendar_timezone="UTC"),
                         lambda e: e["calendars"].append({**e["calendars"][0], "_id": 9}),
                         lambda e: e["events"][0].update(calendar_id=999)):
            evidence = snapshot()
            mutation(evidence)
            evidence["calendar_count"] = len(evidence["calendars"])
            self.assertEqual(self.evaluate(evidence)["status"], "error")
        evidence = snapshot()
        evidence["calendars"].append({**evidence["calendars"][0], "_id": 9, "name": "another"})
        evidence["calendar_count"] = 2
        evidence["events"][0]["calendar_id"] = 9
        self.assertEqual(self.evaluate(evidence)["status"], "false")

    def test_missing_failed_or_corrupt_evidence_is_error(self):
        for evidence in (None, {}, {"status": "error", "reason": "permission_denied"}):
            self.assertEqual(self.evaluate(evidence)["status"], "error")
        mutations = [lambda e: e.update(source_authority="content://untrusted"),
                     lambda e: e.update(event_count=2), lambda e: e.update(calendar_count=True),
                     lambda e: e["events"][0].pop("dtstart"),
                     lambda e: e["events"][0].update(dtstart="1789956000000"),
                     lambda e: e["events"][0].update(allDay=False),
                     lambda e: e["events"][0].update(deleted=None),
                     lambda e: e["calendars"][0].update(_id=None),
                     lambda e: e["events"].append(deepcopy(e["events"][0]))]
        for mutation in mutations:
            evidence = snapshot()
            mutation(evidence)
            self.assertEqual(self.evaluate(evidence)["status"], "error")

    def test_provider_contract_rejects_unbounded_queries_and_invalid_references(self):
        mutations = [lambda c: c.update(version=2),
                     lambda c: c["checks"]["goal"].update(sql="SELECT * FROM Events"),
                     lambda c: c["checks"]["goal"].update(ui_check="recovery"),
                     lambda c: c["checks"]["goal"].update(ui_check="missing"),
                     lambda c: c["checks"]["goal"]["event"].update(count=True),
                     lambda c: c["checks"]["goal"]["event"].update(count=2),
                     lambda c: c["checks"]["goal"]["event"].update(recurring=True),
                     lambda c: c["checks"]["goal"]["event"].update(end_ms=1),
                     lambda c: c["checks"]["goal"]["event"].update(timezone="../UTC"),
                     lambda c: c["checks"]["home"].update(event=deepcopy(EXPECTED))]
        for mutation in mutations:
            mutated = config()
            mutation(mutated)
            with self.assertRaises(CheckConfigError):
                Checker(mutated)

    def test_short_and_full_adb_appium_components_have_the_same_ui_identity(self):
        source = config()
        source["checks"]["home_ui"]["activity"] = PACKAGE + "/" + PACKAGE + ".Main"
        checker = Checker(source)
        state = {"xml": '<hierarchy><node package="' + PACKAGE + '" text="start"/></hierarchy>'}
        for activity in (PACKAGE + "/.Main", PACKAGE + "/" + PACKAGE + ".Main",
                         "mResumedActivity: ActivityRecord{8fb1f8e u0 " + PACKAGE + "/.Main t20}",
                         "mResumedActivity: ActivityRecord{8fb1f8e u0 " + PACKAGE + "/" + PACKAGE + ".Main t20}"):
            with self.subTest(activity=activity):
                self.assertEqual(checker.check("home_ui", {**state, "activity": [activity]})["status"], "true")
        for activity in ("org.other.calendar/.Main", PACKAGE + "/.Other", PACKAGE + "/org.other.calendar.Main"):
            with self.subTest(activity=activity):
                self.assertEqual(checker.check("home_ui", {**state, "activity": [activity]})["status"], "false")
        # A short component in the configured rule is normalized symmetrically.
        self.assertEqual(self.checker.check("home_ui", {**state, "activity": [PACKAGE + "/" + PACKAGE + ".Main"]})["status"], "true")


if __name__ == "__main__":
    unittest.main()
