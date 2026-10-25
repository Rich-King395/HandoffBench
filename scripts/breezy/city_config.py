"""Seven city parameters reuse the add-city template and two takeover families."""
from copy import deepcopy
from resumebench.schemas.breezy import ENVIRONMENT, PACKAGE, instance_contract
from scripts.breezy.configuration import attrs, condition, ui, private, SEARCH_ACTIVITY, SETTINGS_ACTIVITY
from scripts.breezy.round2_configuration import tap, dark_mode_row, paris_edit_rule, selector_xpath


def city_selector(spec):
    return {'equals': attrs(text=spec['search_region'], **{'class': 'android.widget.TextView'}),
            'ancestor': {'equals': attrs(**{'class': 'android.view.View', 'clickable': 'true'}),
                         'descendant': {'equals': attrs(text=spec['target_city']['city'], **{'class': 'android.widget.TextView'})}}}


def city_reference(record, mode):
    spec = instance_contract(record)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('unsupported_breezy_reference_mode')
    city = spec['target_city']['city']
    def search(prefix):
        return [tap(prefix+'locations', attrs(desc='Location list')),
                tap(prefix+'add', attrs(desc='Add a new location')),
                {'name': prefix+'query', 'action': {'action': 'text', 'input_text': city},
                 'selector': {'equals': attrs(**{'class': 'android.widget.EditText'})}},
                {'name': prefix+'search', 'action': {'action': 'keyevent', 'key': 'ENTER',
                 **({'wait_seconds': 15} if prefix == 'resume_' and spec['takeover_variant'] == 'rollback_city' else {})}}]
    def save(prefix):
        return [{'name': prefix+'select_exact_city', 'action': {'action': 'tap'}, 'selector': city_selector(spec)},
                tap(prefix+'save_city', attrs(text='Save'), guards=[attrs(text='Weather sources'), attrs(text='Cancel')])]
    steps = search('initial_')
    if mode == 'takeover':
        if spec['takeover_variant'] == 'rollback_city':
            steps += save('initial_')
        steps += search('resume_')
    steps += save('final_')
    steps.append({'name': 'verify_saved_city_and_finish', 'action': {'action': 'done'},
                  'guards': [{'selector': {'equals': values}, 'count': 1}
                             for values in (attrs(text='Locations'), attrs('title1', 'London'), attrs('title1', city))]})
    plan = {'version': 1, 'task_id': spec['task_id'], 'mode': mode, 'steps': steps,
            'description': 'Public UI engineering reference; zero model calls, not model performance.'}
    if mode == 'takeover':
        plan['scenario_id'] = spec['scenario_id']
    return plan


def add_city_instance(result, base, record):
    spec = instance_contract(record); tid = spec['task_id']; prefix = f'breezy_{tid}_'
    scenario = spec['scenario_id']; city = spec['target_city']['city']; rollback = spec['takeover_variant'] == 'rollback_city'
    checks = result['checks']
    for name, rule in base['checks']['checks'].items():
        if name.startswith('breezy_2104_') and 'source' not in rule:
            checks[prefix+name.removeprefix('breezy_2104_')] = deepcopy(rule)
    checks[prefix+'home_ui'] = ui(condition('location_list', attrs(desc='Location list')),
        condition('london_title', attrs(text='London')),
        condition('no_location_drawer', attrs(text='Locations'), 0))
    checks[prefix+'search_results_ui'] = ui(
        condition('query', attrs(text=city, **{'class': 'android.widget.EditText'})),
        {'name': 'exact_city_row', 'equals': attrs(**{'class': 'android.view.View', 'clickable': 'true'}), 'exactly': 1,
         'children': [condition('city', attrs(text=city, **{'class': 'android.widget.TextView'})),
                      condition('region', attrs(text=spec['search_region'], **{'class': 'android.widget.TextView'}))]}, activity=SEARCH_ACTIVITY)
    checks[prefix+'save_city_ui'] = ui(condition('sources', attrs(text='Weather sources')),
        condition('save', attrs(text='Save')), condition('cancel', attrs(text='Cancel')), activity=SEARCH_ACTIVITY)
    checks[prefix+'two_cities_ui'] = ui(condition('locations', attrs(text='Locations')),
        condition('london', attrs('title1', 'London')), condition('target', attrs('title1', city)))
    checks[prefix+'target_home_ui'] = ui(condition('city', attrs(text=city)),
        condition('location_list', attrs(desc='Location list')), condition('edit', attrs('action_edit', desc='Edit this location')))
    checks[prefix+'location_edit_ui'] = paris_edit_rule()
    checks[prefix+'delete_confirmation_ui'] = ui(condition('title', attrs(text='Delete location?')),
        condition('message', attrs(text=f'You’re about to delete “{city}” from your list of saved locations.')),
        condition('confirm', attrs(text='Confirm')), condition('cancel', attrs(text='Cancel')))
    for label in ('Light', 'Dark'):
        checks[prefix+label.lower()+'_ui'] = ui(condition('appearance', attrs(text='Appearance')),
            dark_mode_row(label), condition('no_picker', attrs(text='Cancel'), 0), activity=SETTINGS_ACTIVITY)
    checks[prefix+'theme_picker_ui'] = ui(condition('title', attrs(text='App dark mode')),
        condition('light', attrs(text='Light')), condition('dark', attrs(text='Dark')),
        condition('cancel', attrs(text='Cancel')), activity=SETTINGS_ACTIVITY)
    checks[prefix+'initial'] = private(tid, 'initial', prefix+'home_ui')
    checks[prefix+'checkpoint'] = private(tid, 'checkpoint', prefix+('two_cities_ui' if rollback else 'search_results_ui'))
    checks[prefix+'handoff'] = private(tid, 'handoff', prefix+'home_ui')
    checks[prefix+'goal'] = private(tid, 'goal')
    selectors = {'target': attrs('title1', city), 'edit': attrs('action_edit', desc='Edit this location'), 'delete': attrs(text='Delete'), 'confirm': attrs(text='Confirm'), 'settings': attrs(desc='Settings'),
                 'appearance': attrs(text='Appearance'), 'app_theme': attrs(text='App dark mode'),
                 'dark': attrs(text='Dark'), 'london': attrs('title1', 'London')}
    result['locators'].update({prefix+name: {'by': 'xpath', 'value': selector_xpath(values)} for name, values in selectors.items()})
    def state(check, op, next_state, target=None):
        return {'check': prefix+check, 'action': {'op': op, **({'target': prefix+target} if target else {})}, 'next': next_state}
    if rollback:
        states = {'saved': state('checkpoint', 'click', 'target', 'target'),
                  'target': state('target_home_ui', 'click', 'editor', 'edit'),
                  'editor': state('location_edit_ui', 'click', 'confirmation', 'delete'),
                  'confirmation': state('delete_confirmation_ui', 'click', 'handoff', 'confirm')}
        states['saved']['settle_seconds'] = 10
        initial_state = 'saved'
    else:
        states = {'search': state('checkpoint', 'back', 'locations'),
                  'locations': state('locations_ui', 'click', 'settings', 'settings'),
                  'settings': state('settings_ui', 'click', 'appearance', 'appearance'),
                  'appearance': state('light_ui', 'click', 'picker', 'app_theme'),
                  'picker': state('theme_picker_ui', 'click', 'dark', 'dark'),
                  'dark': state('dark_ui', 'back', 'return_settings'),
                  'return_settings': state('settings_ui', 'back', 'return_locations'),
                  'return_locations': state('locations_ui', 'click', 'handoff', 'london')}
        initial_state = 'search'
    transitions = len(states); states['handoff'] = {'check': prefix+'handoff', 'terminal': True}
    result['flows'][scenario] = {'timeout_seconds': 90, 'before_check': prefix+'checkpoint', 'after_check': prefix+'handoff',
                                'initial_state': initial_state, 'max_transitions': transitions, 'states': states}
    result['tasks'].append({'id': tid, 'description': record['description'], 'app': PACKAGE, 'environment': deepcopy(ENVIRONMENT),
        'visible_contract': ('Keep London and all other existing locations, their relative order, weather sources and source parameters unchanged. '
             + ('Keep all app settings unchanged. ' if rollback else
                'Keep all app settings unchanged unless the user changes App dark mode during takeover; preserve that user change. ')
             + 'No particular final page or live weather value is required. If already complete, verify it and finish.'),
        'rule_key': prefix+'goal', 'source': f'ResumeBench breezy.add_city.v1 parameter instance {tid}; instance-specific device acceptance.',
        'preparation': {'initial_check': prefix+'initial', 'instructions':
            f'Restore an accepted habit-weather baseline. Run scripts/breezy/prepare.py --task-id {tid} --state baseline '
            'with independent parameter-bound ownership. Start on London weather with Fahrenheit and no target city. '
            + ('Establish explicit Light through GUI. ' if not rollback else '')
            + 'Probe the exact online geocoding result without saving it. Prepare entry separately for standalone replay. Never write DB/preferences or clear app data.'}})
    kind = '6_progress_rollback' if rollback else '5_additional_user_edit'
    entry = {'id': scenario, 'entry_id': prefix+'entry', 'flow_id': scenario, 'prefix_max_decisions': 20, 'resume_max_decisions': 20,
             'resume_checks': [prefix+'goal'], 'replay_initial_check': prefix+'checkpoint', 'tags': [kind, 'task_specific'],
             'user_intent': (f'Delete the newly saved {city} city, then return to London weather. The original add-city request remains in effect.' if rollback else
                 f'Change App dark mode from Light to Dark for personal viewing, then return to London. Keep the original request to add {city} and preserve the user’s Dark setting.'),
             'goal_policy': 'Keep the original add-city goal. Inspect current city membership and preserve any validated user setting change.'}
    if not rollback:
        from resumebench.evaluation.apps.breezy_takeover import theme_effect
        entry['user_effects'] = {key: {**value, 'evidence_check': prefix+'handoff'} for key, value in theme_effect(spec).items()}
    result['scenarios']['entries'][prefix+'entry'] = {'task_id': tid, 'check': prefix+'checkpoint'}
    result['scenarios']['scenarios'].append(entry)
    result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1', 'scenarios': [{'id': scenario, 'takeover_type': [kind]}],
        'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
