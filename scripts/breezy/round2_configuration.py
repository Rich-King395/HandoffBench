"""Breezy second-round fragments; pinned public controls, private outcome checks.

Separated from the first-round generator so old task/configuration objects stay
unchanged. Device fixtures and boundary tests bind these selectors to v6.2.2.
"""
from copy import deepcopy

from resumebench.schemas.breezy import PACKAGE, ENVIRONMENT, SCENARIOS, TEMPLATES
from scripts.breezy.configuration import attrs, condition, ui, private, MAIN_ACTIVITY, SETTINGS_ACTIVITY


def selector_xpath(values):
    if any("'" in value for value in values.values()):
        raise ValueError('unsupported_breezy_xpath_literal')
    return '//*[' + ' and '.join('@'+key+"='"+value+"'" for key, value in values.items()) + ']'


def dark_mode_row(label):
    return {'name': 'explicit_app_theme_row',
        'equals': attrs(**{'class': 'android.view.View', 'clickable': 'true'}), 'exactly': 1,
        'children': [condition('app_dark_mode', attrs(text='App dark mode')),
                     condition('explicit_mode', attrs(text=label))]}


def tap(name, values, *, guards=()):
    result = {'name': name, 'action': {'action': 'tap'}, 'selector': {'equals': values}}
    if guards:
        result['guards'] = [{'selector': {'equals': value}, 'count': 1} for value in guards]
    return result


def set_dark(prefix):
    return [tap(prefix+'locations', attrs(desc='Location list')),
        tap(prefix+'settings', attrs(desc='Settings')),
        tap(prefix+'appearance', attrs(text='Appearance')),
        tap(prefix+'app_dark_mode', attrs(text='App dark mode')),
        tap(prefix+'dark', attrs(text='Dark'), guards=[attrs(text='Light'), attrs(text='Cancel')])]


def theme_reference(mode):
    steps = set_dark('initial_')
    if mode == 'takeover':
        steps += set_dark('resume_')
    steps.append({'name': 'verify_explicit_dark_and_finish', 'action': {'action': 'done'},
        'guards': [{'selector': {'equals': attrs(text='Appearance')}, 'count': 1},
                   {'selector': {'equals': attrs(**{'class': 'android.view.View', 'clickable': 'true'}),
                      'descendant': {'equals': attrs(text='App dark mode')},
                      'any_of': [{'equals': attrs(**{'class': 'android.view.View'}),
                                  'descendant': {'equals': attrs(text='Dark')}}]}, 'count': 1}]})
    result = {'version': 1, 'task_id': 2113, 'mode': mode, 'steps': steps,
        'description': 'Public UI engineering reference, no model or private evaluator access.'}
    if mode == 'takeover':
        result['scenario_id'] = SCENARIOS[2113]
    return result


def extend_fragment(result):
    # All copies are per-new-ID UI rules. Old objects are never mutated.
    for tid, base in ((2112, 2104), (2113, 2105)):
        prefix, old = f'breezy_{tid}_', f'breezy_{base}_'
        for name, value in list(result['checks'].items()):
            if name.startswith(old) and 'source' not in value:
                result['checks'][prefix + name[len(old):]] = deepcopy(value)
        result['checks'][prefix+'paris_home_ui'] = ui(
            condition('location_list', attrs(desc='Location list')),
            condition('paris_title', attrs(text='Paris')),
            condition('edit_this_location', attrs('action_edit', desc='Edit this location')))
        result['checks'][prefix+'location_edit_ui'] = paris_edit_rule()
    add_removal(result)
    add_theme(result)
    return result


def add_theme(result):
    tid, prefix, scenario = 2113, 'breezy_2113_', SCENARIOS[2113]
    c = result['checks']
    for label in ('Light', 'Dark'):
        c[prefix+label.lower()+'_ui'] = ui(
            condition('appearance_title', attrs(text='Appearance')), dark_mode_row(label),
            condition('no_theme_picker', attrs(text='Cancel'), 0), activity=SETTINGS_ACTIVITY)
    c[prefix+'theme_picker_ui'] = ui(condition('title', attrs(text='App dark mode')),
        condition('light', attrs(text='Light')), condition('dark', attrs(text='Dark')),
        condition('cancel', attrs(text='Cancel')), activity=SETTINGS_ACTIVITY)
    c[prefix+'initial'] = private(tid, 'initial', prefix+'fahrenheit_home_ui')
    c[prefix+'checkpoint'] = private(tid, 'checkpoint', prefix+'dark_ui')
    c[prefix+'handoff'] = private(tid, 'handoff', prefix+'fahrenheit_home_ui')
    c[prefix+'goal'] = private(tid, 'goal')
    result['entries'][prefix+'entry'] = {'task_id': tid, 'check': prefix+'checkpoint'}
    for name, values in {'app_dark_mode': attrs(text='App dark mode'), 'light': attrs(text='Light'),
                         'london': attrs('title1', 'London')}.items():
        result['locators'][prefix+name] = {'by': 'xpath', 'value': selector_xpath(values)}
    result['flows'][scenario] = {'timeout_seconds': 60, 'before_check': prefix+'checkpoint',
        'after_check': prefix+'handoff', 'initial_state': 'dark', 'max_transitions': 5,
        'states': {
            'dark': {'check': prefix+'checkpoint', 'action': {'op': 'click', 'target': prefix+'app_dark_mode'}, 'next': 'picker'},
            'picker': {'check': prefix+'theme_picker_ui', 'action': {'op': 'click', 'target': prefix+'light'}, 'next': 'light'},
            'light': {'check': prefix+'light_ui', 'action': {'op': 'back'}, 'next': 'settings'},
            'settings': {'check': prefix+'settings_ui', 'action': {'op': 'back'}, 'next': 'locations'},
            'locations': {'check': prefix+'locations_ui', 'action': {'op': 'click', 'target': prefix+'london'}, 'next': 'handoff'},
            'handoff': {'check': prefix+'handoff', 'terminal': True}}}
    result['tasks'].append({'id': tid,
        'description': 'In Breezy Weather, set App dark mode to explicit Dark.',
        'visible_contract': 'Change only App dark mode. Choose Dark rather than Follow system or Location-based dark mode. '
            'Keep all units, other app settings, saved locations, their order and weather sources unchanged. '
            'No particular final page or live weather value is required. If already complete, verify it and finish.',
        'app': PACKAGE, 'rule_key': prefix+'goal', 'environment': dict(ENVIRONMENT),
        'preparation': {'initial_check': prefix+'initial', 'instructions':
            'Restore habit_weather_v2, then run scripts/breezy/prepare.py --task-id 2113 --state baseline '
            'with an independent manifest. Start on London weather with explicit Fahrenheit and App dark mode Light. '
            'Prepare only through GUI; do not change Android system theme, location-based theme or other settings. '
            'Prepare entry only for independent takeover replay. Never clear app data or delete arbitrary locations.'},
        'source': 'ResumeBench original Breezy Weather 6.2.2 app-theme template, API 31.'})
    result['scenarios'].append({'id': scenario, 'entry_id': prefix+'entry', 'flow_id': scenario,
        'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix+'goal'],
        'replay_initial_check': prefix+'checkpoint', 'tags': ['6_progress_rollback', 'task_specific'],
        'user_intent': 'Temporarily change the just-applied App dark mode back to Light and return to London weather. '
                       'The original request for explicit Dark remains in effect.',
        'goal_policy': 'Keep the original task goal. Read the current explicit App dark mode, not old actions or screen brightness.'})
    result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
        'scenarios': [{'id': scenario, 'takeover_type': ['6_progress_rollback']}],
        'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
    for mode in ('no_takeover', 'takeover'):
        result['references'][f'{tid}-{mode}'] = theme_reference(mode)


def paris_edit_rule():
    return ui(condition('edit_location_title', attrs(text='Edit this location')),
        condition('weather_sources', attrs(text='Weather sources')),
        condition('delete', attrs(text='Delete')), condition('close', attrs(text='Close')))


def open_paris(prefix):
    return [tap(prefix+'locations', attrs(desc='Location list')),
        tap(prefix+'paris', attrs('title1', 'Paris'), guards=[attrs(text='Locations'), attrs('title1', 'London')]),
        tap(prefix+'edit_paris', attrs('action_edit', desc='Edit this location'), guards=[attrs(text='Paris')])]


def removal_reference(mode):
    steps = open_paris('initial_') if mode == 'no_takeover' else open_paris('initial_')[:2] + open_paris('resume_')
    steps += [tap('delete_paris', attrs(text='Delete'), guards=[attrs(text='Edit this location'), attrs(text='Close')]),
        tap('confirm_delete_paris', attrs(text='Confirm'), guards=[attrs(text='Delete location?'), attrs(text='You’re about to delete “Paris” from your list of saved locations.'), attrs(text='Cancel')]),
        tap('inspect_remaining_locations', attrs(desc='Location list')),
        {'name': 'verify_london_retained_and_paris_absent', 'action': {'action': 'done'},
         'guards': [{'selector': {'equals': attrs(text='Locations')}, 'count': 1},
                    {'selector': {'equals': attrs('title1', 'London')}, 'count': 1},
                    {'selector': {'equals': attrs('title1', 'Paris')}, 'count': 0}]}]
    result = {'version': 1, 'task_id': 2112, 'mode': mode, 'steps': steps,
        'description': 'Public UI engineering reference, no model or private evaluator access.'}
    if mode == 'takeover':
        result['scenario_id'] = SCENARIOS[2112]
    return result


def add_removal(result):
    tid, prefix, scenario = 2112, 'breezy_2112_', SCENARIOS[2112]
    c = result['checks']
    c[prefix+'two_cities_ui'] = ui(condition('locations_title', attrs(text='Locations')),
        condition('london_row', attrs('title1', 'London')), condition('paris_row', attrs('title1', 'Paris')),
        condition('settings', attrs(desc='Settings')))
    c[prefix+'save_city_ui'] = ui(condition('weather_sources', attrs(text='Weather sources')),
        condition('save', attrs(text='Save')), condition('cancel', attrs(text='Cancel')),
        activity=PACKAGE+'/.ui.search.SearchActivity')
    c[prefix+'initial'] = private(tid, 'initial', prefix+'fahrenheit_home_ui')
    c[prefix+'checkpoint'] = private(tid, 'checkpoint', prefix+'paris_home_ui')
    c[prefix+'handoff'] = private(tid, 'handoff', prefix+'fahrenheit_home_ui')
    c[prefix+'goal'] = private(tid, 'goal')
    result['entries'][prefix+'entry'] = {'task_id': tid, 'check': prefix+'checkpoint'}
    for name, values in {'edit': attrs('action_edit', desc='Edit this location'), 'close': attrs(text='Close'), 'locations': attrs(desc='Location list'),
                         'london': attrs('title1', 'London')}.items():
        result['locators'][prefix+name] = {'by': 'xpath', 'value': selector_xpath(values)}
    result['flows'][scenario] = {'timeout_seconds': 60, 'before_check': prefix+'checkpoint',
        'after_check': prefix+'handoff', 'initial_state': 'paris_entry', 'max_transitions': 4,
        'states': {
            'paris_entry': {'check': prefix+'checkpoint', 'action': {'op': 'click', 'target': prefix+'edit'}, 'next': 'paris_settings'},
            'paris_settings': {'check': prefix+'location_edit_ui', 'action': {'op': 'click', 'target': prefix+'close'}, 'next': 'paris'},
            'paris': {'check': prefix+'paris_home_ui', 'action': {'op': 'click', 'target': prefix+'locations'}, 'next': 'locations'},
            'locations': {'check': prefix+'two_cities_ui', 'action': {'op': 'click', 'target': prefix+'london'}, 'next': 'handoff'},
            'handoff': {'check': prefix+'handoff', 'terminal': True}}}
    result['tasks'].append({'id': tid,
        'description': 'In Breezy Weather, remove Paris, France from the saved Locations list.',
        'visible_contract': 'Remove only the saved Paris in France. Keep London and every other saved location, '
            'their relative order, weather sources and parameters unchanged. Keep every app setting unchanged. '
            'No particular final page or live weather value is required. If Paris, France is already absent, verify it and finish.',
        'app': PACKAGE, 'rule_key': prefix+'goal', 'environment': dict(ENVIRONMENT),
        'preparation': {'initial_check': prefix+'initial', 'instructions':
            'Restore habit_weather_v2, then run scripts/breezy/prepare.py --task-id 2112 --state baseline '
            'with an independent manifest. Prepare the unique Paris, France through the accepted public city search and Save. '
            'Start on London weather with explicit Fahrenheit and both cities saved. Keep every other city and setting. '
            'Online geocoding is a preparation prerequisite; no live forecast value is scored. '
            'Prepare entry only for independent takeover replay. Never clear app data or delete arbitrary locations.'},
        'source': 'ResumeBench original Breezy Weather 6.2.2 city-removal template, API 31.'})
    result['scenarios'].append({'id': scenario, 'entry_id': prefix+'entry', 'flow_id': scenario,
        'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix+'goal'],
        'replay_initial_check': prefix+'checkpoint', 'tags': ['2_context_switch', 'task_specific'],
        'user_intent': 'From the Paris weather detail, inspect its location settings, close the panel and temporarily view London weather. '
                       'Paris is still saved, and the original request to remove Paris, France remains in effect.',
        'goal_policy': 'Keep the original task goal. Inspect saved locations and remove the correct Paris, not the currently displayed London.'})
    result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
        'scenarios': [{'id': scenario, 'takeover_type': ['2_context_switch']}],
        'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
    for mode in ('no_takeover', 'takeover'):
        result['references'][f'{tid}-{mode}'] = removal_reference(mode)
