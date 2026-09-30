"""Prepare YouTube guest seeds with bounded UI actions, outside Agent runs.

The receipt owns only this test's declaration and screenshots, never accounts
or application data. Preparation stops YouTube's previous playback and starts
the declared public UI; it never clears the app or writes a private database.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.evaluation.apps import youtube_evidence as yt
from resumebench.evaluation.checks import Checker
from scripts.youtube import ui, templates_config, instance_config


class PreparationError(RuntimeError):
    pass


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise PreparationError("refuse_symlink_youtube_receipt")
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class YoutubePreparer:
    def __init__(self, device, task_id, directory, report, *, checker=None, timeout=360):
        try:
            self.source_task, self.parameters = instance_config.task_contract(task_id)
        except ValueError as exc:
            raise PreparationError("unsupported_youtube_task") from exc
        self.device, self.task_id = device, task_id
        self.directory, self.report = Path(directory), report
        self.deadline, self.official_checker = time.monotonic() + timeout, checker
        self.checker = Checker({"version": 10, "checks": (templates_config.rules() if self.source_task in templates_config.TASK_IDS
            else ui.rules(target_speed=self.parameters["target_speed"]))})
        self.report.update(actions=[], captures=[], checks=[], evidence=[])

    def capture(self, label):
        directory = self.directory / "captures" / f'{len(self.report["captures"]):03d}-{label}'
        state = self.device.capture(directory, deadline=self.deadline)
        self.report["captures"].append(str(directory))
        return state

    def matches(self, name, state):
        result = self.checker.check(name, state)
        self.report["checks"].append({"name": name, "result": result})
        if result["status"] == "error":
            raise PreparationError("youtube_unreadable_ui: " + name)
        return result["status"] == "true"

    def wait(self, names, *, timeout=40):
        names = [names] if isinstance(names, str) else list(names)
        end = min(self.deadline, time.monotonic() + timeout)
        while time.monotonic() < end:
            state = self.capture(names[0])
            matching = [name for name in names if self.matches(name, state)]
            if len(matching) > 1:
                raise PreparationError("ambiguous_youtube_ui_state")
            if matching:
                return matching[0], state
            time.sleep(min(0.3, max(0, end - time.monotonic())))
        raise PreparationError("youtube_ui_did_not_settle: " + ",".join(names))

    def control(self, action, *, before=None, after=None):
        if before:
            self.wait(before)
        record = {"action": deepcopy(action), "before": before, "after": after, "status": "attempted"}
        self.report["actions"].append(record)
        execution = self.device.execute_control(action, deadline=self.deadline)
        record["execution"] = execution
        if execution.get("success") is not True:
            raise PreparationError("youtube_control_did_not_succeed")
        record["status"] = "completed"
        return self.wait(after)[1] if after else None

    def click(self, target, *, before=None, after=None):
        return self.control({"op": "click", "target": target}, before=before, after=after)

    def home(self):
        self.report["actions"].append({"operation": "stop_only_youtube", "package": yt.PACKAGE})
        self.device._shell("am", "force-stop", yt.PACKAGE, deadline=self.deadline)
        # Explicitly resolve the public launcher intent. On the cloned online
        # test device activate_app returned success without opening this app;
        # MAIN/LAUNCHER -p reliably opens its Shell$HomeActivity alias.
        self.report["actions"].append({"operation": "launch_youtube_main_intent", "package": yt.PACKAGE})
        self.device._shell("am", "start", "-W", "-a", "android.intent.action.MAIN",
                           "-c", "android.intent.category.LAUNCHER", "-p", yt.PACKAGE,
                           deadline=self.deadline)
        return self.wait("home", timeout=60)[1]

    def search(self):
        self.click(ui.selector(description="Search"), before="home", after="editor")
        self.control({"op": "input", "target": ui.selector("search_edit_text"),
                      "text": self.parameters["query"], "clear": True}, before="editor", after="editor")
        self.report["actions"].append({"operation": "submit_search", "query": self.parameters["query"]})
        self.device.execute({"action": "keyevent", "key": "ENTER"}, deadline=self.deadline)
        return self.wait("results", timeout=60)[1]

    def pause_target(self):
        self.click(ui.TARGET_SELECTOR, before="results")
        phase, page = self.wait(["controls_hidden", "playing", "paused"], timeout=90)
        if phase == "controls_hidden":
            self.click(ui.selector("player_overlays"), before="controls_hidden")
            phase, page = self.wait(["playing", "paused"], timeout=45)
        if phase == "playing":
            page = self.click(ui.selector("player_control_play_pause_replay_button"), before="playing", after="paused")
        return page

    def private(self, page):
        if self.source_task in templates_config.TASK_IDS:
            # New templates have UI-only initial and replay-entry guards.
            # The filter's real All value was independently read during setup.
            return page
        value = yt.read_youtube_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)
        path = self.directory / "evidence" / f'{len(self.report["evidence"]):03d}.json'
        write_json(path, value)
        self.report["evidence"].append(str(path))
        yt.validate_youtube_snapshot(value, self.task_id)
        return {**page, "youtube_snapshot": value}

    def run(self, state):
        if state not in {"baseline", "entry"}:
            raise PreparationError("youtube_requires_snapshot_before_task_no_local_cleanup")
        if self.source_task in templates_config.TASK_IDS:
            return self.run_template(state)
        page = self.home()
        if self.source_task == 2056:
            if state == "entry":
                page = self.search()
        else:
            self.search()
            page = self.pause_target()
            page = self.set_speed(self.parameters["initial_speed"])
            if state == "entry":
                page = self.set_speed(self.parameters["target_speed"], leave_menu=True)
        return self.finish(page, state)

    def finish(self, page, state):
        manifest_path = self.directory / "preparation-receipt.json"
        page = self.private(page)
        if self.official_checker is None:
            raise PreparationError("youtube_preparation_requires_registered_checker")
        suffix = "checkpoint" if state == "entry" and self.source_task == 2057 else "entry" if state == "entry" else "initial"
        name = f"youtube_{self.task_id}_" + suffix
        self.report["final_check"] = name
        check = self.official_checker.check(name, page)
        self.report["official_check"] = check
        if check["status"] != "true":
            raise PreparationError("registered_youtube_preparation_check_failed: " + name)
        path = self.directory / "final_state.json"
        write_json(path, page)
        self.report["final_state_path"] = str(path.resolve())
        receipt = {"version": 1, "scope": "online_app_preparation_receipt_not_ownership", "package": yt.PACKAGE,
                   "task_id": self.task_id, "device": self.device.serial, "app_version": yt.VERSION,
                   "requested_state": state, "goal": self.report["goal"], "final_check": name,
                   "evidence": str(path.resolve()), "baseline_restoration_required": True}
        write_json(manifest_path, receipt)
        self.report["preparation_receipt"] = str(manifest_path.resolve())
        return page

    def filter_dialog(self):
        self.click(ui.selector(description="More options"), before="results", after="more")
        return self.click(ui.selector(xpath="//*[@package='" + yt.PACKAGE + "' and @resource-id='" + yt.PREFIX + "title' and @text='Search filters']"),
                          before="more", after=["filter_" + value.lower() for value in ("All", "Videos", "Shorts", "Channels", "Playlists", "Movies")])

    def set_filter_type(self, value, *, apply=True):
        from resumebench.evaluation.apps.youtube_filter_evidence import TYPES
        if value not in TYPES:
            raise PreparationError("unsupported_youtube_search_type")
        self.click(ui.selector("spinner_0"), after=["type_choices_" + item.lower() for item in TYPES])
        page = self.click(ui.selector(xpath="//*[@package='" + yt.PACKAGE + "' and @resource-id='" + yt.PREFIX
            + "spinner_dropdown_item' and @clickable='true' and @text='" + value + "']"), after="filter_" + value.lower())
        if apply:
            page = self.click(ui.selector("apply"), before="filter_" + value.lower(), after="results")
        return page

    def wait_stable_autoplay(self):
        """Require two exact row reads spanning one second, within the deadline."""
        end = min(self.deadline, time.monotonic() + 15)
        previous, since, count = None, None, 0
        while time.monotonic() < end:
            page = self.capture("autoplay_stable")
            now = time.monotonic()
            if now >= end:
                break
            phases = [name for name in ("autoplay_on", "autoplay_off") if self.matches(name, page)]
            if len(phases) > 1:
                raise PreparationError("ambiguous_youtube_autoplay_state")
            phase = phases[0] if phases else None
            if phase is None or phase != previous:
                previous, since, count = phase, now, int(phase is not None)
            else:
                count += 1
            if phase is not None and count >= 2 and now - since >= 1:
                return phase, page
            time.sleep(min(.3, max(0, end - time.monotonic())))
        raise PreparationError("youtube_autoplay_initial_value_not_proven: unstable_row")

    def open_autoplay_page(self):
        self.click(ui.selector(description="You"), before="home", after="you")
        self.click(ui.selector(description="Settings"), before="you", after="settings")
        self.click(templates_config.TITLE_SELECTOR("Playback"), before="settings")
        return self.wait_stable_autoplay()

    def run_template(self, state):
        page = self.home()
        if self.source_task == 2060:
            self.search()
            self.filter_dialog()
            page = self.set_filter_type(self.parameters["initial_type"])
            from resumebench.evaluation.apps import youtube_filter_evidence as filt
            binding = {"task_id": self.task_id} if self.task_id != 2060 else {}
            proof = filt.read_youtube_filter_snapshot(self.device, self.directory / "initial-type-evidence", deadline=self.deadline, **binding)
            verdict = filt.check_youtube_filter({"source": filt.SOURCE, "package": yt.PACKAGE,
                "query": self.parameters["query"], "expected_type": self.parameters["initial_type"], **binding}, {filt.SOURCE: proof})
            self.report["initial_type_evidence"] = str(self.directory / "initial-type-evidence/receipt.json")
            self.report["initial_type_verdict"] = verdict
            if verdict["status"] != "true":
                raise PreparationError("youtube_initial_type_not_all")
            page = self.capture("initial_results_all")
            if state == "baseline":
                page = self.home()
        else:
            phase, page = self.open_autoplay_page()
            wanted = "autoplay_on" if self.parameters["initial_enabled"] else "autoplay_off"
            opposite = "autoplay_off" if self.parameters["initial_enabled"] else "autoplay_on"
            # A matching first read can reflect a transient default. Explicitly
            # write the required fixture value, with at most two public toggles.
            writes = (opposite, wanted) if phase == wanted else (wanted,)
            for expected in writes:
                self.click(templates_config.TITLE_SELECTOR("Autoplay next video"), before=phase)
                phase, page = self.wait_stable_autoplay()
                if phase != expected:
                    raise PreparationError("youtube_autoplay_initial_value_not_proven: write")
            written_evidence = str(Path(page["directory"]) / "state.json")
            self.home()
            phase, page = self.open_autoplay_page()
            if phase != wanted:
                raise PreparationError("youtube_autoplay_initial_value_not_proven: cold_restart")
            verdict = self.checker.check(wanted, page)
            self.report["autoplay_persistence"] = {
                "wanted": wanted, "write_toggle_count": len(writes),
                "written_evidence": written_evidence,
                "cold_restart_evidence": str(Path(page["directory"]) / "state.json"),
                "verified": verdict["status"] == "true",
            }
            self.report["autoplay_initial_evidence"] = str(Path(page["directory"]) / "state.json")
            self.report["autoplay_initial_check"] = f"youtube_{self.task_id}_{wanted}"
            self.report["autoplay_initial_enabled"] = self.parameters["initial_enabled"]
            self.report["autoplay_initial_verdict"] = verdict
            if verdict["status"] != "true":
                raise PreparationError("youtube_autoplay_initial_value_not_proven")
            if self.task_id == 2061:
                self.report["autoplay_enabled_evidence"] = self.report["autoplay_initial_evidence"]
                self.report["autoplay_enabled_check"] = self.report["autoplay_initial_check"]
                self.report["autoplay_enabled_verdict"] = verdict
            if state == "baseline":
                page = self.home()
        return self.finish(page, state)

    def set_speed(self, speed, *, leave_menu=False):
        if type(speed) is not float or speed not in {self.parameters["initial_speed"], self.parameters["target_speed"]}:
            raise PreparationError("unsupported_youtube_seed_speed")
        self.click(ui.selector("player_overflow_button"), before="paused", after="settings")
        self.click(ui.selector(xpath="//*[@package='" + yt.PACKAGE + "' and @clickable='true' and "
                               "starts-with(@content-desc, 'Playback speed ')]"), before="settings")
        self.wait(sorted({"speed_normal", "speed_150", ui.speed_rule_name(self.parameters["target_speed"])}))
        choice, expected = ui.speed_choice(speed), ui.speed_rule_name(speed)
        page = self.click(ui.selector(description=choice), after=expected)
        if not leave_menu:
            page = self.control({"op": "back"}, before=expected, after="paused")
        return page


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", type=int, required=True)
    parser.add_argument("--state", choices=("baseline", "entry"), default="baseline")
    parser.add_argument("--device", default="emulator-5556")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4725")
    parser.add_argument("--tasks-config", type=Path)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "artifacts/youtube-preparation")
    args = parser.parse_args(argv)
    directory = args.output_dir.resolve()
    if directory.exists() and any(directory.iterdir()):
        raise PreparationError("youtube_output_directory_must_be_empty")
    directory.mkdir(parents=True, exist_ok=True)
    report = {"scope": "external_youtube_preparation", "model_calls": 0, "passed": False,
              "task_id": args.task_id, "device": args.device, "requested_state": args.state,
              "started_at": datetime.now(timezone.utc).isoformat()}
    device = None
    try:
        from scripts.youtube.seed_config import fragment
        instance_config.task_contract(args.task_id)
        if args.task_id not in yt.TASK_IDS | templates_config.TASK_IDS:
            import yaml
            from resumebench.paths import CONFIG_DIR
            from resumebench.core.instances import get_instance
            base = {name: (json.loads((CONFIG_DIR / "tasks.json").read_text()) if name == "tasks"
                else yaml.safe_load((CONFIG_DIR / (name + ".yaml")).read_text()))
                for name in ("tasks", "scenarios", "flows", "locators", "checks", "recipes")}
            configuration = instance_config.build(base, [get_instance(args.task_id)])
        else:
            configuration = templates_config.fragment() if args.task_id in templates_config.TASK_IDS else fragment()
        task = next(row for row in configuration["tasks"] if row["id"] == args.task_id)
        checker = Checker({"version": 10, "checks": configuration["checks"]})
        if args.tasks_config:
            from resumebench.core.config import load_suite
            suite = load_suite(args.tasks_config, mode="no_takeover")
            registered = next((row for row in suite["tasks"] if row["id"] == args.task_id), None)
            if registered is None or any(registered[key] != task[key] for key in ("id", "app", "environment")):
                raise PreparationError("registered_youtube_environment_differs_from_calibration")
            task, checker = registered, suite["checks"]
        from resumebench.devices.appium import AppiumDevice
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url)
        worker = YoutubePreparer(device, args.task_id, directory, report, checker=checker)
        report["goal"] = task["description"]
        report["environment"] = device.preflight(task, deadline=worker.deadline)
        worker.run(args.state)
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
                report["session_cleanup"] = {"status": "error", "type": type(exc).__name__}
        report["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_json(directory / "result.json", report)
    print(json.dumps({"directory": str(directory), "passed": report["passed"], "task_id": args.task_id,
                      "preparation_receipt": report.get("preparation_receipt"), "error": report.get("error")}, ensure_ascii=False))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
