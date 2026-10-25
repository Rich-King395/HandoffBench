"""Offline planning for the version 2, task-specific lifecycle registry."""
from __future__ import annotations

from datetime import datetime, timezone
from copy import deepcopy
import hashlib
import importlib
import json
from pathlib import Path
import sys
import uuid

from resumebench.core.budgets import BUDGET_POLICY, resolve_budgets
from resumebench.core.config import _read, load_suite
from resumebench.paths import PROJECT_ROOT as ROOT, python_sources, SCHEMA_DIR, experiment_name
from resumebench.core.instances import INSTANCE_PATH, instance_metadata, get_instance
from resumebench.core.numbering import NUMBERING_PATH, RETIRED_PATH, NUMBERING_VERSION, numbering_metadata, resolve_task_ids, ensure_active_task_ids


ADAPTER_MODULES = {
    "legacy_v1": "resumebench.batch.lifecycle_legacy",
    "apps_v1": "resumebench.batch.lifecycle_apps",
    "online_v1": "resumebench.batch.online",
}


def adapter(name):
    if name not in ADAPTER_MODULES:
        raise ValueError(f"Unknown lifecycle adapter: {name}")
    return importlib.import_module(ADAPTER_MODULES[name])


def fixture_stage(stage, manifest):
    """Resolve the declared ownership binding only after verified prior stages."""
    binding = stage["lifecycle"]
    actual = adapter(binding["adapter"]).build_stage(
        binding["task_id"], binding["phase"], state=binding["state"],
        scenario_id=binding["scenario_id"], manifest=manifest,
        initialize=manifest is None, device_args=binding["device_args"],
        output=stage["output"], python=binding["python"])
    if Path(actual["output"]).resolve() != Path(stage["output"]).resolve():
        raise ValueError("Lifecycle adapter changed its isolated output directory")
    return {**actual, "timeout_seconds": stage["timeout_seconds"], "lifecycle": binding}


def _manifests(path, task_ids):
    if path is None:
        return {}
    path = Path(path).resolve()
    value = _read(path)
    if not isinstance(value, dict):
        raise ValueError("Fixture manifest map must be an object: task ID -> original manifest path")
    result = {}
    for key, target in value.items():
        if not isinstance(key, str) or not key.isdecimal() or str(int(key)) != key or int(key) not in task_ids:
            raise ValueError(f"Unknown or noncanonical task ID in fixture manifest map: {key!r}")
        if not isinstance(target, str) or not target.strip():
            raise ValueError("Fixture manifest paths must be nonempty strings")
        original = Path(target)
        if not original.is_absolute():
            original = path.parent / original
        original = original.resolve()
        if not original.is_file():
            raise ValueError(f"Original fixture manifest is unavailable for task {key}: {original}")
        result[key] = str(original)
    return result


def _environment(args, task_ids):
    path = getattr(args, "environment_baseline", None)
    if path is None:
        return None
    if args.fixture_manifests is not None:
        raise ValueError("Environment restore starts fresh generations; --fixture-manifests cannot be reused")
    from resumebench.environments.baseline import load_baseline
    path = Path(path).absolute()
    manifest = load_baseline(path, device=args.device, task_ids=task_ids)
    path = path.resolve()
    level = getattr(args, "environment_verification", "light")
    if level not in {"light", "full"}:
        raise ValueError("Environment verification must be light or full")
    return {"strategy": "emulator_snapshot_per_trial_v1", "reset_policy": "before_each_trial",
            "verification_level": level, "baseline_path": str(path),
            "baseline_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "baseline": manifest, "baseline_id": manifest["baseline_id"],
            "adb_path": args.adb, "appium_url": args.appium_url,
            "restore_timeout_seconds": 180}


def _instance_binding(task_id):
    """Freeze one coherent parameter binding for every trial of an instance."""
    metadata = deepcopy(instance_metadata(task_id))
    instance = get_instance(task_id)
    if instance is not None:
        parameters = deepcopy(instance["parameters"])
        digest = hashlib.sha256(json.dumps(parameters, ensure_ascii=False,
            sort_keys=True, separators=(",", ":")).encode()).hexdigest()
        if (metadata.get("template_id") != instance["template_id"]
                or metadata.get("source_task_id") != instance["source_task_id"]
                or metadata.get("parameters_sha256") != digest):
            raise ValueError("Instance metadata changed while the batch plan was being built")
        metadata["parameters"] = parameters
    elif metadata.get("parameters_sha256") is not None:
        raise ValueError("Instance metadata no longer has a matching parameter record")
    return metadata


def build_plan(args, registry):
    if set(registry) != {"version", "recipes"} or registry.get("version") != 2 or type(registry.get("version")) is not int:
        raise ValueError("Unsupported recipe registry")
    recipes = registry["recipes"]
    if not isinstance(recipes, list) or not recipes:
        raise ValueError("Recipes must be a nonempty list")
    if not args.device.strip() or args.device.startswith("-"):
        raise ValueError("An explicit device serial is required")
    if len(set(args.modes)) != len(args.modes):
        raise ValueError("Duplicate modes are not repetitions; use --repetitions")
    normal_budget = resolve_budgets("no_takeover", max_decisions=args.normal_max_decisions)
    takeover_budget = resolve_budgets("takeover", max_decisions=args.normal_max_decisions,
        prefix_max_decisions=args.prefix_max_decisions, resume_max_decisions=args.resume_max_decisions)
    suite = load_suite(args.tasks_config, mode="no_takeover")
    tasks = {t["id"]: t for t in suite["tasks"]}
    from resumebench.core.instances import SUITE_BINDINGS_FILE, load_instances, validate_suite_bindings
    declared_instances = load_instances()
    instance_task_ids = set(tasks) & declared_instances.keys()
    if instance_task_ids:
        validate_suite_bindings({"recipes": registry},
            _read(args.tasks_config.parent / SUITE_BINDINGS_FILE), declared_instances, instance_task_ids)
    if (not isinstance(recipes[0], dict) or not isinstance(recipes[0].get("scenarios"), list)
            or not recipes[0]["scenarios"] or not isinstance(recipes[0]["scenarios"][0], dict)):
        raise ValueError("Recipe scenarios must be a nonempty list of declarations")
    complete_suite = load_suite(args.tasks_config, mode="takeover",
        scenario_id=recipes[0]["scenarios"][0].get("id"), include_all_scenarios=True)
    contexts, scenario_owners = {}, {}
    sources = {args.recipes.resolve(), args.tasks_config.resolve(), ROOT / "scripts/run_resumebench_batch.py",
               ROOT / "main.py", ROOT / "requirements.txt", INSTANCE_PATH, NUMBERING_PATH, RETIRED_PATH, *python_sources(), *SCHEMA_DIR.rglob("*.json")}
    sources.update(Path(p) for p in suite["config_paths"])
    for recipe in recipes:
        fields = {"task_id", "adapter", "scenarios", "prepare_timeout_seconds", "run_timeout_seconds", "cleanup_timeout_seconds"}
        if not isinstance(recipe, dict) or set(recipe) != fields:
            raise ValueError("Recipe has missing or unknown fields")
        task_id = recipe["task_id"]
        if type(task_id) is not int or task_id not in tasks or task_id in contexts:
            raise ValueError("Recipe task IDs must be unique registered task IDs")
        module = adapter(recipe["adapter"])
        if task_id not in module.TASK_IDS:
            raise ValueError(f"Lifecycle adapter does not support task {task_id}")
        for key in ("prepare_timeout_seconds", "run_timeout_seconds", "cleanup_timeout_seconds"):
            if type(recipe[key]) is not int or not 1 <= recipe[key] <= 3600:
                raise ValueError("Recipe timeouts must be integers from 1 to 3600 seconds")
        if not isinstance(recipe["scenarios"], list) or not recipe["scenarios"]:
            raise ValueError("Recipe scenarios must be a nonempty list")
        scenario_suites = {}
        for scenario in recipe["scenarios"]:
            if (not isinstance(scenario, dict) or set(scenario) != {"id", "takeover_type"}
                    or not isinstance(scenario["id"], str) or not scenario["id"]
                    or not isinstance(scenario["takeover_type"], list) or not scenario["takeover_type"]
                    or any(not isinstance(t, str) or not t for t in scenario["takeover_type"])
                    or len(set(scenario["takeover_type"])) != len(scenario["takeover_type"])):
                raise ValueError("Invalid recipe scenario declaration")
            sid = scenario["id"]
            if sid in scenario_owners:
                raise ValueError("Recipe scenario IDs must be unique")
            if sid not in complete_suite["all_scenarios"]:
                raise ValueError(f"Unknown recipe scenario: {sid}")
            resolved = complete_suite["all_scenarios"][sid]
            selected = {"tasks": complete_suite["tasks"], "checks": complete_suite["checks"],
                        "scenario": deepcopy(resolved), "flow": deepcopy(complete_suite["all_flows"][resolved["flow_id"]]),
                        "config_paths": list(complete_suite["config_paths"])}
            if selected["scenario"]["task_id"] != task_id:
                raise ValueError("Recipe scenario belongs to another task")
            scenario_owners[sid] = task_id
            scenario_suites[sid] = selected
            sources.update(Path(p) for p in selected["config_paths"])
        sources.update((ROOT / p).resolve() for p in module.source_paths())
        contexts[task_id] = {"recipe": recipe, "task": tasks[task_id], "suite": suite, "suites": scenario_suites}
    id_space = getattr(args, "task_id_space", "legacy")
    selected_ids = list(contexts) if args.all_tasks else resolve_task_ids(args.tasks, id_space)
    ensure_active_task_ids(selected_ids)
    if id_space == "public" and any(not numbering_metadata(task_id) for task_id in selected_ids):
        raise ValueError("Selected task has no public instance number; use --task-id-space legacy for custom tasks")
    if not selected_ids or len(set(selected_ids)) != len(selected_ids):
        raise ValueError("Select unique tasks; use --repetitions for repeated trials")
    if not set(selected_ids) <= contexts.keys():
        raise ValueError("Selected task has no lifecycle recipe")
    environment = _environment(args, selected_ids)
    snapshot_only = [task_id for task_id in selected_ids
                     if task_id in getattr(adapter(contexts[task_id]["recipe"]["adapter"]),
                                           "SNAPSHOT_ONLY_TASK_IDS", ())]
    if snapshot_only and environment is None:
        raise ValueError(f"Tasks {snapshot_only} require --environment-baseline; their preparation adapters "
                         "do not support reliable local cleanup")
    if environment:
        sources.add(Path(environment["baseline_path"]))
    requested = args.scenarios
    if requested is not None:
        if args.modes == ["no_takeover"]:
            raise ValueError("--scenarios requires takeover or replay mode")
        if len(set(requested)) != len(requested) or not set(requested) <= scenario_owners.keys():
            raise ValueError("Select unique registered recipe scenarios")
        if any(scenario_owners[s] not in selected_ids for s in requested):
            raise ValueError("Requested scenario belongs to an unselected task")
    manifests = _manifests(args.fixture_manifests, set(tasks))
    if args.fixture_manifests:
        sources.add(args.fixture_manifests.resolve())
    if args.agent == "mai_gym":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "mai_gym_mobile_use_windows_wise_system.j2", "mai_gym_source.json"))
    if args.agent == "openmobile":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "openmobile_2_system.txt", "openmobile_2_source.json"))
    if args.agent == "ui_venus":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "ui_venus_2_system.txt", "ui_venus_2_source.json"))
    if args.agent == "ui_voyager":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "ui_voyager_qwen3vl_instruct.md", "UI_VOYAGER_LICENSE", "ui_voyager_source.json"))
    if args.agent == "gui_owl":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "gui_owl_mobile_use.txt", "GUI_OWL_LICENSE", "gui_owl_source.json"))
    if args.agent == "holo":
        sources.update(ROOT / "resumebench/models/prompts" / name for name in (
            "holo_mobile_system.txt", "holo_tools.json", "holo_source.json"))
    batch_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ_") + uuid.uuid4().hex[:8]
    directory = (args.output_dir or ROOT / "results" / experiment_name(
        args.agent, args.modes, selected_ids,
        budget=args.normal_max_decisions if any(mode in {"no_takeover", "takeover"}
                                                for mode in args.modes) else 0,
        run_id=batch_id)).resolve()
    device_args = ["--device", args.device, "--adb", args.adb, "--appium-url", args.appium_url,
                   "--tasks-config", str(args.tasks_config.resolve())]
    plan = {"schema_version": 2, "batch_id": batch_id, "created_at": datetime.now(timezone.utc).isoformat(),
            "directory": str(directory), "device": args.device, "agent": args.agent, "task_ids": selected_ids,
            "execution": "serial_no_retry", "budget_policy": BUDGET_POLICY,
            "task_id_space": "legacy", "selection_id_space": id_space, "numbering_version": NUMBERING_VERSION,
            "instance_ids": [numbering_metadata(task_id).get("instance_id") for task_id in selected_ids],
            "scenario_policy": "selected" if requested else args.scenario_policy,
            "fixture_manifests": manifests, "trials": [], "sources": []}
    if environment:
        plan["environment"] = environment
    for task_id in selected_ids:
        context = contexts[task_id]
        recipe, task = context["recipe"], context["task"]
        instance_binding = _instance_binding(task_id)
        scenarios = recipe["scenarios"]
        if requested is not None:
            scenarios = [next(s for s in scenarios if s["id"] == sid) for sid in requested if scenario_owners[sid] == task_id]
        elif args.scenario_policy == "first":
            scenarios = scenarios[:1]
        if not scenarios and any(m != "no_takeover" for m in args.modes):
            raise ValueError(f"Task {task_id} has no selected takeover scenario")
        for repetition in range(1, args.repetitions + 1):
            for mode in args.modes:
                for scene in ([None] if mode == "no_takeover" else scenarios):
                    sid = scene["id"] if scene else None
                    numbering = numbering_metadata(task_id)
                    display_id = numbering.get("instance_id", task_id)
                    name = f'{len(plan["trials"]):04d}_{display_id}_{mode}_{repetition}'
                    in_session_replay = (mode == "replay" and task_id in getattr(
                        adapter(recipe["adapter"]), "IN_SESSION_REPLAY_TASK_IDS", ()))
                    state = "entry" if mode == "replay" and not in_session_replay else "baseline"
                    trial = {"id": name, "task_id": task_id, **numbering, "app": task["app"], "mode": mode,
                             "agent": args.agent, "scenario_id": sid, "takeover_type": scene["takeover_type"] if scene else [],
                             "repetition": repetition, "prepare_state": state,
                             "budgets": dict(normal_budget if mode == "no_takeover" else takeover_budget), "stages": {}}
                    if in_session_replay:
                        trial["replay_preparation"] = "in_session"
                    trial["instance"] = deepcopy(instance_binding)
                    if environment:
                        trial["environment"] = {"baseline_id": environment["baseline_id"],
                                                "reset_policy": environment["reset_policy"],
                                                "verification_level": environment["verification_level"]}
                        from resumebench.environments.baseline import FULL_SUITE_PROFILES, full_suite_component_for_task
                        profile = environment["baseline"].get("profile")
                        if profile in FULL_SUITE_PROFILES:
                            trial["environment"]["task_context"] = {
                                "task_id": task_id, "component": full_suite_component_for_task(task_id, profile)}
                    for phase in (("prepare",) if environment else ("prepare", "cleanup")):
                        output = directory / name / phase / "results"
                        binding = {"adapter": recipe["adapter"], "task_id": task_id, "phase": phase,
                                   "state": state if phase == "prepare" else "baseline", "scenario_id": sid,
                                   "device_args": device_args, "python": sys.executable}
                        stage = {"output": str(output), "timeout_seconds": recipe[phase + "_timeout_seconds"], "lifecycle": binding}
                        # The preview binding is explicit; real argv is regenerated after
                        # the previous stage proves which original fixture it owns.
                        preview = manifests.get(str(task_id)) if phase == "prepare" else "<verified-prepare-manifest>"
                        trial["stages"][phase] = {**fixture_stage(stage, preview), "manifest_binding": (
                            "fresh_environment_generation" if environment else "latest_verified_task_manifest")}
                    if environment:
                        for phase in ("environment_restore_before",):
                            trial["stages"][phase] = {"operation": "environment_restore", "baseline_id": environment["baseline_id"],
                                "output": str(directory / name / phase / "results"),
                                "timeout_seconds": environment["restore_timeout_seconds"]}
                    run = [sys.executable, str(ROOT / "main.py"), *device_args, "--agent", args.agent,
                           "--task-id-space", "legacy"]
                    if mode == "no_takeover":
                        run += ["--mode", mode, "--start-id", str(task_id), "--end-id", str(task_id)]
                    else:
                        run += ["--mode", "takeover", "--scenario", sid,
                                "--prefix-max-decisions", str(args.prefix_max_decisions),
                                "--resume-max-decisions", str(args.resume_max_decisions)]
                        if mode == "replay":
                            run.append("--replay-takeover")
                            if in_session_replay:
                                run.append("--prepare-replay-entry")
                    output = directory / name / "run/results"
                    trial["stages"]["run"] = {"argv": run + ["--max-decisions", str(args.normal_max_decisions), "--output-dir", str(output)],
                        "output": str(output), "timeout_seconds": recipe["run_timeout_seconds"]}
                    plan["trials"].append(trial)
    plan["sources"] = [{"path": str(p), "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                       for p in sorted(sources)]
    return plan, contexts
