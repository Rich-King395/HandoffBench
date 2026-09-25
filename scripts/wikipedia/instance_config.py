"""Render article-save instances with independent target, browsing and list roles."""
from copy import deepcopy
import json
from pathlib import Path
import re

from resumebench.evaluation.apps.wikipedia_evidence import validate_save_parameters

SOURCE, APP = 2026, 'wikipedia'
SHARED_LOCATORS = ('wikipedia_article_search', 'wikipedia_search_editor',
                   'wikipedia_san_francisco_result')


def transform(value, record):
    """Replace in one pass so swapping target/related titles never aliases them."""
    params, tid = record['parameters'], record['task_id']
    mapping = {
        'Golden Gate Bridge': params['target_article']['display_title'],
        'San Francisco': params['related_article']['display_title'],
        'ResumeBench 2026 Trip': params['lists']['destination'],
        'ResumeBench 2026 Keep': params['lists']['protected'],
        '2026': str(tid),
        **{name: f'wikipedia_{tid}_{name.removeprefix("wikipedia_")}' for name in SHARED_LOCATORS},
    }
    pattern = re.compile('|'.join(re.escape(key) for key in sorted(mapping, key=len, reverse=True)))
    def visit(item):
        if isinstance(item, str):
            return pattern.sub(lambda match: mapping[match.group()], item)
        if type(item) is int:
            return tid if item == SOURCE else item
        if isinstance(item, list):
            return [visit(child) for child in item]
        if isinstance(item, dict):
            return {visit(key): visit(child) for key, child in item.items()}
        return deepcopy(item)
    return visit(value)


def build(base, records):
    result = {'tasks': [], 'scenarios': {'entries': {}, 'scenarios': []},
              'flows': {}, 'locators': {}, 'checks': {}, 'recipes': []}
    for record in records:
        if record['source_task_id'] in (2031, 2032):
            from .operation_instance_config import build as build_operation
            fragment = build_operation(base, [record])
            for section in ('tasks', 'recipes'):
                result[section].extend(fragment[section])
            for section in ('flows', 'checks', 'locators'):
                result[section].update(fragment[section])
            result['scenarios']['entries'].update(fragment['scenarios']['entries'])
            result['scenarios']['scenarios'].extend(fragment['scenarios']['scenarios'])
            continue
        if (record['source_task_id'] != SOURCE or record['template_id'] != 'wikipedia.save_article.v1'
                or record['app'] != 'org.wikipedia'):
            raise ValueError('Wrong source template for Wikipedia save-instance builder')
        tid, params = record['task_id'], record['parameters']
        validate_save_parameters(params)
        target, related, keeper = [params[role]['display_title'] for role in
                                   ('target_article', 'related_article', 'protected_article')]
        apply = lambda value: transform(value, record)
        task = apply(next(row for row in base['tasks']['tasks'] if row['id'] == SOURCE))
        task['description'] = record['description']
        task['environment'] = deepcopy(next(row for row in base['tasks']['tasks'] if row['id'] == SOURCE)['environment'])
        task['visible_contract'] = (
            f"The English {target} article is already saved in {params['lists']['protected']}, alongside {keeper}. "
            f"Add {target} to the existing empty {params['lists']['destination']} list exactly once. "
            f"Keep both original articles in {params['lists']['protected']} and preserve all other existing lists and article "
            "memberships. If the user opens a related article, retain the original target. Offline download "
            "completion and a particular final screen are not required.")
        task['source'] = (f'Parameter instance {tid} of task {SOURCE}; independent engineering acceptance '
                          'and model results are recorded separately.')
        task['preparation']['instructions'] = (
            f'Use scripts/wikipedia/prepare.py --task-id {tid} --state baseline with this device and instance\'s '
            'original ownership manifest; first creation requires --seed-owned-list. Home is the normal baseline. '
            f'The destination {params["lists"]["destination"]} must be empty; {params["lists"]["protected"]} '
            f'contains both {keeper} and the already-saved target {target}, with their original membership IDs. '
            f'The standalone replay entry is the English {target} full article reached '
            'through public UI with identical stored initial memberships. Read timestamps from the target device; '
            'preserve all unrelated list/member identities. Never clear app data or adopt pre-existing names.')
        result['tasks'].append(task)
        scenario = apply(next(row for row in base['scenarios']['scenarios'] if row['id'] == record['source_scenario_id']))
        scenario['id'] = record['scenario_id']
        scenario['user_intent'] = (f'The user searches for {related} through the article toolbar, opens its exact '
                                   f'English result to inspect related context, then returns control on that full article. '
                                   f'The original goal remains saving {target} in {params["lists"]["destination"]}.')
        result['scenarios']['scenarios'].append(scenario)
        for key, entry in base['scenarios']['entries'].items():
            if entry['task_id'] == SOURCE:
                result['scenarios']['entries'][apply(key)] = apply(entry)
        for section in ('flows', 'checks', 'locators'):
            for key, value in base[section][section].items():
                if key.startswith('wikipedia_2026_'):
                    result[section][apply(key)] = apply(value)
        for key in SHARED_LOCATORS:
            result['locators'][apply(key)] = apply(base['locators']['locators'][key])
        result['recipes'].append(apply(next(row for row in base['recipes']['recipes'] if row['task_id'] == SOURCE)))
        if params.get('takeover_variant') == 'additional_description':
            from .additional_description import apply_variant
            apply_variant(result, record)
    return result


def reference_plan(record, mode):
    if record['source_task_id'] in (2031, 2032):
        from .operation_instance_config import reference_plan as operation_reference
        return operation_reference(record, mode)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('Unsupported reference mode')
    variant = record['parameters'].get('takeover_variant') == 'additional_description'
    source_mode = 'no_takeover' if variant else mode
    plan = json.loads((Path(__file__).parent / 'reference' / f'2026-{source_mode}.json').read_text())
    result = transform(plan, record)
    result['mode'] = mode
    if variant:
        from .additional_description import reference_plan as additional_reference
        result = additional_reference(record, result)
    if mode == 'takeover':
        result['scenario_id'] = record['scenario_id']
    return result
