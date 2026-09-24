"""External preparation for Calendar 2010; never invoked during Agent runs.

The two-event schedule and blank saved-A detail were measured on the fixed
Calendar 2010 environment in preparation-k9r0j4kw. The eight-action manual
reference also measured blank/saved-note B details. These are calibration
observations, not evidence of Agent success or repeated replay stability.
No delete dialog or post-save return path is used by this preparer.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.batch.legacy_guards import guard_initial

from scripts.calendar.calendar_delete_fixture import (
    AUTHORITY, CALENDAR, EVENTS, ORIGINAL_A, TASK_ID, CalendarDeleteFixture, FixtureError,
    assert_delete_fixture, bind_initial_events, fixture_manifest, _contract,
)
from scripts.calendar.prepare_calendar_2003 import (
    PACKAGE, PREFIX, CalendarPreparer, PreparationError, _main, inspect_home, nodes, one, saved_time_agrees, tree,
)

UI_TIMES = {"A": ("10:00 AM", "10:30 AM"), "B": ("2:00 PM", "2:30 PM")}
ENVIRONMENT = {"android_api": 31, "app_version": "2021.23.2-379299120-release", "width": 1080,
               "height": 2400, "density": 420, "locale": "en-US", "orientation": "portrait", "timezone": "Asia/Shanghai"}
UI_STRUCTURE_BASIS = {
    "scope": "recorded_task_2010_preparation_and_manual_reference_not_agent_evaluation",
    "preparation": "artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-calibration/preparation-k9r0j4kw",
    "saved_details": "artifacts/resumebench-p2-expansion-20260918T160642Z/calendar-note-reference-rvpxyh8p",
    "measured": ["two_original_events_on_schedule", "blank_saved_A_detail", "blank_and_noted_saved_B_detail"],
    "existing_editor_policy": "stop_without_discarding",
}


def event_accessibility(alias, contract=None):
    contract = _contract(contract)
    start, end = contract["ui_times"][alias]
    return f'{contract["events"][alias]["title"]}, Response: Not responded, {start} – {end}'


def inspect_baseline(state, contract=None):
    contract = _contract(contract)
    inspect_home(state)
    root = tree(state)
    for alias in contract["events"]:
        matches = [n for n in root.iter() if n.get("content-desc") == event_accessibility(alias, contract)]
        if len(matches) != 1 or matches[0].get("displayed") != "true" or matches[0].get("enabled") != "true":
            raise PreparationError("Both original task events must be uniquely visible on the schedule")
    return {"visible_aliases": ["A", "B"], "source": state.get("directory")}


def inspect_saved_detail(state, owned):
    root = _main(state)
    if nodes(root, PREFIX + "expanded_recycler") or any(n.get("class") == "android.widget.EditText" for n in root.iter()):
        raise PreparationError("Open editors are not supported reset states; preserve the draft")
    title = one(root, PREFIX + "title").get("text")
    aliases = [alias for alias, row in owned.items() if row["deleted"] == 0 and row["title"] == title]
    if len(aliases) != 1:
        raise PreparationError("Saved detail must belong to exactly one manifest-owned live event")
    alias = aliases[0];row = owned[alias]
    if one(root, PREFIX + "cancel").get("content-desc") != "Close" or one(root, PREFIX + "info_action_edit_hit").get("content-desc") != "Edit":
        raise PreparationError("Unknown saved event controls")
    if not saved_time_agrees(state, one(root, PREFIX + "time"), row):
        raise PreparationError("Saved event time differs from its known provider row")
    descriptions = [n.get("text") for n in nodes(root, PREFIX + "first_line_text") if n.get("text")]
    if descriptions != ([row["description"]] if row["description"] else []):
        raise PreparationError("Saved description differs from complete provider evidence")
    return {"alias": alias, "event_id": row["_id"], "source": state.get("directory")}


def assert_initial(inventory, contract=None):
    contract = _contract(contract)
    state = {"status": "ok", "source_authority": AUTHORITY, **inventory}
    if bind_initial_events(contract["calendar"], contract["events"], state) is None:
        raise PreparationError("Baseline requires original live A/B with blank descriptions")


class CalendarDeletePreparer(CalendarPreparer):
    def __init__(self, *args, contract=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.contract = _contract(contract)

    def run(self, desired, *, seed_test_events=False, remove_test_events=False,
            seed_local_calendar=False, manifest=None, resume_partial_seed=False):
        if desired not in ("baseline", "entry", "cleanup"):
            raise ValueError("Unknown desired preparation state")
        if desired == "cleanup" and (not remove_test_events or manifest is None):
            raise PreparationError("Cleanup requires --remove-test-events and --fixture-manifest")
        if resume_partial_seed and (not seed_test_events or manifest is None or remove_test_events):
            raise PreparationError("Partial recovery requires only --seed-test-events and its original partial manifest")
        initial = self.inventory("initial");self.report["initial_inventory"] = initial
        guard_initial(self.contract["task_id"], initial)
        calendar, owned = assert_delete_fixture(initial, manifest, serial=self.provider.device,
                                                 allow_empty_calendar=seed_local_calendar, contract=self.contract)
        needs_seed = remove_test_events or not owned or resume_partial_seed
        if desired != "cleanup" and needs_seed and not seed_test_events:
            raise PreparationError("Empty/reset fixture requires --seed-test-events")
        if desired != "cleanup" and not needs_seed:
            assert_initial(initial, self.contract)
        state = self.capture("initial")
        if not any(a.startswith(PACKAGE + "/") for a in state.get("activity", [])):
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait("calendar_foreground", lambda s:any(a.startswith(PACKAGE + "/") for a in s.get("activity", [])))
        root = _main(state)
        if nodes(root, PREFIX + "expanded_recycler"):
            raise PreparationError("Existing event drafts require separate device calibration; no implicit discard")
        if nodes(root, PREFIX + "info_action_edit_hit"):
            self.report["closed_detail"] = inspect_saved_detail(state, owned)
            self.click(PREFIX + "cancel")
            state = self.wait("calendar_home", lambda s:bool(nodes(tree(s), PREFIX + "floating_action_button")))
        inspect_home(state)
        if calendar is None:
            self.provider.seed_local_calendar(self.contract["original_a"], authorized=seed_local_calendar)
        if remove_test_events:
            self.provider.remove_test_events(authorized=True, manifest=manifest)
        current = self.inventory("before_seed")
        if desired == "cleanup":
            assert_delete_fixture(current, contract=self.contract)
            state = self.capture("cleanup_home")
            inspect_home(state)
            verified = self.inventory("cleanup_verified")
            self.provider._unchanged(current, verified)
            self.report.update(final_inventory=verified, final_check="owned_calendar_empty")
            return
        if needs_seed:
            current = self.provider.seed_test_events(authorized=seed_test_events,
                        manifest=manifest if resume_partial_seed else None, resume_partial=resume_partial_seed)
        assert_initial(current, self.contract)
        # Preserve the owned ID record before any subsequent UI navigation can fail.
        provenance = fixture_manifest(current, device=self.provider.device, contract=self.contract)
        self.report["fixture_manifest"] = provenance
        (self.directory / "fixture_manifest.json").write_text(json.dumps(provenance, ensure_ascii=False, indent=2)+"\n")
        self.click(PREFIX + "action_today")

        def ready(value):
            try:
                inspect_baseline(value, self.contract);return True
            except PreparationError:
                return False

        state = self.wait("both_original_events_visible", ready)
        self.report["baseline_ui"] = inspect_baseline(state, self.contract)
        baseline = self.inventory("baseline");assert_initial(baseline, self.contract)
        self.provider._unchanged(current, baseline)
        _, owned = assert_delete_fixture(baseline, provenance, serial=self.provider.device, contract=self.contract)
        if desired == "entry":
            self.act({"op": "click", "target": {"by": "accessibility_id", "value": event_accessibility("A", self.contract)}})
            state = self.wait("saved_A_detail", lambda s:bool(nodes(tree(s), PREFIX + "info_action_edit_hit")))
            detail = inspect_saved_detail(state, owned)
            if detail["alias"] != "A":
                raise PreparationError("Entry must be the original saved A detail")
            self.report["entry_detail"] = detail
        final = self.inventory("final");self.provider._unchanged(baseline, final)
        self.report.update(final_inventory=final, final_check=f"calendar_{self.contract['task_id']}_"+("entry" if desired == "entry" else "home"))


def main(argv=None, *, instance=None):
    task_id = TASK_ID if instance is None else instance["task_id"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", choices=("baseline", "entry", "cleanup"), default="baseline")
    parser.add_argument("--seed-test-events", action="store_true")
    parser.add_argument("--remove-test-events", action="store_true")
    parser.add_argument("--seed-local-calendar", action="store_true")
    parser.add_argument("--resume-partial-seed", action="store_true")
    parser.add_argument("--fixture-manifest", type=Path)
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--tasks-config", type=Path, help="Optional registered registry; omit for external pre-registration calibration")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/calendar-2010-preparation")
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve()))
    report = {"scope": "fixture_preparation_not_agent_evaluation", "task_id": task_id, "model_calls": 0,
              "started_at": datetime.now(timezone.utc).isoformat(), "requested_state": args.state,
              "seed_test_events_authorized": args.seed_test_events, "remove_test_events_authorized": args.remove_test_events,
              "resume_partial_seed_authorized": args.resume_partial_seed,
              "source_manifest": str(args.fixture_manifest) if args.fixture_manifest else None,
              "ui_structure_basis": UI_STRUCTURE_BASIS, "provider": {}, "passed": False}
    device = None

    def record(payload):
        with (directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False)+"\n")

    try:
        manifest = json.loads(args.fixture_manifest.read_text()) if args.fixture_manifest else None
        task = {"id": task_id, "app": PACKAGE, "environment": dict(ENVIRONMENT)}
        if args.tasks_config:
            from resumebench.core.config import load_suite
            task = next(t for t in load_suite(args.tasks_config, mode="no_takeover")["tasks"] if t["id"] == task_id)
            if task["app"] != PACKAGE or any(task["environment"].get(k) != v for k, v in ENVIRONMENT.items()):
                raise PreparationError("Task environment differs from the Calendar fixture recipe")
        from resumebench.devices.appium import AppiumDevice
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              width=1080, height=2400, event_callback=record)
        provider = CalendarDeleteFixture(args.device, args.adb, report=report["provider"],
                                         manifest_path=directory / "fixture_manifest.json")
        contract = _contract()
        if instance is not None:
            from scripts.calendar.instance_contract import read_device_contract
            contract = read_device_contract(provider, instance)
            provider.contract = contract
            report["fixture_date"] = contract["local_date"]
            report["device_clock"] = contract["clock"]
        preparer = CalendarDeletePreparer(device, provider, None, directory, report,
                                         expected=contract["original_a"], contract=contract)
        report["environment"] = device.preflight(task, deadline=preparer.deadline)
        preparer.run(args.state, seed_test_events=args.seed_test_events, remove_test_events=args.remove_test_events,
                     seed_local_calendar=args.seed_local_calendar, manifest=manifest, resume_partial_seed=args.resume_partial_seed)
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if device is not None:
            try:
                device.close();report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__, "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n")
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "error": report.get("error")}))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
