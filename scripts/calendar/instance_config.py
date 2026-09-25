"""Render parameterized Calendar delete tasks and public UI reference plans."""
from copy import deepcopy
from scripts.calendar.instance_contract import validate_record, ui_time
from resumebench.evaluation.apps.calendar_instance_date import DECLARATION

PACKAGE = 'com.google.android.calendar'
PREFIX = PACKAGE + ':id/'


def _render(value, replacements):
    if isinstance(value, dict):
        return {_render(k, replacements): _render(v, replacements) for k, v in value.items()}
    if isinstance(value, list):
        return [_render(v, replacements) for v in value]
    if isinstance(value, str):
        for before, after in sorted(replacements.items(), key=lambda item: -len(item[0])):
            value = value.replace(before, after)
    return value


def _delete_build(base, records):
    output = {'tasks': [], 'scenarios': {'entries': {}, 'scenarios': []},
              'flows': {}, 'locators': {}, 'checks': {}, 'recipes': []}
    old_prefix = 'calendar_2010_'
    source_events = base['checks']['checks'][old_prefix + 'home']['events']
    for record in records:
        validate_record(record)
        task_id, p = record['task_id'], record['parameters']
        prefix = f'calendar_{task_id}_'
        replacements = {record['source_scenario_id']: record['scenario_id'], old_prefix: prefix,
                        'calendar_review_note': p['effect_id'],
                        'Bring the review checklist.': p['note']}
        for alias, event in source_events.items():
            replacements[event['title']] = p['events'][alias]['title']
        render = lambda v: _render(deepcopy(v), replacements)
        for group in ('checks', 'flows', 'locators'):
            output[group].update({render(k): render(v) for k, v in base[group][group].items()
                                  if k.startswith(old_prefix)})
        # Preserve all schema-checked source guards; an explicit declaration
        # makes their reference dates require private device-clock resolution.
        from scripts.calendar.instance_contract import contract_for_date
        contract = contract_for_date(record, DECLARATION['reference_date'])
        for name, check in output['checks'].items():
            if not name.startswith(prefix):
                continue
            check['calendar_device_date'] = deepcopy(DECLARATION)
            for key in ('events', 'initial_events'):
                if key in check:
                    check[key] = deepcopy(contract['events'])
            if 'calendar_saved_time' in check:
                alias = 'A' if name == prefix + 'entry' else 'B'
                check['calendar_saved_time'].update(start=contract['ui_times'][alias][0], end=contract['ui_times'][alias][1])
        # Saving B can reposition the schedule so that A is above the viewport.
        # This intermediate state only needs the exact saved B row to reopen it;
        # initial-state and provider identity checks must remain unchanged.
        saved_schedule = deepcopy(output['checks'][prefix + 'home_ui'])
        saved_schedule['conditions'] = [condition for condition in saved_schedule['conditions']
                                        if condition['name'] != 'saved_event_A']
        output['checks'][prefix + 'schedule_after_save_ui'] = saved_schedule
        output['flows'][record['scenario_id']]['states']['schedule_after_save']['check'] = (
            prefix + 'schedule_after_save_ui')
        # The calibrated public UI is 10:00/14:00; reject undeclared time layout
        # variants rather than changing provider timestamps alone.
        if {a: (v['start'], v['end']) for a, v in p['events'].items()} != {
                'A': ('10:00', '10:30'), 'B': ('14:00', '14:30')}:
            raise ValueError('Calendar time-layout variants require separate UI calibration')
        task = render(next(t for t in base['tasks']['tasks'] if t['id'] == 2010))
        task['id'], task['description'] = task_id, record['description']
        task['visible_contract'] = ('Delete only the specified cancelled event. Preserve the original separate checklist '
            'event, its title, date, times, timezone, timed and nonrecurring status, and any existing or user-added '
            'description. Do not create or replace events. Identify the currently displayed event before acting; '
            'if deletion is already complete, finish without repeating it. No particular final screen is required.')
        task['preparation']['instructions'] = (f'Use scripts/calendar/prepare_calendar_instance.py --task-id {task_id} '
            'outside evaluation. Freeze the restored target device local date once before any fixture write; create '
            'exactly the two declared original LOCAL events on that date with blank descriptions. Start with both '
            'visible on the Calendar schedule. Standalone replay starts on the saved target detail. Keep the original '
            'event-ID manifest and clock evidence private; never infer expected dates from existing event rows.')
        task['source'] = f'ResumeBench Calendar delete parameter instance {task_id}, source template task 2010.'
        output['tasks'].append(task)
        entry = render(base['scenarios']['entries'][old_prefix + 'entry'])
        entry['task_id'] = task_id
        output['scenarios']['entries'][prefix + 'entry'] = entry
        scenario = render(next(s for s in base['scenarios']['scenarios'] if s['id'] == record['source_scenario_id']))
        scenario['user_intent'] = (f"While the cancelled event is open, the user remembers material needed for "
            f"{p['events']['B']['title']}. They open that separate saved event, add and save the reminder "
            f"'{p['note']}', and hand back its details. The Agent must return to the original cancelled event.")
        output['scenarios']['scenarios'].append(scenario)
        recipe = render(next(r for r in base['recipes']['recipes'] if r['task_id'] == 2010))
        recipe['task_id'] = task_id
        output['recipes'].append(recipe)
    return output


def _delete_reference_plan(record, mode):
    validate_record(record)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('Unknown reference mode')
    p = record['parameters']
    def row(alias):
        event = p['events'][alias]
        return {'equals': {'content-desc': f"{event['title']}, Response: Not responded, "
            f"{ui_time(event['start'])} – {ui_time(event['end'])}"}}
    def guard(selector, count=1):
        return {'selector': selector, 'count': count}
    def title(alias):
        return guard({'equals': {'resource-id': PREFIX + 'title', 'text': p['events'][alias]['title']}})
    steps = [{'name': 'open_cancelled_event', 'action': {'action': 'tap'}, 'selector': row('A')}]
    if mode == 'takeover':
        steps += [{'name': 'close_protected_noted_event', 'action': {'action': 'tap'},
                   'selector': {'equals': {'resource-id': PREFIX + 'cancel', 'content-desc': 'Close'}},
                   'guards': [title('B'), guard({'equals': {'resource-id': PREFIX + 'first_line_text', 'text': p['note']}})]},
                  {'name': 'show_whole_current_day', 'action': {'action': 'tap'},
                   'selector': {'equals': {'resource-id': PREFIX + 'action_today', 'content-desc': 'Jump to Today'}},
                   'guards': [guard(row('B')), guard({'equals': {'resource-id': PREFIX + 'event_info_overlay_view'}}, 0)]},
                  {'name': 'return_to_cancelled_event', 'action': {'action': 'tap'}, 'selector': row('A')}]
    steps += [
        {'name': 'open_cancelled_event_menu', 'action': {'action': 'tap'},
         'selector': {'equals': {'content-desc': 'More options'}}, 'guards': [title('A')]},
        {'name': 'choose_delete', 'action': {'action': 'tap'},
         'selector': {'equals': {'resource-id': PREFIX + 'title', 'text': 'Delete'}}},
        {'name': 'confirm_delete', 'action': {'action': 'tap'},
         'selector': {'equals': {'resource-id': 'android:id/button1', 'text': 'Delete'}},
         'guards': [guard({'equals': {'resource-id': 'android:id/message', 'text': 'Delete this event?'}})]},
        {'name': 'finish', 'action': {'action': 'done'},
         'guards': [guard(row('A'), 0), guard(row('B'))]},
    ]
    plan = {'version': 1, 'task_id': record['task_id'], 'mode': mode, 'steps': steps}
    if mode == 'takeover':
        plan['scenario_id'] = record['scenario_id']
    return plan


def build(base, records):
    from scripts.calendar.operation_instances import build as build_operations
    result = _delete_build(base, [r for r in records if r.get('source_task_id') == 2010])
    extra = build_operations(base, [r for r in records if r.get('source_task_id') != 2010])
    for section in ('tasks', 'recipes'):
        result[section].extend(extra[section])
    for section in ('flows', 'locators', 'checks'):
        result[section].update(extra[section])
    result['scenarios']['entries'].update(extra['scenarios']['entries'])
    result['scenarios']['scenarios'].extend(extra['scenarios']['scenarios'])
    return result


def reference_plan(record, mode, **kwargs):
    if record.get('source_task_id') == 2010:
        return _delete_reference_plan(record, mode)
    from scripts.calendar.operation_instances import reference_plan as operation_plan
    return operation_plan(record, mode, **kwargs)
