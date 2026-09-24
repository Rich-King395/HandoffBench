"""Explicit Amazon parameter instances, preserving the measured source templates.

These records are parameter instances, not device acceptance. Every cloned
selector/check has an instance namespace; product identity remains exact.
"""
from copy import deepcopy
import json
from pathlib import Path
import re

from resumebench.core.instances import get_instance, source_task_id
from scripts.amazon.contract import TAJA_COLOR_QUERY, TAJA_TITLE

PACKAGE = 'com.amazon.mShop.android.shopping'
TEMPLATES = {2055: 'amazon.search_sort.v1', 2058: 'amazon.search_brand_filter.v1',
             2059: 'amazon.product_color.v1'}
SCENARIOS = {2055: 'revert_sort', 2058: 'compare_five_star', 2059: 'compare_black'}


def _record(tid, source, scenario, parameters, description):
    scenario_id = f'amazon_{tid}_{scenario}'
    return {'task_id': tid, 'source_task_id': source, 'template_id': TEMPLATES[source],
            'app': PACKAGE, 'scenario_id': scenario_id,
            'source_scenario_id': f'amazon_{source}_{SCENARIOS[source]}',
            'parameters': {**parameters, 'proposed_scenario_id': scenario_id},
            'description': description}


INSTANCE_RECORDS = (
    _record(2062, 2055, 'revert_sort',
            {'query': 'water bottle', 'expected_sort': 'price-asc-rank', 'takeover_sort': 'relevanceblender'},
            'In Amazon Shopping, search for water bottle, set the sorting to Price: Low to High, and leave the search result list open with the filter panel closed. Do not sign in or add anything to the cart.'),
    _record(2063, 2055, 'revert_sort',
            {'query': 'notebook', 'expected_sort': 'price-desc-rank', 'takeover_sort': 'relevanceblender'},
            'In Amazon Shopping, search for notebook, set the sorting to Price: High to Low, and leave the search result list open with the filter panel closed. Do not sign in or add anything to the cart.'),
    _record(2064, 2058, 'compare_mead',
            {'query': 'notebook', 'expected_brand': 'Five Star', 'takeover_brand': 'Mead'},
            'In Amazon Shopping, search for notebook and filter the results to the Five Star brand only. Close the filter panel and leave the search result list open. Do not sign in or add anything to the cart.'),
    _record(2065, 2059, 'compare_pink',
            {'query': TAJA_COLOR_QUERY, 'product_title': TAJA_TITLE,
             'expected_color': 'C-Black', 'takeover_color': 'B-Pink'},
            'In Amazon Shopping, search for "Taja notebook" and open the Taja Lined Spiral Notebook for Work, 5.7 by 7.9 inches, College Ruled, 140 Pages. Select the C-Black color and leave its product detail page open. Do not sign in or add anything to the cart.'),
)


def validate_record(record):
    fields = {'task_id', 'source_task_id', 'template_id', 'app', 'scenario_id',
              'source_scenario_id', 'parameters', 'description'}
    if (not isinstance(record, dict) or set(record) != fields
            or type(record.get('task_id')) is not int or record['task_id'] <= 2061
            or type(record.get('source_task_id')) is not int
            or record['source_task_id'] not in TEMPLATES):
        raise ValueError('Invalid Amazon instance identity')
    tid, source = record['task_id'], record['source_task_id']
    params = record['parameters']
    if (record['app'] != PACKAGE or record['template_id'] != TEMPLATES[source]
            or record['source_scenario_id'] != f'amazon_{source}_{SCENARIOS[source]}'
            or not isinstance(record['description'], str) or not record['description'].strip()
            or not isinstance(params, dict)):
        raise ValueError('Invalid Amazon template binding')
    if source == 2055:
        keys = {'query', 'expected_sort', 'takeover_sort', 'proposed_scenario_id'}
        valid = (params.get('query') in ('notebook', 'water bottle')
                 and params.get('expected_sort') in ('price-asc-rank', 'price-desc-rank')
                 and params.get('takeover_sort') == 'relevanceblender')
        suffix = 'revert_sort'
    elif source == 2058:
        keys = {'query', 'expected_brand', 'takeover_brand', 'proposed_scenario_id'}
        valid = (params.get('query') == 'notebook'
                 and params.get('expected_brand') in ('Mead', 'Five Star')
                 and params.get('takeover_brand') in ('Mead', 'Five Star')
                 and params.get('expected_brand') != params.get('takeover_brand'))
        suffix = 'compare_' + str(params.get('takeover_brand', '')).lower().replace(' ', '_')
    else:
        keys = {'query', 'product_title', 'expected_color', 'takeover_color', 'proposed_scenario_id'}
        valid = (params.get('query') == TAJA_COLOR_QUERY and params.get('product_title') == TAJA_TITLE
                 and params.get('expected_color') in ('B-Pink', 'C-Black')
                 and params.get('takeover_color') in ('B-Pink', 'C-Black')
                 and params.get('expected_color') != params.get('takeover_color'))
        suffix = 'compare_' + str(params.get('takeover_color', '')).split('-')[-1].lower()
    if (set(params) != keys or not valid
            or record['scenario_id'] != f'amazon_{tid}_{suffix}'
            or params['proposed_scenario_id'] != record['scenario_id']):
        raise ValueError('Amazon instance differs from its explicit parameter contract')
    return params


def task_contract(task_id):
    """Resolve explicit sidecar parameters, never infer an instance by ID range."""
    if type(task_id) is not int:
        raise ValueError('Amazon task identity must be an integer')
    record = get_instance(task_id)
    if record is not None:
        validate_record(record)
        if source_task_id(task_id) != record['source_task_id']:
            raise ValueError('Amazon source binding changed')
        return record
    if task_id not in (2054, 2055, 2058, 2059):
        raise ValueError('Unknown Amazon task')
    return None


COMMON_CHECKS = ('amazon_home', 'amazon_search_editor', 'amazon_product_shell', 'amazon_results_shell')
QUERY_CHECKS = ('amazon_notebook_editor', 'amazon_notebook_results', 'amazon_filters')
CHECKS = {
    2055: COMMON_CHECKS + QUERY_CHECKS + ('amazon_filters_sort_tab', 'amazon_sort_featured'),
    2058: COMMON_CHECKS + QUERY_CHECKS + ('amazon_brands_unselected', 'amazon_brands_five_star'),
    2059: COMMON_CHECKS + ('amazon_delivery_hong_kong_notice',),
}
COMMON_LOCATORS = ('amazon_home_tab', 'amazon_search_open', 'amazon_search_editor')
FILTER_LOCATORS = ('amazon_filters_open', 'amazon_filter_tabs', 'amazon_show_results')
LOCATORS = {
    2055: COMMON_LOCATORS + FILTER_LOCATORS + ('amazon_sort_tab', 'amazon_sort_low', 'amazon_sort_featured'),
    2058: COMMON_LOCATORS + FILTER_LOCATORS + ('amazon_brands_tab', 'amazon_brand_mead_apply',
        'amazon_brand_mead_remove', 'amazon_brand_five_star_apply', 'amazon_brand_five_star_remove'),
    2059: COMMON_LOCATORS + ('amazon_taja_pink', 'amazon_taja_black', 'amazon_delivery_dismiss'),
}


def name_map(record):
    tid, source = record['task_id'], record['source_task_id']
    names = {key: f'amazon_{tid}_{key.removeprefix("amazon_")}'
             for key in CHECKS[source] + LOCATORS[source]}
    # Names describe the contract role, so a query never becomes an identifier.
    names.update(amazon_notebook_results=f'amazon_{tid}_query_results',
                 amazon_notebook_editor=f'amazon_{tid}_query_editor')
    if source == 2055:
        names['amazon_sort_low'] = f'amazon_{tid}_sort_target'
    elif source == 2058:
        names.update(amazon_brand_mead_apply=f'amazon_{tid}_brand_target_apply',
                     amazon_brand_mead_remove=f'amazon_{tid}_brand_target_remove',
                     amazon_brand_five_star_apply=f'amazon_{tid}_brand_takeover_apply',
                     amazon_brand_five_star_remove=f'amazon_{tid}_brand_takeover_remove',
                     amazon_brands_five_star=f'amazon_{tid}_brands_takeover')
    else:
        names.update(amazon_taja_pink=f'amazon_{tid}_color_target',
                     amazon_taja_black=f'amazon_{tid}_color_takeover')
    names[record['source_scenario_id']] = record['scenario_id']
    return names


def transform(value, record):
    """Simultaneous substitutions keep opposite option states independent."""
    params = validate_record(record)
    tid, source = record['task_id'], record['source_task_id']
    mapping = name_map(record)
    mapping[f'amazon_{source}_'] = f'amazon_{tid}_'
    mapping[f'--task-id {source}'] = f'--task-id {tid}'
    if source == 2055:
        mapping['notebook'] = params['query']
        if params['expected_sort'] == 'price-desc-rank':
            mapping.update({'price-asc-rank': 'price-desc-rank', 'price-desc-rank': 'price-asc-rank',
                            'Price: Low to High': 'Price: High to Low', 'Price: High to Low': 'Price: Low to High',
                            'price-ascending': 'price-descending', 'low_to_high': 'high_to_low'})
    elif source == 2058 and params['expected_brand'] == 'Five Star':
        mapping.update({'Mead': 'Five Star', 'Five Star': 'Mead', '232802': '232801', '232801': '232802',
                        'five_star': 'mead', 'mead': 'five_star'})
    elif source == 2059 and params['expected_color'] == 'C-Black':
        mapping.update({'B-Pink': 'C-Black', 'C-Black': 'B-Pink', 'Pink': 'Black', 'Black': 'Pink',
                        'pink': 'black', 'black': 'pink'})
    pattern = re.compile('|'.join(re.escape(key) for key in sorted(mapping, key=len, reverse=True)))
    def visit(item):
        if isinstance(item, str):
            return pattern.sub(lambda match: mapping[match.group()], item)
        if type(item) is int:
            return tid if item == source else item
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
        validate_record(record)
        tid, source = record['task_id'], record['source_task_id']
        apply = lambda value: transform(value, record)
        task = apply(next(row for row in base['tasks']['tasks'] if row['id'] == source))
        task['description'] = task['visible_contract'] = record['description']
        task['source'] = f'Parameter instance {tid} of Amazon task {source}; device acceptance and model results are recorded independently.'
        result['tasks'].append(task)
        result['scenarios']['scenarios'].append(apply(next(row for row in base['scenarios']['scenarios']
            if row['id'] == record['source_scenario_id'])))
        for key, value in base['scenarios']['entries'].items():
            if value['task_id'] == source:
                result['scenarios']['entries'][apply(key)] = apply(value)
        flow = base['flows']['flows'][record['source_scenario_id']]
        result['flows'][record['scenario_id']] = apply(flow)
        for section, extra in (('checks', CHECKS[source]), ('locators', LOCATORS[source])):
            for key, value in base[section][section].items():
                if key in extra or key.startswith(f'amazon_{source}_'):
                    result[section][apply(key)] = apply(value)
        if source == 2059:
            # Product containers are direct search children. A nested sponsored
            # carousel may itself be a ListView and is not a second result list.
            for suffix in ('result_available', 'scrolled_results', 'scrolled_result_available'):
                check = result['checks'][f'amazon_{tid}_{suffix}']
                def direct_search_scope(value):
                    if isinstance(value, dict):
                        if value.get('name') in ('actual_list_layout', 'direct_card_layout',
                                                'actual_product_list_content'):
                            nested = value.pop('descendants')
                            value['children'] = [condition for condition in nested
                                                 if condition['name'] != 'unique_green_spec_link']
                            links = [condition for condition in nested
                                     if condition['name'] == 'unique_green_spec_link']
                            if links:
                                value['descendants'] = links
                        for child in value.values():
                            direct_search_scope(child)
                    elif isinstance(value, list):
                        for child in value:
                            direct_search_scope(child)
                direct_search_scope(check)
            document = deepcopy(result['checks'][f'amazon_{tid}_scrolled_results'])
            document['conditions'] = [condition for condition in document['conditions']
                                       if condition['name'] != 'exact_loaded_results_document']
            result['checks'][f'amazon_{tid}_results_document'] = document
        if source in (2055, 2058):
            result['checks'][f'amazon_{tid}_goal']['task_id'] = tid
        result['recipes'].append(apply(next(row for row in base['recipes']['recipes'] if row['task_id'] == source)))
    return result


def reference_plan(record, mode):
    validate_record(record)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('Unsupported Amazon reference mode')
    path = Path(__file__).parent / 'reference' / f'{record["source_task_id"]}-{mode}.json'
    return transform(json.loads(path.read_text()), record)
