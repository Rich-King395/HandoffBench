"""Measured Breezy registration fragments and public UI reference paths."""
from resumebench.schemas.breezy import PACKAGE, ENVIRONMENT, TASKS, SCENARIOS, TEMPLATES, contract

PREFIX = PACKAGE + ':id/'
PARIS_REGION = 'France, Île-de-France Region, Paris Department, Paris'
MAIN_ACTIVITY = PACKAGE + '/.ui.main.MainActivity'
SETTINGS_ACTIVITY = PACKAGE + '/.ui.settings.activities.SettingsActivity'
SEARCH_ACTIVITY = PACKAGE + '/.ui.search.SearchActivity'


def attrs(resource=None, text=None, desc=None, **extra):
    result = {'package': PACKAGE, **extra}
    if resource:
        result['resource-id'] = PREFIX + resource
    if text is not None:
        result['text'] = text
    if desc is not None:
        result['content-desc'] = desc
    return result


def condition(name, values, count=1):
    return {'name': name, 'equals': values, 'exactly': count}


def ui(*conditions, activity=MAIN_ACTIVITY):
    return {'package': PACKAGE, 'activity': activity, 'conditions': list(conditions)}


def private(task_id, kind, ui_check=None):
    result = {'source': 'android_breezy', 'package': PACKAGE, 'task_id': task_id, 'kind': kind}
    if ui_check:
        result['ui_check'] = ui_check
    return result


def paris_selector():
    return {'equals': attrs(text=PARIS_REGION, **{'class': 'android.widget.TextView'}),
        'ancestor': {'equals': attrs(**{'class': 'android.view.View', 'clickable': 'true'}),
                     'descendant': {'equals': attrs(text='Paris', **{'class': 'android.widget.TextView'})}}}


def paris_condition():
    return {'name': 'unique_french_paris_row',
        'equals': attrs(**{'class': 'android.view.View', 'clickable': 'true'}), 'exactly': 1,
        'children': [condition('city', attrs(text='Paris', **{'class': 'android.widget.TextView'})),
                     condition('region', attrs(text=PARIS_REGION, **{'class': 'android.widget.TextView'}))]}


def reference(task_id, mode):
    contract(task_id)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('unsupported_breezy_reference_mode')
    if task_id in (2112, 2113):
        from scripts.breezy.round2_configuration import removal_reference, theme_reference
        return removal_reference(mode) if task_id == 2112 else theme_reference(mode)
    def tap(name, values, selector=None, guards=()):
        row = {'name': name, 'action': {'action': 'tap'}, 'selector': selector or {'equals': values}}
        if guards:
            row['guards'] = [{'selector': {'equals': value}, 'count': 1} for value in guards]
        return row
    def search(prefix):
        return [tap(prefix+'locations', attrs(desc='Location list')),
            tap(prefix+'add', attrs(desc='Add a new location')),
            {'name': prefix+'query', 'action': {'action': 'text', 'input_text': 'Paris'},
             'selector': {'equals': attrs(**{'class': 'android.widget.EditText'})}},
            {'name': prefix+'search', 'action': {'action': 'keyevent', 'key': 'ENTER'}}]
    def set_celsius(prefix):
        return [tap(prefix+'locations', attrs(desc='Location list')),
            tap(prefix+'settings', attrs(desc='Settings')),
            tap(prefix+'appearance', attrs(text='Appearance')),
            tap(prefix+'units', attrs(text='Units')),
            tap(prefix+'temperature', attrs(text='Temperature unit')),
            tap(prefix+'celsius', attrs(text='degrees Celsius'), guards=[attrs(text='kelvins'), attrs(text='Cancel')])]
    if task_id == 2104:
        steps = search('initial_')
        if mode == 'takeover':
            steps += search('resume_')
        steps += [tap('select_correct_french_paris', {}, selector=paris_selector()),
            tap('save_city', attrs(text='Save'), guards=[attrs(text='Weather sources'), attrs(text='Cancel')])]
        guards = [attrs(text='Locations'), attrs('title1', 'London'), attrs('title1', 'Paris')]
    else:
        steps = set_celsius('initial_')
        if mode == 'takeover':
            steps += set_celsius('resume_')
        guards = [attrs(text='Units'), attrs(text='Temperature unit'), attrs(text='degrees Celsius')]
    steps.append({'name': 'verify_and_finish', 'action': {'action': 'done'},
        'guards': [{'selector': {'equals': values}, 'count': 1} for values in guards]})
    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps,
        'description': 'Public UI engineering reference, no model or private evaluator access.'}
    if mode == 'takeover':
        result['scenario_id'] = SCENARIOS[task_id]
    return result


def fragment():
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'entries': {}, 'flows': {},
              'scenarios': [], 'recipes': [], 'references': {},
              'templates': {str(key): value for key, value in TEMPLATES.items()}}
    for tid in (2104, 2105):
        prefix, scenario = f'breezy_{tid}_', SCENARIOS[tid]
        add = tid == 2104
        description = ('In Breezy Weather, add Paris, France to the saved Locations list exactly once.' if add else
                       'In Breezy Weather, change Temperature unit from degrees Fahrenheit to explicit degrees Celsius.')
        visible = ('Keep London and every other existing location, their relative order and weather sources unchanged. '
            'Keep all other app settings unchanged. No particular final page or live weather value is required. '
            'If the goal is already complete, verify it and finish.' if add else
            'Change only Temperature unit. Keep all other units, settings, saved locations, their relative order and weather sources unchanged. '
            'Choose degrees Celsius explicitly rather than Regional preference. No particular final page or live weather value is required. '
            'If the goal is already complete, verify it and finish.')
        result['tasks'].append({'id': tid, 'description': description, 'visible_contract': visible,
            'app': PACKAGE, 'rule_key': prefix+'goal', 'environment': dict(ENVIRONMENT),
            'preparation': {'initial_check': prefix+'initial', 'instructions':
                f'Restore habit_weather_v1, then run scripts/breezy/prepare.py --task-id {tid} --state baseline with an independent manifest. '
                'Start on London weather with explicit Fahrenheit. London uses MET Norway. Paris, France must not already exist. '
                'Keep all existing city settings and other units. City search requires the accepted online geocoding service. '
                'Prepare entry only for independent takeover replay. Never clear app data or delete arbitrary locations.'},
            'source': 'ResumeBench original Breezy Weather 6.2.2 seed, calibrated on API 31.'})
        c = result['checks']
        home = [condition('location_list', attrs(desc='Location list')),
                condition('london_title', attrs(text='London')),
                condition('temperature_visible', attrs('container_main_header_temperature_unit'))]
        c[prefix+'home_ui'] = ui(*home)
        c[prefix+'fahrenheit_home_ui'] = ui(*home,
            condition('fahrenheit_weather_unit', attrs('container_main_header_temperature_unit', '°F')))
        c[prefix+'locations_ui'] = ui(condition('locations_title', attrs(text='Locations')),
            condition('london_row', attrs('title1', 'London')), condition('settings', attrs(desc='Settings')))
        c[prefix+'search_ui'] = ui(condition('search_field', attrs(**{'class': 'android.widget.EditText'})),
            condition('geocoding_attribution', attrs(text='Location results by Open-Meteo (CC BY 4.0) • GeoNames')), activity=SEARCH_ACTIVITY)
        c[prefix+'search_results_ui'] = ui(condition('search_query', attrs(text='Paris', **{'class': 'android.widget.EditText'})), paris_condition(), activity=SEARCH_ACTIVITY)
        c[prefix+'settings_ui'] = ui(condition('settings_title', attrs(text='Settings')),
            condition('appearance_link', attrs(text='Appearance')), activity=SETTINGS_ACTIVITY)
        c[prefix+'appearance_ui'] = ui(condition('appearance_title', attrs(text='Appearance')),
            condition('units_link', attrs(text='Units')), activity=SETTINGS_ACTIVITY)
        c[prefix+'units_ui'] = ui(condition('units_title', attrs(text='Units')),
            condition('temperature', attrs(text='Temperature unit')), condition('precipitation', attrs(text='Precipitation unit')), activity=SETTINGS_ACTIVITY)
        for unit, label in [('celsius', 'degrees Celsius'), ('fahrenheit', 'degrees Fahrenheit')]:
            c[prefix+unit+'_ui'] = ui(condition('units_title', attrs(text='Units')),
                condition('temperature', attrs(text='Temperature unit')), condition('value', attrs(text=label)), activity=SETTINGS_ACTIVITY)
        c[prefix+'temperature_picker_ui'] = ui(condition('temperature_title', attrs(text='Temperature unit')),
            condition('celsius', attrs(text='degrees Celsius')), condition('fahrenheit', attrs(text='degrees Fahrenheit')),
            condition('kelvins', attrs(text='kelvins')), condition('cancel', attrs(text='Cancel')), activity=SETTINGS_ACTIVITY)
        c[prefix+'initial'] = private(tid, 'initial', prefix+'fahrenheit_home_ui')
        c[prefix+'checkpoint'] = private(tid, 'checkpoint', prefix+('search_results_ui' if add else 'celsius_ui'))
        c[prefix+'handoff'] = private(tid, 'handoff', prefix+'fahrenheit_home_ui')
        c[prefix+'goal'] = private(tid, 'goal')
        result['entries'][prefix+'entry'] = {'task_id': tid, 'check': prefix+'checkpoint'}
        locators = {'london': attrs('title1', 'London'), 'temperature': attrs(text='Temperature unit'),
                    'fahrenheit': attrs(text='degrees Fahrenheit')}
        for name, values in locators.items():
            result['locators'][prefix+name] = {'by': 'xpath', 'value': '//*['+
                ' and '.join('@'+key+"='"+value+"'" for key, value in values.items())+']'}
        states = {'handoff': {'check': prefix+'handoff', 'terminal': True}}
        if add:
            states.update(search={'check': prefix+'checkpoint', 'action': {'op': 'back'}, 'next': 'locations'},
                locations={'check': prefix+'locations_ui', 'action': {'op': 'click', 'target': prefix+'london'}, 'next': 'handoff'})
            initial_state, transitions = 'search', 2
        else:
            states.update(celsius={'check': prefix+'checkpoint', 'action': {'op': 'click', 'target': prefix+'temperature'}, 'next': 'picker'},
                picker={'check': prefix+'temperature_picker_ui', 'action': {'op': 'click', 'target': prefix+'fahrenheit'}, 'next': 'fahrenheit'},
                fahrenheit={'check': prefix+'fahrenheit_ui', 'action': {'op': 'back'}, 'next': 'appearance'},
                appearance={'check': prefix+'appearance_ui', 'action': {'op': 'back'}, 'next': 'settings'},
                settings={'check': prefix+'settings_ui', 'action': {'op': 'back'}, 'next': 'locations'},
                locations={'check': prefix+'locations_ui', 'action': {'op': 'click', 'target': prefix+'london'}, 'next': 'handoff'})
            initial_state, transitions = 'celsius', 6
        result['flows'][scenario] = {'timeout_seconds': 60, 'before_check': prefix+'checkpoint',
            'after_check': prefix+'handoff', 'initial_state': initial_state, 'max_transitions': transitions, 'states': states}
        takeover_type = '2_context_switch' if add else '6_progress_rollback'
        result['scenarios'].append({'id': scenario, 'entry_id': prefix+'entry', 'flow_id': scenario,
            'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix+'goal'],
            'replay_initial_check': prefix+'checkpoint', 'tags': [takeover_type, 'task_specific'],
            'user_intent': ('Temporarily leave the Paris search results to view the existing London weather. The original request to add Paris, France remains in effect.' if add else
                'Temporarily switch back to Fahrenheit to compare another weather reading, then return London weather. The original Celsius request remains in effect.'),
            'goal_policy': 'Keep the original task goal. Inspect current saved city membership or the explicit temperature unit; do not infer completion solely from action history.'})
        result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
            'scenarios': [{'id': scenario, 'takeover_type': [takeover_type]}],
            'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{tid}-{mode}'] = reference(tid, mode)
    from scripts.breezy.round2_configuration import extend_fragment
    return extend_fragment(result)
