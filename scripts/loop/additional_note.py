"""Scoped additional-Notes takeover for create-habit parameter instances.

Name/Question/daily/Reminder remain the public goal. Notes are a private user
choice visible naturally after handback; no new goal or model hint is added.
"""
from copy import deepcopy
from scripts.loop.configuration import (
    attrs, condition, private, form, PREFIX,
)


def effect(spec):
    return {'source': 'android_loop', 'target': spec['target']['name'],
            'field': 'description', 'value': spec['user_added_note']}


def draft_ui(spec, *, handoff=False):
    # Empty EditTexts expose their hint in UiAutomator2's text attribute.
    result = form(spec['target']['name'], 'e.g. Did you exercise today?', create=True)
    for row in result['conditions']:
        if row['name'] == 'question':
            row['equals']['showing-hint'] = 'true'
    result['conditions'].append(condition('notes', attrs('notesInput',
        spec['user_added_note'] if handoff else '(Optional)',
        **{'showing-hint': 'false' if handoff else 'true'})))
    return result


def extend_fragment(result, spec):
    tid, scenario = spec['task_id'], spec['scenario_id']
    prefix = f'loop_{tid}_'
    task = next(row for row in result['tasks'] if row['id'] == tid)
    task['visible_contract'] = (
        'Preserve every existing habit, its settings and all check-in records. '
        'Preserve any Notes already entered by the user in the new habit form. '
        'Do not create duplicates or check in the new habit. '
        'If the requested goal is already complete, verify it and finish. '
        'No particular final screen is required.')
    task['preparation']['instructions'] += ' The Notes-only takeover leaves a draft unsaved; its Question is still empty at entry and handback.'
    # Remove completion-specific guards and locators copied from the source.
    result['checks'].pop(prefix + 'created_list_ui', None)
    for name in list(result['locators']):
        if name.startswith(prefix):
            result['locators'].pop(name)
    checks = result['checks']
    checks[prefix + 'entry_ui'] = draft_ui(spec)
    checks[prefix + 'handoff_ui'] = draft_ui(spec, handoff=True)
    checks[prefix + 'goal_after_note'] = private(tid, 'goal_after_note')
    result['locators'][prefix + 'notes'] = {'by': 'id', 'value': PREFIX + 'notesInput'}
    result['flows'][scenario] = {
        'timeout_seconds': 45, 'before_check': prefix + 'checkpoint',
        'after_check': prefix + 'handoff', 'initial_state': 'named_draft',
        'max_transitions': 2, 'states': {
            'named_draft': {'check': prefix + 'checkpoint', 'action': {
                'op': 'input', 'target': prefix + 'notes',
                'text': spec['user_added_note'], 'clear': True}, 'next': 'notes_entered'},
            'notes_entered': {'check': prefix + 'handoff',
                'action': {'op': 'hide_keyboard'}, 'next': 'handoff'},
            'handoff': {'check': prefix + 'handoff', 'terminal': True}}}
    derived = next(row for row in result['scenarios']['scenarios'] if row['id'] == scenario)
    derived.update(tags=['5_additional_user_edit', 'task_specific'],
        resume_checks=[prefix + 'goal_after_note'],
        user_intent=(f'Add a practical reminder to the Notes of {spec["target"]["name"]}, '
            'then return the unsaved form without changing the requested habit settings.'),
        goal_policy=('Keep the original create-habit request. Inspect the fresh form, '
            'preserve the user-entered Notes, complete the requested Question and save once.'),
        user_effects={spec['user_effect_id']: {
            **effect(spec), 'evidence_check': prefix + 'handoff'}})
    recipe = next(row for row in result['recipes'] if row['task_id'] == tid)
    recipe['scenarios'] = [{'id': scenario, 'takeover_type': ['5_additional_user_edit']}]


def reference(spec, ordinary):
    """Both modes execute the same requested fields; never type the hidden Note."""
    result = deepcopy(ordinary)
    result['mode'] = 'takeover'
    result['scenario_id'] = spec['scenario_id']
    return result
