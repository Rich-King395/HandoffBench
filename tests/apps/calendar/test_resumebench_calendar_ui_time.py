"""Pure Calendar relative-label checks; no host-clock, device or model access."""

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import unittest

from resumebench.evaluation.apps.calendar_ui_time import (
    saved_time_matches, saved_time_spec_from_event, validate_saved_time_spec,
)


SPEC = {"date": "2026-09-21", "start": "10:00 AM", "end": "10:30 AM", "timezone": "Asia/Shanghai"}
ABSOLUTE = "Monday, September 21, 10:00 AM – 10:30 AM"
RELATIVE = "Tomorrow, 10:00 AM – 10:30 AM"


def epoch(iso):
    return int(datetime.fromisoformat(iso).replace(tzinfo=timezone.utc).timestamp())


def captured(before="2026-09-20T04:00:00", after=None):
    xml = '<hierarchy><node resource-id="com.google.android.calendar:id/time"/></hierarchy>'
    state = {"serial": "emulator-fixture", "directory": "/recorded/calendar/capture-1", "xml": xml}
    state["calendar_device_time"] = {
        "source": "android_device_clock", "serial": state["serial"], "directory": state["directory"],
        "xml_sha256": hashlib.sha256(xml.encode("utf-8")).hexdigest(),
        "before": {"epoch_seconds": epoch(before), "timezone": "Asia/Shanghai"},
        "after": {"epoch_seconds": epoch(after) if after else epoch(before) + 2, "timezone": "Asia/Shanghai"},
    }
    return state


class CalendarSavedTimeTests(unittest.TestCase):
    def test_provider_spec_uses_the_event_local_date_and_canonical_midnight_noon(self):
        event = {"dtstart": epoch("2026-09-21T02:00:00") * 1000,
                 "dtend": epoch("2026-09-21T02:30:00") * 1000, "eventTimezone": "Asia/Shanghai",
                 "_id": 27, "title": "Provider identity is the caller's responsibility"}
        self.assertEqual(saved_time_spec_from_event(event), SPEC)
        self.assertEqual(saved_time_spec_from_event({**event,
                         "dtstart": epoch("2026-09-20T16:00:00") * 1000,
                         "dtend": epoch("2026-09-21T04:00:00") * 1000}),
                         {**SPEC, "start": "12:00 AM", "end": "12:00 PM"})

    def test_provider_spec_rejects_bad_types_timezone_order_and_local_cross_day(self):
        event = {"dtstart": epoch("2026-09-21T02:00:00") * 1000,
                 "dtend": epoch("2026-09-21T02:30:00") * 1000, "eventTimezone": "Asia/Shanghai"}
        for key in ("dtstart", "dtend"):
            for invalid in (True, False, 1.0, "1789956000000", None, -1, 10 ** 30):
                with self.subTest(key=key, invalid=invalid), self.assertRaises(ValueError):
                    saved_time_spec_from_event({**event, key: invalid})
        for changed in ({"eventTimezone": "UTC"}, {"dtend": event["dtstart"]},
                        {"dtend": event["dtstart"] - 1},
                        {"dtstart": epoch("2026-09-21T15:30:00") * 1000,
                         "dtend": epoch("2026-09-21T16:00:00") * 1000}):
            with self.subTest(changed=changed), self.assertRaises(ValueError):
                saved_time_spec_from_event({**event, **changed})
        for invalid in (None, {}, {"dtstart": 0, "dtend": 1000}):
            with self.subTest(event=invalid), self.assertRaises(ValueError):
                saved_time_spec_from_event(invalid)

    def test_spec_is_strict_and_requires_canonical_single_day_times(self):
        self.assertIsNone(validate_saved_time_spec(SPEC))
        for patch in ({"date": "2026-9-21"}, {"date": "2026-02-30"}, {"date": "20260921"},
                      {"start": "010:00 AM"}, {"start": "10:00 am"}, {"start": "00:00 AM"},
                      {"end": "10:60 AM"}, {"end": "10:00 AM"}, {"end": "9:00 AM"},
                      {"timezone": "UTC"}, {"unknown": True}, {"date": 20260921}):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                validate_saved_time_spec({**SPEC, **patch})
        for spec in (None, [], {}, {key: value for key, value in SPEC.items() if key != "end"}):
            with self.subTest(spec=spec), self.assertRaises(ValueError):
                validate_saved_time_spec(spec)

    def test_legacy_absolute_label_needs_no_clock_and_does_not_modify_evidence(self):
        state = {"xml": "old recording"}
        before = deepcopy(state)
        self.assertTrue(saved_time_matches(ABSOLUTE, state, SPEC))
        self.assertEqual(state, before)
        self.assertFalse(saved_time_matches("Sunday, September 21, 10:00 AM – 10:30 AM", state, SPEC))
        self.assertFalse(saved_time_matches("Monday, September 22, 10:00 AM – 10:30 AM", state, SPEC))

    def test_tomorrow_is_bound_to_the_observed_android_local_date(self):
        state = captured()
        original = deepcopy(state)
        self.assertTrue(saved_time_matches(RELATIVE, state, SPEC))
        self.assertEqual(state, original)
        # UTC is still September 19, but the observed Shanghai date is Sep 20.
        self.assertTrue(saved_time_matches(RELATIVE, captured("2026-09-19T16:01:00"), SPEC))
        self.assertFalse(saved_time_matches(RELATIVE, captured("2026-09-21T04:00:00"), SPEC))
        # September 21 was also a Monday in 2020. Matching weekday/month/day
        # is insufficient: the relative label must resolve the configured year.
        self.assertFalse(saved_time_matches(RELATIVE, captured("2020-09-20T04:00:00"), SPEC))

    def test_wrong_times_date_literals_and_unobserved_relative_labels_are_false(self):
        for description in ("Tomorrow, 11:00 AM – 10:30 AM", "Tomorrow, 10:00 AM – 11:30 AM",
                            "Tomorrow, 10:00 AM - 10:30 AM", "Tomorrow, 10:00 AM – 10:30 AM ",
                            "Monday, September 22, 10:00 AM – 10:30 AM",
                            "Today, 10:00 AM – 10:30 AM", "Yesterday, 10:00 AM – 10:30 AM",
                            "Next Monday, 10:00 AM – 10:30 AM", None):
            with self.subTest(description=description):
                self.assertFalse(saved_time_matches(description, captured(), SPEC))
        self.assertFalse(saved_time_matches(RELATIVE, captured(), {**SPEC, "date": "2026-09-22"}))

    def test_missing_or_cross_capture_clock_evidence_is_an_error(self):
        for state in (None, {}, {"calendar_device_time": {}}, {"calendar_device_time": None}):
            with self.subTest(state=state), self.assertRaises(ValueError):
                saved_time_matches(RELATIVE, state, SPEC)
        mutations = [
            lambda s: s["calendar_device_time"].update(source="host_clock"),
            lambda s: s["calendar_device_time"].update(serial="another-device"),
            lambda s: s["calendar_device_time"].update(directory="/another/capture"),
            lambda s: s["calendar_device_time"].update(xml_sha256="0" * 64),
            lambda s: s.update(xml=s["xml"] + "\n"),
            lambda s: s.pop("serial"),
            lambda s: s.pop("directory"),
            lambda s: s["calendar_device_time"].pop("before"),
            lambda s: s["calendar_device_time"]["before"].pop("timezone"),
        ]
        for index, mutate in enumerate(mutations):
            with self.subTest(index=index):
                state = captured()
                mutate(state)
                with self.assertRaises(ValueError):
                    saved_time_matches(RELATIVE, state, SPEC)

    def test_bad_epochs_clock_order_duration_and_timezone_are_errors(self):
        for invalid in (-1, True, 1.0, "1789876800", None, 10 ** 30):
            with self.subTest(epoch=invalid):
                state = captured()
                state["calendar_device_time"]["before"]["epoch_seconds"] = invalid
                state["calendar_device_time"]["after"]["epoch_seconds"] = invalid
                with self.assertRaises(ValueError):
                    saved_time_matches(RELATIVE, state, SPEC)
        for delta in (-1, 91):
            with self.subTest(delta=delta):
                state = captured()
                evidence = state["calendar_device_time"]
                evidence["after"]["epoch_seconds"] = evidence["before"]["epoch_seconds"] + delta
                with self.assertRaises(ValueError):
                    saved_time_matches(RELATIVE, state, SPEC)
        for key in ("before", "after"):
            with self.subTest(timezone_reading=key):
                state = captured()
                state["calendar_device_time"][key]["timezone"] = "UTC"
                with self.assertRaises(ValueError):
                    saved_time_matches(RELATIVE, state, SPEC)

    def test_midnight_crossing_is_an_error_even_inside_the_ninety_second_window(self):
        state = captured("2026-09-20T15:59:59", "2026-09-20T16:00:01")
        with self.assertRaisesRegex(ValueError, "midnight"):
            saved_time_matches(RELATIVE, state, SPEC)

    def test_ninety_second_boundary_is_allowed_but_stale_absolute_metadata_is_not_ignored(self):
        state = captured("2026-09-20T04:00:00", "2026-09-20T04:01:30")
        self.assertTrue(saved_time_matches(RELATIVE, state, SPEC))
        self.assertTrue(saved_time_matches(ABSOLUTE, state, SPEC))
        state["calendar_device_time"]["xml_sha256"] = "stale"
        with self.assertRaises(ValueError):
            saved_time_matches(ABSOLUTE, state, SPEC)


if __name__ == "__main__":
    unittest.main()
