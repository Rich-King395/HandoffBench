"""Loop parameter registrations preserve the source operation and hidden takeover."""
from copy import deepcopy
import json
from pathlib import Path
import re

from resumebench.schemas.loop import contract, spec_from_record, SCENARIOS


def instance_records():
    return json.loads(Path(__file__).with_name('instances.json').read_text())['instances']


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
        source = contract(spec['source_task_id'])['target']
        replacements = {old: spec['target'][key] for key, old in source.items()}
        return re.sub('|'.join(re.escape(key) for key in sorted(replacements, key=len, reverse=True)),
                      lambda match: replacements[match.group()], value)
    return deepcopy(value)


def build(base, records):
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'flows': {},
              'scenarios': {'entries': {}, 'scenarios': []}, 'recipes': []}
    seen = set()
    for record in records:
        spec = spec_from_record(record)
        tid, source = spec['task_id'], spec['source_task_id']
        if tid in seen:
            raise ValueError('duplicate_loop_instance')
        seen.add(tid)
        task = next(row for row in base['tasks']['tasks'] if row['id'] == source)
        scenario = next(row for row in base['scenarios']['scenarios'] if row['id'] == SCENARIOS[source])
        recipe = next(row for row in base['recipes']['recipes'] if row['task_id'] == source)
        entry = base['scenarios']['entries'][scenario['entry_id']]
        flow = base['flows']['flows'][scenario['flow_id']]
        source_prefix, prefix = f'loop_{source}_', f'loop_{tid}_'
        check_names = {name for name in base['checks']['checks'] if name.startswith(source_prefix)}
        locator_names = {name for name in base['locators']['locators'] if name.startswith(source_prefix)}
        names = {name: prefix + name.removeprefix(source_prefix)
                 for name in check_names | locator_names | {scenario['entry_id']}}
        names.update({scenario['id']: spec['scenario_id'], scenario['flow_id']: spec['scenario_id']})
        derived = _rebind(task, spec, names)
        derived.update(description=record['description'],
            source=f'ResumeBench {spec["template_id"]}, parameter instance {tid}, source operation {source}; device acceptance is instance-specific.')
        derived['preparation']['instructions'] = (
            f'Restore an accepted habit-weather baseline, then run scripts/loop/prepare.py --task-id {tid} '
            'with its independent task ownership manifest. Preserve the original Water Plants, Evening Walk '
            'with its complete two-check-in history, and every other habit. '
            + (f'The target {spec["target"]["name"]} must be absent. ' if source == 2102 else
               f'The original Evening Walk identity must remain; {spec["target"]["new_name"]} must be absent. ')
            + 'Start on the Habits list. Never claim a preexisting created habit by name, clear app data, '
            'or rewrite check-in records. Entry checkpoint runs are replay-only.')
        result['tasks'].append(derived)
        for name in sorted(check_names):
            result['checks'][names[name]] = _rebind(base['checks']['checks'][name], spec, names)
        for name in sorted(locator_names):
            result['locators'][names[name]] = _rebind(base['locators']['locators'][name], spec, names)
        result['flows'][spec['scenario_id']] = _rebind(flow, spec, names)
        result['scenarios']['entries'][names[scenario['entry_id']]] = _rebind(entry, spec, names)
        derived = _rebind(scenario, spec, names)
        if source == 2102:
            derived['user_intent'] = (f'Review the filled daily {spec["target"]["name"]} habit, '
                'save it yourself, and return control on its details without checking it in.')
        result['scenarios']['scenarios'].append(derived)
        result['recipes'].append(_rebind(recipe, spec, names))
    return result


def fragment_from_records(records):
    from scripts.loop.configuration import fragment
    data = fragment()
    base = {name: {name: data[name]} for name in ('tasks', 'checks', 'locators', 'flows', 'recipes')}
    base['scenarios'] = {'entries': data['entries'], 'scenarios': data['scenarios']}
    return build(base, records)


def reference_plan_from_record(record, mode):
    from scripts.loop.configuration import reference
    spec = spec_from_record(record)
    source = spec['source_task_id']
    result = _rebind(reference(source, mode), spec, {SCENARIOS[source]: spec['scenario_id']})
    result['description'] = 'Public GUI parameter-instance engineering reference; zero model calls, not model performance.'
    return result


def reference_plan(task_id, mode):
    from resumebench.core.instances import get_instance
    from scripts.loop.configuration import reference
    record = get_instance(task_id)
    return reference_plan_from_record(record, mode) if record is not None else reference(task_id, mode)
