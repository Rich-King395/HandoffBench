"""Parameter validation for add-city takeover variants; old seeds are unchanged."""
from copy import deepcopy
import math
import re


def validate_city_parameters(record):
    params = record['parameters']
    if not isinstance(params, dict):
        raise ValueError('invalid_breezy_city_parameters')
    extra = {'initial_dark_mode', 'user_dark_mode'} if params.get('takeover_variant') == 'additional_theme' else set()
    target = params.get('target_city')
    required = {'city_id', 'city', 'country', 'country_code', 'timezone', 'latitude', 'longitude'}
    if (set(params) != {'target_city', 'search_region', 'takeover_variant', 'proposed_scenario_id'} | extra
            or params['takeover_variant'] not in ('rollback_city', 'additional_theme')
            or not isinstance(target, dict) or not required <= set(target)
            or set(target) - required - {'admin1', 'admin2', 'admin3', 'admin4'}
            or any(not isinstance(value, str) or not value.strip() for key, value in target.items()
                   if key not in ('latitude', 'longitude'))
            or any(type(target[k]) not in (int, float) or not math.isfinite(target[k]) for k in ('latitude', 'longitude'))
            or not -90 <= target['latitude'] <= 90 or not -180 <= target['longitude'] <= 180
            or not re.fullmatch(r'[1-9][0-9]*', target['city_id'])
            or not re.fullmatch(r'[A-Z]{2}', target['country_code'])
            or target['city'] in ('London', 'Paris')
            or not isinstance(params['search_region'], str) or not params['search_region'].strip()
            or params['search_region'].split(', ')[0] != target['country']
            or extra and (params['initial_dark_mode'], params['user_dark_mode']) != ('light', 'dark')
            or not isinstance(record['scenario_id'], str)
            or not re.fullmatch(r'breezy_'+str(record['task_id'])+r'_[a-z0-9_]+', record['scenario_id'])
            or params['proposed_scenario_id'] != record['scenario_id']):
        raise ValueError('invalid_breezy_city_parameters')
    return deepcopy(params)
