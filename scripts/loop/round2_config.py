"""Measured archive/delete templates, separate from the immutable first seed objects."""
from resumebench.schemas.loop import PACKAGE, SOURCE, ENVIRONMENT, SCENARIOS, TEMPLATES, contract
from scripts.loop.configuration import (PREFIX, LIST_ACTIVITY, DETAIL_ACTIVITY, attrs, condition,
    ui, private, field_selector, title_selector, detail)

TARGET = 'Evening Walk'
QUESTION = 'Did you walk this evening?'


def selected_target():
    return ui(
        condition('one_selected_name', attrs(**{'class': 'android.widget.TextView', 'selected': 'true'})),
        condition('selected_target', attrs(text=TARGET, **{'class': 'android.widget.TextView', 'selected': 'true'})),
        condition('single_selection_toolbar', attrs('action_mode_bar'), descendants=[
            condition('selected_count', attrs('action_bar_title', '1')),
            condition('selection_overflow', attrs(**{'content-desc': 'More options'}))]),
        condition('editor_closed', attrs('nameInput'), 0),
        condition('popup_closed', attrs('title', 'Archive'), 0))


def list_state(*, target_present):
    return ui(condition('habits_heading', attrs(text='Habits')),
        condition('add_habit', attrs('actionCreateHabit', **{'content-desc': 'Add habit'})),
        condition('protected_habit', attrs(text='Water Plants')),
        condition('demo_habit', attrs(text='ResumeBench Read Daily')),
        condition('target', attrs(text=TARGET), 1 if target_present else 0),
        condition('selection_closed', attrs('action_mode_bar'), 0),
        condition('editor_closed', attrs('nameInput'), 0))


def selection_overflow():
    return {'equals': attrs(**{'content-desc': 'More options'}), 'ancestor': field_selector('action_mode_bar')}


def reference(task_id, mode):
    if task_id not in (2110, 2111) or mode not in ('no_takeover', 'takeover'):
        raise ValueError('unsupported_loop_round2_reference')
    def action(name, kind, selector=None, guards=None, **values):
        result = {'name': name, 'action': {'action': kind, **values}}
        if selector: result['selector'] = selector
        if guards: result['guards'] = guards
        return result
    def tap(name, selector): return action(name, 'tap', selector)
    if task_id == 2110:
        steps = [action('select_exact_habit', 'long_press', title_selector(TARGET), duration_ms=700)]
        if mode == 'no_takeover':
            steps += [tap('open_selection_menu', selection_overflow()),
                      tap('archive_exact_selected_habit', field_selector('title', 'Archive'))]
        # A missing active row alone cannot distinguish archival from deletion.
        # Expose archived habits and inspect the inverse Unarchive command.
        steps += [tap('open_filter', field_selector('action_filter')),
                  tap('show_archived_habits', field_selector('title', 'Hide archived')),
                  action('select_existing_archived_habit', 'long_press', title_selector(TARGET), duration_ms=700),
                  tap('inspect_archived_habit_menu', selection_overflow()),
                  action('verify_unarchive_available_and_finish', 'done', guards=[
                      {'selector': field_selector('title', 'Unarchive'), 'count': 1},
                      {'selector': field_selector('title', 'Archive'), 'count': 0}])]
    else:
        overflow = {'equals': attrs(**{'content-desc': 'More options'})}
        def open_delete(suffix):
            return [tap('open_detail_menu_' + suffix, overflow),
                    tap('open_delete_confirmation_' + suffix, field_selector('title', 'Delete'))]
        steps = [tap('open_exact_habit', title_selector(TARGET)), *open_delete('original')]
        if mode == 'takeover':
            steps += open_delete('recovery')
        steps += [tap('confirm_delete_exact_habit', {'equals': attrs(text='YES', **{'resource-id': 'android:id/button1'})}),
                  action('verify_remaining_habits_and_finish', 'done', guards=[
                      {'selector': title_selector('Habits'), 'count': 1},
                      {'selector': title_selector(TARGET), 'count': 0},
                      {'selector': title_selector('Water Plants'), 'count': 1},
                      {'selector': title_selector('ResumeBench Read Daily'), 'count': 1}])]

    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps,
              'description': 'Public-UI deterministic engineering reference; no private evidence or model calls. Shared 20 decisions include done.'}
    if mode == 'takeover': result['scenario_id'] = SCENARIOS[task_id]
    return result


def extend(result):
    checks = result['checks']
    for tid in (2110, 2111):
        prefix, scenario = f'loop_{tid}_', SCENARIOS[tid]
        archive = tid == 2110
        description = ('In Loop Habit Tracker, archive the existing Evening Walk habit. '
                       'Keep this same habit and its complete check-in history; do not delete it.' if archive else
                       'In Loop Habit Tracker, permanently delete the existing test habit Evening Walk and all of its check-in records.')
        protection = ('Preserve every other habit, including its identity, question, frequency, reminder, '
                      'other settings, order, and complete check-in records. Do not create a replacement habit. '
                      + ('Keep all fields of Evening Walk except its archive status unchanged. ' if archive else '')
                      + 'If the requested goal is already complete, verify it and finish. No particular final screen is required.')
        result['tasks'].append({'id': tid, 'app': PACKAGE, 'description': description,
            'visible_contract': protection, 'rule_key': prefix + 'goal', 'environment': dict(ENVIRONMENT),
            'preparation': {'initial_check': prefix + 'initial', 'instructions':
                f'Restore habit_weather_v2 and run scripts/loop/prepare.py --task-id {tid} with a fresh independent ownership manifest. '
                'Start on the unselected Habits list with the exact Evening Walk seed and its two original check-ins, '
                'Water Plants and the earlier demo intact. New archive/delete fixtures never reconstruct or reset completed targets. '
                'Restore the immutable snapshot before each new trial. Entry preparation is replay-only.'},
            'source': 'ResumeBench original Loop operation template; calibrated Loop 2.3.1 / SQLite 25.'})
        checks[prefix + 'initial_ui'] = list_state(target_present=True)
        checks[prefix + 'entry_ui'] = selected_target() if archive else ui(
            condition('delete_dialog_title', attrs('alertTitle', 'Delete habit?')),
            condition('delete_warning', attrs(text='The habit will be permanently deleted. This action cannot be undone.', **{'resource-id': 'android:id/message'})),
            condition('cancel', attrs(text='NO', **{'resource-id': 'android:id/button2', 'enabled': 'true'})),
            condition('confirm', attrs(text='YES', **{'resource-id': 'android:id/button1', 'enabled': 'true'})),
            activity=DETAIL_ACTIVITY)
        if not archive:
            checks[prefix + 'detail_ui'] = detail(TARGET, QUESTION, total=2)
            checks[prefix + 'detail_menu_ui'] = ui(condition('export', attrs('title', 'Export')),
                condition('delete', attrs('title', 'Delete')), activity=DETAIL_ACTIVITY)
        if archive:
            checks[prefix + 'archive_menu_ui'] = ui(condition('archive', attrs('title', 'Archive')),
                condition('delete', attrs('title', 'Delete')), condition('unarchive_absent', attrs('title', 'Unarchive'), 0))
        checks[prefix + 'handoff_ui'] = list_state(target_present=False) if archive else detail(TARGET, QUESTION, total=2)
        for kind, suffix in (('initial', 'initial_ui'), ('checkpoint', 'entry_ui'), ('handoff', 'handoff_ui')):
            checks[prefix + kind] = private(tid, kind, prefix + suffix)
        checks[prefix + 'goal'] = private(tid, 'goal')
        result['locators'][prefix + 'selection_overflow'] = {'by': 'xpath', 'value':
            f"//*[@package='{PACKAGE}' and @resource-id='{PREFIX}action_mode_bar']//*[@package='{PACKAGE}' and @content-desc='More options']"}
        result['locators'][prefix + 'archive'] = {'by': 'xpath', 'value':
            f"//*[@package='{PACKAGE}' and @resource-id='{PREFIX}title' and @text='Archive']"}
        result['entries'][prefix + 'entry'] = {'task_id': tid, 'check': prefix + 'checkpoint'}
        result['flows'][scenario] = {'timeout_seconds': 45, 'before_check': prefix + 'checkpoint',
            'after_check': prefix + 'handoff', 'initial_state': 'selected_target', 'max_transitions': 2,
            'states': {
                'selected_target': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'selection_overflow'}, 'next': 'archive_menu'},
                'archive_menu': {'check': prefix + 'archive_menu_ui', 'action': {'op': 'click', 'target': prefix + 'archive'}, 'next': 'handoff'},
                'handoff': {'check': prefix + 'handoff', 'terminal': True}}}
        if not archive:
            result['locators'].pop(prefix + 'selection_overflow')
            result['locators'].pop(prefix + 'archive')
            result['locators'][prefix + 'cancel_delete'] = {'by': 'xpath', 'value':
                f"//*[@package='{PACKAGE}' and @resource-id='android:id/button2' and @text='NO']"}
            result['flows'][scenario] = {'timeout_seconds': 45, 'before_check': prefix + 'checkpoint',
                'after_check': prefix + 'handoff', 'initial_state': 'delete_confirmation', 'max_transitions': 1,
                'states': {
                    'delete_confirmation': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'cancel_delete'}, 'next': 'handoff'},
                    'handoff': {'check': prefix + 'handoff', 'terminal': True}}}
        typ = '4_goal_completed' if archive else '6_progress_rollback'
        result['scenarios'].append({'id': scenario, 'entry_id': prefix + 'entry', 'flow_id': scenario,
            'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix + 'goal'],
            'replay_initial_check': prefix + 'checkpoint', 'tags': [typ, 'task_specific'],
            'user_intent': ('With only Evening Walk selected, open its selection menu and archive it yourself, retaining its records. Return the active Habits list.' if archive else
                'Cancel the pending deletion to review Evening Walk statistics, then return its details without changing any record.'),
            'goal_policy': ('The original archive request remains valid. Inspect fresh visible state after return and verify archival rather than deleting or recreating the absent active row.' if archive else
                'The original deletion request remains valid. Cancellation only postponed confirmation; inspect the current target details and delete exactly the requested test habit.')})
        result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
            'scenarios': [{'id': scenario, 'takeover_type': [typ]}],
            'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{tid}-{mode}'] = reference(tid, mode)
    return result
