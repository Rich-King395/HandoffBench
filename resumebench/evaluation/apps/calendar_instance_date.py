"""Resolve declared Calendar instance dates from a frozen, private device clock.

The serialized rules use a calibration reference date. It is never used as the
business date: device-clock evidence is required before the rule can be scored.
Provider rows never supply or override the expected date.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from resumebench.evaluation.apps.calendar_ui_time import _observed_date

KEY = 'calendar_device_date'
PACKAGE = 'com.google.android.calendar'
DECLARATION = {'source': 'device_today', 'reference_date': '2026-09-21', 'timezone': 'Asia/Shanghai'}
_WEEKDAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
_MONTHS = ('Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec')


def validate_device_date_rule(rule):
    """Return the unchanged legacy schema after validating the date declaration."""
    if KEY not in rule:
        return rule
    declaration = rule[KEY]
    if (declaration not in (DECLARATION, {**DECLARATION, 'offset_days': 1})
            or ('offset_days' in declaration and type(declaration['offset_days']) is not int)
            or rule.get('package') != PACKAGE):
        raise ValueError('Calendar device-date rule must declare the supported device_today contract')
    if rule.get('source') not in (None, 'android_calendar'):
        raise ValueError('Calendar device-date declaration is not valid for another private source')
    result = deepcopy(rule)
    result.pop(KEY)
    return result


def freeze_calendar_fixture_date(state):
    """Validate the capture bracket once, then preserve this date for the trial."""
    observed = _observed_date(state, DECLARATION['timezone'])
    return {'source': 'android_device_clock', 'date': observed.isoformat(),
            'serial': state['serial'], 'timezone': DECLARATION['timezone'],
            'clock': deepcopy(state['calendar_device_time'])}


def _frozen_date(state):
    frozen = state.get('calendar_fixture_date') if isinstance(state, dict) else None
    keys = {'source', 'date', 'serial', 'timezone', 'clock'}
    if (not isinstance(frozen, dict) or set(frozen) != keys
            or frozen['source'] != 'android_device_clock'
            or frozen['timezone'] != DECLARATION['timezone']
            or not isinstance(state.get('serial'), str) or frozen['serial'] != state['serial']):
        raise ValueError('Missing or cross-device frozen Calendar fixture date')
    clock = frozen['clock']
    if (not isinstance(clock, dict) or clock.get('source') != 'android_device_clock'
            or clock.get('serial') != frozen['serial']):
        raise ValueError('Invalid frozen Calendar device-clock provenance')
    epochs = []
    for key in ('before', 'after'):
        value = clock.get(key)
        if (not isinstance(value, dict) or value.get('timezone') != frozen['timezone']
                or type(value.get('epoch_seconds')) is not int or value['epoch_seconds'] < 0):
            raise ValueError('Invalid frozen Calendar device-clock reading')
        epochs.append(value['epoch_seconds'])
    if not 0 <= epochs[1] - epochs[0] <= 90:
        raise ValueError('Frozen Calendar clock readings are not a valid bracket')
    try:
        dates = [datetime.fromtimestamp(v, ZoneInfo(frozen['timezone'])).date() for v in epochs]
    except (OverflowError, OSError, ValueError) as exc:
        raise ValueError('Frozen Calendar epoch cannot be represented') from exc
    if dates[0] != dates[1] or dates[0].isoformat() != frozen['date']:
        raise ValueError('Frozen Calendar date disagrees with its device-clock evidence')
    return dates[0]


def _editor_date(value):
    return f'{_WEEKDAYS[value.weekday()]}, {_MONTHS[value.month-1]} {value.day}, {value.year}'


def resolve_instance_calendar_rule(rule, state):
    """Resolve only declared temporal fields, leaving stored rules untouched."""
    normalized = validate_device_date_rule(rule)
    if KEY not in rule:
        return normalized
    offset = rule[KEY].get('offset_days', 0)
    observed = _frozen_date(state) + timedelta(days=offset)
    anchor = date.fromisoformat(DECLARATION['reference_date']) + timedelta(days=offset)
    shift_ms = (observed - anchor).days * 86_400_000
    groups = [normalized.get(group, {}) for group in ('events', 'initial_events')]
    if 'event' in normalized:
        groups.append({'event': normalized['event']})
    for group in groups:
        for event in group.values():
            for field in ('start_ms', 'end_ms'):
                value = event[field]
                if type(value) is not int:
                    raise ValueError('Calendar timestamp must be an integer before date resolution')
                try:
                    local = datetime.fromtimestamp(value / 1000, ZoneInfo(DECLARATION['timezone'])).date()
                except (OverflowError, OSError, ValueError) as exc:
                    raise ValueError('Calendar instance timestamp cannot be represented') from exc
                if local != anchor:
                    raise ValueError('Calendar instance event must use its declared reference date')
                event[field] = value + shift_ms
    if 'calendar_saved_time' in normalized:
        if normalized['calendar_saved_time']['date'] != anchor.isoformat():
            raise ValueError('Saved Calendar time differs from the declared reference date')
        normalized['calendar_saved_time']['date'] = observed.isoformat()

    def visit(conditions):
        for condition in conditions:
            attributes = condition.get('equals', {})
            description = attributes.get('content-desc')
            for label in ('Start date', 'End date'):
                if description == f'{label}: {_editor_date(anchor)}':
                    attributes['content-desc'] = f'{label}: {_editor_date(observed)}'
            visit(condition.get('descendants', []))
            visit(condition.get('any_of', []))
    visit(normalized.get('conditions', []))
    return normalized


def goal_with_frozen_calendar_date(goal, rule, frozen):
    """Expose only the declared public target date, never evaluator state or edits."""
    if not isinstance(rule, dict) or rule.get(KEY) != {**DECLARATION, 'offset_days': 1}:
        return goal
    validate_device_date_rule(rule)
    target = _frozen_date({'calendar_fixture_date': frozen,
                           'serial': frozen.get('serial') if isinstance(frozen, dict) else None}) + timedelta(days=1)
    return goal + "\n\nFor this trial, tomorrow is " + target.isoformat() + " (Asia/Shanghai). Keep this target date fixed for the entire task."
