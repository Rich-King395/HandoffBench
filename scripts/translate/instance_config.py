"""Render exact offline phrase instances without changing the seed operations."""
from copy import deepcopy
import re

from resumebench.schemas.translate import (
    PACKAGE, TARGET, TEMPLATES, SCENARIOS, contract, validate_record,
)
from scripts.translate.configuration import reference as seed_reference


def instance_records():
    """The reviewed batch with exact outputs calibrated on the pinned offline app."""
    records = []
    for tid, source, text, translated in (
            (2116, 2100, 'The bus is late.', 'El autobús llega tarde.'),
            (2117, 2101, 'The shop is open.', 'La tienda está abierta.'),
            (2132, 2108, 'The bus is late.', 'El autobús llega tarde.'),
            (2133, 2109, 'The shop is open.', 'La tienda está abierta.')):
        scenario = SCENARIOS[source].replace(str(source), str(tid), 1)
        operation = {
            2100: f'translate "{text}" from English to Spanish offline and save the translation once in Saved.',
            2101: f'remove the English-to-Spanish saved phrase "{text}" from Saved.',
            2108: f'find the saved English-to-Spanish phrase "{text}" and copy its Spanish translation "{translated}" to the system clipboard.',
            2109: f'delete only the English-to-Spanish phrase "{text}" from local translation History. Keep this same phrase in Saved.',
        }[source]
        records.append({'task_id': tid, 'source_task_id': source, 'template_id': TEMPLATES[source],
                        'app': PACKAGE, 'scenario_id': scenario,
                        'source_scenario_id': SCENARIOS[source],
                        'parameters': {'source_text': text, 'translated_text': translated,
                                       'proposed_scenario_id': scenario},
                        'description': 'In Google Translate, '+operation})
    return records


def _render(value, record):
    source, tid = record['source_task_id'], record['task_id']
    params = record['parameters']
    replacements = {SCENARIOS[source]: record['scenario_id'],
                    f'translate_{source}_': f'translate_{tid}_',
                    f'--task-id {source}': f'--task-id {tid}',
                    TARGET['input']: params['source_text'],
                    TARGET['output']: params['translated_text'],
                    'requested train phrase': 'requested phrase',
                    'the train phrase': 'the requested phrase',
                    'the train translation': 'the requested Spanish translation',
                    'the train and window phrases': 'the target and window phrases'}
    pattern = '|'.join(re.escape(key) for key in sorted(replacements, key=len, reverse=True))
    def transform(item):
        if isinstance(item, dict):
            return {transform(key): transform(value) for key, value in item.items()}
        if isinstance(item, list):
            return [transform(value) for value in item]
        if type(item) is int and item == source:
            return tid
        if isinstance(item, str):
            return re.sub(pattern, lambda match: replacements[match.group(0)], item)
        return deepcopy(item)
    return transform(value)


def build(base, records):
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'flows': {},
              'scenarios': {'entries': {}, 'scenarios': []}, 'recipes': []}
    seen = set()
    for record in records:
        validate_record(record)
        tid, source = record['task_id'], record['source_task_id']
        if tid in seen:
            raise ValueError('duplicate_translate_instance')
        seen.add(tid)
        prefix = f'translate_{source}_'
        render = lambda item: _render(item, record)
        task = render(next(row for row in base['tasks']['tasks'] if row['id'] == source))
        task.update(description=record['description'],
                    source=f'ResumeBench {record["template_id"]}, parameter instance {tid}, source operation {source}; device acceptance is instance-specific.')
        task['preparation']['instructions'] += (
            ' Use this instance task ID and parameter-bound ownership manifest; never reuse a seed or another instance manifest.')
        result['tasks'].append(task)
        for section in ('checks', 'locators', 'flows'):
            result[section].update({render(key): render(value)
                for key, value in base[section][section].items() if key.startswith(prefix)})
        result['scenarios']['entries'][f'translate_{tid}_entry'] = render(base['scenarios']['entries'][prefix+'entry'])
        result['scenarios']['scenarios'].append(render(next(row for row in base['scenarios']['scenarios']
                                                            if row['id'] == SCENARIOS[source])))
        result['recipes'].append(render(next(row for row in base['recipes']['recipes'] if row['task_id'] == source)))
    return result


def reference_plan_from_record(record, mode):
    validate_record(record)
    return _render(seed_reference(record['source_task_id'], mode), record)


def reference_plan(task_id, mode):
    from resumebench.core.instances import get_instance
    record = get_instance(task_id)
    if record is None:
        contract(task_id)
        return seed_reference(task_id, mode)
    return reference_plan_from_record(record, mode)
