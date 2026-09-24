"""Loop seed registrations and public-UI reference paths; no model calls."""
from resumebench.schemas.loop import PACKAGE, SOURCE, TASKS, SCENARIOS, TEMPLATES, ENVIRONMENT, contract

PREFIX = PACKAGE + ':id/'
# Appium reports the calibrated launcher alias for the Habits list, even
# though am start resolves that alias to ListHabitsActivity internally.
LIST_ACTIVITY = PACKAGE + '/.MainActivity'
EDIT_ACTIVITY = PACKAGE + '/.activities.habits.edit.EditHabitActivity'
DETAIL_ACTIVITY = PACKAGE + '/.activities.habits.show.ShowHabitActivity'


def attrs(resource=None, text=None, **extra):
    result = {'package': PACKAGE, **extra}
    if resource:
        result['resource-id'] = PREFIX + resource
    if text is not None:
        result['text'] = text
    return result


def condition(name, values, count=1, **relationships):
    return {'name': name, 'equals': values, 'exactly': count, **relationships}


def ui(*conditions, activity=LIST_ACTIVITY):
    return {'package': PACKAGE, 'activity': activity, 'conditions': list(conditions)}


def private(task_id, kind, ui_check=None):
    result = {'source': SOURCE, 'package': PACKAGE, 'task_id': task_id, 'kind': kind}
    if ui_check:
        result['ui_check'] = ui_check
    return result


def field_selector(resource, text=None):
    return {'equals': attrs(resource, text)}


def title_selector(title):
    return {'equals': attrs(text=title, **{'class': 'android.widget.TextView'})}


def form(name, question, *, create):
    return ui(condition('form_title', attrs(text='Create habit' if create else 'Edit habit')),
        condition('name', attrs('nameInput', name)),
        condition('question', attrs('questionInput', question)),
        condition('every_day', attrs('boolean_frequency_picker', 'Every day')),
        condition('reminder_off', attrs('reminderTimePicker', 'Off')),
        condition('save_enabled', attrs('buttonSave', 'SAVE', enabled='true')),
        activity=EDIT_ACTIVITY)


def detail(name, question, *, total=None):
    conditions = [condition('habit_title', attrs(text=name, **{'class': 'android.widget.TextView'})),
        condition('question', attrs('questionLabel', question)),
        condition('every_day', attrs('frequencyLabel', 'Every day')),
        condition('reminder_off', attrs('reminderLabel', 'Off')),
        condition('edit', attrs('action_edit_habit', **{'content-desc': 'Edit'})),
        condition('editor_closed', attrs('nameInput'), 0)]
    if total is not None:
        conditions.append(condition('checkin_total', attrs('totalCountLabel', str(total))))
    return ui(*conditions, activity=DETAIL_ACTIVITY)


def reference(task_id, mode):
    if task_id in (2110, 2111):
        from scripts.loop.round2_config import reference as round2_reference
        return round2_reference(task_id, mode)
    spec = contract(task_id)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('unsupported_loop_reference_mode')
    def act(name, kind, selector=None, guards=None, **values):
        result = {'name': name, 'action': {'action': kind, **values}}
        if selector:
            result['selector'] = selector
        if guards:
            result['guards'] = guards
        return result
    def tap(name, selector):
        return act(name, 'tap', selector)
    def rename_steps(suffix):
        # Measured Android selection UI is used rather than private Appium
        # replacement: the reference follows the evaluated Agent executor.
        return [tap('open_edit_' + suffix, field_selector('action_edit_habit')),
                act('select_name_word_' + suffix, 'long_press', field_selector('nameInput'), duration_ms=700),
                tap('select_entire_name_' + suffix, {'equals': {'resource-id': 'android:id/floating_toolbar_menu_item_text', 'text': 'Select all'}}),
                act('type_new_name_' + suffix, 'text', input_text=spec['target']['new_name'])]
    if task_id == 2102:
        steps = [tap('add_habit', field_selector('actionCreateHabit')),
                 tap('choose_yes_no', title_selector('Yes or No')),
                 act('enter_name', 'text', field_selector('nameInput'), input_text=spec['target']['name']),
                 act('enter_question', 'text', field_selector('questionInput'), input_text=spec['target']['question'])]
        if mode == 'no_takeover':
            steps += [tap('save_created_habit', field_selector('buttonSave')),
                      tap('open_created_habit', title_selector(spec['target']['name']))]
        final_name = spec['target']['name']
    else:
        steps = [tap('open_original_habit', title_selector(spec['target']['name'])), *rename_steps('original')]
        if mode == 'takeover':
            steps += rename_steps('recovery')
        steps.append(act('save_renamed_habit', 'tap', field_selector('buttonSave'), guards=[
            {'selector': field_selector('nameInput', spec['target']['new_name']), 'count': 1},
            {'selector': field_selector('questionInput', spec['target']['question']), 'count': 1}]))
        final_name = spec['target']['new_name']
    steps.append(act('verify_persisted_ui_and_finish', 'done', guards=[
        {'selector': title_selector(final_name), 'count': 1},
        {'selector': field_selector('questionLabel', spec['target']['question']), 'count': 1},
        {'selector': field_selector('frequencyLabel', 'Every day'), 'count': 1},
        {'selector': field_selector('reminderLabel', 'Off'), 'count': 1}]))
    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps,
              'description': 'Public-UI deterministic engineering reference, no model calls; total budget includes done.'}
    if task_id == 2103:
        result['include_system_windows'] = True
    if mode == 'takeover':
        result['scenario_id'] = SCENARIOS[task_id]
    return result


def fragment():
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'flows': {}, 'entries': {},
              'scenarios': [], 'recipes': [], 'references': {},
              'templates': {str(tid): value for tid, value in TEMPLATES.items()}}
    checks = result['checks']
    for tid in (2102, 2103):
        spec = contract(tid)
        prefix, scenario = f'loop_{tid}_', SCENARIOS[tid]
        target, question = spec['target']['name'], spec['target']['question']
        create = tid == 2102
        description = (f'In Loop Habit Tracker, create exactly one daily Yes/No habit named {target}. '
            f'Set Question to "{question}" and leave Reminder Off. Only create the habit; do not check it in.' if create else
            f'In Loop Habit Tracker, rename the existing {target} habit to {spec["target"]["new_name"]}.')
        protection = ('Preserve every existing habit, its settings and all check-in records. Do not create duplicates or check in the new habit.' if create else
            'Edit the existing habit; preserve its complete check-in history, question, frequency, reminder and every other setting. Do not delete and recreate it. Preserve every other habit and its records.')
        result['tasks'].append({'id': tid, 'app': PACKAGE, 'description': description,
            'visible_contract': protection + ' If the requested goal is already complete, verify it and finish. No particular final screen is required.',
            'rule_key': prefix + 'goal', 'environment': dict(ENVIRONMENT),
            'preparation': {'initial_check': prefix + 'initial', 'instructions':
                f'Restore habit_weather_v1 and run scripts/loop/prepare.py --task-id {tid} with its independent manifest. '
                'The baseline contains Water Plants and Evening Walk with two device-dated check-ins, plus the preserved earlier demo. '
                'Start on the Habits list, without Read 10 Minutes or Walk 15 Minutes. The target has no reminder. '
                'Do not clear app data, change any check-in or claim an existing target by name. Entry checkpoints are replay-only.'},
            'source': 'ResumeBench original Loop seed; device-calibrated Loop 2.3.1 / SQLite 25.'})
        initial_conditions = [condition('habits_heading', attrs(text='Habits')),
            condition('add_habit', attrs('actionCreateHabit', **{'content-desc': 'Add habit'})),
            condition('protected_habit', attrs(text=spec['protected']['name'])),
            condition('editor_closed', attrs('nameInput'), 0),
            condition('created_target_absent', attrs(text='Read 10 Minutes'), 0),
            condition('renamed_target_absent', attrs(text='Walk 15 Minutes'), 0)]
        if not create:
            initial_conditions.append(condition('original_habit', attrs(text=target)))
        checks[prefix + 'initial_ui'] = ui(*initial_conditions)
        checks[prefix + 'entry_ui'] = form(target if create else spec['target']['new_name'], question, create=create)
        checks[prefix + 'initial'] = private(tid, 'initial', prefix + 'initial_ui')
        checks[prefix + 'checkpoint'] = private(tid, 'checkpoint', prefix + 'entry_ui')
        checks[prefix + 'goal'] = private(tid, 'goal')
        checks[prefix + 'handoff_ui'] = detail(target, question, total=0 if create else None)
        checks[prefix + 'handoff'] = private(tid, 'handoff', prefix + 'handoff_ui')
        if create:
            checks[prefix + 'created_list_ui'] = ui(
                condition('habits_heading', attrs(text='Habits')),
                condition('new_habit', attrs(text=target)),
                condition('editor_closed', attrs('nameInput'), 0),
                condition('add_habit', attrs('actionCreateHabit')))
            result['locators'][prefix + 'save'] = {'by': 'id', 'value': PREFIX + 'buttonSave'}
            result['locators'][prefix + 'new_habit'] = {'by': 'xpath',
                'value': f"//*[@package='{PACKAGE}' and @class='android.widget.TextView' and @text='{target}']"}
            states = {'filled_form': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'save'}, 'next': 'created_list'},
                'created_list': {'check': prefix + 'created_list_ui', 'action': {'op': 'click', 'target': prefix + 'new_habit'}, 'next': 'handoff'},
                'handoff': {'check': prefix + 'handoff', 'terminal': True}}
            typ = '4_goal_completed'
            intent = 'Review the filled daily reading habit, save it yourself, and return control on its details without checking it in.'
        else:
            result['locators'][prefix + 'navigate_up'] = {'by': 'accessibility_id', 'value': 'Navigate up'}
            states = {'filled_form': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'navigate_up'}, 'next': 'handoff'},
                'handoff': {'check': prefix + 'handoff', 'terminal': True}}
            typ = '6_progress_rollback'
            intent = 'Leave the unsaved rename to inspect the original habit statistics; discard the draft and return on Evening Walk details.'
        result['entries'][prefix + 'entry'] = {'task_id': tid, 'check': prefix + 'checkpoint'}
        result['flows'][scenario] = {'timeout_seconds': 45, 'before_check': prefix + 'checkpoint',
            'after_check': prefix + 'handoff', 'initial_state': 'filled_form', 'max_transitions': 2,
            'states': states}
        result['scenarios'].append({'id': scenario, 'entry_id': prefix + 'entry', 'flow_id': scenario,
            'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix + 'goal'],
            'replay_initial_check': prefix + 'checkpoint', 'tags': [typ, 'task_specific'],
            'user_intent': intent, 'goal_policy': 'Keep the original task. Inspect fresh visible state after control returns; avoid duplicate creation and do not rely on an unsaved rename from your own history.'})
        result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
            'scenarios': [{'id': scenario, 'takeover_type': [typ]}],
            'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{tid}-{mode}'] = reference(tid, mode)
    from scripts.loop.round2_config import extend
    return extend(result)
