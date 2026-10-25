"""Audited preparation/reset adapters for file, productivity and media Apps.

Cleanup means restoring a verified baseline, retaining original ownership for
the next repetition. Existing data is never adopted by searching for a manifest.
"""
from __future__ import annotations

import json
from pathlib import Path

from resumebench.core.instances import instances_for_source, source_task_id, get_instance, INSTANCE_PATH
from resumebench.batch.diagnostics import failure_message

ROOT = Path(__file__).resolve().parents[2]
INSTANCE_IDS = frozenset(row["task_id"] for source in (2012, 2013, 2015, 2143, 2016, 2017, 2018, 2022, 2023)
                        for row in instances_for_source(source))
CHROME = frozenset((2082, 2083, 2090, 2091)) | frozenset(
    row["task_id"] for source in (2082, 2083, 2090, 2091) for row in instances_for_source(source))
ANTENNAPOD = frozenset((2084, 2085, 2092, 2093)) | frozenset(
    row["task_id"] for source in (2084, 2085, 2092, 2093) for row in instances_for_source(source))
READERA = frozenset((2098, 2099, 2106, 2107)) | frozenset(
    row["task_id"] for source in (2098, 2099, 2106, 2107) for row in instances_for_source(source))
TRANSLATE = frozenset((2100, 2101, 2108, 2109)) | frozenset(
    row["task_id"] for source in (2100, 2101, 2108, 2109) for row in instances_for_source(source))
LOOP = frozenset((2102, 2103, 2110, 2111)) | frozenset(
    row["task_id"] for source in (2102, 2103, 2110, 2111) for row in instances_for_source(source))
BREEZY = frozenset((2104, 2105, 2112, 2113)) | frozenset(
    row["task_id"] for source in (2104, 2105, 2113) for row in instances_for_source(source))
NEW_FILE_SEEDS = {2142: "markor", 2143: "filemanager", 2144: "filemanager", 2145: "gallery"}
TASK_IDS = frozenset(NEW_FILE_SEEDS) | READERA | TRANSLATE | LOOP | BREEZY | frozenset(range(2012, 2034)) | INSTANCE_IDS | CHROME | ANTENNAPOD | frozenset(row["task_id"] for source in (2025, 2026, 2028, 2031, 2032) for row in instances_for_source(source))
SCOPE = "batch_apps_fixture_not_agent_evaluation"
ROLLBACK = {2013: "markor_2013_undo_tickets", 2014: "filemanager_2014_return_flight_to_inbox"}
TASKS = frozenset((2016, 2017, 2020, 2021)) | frozenset(row["task_id"] for source in (2016, 2017) for row in instances_for_source(source))
GALLERY = frozenset((2018, 2019, 2022, 2023, 2145)) | frozenset(row["task_id"] for source in (2018, 2022, 2023) for row in instances_for_source(source))
VLC = frozenset((2024, 2025, 2028, 2029, 2030)) | frozenset(row["task_id"] for source in (2025, 2028) for row in instances_for_source(source))
WIKIPEDIA = frozenset((2026, 2027, 2031, 2032, 2033)) | frozenset(row["task_id"] for source in (2026, 2031, 2032) for row in instances_for_source(source))
# Disabling a subtitle does not remove VLC's remembered file attachment.
# This task has a fresh snapshot preparation path, but no safe local cleanup.
SNAPSHOT_ONLY_TASK_IDS = frozenset((2030,)) | READERA | TRANSLATE | LOOP | BREEZY


class LifecycleError(ValueError):
    pass


def _validate(task_id, phase, state, scenario_id=None):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise LifecycleError("Unsupported App task")
    if phase not in {"prepare", "cleanup"} or state not in {"baseline", "entry", "checkpoint", "clean"}:
        raise LifecycleError("Unsupported lifecycle phase/state")
    if task_id in SNAPSHOT_ONLY_TASK_IDS and phase == "cleanup":
        raise LifecycleError(f"Task {task_id} requires --environment-baseline; local cleanup is not supported")
    if phase == "prepare" and state == "clean":
        raise LifecycleError("Preparation cannot request cleanup")
    if phase == "prepare" and state != "baseline" and not scenario_id:
        raise LifecycleError("Entry preparation requires a bound scenario")


def build_stage(task_id, phase, *, state="baseline", scenario_id=None, manifest=None,
                initialize=False, device_args=(), output, python):
    """Build argv only; manifest existence is checked immediately before use."""
    _validate(task_id, phase, state, scenario_id)
    if type(initialize) is not bool or (phase == "cleanup" and initialize):
        raise LifecycleError("Cleanup cannot initialize ownership")
    if manifest is None and not initialize:
        raise LifecycleError("An original fixture manifest or explicit initialization is required")
    if manifest is not None and initialize:
        raise LifecycleError("Choose reuse or first initialization, not both")
    if isinstance(device_args, dict):
        device_args = [value for key in ("device", "adb", "appium_url", "tasks_config")
                       if key in device_args for value in ("--" + key.replace("_", "-"), str(device_args[key]))]
    argv = [str(python), str(ROOT / "scripts/run_resumebench_apps_fixture.py"),
            "--task-id", str(task_id), "--phase", phase, "--state", state,
            "--output-dir", str(output), *map(str, device_args)]
    if scenario_id:
        argv += ["--scenario", scenario_id]
    if manifest is not None:
        argv += ["--manifest", str(manifest)]
    elif initialize:
        argv += ["--initialize"]
    return {"argv": argv, "output": str(output), "timeout_seconds": 1000, "result_layout": "direct"}


def helper_path(task_id, scenario_id=None, state="baseline"):
    if type(task_id) is not int or task_id not in TASK_IDS:
        raise LifecycleError("Unsupported App task")
    if task_id in NEW_FILE_SEEDS:
        return ROOT / f"scripts/{NEW_FILE_SEEDS[task_id]}/prepare.py"
    if task_id in INSTANCE_IDS:
        app = {2012: "markor", 2013: "markor", 2015: "filemanager", 2143: "filemanager", 2016: "tasks", 2017: "tasks", 2018: "gallery", 2022: "gallery", 2023: "gallery"}[source_task_id(task_id)]
        return ROOT / (f"scripts/{app}/prepare_tasks.py" if app == "tasks" else f"scripts/{app}/prepare.py")
    if task_id in (2012, 2013):
        suffix = "_rollback" if state != "baseline" and scenario_id == ROLLBACK.get(task_id) else ""
        return ROOT / f"scripts/markor/prepare_markor_{task_id}{suffix}.py"
    if task_id in (2014, 2015):
        suffix = "_rollback" if state != "baseline" and scenario_id == ROLLBACK.get(task_id) else ""
        return ROOT / f"scripts/filemanager/prepare_filemanager_{task_id}{suffix}.py"
    if task_id in TASKS:
        return ROOT / "scripts/tasks/prepare_tasks.py"
    if task_id in GALLERY:
        return ROOT / f"scripts/gallery/prepare_gallery_{task_id}.py"
    if task_id in VLC:
        return ROOT / "scripts/vlc/prepare.py"
    if task_id in WIKIPEDIA:
        return ROOT / "scripts/wikipedia/prepare.py"
    if task_id in READERA:
        return ROOT / "scripts/readera/prepare.py"
    if task_id in TRANSLATE:
        return ROOT / "scripts/translate/prepare.py"
    if task_id in LOOP:
        return ROOT / "scripts/loop/prepare.py"
    if task_id in BREEZY:
        return ROOT / "scripts/breezy/prepare.py"
    if task_id in CHROME:
        return ROOT / "scripts/chrome/prepare.py"
    if task_id in ANTENNAPOD:
        return ROOT / "scripts/antennapod/prepare.py"
    raise LifecycleError("Task has no declared App preparation route")


def _completed_checkpoint(task_id):
    record = get_instance(task_id)
    return source_task_id(task_id) == 2017 and not (
        record and record["parameters"].get("takeover_variant") == "additional_note")


def helper_command(task_id, *, state, scenario_id, manifest, initialize, device, adb,
                   appium_url, tasks_config, output, python):
    """Route entry states without using special checkpoints as normal starts."""
    _validate(task_id, "prepare", state, scenario_id)
    rollback = state != "baseline" and scenario_id == ROLLBACK.get(task_id)
    if rollback and manifest is None:
        raise LifecycleError("Rollback entry must first seed an owned baseline")
    if manifest is None and not initialize:
        raise LifecycleError("Original fixture manifest required")
    argv = [str(python), str(helper_path(task_id, scenario_id, state)), "--device", device,
            "--adb", str(adb), "--appium-url", appium_url, "--output-dir", str(output)]
    if task_id in frozenset(NEW_FILE_SEEDS) | TASKS | VLC | WIKIPEDIA | INSTANCE_IDS | CHROME | ANTENNAPOD | READERA | TRANSLATE | LOOP | BREEZY:
        argv += ["--task-id", str(task_id)]
    if task_id not in TASKS and task_id not in WIKIPEDIA:
        argv += ["--tasks-config", str(tasks_config)]
    helper_state = "rollback_entry" if rollback else "checkpoint" if _completed_checkpoint(task_id) and state != "baseline" else state
    if not rollback:
        argv += ["--state", helper_state]
    if task_id in READERA | TRANSLATE | LOOP | BREEZY:
        target = Path(manifest) if manifest is not None else Path(output).parent / "ownership.json"
        argv += ["--manifest", str(target)]
        if initialize:
            seed = ("--seed-owned-documents" if task_id in READERA else
                    "--seed-owned-phrases" if task_id in TRANSLATE else
                    "--seed-owned-habits" if task_id in LOOP else "--seed-owned-settings")
            argv += [seed]
    elif task_id in CHROME | ANTENNAPOD:
        target = Path(manifest) if manifest is not None else Path(output).parent / "ownership.json"
        argv += ["--manifest", str(target)]
        if initialize:
            argv += ["--seed-owned-bookmarks" if task_id in CHROME else "--seed-owned-feed"]
    elif task_id in TASKS or task_id in WIKIPEDIA:
        target = Path(manifest) if manifest is not None else Path(output).parent / "ownership.json"
        argv += ["--manifest", str(target)]
        if initialize:
            argv += ["--seed-owned-list"]
    elif manifest is not None:
        argv += ["--fixture-manifest", str(manifest), "--reset-owned-files"]
    return argv, helper_state


def extract_manifest(report):
    value = report.get("fixture_manifest")
    if value is None and isinstance(report.get("fixture"), dict):
        value = report["fixture"].get("manifest_path", report["fixture"].get("manifest"))
    if not isinstance(value, str) or not value:
        return None
    return str(Path(value).resolve())


def child_report(output):
    """Read exactly one receipt from the declared child's direct/one-level root."""
    output = Path(output).resolve()
    candidates = ([output / "result.json"] if (output / "result.json").exists()
                  else list(output.glob("*/result.json")))
    if len(candidates) != 1:
        raise LifecycleError("Preparation did not produce exactly one child receipt")
    path = candidates[0]
    if path.is_symlink() or not path.resolve().is_relative_to(output):
        raise LifecycleError("Child receipt escapes stage output")
    return path, json.loads(path.read_text(encoding="utf-8"))


def validate_child(report, code, task_id, state):
    scope = ("external_tasks_preparation" if task_id in TASKS else "external_wikipedia_preparation"
             if task_id in WIKIPEDIA else "checkpoint_preparation_not_agent_evaluation"
             if state == "rollback_entry" else "fixture_preparation_not_agent_evaluation")
    if (code != 0 or report.get("passed") is not True or report.get("error")
            or report.get("scope") != scope or report.get("task_id") != task_id
            or type(report.get("model_calls")) is not int or report["model_calls"] != 0
            or report.get("requested_state") != state
            or report.get("session_cleanup", {}).get("status") != "ok"
            or extract_manifest(report) is None):
        raise LifecycleError(failure_message("App preparation failed or produced an inconsistent receipt", report))
    if task_id in TASKS:
        fixture = report.get("fixture", {})
        if (fixture.get("baseline_valid") is not True
                or fixture.get("unrelated_business_data_preserved") is not True
                or report.get("persisted_check", {}).get("status") != "true"):
            raise LifecycleError("Tasks preparation lacks verified stored data preservation")
    if task_id in WIKIPEDIA and (
            report.get("navigation_preserved_business_inventory") is not True
            or report.get("persisted_check", {}).get("status") != "true"):
        raise LifecycleError("Wikipedia preparation changed its stored business inventory")


def audit_verdict(task, suite, state, *, entry=False):
    """Apply the runner's replay/provider rules plus a mandatory entry guard."""
    scenario = suite.get("scenario") if entry else None
    if entry and not scenario:
        raise LifecycleError("Entry audit has no selected scenario")
    name = (scenario.get("replay_initial_check") if scenario else None) or task["preparation"]["initial_check"]
    checker = suite["checks"]
    initial = checker.check(name, state)
    entry_result = checker.check(scenario["entry_check"], state) if scenario else None
    ready = initial.get("status") == "true"
    if (not ready and scenario and not scenario.get("replay_initial_check")
            and initial.get("status") != "error"):
        requires_private = bool(checker.required_evidence([name]))
        ready = entry_result.get("status") == "true" and (
            not requires_private or initial.get("provider_status") == "true")
    passed = ready and (entry_result is None or entry_result.get("status") == "true")
    return {"passed": passed, "check": name, "initial_check": initial, "entry_check": entry_result}


def _read_inside(value, root):
    if not isinstance(value, str):
        raise LifecycleError("Missing stage evidence path")
    path = Path(value)
    if path.is_symlink() or not path.resolve().is_relative_to(root) or not path.is_file():
        raise LifecycleError("Stage evidence escapes its output directory")
    return json.loads(path.read_text(encoding="utf-8"))


def verify_stage(path, report, code, *, task, suite, state, phase):
    """Recompute formal checks from retained evidence instead of trusting passed."""
    path = Path(path).resolve()
    root = path.parent
    effective = "baseline" if phase == "cleanup" else state
    scenario = suite.get("scenario")
    expected_scenario = scenario.get("id") if scenario else None
    if (code != 0 or report.get("scope") != SCOPE or report.get("passed") is not True
            or report.get("task_id") != task["id"] or report.get("phase") != phase
            or report.get("requested_state") != state or report.get("effective_state") != effective
            or report.get("model_calls") != 0 or report.get("error")
            or report.get("scenario_id") != expected_scenario
            or report.get("session_cleanup", {}).get("status") != "ok"
            or not extract_manifest(report)):
        raise LifecycleError(failure_message("App lifecycle receipt does not match the planned stage",
                                             report, child_root=root))
    configuration = _read_inside(report.get("configuration"), root)
    if configuration != {"task": task, "checks": suite["checks"].config, "scenario": scenario}:
        raise LifecycleError("Lifecycle configuration differs from planned configuration")
    children = report.get("children")
    if not isinstance(children, list) or not children:
        raise LifecycleError("Missing original child receipts")
    for child in children:
        validate_child(_read_inside(child.get("result"), root), child.get("returncode"), task["id"], child.get("state"))
    expected_state = ("rollback_entry" if effective != "baseline" and expected_scenario == ROLLBACK.get(task["id"])
                      else "checkpoint" if _completed_checkpoint(task["id"]) and effective != "baseline" else effective)
    if children[-1]["state"] != expected_state:
        raise LifecycleError("Final child receipt is from a different preparation state")
    if extract_manifest(_read_inside(children[-1]["result"], root)) != extract_manifest(report):
        raise LifecycleError("Ownership manifest differs from the verified preparer")
    verdict = audit_verdict(task, suite, _read_inside(report.get("audit_state"), root), entry=effective != "baseline")
    if not verdict["passed"]:
        raise LifecycleError(failure_message("Final stored/UI evidence fails the formal lifecycle contract",
                                             {"audit": verdict}))
    if phase == "cleanup" and report.get("baseline_restored") is not True:
        raise LifecycleError("Cleanup did not restore the baseline")
    return {"status": "true", "check": verdict["check"], "fixture_manifest": extract_manifest(report),
            "baseline_restored": effective == "baseline", "capture": report["audit_state"]}


def source_paths():
    paths = [Path(__file__), ROOT / "scripts/run_resumebench_apps_fixture.py", ROOT / "scripts/file_fixture.py", INSTANCE_PATH]
    for app in ("markor", "filemanager", "tasks", "gallery", "vlc", "wikipedia", "chrome", "antennapod", "readera", "translate", "loop", "breezy"):
        paths.extend(sorted((ROOT / "scripts" / app).glob("*.py")))
    # Fixed video/subtitle bytes are part of the task, not disposable output.
    paths.extend(sorted(path for path in (ROOT / "scripts/vlc/assets").rglob("*") if path.is_file()))
    paths.append(ROOT / "scripts/controlled_content.py")
    paths.extend(sorted(path for path in (ROOT / "scripts/browser_podcast_assets").rglob("*") if path.is_file()))
    for app in ("readera", "translate", "loop", "breezy"):
        paths.extend(sorted(path for path in (ROOT / "scripts" / app / "resources").rglob("*") if path.is_file()))
    paths.append(ROOT / "scripts/translate/offline_assets.json")
    # Clipboard evaluator has maintained Java source and an optional built DEX.
    # Enumerating provenance is read-only; fixture setup owns compilation.
    from resumebench.evaluation.clipboard import source_paths as clipboard_source_paths
    paths.extend(clipboard_source_paths())
    return paths
