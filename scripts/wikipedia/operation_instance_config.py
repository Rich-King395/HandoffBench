"""Parameterize existing metadata and collection-deletion templates."""
from copy import deepcopy
import json
from pathlib import Path
import re
from resumebench.evaluation.apps.wikipedia_evidence import validate_operation_parameters


def transform(value, record):
    source, tid, p = record['source_task_id'], record['task_id'], record['parameters']
    validate_operation_parameters(p, source)
    mapping = {str(source): str(tid),
               f'ResumeBench {source} Keep': p['lists']['protected'],
               f'ResumeBench {source} ' + ('Trip Draft' if source == 2031 else 'Old Trip'): p['lists']['source']}
    if source == 2031:
        mapping.update({'Draft itinerary.': p['initial_description'],
                        'ResumeBench 2031 Autumn Trip': p['goal_title'],
                        'Autumn travel reading for the family.': p['goal_description']})
    pattern = re.compile('|'.join(re.escape(k) for k in sorted(mapping, key=len, reverse=True)))
    def visit(item):
        if isinstance(item, str):
            return pattern.sub(lambda m: mapping[m.group()], item)
        if type(item) is int:
            return tid if item == source else item
        if isinstance(item, list):
            return [visit(v) for v in item]
        if isinstance(item, dict):
            return {visit(k): visit(v) for k, v in item.items()}
        return deepcopy(item)
    return visit(value)


def build(base, records):
    result = {'tasks': [], 'scenarios': {'entries': {}, 'scenarios': []},
              'flows': {}, 'locators': {}, 'checks': {}, 'recipes': []}
    for record in records:
        source, tid = record['source_task_id'], record['task_id']
        if (source not in (2031, 2032) or record['template_id'] != f'task_{source}.v1'
                or record['app'] != 'org.wikipedia'):
            raise ValueError('Wrong Wikipedia operation template')
        apply = lambda value: transform(value, record)
        original = next(r for r in base['tasks']['tasks'] if r['id'] == source)
        task = apply(original)
        task['environment'] = deepcopy(original['environment'])
        task['description'] = record['description']
        task['source'] = f'Parameter instance {tid} of task {source}; engineering acceptance and model results are separate.'
        task['preparation']['instructions'] = (
            f'Use scripts/wikipedia/prepare.py --task-id {tid} --state baseline with this instance original ownership manifest; '
            'first creation requires --seed-owned-list. Read timestamps from the target device. '
            'Open the owned source collection as the normal initial page. Preserve every unrelated collection and membership ID; '
            'never clear App data or adopt a pre-existing collection with a matching title. '
            'Standalone entry uses its edit dialog or named delete confirmation, with stored business data unchanged.')
        result['tasks'].append(task)
        scenario = apply(next(r for r in base['scenarios']['scenarios'] if r['id'] == record['source_scenario_id']))
        scenario['id'] = record['scenario_id']
        result['scenarios']['scenarios'].append(scenario)
        for key, value in base['scenarios']['entries'].items():
            if value['task_id'] == source:
                result['scenarios']['entries'][apply(key)] = apply(value)
        for section in ('flows', 'locators', 'checks'):
            for key, value in base[section][section].items():
                if key.startswith(f'wikipedia_{source}_'):
                    result[section][apply(key)] = apply(value)
        result['recipes'].append(apply(next(r for r in base['recipes']['recipes'] if r['task_id'] == source)))
    return result


def reference_plan(record, mode):
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('Unsupported reference mode')
    plan = json.loads((Path(__file__).parent / 'reference' / f"{record['source_task_id']}-{mode}.json").read_text())
    result = transform(plan, record)
    if mode == 'takeover':
        result['scenario_id'] = record['scenario_id']
    return result
