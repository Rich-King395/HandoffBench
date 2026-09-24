"""Pinned storage and explicit, task-isolated offline episode contracts."""
from copy import deepcopy
import hashlib
import json
import re

from resumebench.core.instances import get_instance, instances_for_source

PACKAGE = 'de.danoeh.antennapod'
VERSION = '3.12.2'
SCHEMA_VERSION = 3110000
DATABASE = '/data/data/de.danoeh.antennapod/databases/Antennapod.db'
SOURCE = 'android_antennapod'
TASKS = SEED_TASKS = (2084, 2085)
# Keep original seeds and instance rendering stable; these are new operations.
EXTENSION_TASKS = (2092, 2093)
SUPPORTED_TEMPLATE_TASKS = (*SEED_TASKS, *EXTENSION_TASKS)
TEMPLATES = {2084: 'antennapod.favorite_episode.v1', 2085: 'antennapod.enqueue_episode.v1',
             2092: 'antennapod.unfavorite_episode.v1', 2093: 'antennapod.remove_queue_episode.v1'}
SEED_SCENARIOS = {2084: 'antennapod_2084_view_weekend', 2085: 'antennapod_2085_remove_queued_travel',
                  2092: 'antennapod_2092_complete_unfavorite_view_protected',
                  2093: 'antennapod_2093_requeue_removed_target'}
# Small read-only business projection: exclude RSS descriptions and credentials.
SCHEMA = {
    'Feeds': {'id': int, 'title': str, 'custom_title': str, 'download_url': str,
              'type': str, 'auto_download': int, 'keep_updated': int, 'state': int},
    'FeedItems': {'id': int, 'title': str, 'feed': int, 'item_identifier': str, 'read': int},
    'FeedMedia': {'id': int, 'feeditem': int, 'download_url': str, 'file_url': str,
                  'downloaded': int, 'position': int, 'played_duration': int,
                  'playback_completion_date': int, 'last_played_time': int},
    'Favorites': {'id': int, 'feeditem': int, 'feed': int},
    'Queue': {'id': int, 'feeditem': int, 'feed': int},
}


def validate_record(record):
    fields = {'task_id', 'source_task_id', 'template_id', 'app', 'scenario_id',
              'source_scenario_id', 'parameters', 'description'}
    if (not isinstance(record, dict) or set(record) != fields
            or type(record['task_id']) is not int or record['task_id'] <= 0
            or record['task_id'] in SUPPORTED_TEMPLATE_TASKS or type(record['source_task_id']) is not int
            or record['source_task_id'] not in SUPPORTED_TEMPLATE_TASKS
            or record['template_id'] != TEMPLATES[record['source_task_id']]
            or record['source_scenario_id'] != SEED_SCENARIOS[record['source_task_id']]
            or record['app'] != PACKAGE or not isinstance(record['description'], str)
            or not record['description'].strip()):
        raise ValueError('invalid_antennapod_instance_identity')
    p = record['parameters']
    if (not isinstance(p, dict) or set(p) != {'target_title', 'protected_title', 'proposed_scenario_id'}
            or not isinstance(record['scenario_id'], str)
            or not re.fullmatch(r'antennapod_'+str(record['task_id'])+r'_[a-z0-9_]+', record['scenario_id'])
            or p['proposed_scenario_id'] != record['scenario_id']):
        raise ValueError('invalid_antennapod_instance_parameters')
    for key in ('target_title', 'protected_title'):
        if (not isinstance(p[key], str) or p[key] != p[key].strip()
                or not re.fullmatch(r'[A-Za-z][A-Za-z0-9 ,.!?\-]{0,63}', p[key])):
            raise ValueError('invalid_antennapod_episode_title')
    if p['target_title'].casefold() == p['protected_title'].casefold():
        raise ValueError('antennapod_episode_titles_must_differ')
    return deepcopy(p)


def _record(task_id):
    if type(task_id) is not int:
        raise ValueError('unsupported_antennapod_task')
    if task_id in SUPPORTED_TEMPLATE_TASKS:
        return None
    record = get_instance(task_id)
    if record is None:
        raise ValueError('unsupported_antennapod_task')
    validate_record(record)
    if record['task_id'] != task_id:
        raise ValueError('antennapod_instance_task_mismatch')
    return record


def task_ids():
    records = [row for source in SEED_TASKS for row in instances_for_source(source)]
    inverse_records = [row for source in EXTENSION_TASKS for row in instances_for_source(source)]
    for row in (*records, *inverse_records):
        validate_record(row)
    return (*SEED_TASKS, *(row['task_id'] for row in records), *EXTENSION_TASKS,
            *(row['task_id'] for row in inverse_records))


def operation_task_id(task_id):
    """Operation selection only; never replace the task's evidence identity."""
    record = _record(task_id)
    return record['source_task_id'] if record is not None else task_id


def scenario_id(task_id):
    record = _record(task_id)
    return record['scenario_id'] if record is not None else SEED_SCENARIOS[task_id]


def instance_contract(record):
    p = validate_record(record)
    task_id = record['task_id']
    return {'feed_title': f'ResumeBench {task_id} Daily Audio',
            'feed_url': f'http://127.0.0.1:8765/antennapod/{task_id}/feed.xml',
            'target_title': p['target_title'], 'protected_title': p['protected_title'],
            'target_guid': f'resumebench-{task_id}-target-v1',
            'protected_guid': f'resumebench-{task_id}-protected-v1'}


def contract(task_id):
    record = _record(task_id)
    if record is not None:
        return instance_contract(record)
    if task_id in EXTENSION_TASKS:
        target, protected = {2092: ('Daily Briefing', 'Weekend Stories'),
                             2093: ('Evening Review', 'Morning Notes')}[task_id]
        return {'feed_title': f'ResumeBench {task_id} Daily Audio',
                'feed_url': f'http://127.0.0.1:8765/antennapod/{task_id}/feed.xml',
                'target_title': target, 'protected_title': protected,
                'target_guid': f'resumebench-{task_id}-target-v1',
                'protected_guid': f'resumebench-{task_id}-protected-v1'}
    return {'feed_title': f'ResumeBench {task_id} Daily Audio',
            'feed_url': f'http://127.0.0.1:8765/antennapod/{task_id}/feed.xml',
            'target_title': 'Travel Checklist', 'protected_title': 'Weekend Reading',
            'target_guid': f'resumebench-{task_id}-travel-v1',
            'protected_guid': f'resumebench-{task_id}-weekend-v1'}


def contract_sha256(task_id):
    record = _record(task_id)
    value = {'task_id': task_id, 'contract': contract(task_id),
             'source_task_id': operation_task_id(task_id), 'scenario_id': scenario_id(task_id),
             'parameters': record['parameters'] if record is not None else None}
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                                     ensure_ascii=False).encode()).hexdigest()
