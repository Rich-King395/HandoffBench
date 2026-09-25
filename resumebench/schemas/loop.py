"""Loop Habit Tracker 2.3.1 / SQLite 25 measured business-state contracts."""
from copy import deepcopy
import hashlib
import json
import re
from resumebench.core.instances import get_instance, instances_for_source, semantic_digest

PACKAGE = 'org.isoron.uhabits'
VERSION = '2.3.1'
SOURCE = 'android_loop'
DATABASE = '/data/data/org.isoron.uhabits/databases/uhabits.db'
SCHEMA_VERSION = 25
TASKS = (2102, 2103, 2110, 2111)
SCENARIOS = {2102: 'loop_2102_complete_creation', 2103: 'loop_2103_discard_rename',
             2110: 'loop_2110_complete_archive', 2111: 'loop_2111_cancel_delete'}
TEMPLATES = {2102: 'loop.create_habit.v1', 2103: 'loop.rename_habit.v1',
             2110: 'loop.archive_habit.v1', 2111: 'loop.delete_habit.v1'}
ENVIRONMENT = {'android_api': 31, 'app_version': VERSION, 'width': 1080, 'height': 2400,
               'density': 420, 'locale': 'en-US', 'orientation': 'portrait'}
SCHEMA = {
    'Habits': {'id': int, 'archived': int, 'color': int, 'description': str,
               'freq_den': int, 'freq_num': int, 'highlight': int, 'name': str,
               'position': int, 'reminder_hour': int, 'reminder_min': int,
               'reminder_days': int, 'type': int, 'target_type': int,
               'target_value': float, 'unit': str, 'question': str, 'uuid': str},
    'Repetitions': {'id': int, 'habit': int, 'timestamp': int, 'value': int, 'notes': str},
}
ORDER_BY = {'Habits': ('id',), 'Repetitions': ('id',)}
# This projection includes every column in both actual business tables. Events
# is an application diagnostic/sync log, not a habit or completion record.
PROTECTED = {'name': 'Water Plants', 'question': 'Did you water the plants?'}
TARGETS = {
    2102: {'name': 'Read 10 Minutes', 'question': 'Did you read for 10 minutes today?'},
    2103: {'name': 'Evening Walk', 'new_name': 'Walk 15 Minutes',
           'question': 'Did you walk this evening?'},
    2110: {'name': 'Evening Walk', 'question': 'Did you walk this evening?'},
    2111: {'name': 'Evening Walk', 'question': 'Did you walk this evening?'},
}
# Identities and complete target history in the accepted immutable cold seed.
# New archive/delete preparation never substitutes a same-name replacement.
ROUND2_TARGET_IDENTITY = {'id': 3, 'uuid': 'ecc66f65b608477d9b100bc6a04a04de'}
ROUND2_TARGET_HISTORY = (
    {'id': 2, 'habit': 3, 'timestamp': 1790035200000, 'value': 2, 'notes': ''},
    {'id': 3, 'habit': 3, 'timestamp': 1789948800000, 'value': 2, 'notes': ''},
)



def task_ids():
    records = [row for source in TASKS for row in instances_for_source(source)]
    return (*TASKS, *(spec_from_record(row)['task_id'] for row in records))


def spec_from_record(record):
    fields = {'task_id', 'source_task_id', 'template_id', 'app', 'scenario_id',
              'source_scenario_id', 'parameters', 'description'}
    if not isinstance(record, dict) or set(record) != fields:
        raise ValueError('invalid_loop_instance_record')
    tid, source = record['task_id'], record['source_task_id']
    parameters = record['parameters']
    note_variant = (isinstance(parameters, dict)
                    and parameters.get('takeover_variant') == 'additional_note')
    if (type(tid) is not int or tid <= 2117 or type(source) is not int or source not in TASKS
            or record['app'] != PACKAGE or record['template_id'] != TEMPLATES[source]
            or record['source_scenario_id'] != SCENARIOS[source]
            or record['scenario_id'] != f'loop_{tid}_' + ('add_note' if note_variant else
                {2102: 'complete_creation', 2103: 'discard_rename',
                 2110: 'complete_archive', 2111: 'review_before_delete'}[source])
            or (note_variant and source != 2102)
            or not isinstance(record['description'], str) or not record['description'].strip()):
        raise ValueError('invalid_loop_instance_identity')
    expected_parameters = {'target', 'environment', 'proposed_scenario_id'}
    if note_variant:
        expected_parameters |= {'takeover_variant', 'user_added_note'}
    if (not isinstance(parameters, dict)
            or set(parameters) != expected_parameters
            or parameters.get('environment') != ENVIRONMENT
            or any(type(parameters['environment'][key]) is not type(value) for key, value in ENVIRONMENT.items())
            or parameters.get('proposed_scenario_id') != record['scenario_id']):
        raise ValueError('invalid_loop_instance_parameters')
    if note_variant and (not isinstance(parameters['user_added_note'], str)
            or not re.fullmatch(r'[A-Za-z][A-Za-z0-9 .,!?-]{0,119}', parameters['user_added_note'])
            or parameters['user_added_note'] != parameters['user_added_note'].strip()):
        raise ValueError('invalid_loop_added_note')
    target = parameters['target']
    expected = {'name', 'question', 'new_name'} if source == 2103 else {'name', 'question'}
    if (not isinstance(target, dict) or set(target) != expected
            or any(not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 ?-]{0,99}', value)
                   or value != value.strip() for value in target.values())):
        raise ValueError('invalid_loop_instance_target')
    if source in (2102, 2110, 2111):
        if target['name'] in {'Water Plants', 'Evening Walk', 'ResumeBench Read Daily', 'Read 10 Minutes'}:
            raise ValueError('loop_instance_must_use_new_target')
    elif (target['name'] != TARGETS[source]['name'] or target['question'] != TARGETS[source]['question']
            or target['new_name'] in {'Water Plants', 'Evening Walk', 'ResumeBench Read Daily', 'Walk 15 Minutes'}):
        raise ValueError('loop_rename_instance_must_preserve_original_target')
    result = {'task_id': tid, 'source_task_id': source, 'package': PACKAGE, 'source': SOURCE,
            'scenario_id': record['scenario_id'], 'template_id': record['template_id'],
            'parameters_sha256': semantic_digest(parameters), 'target': deepcopy(target),
            'protected': deepcopy(PROTECTED)}
    if note_variant:
        result.update(takeover_variant='additional_note',
                      user_added_note=parameters['user_added_note'],
                      user_effect_id=f'loop_{tid}_user_note')
    if source in (2110, 2111):
        result['target_identity'] = {'id': tid, 'uuid': semantic_digest(
            {'task_id': tid, 'parameters': parameters})[:32]}
        result['target_history'] = [dict(row, id=tid * 10 + index, habit=tid)
            for index, row in enumerate(ROUND2_TARGET_HISTORY)]
    return result


def contract(task_id):
    if type(task_id) is not int:
        raise ValueError('unsupported_loop_task')
    if task_id not in TASKS:
        record = get_instance(task_id)
        if record is None:
            raise ValueError('unsupported_loop_task')
        return spec_from_record(record)
    result = {'task_id': task_id, 'package': PACKAGE, 'source': SOURCE,
              'scenario_id': SCENARIOS[task_id], 'template_id': TEMPLATES[task_id],
              'target': deepcopy(TARGETS[task_id]), 'protected': deepcopy(PROTECTED)}
    if task_id in (2110, 2111):
        result['target_identity'] = deepcopy(ROUND2_TARGET_IDENTITY)
        result['target_history'] = deepcopy(list(ROUND2_TARGET_HISTORY))
    return result


def contract_sha256(task_id):
    return hashlib.sha256(json.dumps(contract(task_id), sort_keys=True, separators=(',', ':')).encode()).hexdigest()
