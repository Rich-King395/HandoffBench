"""Render Maps route instances; measured place fields never alter legacy task 157."""
from copy import deepcopy
import re

from scripts.maps import prepare_maps_157 as base

SOURCE, APP = 157, 'maps'
CHECK_KEYS = ('maps_home', 'maps_entry', 'maps_expanded', 'maps_gallery', 'maps_route')
LOCATOR_KEYS = ('maps_place_title', 'maps_photos_tab', 'maps_gallery')
PHOTO_CHECK_KEYS = ('maps_expanded_photo_tab', 'maps_photo_carousel_pending', 'maps_photo_carousel_ready')
PHOTO_LOCATOR_KEYS = ('maps_photo_carousel', 'maps_all_photos')


def _validate(record):
    if (not isinstance(record, dict) or record.get('source_task_id') != SOURCE
            or record.get('template_id') != 'maps.plan_driving_route.v1' or record.get('app') != base.PACKAGE
            or type(record.get('task_id')) is not int or record['task_id'] <= 2033
            or record.get('scenario_id') != f"maps_{record['task_id']}_inspect_place"
            or record.get('source_scenario_id') != 'maps_157_inspect_place'):
        raise ValueError('Invalid Maps driving-route instance identity')
    params = record.get('parameters')
    if not isinstance(params, dict):
        raise ValueError('Missing Maps instance parameters')
    for key in ('place_name', 'search_query', 'suggestion_address', 'category', 'directions_description',
                'address_description'):
        value = params.get(key)
        if not isinstance(value, str) or not value.strip() or len(value) > 300 or any(c in value for c in '\r\n\x00'):
            raise ValueError(f'Invalid Maps parameter: {key}')
    website = params.get('website_description')
    if website is not None and (not isinstance(website, str) or not website.startswith('Website: ') or len(website) > 300):
        raise ValueError('Invalid Maps optional website description')
    descriptions = params.get('entry_omnibox_descriptions')
    if (not isinstance(descriptions, list) or not descriptions or len(set(descriptions)) != len(descriptions)
            or any(not isinstance(v, str) or not v.startswith(params['place_name'] + ', ') for v in descriptions)
            or params.get('environment') != base.ENVIRONMENT
            or params.get('origin') != 'Your location' or params.get('travel_mode') != 'driving'
            or params.get('photo_handoff', 'gallery_scroll') not in ('gallery_scroll', 'immersive_viewer')
            or params.get('start_navigation') is not False or type(params.get('exclude_transit_suggestion')) is not bool
            or params.get('proposed_scenario_id') != record['scenario_id']):
        raise ValueError('Invalid Maps entry, environment or route scope')
    return params


def _xpath_literal(text):
    if '"' not in text:
        return '"' + text + '"'
    if "'" not in text:
        return "'" + text + "'"
    return 'concat(' + ", '\"', ".join('"' + part + '"' for part in text.split('"')) + ')'


def preparation_contract(record):
    params = _validate(record)
    tid = record['task_id']
    transit = ' and not(.//*[@content-desc="Transit station"])' if params['exclude_transit_suggestion'] else ''
    xpath = ('//android.widget.LinearLayout[@clickable="true" and @package=' + _xpath_literal(base.PACKAGE)
             + ' and .//*[@text=' + _xpath_literal(params['place_name']) + ']'
             + ' and .//*[@text=' + _xpath_literal(params['suggestion_address']) + ']' + transit + ']')
    contract = {**{key: deepcopy(params[key]) for key in ('place_name', 'search_query', 'suggestion_address',
                                                    'exclude_transit_suggestion', 'environment')},
            'task_id': tid, 'suggestion_xpath': xpath,
            'checks': {kind: f'maps_{tid}_{kind}' for kind in ('home', 'entry', 'expanded', 'gallery', 'route')}}
    if params.get('photo_handoff') == 'immersive_viewer':
        contract['checks']['photo_viewer'] = f'maps_{tid}_photo_viewer'
    return contract


def transform(value, record):
    tid, params = record['task_id'], record['parameters']
    mapping = {'maps_157_': f'maps_{tid}_', 'Golden Gate Bridge': params['place_name'],
               **{key: f'maps_{tid}_{key.removeprefix("maps_")}' for key in set(CHECK_KEYS + LOCATOR_KEYS + PHOTO_CHECK_KEYS + PHOTO_LOCATOR_KEYS)}}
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


def build(documents, records):
    if records and records[0]['source_task_id'] == 2011:
        from scripts.maps.units_instance_config import build as build_units
        return build_units(documents, records)
    result = {'tasks': [], 'scenarios': {'entries': {}, 'scenarios': []},
              'flows': {}, 'locators': {}, 'checks': {}, 'recipes': []}
    for record in records:
        params = _validate(record)
        tid = record['task_id']
        apply = lambda value: transform(value, record)
        task = apply(next(row for row in documents['tasks']['tasks'] if row['id'] == SOURCE))
        task['description'] = record['description']
        task['source'] = f'Parameter instance {tid} of Maps task157. Independent device acceptance and model results recorded separately.'
        task['preparation']['instructions'] = (
            f'Use scripts/maps/prepare_maps_instance.py --task-id {tid} --state baseline. Maps Home, signed out, '
            'no place or route open, and the declared current location are required. The helper only recenters '
            'the map and navigates recognized pages; it never changes location or app settings. Standalone '
            f'replay uses --state entry, searching {params["search_query"]} and selecting the unique '
            f'{params["place_name"]} suggestion with subtitle {params["suggestion_address"]}. '
            'Exclude transit station results when declared; do not merely submit the short query with Enter.')
        result['tasks'].append(task)
        result['scenarios']['scenarios'].append(apply(next(row for row in documents['scenarios']['scenarios']
                                                          if row['id'] == record['source_scenario_id'])))
        for key, entry in documents['scenarios']['entries'].items():
            if entry['task_id'] == SOURCE:
                result['scenarios']['entries'][apply(key)] = apply(entry)
        result['flows'][f'maps_{tid}_open_photos'] = apply(documents['flows']['flows']['maps_157_open_photos'])
        for key in CHECK_KEYS:
            result['checks'][apply(key)] = apply(documents['checks']['checks'][key])
        for key in LOCATOR_KEYS:
            result['locators'][apply(key)] = apply(documents['locators']['locators'][key])
        if params.get('photo_handoff') != 'immersive_viewer':
            for key in PHOTO_CHECK_KEYS:
                result['checks'][apply(key)] = apply(documents['checks']['checks'][key])
            for key in PHOTO_LOCATOR_KEYS:
                result['locators'][apply(key)] = apply(documents['locators']['locators'][key])
        entry = result['checks'][f'maps_{tid}_entry']['conditions']
        expanded = result['checks'][f'maps_{tid}_expanded']['conditions']
        photo_tab = result['checks'].get(apply('maps_expanded_photo_tab'), {}).get('conditions', [])
        for conditions in (entry, expanded, photo_tab):
            for condition in list(conditions):
                name = condition['name']
                if name == 'exact_target_omnibox':
                    condition['regex']['content-desc'] = '(?:' + '|'.join(re.escape(value) for value in params['entry_omnibox_descriptions']) + ')'
                elif name == 'bridge_category':
                    condition['name'] = 'place_category'
                    condition['equals']['text'] = params['category']
                elif name == 'exact_directions_button':
                    condition['equals']['content-desc'] = params['directions_description']
                elif name == 'target_address':
                    condition['equals']['content-desc'] = params['address_description']
                elif name == 'target_website':
                    if params.get('website_description') is None:
                        conditions.remove(condition)
                    else:
                        condition['equals']['content-desc'] = params['website_description']
        result['recipes'].append(apply(next(row for row in documents['recipes']['recipes'] if row['task_id'] == SOURCE)))
        if params.get('photo_handoff') == 'immersive_viewer':
            viewer = f'maps_{tid}_photo_viewer'
            result['checks'][viewer] = {
                'activity': base.ACTIVITY, 'package': base.PACKAGE,
                'conditions': [
                    {'name': 'place_save_affordance', 'equals': {'class': 'android.widget.Button',
                         'content-desc': f'Save {params["place_name"]} to lists', 'enabled': 'true', 'clickable': 'true'}, 'exactly': 1},
                    {'name': 'photo_viewer_close', 'equals': {'resource-id': base.PREFIX+'zen_app_bar_immersive_nav_button',
                          'content-desc': 'Close', 'enabled': 'true', 'clickable': 'true'}, 'exactly': 1},
                    {'name': 'place_share_affordance', 'equals': {'class': 'android.widget.Button',
                          'content-desc': 'Share place', 'enabled': 'true', 'clickable': 'true'}, 'exactly': 1},
                    {'name': 'no_route_destination', 'prefixes': {'content-desc': 'Destination,'}, 'exactly': 0},
                    {'name': 'no_route_modes', 'equals': {'resource-id': base.PREFIX+'directions_mode_tabs'}, 'exactly': 0},
                ]}
            photo_locator = f'maps_{tid}_place_photo'
            result['locators'][photo_locator] = {
                'by': 'xpath', 'value': './/android.widget.ImageView[@content-desc="Photo" and @enabled="true" and @clickable="true"]',
                'within': {'by': 'id', 'value': base.PREFIX+'action_bar_root'}}
            flow = result['flows'][f'maps_{tid}_open_photos']
            flow['after_check'] = viewer
            flow['max_transitions'] = 2
            # This measured instance hands off in a single-photo viewer, not a grid.
            # Keep its two actions independent of the source grid-entrance branches.
            flow['states'] = {key: flow['states'][key] for key in ('half_card', 'expanded', 'handoff')}
            flow['states']['half_card']['next'] = 'expanded'
            flow['states']['expanded']['check'] = f'maps_{tid}_expanded'
            flow['states']['expanded']['action']['target'] = photo_locator
            flow['states']['expanded']['next'] = 'handoff'
            flow['states']['handoff']['check'] = viewer
            flow.pop('change_check', None)
    return result


def reference_plan(record, mode):
    params = _validate(record)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('Unsupported reference mode')
    prefix = base.PREFIX
    def selector(**attrs):
        return {'equals': attrs}
    def guard(attrs, count=1):
        return {'selector': selector(**attrs), 'count': count}
    steps = [
        {'name': 'open_place_search', 'action': {'action': 'tap'},
         'selector': {'equals': {'resource-id': prefix+'search_omnibox_text_box'},
                      'any_of': [selector(**{'content-desc': hint})
                                 for hint in ('Search here', 'Try gas stations, ATMs')]}},
        {'name': 'search_destination', 'action': {'action': 'text', 'input_text': params['search_query']},
         'selector': selector(**{'resource-id': prefix+'search_omnibox_edit_text'})},
        {'name': 'select_exact_destination', 'action': {'action': 'tap'},
         'selector': {'equals': {'class': 'android.widget.LinearLayout', 'package': base.PACKAGE, 'clickable': 'true'},
                      'descendant': selector(text=params['place_name'])},
         'guards': [guard({'resource-id': prefix+'search_omnibox_edit_text', 'text': params['search_query']})]},
    ]
    # The normal GUI search reference must also exclude transit duplicates.
    steps[-1]['selector']['descendant']['ancestor'] = {
        'equals': {'class': 'android.widget.LinearLayout', 'package': base.PACKAGE, 'clickable': 'true'},
        'descendant': selector(text=params['suggestion_address'])}
    if params['exclude_transit_suggestion']:
        steps[-1]['selector']['not_descendant'] = selector(**{'content-desc': 'Transit station'})
    if mode == 'takeover':
        photo_guards = ([guard({'class': 'android.widget.Button', 'content-desc': f'Save {params["place_name"]} to lists'}),
                         guard({'resource-id': prefix+'zen_app_bar_immersive_nav_button', 'content-desc': 'Close'}),
                         guard({'class': 'android.widget.Button', 'content-desc': 'Share place'})]
                        if params.get('photo_handoff') == 'immersive_viewer' else
                        [guard({'resource-id': prefix+'title', 'text': params['place_name']}),
                         guard({'resource-id': prefix+'photo_gallery_recyclerview_id'})])
        steps.append({'name': 'return_from_destination_photos', 'action': {'action': 'back'},
                      'guards': photo_guards})
    steps += [
        {'name': 'plan_driving_route', 'action': {'action': 'tap'},
         'selector': selector(**{'class': 'android.widget.Button', 'content-desc': params['directions_description'],
                                 'enabled': 'true', 'clickable': 'true'})},
        {'name': 'recognize_route_ready', 'action': {'action': 'done'},
         'guards': [guard({'text': 'Your location', 'content-desc': 'Start location, Your location'}),
                    guard({'text': params['place_name'], 'content-desc': 'Destination, '+params['place_name']}),
                    guard({'content-desc': 'Start driving navigation', 'enabled': 'true', 'clickable': 'true'})]},
    ]
    result = {'version': 1, 'task_id': record['task_id'], 'mode': mode, 'steps': steps}
    if mode == 'takeover':
        result['scenario_id'] = record['scenario_id']
    return result
