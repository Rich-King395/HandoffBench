"""Scoped parameter contract for the existing empty-directory operation.

Only the owned root and simple folder name vary; the public control flow and
protected file remain the calibrated 2143 operation.
"""
from copy import deepcopy
import re


def fixture_spec(record):
    from scripts.file_fixture import FixtureError
    tid, p = record.get('task_id'), record.get('parameters', {})
    try:
        folder = p['target_directory']
        environment = {'android_api': 31, 'app_version': '1.6.1', 'width': 1080,
                       'height': 2400, 'density': 420, 'locale': 'en-US', 'orientation': 'portrait'}
        files = {'keep.txt': 'Keep this document unchanged.'}
        if (type(tid) is not int or tid <= 2033 or record['source_task_id'] != 2143
                or record['app'] != 'org.fossify.filemanager'
                or record['template_id'] != 'filemanager.create_directory.v1'
                or record['source_scenario_id'] != 'filemanager_2143_fill_folder_name'
                or record['scenario_id'] != f'filemanager_{tid}_fill_folder_name'
                or p['proposed_scenario_id'] != record['scenario_id']
                or not isinstance(folder, str) or not re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,39}', folder)
                or p['root'] != f'/sdcard/ResumeBench/{tid}'
                or p['canonical_root'] != f'/storage/emulated/0/ResumeBench/{tid}'
                or p['environment'] != environment or p['shared_max_decisions'] != 20
                or p['encoding'] != 'UTF-8' or p['directories'] != ['.']
                or p['goal_directories'] != ['.', folder] or p['allowed_directories'] != ['.', folder]
                or p['initial_files'] != files or p['goal_files'] != files
                or p['preserve_paths'] != ['keep.txt'] or p['allowed_paths'] != ['keep.txt']):
            raise FixtureError('Directory instance differs from its bounded create-directory contract')
    except (KeyError, TypeError, AttributeError) as exc:
        raise FixtureError('Missing or malformed directory instance parameter') from exc
    return {'files': deepcopy(files), 'directories': ['.'],
            'allowed_directories': ['.', folder], 'allowed_paths': ['keep.txt']}


def _substitute(value, tid, folder):
    if isinstance(value, dict):
        return {_substitute(k, tid, folder): _substitute(v, tid, folder) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v, tid, folder) for v in value]
    if isinstance(value, str):
        return value.replace('2143', str(tid)).replace('Reports', folder)
    return tid if type(value) is int and value == 2143 else deepcopy(value)


def build(base, record):
    fixture_spec(record)
    tid, p = record['task_id'], record['parameters']
    source = next(t for t in base['tasks']['tasks'] if t['id'] == 2143)
    sid = record['source_scenario_id']
    scenario = next(s for s in base['scenarios']['scenarios'] if s['id'] == sid)
    recipe = next(r for r in base['recipes']['recipes'] if r['task_id'] == 2143)
    result = {'tasks': [source], 'recipes': [recipe],
              'scenarios': {'entries': {'filemanager_2143_entry': base['scenarios']['entries']['filemanager_2143_entry']},
                            'scenarios': [scenario]},
              'flows': {scenario['flow_id']: base['flows']['flows'][scenario['flow_id']]}}
    for section in ('checks', 'locators'):
        result[section] = {key: value for key, value in base[section][section].items()
                           if key.startswith('filemanager_2143_')}
    result = _substitute(result, tid, p['target_directory'])
    result['tasks'][0].update(description=record['description'],
        source=f'ResumeBench filemanager.create_directory.v1 parameter instance {tid}; source operation 2143; independent device acceptance required.')
    return result


def reference_plan(record, mode):
    fixture_spec(record)
    from scripts.filemanager.seed_operations import reference_plan as seed_reference
    return _substitute(seed_reference(2143, mode), record['task_id'], record['parameters']['target_directory'])
