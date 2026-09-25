"""Render ReadEra membership instances with exact material and format bindings."""
from copy import deepcopy
import re

from resumebench.schemas.readera import contract, spec_from_record, SCENARIOS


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
        seed = contract(spec['source_task_id'])
        # One substitution pass is essential when target/protected exchange roles.
        replacements = {seed[role]['title']: spec[role]['title'] for role in ('target', 'protected')}
        return re.sub('|'.join(re.escape(key) for key in replacements),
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
            raise ValueError('duplicate_readera_instance')
        seen.add(tid)
        task = next(row for row in base['tasks']['tasks'] if row['id'] == source)
        scenario = next(row for row in base['scenarios']['scenarios'] if row['id'] == SCENARIOS[source])
        recipe = next(row for row in base['recipes']['recipes'] if row['task_id'] == source)
        entry = base['scenarios']['entries'][scenario['entry_id']]
        flow = base['flows']['flows'][scenario['flow_id']]
        source_prefix, prefix = f'readera_{source}_', f'readera_{tid}_'
        check_names = {name for name in base['checks']['checks'] if name.startswith(source_prefix)}
        locator_names = {name for name in base['locators']['locators'] if name.startswith(source_prefix)}
        names = {name: prefix + name.removeprefix(source_prefix)
                 for name in check_names | locator_names | {scenario['entry_id']}}
        names.update({scenario['id']: spec['scenario_id'], scenario['flow_id']: spec['scenario_id']})
        task = _rebind(task, spec, names)
        task.update(description=record['description'],
                    source=f'ResumeBench {spec["template_id"]}, parameter instance {tid}, source operation {source}; device acceptance is instance-specific.')
        initial_memberships = (
            'Both books initially remain favorited, with neither marked To Read or Have read; '
            if source == 2106 else
            f'Target {spec["target"]["title"]} is neither Have read nor To Read and is not favorited; '
            if source == 2107 else
            f'Target {spec["target"]["title"]} is neither favorited nor To Read; ')
        task['preparation']['instructions'] = (
            f'Restore an accepted reading-translation baseline, then run scripts/readera/prepare.py --task-id {tid} '
            'with an independent task ownership manifest. Reuse the two exact original imported materials; '
            'do not import copies or create document rows. '
            + initial_memberships +
            f'protected {spec["protected"]["title"]} is already favorited and is the only Reading Now book. '
            'Both books remain in Books & documents. Keep document bytes, other memberships and collections intact. '
            'Android networking stays disabled. Standalone entry replay is reported separately from initial-state trials.')
        result['tasks'].append(task)
        for name in sorted(check_names):
            result['checks'][names[name]] = _rebind(base['checks']['checks'][name], spec, names)
        for name in sorted(locator_names):
            result['locators'][names[name]] = _rebind(base['locators']['locators'][name], spec, names)
        if source in (2098, 2107):
            # Loaded reader guards follow the protected material format, while
            # the source operation and takeover behavior stay the same.
            reader_source = 2107 if spec['protected']['format'] == 'PDF' else 2098
            result['checks'][prefix + 'hidden_controls'] = deepcopy(
                base['checks']['checks'][f'readera_{reader_source}_hidden_controls'])
        result['flows'][spec['scenario_id']] = _rebind(flow, spec, names)
        result['scenarios']['entries'][names[scenario['entry_id']]] = _rebind(entry, spec, names)
        derived = _rebind(scenario, spec, names)
        if source in (2098, 2107):
            derived['user_intent'] = (
                f'Briefly read the protected {spec["protected"]["title"]}, then return control on its reading page without changing book memberships.')
        elif source == 2106:
            derived['user_intent'] = (
                f'While looking over the book list, accidentally tap the {spec["target"]["title"]} star and put it back in Favorites; leave the same list open.')
        else:
            derived['user_intent'] = (
                f'Add the requested {spec["target"]["title"]} to To Read, leaving Books & documents open and all other memberships unchanged.')
        if source == 2106:
            derived['goal_policy'] = (
                f'Retain the original request to remove {spec["target"]["title"]} from Favorites. '
                'Recheck the current target star after control returns; do not trust the earlier removal in action history.')
        elif source == 2107:
            derived['goal_policy'] = (
                f'Retain the original request to mark {spec["target"]["title"]} Have read. '
                f'Leave the protected {spec["protected"]["title"]}, identify the requested book in the library and finish its reading-list change.')
        result['scenarios']['scenarios'].append(derived)
        result['recipes'].append(_rebind(recipe, spec, names))
    return result


def fragment_from_records(records):
    from scripts.readera.configuration import fragment
    data = fragment()
    base = {name: {name: data[name]} for name in ('tasks', 'checks', 'locators', 'flows', 'recipes')}
    base['scenarios'] = {'entries': data['entries'], 'scenarios': data['scenarios']}
    return build(base, records)


def reference_plan_from_record(record, mode):
    from scripts.readera.configuration import reference
    spec = spec_from_record(record)
    source = spec['source_task_id']
    result = _rebind(reference(source, mode), spec, {SCENARIOS[source]: spec['scenario_id']})
    for step in result['steps']:
        if step['name'] in ('exit_protected_weekend_reading', 'exit_protected_pdf_reading'):
            step['name'] = 'exit_protected_reading'
    result['description'] = 'Public GUI parameter-instance engineering reference; zero model calls, not model performance.'
    return result


def reference_plan(task_id, mode):
    from resumebench.core.instances import get_instance
    from scripts.readera.configuration import reference
    record = get_instance(task_id)
    return reference_plan_from_record(record, mode) if record is not None else reference(task_id, mode)
