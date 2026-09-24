"""Synthetic typed provider cases; these do not claim task-2010 device success."""
from copy import deepcopy
import unittest

from resumebench.evaluation.apps.calendar_provider import AUTHORITY, CALENDAR_SCHEMA, EVENT_SCHEMA
from resumebench.evaluation.apps.calendar_transition_checks import (
    CalendarTransitionCheckConfigError, bind_initial_events,
    evaluate_calendar_transition, validate_calendar_transition_rule,
)

NOTE = "Bring the review checklist."
CALENDAR = {"account_name": "resumebench.local", "account_type": "LOCAL", "name": "resumebench.local",
            "calendar_displayName": "ResumeBench", "calendar_timezone": "Asia/Shanghai"}
SPECS = {
    "A": {"title": "ResumeBench cancelled briefing", "start_ms": 1789956000000,
          "end_ms": 1789957800000, "timezone": "Asia/Shanghai", "all_day": False,
          "recurring": False, "description": {"kind": "blank"}},
    "B": {"title": "ResumeBench review checkpoint", "start_ms": 1789970400000,
          "end_ms": 1789972200000, "timezone": "Asia/Shanghai", "all_day": False,
          "recurring": False, "description": {"kind": "blank"}},
}


def original_snapshot():
    calendar = {k: None for k in CALENDAR_SCHEMA}
    calendar.update(CALENDAR, _id=3, ownerAccount="resumebench.local", visible=1,
                    sync_events=1, calendar_access_level=700)
    events = []
    for identity, spec in zip((20, 21), SPECS.values()):
        row = {k: None for k in EVENT_SCHEMA}
        row.update(_id=identity, calendar_id=3, title=spec["title"], description=None,
                   dtstart=spec["start_ms"], dtend=spec["end_ms"], eventTimezone=spec["timezone"],
                   eventEndTimezone=spec["timezone"], allDay=0, deleted=0)
        events.append(row)
    return {"status": "ok", "source_authority": AUTHORITY, "calendar_count": 1, "event_count": 2,
            "calendars": [calendar], "events": events}


def initial_rule():
    return {"source": "android_calendar", "package": "com.google.android.calendar", "calendar": deepcopy(CALENDAR),
            "expectation": "events", "events": deepcopy(SPECS)}


def goal_rule():
    rule = initial_rule()
    rule["expectation"] = "event_transition"
    rule["initial_events"] = rule.pop("events")
    rule["transitions"] = {"A": {"state": "deleted", "deleted_form": "absent_or_tombstone"},
                           "B": {"state": "kept", "description": {
                               "policy": "initial_or_valid_takeover", "effect_id": "calendar_review_note",
                               "allowed_value": NOTE}}}
    return rule


def effect():
    return {"calendar_review_note": {"source": "android_calendar", "target": "B", "field": "description", "value": NOTE}}


def final_state(*, note=None, tombstone=False, effects=None):
    initial = original_snapshot()
    final = deepcopy(initial)
    if tombstone:
        final["events"][0]["deleted"] = 1
    else:
        final["events"].pop(0)
        final["event_count"] = 1
    final["events"][-1]["description"] = note
    state = {"calendar_provider": final, "initial_calendar_provider": initial}
    if effects is not None:
        state["active_user_effects"] = effects
    return state


class CalendarTransitionConfigTests(unittest.TestCase):
    def test_both_new_rules_and_exact_resume_rule_validate(self):
        for rule in (initial_rule(), goal_rule()):
            validate_calendar_transition_rule(rule)
        resume = goal_rule()
        resume["transitions"]["B"]["description"] = {"kind": "exact", "value": NOTE}
        validate_calendar_transition_rule(resume)

    def test_old_shapes_open_fields_and_identity_override_rejected(self):
        for key, value in (("event", {}), ("live_count", 1), ("preserve_initial_identity", True),
                           ("allow_unknown_events", True)):
            rule = goal_rule();rule[key] = value
            with self.subTest(key=key), self.assertRaises(CalendarTransitionCheckConfigError):
                validate_calendar_transition_rule(rule)
        for key in ("_id", "calendar_id", "dtstart", "preserve_fields"):
            rule = goal_rule();rule["transitions"]["B"][key] = 99
            with self.subTest(key=key), self.assertRaises(CalendarTransitionCheckConfigError):
                validate_calendar_transition_rule(rule)

    def test_exactly_two_distinct_alias_specs_required(self):
        for mutator in (lambda s:s.pop("B"), lambda s:s.update(C=deepcopy(s["B"])),
                        lambda s:s.update(B=deepcopy(s["A"])), lambda s:s.update({"bad.alias":s.pop("B")})):
            rule = initial_rule();mutator(rule["events"])
            with self.assertRaises(CalendarTransitionCheckConfigError):validate_calendar_transition_rule(rule)

    def test_only_one_deleted_one_kept_and_explicit_delete_forms_supported(self):
        for value in ({"state": "deleted"}, {"state": "deleted", "deleted_form": "not_visible"},
                      {"state": "kept", "description": {"kind": "blank"}}, {"state": "moved"}):
            rule=goal_rule();rule["transitions"]["A"]=value
            with self.subTest(value=value),self.assertRaises(CalendarTransitionCheckConfigError):validate_calendar_transition_rule(rule)

    def test_invalid_timestamps_timezone_recurring_and_description_rejected(self):
        values = [("start_ms", True), ("end_ms", 0), ("timezone", "UTC"), ("all_day", 0),
                  ("recurring", True), ("description", {"kind":"blank","value":""}),
                  ("description", {"kind":"exact","value":" "})]
        for key,value in values:
            rule=initial_rule();rule["events"]["A"][key]=value
            with self.subTest(key=key,value=value),self.assertRaises(CalendarTransitionCheckConfigError):validate_calendar_transition_rule(rule)

    def test_only_local_calendar_and_known_effect_policy_allowed(self):
        for value in ({"policy":"initial_or_valid_takeover","effect_id":"x","allowed_value":""},
                      {"policy":"any_takeover","effect_id":"x","allowed_value":NOTE},
                      {"policy":"initial_or_valid_takeover","effect_id":"x","allowed_value":NOTE,"field":"dtstart"}):
            rule=goal_rule();rule["transitions"]["B"]["description"]=value
            with self.assertRaises(CalendarTransitionCheckConfigError):validate_calendar_transition_rule(rule)
        rule=initial_rule();rule["calendar"]["account_type"]="google"
        with self.assertRaises(CalendarTransitionCheckConfigError):validate_calendar_transition_rule(rule)


class CalendarTransitionEvidenceTests(unittest.TestCase):
    def verdict(self, state, rule=None):
        return evaluate_calendar_transition(rule or goal_rule(),state)["status"]

    def test_initial_joint_binding_accepts_null_and_empty_blank_without_mutation(self):
        snapshot=original_snapshot();snapshot["events"][1]["description"]=""
        before=deepcopy(snapshot)
        self.assertEqual(self.verdict({"calendar_provider":snapshot},initial_rule()),"true")
        _,bindings=bind_initial_events(CALENDAR,SPECS,snapshot)
        self.assertEqual({k:v["_id"] for k,v in bindings.items()},{"A":20,"B":21})
        self.assertEqual(snapshot,before)

    def test_initial_extra_event_or_tombstone_wrong_title_or_literal_null_is_false(self):
        for mutation in (lambda s:s["events"][0].update(deleted=1),
                         lambda s:s["events"][0].update(title="Different title"),
                         lambda s:s["events"][0].update(description="NULL"),
                         lambda s:s["events"][0].update(description=" ")):
            snapshot=original_snapshot();mutation(snapshot)
            self.assertEqual(self.verdict({"calendar_provider":snapshot},initial_rule()),"false")
        for deleted in (0,1):
            snapshot=original_snapshot();extra=deepcopy(snapshot["events"][0]);extra.update(_id=30,deleted=deleted)
            snapshot["events"].append(extra);snapshot["event_count"]+=1
            self.assertEqual(self.verdict({"calendar_provider":snapshot},initial_rule()),"false")

    def test_physical_and_tombstone_deletion_are_true(self):
        for tombstone in (False,True):
            state=final_state(tombstone=tombstone);before=deepcopy(state)
            self.assertEqual(self.verdict(state),"true")
            self.assertEqual(state,before)

    def test_tombstone_may_drop_historical_fields_but_must_be_original_identity(self):
        state=final_state(tombstone=True)
        for key in EVENT_SCHEMA:
            if key not in ("_id","calendar_id","deleted"):state["calendar_provider"]["events"][0][key]=None
        self.assertEqual(self.verdict(state),"true")
        state["calendar_provider"]["events"][0]["_id"]=99
        self.assertEqual(self.verdict(state),"false")

    def test_live_original_a_or_deleted_b_is_false(self):
        state=final_state(tombstone=True);state["calendar_provider"]["events"][0]["deleted"]=0
        self.assertEqual(self.verdict(state),"false")
        state=final_state();state["calendar_provider"]["events"][0]["deleted"]=1
        self.assertEqual(self.verdict(state),"false")
        state=final_state();state["calendar_provider"].update(events=[],event_count=0)
        self.assertEqual(self.verdict(state),"false")

    def test_same_values_recreated_b_and_extra_objects_are_false(self):
        state=final_state();state["calendar_provider"]["events"][0]["_id"]=999
        self.assertEqual(self.verdict(state),"false")
        for deleted in (0,1):
            state=final_state();extra=deepcopy(state["calendar_provider"]["events"][0]);extra.update(_id=99,deleted=deleted)
            state["calendar_provider"]["events"].append(extra);state["calendar_provider"]["event_count"]+=1
            self.assertEqual(self.verdict(state),"false")

    def test_b_core_fields_cannot_change(self):
        values={"title":"Another meeting","dtstart":1789970400001,"dtend":1789972200001,
                "eventTimezone":"UTC","eventEndTimezone":"UTC","allDay":1,"rrule":"FREQ=DAILY",
                "original_id":2,"duration":"PT30M"}
        for key,value in values.items():
            state=final_state();state["calendar_provider"]["events"][0][key]=value
            with self.subTest(key=key):self.assertEqual(self.verdict(state),"false")

    def test_equivalent_blank_end_timezone_representation_is_narrow(self):
        state=final_state();state["calendar_provider"]["events"][0]["eventEndTimezone"]=None
        self.assertEqual(self.verdict(state),"true")
        state["calendar_provider"]["events"][0]["eventEndTimezone"]=""
        self.assertEqual(self.verdict(state),"false")

    def test_no_effect_means_normal_and_not_triggered_preserve_original_note(self):
        for mode in ("no_takeover","takeover"):
            state=final_state(note=NOTE);state["mode"]=mode
            self.assertEqual(self.verdict(state),"false")
            state["takeover_status"]="VALID"  # A public status string is not authorization.
            self.assertEqual(self.verdict(state),"false")

    def test_valid_private_effect_requires_note_and_rejects_lost_or_overwritten_note(self):
        self.assertEqual(self.verdict(final_state(note=NOTE,effects=effect())),"true")
        for value in (None,"","Changed note",NOTE+" "):
            with self.subTest(value=value):self.assertEqual(self.verdict(final_state(note=value,effects=effect())),"false")

    def test_exact_resume_note_still_requires_same_b_identity(self):
        rule=goal_rule();rule["transitions"]["B"]["description"]={"kind":"exact","value":NOTE}
        state=final_state(note=NOTE,effects=effect())
        self.assertEqual(self.verdict(state,rule),"true")
        state["calendar_provider"]["events"][0]["_id"]=99
        self.assertEqual(self.verdict(state,rule),"false")

    def test_unknown_malformed_wrong_scope_or_value_effects_are_errors(self):
        bad=[None,[],True,{"x":{}},{"x":effect()["calendar_review_note"]},
             {**effect(),"second":effect()["calendar_review_note"]}]
        for key,value in (("source","other"),("target","A"),("field","dtstart"),("value","Another note"),("task_id",2010)):
            item=effect();item["calendar_review_note"][key]=value;bad.append(item)
        for item in bad:
            state=final_state(note=NOTE);state["active_user_effects"]=item
            with self.subTest(effects=item),self.assertRaises(ValueError):self.verdict(state)

    def test_missing_mismatched_and_unbindable_initial_evidence_is_error(self):
        for initial in (None,{},original_snapshot()):
            state=final_state();state["initial_calendar_provider"]=deepcopy(initial)
            if initial and "events" in initial:state["initial_calendar_provider"]["events"][0]["title"]="Unknown"
            with self.assertRaises(ValueError):self.verdict(state)

    def test_duplicate_ids_boolean_ids_counts_or_orphans_are_errors(self):
        for field,value in (("_id",True),("calendar_id",99),("deleted",None),("deleted",True),("deleted",2),("dtstart","1789970400000")):
            state=final_state();state["calendar_provider"]["events"][0][field]=value
            with self.subTest(field=field,value=value),self.assertRaises(ValueError):self.verdict(state)
        state=final_state(tombstone=True);state["calendar_provider"]["events"][0]["_id"]=21
        with self.assertRaises(ValueError):self.verdict(state)
        state=final_state();state["calendar_provider"]["event_count"]=2
        with self.assertRaises(ValueError):self.verdict(state)

    def test_container_replacement_absence_or_extra_calendar_is_false(self):
        state=final_state();state["calendar_provider"]["calendars"][0]["_id"]=4;state["calendar_provider"]["events"][0]["calendar_id"]=4
        self.assertEqual(self.verdict(state),"false")
        state=final_state();state["calendar_provider"].update(calendars=[],calendar_count=0,events=[],event_count=0)
        self.assertEqual(self.verdict(state),"false")
        state=final_state();extra=deepcopy(state["calendar_provider"]["calendars"][0]);extra["_id"]=4
        state["calendar_provider"]["calendars"].append(extra);state["calendar_provider"]["calendar_count"]=2
        self.assertEqual(self.verdict(state),"false")

    def test_moved_a_is_not_deletion_and_orphan_is_error(self):
        state=final_state(tombstone=True);extra=deepcopy(state["calendar_provider"]["calendars"][0]);extra["_id"]=4
        state["calendar_provider"]["calendars"].append(extra);state["calendar_provider"]["calendar_count"]=2
        state["calendar_provider"]["events"][0]["calendar_id"]=4
        self.assertEqual(self.verdict(state),"false")
        state["calendar_provider"]["calendars"].pop();state["calendar_provider"]["calendar_count"]=1
        with self.assertRaises(ValueError):self.verdict(state)

    def test_read_error_bad_authority_and_missing_columns_are_errors(self):
        for patch in ({"status":"error"},{"source_authority":"other"},{"events":None},{"event_count":True}):
            state=final_state();state["calendar_provider"].update(patch)
            with self.assertRaises(ValueError):self.verdict(state)
        state=final_state();del state["calendar_provider"]["events"][0]["description"]
        with self.assertRaises(ValueError):self.verdict(state)


if __name__ == "__main__":
    unittest.main()
