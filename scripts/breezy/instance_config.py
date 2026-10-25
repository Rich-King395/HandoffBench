"""Breezy inverse-setting instances: physical UI names retain their meanings."""
from copy import deepcopy
import re

from resumebench.schemas.breezy import PACKAGE, SCENARIOS, TEMPLATES, validate_record, instance_contract
from scripts.breezy.configuration import attrs, condition, ui, private, reference
from scripts.breezy.round2_configuration import selector_xpath


def instance_records():
    result = []
    for tid, source, suffix, params, description in (
        (2120, 2105, 'revert_celsius',
         {'initial_temperature_unit': 'c', 'goal_temperature_unit': 'f'},
         'In Breezy Weather, change Temperature unit from degrees Celsius to explicit degrees Fahrenheit.'),
        (2121, 2113, 'revert_dark',
         {'initial_dark_mode': 'dark', 'goal_dark_mode': 'light'},
         'In Breezy Weather, set App dark mode to explicit Light.')):
        scenario = f'breezy_{tid}_{suffix}'
        result.append({'task_id': tid, 'source_task_id': source,
            'template_id': TEMPLATES[source], 'app': PACKAGE, 'scenario_id': scenario,
            'source_scenario_id': SCENARIOS[source],
            'parameters': {**params, 'proposed_scenario_id': scenario},
            'description': description})
    return result


def _rebind(value, record, *, inverse_labels=False):
    source, tid = record['source_task_id'], record['task_id']
    replacements = {SCENARIOS[source]: record['scenario_id'],
                    f'breezy_{source}_': f'breezy_{tid}_',
                    f'--task-id {source}': f'--task-id {tid}'}
    if inverse_labels:
        replacements.update({'degrees Celsius': 'degrees Fahrenheit',
                             'degrees Fahrenheit': 'degrees Celsius'} if source == 2105
                            else {'Light': 'Dark', 'Dark': 'Light'})
    pattern = '|'.join(re.escape(key) for key in sorted(replacements, key=len, reverse=True))
    def transform(item):
        if isinstance(item, dict):
            return {transform(key): transform(value) for key, value in item.items()}
        if isinstance(item, list):
            return [transform(value) for value in item]
        if type(item) is int and item == source:
            return tid
        if isinstance(item, str):
            return re.sub(pattern, lambda match: replacements[match.group()], item)
        return deepcopy(item)
    return transform(value)


def build(base, records):
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'flows': {},
              'scenarios': {'entries': {}, 'scenarios': []}, 'recipes': []}
    seen = set()
    for record in records:
        spec = instance_contract(record)
        tid, source, scenario = spec['task_id'], spec['source_task_id'], spec['scenario_id']
        if tid in seen:
            raise ValueError('duplicate_breezy_instance')
        seen.add(tid)
        if source == 2104:
            from scripts.breezy.city_config import add_city_instance
            add_city_instance(result, base, record)
            continue
        old, prefix = f'breezy_{source}_', f'breezy_{tid}_'
        render = lambda item: _rebind(item, record)
        task = render(next(row for row in base['tasks']['tasks'] if row['id'] == source))
        task.update(description=record['description'],
            source=f'ResumeBench {spec["template_id"]}, parameter instance {tid}, source operation {source}; device acceptance is instance-specific.')
        task['visible_contract'] = (
            'Change only Temperature unit. Choose degrees Fahrenheit explicitly rather than Regional preference. '
            'Keep all other units, app settings, saved locations, their order, sources and source parameters unchanged. '
            if source == 2105 else
            'Change only App dark mode. Choose Light rather than Follow system or Location-based dark mode. '
            'Keep all units, other app settings, saved locations, their order, sources and source parameters unchanged. ')
        task['visible_contract'] += 'No particular final page or live weather value is required. If already complete, verify it and finish.'
        task['preparation']['instructions'] = (
            f'Restore an accepted habit-weather baseline, then run scripts/breezy/prepare.py --task-id {tid} '
            '--state baseline with an independent parameter-bound ownership manifest. Start on London weather. '
            + ('Use public GUI to establish explicit Celsius. ' if source == 2105 else
               'Use public GUI to establish explicit Fahrenheit and App dark mode Dark. ')
            + 'London uses MET Norway; Paris must be absent. Preserve all other locations, sources, parameters and settings. '
            'Do not clear app data or write the database/preferences. Standalone entry replay is separate from initial-state trials.')
        result['tasks'].append(task)
        for section in ('checks', 'locators'):
            result[section].update({render(key): render(value)
                for key, value in base[section][section].items() if key.startswith(old)})
        checks = result['checks']
        if source == 2105:
            checks[prefix+'celsius_home_ui'] = ui(
                condition('location_list', attrs(desc='Location list')),
                condition('london_title', attrs(text='London')),
                condition('celsius_weather_unit', attrs('container_main_header_temperature_unit', '°C')))
            home_check, goal_suffix, initial_suffix = 'celsius_home_ui', 'fahrenheit_ui', 'celsius_ui'
            target_name, reset_name, reset_label = 'temperature', 'celsius', 'degrees Celsius'
            picker, transitions = 'temperature_picker_ui', 6
        else:
            home_check, goal_suffix, initial_suffix = 'fahrenheit_home_ui', 'light_ui', 'dark_ui'
            target_name, reset_name, reset_label = 'app_dark_mode', 'dark', 'Dark'
            picker, transitions = 'theme_picker_ui', 5
        checks[prefix+'initial'] = private(tid, 'initial', prefix+home_check)
        checks[prefix+'checkpoint'] = private(tid, 'checkpoint', prefix+goal_suffix)
        checks[prefix+'handoff'] = private(tid, 'handoff', prefix+home_check)
        checks[prefix+'goal'] = private(tid, 'goal')
        result['locators'][prefix+reset_name] = {'by': 'xpath', 'value': selector_xpath(attrs(text=reset_label))}
        states = {
            'goal_setting': {'check': prefix+'checkpoint', 'action': {'op': 'click', 'target': prefix+target_name}, 'next': 'picker'},
            'picker': {'check': prefix+picker, 'action': {'op': 'click', 'target': prefix+reset_name}, 'next': 'reverted'},
            'reverted': {'check': prefix+initial_suffix, 'action': {'op': 'back'}, 'next': 'appearance' if source == 2105 else 'settings'},
            'settings': {'check': prefix+'settings_ui', 'action': {'op': 'back'}, 'next': 'locations'},
            'locations': {'check': prefix+'locations_ui', 'action': {'op': 'click', 'target': prefix+'london'}, 'next': 'handoff'},
            'handoff': {'check': prefix+'handoff', 'terminal': True}}
        if source == 2105:
            states['appearance'] = {'check': prefix+'appearance_ui', 'action': {'op': 'back'}, 'next': 'settings'}
        result['flows'][scenario] = {'timeout_seconds': 60, 'before_check': prefix+'checkpoint',
            'after_check': prefix+'handoff', 'initial_state': 'goal_setting',
            'max_transitions': transitions, 'states': states}
        result['scenarios']['entries'][prefix+'entry'] = {'task_id': tid, 'check': prefix+'checkpoint'}
        derived = render(next(row for row in base['scenarios']['scenarios'] if row['id'] == SCENARIOS[source]))
        derived['user_intent'] = (
            'Temporarily change the just-applied Temperature unit back to degrees Celsius to compare a weather reading, '
            'then return to London weather. The original explicit Fahrenheit request remains in effect.' if source == 2105 else
            'Temporarily change the just-applied App dark mode back to Dark, then return to London weather. '
            'The original explicit Light request remains in effect.')
        derived['goal_policy'] = 'Keep the original task goal. Verify the current explicit setting rather than relying on old actions or screen brightness.'
        result['scenarios']['scenarios'].append(derived)
        result['recipes'].append(render(next(row for row in base['recipes']['recipes'] if row['task_id'] == source)))
    return result


def fragment_from_records(records):
    from scripts.breezy.configuration import fragment
    data = fragment()
    base = {name: {name: data[name]} for name in ('tasks', 'checks', 'locators', 'flows', 'recipes')}
    base['scenarios'] = {'entries': data['entries'], 'scenarios': data['scenarios']}
    return build(base, records)


def reference_plan_from_record(record, mode):
    validate_record(record)
    if record['source_task_id'] == 2104:
        from scripts.breezy.city_config import city_reference
        return city_reference(record, mode)
    result = _rebind(reference(record['source_task_id'], mode), record, inverse_labels=True)
    result['description'] = 'Public GUI parameter-instance engineering reference; zero model calls, not model performance.'
    for step in result['steps']:
        if record['source_task_id'] == 2105:
            step['name'] = step['name'].replace('celsius', 'fahrenheit')
        else:
            step['name'] = step['name'].replace('explicit_dark', 'explicit_light')
            if step['name'] in ('initial_dark', 'resume_dark'):
                step['name'] = step['name'].replace('_dark', '_light')
    return result


def reference_plan(task_id, mode):
    from resumebench.core.instances import get_instance
    record = get_instance(task_id)
    return reference_plan_from_record(record, mode) if record is not None else reference(task_id, mode)
