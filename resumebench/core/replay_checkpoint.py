"""Pure validation of the narrowly scoped, model-free replay checkpoint contract."""
from resumebench.evaluation.apps.file_evidence import validate_files_rule


class ReplayCheckpointConfigError(ValueError):
    pass


def _vlc_checkpoint(task, checkpoint, initial, goal):
    """Saved playlist membership/order checkpoints are replay-only states."""
    from resumebench.evaluation.apps.vlc_evidence import validate_vlc_rule
    if task.get("id") not in (2024, 2029) or task.get("app") != "org.videolan.vlc":
        raise ReplayCheckpointConfigError("VLC replay checkpoints are limited to playlist tasks 2024/2029")
    for rule, kind in ((initial, "initial"), (checkpoint, "checkpoint"), (goal, "goal")):
        if (not isinstance(rule, dict)
                or set(rule) - {"source", "package", "task_id", "kind", "ui_check"}
                or rule.get("source") != "android_vlc" or rule.get("package") != task["app"]
                or rule.get("task_id") != task["id"] or rule.get("kind") != kind):
            raise ReplayCheckpointConfigError("VLC replay requires the exact task and initial/checkpoint/goal kinds")
        try:
            validate_vlc_rule(rule)
        except ValueError as exc:
            raise ReplayCheckpointConfigError(str(exc)) from exc


def _wikipedia_checkpoint(task, checkpoint, initial, goal):
    """Only task 2033's saved theme progress is a permitted replay start."""
    from resumebench.evaluation.apps.wikipedia_evidence import validate_wikipedia_rule
    if task.get("id") != 2033 or task.get("app") != "org.wikipedia":
        raise ReplayCheckpointConfigError("Wikipedia replay checkpoints are limited to appearance task 2033")
    for rule, kind in ((initial, "initial"), (checkpoint, "checkpoint"), (goal, "goal")):
        if (not isinstance(rule, dict)
                or set(rule) - {"source", "package", "task_id", "kind", "ui_check"}
                or rule.get("source") != "android_wikipedia" or rule.get("package") != task["app"]
                or rule.get("task_id") != task["id"] or rule.get("kind") != kind):
            raise ReplayCheckpointConfigError("Wikipedia replay requires the exact task and initial/checkpoint/goal kinds")
        try:
            validate_wikipedia_rule(rule)
        except ValueError as exc:
            raise ReplayCheckpointConfigError(str(exc)) from exc


def _gallery_checkpoint(task, checkpoint, initial, goal):
    """Only the declared intermediate favorite set of Gallery 2022 is replayable."""
    from resumebench.evaluation.apps.gallery_evidence import validate_gallery_rule
    from resumebench.core.instances import get_instance, source_task_id
    task_id = task.get("id")
    if source_task_id(task_id) != 2022 or task.get("app") != "org.fossify.gallery":
        raise ReplayCheckpointConfigError("Gallery replay checkpoints are limited to favorites task 2022")
    paths = {"RB2022Favorites/target_a.png": (0, 1, 1),
             "RB2022Favorites/target_b.png": (0, 0, 1),
             "RB2022Favorites/keep.png": (0, 0, 0)}
    record = get_instance(task_id)
    if record is not None:
        params = record['parameters']
        paths = {params['first_target_path']: (0, 1, 1),
                 params['second_target_path']: (0, 0, 1), params['protected_path']: (0, 0, 0)}
        if params.get('takeover_variant') == 'rollback_favorite':
            selected = params.get('replay_favorites', ['target_a'])
            if selected not in [['target_a'], ['target_b'], ['target_a','target_b']]:
                raise ReplayCheckpointConfigError('Invalid Gallery rollback replay progress')
            paths = {params['first_target_path']: (0, int('target_a' in selected), 1),
                     params['second_target_path']: (0, int('target_b' in selected), 1),
                     params['protected_path']: (0,0,0)}
        if len(paths) != 3:
            raise ReplayCheckpointConfigError("Gallery replay needs three distinct declared media roles")
    for index, rule in enumerate((initial, checkpoint, goal)):
        if (not isinstance(rule, dict) or rule.get("source") != "fossify_gallery"
                or rule.get("package") != task["app"] or rule.get("root") != f"/sdcard/ResumeBench/{task_id}"):
            raise ReplayCheckpointConfigError("Gallery replay requires the exact task root and package")
        try:
            validate_gallery_rule(rule, "Gallery replay inventory")
        except ValueError as exc:
            raise ReplayCheckpointConfigError(str(exc)) from exc
        if (set(rule["media"]) != set(paths) or rule["directories"] != initial["directories"]
                or rule.get("preserve_media_from")
                or (index < 2 and rule.get("preserve_media"))):
            raise ReplayCheckpointConfigError("Gallery favorite replay must retain the complete original media inventory")
        for path, favorites in paths.items():
            spec = rule["media"][path]
            if (spec.get("favorite") != favorites[index] or spec["state"] != "live"
                    or {k: v for k, v in spec.items() if k != "favorite"}
                    != {k: v for k, v in initial["media"][path].items() if k != "favorite"}):
                raise ReplayCheckpointConfigError("Gallery replay may only favorite the first declared target, without changing images or protection")


def _maps_units_checkpoint(task, checkpoint, initial, goal):
    """A saved goal is a replay start only for declared unit-rollback instances."""
    from resumebench.core.instances import get_instance
    from resumebench.evaluation.apps.maps_preferences import PACKAGE
    record = get_instance(task.get("id"))
    if (record is None or record["source_task_id"] != 2011
            or record["template_id"] != "task_2011.v1" or task.get("app") != PACKAGE):
        raise ReplayCheckpointConfigError("Maps replay requires a registered distance-unit instance")
    params = record["parameters"]
    initial_units, goal_units = params.get("initial_units"), params.get("goal_units")
    if (not isinstance(initial_units, str) or not isinstance(goal_units, str)
            or {initial_units, goal_units} != {"miles", "kilometers"}):
        raise ReplayCheckpointConfigError("Maps replay requires opposite explicit units")
    prefix = f"maps_{task['id']}_"
    for rule, units, ui in ((initial, initial_units, prefix+"home_ui"),
                            (goal, goal_units, None), (checkpoint, goal_units, prefix+"entry")):
        expected = {"source": "maps_preferences", "package": PACKAGE, "expected_units": units}
        if ui is not None:
            expected["ui_check"] = ui
        if rule != expected:
            raise ReplayCheckpointConfigError("Maps replay must bind exact initial/goal units and the saved-goal entry")


def validate_replay_checkpoint(scenario, task, checker):
    """Return the declared check name, or None for existing ordinary scenarios.

    Both registry loading and direct ``run_task`` callers use this validation.
    It performs no device I/O and never permits a UI-only check to acquire a
    private-checkpoint label. Arbitrary custom Python verifier implementations
    remain trusted code; this validates their declared configuration and source.
    """
    if scenario is None or "replay_initial_check" not in scenario:
        return None
    name = scenario["replay_initial_check"]
    if not isinstance(name, str) or not name.strip():
        raise ReplayCheckpointConfigError("replay_initial_check must be a nonempty check name")
    if name in scenario.get("resume_checks", []):
        raise ReplayCheckpointConfigError("A replay-only checkpoint cannot be a recovery success check")
    config = getattr(checker, "config", None)
    if not isinstance(config, dict) or not isinstance(config.get("checks"), dict):
        raise ReplayCheckpointConfigError("replay_initial_check requires a configured Checker")
    rules = config["checks"]
    checkpoint = rules.get(name)
    if not isinstance(checkpoint, dict):
        raise ReplayCheckpointConfigError("replay_initial_check references an unknown check")
    task_id = task.get("id")
    if type(task_id) is not int or task_id <= 0 or scenario.get("task_id") != task_id:
        raise ReplayCheckpointConfigError("replay_initial_check requires the matching task identity")
    initial = rules.get(task.get("preparation", {}).get("initial_check"))
    goal = rules.get(task.get("rule_key"))
    source = checkpoint.get("source")
    if source in {"android_readera", "android_translate", "android_loop", "android_breezy"}:
        if source == "android_readera":
            from resumebench.evaluation.apps.readera import validate_readera_rule as validate_rule
            from resumebench.schemas.readera import task_ids
            package, ids = "org.readera", set(task_ids())
        elif source == "android_translate":
            from resumebench.evaluation.apps.translate import validate_translate_rule as validate_rule
            from resumebench.schemas.translate import task_ids
            package, ids = "com.google.android.apps.translate", set(task_ids())
        elif source == "android_loop":
            from resumebench.evaluation.apps.loop import validate_loop_rule as validate_rule
            from resumebench.schemas.loop import task_ids
            package, ids = "org.isoron.uhabits", set(task_ids())
        else:
            from resumebench.evaluation.apps.breezy import validate_breezy_rule as validate_rule
            from resumebench.schemas.breezy import task_ids
            package, ids = "org.breezyweather", set(task_ids())
        if task_id not in ids or task.get("app") != package:
            raise ReplayCheckpointConfigError("App checkpoint requires an exact calibrated task")
        for rule, kind in ((initial, "initial"), (goal, "goal"), (checkpoint, "checkpoint")):
            try:
                validate_rule(rule)
            except ValueError as exc:
                raise ReplayCheckpointConfigError(str(exc)) from exc
            if rule["task_id"] != task_id or rule["package"] != package or rule["kind"] != kind:
                raise ReplayCheckpointConfigError("Checkpoint must bind exact task and initial/checkpoint/goal kinds")
        entry = rules.get(scenario.get("entry_check"))
        ui_name = checkpoint.get("ui_check")
        ui = rules.get(ui_name)
        if (entry != checkpoint or not isinstance(ui, dict) or "source" in ui
                or ui.get("package") != package or checker.required_evidence([name]) != {source}):
            raise ReplayCheckpointConfigError("Checkpoint must bind the same private entry and public UI")
        return name
    if source == "android_youtube":
        from resumebench.evaluation.apps.youtube_evidence import validate_youtube_rule
        from resumebench.core.instances import source_task_id
        if source_task_id(task_id) != 2057 or task.get("app") != "com.google.android.youtube":
            raise ReplayCheckpointConfigError("YouTube replay checkpoints require a declared speed-template task")
        for rule, kind in ((initial, "initial"), (goal, "goal"), (checkpoint, "checkpoint")):
            validate_youtube_rule(rule)
            if rule["task_id"] != task_id or rule["kind"] != kind:
                raise ReplayCheckpointConfigError("YouTube checkpoint must preserve the exact task and initial/goal kinds")
        entry = rules.get(scenario.get("entry_check"))
        validate_youtube_rule(entry)
        ui_name = checkpoint.get("ui_check")
        ui = rules.get(ui_name)
        if (entry["task_id"] != task_id or entry["kind"] != "checkpoint"
                or entry.get("ui_check") != ui_name or not isinstance(ui, dict)
                or "source" in ui or ui.get("package") != task["app"]
                or checker.required_evidence([name]) != {source}):
            raise ReplayCheckpointConfigError("YouTube replay requires the same private identity and visible speed entry")
        return name
    if source == "android_files":
        expected_root = f"/sdcard/ResumeBench/{task_id}"
        for rule in (checkpoint, initial, goal):
            if (not isinstance(rule, dict) or rule.get("source") != source
                    or rule.get("expectation") != "file_set"
                    or rule.get("package") != task.get("app") or rule.get("root") != expected_root):
                raise ReplayCheckpointConfigError("replay_initial_check requires the task's exact private file inventory")
            try:
                validate_files_rule(rule, "replay_initial_check file inventory")
            except ValueError as exc:
                raise ReplayCheckpointConfigError(str(exc)) from exc
        if checkpoint.get("preserve_paths") or initial.get("preserve_paths"):
            raise ReplayCheckpointConfigError("replay_initial_check cannot depend on an earlier file snapshot")
    elif source == "android_tasks":
        # Task 2017 has a saved intermediate state: the two targets are already
        # complete. Its fixed provider predicate includes the complete owned
        # list inventory and the still-pending protected task. This exception
        # is solely for model-free takeover replay, never a task-start rule.
        from resumebench.evaluation.apps.tasks_evidence import validate_tasks_rule
        from resumebench.core.instances import source_task_id
        if source_task_id(task_id) != 2017 or task.get("app") != "org.tasks":
            raise ReplayCheckpointConfigError("Tasks replay checkpoints are limited to task 2017 in org.tasks")
        for rule, kind in ((checkpoint, "checkpoint"), (initial, "initial"), (goal, "goal")):
            if (not isinstance(rule, dict) or rule.get("source") != source
                    or rule.get("package") != "org.tasks" or rule.get("task_id") != task_id
                    or rule.get("kind") != kind):
                raise ReplayCheckpointConfigError("Tasks replay checkpoint requires the exact task and checkpoint/initial/goal kinds")
            try:
                validate_tasks_rule(rule)
            except ValueError as exc:
                raise ReplayCheckpointConfigError(str(exc)) from exc
    elif source == "fossify_gallery":
        _gallery_checkpoint(task, checkpoint, initial, goal)
    elif source == "android_vlc":
        _vlc_checkpoint(task, checkpoint, initial, goal)
    elif source == "android_chrome":
        from resumebench.evaluation.apps.chrome import validate_chrome_rule
        from resumebench.core.instances import source_task_id
        # Moving a bookmark has the inverse progress of the save/delete seeds.
        # Only this explicit operation admits its already-archived replay start.
        from resumebench.schemas.chrome import task_spec
        spec = task_spec(task_id)
        progress_kind = ('rollback_checkpoint' if spec.get('takeover_variant') in
                         {'rollback_save','rollback_delete','rollback_rename'} else 'archived_checkpoint')
        if (source_task_id(task_id) != 2091 and progress_kind != 'rollback_checkpoint') or task.get("app") != "com.android.chrome":
            raise ReplayCheckpointConfigError("Chrome replay checkpoints require a declared bookmark-move template task")
        for rule, kind in ((initial, "initial"), (goal, "goal"), (checkpoint, progress_kind)):
            try:
                validate_chrome_rule(rule)
            except ValueError as exc:
                raise ReplayCheckpointConfigError(str(exc)) from exc
            if rule["task_id"] != task_id or rule["kind"] != kind:
                raise ReplayCheckpointConfigError("Chrome replay requires exact task and initial/archived_checkpoint/goal kinds")
    elif source == "android_antennapod":
        from resumebench.evaluation.apps.antennapod import validate_antennapod_rule
        from resumebench.core.instances import source_task_id
        if source_task_id(task_id) not in (2085, 2093) or task.get("app") != "de.danoeh.antennapod":
            raise ReplayCheckpointConfigError("AntennaPod replay checkpoints require a declared queue-template task")
        for rule, kind in ((initial, "initial"), (goal, "goal"), (checkpoint, "checkpoint")):
            try:
                validate_antennapod_rule(rule)
            except ValueError as exc:
                raise ReplayCheckpointConfigError(str(exc)) from exc
            if rule["task_id"] != task_id or rule["kind"] != kind:
                raise ReplayCheckpointConfigError("AntennaPod checkpoint requires exact task and initial/goal kinds")
    elif source == "android_wikipedia":
        _wikipedia_checkpoint(task, checkpoint, initial, goal)
    elif source == "maps_preferences":
        _maps_units_checkpoint(task, checkpoint, initial, goal)
    else:
        raise ReplayCheckpointConfigError("replay_initial_check requires a supported exact private task inventory")
    entry_name = scenario.get("entry_check")
    entry = rules.get(entry_name) if isinstance(entry_name, str) else None
    if source == 'fossify_gallery':
        from resumebench.core.instances import get_instance
        record=get_instance(task_id)
        if record and record['parameters'].get('takeover_variant') == 'rollback_favorite':
            ui_name=checkpoint.get('ui_check');ui=rules.get(ui_name,{})
            if (not isinstance(entry,dict) or entry.get('source')!=source or entry.get('root')!=checkpoint['root']
                    or entry.get('ui_check')!=ui_name or not entry.get('favorite_sets')
                    or ui.get('package')!=task['app'] or 'source' in ui
                    or checker.required_evidence([name])!={source}):
                raise ReplayCheckpointConfigError('Gallery rollback checkpoint must bind its exact private entry and public album')
            return name
    if source in {"android_antennapod", "android_chrome"}:
        expected_kind = progress_kind if source == "android_chrome" else "checkpoint"
        ui_name = checkpoint.get("ui_check")
        ui = rules.get(ui_name)
        if (not isinstance(entry, dict) or entry.get("source") != source
                or entry.get("task_id") != task_id or entry.get("kind") != expected_kind
                or entry.get("ui_check") != ui_name or not isinstance(ui, dict)
                or "source" in ui or ui.get("package") != task.get("app")
                or checker.required_evidence([name]) != {source}):
            raise ReplayCheckpointConfigError(f"{source} replay requires the same private task, progress kind and visible entry")
        try:
            (validate_chrome_rule if source == "android_chrome" else validate_antennapod_rule)(entry)
        except ValueError as exc:
            raise ReplayCheckpointConfigError(str(exc)) from exc
        return name
    if (checkpoint.get("ui_check") != entry_name or not isinstance(entry, dict)
            or "source" in entry or entry.get("package") != task.get("app")):
        raise ReplayCheckpointConfigError("replay_initial_check.ui_check must equal the task's UI entry check")
    required = getattr(checker, "required_evidence", None)
    if not callable(required) or set(required([name])) != {source}:
        raise ReplayCheckpointConfigError(f"replay_initial_check requires private {source} evidence")
    return name
