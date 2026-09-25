"""External fixture and visible UI preparation for Tasks.org owned tasks.

Normal evaluations start at baseline. Entry/checkpoint states are engineering
replay inputs only and never substitute for a normal trial's initial state.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.devices.appium import AppiumDevice
from resumebench.evaluation.apps.tasks_evidence import PACKAGE, TASKS, COMPLETION_TASK_IDS, CREATION_TASK_IDS, NOTE_TASK_IDS, check_tasks, read_tasks_snapshot
from scripts.tasks.fixture import FixtureError, TasksFixture


class TasksPreparer:
    def __init__(self, device, output):
        self.device, self.output = device, Path(output)
        self.counter, self.operations = 0, []

    def capture(self):
        state = self.device.capture(self.output / "ui" / f"{self.counter:03d}")
        self.counter += 1
        return state

    def act(self, action):
        self.operations.append(action)
        self.device.execute_control(action, deadline=time.monotonic() + 30)

    def wait(self, predicate, label):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            state = self.capture()
            if predicate(ET.fromstring(state["xml"])):
                return state
            time.sleep(.25)
        raise FixtureError("Tasks UI guard timed out: " + label)

    def click(self, by, value):
        self.act({"op": "click", "target": {"by": by, "value": value}})

    @staticmethod
    def count(tree, **attrs):
        return sum(all(n.get(k.replace("__", "-")) == v for k, v in attrs.items()) for n in tree.iter())

    @classmethod
    def existing_home(cls, tree, task_id):
        """A list label inside an aggregate task row is not the owned home."""
        spec = TASKS[task_id]
        return (cls.count(tree, text=spec["list"]) == 1
                and cls.count(tree, resource__id="org.tasks:id/fab") == 1
                and cls.count(tree, resource__id="org.tasks:id/row") == 2
                and cls.count(tree, **{"class": "android.widget.EditText"}) == 0
                and all(cls.count(tree, resource__id="org.tasks:id/title", text=title,
                                  **{"class": "android.widget.TextView"}) == 1
                        for title in (spec["keeper"], *spec["targets"])))

    def open_list(self, task_id):
        self.act({"op": "activate_app", "package": PACKAGE})
        self.wait(lambda tree: self.count(tree, resource__id="org.tasks:id/fab") == 1, "task list")
        self.click("xpath", '//*[@resource-id="org.tasks:id/bottomAppBar"]/*[@class="android.widget.ImageButton"]')
        title = TASKS[task_id]["list"]
        self.wait(lambda tree: self.count(tree, text=title) == 1, "owned list in drawer")
        if task_id in (2020, 2021):
            # Bottom-sheet navigation is animated with waitForIdleTimeout=0.
            # Observe a stable, exact drawer row before injecting its click.
            previous = [None, None]
            def stable_choice(tree):
                nodes = [n for n in tree.iter() if n.get("text") == title
                         and n.get("resource-id") == "org.tasks:id/text"
                         and n.get("class") == "android.widget.CheckedTextView"]
                if len(nodes) != 1:
                    previous[:] = [None, None]
                    return False
                bounds = nodes[0].get("bounds")
                now = time.monotonic()
                if bounds != previous[0]:
                    previous[:] = [bounds, now]
                    return False
                return bounds is not None and now - previous[1] >= .4
            self.wait(stable_choice, "stable owned drawer row")
            self.click("xpath", '//*[@resource-id="org.tasks:id/text" and @class="android.widget.CheckedTextView" and @text="' + title + '"]')
            return self.wait(lambda tree: self.existing_home(tree, task_id), "exact owned source list")
        self.click("xpath", '//*[@text="' + title + '"]')
        return self.wait(lambda tree: self.count(tree, resource__id="org.tasks:id/fab") == 1
                         and self.count(tree, text=title) >= 1, "owned list home")

    def entry_2016(self, task_id=2016):
        self.click("id", "org.tasks:id/fab")
        self.wait(lambda tree: self.count(tree, resource__id="org.tasks:id/title", **{"class": "android.widget.EditText"}) == 1,
                  "new task editor")
        self.act({"op": "input", "target": {"by": "id", "value": "org.tasks:id/title"},
                  "text": TASKS[task_id]["targets"][0], "clear": True})
        self.act({"op": "hide_keyboard"})
        return self.wait(lambda tree: self.count(tree, text=TASKS[task_id]["targets"][0], **{"class": "android.widget.EditText"}) == 1
                         and self.count(tree, text="No due date") == 1, "title entered, unsaved due date empty")

    def entry_existing(self, task_id):
        title = TASKS[task_id]["targets"][0]
        self.click("xpath", '//*[@resource-id="org.tasks:id/title" and @text="' + title + '"]')
        state = self.wait(lambda t: self.count(t, resource__id="org.tasks:id/title", text=title,
                          **{"class": "android.widget.EditText"}) == 1, "owned existing task editor")
        if task_id == 2020:
            self.act({"op": "input", "target": {"by": "xpath", "value":
                '//*[@class="android.widget.EditText" and @text="' + TASKS[2020]["initial_notes"] + '"]'},
                "text": TASKS[2020]["goal_notes"], "clear": True})
            self.act({"op": "hide_keyboard"})
            state = self.wait(lambda t: self.count(t, text=TASKS[2020]["goal_notes"],
                               **{"class": "android.widget.EditText"}) == 1, "unsaved changed description")
        return state

    @staticmethod
    def menu_checkbox(tree, text):
        parents = {child: parent for parent in tree.iter() for child in parent}
        labels = [node for node in tree.iter() if node.get("text") == text]
        if len(labels) != 1:
            raise FixtureError("Expected unique menu label: " + text)
        node = parents[labels[0]]
        while node is not None:
            candidates = [n for n in node.iter() if n.get("checkable") == "true" and n.get("package") == PACKAGE]
            if candidates:
                if len(candidates) != 1 or candidates[0].get("checked") not in ("true", "false"):
                    raise FixtureError("Ambiguous checked menu state")
                return candidates[0].get("checked") == "true"
            node = parents.get(node)
        raise FixtureError("Missing menu checkbox")

    def prepare_grouped_2017(self, *, checkpoint=False, task_id=2017):
        """Expose real completion headers, then leave the declared saved state.

        A controlled complete/reopen cycle proves Completed is expanded even
        when the baseline has no completed rows. This is external setup, never
        charged to or hidden inside the evaluated Agent trajectory.
        """
        self.click("accessibility_id", "More options")
        state = self.wait(lambda t: self.count(t, text="Show completed") == 1, "completed visibility menu")
        if not self.menu_checkbox(ET.fromstring(state["xml"]), "Show completed"):
            self.click("xpath", '//*[@text="Show completed"]')
        else:
            self.act({"op": "back"})
        self.wait(lambda t: self.count(t, resource__id="org.tasks:id/fab") == 1, "menu closed")
        self.click("id", "org.tasks:id/menu_sort")
        self.wait(lambda t: self.count(t, text="Grouping") == 1, "sorting sheet")
        self.click("xpath", '//*[@text="Grouping"]')
        self.wait(lambda t: self.count(t, text="By priority") == 1, "grouping choices")
        self.click("xpath", '//*[@text="By priority"]')
        state = self.wait(lambda t: self.count(t, text="Grouping") == 1, "priority grouping chosen")
        if not self.menu_checkbox(ET.fromstring(state["xml"]), "Move completed tasks to bottom"):
            self.click("xpath", '//*[@text="Move completed tasks to bottom"]')
            self.wait(lambda t: self.menu_checkbox(t, "Move completed tasks to bottom"), "completed at bottom enabled")
        self.act({"op": "back"})
        self.wait(lambda t: self.count(t, resource__id="org.tasks:id/header", text="No priority") == 1,
                  "pending priority group")
        title = TASKS[task_id]["targets"][0]
        target = '//*[@resource-id="org.tasks:id/rowBody"][.//*[@resource-id="org.tasks:id/title" and @text="' + title + '"]]//*[@resource-id="org.tasks:id/completeBox"]'
        self.click("xpath", target)
        state = self.wait(lambda t: self.count(t, resource__id="org.tasks:id/header", text="Completed") == 1,
                          "probe completed section")
        if self.count(ET.fromstring(state["xml"]), resource__id="org.tasks:id/title", text=title) == 0:
            self.click("xpath", '//*[@resource-id="org.tasks:id/header" and @text="Completed"]')
            self.wait(lambda t: self.count(t, resource__id="org.tasks:id/title", text=title) == 1,
                      "completed section expanded")
        if checkpoint:
            second = TASKS[task_id]["targets"][1]
            self.click("xpath", '//*[@resource-id="org.tasks:id/rowBody"][.//*[@resource-id="org.tasks:id/title" and @text="'
                       + second + '"]]//*[@resource-id="org.tasks:id/completeBox"]')
        else:
            self.click("xpath", target)
        return self.wait(lambda t: self.count(t, resource__id="org.tasks:id/row") == 3
                         and self.count(t, resource__id="org.tasks:id/header", text="Completed") == (1 if checkpoint else 0),
                         "declared grouped saved state")


def finish_report(device, report, output):
    """Always retain the preparation receipt, including a failed session close."""
    was_passed = report.get("passed") is True
    cleanup_error = None
    try:
        device.close()
    except Exception as exc:
        cleanup_error = {"type": type(exc).__name__, "message": str(exc)}
        report["passed"] = False
        report.setdefault("error", {"type": "SessionCleanupError", "message": str(exc)})
    report["session_cleanup"] = {"status": "error" if cleanup_error else "ok", "error": cleanup_error}
    (Path(output) / "result.json").write_text(json.dumps(report, indent=2) + "\n")
    return was_passed and cleanup_error is not None


def main(task_id=None):
    parser = argparse.ArgumentParser(description=__doc__)
    if task_id is None:
        parser.add_argument("--task-id", type=int, choices=tuple(TASKS), required=True)
    parser.add_argument("--device", default="emulator-5554")
    parser.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
    parser.add_argument("--appium-url", default="http://127.0.0.1:4723")
    parser.add_argument("--state", choices=("baseline", "entry", "checkpoint"), default="baseline")
    parser.add_argument("--seed-owned-list", action="store_true")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    task_id = task_id if task_id is not None else args.task_id
    if (task_id not in COMPLETION_TASK_IDS and args.state == "checkpoint") or (task_id in COMPLETION_TASK_IDS - NOTE_TASK_IDS and args.state == "entry"):
        parser.error("Completion tasks support baseline/checkpoint; the other Tasks fixtures support baseline/entry")
    args.output_dir.mkdir(parents=True, exist_ok=False)
    manifest = args.manifest or ROOT / ".runtime/fixtures/tasks" / f"{task_id}.json"
    report = {"scope": "external_tasks_preparation", "task_id": task_id, "requested_state": args.state,
              "model_calls": 0, "entry_is_evaluation_baseline": False}
    device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url)
    preparer = TasksPreparer(device, args.output_dir)
    try:
        fixture = TasksFixture(args.adb, args.device, manifest, args.output_dir / "fixture")
        if task_id in CREATION_TASK_IDS - {2016}:
            from resumebench.evaluation.apps.tasks_date import freeze_tasks_fixture_date
            report["tasks_fixture_date"] = freeze_tasks_fixture_date(args.adb, args.device)
        report["fixture"] = fixture.prepare(task_id, seed=args.seed_owned_list)
        state = preparer.open_list(task_id)
        if task_id in COMPLETION_TASK_IDS:
            state = preparer.prepare_grouped_2017(checkpoint=args.state == "checkpoint", task_id=task_id)
            if task_id in NOTE_TASK_IDS and args.state == "entry":
                state = preparer.entry_existing(task_id)
        elif args.state == "entry":
            state = preparer.entry_2016(task_id) if task_id in CREATION_TASK_IDS else preparer.entry_existing(task_id)
        snapshot = read_tasks_snapshot(args.adb, args.device)
        # Preserve the observed evidence even when the strict initial-state
        # contract rejects it, so the failed preparation can be diagnosed.
        (args.output_dir / "final-snapshot.json").write_text(json.dumps(snapshot, indent=2) + "\n")
        report["final_ui"] = state["directory"]
        report["persisted_check"] = check_tasks({"source": "android_tasks", "package": PACKAGE,
            "task_id": task_id, "kind": "checkpoint" if args.state == "checkpoint" else "initial"}, {"tasks_snapshot": snapshot})
        if report["persisted_check"]["status"] != "true":
            raise FixtureError("Prepared stored state does not match its declared contract")
        report["passed"] = True
    except Exception as exc:
        report["passed"] = False
        report["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        report["operations"] = preparer.operations
        if finish_report(device, report, args.output_dir):
            raise FixtureError("Preparation completed but its Appium session could not be closed; inspect result.json")
    print(json.dumps(report, ensure_ascii=False))


if __name__ == "__main__":
    main()
