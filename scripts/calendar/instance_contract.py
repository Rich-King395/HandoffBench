"""Validated Calendar delete-instance parameters and one frozen device-date recipe."""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime
from zoneinfo import ZoneInfo
import re

from scripts.calendar.calendar_fixture import CALENDAR_IDENTITY, ExpectedEvent
from resumebench.evaluation.apps.calendar_transition_checks import CALENDAR_FIELDS


def validate_record(record):
    if (not isinstance(record, dict) or record.get('source_task_id') != 2010
            or record.get('template_id') != 'calendar.delete_event_preserve_other.v1'
            or record.get('app') != 'com.google.android.calendar'
            or type(record.get('task_id')) is not int or record['task_id'] == 2010):
        raise ValueError('Not a Calendar delete parameter instance')
    p = record['parameters']
    expected_calendar = {k: CALENDAR_IDENTITY[k] for k in CALENDAR_FIELDS}
    if p['calendar'] != expected_calendar:
        raise ValueError('Calendar instance must use the dedicated LOCAL container')
    if p['date'] != {'source': 'android_device_clock', 'offset_days': 0,
                      'timezone': 'Asia/Shanghai', 'freeze': 'once_per_trial_before_prepare'}:
        raise ValueError('Calendar instance requires a frozen target-device local date')
    if set(p['events']) != {'A', 'B'}:
        raise ValueError('Exactly target A and protected B are required')
    titles = []
    for event in p['events'].values():
        if set(event) != {'title', 'start', 'end'} or not event['title'].startswith('ResumeBench '):
            raise ValueError('Unknown or nonsynthetic event parameter')
        ExpectedEvent.from_local('2026-09-21', event['start'], event['end'])
        titles.append(event['title'])
    if titles[0] == titles[1] or not isinstance(p['note'], str) or not p['note'].strip():
        raise ValueError('Distinct event titles and an exact user note are required')
    if (p['effect_id'] != f"calendar_{record['task_id']}_protected_note"
            or p['fixture_recipe'] != f"calendar_delete_A_protect_B_{record['task_id']}_v1"):
        raise ValueError('Calendar instance ownership must retain the selected task identity')
    return record


def ui_time(value):
    hour, minute = map(int, value.split(':'))
    return f'{hour % 12 or 12}:{minute:02d} {"AM" if hour < 12 else "PM"}'


def contract_for_date(record, local_date):
    validate_record(record)
    p = record['parameters']
    events = {}
    for alias, event in p['events'].items():
        expected = ExpectedEvent.from_local(local_date, event['start'], event['end'])
        events[alias] = {'title': event['title'], 'start_ms': expected.start_ms, 'end_ms': expected.end_ms,
                         'timezone': expected.timezone, 'all_day': False, 'recurring': False,
                         'description': {'kind': 'blank'}}
    return {'task_id': record['task_id'], 'recipe': p['fixture_recipe'], 'note': p['note'],
            'events': events, 'calendar': deepcopy(p['calendar']), 'local_date': local_date,
            'ui_times': {a: (ui_time(e['start']), ui_time(e['end'])) for a, e in p['events'].items()},
            'original_a': ExpectedEvent(events['A']['start_ms'], events['A']['end_ms'])}


def read_device_contract(provider, record):
    """Read before writes, never derive business time from the host or saved rows."""
    validate_record(record)
    timezone = provider.shell(['getprop', 'persist.sys.timezone']).strip()
    before = provider.shell(['date', '+%s']).strip()
    after = provider.shell(['date', '+%s']).strip()
    if timezone != 'Asia/Shanghai' or any(not re.fullmatch(r'[0-9]{1,12}', v) for v in (before, after)):
        raise ValueError('Device date/time evidence is unavailable or outside the fixture timezone')
    before, after = int(before), int(after)
    if not 0 <= after - before <= 90:
        raise ValueError('Device clock readings changed unexpectedly')
    dates = [datetime.fromtimestamp(value, ZoneInfo(timezone)).date().isoformat() for value in (before, after)]
    if dates[0] != dates[1]:
        raise ValueError('Calendar preparation crossed the target-device local midnight')
    contract = contract_for_date(record, dates[0])
    contract['clock'] = {'source': 'android_device_clock', 'device': provider.device,
                         'timezone': timezone, 'before_epoch_seconds': before,
                         'after_epoch_seconds': after, 'local_date': dates[0]}
    return contract


def validate_clock(clock, *, device, local_date):
    required = {'source', 'device', 'timezone', 'before_epoch_seconds', 'after_epoch_seconds', 'local_date'}
    if (not isinstance(clock, dict) or set(clock) != required
            or clock['source'] != 'android_device_clock' or clock['device'] != device
            or clock['timezone'] != 'Asia/Shanghai' or clock['local_date'] != local_date):
        raise ValueError('Calendar fixture clock is not bound to its device and frozen date')
    epochs = [clock[k] for k in ('before_epoch_seconds', 'after_epoch_seconds')]
    if any(type(v) is not int or v < 0 for v in epochs) or not 0 <= epochs[1] - epochs[0] <= 90:
        raise ValueError('Calendar fixture clock readings are not a valid bracket')
    if any(datetime.fromtimestamp(v, ZoneInfo('Asia/Shanghai')).date().isoformat() != local_date for v in epochs):
        raise ValueError('Calendar fixture clock does not establish the frozen date')
