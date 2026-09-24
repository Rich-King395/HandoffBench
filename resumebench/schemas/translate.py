"""Contracts for the pinned, signed-out Google Translate offline seeds.

Text identities use exact NFC Unicode; whitespace and punctuation are meaningful.
Task 2100 starts without the target in saved phrases *or* translation history.
Task 2101 starts with both saved phrases. Replay checkpoints are separate.
"""
from copy import deepcopy
import hashlib
import json
import re
import unicodedata

PACKAGE = 'com.google.android.apps.translate'
VERSION = '10.36.61.982514042.1-release'
VERSION_CODE = 700998244
SOURCE = 'android_translate'
SCHEMA_VERSION = 2
LEGACY_TASKS = (2100, 2101)
ROUND2_TASKS = (2108, 2109)
TASKS = LEGACY_TASKS + ROUND2_TASKS
CLIPBOARD_PLACEHOLDER = "ResumeBench clipboard baseline 2108"
TEMPLATES = {2100: 'translate.save_offline_phrase.v1',
             2101: 'translate.remove_saved_phrase.v1',
             2108: 'translate.copy_translation.v1',
             2109: 'translate.delete_local_history.v1'}
SCENARIOS = {2100: 'translate_2100_unsave_completed_phrase',
             2101: 'translate_2101_complete_remove_phrase',
             2108: 'translate_2108_copy_another_phrase',
             2109: 'translate_2109_complete_delete_history'}
TARGET = {'sl': 'en', 'tl': 'es', 'input': 'The train leaves at noon.',
          'output': 'El tren sale al mediodía.'}
PROTECTED = {'sl': 'en', 'tl': 'zh-CN', 'input': 'Please open the window.',
             'output': '请打开窗户。'}
ENVIRONMENT = {'android_api': 31, 'app_version': VERSION, 'width': 1080,
               'height': 2400, 'density': 420, 'locale': 'en-US', 'orientation': 'portrait'}
# Observed on the pinned native x86_64 release, never inferred from UI labels.
FIELDS = {'id': str, 'sl': str, 'tl': str, 'input': str, 'output': str,
          'translation': str, 'created': int, 'accessed': int,
          'languageCodeScheme': int}


def normalize(value):
    return unicodedata.normalize('NFC', value)


def validate_record(record):
    fields = {'task_id', 'source_task_id', 'template_id', 'app', 'scenario_id',
              'source_scenario_id', 'parameters', 'description'}
    if (not isinstance(record, dict) or set(record) != fields
            or type(record['task_id']) is not int or record['task_id'] <= 0
            or record['task_id'] in TASKS or type(record['source_task_id']) is not int
            or record['source_task_id'] not in LEGACY_TASKS
            or record['template_id'] != TEMPLATES[record['source_task_id']]
            or record['source_scenario_id'] != SCENARIOS[record['source_task_id']]
            or record['app'] != PACKAGE or not isinstance(record['description'], str)
            or not record['description'].strip()):
        raise ValueError('invalid_translate_instance_identity')
    params = record['parameters']
    if (not isinstance(params, dict)
            or set(params) != {'source_text', 'translated_text', 'proposed_scenario_id'}
            or not isinstance(record['scenario_id'], str)
            or not re.fullmatch(r'translate_'+str(record['task_id'])+r'_[a-z0-9_]+', record['scenario_id'])
            or params['proposed_scenario_id'] != record['scenario_id']):
        raise ValueError('invalid_translate_instance_parameters')
    for key in ('source_text', 'translated_text'):
        value = params[key]
        if (not isinstance(value, str) or not value or len(value) > 120
                or value != value.strip() or normalize(value) != value
                or any(ord(c) < 32 or c in "\"'<>" for c in value)):
            raise ValueError('invalid_translate_instance_phrase')
    if params['source_text'] in (TARGET['input'], PROTECTED['input']):
        raise ValueError('translate_instance_target_must_differ_from_seed_and_protection')
    return deepcopy(params)


def instance_contract(record):
    params = validate_record(record)
    source = record['source_task_id']
    return {'task_id': record['task_id'], 'source_task_id': source,
            'target': {'sl': 'en', 'tl': 'es', 'input': params['source_text'],
                       'output': params['translated_text']},
            'protected': deepcopy(PROTECTED),
            'operation': 'save' if source == 2100 else 'remove',
            'template_id': record['template_id'], 'scenario_id': record['scenario_id']}


def contract(task_id):
    if type(task_id) is not int:
        raise ValueError('unsupported_translate_task')
    if task_id not in TASKS:
        from resumebench.core.instances import get_instance
        record = get_instance(task_id)
        if record is None:
            raise ValueError('unsupported_translate_task')
        return instance_contract(record)
    result = {'task_id': task_id, 'target': deepcopy(TARGET), 'protected': deepcopy(PROTECTED),
            'operation': {2100: 'save', 2101: 'remove',
                          2108: 'copy_translation', 2109: 'delete_history'}[task_id],
            'template_id': TEMPLATES[task_id], 'scenario_id': SCENARIOS[task_id]}
    if task_id == 2108:
        result['history_view_policy'] = {'phrases': ['target', 'protected'],
                                         'allowed_revisit_fields': ['id', 'created', 'accessed']}
    return result


def task_ids():
    from resumebench.core.instances import instances_for_source
    records = [record for source in LEGACY_TASKS for record in instances_for_source(source)]
    for record in records:
        validate_record(record)
    return (*TASKS, *(record['task_id'] for record in records))


def contract_sha256(task_id):
    return hashlib.sha256(json.dumps(contract(task_id), sort_keys=True,
                         separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()

DATABASES = {name: f'/data/data/{PACKAGE}/databases/{filename}'
             for name, filename in (('saved', 'favoritedb_sql'), ('history', 'historydb_sql'),
                                    ('cloud', 'phrasebookdb'))}
