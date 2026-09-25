"""Prepare Calendar create/reschedule instances using one frozen emulator date."""

from copy import deepcopy
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET
from scripts.calendar.operation_contract import validate_record, read_device_contract
from scripts.calendar.operation_fixture import CalendarOperationFixture, assert_fixture
from scripts.calendar.calendar_fixture import TITLE, DESCRIPTION, AUTHORITY
from scripts.calendar.prepare_calendar_2003 import (
    CalendarPreparer,
    PreparationError,
    PACKAGE,
    PREFIX,
    ACTIVITY,
    tree,
    nodes,
    one,
    _main,
    inspect_home,
    inspect_draft,
)
from scripts.calendar.prepare_calendar_2010 import ENVIRONMENT, inspect_saved_detail
from resumebench.batch.legacy_guards import guard_initial
from resumebench.evaluation.apps.calendar_instance_date import (
    freeze_calendar_fixture_date,
)

ROOT = Path(__file__).resolve().parents[2]


def inspect_operation_draft(state, contract):
    root = tree(state)
    actual_title = one(root, PREFIX + "title").get("text")
    if actual_title not in (contract["title"], "Add title"):
        raise PreparationError("Draft title is not the selected instance")
    for node in root.iter():
        if node.get("hint") == "Add description" and node.get("text") not in (
            "Add description",
            "",
            contract["note"],
        ):
            raise PreparationError("Draft contains an unrelated description")
    # Translate only exact known task values before reusing strict schema checks.
    for node in root.iter():
        if (
            node.get("resource-id") == PREFIX + "title"
            and node.get("text") == contract["title"]
        ):
            node.set("text", TITLE)
        if (
            node.get("hint") == "Add description"
            and node.get("text") == contract["note"]
        ):
            node.set("text", DESCRIPTION)
    normalized = {**state, "xml": ET.tostring(root, encoding="unicode")}
    observed = inspect_draft(normalized)
    if contract["source_task_id"] == 2006:
        if observed["title"] != TITLE or observed["description"] != DESCRIPTION:
            raise PreparationError("Edit draft lost preserved title/description")
        from resumebench.evaluation.apps.calendar_instance_date import _editor_date
        from datetime import date

        expected_date = _editor_date(date.fromisoformat(contract["event_date"]))
        if any(
            observed["date_time"][label] != expected_date
            for label in ("Start date", "End date")
        ):
            raise PreparationError("Edit draft date differs from frozen D+1")
        times = (observed["date_time"]["Start time"], observed["date_time"]["End time"])
        if times not in contract["ui_times"].values():
            raise PreparationError("Edit draft times differ from owned known states")
    return observed


class CalendarOperationPreparer(CalendarPreparer):
    def __init__(self, *args, contract, **kwargs):
        super().__init__(
            *args,
            expected=contract["initial"] or contract["goal"],
            timeout=600,
            **kwargs,
        )
        self.contract = contract
        self.frozen = None

    def capture(self, label):
        state = super().capture(label)
        if self.frozen is None:
            self.frozen = freeze_calendar_fixture_date(state)
            if self.frozen["date"] != self.contract["device_date"]:
                raise PreparationError(
                    "Preparation crossed the frozen target-device date"
                )
        state["calendar_fixture_date"] = deepcopy(self.frozen)
        if state.get("directory"):
            (Path(state["directory"]) / "state.json").write_text(
                json.dumps(state, ensure_ascii=False, indent=2) + "\n"
            )
        return state

    def run(
        self,
        desired,
        *,
        seed_local_calendar=False,
        seed_test_event=False,
        remove_test_event=False,
        discard_test_editor=False,
    ):
        c = self.contract
        prefix = f"calendar_{c['task_id']}_"
        if desired not in ("baseline", "entry", "cleanup"):
            raise PreparationError("Unknown desired Calendar operation state")
        initial = self.inventory("initial")
        self.report["initial_inventory"] = initial
        guard_initial(c["task_id"], initial)
        calendar, event = assert_fixture(
            initial, c, allow_empty_calendar=seed_local_calendar
        )
        if event is not None and c["source_task_id"] == 2003 and not remove_test_event:
            raise PreparationError(
                "Creation fixture must begin empty; explicit owned removal required"
            )
        if (
            event is not None
            and c["source_task_id"] == 2006
            and not remove_test_event
            and (event["dtstart"], event["dtend"])
            != (c["initial"].start_ms, c["initial"].end_ms)
        ):
            raise PreparationError("Edit baseline requires original timestamps")
        if (
            desired != "cleanup"
            and c["source_task_id"] == 2006
            and (event is None or remove_test_event)
            and not seed_test_event
        ):
            raise PreparationError("Edit setup requires --seed-test-event")
        state = self.capture("initial")
        if state.get("activity") != [ACTIVITY]:
            self.act({"op": "activate_app", "package": PACKAGE})
            state = self.wait(
                "calendar_foreground", lambda s: s.get("activity") == [ACTIVITY]
            )
        root = _main(state)
        if nodes(root, PREFIX + "expanded_recycler"):
            if not discard_test_editor and not (
                c["source_task_id"] == 2003 and remove_test_event
            ):
                raise PreparationError(
                    "Existing draft requires explicit owned discard authorization"
                )
            self.act({"op": "hide_keyboard"})
            state = self.capture("owned_draft")
            self.report["discarded_draft"] = inspect_operation_draft(state, c)
            before_discard = self.inventory("before_discard")
            if any(
                before_discard[key] != initial[key] for key in ("calendars", "events")
            ):
                raise PreparationError("Provider changed before draft discard")
            self.click(PREFIX + "close")
            state = self.wait(
                "cancelled_or_confirmation",
                lambda s: bool(nodes(tree(s), PREFIX + "floating_action_button"))
                or bool(nodes(tree(s), "android:id/message")),
            )
            if nodes(tree(state), "android:id/message"):
                if (
                    one(tree(state), "android:id/message").get("text")
                    != "Discard this event?"
                    or one(tree(state), "android:id/button2").get("text") != "Discard"
                ):
                    raise PreparationError("Unknown Calendar discard dialog")
                self.click("android:id/button2")
                state = self.wait(
                    "home_after_discard",
                    lambda s: bool(nodes(tree(s), PREFIX + "floating_action_button"))
                    and not nodes(tree(s), "android:id/message"),
                )
            after_discard = self.inventory("after_discard")
            if any(
                after_discard[key] != initial[key] for key in ("calendars", "events")
            ):
                raise PreparationError("Discard changed the persisted event")
            root = _main(state)
        if nodes(root, PREFIX + "info_action_edit_hit"):
            inspect_saved_detail(state, {"target": event} if event else {})
            self.click(PREFIX + "cancel")
            state = self.wait(
                "home",
                lambda s: bool(nodes(tree(s), PREFIX + "floating_action_button")),
            )
        inspect_home(state)
        if calendar is None:
            self.provider.seed_local_calendar(
                c["initial"] or c["goal"], authorized=seed_local_calendar
            )
        if event is not None and remove_test_event:
            self.provider.remove_operation_event(authorized=True)
        inventory = self.inventory("before_seed")
        _, event = assert_fixture(inventory, c)
        if desired == "cleanup":
            if event is not None:
                raise PreparationError("Cleanup still contains an owned event")
        elif c["source_task_id"] == 2006 and event is None:
            inventory = self.provider.seed_operation_event(authorized=seed_test_event)
        self.click(PREFIX + "action_today")
        if desired == "cleanup":
            state = self.wait(
                "cleanup_home",
                lambda s: bool(nodes(tree(s), PREFIX + "floating_action_button")),
            )
            inspect_home(state)
        else:
            state = self.wait_check(prefix + "home_ui")
        baseline = self.inventory("baseline")
        calendar, event = assert_fixture(baseline, c)
        self.report["baseline_inventory"] = baseline
        combined = {
            **state,
            "calendar_provider": {
                **baseline,
                "status": "ok",
                "source_authority": AUTHORITY,
            },
        }
        if (
            desired != "cleanup"
            and self.checker.check(prefix + "home", combined)["status"] != "true"
        ):
            raise PreparationError("Initial Calendar check failed")
        if event:
            self.report["fixture_manifest"] = {
                "schema_version": 1,
                "task_id": c["task_id"],
                "event_id": event["_id"],
                "calendar_id": calendar["_id"],
                "original_event": deepcopy(event),
                "clock": c["clock"],
            }
            (self.directory / "fixture_manifest.json").write_text(
                json.dumps(self.report["fixture_manifest"], indent=2) + "\n"
            )
        if desired == "entry":
            if c["source_task_id"] == 2003:
                self.click(PREFIX + "floating_action_button")
                self.wait(
                    "new_editor",
                    lambda s: bool(nodes(tree(s), PREFIX + "expanded_recycler")),
                )
                self.act(
                    {
                        "op": "input",
                        "target": {"by": "id", "value": PREFIX + "title"},
                        "text": c["title"],
                        "clear": True,
                    }
                )
            else:
                start, end = c["ui_times"]["initial"]
                self.act(
                    {
                        "op": "click",
                        "target": {
                            "by": "accessibility_id",
                            "value": f"{c['title']}, Response: Not responded, {start} – {end}",
                        },
                    }
                )
                state = self.wait(
                    "owned_detail",
                    lambda s: bool(nodes(tree(s), PREFIX + "info_action_edit_hit")),
                )
                inspect_saved_detail(state, {"target": event})
                self.click(PREFIX + "info_action_edit_hit")
            self.act({"op": "hide_keyboard"})
            state = self.wait_check(prefix + "ready")
            inspect_operation_draft(state, c)
        final = self.inventory("final")
        if any(final[key] != baseline[key] for key in ("calendars", "events")):
            raise PreparationError("Preparing the UI changed saved Calendar data")
        self.report.update(
            final_inventory=final,
            final_check=prefix + ("ready" if desired == "entry" else "home"),
            fixture_date=c["device_date"],
            event_date=c["event_date"],
        )


def main(argv=None, *, instance):
    validate_record(instance)
    tid = instance["task_id"]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--state", choices=("baseline", "entry", "cleanup"), default="baseline"
    )
    for name in (
        "seed-local-calendar",
        "seed-test-event",
        "remove-test-event",
        "discard-test-editor",
    ):
        parser.add_argument("--" + name, action="store_true")
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument(
        "--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb")
    )
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument(
        "--tasks-config", type=Path, default=ROOT / "resumebench/configs/tasks.json"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=ROOT / f"artifacts/calendar-{tid}-preparation",
    )
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    directory = Path(
        tempfile.mkdtemp(prefix="preparation-", dir=args.output_dir.resolve())
    )
    report = {
        "scope": "fixture_preparation_not_agent_evaluation",
        "task_id": tid,
        "model_calls": 0,
        "requested_state": args.state,
        "passed": False,
        "provider": {},
        "started_at": datetime.now(timezone.utc).isoformat(),
        "instance": deepcopy(instance),
    }
    device = None

    def log(payload):
        with (directory / "events.jsonl").open("a") as stream:
            stream.write(json.dumps(payload) + "\n")

    try:
        from resumebench.devices.appium import AppiumDevice
        from resumebench.core.config import load_suite
        from scripts.calendar.calendar_fixture import CalendarFixture

        suite = load_suite(args.tasks_config, mode="no_takeover")
        task = next(t for t in suite["tasks"] if t["id"] == tid)
        if task["app"] != PACKAGE or task["environment"] != ENVIRONMENT:
            raise PreparationError("Calendar environment differs from contract")
        reader = CalendarFixture(args.device, args.adb, report=report["provider"])
        contract = read_device_contract(reader, instance)
        report["fixture_clock"] = contract["clock"]
        provider = CalendarOperationFixture(
            args.device, args.adb, report=report["provider"], contract=contract
        )
        device = AppiumDevice(
            args.device,
            adb_path=args.adb,
            appium_url=args.appium_url,
            width=1080,
            height=2400,
            event_callback=log,
        )
        helper = CalendarOperationPreparer(
            device, provider, suite["checks"], directory, report, contract=contract
        )
        report["environment"] = device.preflight(task, deadline=helper.deadline)
        helper.run(
            args.state,
            seed_local_calendar=args.seed_local_calendar,
            seed_test_event=args.seed_test_event,
            remove_test_event=args.remove_test_event,
            discard_test_editor=args.discard_test_editor,
        )
        report["passed"] = True
    except Exception as exc:
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report["session_cleanup"] = {"status": "ok"}
            except Exception as exc:
                report["passed"] = False
                report["session_cleanup"] = {"status": "error", "message": str(exc)}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        (directory / "result.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n"
        )
    print(
        json.dumps(
            {
                "directory": str(directory),
                "passed": report["passed"],
                "error": report.get("error"),
            }
        )
    )
    return 0 if report["passed"] else 1
