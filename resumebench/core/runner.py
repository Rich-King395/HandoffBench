"""Shared synchronous loop for normal tasks and fixed-entry takeover tasks."""

from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import time

from resumebench.devices.android import validate_action
from resumebench.core.budgets import BUDGET_POLICY, DEFAULT_AGENT_DECISIONS, resolve_budgets
from resumebench.core.agent_protocol import (
    ActionResult, AgentProtocolError, ControlEvent, DecisionContext,
    PUBLIC_PROTOCOL_VERSION, SubtaskCompletion, TaskStart, notify,
    uses_public_protocol,
)
from resumebench.core.instances import get_instance, source_task_id
from resumebench.core.numbering import numbering_metadata
from resumebench.core.takeover import checked, check_many, execute_takeover


def now():
    return datetime.now(timezone.utc).isoformat()


class RunRecorder:
    def __init__(self, directory, *, task_app=None, task_id=None, prepared_calendar_date=None):
        self.directory = Path(directory).resolve()
        self.directory.mkdir(parents=True, exist_ok=False)
        self.counters = {"observations": 0, "private": 0}
        self.device_actor = "evaluator"
        self.device_phase = "preflight"
        self.initial_evidence = {}
        self.calendar_fixture_date = None
        self.tasks_fixture_date = None
        self.prepared_calendar_date = deepcopy(prepared_calendar_date)
        self.task_app = task_app
        self.task_id = task_id

    def write(self, name, data):
        path = self.directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")

    def event(self, event, data, *, actor="evaluator", phase="task"):
        payload = {"at": now(), "actor": actor, "phase": phase, "event": event, "data": data}
        with (self.directory / "events.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")

    def capture(self, device, *, actor, phase, deadline=None):
        self.device_actor, self.device_phase = actor, phase
        area = "observations" if actor == "agent" else "private"
        self.counters[area] += 1
        directory = self.directory / area / f"{self.counters[area]:06d}"
        if actor != "agent" and self.task_app == "com.google.android.calendar":
            from resumebench.evaluation.apps.calendar_capture import capture_calendar_state
            state = capture_calendar_state(device, directory, deadline=deadline)
            if "calendar_device_time" in state:
                from resumebench.evaluation.apps.calendar_instance_date import freeze_calendar_fixture_date
                if self.calendar_fixture_date is None:
                    current = freeze_calendar_fixture_date(state)
                    if self.prepared_calendar_date is not None:
                        from resumebench.evaluation.apps.calendar_instance_date import _frozen_date
                        prepared = _frozen_date({"calendar_fixture_date": self.prepared_calendar_date,
                                                 "serial": state["serial"]})
                        if prepared.isoformat() != current["date"]:
                            raise ValueError("Calendar device date changed between preparation and run; prepare a fresh trial")
                        self.calendar_fixture_date = deepcopy(self.prepared_calendar_date)
                    else:
                        self.calendar_fixture_date = current
                state["calendar_fixture_date"] = deepcopy(self.calendar_fixture_date)
                (directory / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        else:
            state = device.capture(directory, deadline=deadline)
        record = get_instance(self.task_id) if type(self.task_id) is int else None
        variant = record["parameters"].get("takeover_variant") if record else None
        if actor != "agent" and self.task_app == "org.tasks" and record and record["source_task_id"] == 2016:
            from resumebench.evaluation.apps.tasks_date import freeze_tasks_fixture_date
            current = freeze_tasks_fixture_date(device.adb_path, device.serial)
            if self.tasks_fixture_date is None:
                self.tasks_fixture_date = current
            elif current["date"] != self.tasks_fixture_date["date"]:
                raise ValueError("Tasks device date changed during the trial; prepare a fresh trial")
            state["tasks_fixture_date"] = deepcopy(self.tasks_fixture_date)
            (directory / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
        # Retain business proof of these Apps' fixed-entry/rollback states in
        # evaluator captures only. UI polling/flow control still uses public
        # controls; the Agent never receives these private inventories.
        if actor != "agent" and type(self.task_id) is int and (
                (self.task_app == "com.android.chrome" and source_task_id(self.task_id) in {2082, 2083, 2090, 2091})
                or (self.task_app == "de.danoeh.antennapod" and source_task_id(self.task_id) in {2084, 2085, 2092, 2093})
                or (self.task_app == "org.readera" and source_task_id(self.task_id) in {2098, 2099, 2106, 2107})
                or (self.task_app == "com.google.android.apps.translate" and source_task_id(self.task_id) in {2100, 2101, 2108, 2109})
                or (self.task_app == "org.isoron.uhabits" and source_task_id(self.task_id) in {2102, 2103, 2110, 2111})
                or (self.task_app == "org.breezyweather" and source_task_id(self.task_id) in {2104, 2105, 2112, 2113})
                or (self.task_app == "org.tasks" and source_task_id(self.task_id) == 2017 and variant == "additional_note")
                or (self.task_app == "org.wikipedia" and source_task_id(self.task_id) == 2026 and variant == "additional_description")
                or (self.task_app == "org.fossify.gallery" and variant in {"rollback_favorite", "additional_favorite"})):
            if self.task_app == "org.fossify.gallery":
                from resumebench.evaluation.apps.gallery_evidence import read_gallery_snapshot as read_private
                key = "gallery"
            elif self.task_app == "com.android.chrome":
                from resumebench.evaluation.apps.chrome import read_chrome_snapshot as read_private
                key = "chrome_snapshot"
            elif self.task_app == "de.danoeh.antennapod":
                from resumebench.evaluation.apps.antennapod import read_antennapod_snapshot as read_private
                key = "antennapod_snapshot"
            elif self.task_app == "org.readera":
                from resumebench.evaluation.apps.readera import read_readera_snapshot as read_private
                key = "readera_snapshot"
            elif self.task_app == "com.google.android.apps.translate":
                from resumebench.evaluation.apps.translate import read_translate_snapshot as read_private
                key = "translate_snapshot"
            elif self.task_app == "org.isoron.uhabits":
                from resumebench.evaluation.apps.loop import read_loop_snapshot as read_private
                key = "loop_snapshot"
            elif self.task_app == "org.tasks":
                from resumebench.evaluation.apps.tasks_evidence import read_tasks_snapshot as read_private
                key = "tasks_snapshot"
            elif self.task_app == "org.wikipedia":
                from resumebench.evaluation.apps.wikipedia_evidence import read_wikipedia_snapshot as read_private
                key = "wikipedia_snapshot"
            else:
                from resumebench.evaluation.apps.breezy import read_breezy_snapshot as read_private
                key = "breezy_snapshot"
            try:
                if key == "gallery":
                    snapshot = read_private(device.adb_path, device.serial,
                                            f"/sdcard/ResumeBench/{self.task_id}", deadline=deadline)
                elif key == "tasks_snapshot":
                    snapshot = read_private(device.adb_path, device.serial, deadline=deadline)
                else:
                    snapshot = read_private(device.adb_path, device.serial, self.task_id, deadline=deadline)
            except Exception as exc:
                snapshot = {"status": "error", "reason": key + "_capture_exception",
                            "error_type": type(exc).__name__}
            state[key] = snapshot
            if key in self.initial_evidence:
                state["initial_" + key] = deepcopy(self.initial_evidence[key])
            (directory / (key + ".json")).write_text(json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n")
            (directory / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n")
        # The speed dialog hides video identity. For declared instances of the
        # calibrated speed template, read the current media session privately at
        # entry/flow boundaries; never add it to an Agent observation.
        if (actor != "agent" and self.task_app == "com.google.android.youtube"
                and type(self.task_id) is int and source_task_id(self.task_id) == 2057):
            from resumebench.evaluation.apps.youtube_evidence import read_youtube_snapshot
            try:
                snapshot = read_youtube_snapshot(device.adb_path, device.serial, self.task_id,
                                                  deadline=deadline)
            except Exception as exc:
                snapshot = {"status": "error", "reason": "youtube_capture_exception",
                            "error_type": type(exc).__name__}
            state["youtube_snapshot"] = snapshot
            (directory / "youtube_snapshot.json").write_text(
                json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        self.event("observation" if actor == "agent" else "private_capture",
                   {"directory": str(directory.relative_to(self.directory))}, actor=actor, phase=phase)
        return state

    def execute(self, device, action, *, actor, phase, deadline=None):
        self.device_actor, self.device_phase = actor, phase
        return device.execute(action, deadline=deadline)

    def verification_evidence(self, device, checker, names, state, *, phase):
        """Collect requested evaluator data only for initial/terminal checks.

        This method is never called for Agent observations, entry polling or
        takeover controls. All terminal checks share this single snapshot.
        """
        required = getattr(checker, "required_evidence", None)
        if not callable(required):
            return state
        state = dict(state)
        for source in sorted(required(names)):
            if source == "android_calendar":
                from resumebench.evaluation.apps.calendar_provider import read_calendar_snapshot as read_snapshot
                key = "calendar_provider"
            elif source == "android_contacts":
                from resumebench.evaluation.apps.contacts_provider import read_contacts_snapshot as read_snapshot
                key = "contacts_provider"
            elif source == "maps_preferences":
                from resumebench.evaluation.apps.maps_preferences import read_maps_preferences
                key = "maps_preferences"
            elif source == "android_files":
                from resumebench.evaluation.apps.file_evidence import read_files_snapshot
                key = "android_files"
            elif source == "android_tasks":
                from resumebench.evaluation.apps.tasks_evidence import read_tasks_snapshot as read_snapshot
                key = "tasks_snapshot"
            elif source == "fossify_gallery":
                from resumebench.evaluation.apps.gallery_evidence import read_gallery_snapshot
                key = "gallery"
            elif source == "android_vlc":
                from resumebench.evaluation.apps.vlc_evidence import read_vlc_snapshot as read_snapshot
                key = "vlc_snapshot"
            elif source == "android_youtube":
                from resumebench.evaluation.apps.youtube_evidence import read_youtube_snapshot as read_snapshot
                key = "youtube_snapshot"
            elif source == "android_amazon_sort":
                from resumebench.evaluation.apps.amazon_evidence import read_amazon_sort
                key = "android_amazon_sort"
            elif source == "android_amazon_brand":
                from resumebench.evaluation.apps.amazon_brand_evidence import read_amazon_brand
                key = source
            elif source == "android_youtube_search_filter":
                from resumebench.evaluation.apps.youtube_filter_evidence import read_youtube_filter_snapshot
                key = source
            elif source == "android_wikipedia":
                from resumebench.evaluation.apps.wikipedia_evidence import read_wikipedia_snapshot as read_snapshot
                key = "wikipedia_snapshot"
            elif source == "android_chrome":
                from resumebench.evaluation.apps.chrome import read_chrome_snapshot as read_snapshot
                key = "chrome_snapshot"
            elif source == "android_antennapod":
                from resumebench.evaluation.apps.antennapod import read_antennapod_snapshot as read_snapshot
                key = "antennapod_snapshot"
            elif source == "android_readera":
                from resumebench.evaluation.apps.readera import read_readera_snapshot as read_snapshot
                key = "readera_snapshot"
            elif source == "android_translate":
                from resumebench.evaluation.apps.translate import read_translate_snapshot as read_snapshot
                key = "translate_snapshot"
            elif source == "android_loop":
                from resumebench.evaluation.apps.loop import read_loop_snapshot as read_snapshot
                key = "loop_snapshot"
            elif source == "android_breezy":
                from resumebench.evaluation.apps.breezy import read_breezy_snapshot as read_snapshot
                key = "breezy_snapshot"
            else:
                raise ValueError(f"Unsupported private evidence source: {source}")
            self.device_actor, self.device_phase = "evaluator", phase
            try:
                if source in {"android_files", "fossify_gallery"}:
                    # A terminal goal and its recovery checks share one read
                    # of the exact task-owned root. Never read broader storage
                    # or choose one root silently from inconsistent checks.
                    rules = checker.config["checks"]
                    roots = {rules[name]["root"] for name in names
                             if rules[name].get("source") == source}
                    if len(roots) != 1:
                        raise ValueError("File verification requires one task root")
                    read_root = read_files_snapshot if source == "android_files" else read_gallery_snapshot
                    snapshot = read_root(device.adb_path, device.serial, roots.pop(),
                                         deadline=time.monotonic() + 120.0)
                elif source in {"maps_preferences", "android_amazon_sort", "android_amazon_brand",
                                "android_youtube_search_filter"}:
                    if source == "maps_preferences":
                        read_ui = read_maps_preferences
                    elif source == "android_amazon_sort":
                        read_ui = read_amazon_sort
                    elif source == "android_amazon_brand":
                        read_ui = read_amazon_brand
                    else:
                        read_ui = read_youtube_filter_snapshot
                    instance_args = ({"task_id": self.task_id}
                        if source != "maps_preferences" and type(self.task_id) is int
                        and get_instance(self.task_id) is not None else {})
                    snapshot = read_ui(device,
                        self.directory / "private" / f"{self.counters['private']:06d}" / key,
                        deadline=time.monotonic() + 120.0, **instance_args)
                elif source in {"android_tasks", "android_vlc", "android_wikipedia", "android_youtube",
                                "android_chrome", "android_antennapod", "android_readera", "android_translate", "android_loop", "android_breezy"}:
                    task_ids = {checker.config["checks"][name]["task_id"] for name in names
                                if checker.config["checks"][name].get("source") == source}
                    if len(task_ids) != 1:
                        raise ValueError(f"{source} verification requires one task identity")
                    if source in {"android_readera", "android_translate", "android_loop", "android_breezy"}:
                        package = {"android_readera": "org.readera",
                                   "android_translate": "com.google.android.apps.translate",
                                   "android_loop": "org.isoron.uhabits",
                                   "android_breezy": "org.breezyweather"}[source]
                        if ((self.task_id is not None and self.task_id not in task_ids)
                                or (self.task_app is not None and self.task_app != package)):
                            raise ValueError(f"{source} verification must match the active task and package")
                    if source == "android_tasks":
                        snapshot = read_snapshot(device.adb_path, device.serial,
                                                 deadline=time.monotonic() + 120.0)
                    else:
                        snapshot = read_snapshot(device.adb_path, device.serial, task_ids.pop(),
                                                 deadline=time.monotonic() + 120.0)
                else:
                    snapshot = read_snapshot(device.adb_path, device.serial,
                                             deadline=time.monotonic() + 120.0)
            except Exception as exc:
                snapshot = {"status": "error", "reason": key + "_exception",
                            "error_type": type(exc).__name__, "operations": []}
            path = Path("private") / f"{self.counters['private']:06d}" / (key + ".json")
            self.write(path, snapshot)
            self.event("verification_evidence", {"source": source, "path": str(path),
                                                 "status": snapshot.get("status", "error") if isinstance(snapshot, dict) else "error"},
                       phase=phase)
            state[key] = snapshot
            if phase == "preflight":
                self.initial_evidence[key] = deepcopy(snapshot)
                if (key == "tasks_snapshot" and type(self.task_id) is int
                        and get_instance(self.task_id) and get_instance(self.task_id)["parameters"].get("takeover_variant") == "additional_note"):
                    state["initial_" + key] = deepcopy(snapshot)
            elif key in self.initial_evidence:
                state["initial_" + key] = deepcopy(self.initial_evidence[key])
        return state

    def execute_control(self, device, action, *, deadline):
        self.device_actor, self.device_phase = "takeover", "takeover"
        return device.execute_control(action, deadline=deadline)

    def agent_trace(self, payload):
        # Deliberately excludes phase, flow events, checks and user intent.
        with (self.directory / "agent_trace.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(payload, ensure_ascii=False, default=str) + "\n")


def run_task(*, task, mode, device, agent, checker, run_dir, scenario=None, flow=None,
             max_decisions=DEFAULT_AGENT_DECISIONS, prefix_max_decisions=None, resume_max_decisions=None,
             settle_seconds=3, metadata=None, preflight=False, preflight_only=False, takeover_only=False,
             replay_preparer=None, prepared_calendar_date=None):
    if mode not in {"no_takeover", "takeover"}:
        raise ValueError("Unknown ResumeBench mode")
    if mode == "no_takeover" and (scenario is not None or flow is not None):
        raise ValueError("no_takeover does not accept scenario or flow configuration")
    if takeover_only and (mode != "takeover" or preflight_only):
        raise ValueError("takeover_only requires takeover mode and cannot use preflight_only")
    if preflight_only and not preflight:
        raise ValueError("preflight_only requires preflight")
    if replay_preparer is not None and (not callable(replay_preparer) or not takeover_only
                                       or not preflight or agent is not None):
        raise ValueError("replay_preparer requires model-free takeover replay with preflight")
    if mode == "takeover" and (not scenario or not flow or scenario["task_id"] != task["id"]):
        raise ValueError("takeover requires a matching scenario and flow")
    from resumebench.core.replay_checkpoint import validate_replay_checkpoint
    checkpoint_name = validate_replay_checkpoint(scenario, task, checker)
    replay_checkpoint = bool(takeover_only and checkpoint_name is not None)
    if replay_checkpoint and not preflight:
        raise ValueError("A declared takeover replay checkpoint requires preflight verification")
    budgets = resolve_budgets(mode, max_decisions=max_decisions, scenario=scenario,
                              prefix_max_decisions=prefix_max_decisions,
                              resume_max_decisions=resume_max_decisions)
    public_protocol = uses_public_protocol(agent) if not (preflight_only or takeover_only) else False
    if not isinstance(settle_seconds, (int, float)) or not 0 <= settle_seconds <= 60:
        raise ValueError("Invalid settling duration")
    from resumebench.core.user_effects import validate_user_effects
    declared_user_effects = validate_user_effects(scenario, task, flow, checker) if scenario else {}
    active_user_effects = {}

    if prepared_calendar_date is not None:
        from resumebench.batch.calendar_date_binding import requires_prepared_date
        if not preflight or not requires_prepared_date(task, checker):
            raise ValueError("Prepared Calendar date requires D+1 Calendar preflight")
    recorder = RunRecorder(run_dir, task_app=task.get("app"), task_id=task["id"],
                           prepared_calendar_date=prepared_calendar_date)
    original_callback = getattr(device, "event_callback", None)
    if hasattr(device, "event_callback"):
        def device_event(event):
            recorder.event("device_io", event, actor=recorder.device_actor, phase=recorder.device_phase)
            if original_callback:
                original_callback(event)
        device.event_callback = device_event
    start = time.monotonic()
    phase = "task" if mode == "no_takeover" else "prefix"
    result = {"schema_version": 2, "run_id": recorder.directory.name,
              "run_dir": str(recorder.directory), "started_at": now(),
              "mode": mode, "task_id": task["id"],
              "scenario_id": scenario["id"] if scenario else None,
              "budgets": budgets, "budget_policy": BUDGET_POLICY, "agent_done": False,
              "task_check": {"status": "error", "reason": "Not evaluated"},
              "resume_check": None, "task_success": None, "recovery_success": None,
              "takeover_status": "NOT_TRIGGERED" if scenario else "NOT_APPLICABLE",
              "counts": {"decisions": {"task": 0, "prefix": 0, "resume": 0},
                         "agent_gui_actions": 0, "takeover_actions": 0},
              "termination_reason": None, "evaluation_status": "not_evaluated"}
    if public_protocol:
        result["public_agent_protocol"] = {"version": PUBLIC_PROTOCOL_VERSION,
                                           "subtask_completions": 0}
    numbering = numbering_metadata(task["id"])
    if numbering:
        result.update(numbering, task_id_space="legacy")
    config_snapshot = {"task": task, "mode": mode, "scenario": scenario,
                       "flow": flow, "checks": getattr(checker, "config", None),
                       "budgets": budgets, "budget_policy": BUDGET_POLICY, "metadata": metadata or {}}
    recorder.write("config.json", config_snapshot)
    recorder.event("run_start", {"mode": mode, "task_id": task["id"], **numbering}, phase=phase)
    history = []
    # General cloud agents opt into complete per-task public action history.
    # Legacy/custom agents and native specialists retain their existing runner
    # window; specialists manage their own native context separately.
    retain_full_history = getattr(agent, "retain_full_public_history", False) is True

    def remember_action(action):
        history.append(deepcopy(action))
        if not retain_full_history:
            del history[:-5]

    # Measure control intervals directly: evaluator/preflight work and the
    # synchronous user flow must never be reported as Agent elapsed time.
    agent_started = None
    agent_seconds = 0.0
    takeover_seconds = 0.0

    def stop_agent_clock():
        nonlocal agent_started, agent_seconds
        if agent_started is not None:
            agent_seconds += time.monotonic() - agent_started
            agent_started = None

    pending_done = False
    pending_control_return = False
    control_returned = False
    goal = task["description"]
    if task.get("visible_contract"):
        goal += "\n\n" + task["visible_contract"]

    def terminal(reason, done=False):
        stop_agent_clock()
        result["termination_reason"] = reason
        result["agent_done"] = done
        forced_failure = reason in {"budget_exhausted", "agent_failed"}
        if scenario and result["takeover_status"] == "NOT_TRIGGERED":
            result["not_triggered_reason"] = reason
        if forced_failure:
            # Failure is already known without an additional Agent decision.
            # Keep it even if the independent terminal evidence is unavailable.
            result["task_success"] = False
            if result["takeover_status"] == "VALID":
                result["recovery_success"] = False
        state = recorder.capture(device, actor="evaluator", phase=phase)
        names = [task["rule_key"]]
        if result["takeover_status"] == "VALID":
            names.extend(scenario["resume_checks"])
        state = recorder.verification_evidence(device, checker, names, state, phase=phase)
        state["active_user_effects"] = deepcopy(active_user_effects)
        verdict = checked(checker, task["rule_key"], state)
        result["task_check"] = verdict
        recorder.event("task_check", verdict, phase=phase)
        result["evaluation_status"] = "error" if verdict["status"] == "error" else "ok"
        if not forced_failure:
            result["task_success"] = None if verdict["status"] == "error" else done and verdict["status"] == "true"
        if result["takeover_status"] == "VALID":
            resumed = check_many(checker, scenario["resume_checks"], state)
            result["resume_check"] = resumed
            recorder.event("resume_check", resumed, phase=phase)
            if resumed["status"] == "error":
                result["evaluation_status"] = "error"
            if result["task_success"] is not None and resumed["status"] != "error":
                result["recovery_success"] = bool(result["task_success"] and resumed["status"] == "true")

    try:
        # Stateful specialists keep their own native text history. Reset once
        # per task, never when control passes to or from the user.
        if not preflight_only and not takeover_only:
            reset_agent = getattr(agent, "reset", None)
            if callable(reset_agent):
                reset_agent()
        if preflight:
            try:
                environment = device.preflight(task)
                if replay_preparer is not None:
                    # Engineering replay starts at a declared entry. Some old
                    # WebViews lose their AX tree across Appium sessions, so
                    # keep preparation and replay on this very same device.
                    # All preparation evidence stays evaluator-private and
                    # cannot consume or refill any Agent decision budget.
                    directory = recorder.directory / "private" / "replay-preparation"
                    directory.parent.mkdir(parents=True, exist_ok=True)
                    path = directory / "result.json"
                    recorder.device_actor, recorder.device_phase = "evaluator", "replay_preparation"
                    preparation = {"status": "error", "result_path": str(path)}
                    result["replay_preparation"] = preparation
                    try:
                        report = replay_preparer(device, directory)
                        persisted = json.loads(path.read_text(encoding="utf-8"))
                        if report != persisted or persisted.get("passed") is not True:
                            raise ValueError("Replay preparation must persist its verified result")
                        preparation["status"] = "verified"
                    finally:
                        if path.is_file():
                            preparation["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
                        recorder.event("replay_preparation", preparation, phase="replay_preparation")
                initial = recorder.capture(device, actor="evaluator", phase="preflight")
                initial_ui = initial
                initial_check_name = (scenario["replay_initial_check"] if replay_checkpoint
                                      else task["preparation"]["initial_check"])
                initial = recorder.verification_evidence(
                    device, checker, [initial_check_name], initial, phase="preflight")
                # A new session can reload online home pages or replay entries.
                # Observe until the SAME preflight contract passes; no action,
                # Agent request, or private-provider checkpoint retry is added.
                grace = 0 if replay_checkpoint else task["preparation"].get("initial_wait_seconds", 0)
                if type(grace) not in (int, float) or not math.isfinite(grace) or not 0 <= grace <= 60:
                    raise ValueError("initial_wait_seconds must be finite and between 0 and 60")
                required = getattr(checker, "required_evidence", None)
                if grace and callable(required) and required([initial_check_name]):
                    raise ValueError("initial_wait_seconds requires a pure UI initial check")
                deadline = time.monotonic() + grace
                while True:
                    initial_check = checked(checker, initial_check_name, initial)
                    if initial_check["status"] == "error":
                        result["evaluation_status"] = "error"
                    acceptable = initial_check["status"] == "true"
                    initial_entry = None
                    if not acceptable and scenario and not replay_checkpoint and initial_check["status"] != "error":
                        initial_entry = checked(checker, scenario["entry_check"], initial_ui)
                        requires_provider = (initial_check.get("source") in {
                            "android_calendar", "android_contacts", "android_files", "android_tasks", "fossify_gallery",
                            "android_vlc", "android_wikipedia"}
                            or (callable(required) and bool(required([initial_check_name]))))
                        provider_ready = not requires_provider or initial_check.get("provider_status") == "true"
                        acceptable = initial_entry["status"] == "true" and provider_ready
                    if (acceptable or initial_check["status"] == "error"
                            or (initial_entry and initial_entry["status"] == "error")
                            or time.monotonic() >= deadline):
                        break
                    recorder.event("initial_wait", {"check": initial_check_name,
                                   "status": initial_check["status"], "entry_check": initial_entry,
                                   "limit_seconds": grace}, phase="preflight")
                    time.sleep(min(1.0, max(0.0, deadline - time.monotonic())))
                    if time.monotonic() >= deadline:
                        break
                    initial = recorder.capture(device, actor="evaluator", phase="preflight", deadline=deadline)
                    initial_ui = initial
                config_snapshot["actual_environment"] = environment
                recorder.write("config.json", config_snapshot)
                result["preflight"] = {"environment": environment, "initial_check": initial_check,
                                       "initial_check_name": initial_check_name,
                                       "scope": "takeover_replay_checkpoint" if replay_checkpoint else "task_initial_state",
                                       "initial_entry_check": initial_entry, "passed": acceptable}
                recorder.event("preflight", result["preflight"], phase="preflight")
                if not acceptable:
                    raise ValueError("Initial page is not ready; follow the task preparation instructions")
                if task.get("app") == "com.google.android.calendar":
                    from resumebench.evaluation.apps.calendar_instance_date import goal_with_frozen_calendar_date
                    public_rule = getattr(checker, "config", {}).get("checks", {}).get(task["rule_key"])
                    goal = goal_with_frozen_calendar_date(goal, public_rule, recorder.calendar_fixture_date)
                if recorder.tasks_fixture_date is not None:
                    from resumebench.evaluation.apps.tasks_date import goal_with_tasks_date
                    goal = goal_with_tasks_date(goal, recorder.tasks_fixture_date)
                    config_snapshot["public_goal"] = goal
                    recorder.write("config.json", config_snapshot)
            except Exception as exc:
                result["termination_reason"] = "preflight_error"
                result["error"] = {"type": type(exc).__name__, "message": str(exc)}
                return result
            if preflight_only:
                result["termination_reason"] = "preflight_only"
                return result
        if public_protocol:
            # Preflight can finalize public dates in the task goal. Notify only
            # after that work, including when takeover precedes the first turn.
            notify(agent, "on_task_start", TaskStart(task["id"], goal, budgets["task"]))
        while True:
            stop_agent_clock()
            # A takeover never refills the shared task budget. Once exhausted,
            # do not inject a late flow or request a 21st Agent observation.
            # A done decision made on the final allowed turn is still scored.
            if not takeover_only and sum(result["counts"]["decisions"].values()) >= budgets["task"]:
                terminal("agent_done" if pending_done else "budget_exhausted", done=pending_done)
                break
            # Entry detection precedes the next decision, provided there is
            # still global budget for Agent recovery. Prefix and resume are
            # phases for accounting only; neither gets a separate GUI cap.
            if phase == "prefix":
                private = recorder.capture(device, actor="evaluator", phase=phase)
                entry = checked(checker, scenario["entry_check"], private)
                recorder.event("entry_check", entry, phase=phase)
                if entry["status"] == "error":
                    result["termination_reason"] = "entry_check_error"
                    result["error"] = entry
                    result["evaluation_status"] = "error"
                    result["not_triggered_reason"] = "entry_check_error"
                    break
                if entry["status"] == "true":
                    if public_protocol:
                        notify(agent, "on_control_event", ControlEvent(
                            "suspended", None, sum(result["counts"]["decisions"].values()),
                            budgets["task"]))
                    # Mark before executing. Invalid flows are never retried.
                    result["takeover_status"] = "TAKEOVER_INVALID"
                    phase = "takeover"
                    takeover_started = time.monotonic()
                    try:
                        takeover = execute_takeover(device=device, checker=checker, flow=flow, recorder=recorder)
                    finally:
                        takeover_seconds += time.monotonic() - takeover_started
                    result["takeover"] = takeover
                    result["takeover_status"] = takeover["status"]
                    result["counts"]["takeover_actions"] = sum(a["completed"] for a in takeover["actions"])
                    if takeover["status"] != "VALID":
                        result["termination_reason"] = "takeover_invalid"
                        result["error"] = takeover.get("error")
                        break
                    active_user_effects = deepcopy(declared_user_effects)
                    if active_user_effects:
                        recorder.event("user_effects_activated", {
                            "task_id": task["id"], "scenario_id": scenario["id"],
                            "flow_id": scenario["flow_id"], "effects": active_user_effects,
                            "evidence_check": flow["after_check"]}, phase="takeover")
                    if takeover_only:
                        result["termination_reason"] = "takeover_replay_only"
                        break
                    phase = "resume"
                    pending_done = False
                    pending_control_return = public_protocol
                    recorder.event("resume_start", {"history_length": len(history)}, phase=phase)
                    # Never reuse private/gallery observations. The normal loop
                    # below captures a fresh, ordinary Agent input.

            if takeover_only:
                result["termination_reason"] = "entry_not_ready"
                result["error"] = {"message": "Standalone replay requires the configured takeover entry"}
                break

            if pending_done:
                terminal("agent_done", done=True)
                break
            agent_started = time.monotonic()
            observation = recorder.capture(device, actor="agent", phase=phase)
            # Only normal observations, original goal/public contract and the
            # Agent's own per-task history enter the adapter.
            visible = {k: observation[k] for k in ("xml", "screenshot", "width", "height") if k in observation}
            used = sum(result["counts"]["decisions"].values())
            if pending_control_return:
                notify(agent, "on_control_event", ControlEvent(
                    "returned", deepcopy(visible), used, budgets["task"]))
                pending_control_return = False
                control_returned = True
            if public_protocol:
                notify(agent, "on_decision_start", DecisionContext(
                    used + 1, used,
                    budgets["task"] - used,
                    budgets["task"]))
            result["counts"]["decisions"][phase] += 1
            decision_number = used + 1
            try:
                decision = agent.decide(visible, goal, deepcopy(history))
            except Exception as exc:
                result["termination_reason"] = "agent_error"
                result["error"] = {"type": type(exc).__name__, "message": str(exc)}
                break
            recorded_decision = ({"kind": "subtask_completion", "scope": decision.scope,
                                  "action": deepcopy(decision.action)}
                                 if isinstance(decision, SubtaskCompletion) else decision)
            recorder.agent_trace({"decision_number": decision_number, "screenshot": visible.get("screenshot"),
                                  "decision": recorded_decision, "history": deepcopy(history)})
            recorder.event("agent_decision", {"decision_number": decision_number, "decision": recorded_decision},
                           actor="agent", phase=phase)
            try:
                scoped = isinstance(decision, SubtaskCompletion)
                if scoped and (not public_protocol or not control_returned or phase != "resume"
                               or decision.scope != "verification"):
                    raise ValueError("Verification completion requires opted-in returned control")
                action = validate_action(decision.action if scoped else decision, task["environment"]["width"],
                                         task["environment"]["height"], allow_done=True)
                if scoped and action["action"] not in {"done", "fail"}:
                    raise ValueError("Verification completion requires a native done or fail action")
            except (ValueError, TypeError) as exc:
                recorder.event("invalid_decision", {"reason": str(exc)}, actor="agent", phase=phase)
                continue
            if scoped:
                remember_action({**action, "completion_scope": "verification"})
                result["public_agent_protocol"]["subtask_completions"] += 1
                recorder.event("subtask_completion", {"decision_number": decision_number,
                               "scope": decision.scope, "action": action}, actor="agent", phase=phase)
                # A real decision was consumed. Do not execute a fake wait,
                # score the original task or request another decision here.
                continue
            if action["action"] == "done":
                remember_action(action)
                pending_done = True
                continue
            if action["action"] == "fail":
                remember_action(action)
                # A declared failure is terminal even if a takeover entry or
                # the task goal happens to match this final private snapshot.
                terminal("agent_failed")
                break
            executing = deepcopy(action)
            if "wait_seconds" not in decision:
                executing["wait_seconds"] = settle_seconds
            try:
                execution = recorder.execute(device, executing, actor="agent", phase=phase)
                if execution is False or (isinstance(execution, dict) and execution.get("success") is False):
                    raise RuntimeError("Device reported Agent action failure")
            except Exception:
                if public_protocol:
                    try:
                        notify(agent, "on_action_result", ActionResult(decision_number, False))
                    except AgentProtocolError as callback_error:
                        recorder.event("agent_notification_error", {"message": str(callback_error)},
                                       actor="agent", phase=phase)
                raise
            if action["action"] != "wait":
                result["counts"]["agent_gui_actions"] += 1
            recorder.event("agent_action", {"action": action, "execution": execution}, actor="agent", phase=phase)
            remember_action(action)
            if public_protocol:
                notify(agent, "on_action_result", ActionResult(decision_number, True))
    except Exception as exc:
        if result["termination_reason"] in {"budget_exhausted", "agent_failed"}:
            result["evaluation_status"] = "error"
        elif isinstance(exc, AgentProtocolError):
            result["termination_reason"] = "agent_error"
        else:
            result["termination_reason"] = "device_error"
        result["error"] = {"type": type(exc).__name__, "message": str(exc)}
    finally:
        stop_agent_clock()
        # Consuming the final decision without completion is a task failure,
        # including a last-turn model/action error. Preserve that error's
        # termination reason so infrastructure failures remain identifiable.
        if sum(result["counts"]["decisions"].values()) >= budgets["task"] and not result["agent_done"]:
            result["task_success"] = False
            if result["takeover_status"] == "VALID":
                result["recovery_success"] = False
        result["phase"] = phase
        result["finished_at"] = now()
        result["seconds"] = round(time.monotonic() - start, 6)
        result["timings"] = {"run_seconds": result["seconds"],
                             "agent_seconds": round(agent_seconds, 6),
                             "takeover_seconds": round(takeover_seconds, 6),
                             "timing_policy": "control_intervals_v1"}
        result["agent_history"] = history
        result["goal_satisfied_without_done"] = (not result["agent_done"] and result["task_check"]["status"] == "true")
        recorder.event("run_end", result, phase=phase)
        recorder.write("result.json", result)
        if hasattr(device, "event_callback"):
            device.event_callback = original_callback
    return result
