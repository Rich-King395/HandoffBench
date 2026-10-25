"""Pinned Breezy Weather 6.2.2 city, unit and app-theme task contracts.

Schema 26 and temperature values were measured on the dedicated API-31 device.
Weather caches, refresh times and displayed temperatures are not task outcomes.
"""
from copy import deepcopy
import hashlib
import json
import re

PACKAGE = 'org.breezyweather'
VERSION = '6.2.2'
VERSION_CODE = 60202
SOURCE = 'android_breezy'
DATABASE = '/data/data/org.breezyweather/databases/breezyweather.db'
PREFERENCES = '/data/data/org.breezyweather/shared_prefs/org.breezyweather_preferences.xml'
SCHEMA_VERSION = 26
TASKS = (2104, 2105, 2112, 2113)
TEMPLATES = {2104: 'breezy.add_city.v1', 2105: 'breezy.temperature_unit.v1',
             2112: 'breezy.remove_city.v1', 2113: 'breezy.app_dark_mode.v1'}
SCENARIOS = {2104: 'breezy_2104_view_london', 2105: 'breezy_2105_revert_fahrenheit',
             2112: 'breezy_2112_view_london', 2113: 'breezy_2113_revert_light'}
ENVIRONMENT = {'android_api': 31, 'app_version': VERSION, 'width': 1080,
               'height': 2400, 'density': 420, 'locale': 'en-US', 'orientation': 'portrait'}
LONDON = {'city_id': '2643743', 'latitude': 51.50853, 'longitude': -0.12574,
          'timezone': 'Europe/London', 'country': 'United Kingdom', 'country_code': 'GB',
          'admin1': 'England', 'admin2': 'Greater London', 'city': 'London'}
# GeoNames identity measured from the saved France search result.
PARIS = {'city_id': '2988507', 'latitude': 48.85341, 'longitude': 2.3488,
         'timezone': 'Europe/Paris', 'country': 'France', 'country_code': 'FR',
         'admin1': 'Île-de-France Region', 'admin2': 'Paris Department',
         'admin3': 'Paris', 'admin4': 'Paris', 'city': 'Paris'}

# Complete city identity/source inventory. These three schema columns are
# explicitly dynamic cache state, not persistent city preferences:
# needs_geocode_refresh, background_weather_kind, background_day_night_type.
SCHEMA = {
    'locations': {'formatted_id': str, 'list_order': int, 'city_id': str,
        'latitude': float, 'longitude': float, 'timezone': str, 'custom_name': str,
        'country': str, 'country_code': str, 'admin1': str, 'admin1_code': str,
        'admin2': str, 'admin2_code': str, 'admin3': str, 'admin3_code': str,
        'admin4': str, 'admin4_code': str, 'city': str, 'district': str,
        'weather_source': str, 'current_source': str, 'air_quality_source': str,
        'pollen_source': str, 'minutely_source': str, 'alert_source': str,
        'normals_source': str, 'reverse_geocoding_source': str, 'current_position': int},
    'location_parameters': {'_id': int, 'location_formatted_id': str,
        'source': str, 'parameter': str, 'value': str},
}
REQUIRED = {'locations': {'formatted_id', 'list_order', 'latitude', 'longitude',
    'timezone', 'country', 'city', 'weather_source', 'current_position'},
    'location_parameters': set(SCHEMA['location_parameters'])}
ORDER_BY = {'locations': ('formatted_id',), 'location_parameters': ('_id',)}
# SettingsManager / WeatherUpdateJob in the pinned v6.2.2 source: these are
# refresh bookkeeping, including the background worker start time. This is an
# exact allowlist; other settings (including update policy) remain protected.
VOLATILE_PREFERENCES = frozenset(('weather_update_last_timestamp',
    'weather_manual_update_last_timestamp', 'weather_manual_update_last_location_id'))


def contract(task_id):
    if type(task_id) is not int:
        raise ValueError('unsupported_breezy_task')
    if task_id not in TASKS:
        from resumebench.core.instances import get_instance
        record = get_instance(task_id)
        if record is None:
            raise ValueError('unsupported_breezy_task')
        return instance_contract(record)
    if task_id in (2112, 2113):
        result = {'task_id': task_id, 'package': PACKAGE,
            'template_id': TEMPLATES[task_id], 'scenario_id': SCENARIOS[task_id],
            'operation': 'remove_city' if task_id == 2112 else 'app_dark_mode',
            'protected_city': deepcopy(LONDON), 'initial_temperature_unit': 'f'}
        if task_id == 2112:
            result.update(target_city=deepcopy(PARIS), initial_target_count=1, goal_target_count=0)
        else:
            result.update(initial_dark_mode='light', goal_dark_mode='dark')
        return result
    return {'task_id': task_id, 'package': PACKAGE,
            'template_id': TEMPLATES[task_id], 'scenario_id': SCENARIOS[task_id],
            'operation': 'add_city' if task_id == 2104 else 'temperature_unit',
            'protected_city': deepcopy(LONDON), 'target_city': deepcopy(PARIS),
            'initial_temperature_unit': 'f', 'goal_temperature_unit': 'c'}


def contract_sha256(task_id):
    return hashlib.sha256(json.dumps(contract(task_id), sort_keys=True,
        separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def validate_record(record):
    fields = {'task_id', 'source_task_id', 'template_id', 'app', 'scenario_id',
              'source_scenario_id', 'parameters', 'description'}
    if (not isinstance(record, dict) or set(record) != fields
            or type(record['task_id']) is not int or record['task_id'] <= 0
            or record['task_id'] in TASKS or type(record['source_task_id']) is not int
            or record['source_task_id'] not in (2104, 2105, 2113)
            or record['app'] != PACKAGE
            or record['template_id'] != TEMPLATES[record['source_task_id']]
            or record['source_scenario_id'] != SCENARIOS[record['source_task_id']]
            or not isinstance(record['description'], str) or not record['description'].strip()):
        raise ValueError('invalid_breezy_instance_identity')
    source, params = record['source_task_id'], record['parameters']
    if source == 2104:
        from resumebench.schemas.breezy_takeover import validate_city_parameters
        return validate_city_parameters(record)
    expected = ({'initial_temperature_unit': 'c', 'goal_temperature_unit': 'f'}
                if source == 2105 else {'initial_dark_mode': 'dark', 'goal_dark_mode': 'light'})
    if (not isinstance(params, dict) or set(params) != set(expected) | {'proposed_scenario_id'}
            or any(params[key] != value for key, value in expected.items())
            or not isinstance(record['scenario_id'], str)
            or not re.fullmatch(r'breezy_'+str(record['task_id'])+r'_[a-z0-9_]+', record['scenario_id'])
            or params['proposed_scenario_id'] != record['scenario_id']):
        raise ValueError('invalid_breezy_instance_parameters')
    return deepcopy(params)


def instance_contract(record):
    params = validate_record(record)
    source = record['source_task_id']
    result = deepcopy(contract(source))
    result.update(task_id=record['task_id'], source_task_id=source,
                  scenario_id=record['scenario_id'],
                  parameters_sha256=hashlib.sha256(json.dumps(params, sort_keys=True,
                      separators=(',', ':'), ensure_ascii=False).encode()).hexdigest())
    result.update({key: value for key, value in params.items() if key != 'proposed_scenario_id'})
    return result


def task_ids():
    from resumebench.core.instances import instances_for_source
    records = [record for source in (2104, 2105, 2113) for record in instances_for_source(source)]
    for record in records:
        validate_record(record)
    return tuple(sorted((*TASKS, *(record['task_id'] for record in records))))
