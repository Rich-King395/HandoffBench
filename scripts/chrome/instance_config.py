"""Render declared bookmark instances without changing the accepted seeds."""
from copy import deepcopy

from resumebench.schemas.chrome import (
    TARGET, PROTECTED, SCENARIOS, spec_from_record, task_spec,
)


def _rebind(value, spec, names):
    if isinstance(value, dict):
        return {_rebind(key, spec, names): _rebind(item, spec, names) for key, item in value.items()}
    if isinstance(value, list):
        return [_rebind(item, spec, names) for item in value]
    if type(value) is int and value == spec['source_task_id']:
        return spec['task_id']
    if isinstance(value, str):
        if value in names:
            return names[value]
        source_spec = task_spec(spec['source_task_id'])
        pairs = [(source_spec[key]['name'], spec[key]['name']) for key in ('target','protected')]
        pairs += [(source_spec[key]['url'],spec[key]['url']) for key in ('target','protected')]
        pairs += [(source_spec[key]['url'].removeprefix('http://'),spec[key]['url'].removeprefix('http://')) for key in ('target','protected')]
        pairs += [(source_spec[key],spec[key]) for key in ('new_name','folder_name') if key in spec]
        for original,replacement in pairs:
            value = value.replace(original,replacement)
        return value
    return deepcopy(value)


def build(base, records):
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'flows': {},
              'scenarios': {'entries': {}, 'scenarios': []}, 'recipes': []}
    seen = set()
    for record in records:
        spec = spec_from_record(record)
        tid, source = spec['task_id'], spec['source_task_id']
        if tid in seen:
            raise ValueError('duplicate_chrome_instance')
        seen.add(tid)
        task = next(row for row in base['tasks']['tasks'] if row['id'] == source)
        scenario = next(row for row in base['scenarios']['scenarios'] if row['id'] == SCENARIOS[source])
        recipe = next(row for row in base['recipes']['recipes'] if row['task_id'] == source)
        entry = base['scenarios']['entries'][scenario['entry_id']]
        flow = base['flows']['flows'][scenario['flow_id']]
        check_names = {task['rule_key'], task['preparation']['initial_check'], entry['check'],
                       flow['before_check'], flow['after_check'], *scenario['resume_checks'],
                       *(state['check'] for state in flow['states'].values())}
        if scenario.get('replay_initial_check'):
            check_names.add(scenario['replay_initial_check'])
        # Include parameter-bearing public guards reached from private guards.
        pending = list(check_names)
        while pending:
            name = pending.pop()
            ui = base['checks']['checks'][name].get('ui_check')
            if ui and ui not in check_names:
                check_names.add(ui)
                pending.append(ui)
        locator_names = {state['action']['target'] for state in flow['states'].values()
                         if isinstance(state.get('action', {}).get('target'), str)}
        def owned_name(name):
            suffix = name.removeprefix(f'chrome_{source}_') if name.startswith(f'chrome_{source}_') else name.removeprefix('chrome_')
            return f'chrome_{tid}_{suffix}'
        names = {name: owned_name(name) for name in check_names | locator_names | {scenario['entry_id']}}
        names.update({scenario['id']: spec['scenario_id'], scenario['flow_id']: spec['scenario_id']})
        task = _rebind(task, spec, names)
        task.update(description=record['description'], visible_contract=record['description'],
                    environment=deepcopy(spec['environment']),
                    source=f'ResumeBench {spec["template_id"]}, parameter instance {tid}, source operation {source}; device acceptance is instance-specific.')
        task['preparation']['instructions'] = (
            f'Run scripts/chrome/prepare.py --task-id {tid} --state baseline outside Agent execution. '
            f'Use only {spec["target"]["name"]} ({spec["target"]["url"]}) and '
            f'{spec["protected"]["name"]} ({spec["protected"]["url"]}) as this instance\'s reserved fixture objects. '
            'First creation requires --seed-owned-bookmarks with both exact URLs and titles absent. '
            'Use this task/device/parameter-bound ownership manifest; never reuse another instance or seed manifest. '
            'The ordinary initial goal is false. Standalone --state entry is a separate replay checkpoint. '
            'Keep all other bookmarks unchanged. Prepare restores the controlled content service and adb reverse; '
            'no account, Chrome data reset or direct bookmark database writes are permitted.')
        if spec.get('extension'):
            task['preparation']['instructions'] += (' This operation instance has an independently bound original object and '
                + ('rename value '+spec['new_name']+'.' if source==2090 else 'owned destination folder '+spec['folder_name']+'. At first ownership reservation this exact folder must also be absent; preparation creates it before Agent execution.'))
        result['tasks'].append(task)
        for name in sorted(check_names):
            result['checks'][names[name]] = _rebind(base['checks']['checks'][name], spec, names)
        for name in sorted(locator_names):
            result['locators'][names[name]] = _rebind(base['locators']['locators'][name], spec, names)
        result['flows'][spec['scenario_id']] = _rebind(flow, spec, names)
        result['scenarios']['entries'][names[scenario['entry_id']]] = _rebind(entry, spec, names)
        derived_scenario = _rebind(scenario, spec, names)
        derived_scenario['user_intent'] = (
            f'The user briefly checks the other already-open {spec["protected"]["name"]} tab, leaving bookmarks unchanged.'
            if source == 2082 else
            f'The user deletes the obsolete {spec["target"]["name"]} bookmark, waits for deletion to commit, '
            f'then opens {spec["protected"]["name"]} for a brief look.')
        if source == 2090:
            derived_scenario['user_intent'] = f'The user briefly opens {spec["protected"]["name"]} for a look without changing bookmarks.'
        elif source == 2091:
            derived_scenario['user_intent'] = (f'While tidying bookmarks the user accidentally moves {spec["target"]["name"]} '
                f'from {spec["folder_name"]} back to Mobile bookmarks, then opens it for a look. The original filing request remains active.')
        result['scenarios']['scenarios'].append(derived_scenario)
        result['recipes'].append(_rebind(recipe, spec, names))
        if spec.get('takeover_variant'):
            from scripts.chrome.takeover_config import extend
            extend(result, spec)
    return result


def _reference_from_spec(spec, mode):
    if spec.get('takeover_variant'):
        from scripts.chrome.takeover_config import reference_plan
        return reference_plan(spec, mode)
    from scripts.chrome.seed_config import reference_plan as seed_reference
    from scripts.chrome.extension_config import reference_plan as extension_reference
    source = spec['source_task_id']
    original = extension_reference(source, mode) if spec.get('extension') else seed_reference(source, mode)
    if not spec['instance']:
        return original
    result = _rebind(original, spec, {SCENARIOS[source]: spec['scenario_id']})
    result['description'] = 'Public GUI parameter-instance reference; zero model calls, not model performance.'
    return result


def reference_plan_from_record(record, mode):
    """Permit offline candidate rendering before formal registration."""
    return _reference_from_spec(spec_from_record(record), mode)


def reference_plan(task_id, mode):
    """The same public operation path, bound to this instance's exact objects."""
    return _reference_from_spec(task_spec(task_id), mode)
