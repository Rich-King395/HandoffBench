"""External task-2010 seed/reset with explicit two-object provenance.

No evaluator imports or mutations are added by this helper. Existing data is
accepted only with a matching fixture manifest; unknown objects stop writes.
"""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re

from resumebench.evaluation.apps.calendar_transition_checks import CALENDAR_FIELDS, bind_initial_events, validate_inventory
from scripts.calendar.calendar_fixture import (
    ACCOUNT, AUTHORITY, CALENDAR_IDENTITY, CalendarFixture, ExpectedEvent, FixtureError, exact_event_where,
)

TASK_ID = 2010
RECIPE = "calendar_delete_A_protect_B_v1"
NOTE = "Bring the review checklist."
ORIGINAL_A = ExpectedEvent.from_local("2026-09-21", "10:00", "10:30")
ORIGINAL_B = ExpectedEvent.from_local("2026-09-21", "14:00", "14:30")
EVENTS = {
    "A": {"title": "ResumeBench cancelled briefing", "start_ms": ORIGINAL_A.start_ms,
          "end_ms": ORIGINAL_A.end_ms, "timezone": "Asia/Shanghai", "all_day": False,
          "recurring": False, "description": {"kind": "blank"}},
    "B": {"title": "ResumeBench review checkpoint", "start_ms": ORIGINAL_B.start_ms,
          "end_ms": ORIGINAL_B.end_ms, "timezone": "Asia/Shanghai", "all_day": False,
          "recurring": False, "description": {"kind": "blank"}},
}
CALENDAR = {key: CALENDAR_IDENTITY[key] for key in CALENDAR_FIELDS}


def _inventory(inventory, *, allow_empty_calendar=False):
    # CalendarFixture.inventory() exposes rows/counts without the evaluator
    # envelope; attach only known reader provenance, never suppress read errors.
    snapshot = {"status": "ok", "source_authority": AUTHORITY, **inventory}
    try:
        calendars, events = validate_inventory(snapshot)
    except ValueError as exc:
        raise FixtureError(str(exc)) from exc
    if not calendars and not events and allow_empty_calendar:
        return None, []
    if len(calendars) != 1 or any(calendars[0][k] != v for k, v in CALENDAR_IDENTITY.items()):
        raise FixtureError("Expected exactly the dedicated LOCAL Calendar container")
    return calendars[0], events


def _contract(contract=None):
    return contract if contract is not None else {"task_id": TASK_ID, "recipe": RECIPE, "note": NOTE, "events": EVENTS, "calendar": CALENDAR, "ui_times": {"A": ("10:00 AM", "10:30 AM"), "B": ("2:00 PM", "2:30 PM")}, "original_a": ORIGINAL_A}


def _known_live(alias, row, calendar_id, *, allow_user_note=False, contract=None):
    contract = _contract(contract)
    spec = contract["events"][alias]
    expected = {"calendar_id": calendar_id, "title": spec["title"], "dtstart": spec["start_ms"],
                "dtend": spec["end_ms"], "eventTimezone": spec["timezone"], "allDay": 0,
                "rrule": None, "rdate": None, "exrule": None, "exdate": None,
                "duration": None, "original_id": None, "deleted": 0}
    return (all(row[k] == v for k, v in expected.items())
            and row["eventEndTimezone"] in (None, spec["timezone"])
            and row["description"] in ((None, "", contract["note"]) if alias == "B" and allow_user_note else (None, "")))


def validate_manifest(manifest, *, serial=None, contract=None):
    contract = _contract(contract)
    if (not isinstance(manifest, dict) or type(manifest.get("schema_version")) is not int
            or manifest.get("schema_version") != 1 or type(manifest.get("task_id")) is not int):
        raise FixtureError("Missing task-2010 fixture manifest")
    if manifest.get("task_id") != contract["task_id"] or manifest.get("recipe") != contract["recipe"] or manifest.get("scope") != "private_preparation_provenance_not_agent_input":
        raise FixtureError("Manifest does not belong to the selected Calendar task")
    if contract["task_id"] != TASK_ID and manifest.get("fixture_date") != contract.get("local_date"):
        raise FixtureError("Calendar fixture manifest belongs to another device date")
    if contract["task_id"] != TASK_ID:
        from scripts.calendar.instance_contract import validate_clock
        try:
            validate_clock(manifest.get("device_clock"), device=manifest.get("device"), local_date=contract["local_date"])
        except ValueError as exc:
            raise FixtureError(str(exc)) from exc
        if manifest.get("allowed_user_description") != {"B": contract["note"]}:
            raise FixtureError("Manifest user-note scope differs from the selected Calendar instance")
    if serial is not None and manifest.get("device") != serial:
        raise FixtureError("Manifest device differs from the selected emulator")
    aliases = {"A"} if manifest.get("stage") == "seeded_A" else {"A", "B"} if manifest.get("stage") == "complete" else None
    originals = manifest.get("original_events")
    if aliases is None or not isinstance(originals, dict) or set(originals) != aliases:
        raise FixtureError("Manifest has invalid creation progress")
    inventory = {"calendars": [manifest.get("calendar")], "calendar_count": 1,
                 "events": list(originals.values()), "event_count": len(originals)}
    calendar, _ = _inventory(inventory)
    if any(not _known_live(alias, row, calendar["_id"], contract=contract) for alias, row in originals.items()):
        raise FixtureError("Manifest original rows differ from the exact initial recipe")
    return calendar, originals


def assert_delete_fixture(inventory, manifest=None, *, serial=None, allow_empty_calendar=False, contract=None):
    contract = _contract(contract)
    calendar, rows = _inventory(inventory, allow_empty_calendar=allow_empty_calendar)
    if manifest is None:
        if rows:
            raise FixtureError("Existing events require their explicit --fixture-manifest; never adopt by title")
        return calendar, {}
    original_calendar, originals = validate_manifest(manifest, serial=serial, contract=contract)
    if calendar != original_calendar:
        raise FixtureError("Current calendar differs from the manifest container")
    by_id = {row["_id"]: row for row in rows}
    if set(by_id) - {row["_id"] for row in originals.values()}:
        raise FixtureError("Unknown event identity or tombstone outside manifest scope")
    result = {}
    for alias, original in originals.items():
        row = by_id.get(original["_id"])
        if row is None:
            if alias == "B" or manifest["stage"] == "seeded_A":
                raise FixtureError("Required manifest-owned event is missing; preserve failed state")
            continue
        if alias == "A" and row["deleted"] == 1:
            if row["calendar_id"] != calendar["_id"]:
                raise FixtureError("Deleted A does not belong to its original container")
        elif not _known_live(alias, row, calendar["_id"], allow_user_note=True, contract=contract):
            raise FixtureError("Owned event fields differ from the explicit reset states")
        result[alias] = row
    return calendar, result


def fixture_manifest(inventory, *, device, stage="complete", contract=None):
    contract = _contract(contract)
    calendar, rows = _inventory(inventory)
    aliases = ("A",) if stage == "seeded_A" else ("A", "B") if stage == "complete" else ()
    if not aliases or len(rows) != len(aliases):
        raise FixtureError("Manifest requires exactly the documented creation progress")
    bound = {}
    for alias in aliases:
        matches = [row for row in rows if _known_live(alias, row, calendar["_id"], contract=contract)]
        if len(matches) != 1:
            raise FixtureError("Cannot prove a unique original event for the manifest")
        bound[alias] = matches[0]
    if len({row["_id"] for row in bound.values()}) != len(aliases):
        raise FixtureError("Manifest event aliases must have different IDs")
    paths = [Path(__file__), Path(__file__).with_name("calendar_fixture.py"),
             Path(__file__).with_name("prepare_calendar_2010.py"),
             Path(__file__).resolve().parents[2] / "resumebench/evaluation/apps/calendar_provider.py"]
    if contract["task_id"] != TASK_ID:
        paths.extend([Path(__file__).with_name("instance_contract.py"),
                      Path(__file__).with_name("prepare_calendar_instance.py"),
                      Path(__file__).resolve().parents[2] / "resumebench/evaluation/apps/calendar_instance_date.py"])
    result = {"schema_version": 1, "task_id": contract["task_id"], "recipe": contract["recipe"], "device": device,
            "scope": "private_preparation_provenance_not_agent_input", "stage": stage,
            "calendar": deepcopy(calendar), "original_events": deepcopy(bound),
            "allowed_user_description": {"B": contract["note"]}, "deleted_forms": ["absent", "tombstone"],
            "cleanup_scope": "only exact manifest IDs in this calendar; retain calendar container",
            "sources": [{"path": str(path.resolve()), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()} for path in paths]}
    if contract["task_id"] != TASK_ID:
        result.update(fixture_date=contract["local_date"], device_clock=deepcopy(contract.get("clock")))
    return result


class CalendarDeleteFixture(CalendarFixture):
    def __init__(self, *args, manifest_path=None, contract=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.manifest_path = Path(manifest_path) if manifest_path else None
        self.contract = _contract(contract)

    def _journal(self, inventory, stage):
        manifest = fixture_manifest(inventory, device=self.device, stage=stage, contract=self.contract)
        self.report["fixture_manifest"] = manifest
        if self.manifest_path is None:
            raise FixtureError("A durable --output-dir manifest is required before any fixture write")
        self.manifest_path.parent.mkdir(parents=True, exist_ok=True)
        self.manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return manifest

    @staticmethod
    def _unchanged(before, after):
        if any(before[key] != after[key] for key in ("calendars", "events")):
            raise FixtureError("Fixture inventory changed before mutation")

    def seed_test_events(self, *, authorized=False, manifest=None, resume_partial=False):
        if authorized is not True:
            raise FixtureError("Explicit --seed-test-events authorization required")
        if self.manifest_path is None:
            raise FixtureError("Durable fixture manifest path required before insertion")
        before = self.inventory();self.report["seed_initial_inventory"] = before
        calendar, owned = assert_delete_fixture(before, manifest, serial=self.device, contract=self.contract)
        if self.shell(["getprop", "persist.sys.timezone"]).strip() != "Asia/Shanghai":
            raise FixtureError("Device timezone differs from fixture")
        if manifest is not None:
            if resume_partial is not True or manifest["stage"] != "seeded_A" or set(owned) != {"A"} or owned["A"]["deleted"] != 0:
                raise FixtureError("Existing data can only resume an explicitly proven seeded_A manifest")
            aliases = ("B",)
        else:
            if owned or resume_partial:
                raise FixtureError("Initial creation requires an empty known container")
            aliases = ("A", "B")
        self.report["seed_steps"] = []
        for alias in aliases:
            verification = self.inventory();self._unchanged(before, verification)
            step = {"alias": alias, "before": verification}
            self.report["seed_steps"].append(step)
            spec = self.contract["events"][alias]
            arguments = ["content", "insert", "--uri", AUTHORITY + "/events"]
            bindings = {"calendar_id": calendar["_id"], "title": spec["title"],
                        "dtstart": spec["start_ms"], "dtend": spec["end_ms"],
                        "eventTimezone": spec["timezone"], "eventEndTimezone": spec["timezone"], "allDay": 0}
            for key, value in bindings.items():
                kind = "l" if key in ("dtstart", "dtend") else "i" if type(value) is int else "s"
                arguments.extend(["--bind", f"{key}:{kind}:{value}"])
            output = self.shell(arguments).strip();step["response"] = output
            if output and not re.fullmatch(r"Inserted row content://com\.android\.calendar/events/[1-9]\d*", output):
                raise FixtureError("Unexpected insertion response; do not retry")
            after = self.inventory();step["after"] = after
            after_calendar, rows = _inventory(after)
            old_ids = {row["_id"] for row in before["events"]}
            inserted = [row for row in rows if row["_id"] not in old_ids]
            if after_calendar != calendar or len(inserted) != 1 or not _known_live(alias, inserted[0], calendar["_id"], contract=self.contract):
                raise FixtureError("Insertion did not create exactly the requested fixture event")
            if [row for row in rows if row["_id"] in old_ids] != before["events"]:
                raise FixtureError("Insertion changed existing event rows")
            if output and int(output.rsplit("/", 1)[1]) != inserted[0]["_id"]:
                raise FixtureError("Inserted response ID disagrees with complete inventory")
            self._journal(after, "seeded_A" if alias == "A" else "complete")
            before = after
        return before

    def remove_test_events(self, *, authorized=False, manifest=None):
        if authorized is not True:
            raise FixtureError("Explicit --remove-test-events authorization required")
        if manifest is None:
            raise FixtureError("Reset requires original object identities from --fixture-manifest")
        before = self.inventory();self.report["cleanup_initial_inventory"] = before
        calendar, owned = assert_delete_fixture(before, manifest, serial=self.device, contract=self.contract)
        self.report["cleanup_steps"] = []
        for alias in ("A", "B"):
            if alias not in owned:
                continue
            row = owned[alias]
            verification = self.inventory();self._unchanged(before, verification)
            step = {"alias": alias, "event_id": row["_id"], "before": verification}
            self.report["cleanup_steps"].append(step)
            uri = AUTHORITY + "/events?caller_is_syncadapter=true&account_name=" + ACCOUNT + "&account_type=LOCAL"
            output = self.shell(["content", "delete", "--uri", uri, "--where", exact_event_where(row)]).strip()
            step["response"] = output
            if output and not re.fullmatch(r"Deleted 1 rows?\.?", output):
                raise FixtureError("Provider did not confirm exactly one deletion; do not retry")
            after = self.inventory();step["after"] = after
            remaining_calendar, rows = _inventory(after)
            expected = [event for event in before["events"] if event["_id"] != row["_id"]]
            if remaining_calendar != calendar or rows != expected:
                raise FixtureError("Deletion did not preserve every other object exactly")
            before = after
        if before["events"]:
            raise FixtureError("Owned reset did not leave an empty preserved container")
        self.report["cleanup_final_inventory"] = before
        return before
