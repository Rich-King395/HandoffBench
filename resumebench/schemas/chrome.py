"""Pinned Chrome operations and explicitly bound parameter instances."""

from copy import deepcopy
import re

from resumebench.core.instances import get_instance, instances_for_source, semantic_digest, SEED_TEMPLATE_IDS, TEMPLATES as INSTANCE_TEMPLATES

PACKAGE = 'com.android.chrome'
SOURCE = 'android_chrome'
VERSION = '91.0.4472.114'
BOOKMARKS = '/data/data/com.android.chrome/app_chrome/Default/Bookmarks'
TASKS = (2082, 2083)
TARGET = {'name': 'ResumeBench Travel Checklist', 'url': 'http://127.0.0.1:8765/travel.html'}
PROTECTED = {'name': 'ResumeBench Weekend Reading', 'url': 'http://127.0.0.1:8765/weekend.html'}
ENVIRONMENT = {'android_api': 31, 'app_version': VERSION, 'width': 1080,
               'height': 2400, 'density': 420, 'locale': 'en-US', 'orientation': 'portrait'}

TEMPLATES = {2082: 'chrome.save_bookmark.v1', 2083: 'chrome.delete_bookmark.v1'}
SCENARIOS = {2082: 'chrome_2082_inspect_other_tab', 2083: 'chrome_2083_finish_delete_bookmark'}
EXTENSIONS = {
    2090: {'operation': 'rename', 'template_id': 'chrome.rename_bookmark.v1',
           'scenario_id': 'chrome_2090_inspect_reading_bookmark',
           'target': {'name': 'ResumeBench Quick Meals', 'url': 'http://127.0.0.1:8765/meals-2090.html'},
           'protected': {'name': 'ResumeBench Daily Reading 2090', 'url': 'http://127.0.0.1:8765/daily-2090.html'},
           'new_name': 'ResumeBench Dinner Ideas'},
    2091: {'operation': 'move', 'template_id': 'chrome.move_bookmark.v1',
           'scenario_id': 'chrome_2091_move_bookmark_back',
           'target': {'name': 'ResumeBench City Guide', 'url': 'http://127.0.0.1:8765/city-2091.html'},
           'protected': {'name': 'ResumeBench Daily Reading 2091', 'url': 'http://127.0.0.1:8765/daily-2091.html'},
           'folder_name': 'ResumeBench Travel'},
}

TEMPLATES.update({tid: spec['template_id'] for tid, spec in EXTENSIONS.items()})
SCENARIOS.update({tid: spec['scenario_id'] for tid, spec in EXTENSIONS.items()})


class ChromeSpecError(ValueError):
    pass


def validate_record(record):
    """Validate all object identities before rendering, reading or preparation.

    Fixture URLs stay on the declared loopback service and include the real
    task ID. Titles deliberately exclude XPath quoting metacharacters.
    """
    fields = {'task_id', 'source_task_id', 'template_id', 'app', 'scenario_id',
              'source_scenario_id', 'parameters', 'description'}
    if not isinstance(record, dict) or set(record) != fields:
        raise ChromeSpecError('invalid_chrome_instance_record')
    tid, source = record['task_id'], record['source_task_id']
    params = record.get('parameters')
    variant = params.get('takeover_variant') if isinstance(params, dict) else None
    if type(source) is not int or (variant is not None and not isinstance(variant, str)):
        raise ChromeSpecError('invalid_chrome_instance_identity')
    variants = {'rollback_save': {2082}, 'rollback_delete': {2083},
                'rollback_rename': {2090}, 'rollback_move': {2091},
                'additional_title': {2082, 2083, 2090}}
    scenario = (f'chrome_{tid}_{variant}' if variant in variants else
                SCENARIOS.get(source, '').replace(str(source), str(tid)))
    if (type(tid) is not int or tid <= 2085 or tid in SEED_TEMPLATE_IDS or tid in INSTANCE_TEMPLATES or type(source) is not int or source not in (*TASKS,*EXTENSIONS)
            or record['app'] != PACKAGE or record['template_id'] != TEMPLATES[source]
            or record['source_scenario_id'] != SCENARIOS[source]
            or record['scenario_id'] != scenario
            or not isinstance(record['description'], str) or not record['description'].strip()):
        raise ChromeSpecError('invalid_chrome_instance_identity')
    fields = {'target', 'protected', 'environment', 'proposed_scenario_id'}
    if variant is not None:
        if variant not in variants or source not in variants[variant]:
            raise ChromeSpecError('invalid_chrome_takeover_variant')
        fields.add('takeover_variant')
        if variant == 'additional_title':
            fields.add('protected_new_name')
    extra = 'new_name' if source == 2090 else ('folder_name' if source == 2091 else None)
    if extra:
        fields.add(extra)
    if (not isinstance(params, dict) or set(params) != fields
            or params['environment'] != ENVIRONMENT
            or any(type(params['environment'][key]) is not type(value) for key, value in ENVIRONMENT.items())
            or params['proposed_scenario_id'] != record['scenario_id']):
        raise ChromeSpecError('invalid_chrome_instance_parameters')
    for key in ('target', 'protected'):
        obj = params[key]
        if (not isinstance(obj, dict) or set(obj) != {'name', 'url'}
                or not isinstance(obj['name'], str)
                or re.fullmatch(r'ResumeBench [A-Za-z0-9][A-Za-z0-9 -]{2,62}', obj['name']) is None
                or not isinstance(obj['url'], str)
                or re.fullmatch(r'http://127\.0\.0\.1:8765/[a-z][a-z0-9-]*-' + str(tid) + r'\.html', obj['url']) is None):
            raise ChromeSpecError('invalid_chrome_instance_object')
    if params['target']['url'] == params['protected']['url'] or params['target']['name'] == params['protected']['name']:
        raise ChromeSpecError('chrome_target_and_protected_must_differ')
    if extra and (not isinstance(params[extra], str)
            or re.fullmatch(r'ResumeBench [A-Za-z0-9][A-Za-z0-9 -]{2,62}', params[extra]) is None
            or params[extra] in {params['target']['name'],params['protected']['name']}):
        raise ChromeSpecError('invalid_chrome_instance_operation_parameter')
    if variant == 'additional_title':
        value = params['protected_new_name']
        if (not isinstance(value, str) or re.fullmatch(r'ResumeBench [A-Za-z0-9][A-Za-z0-9 -]{2,62}', value) is None
                or value in {params['target']['name'], params['protected']['name'], params.get('new_name')}):
            raise ChromeSpecError('invalid_chrome_protected_user_title')
    return deepcopy(params)


def spec_from_record(record):
    params = validate_record(record)
    source = record['source_task_id']
    extension = ({'extension': True, 'operation': EXTENSIONS[source]['operation'],
                  **{key:params[key] for key in ('new_name','folder_name') if key in params}}
                 if source in EXTENSIONS else {})
    return {'task_id': record['task_id'], 'source_task_id': source,
            'template_id': record['template_id'], 'scenario_id': record['scenario_id'],
            'parameters_sha256': semantic_digest(params), 'instance': True,
            **{key: params[key] for key in ('target', 'protected', 'environment')}, **extension,
            **{key: params[key] for key in ('takeover_variant', 'protected_new_name') if key in params}}


def task_spec(task_id):
    if type(task_id) is not int:
        raise ChromeSpecError('invalid_chrome_task_identity')
    if task_id in EXTENSIONS:
        contract = deepcopy(EXTENSIONS[task_id])
        return {'task_id': task_id, 'source_task_id': task_id, 'instance': False,
                'extension': True, 'parameters_sha256': semantic_digest(contract),
                'environment': deepcopy(ENVIRONMENT), **contract}
    if task_id in TASKS:
        return {'task_id': task_id, 'source_task_id': task_id, 'template_id': TEMPLATES[task_id],
                'scenario_id': SCENARIOS[task_id], 'parameters_sha256': None, 'instance': False,
                'target': deepcopy(TARGET), 'protected': deepcopy(PROTECTED),
                'environment': deepcopy(ENVIRONMENT)}
    record = get_instance(task_id)
    if record is None:
        raise ChromeSpecError('undeclared_chrome_instance')
    return spec_from_record(record)


def chrome_task_ids():
    records = [row for source in (*TASKS,*EXTENSIONS) for row in instances_for_source(source)]
    return (*TASKS, *(spec_from_record(record)['task_id'] for record in records), *EXTENSIONS)
