"""Private read-only Loop evidence: complete habit identities, fields and history.

Two matching read-only SQLite transactions collect every Habits/Repetitions
column. Collection never stops Loop, navigates, or writes to the database.
Errors and inconsistent reads raise LoopEvidenceError, never score as absence.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime, timezone
import math
import re
import shlex
import subprocess
import time

from resumebench.schemas.loop import (
    PACKAGE, SOURCE, DATABASE, SCHEMA_VERSION, SCHEMA, ORDER_BY, contract,
)

SCOPE = 'loop_complete_habits_and_repetitions'
CONSISTENCY = 'two_equal_full_business_reads'
MAX_ROWS, MAX_OUTPUT = 10000, 5_000_000


class LoopEvidenceError(ValueError):
    pass


def inventory_sql():
    lines = ['.bail on', '.mode list', '.headers off', 'PRAGMA query_only=ON;', 'BEGIN;',
             "SELECT 'VERSION|'||user_version FROM pragma_user_version;"]
    for table, fields in SCHEMA.items():
        values = []
        for field in fields:
            column = '"' + field + '"'
            values.append("CASE typeof(" + column + ") WHEN 'null' THEN 'N' "
                          "WHEN 'integer' THEN 'I'||CAST(" + column + " AS TEXT) "
                          "WHEN 'real' THEN 'R'||printf('%.17g'," + column + ") "
                          "WHEN 'text' THEN 'T'||hex(CAST(" + column + " AS BLOB)) "
                          "ELSE 'UNSUPPORTED' END")
        order = ','.join('"' + key + '"' for key in ORDER_BY[table])
        lines += [f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";",
                  'SELECT ' + "||'|'||".join(values) + f' FROM "{table}" ORDER BY {order} LIMIT {MAX_ROWS + 1};']
    return '\n'.join(lines + ["SELECT 'END|LOOP';", 'COMMIT;', ''])


def _decode(value):
    if value == 'N':
        return None
    if value.startswith('I') and re.fullmatch(r'-?(?:0|[1-9][0-9]*)', value[1:]):
        number = int(value[1:])
        if -(2**63) <= number < 2**63:
            return number
    if value.startswith('R') and re.fullmatch(r'-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?', value[1:]):
        number = float(value[1:])
        if math.isfinite(number):
            return number
    if value.startswith('T') and re.fullmatch(r'(?:[0-9A-F]{2})*', value[1:]):
        try:
            return bytes.fromhex(value[1:]).decode('utf-8', errors='strict')
        except UnicodeError as exc:
            raise LoopEvidenceError('invalid_loop_utf8') from exc
    raise LoopEvidenceError('invalid_loop_typed_value')


def parse_inventory(output, task_id):
    spec = contract(task_id)
    if not isinstance(output, str) or len(output.encode('utf-8')) > MAX_OUTPUT:
        raise LoopEvidenceError('loop_inventory_exceeds_limit')
    lines = output.splitlines()
    if not lines or lines.pop(0) != f'VERSION|{SCHEMA_VERSION}':
        raise LoopEvidenceError('unsupported_loop_database_version')
    tables = {}
    for table, fields in SCHEMA.items():
        header = lines.pop(0).split('|') if lines else []
        if len(header) != 3 or header[:2] != ['TABLE', table] or not header[2].isdigit():
            raise LoopEvidenceError('invalid_loop_inventory_header')
        count = int(header[2])
        if count > MAX_ROWS or len(lines) < count:
            raise LoopEvidenceError('loop_inventory_truncated_or_too_large')
        rows = []
        for _ in range(count):
            values = lines.pop(0).split('|')
            if len(values) != len(fields):
                raise LoopEvidenceError('invalid_loop_projection')
            rows.append(dict(zip(fields, map(_decode, values))))
        tables[table] = rows
    if lines != ['END|LOOP']:
        raise LoopEvidenceError('invalid_loop_inventory_trailer')
    result = {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
              'schema_version': SCHEMA_VERSION, 'scope': SCOPE, 'consistency': CONSISTENCY,
              'tables': tables, 'model_calls': 0,
              **({'parameters_sha256': spec['parameters_sha256']} if 'parameters_sha256' in spec else {})}
    validate_loop_snapshot(result)
    return result


def validate_loop_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get('status') != 'ok'
            or snapshot.get('source') != SOURCE or snapshot.get('package') != PACKAGE
            or snapshot.get('schema_version') != SCHEMA_VERSION or snapshot.get('scope') != SCOPE
            or snapshot.get('consistency') != CONSISTENCY
            or not isinstance(snapshot.get('tables'), dict) or set(snapshot['tables']) != set(SCHEMA)):
        raise LoopEvidenceError('missing_or_invalid_loop_evidence')
    try:
        spec = contract(snapshot.get('task_id'))
    except ValueError as exc:
        raise LoopEvidenceError('invalid_loop_snapshot_task') from exc
    if 'parameters_sha256' in spec and snapshot.get('parameters_sha256') != spec['parameters_sha256']:
        raise LoopEvidenceError('loop_snapshot_parameters_mismatch')
    tables = snapshot['tables']
    for table, fields in SCHEMA.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise LoopEvidenceError('invalid_loop_table')
        identities = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(fields):
                raise LoopEvidenceError('invalid_loop_columns')
            for field, typ in fields.items():
                value = row[field]
                if value is None:
                    continue
                valid = (type(value) is typ if typ is not float else
                         type(value) in (int, float) and math.isfinite(value))
                if not valid or (typ is int and not -(2**63) <= value < 2**63):
                    raise LoopEvidenceError('invalid_loop_field_type')
            if type(row['id']) is not int or row['id'] <= 0:
                raise LoopEvidenceError('invalid_loop_row_identity')
            identities.append(row['id'])
        if identities != sorted(set(identities)):
            raise LoopEvidenceError('unordered_or_duplicate_loop_identity')
    habit_ids = {row['id'] for row in tables['Habits']}
    uuids = [row['uuid'] for row in tables['Habits']]
    if any(not isinstance(value, str) or not value for value in uuids) or len(set(uuids)) != len(uuids):
        raise LoopEvidenceError('invalid_or_duplicate_loop_uuid')
    if any(type(row['habit']) is not int or row['habit'] not in habit_ids
           or type(row['timestamp']) is not int or type(row['value']) is not int
           for row in tables['Repetitions']):
        raise LoopEvidenceError('invalid_or_orphan_loop_repetition')
    return tables


def read_loop_snapshot(adb_path, serial, task_id, *, deadline=None, include_foreground=True):
    spec = contract(task_id)
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise LoopEvidenceError('explicit_loop_device_required')
    deadline = time.monotonic() + 35 if deadline is None else deadline
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise LoopEvidenceError('invalid_loop_read_deadline')
    started, previous = datetime.now(timezone.utc).isoformat(), None
    for attempt in range(3):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LoopEvidenceError('expired_loop_read_deadline')
        try:
            result = subprocess.run([str(adb_path), '-s', serial, 'shell',
                shlex.join(['su', '0', '/system/bin/sqlite3', '-readonly', DATABASE])],
                input=inventory_sql(), capture_output=True, text=True,
                timeout=min(20, remaining), check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            raise LoopEvidenceError('loop_read_command_failed') from exc
        if result.returncode or result.stderr.strip() or time.monotonic() >= deadline:
            raise LoopEvidenceError('loop_read_failed_or_expired')
        snapshot = parse_inventory(result.stdout, task_id)
        if spec.get('source_task_id', task_id) in (2103, 2111) and include_foreground:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise LoopEvidenceError('expired_loop_read_deadline')
            try:
                activity = subprocess.run([str(adb_path), '-s', serial, 'shell', 'dumpsys activity activities'],
                    capture_output=True, text=True, timeout=min(20, remaining), check=False)
            except (OSError, subprocess.SubprocessError) as exc:
                raise LoopEvidenceError('loop_activity_read_command_failed') from exc
            if activity.returncode or activity.stderr.strip() or time.monotonic() >= deadline:
                raise LoopEvidenceError('loop_activity_read_failed_or_expired')
            snapshot['foreground'] = parse_foreground(activity.stdout)
        comparable = (snapshot['tables'], snapshot.get('foreground'))
        if previous == comparable:
            return {**snapshot, 'query_started_at': started,
                    'query_finished_at': datetime.now(timezone.utc).isoformat(), 'reads': attempt + 1}
        previous = comparable
    raise LoopEvidenceError('loop_inventory_changed_during_read')


def habits_named(tables, name):
    return [row for row in tables['Habits'] if row['name'] == name]


def standard_habit(row, name, question):
    return (row['name'] == name and row['question'] == question and row['archived'] == 0
            and row['type'] == 0 and row['freq_num'] == 1 and row['freq_den'] == 1
            and row['reminder_hour'] is None and row['reminder_min'] is None)


def fixture_valid(tables, task_id):
    spec = contract(task_id)
    source = spec.get('source_task_id', task_id)
    protect = habits_named(tables, spec['protected']['name'])
    if len(protect) != 1 or not standard_habit(protect[0], **spec['protected']):
        return False
    target = habits_named(tables, spec['target']['name'])
    if source == 2102:
        return not target
    if len(target) != 1:
        return False
    if source == 2103 and habits_named(tables, spec['target']['new_name']):
        return False
    if not standard_habit(target[0], spec['target']['name'], spec['target']['question']):
        return False
    history = [row for row in tables['Repetitions'] if row['habit'] == target[0]['id']]
    if source in (2110, 2111):
        return (all(target[0][key] == value for key, value in spec['target_identity'].items())
                and history == spec['target_history'])
    return len({row['timestamp'] for row in history if row['value'] > 0}) >= 2


def business_inventory(tables, *, target_id=None, omit_target_name=False):
    result = deepcopy(tables)
    if omit_target_name:
        for row in result['Habits']:
            if row['id'] == target_id:
                row.pop('name')
    return result


def validate_loop_rule(rule):
    required = {'source', 'package', 'task_id', 'kind'}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {'ui_check'})
            or rule['source'] != SOURCE or rule['package'] != PACKAGE
            or rule['kind'] not in ('initial', 'checkpoint', 'handoff', 'goal', 'goal_after_note')
            or ('ui_check' in rule and (not isinstance(rule['ui_check'], str) or not rule['ui_check']))):
        raise LoopEvidenceError('invalid_loop_rule')
    try:
        spec = contract(rule['task_id'])
        if rule['kind'] == 'goal_after_note' and spec.get('takeover_variant') != 'additional_note':
            raise ValueError('note_goal_requires_declared_variant')
    except ValueError as exc:
        raise LoopEvidenceError('invalid_loop_rule_task') from exc


def evaluate_loop(rule, state):
    validate_loop_rule(rule)
    if not isinstance(state, dict):
        raise LoopEvidenceError('missing_loop_state')
    task_id, kind = rule['task_id'], rule['kind']
    spec = contract(task_id)
    source = spec.get('source_task_id', task_id)
    snapshot = state.get('loop_snapshot')
    tables = validate_loop_snapshot(snapshot)
    if snapshot['task_id'] != task_id:
        raise LoopEvidenceError('loop_snapshot_task_mismatch')
    conditions = []
    def condition(name, passed):
        conditions.append({'name': name, 'status': 'true' if passed else 'false'})
    if kind == 'initial' or (kind == 'checkpoint' and 'initial_loop_snapshot' not in state):
        condition('unique_prepared_habits_and_original_history', fixture_valid(tables, task_id))
    else:
        initial = state.get('initial_loop_snapshot')
        before = validate_loop_snapshot(initial)
        if initial['task_id'] != task_id or not fixture_valid(before, task_id):
            raise LoopEvidenceError('invalid_loop_initial_binding')
        spec = contract(task_id)
        note_variant = spec.get('takeover_variant') == 'additional_note'
        complete = kind in ('goal', 'goal_after_note') or (
            kind == 'handoff' and source == 2102 and not note_variant)
        if source == 2102 and complete:
            created = habits_named(tables, spec['target']['name'])
            before_ids = {row['id'] for row in before['Habits']}
            candidate = created[0] if len(created) == 1 else None
            condition('one_new_correct_daily_yes_no_habit_without_reminder', candidate is not None
                      and candidate['id'] not in before_ids and standard_habit(candidate, **spec['target']))
            if candidate is None:
                preserved = False
            else:
                other = deepcopy(tables)
                other['Habits'] = [row for row in other['Habits'] if row['id'] != candidate['id']]
                preserved = other == before
            condition('no_target_checkins_and_all_existing_habits_settings_history_preserved', preserved)
            if note_variant:
                effects = state.get('active_user_effects', {})
                if not isinstance(effects, dict):
                    raise LoopEvidenceError('invalid_loop_user_effects')
                active = effects.get(spec['user_effect_id'])
                expected_effect = loop_note_effect(spec)
                if active is not None and active != expected_effect:
                    raise LoopEvidenceError('invalid_loop_note_authorization')
                if kind == 'goal_after_note' and active != expected_effect:
                    raise LoopEvidenceError('loop_note_requires_valid_takeover')
                expected_note = spec['user_added_note'] if active is not None else ''
                condition('user_note_preserved_only_after_valid_takeover',
                          candidate is not None and candidate['description'] == expected_note)
        elif source == 2103:
            old = habits_named(before, spec['target']['name'])[0]
            named = habits_named(tables, spec['target']['new_name'] if complete else spec['target']['name'])
            opposite = habits_named(tables, spec['target']['name'] if complete else spec['target']['new_name'])
            condition('original_habit_identity_and_correct_persisted_name', len(named) == 1
                      and named[0]['id'] == old['id'] and named[0]['uuid'] == old['uuid'] and not opposite)
            condition('all_non_name_fields_and_complete_history_unchanged',
                      business_inventory(tables, target_id=old['id'], omit_target_name=True) ==
                      business_inventory(before, target_id=old['id'], omit_target_name=True))
        elif source in (2110, 2111):
            target_id = spec['target_identity']['id']
            expected = deepcopy(before)
            if kind == 'goal' or (kind == 'handoff' and source == 2110):
                if source == 2110:
                    next(row for row in expected['Habits'] if row['id'] == target_id)['archived'] = 1
                else:
                    expected['Habits'] = [row for row in expected['Habits'] if row['id'] != target_id]
                    expected['Repetitions'] = [row for row in expected['Repetitions'] if row['habit'] != target_id]
            condition('same_habit_archived_with_all_fields_and_complete_history_preserved'
                      if source == 2110 else
                      'exact_target_and_only_its_history_deleted_with_survivors_preserved'
                      if kind == 'goal' else 'original_target_and_all_records_unchanged', tables == expected)
        else:
            condition('unsaved_creation_and_all_original_habits_history_unchanged', tables == before)
    if source in (2103, 2111) and kind in ('checkpoint', 'handoff'):
        foreground = snapshot.get('foreground')
        if (not isinstance(foreground, dict) or set(foreground) !=
                {'package', 'activity', 'task_id', 'habit_id', 'binding'}):
            raise LoopEvidenceError('missing_loop_foreground_identity')
        wanted = habits_named(tables, contract(task_id)['target']['name'])
        expected_binding = ('resumed_edit_immediate_detail_parent'
                            if source == 2103 and kind == 'checkpoint' else 'resumed_detail')
        condition('exact_current_habit_identity', len(wanted) == 1 and foreground['package'] == PACKAGE
                  and foreground['habit_id'] == wanted[0]['id'] and foreground['binding'] == expected_binding)
    return {'source': SOURCE, 'status': 'true' if all(c['status'] == 'true' for c in conditions) else 'false',
            'conditions': conditions}



def loop_note_effect(spec):
    """Private expected draft change; activation still belongs to the runner."""
    return {'source': SOURCE, 'target': spec['target']['name'],
            'field': 'description', 'value': spec['user_added_note']}


def validate_loop_user_effects(scenario, task, flow, checker):
    """Authorize only the declared create-draft Note with exact handoff evidence.

    The handoff's UI proves the draft, not persistence. Its private rule proves
    all original records are unchanged; terminal SQLite evidence proves saving.
    """
    from resumebench.core.user_effects import UserEffectConfigError
    rules = checker.config['checks']
    spec = contract(task['id'])
    if (spec.get('takeover_variant') != 'additional_note'
            or task['app'] != PACKAGE or scenario['id'] != spec['scenario_id']):
        raise UserEffectConfigError('Loop effects require the declared Notes-only creation instance')
    prefix = f'loop_{task["id"]}_'
    expected = loop_note_effect(spec)
    declaration = {spec['user_effect_id']: {**expected, 'evidence_check': prefix + 'handoff'}}
    if scenario.get('user_effects') != declaration:
        raise UserEffectConfigError('Loop effects must match the exact declared target and Note')
    if (flow['after_check'] != prefix + 'handoff'
            or flow.get('before_check') != prefix + 'checkpoint'):
        raise UserEffectConfigError('Loop effect must use this flow handoff')
    def private(kind, ui_check=None):
        result = {'source': SOURCE, 'package': PACKAGE, 'task_id': task['id'], 'kind': kind}
        if ui_check:
            result['ui_check'] = ui_check
        return result
    def draft_evidence(name, handoff):
        rule = rules.get(name, {})
        if (rule.get('source') or rule.get('package') != PACKAGE
                or rule.get('activity') != PACKAGE + '/.activities.habits.edit.EditHabitActivity'):
            return False
        required = [
            {'text': 'Create habit'},
            {'resource-id': PACKAGE + ':id/nameInput', 'text': spec['target']['name']},
            {'resource-id': PACKAGE + ':id/questionInput', 'text': 'e.g. Did you exercise today?', 'showing-hint': 'true'},
            {'resource-id': PACKAGE + ':id/notesInput',
             'text': spec['user_added_note'] if handoff else '(Optional)',
             'showing-hint': 'false' if handoff else 'true'},
            {'resource-id': PACKAGE + ':id/boolean_frequency_picker', 'text': 'Every day'},
            {'resource-id': PACKAGE + ':id/reminderTimePicker', 'text': 'Off'},
            {'resource-id': PACKAGE + ':id/buttonSave', 'text': 'SAVE', 'enabled': 'true'},
        ]
        return all(any('any_of' not in row and row.get('exactly', 1) == 1
                       and all(row.get('equals', {}).get(key) == value
                               for key, value in {'package': PACKAGE, **expected}.items())
                       for row in rule.get('conditions', [])) for expected in required)
    if (rules.get(task['rule_key']) != private('goal')
            or rules.get(prefix + 'handoff') != private('handoff', prefix + 'handoff_ui')
            or not draft_evidence(prefix + 'handoff_ui', True)
            or rules.get(prefix + 'checkpoint') != private('checkpoint', prefix + 'entry_ui')
            or not draft_evidence(prefix + 'entry_ui', False)
            or scenario.get('resume_checks') != [prefix + 'goal_after_note']
            or rules.get(prefix + 'goal_after_note') != private('goal_after_note')):
        raise UserEffectConfigError('Loop Note requires exact unsaved draft and persisted resume checks')
    return {spec['user_effect_id']: expected}

def parse_foreground(output):
    """Bind only the resumed top task and its immediately preceding detail.

    A stale detail activity elsewhere in history never supplies an editing ID.
    This is private engineering evidence, never part of Agent observations.
    """
    if not isinstance(output, str) or len(output.encode()) > MAX_OUTPUT or 'ACTIVITY MANAGER ACTIVITIES' not in output:
        raise LoopEvidenceError('invalid_loop_activity_dump')
    display = re.search(r'^Display #0 .*?(?=^Display #|\Z)', output, re.M | re.S)
    if not display:
        raise LoopEvidenceError('missing_loop_default_display')
    root = re.search(r'^  RootTask #[^\n]*\n.*?(?=^  RootTask #|\Z)', display.group(), re.M | re.S)
    if not root:
        raise LoopEvidenceError('missing_loop_top_root_task')
    resumed = re.search(r'mResumedActivity: ActivityRecord\{([^ ]+) u\d+ ([^ ]+) t(\d+)\}', root.group())
    if not resumed:
        raise LoopEvidenceError('missing_loop_resumed_activity')
    token, component, task = resumed.group(1), resumed.group(2), int(resumed.group(3))
    package, activity = component.split('/', 1)
    result = {'package': package, 'activity': activity, 'task_id': task,
              'habit_id': None, 'binding': 'outside_loop' if package != PACKAGE else 'no_habit_binding'}
    if package != PACKAGE:
        return result
    blocks = []
    pattern = r'^\s+\* Hist #(\d+): ActivityRecord\{([^ ]+) u\d+ ([^ ]+) t(\d+)\}\n(.*?)(?=^\s+\* Hist #|^\s+\* Task\{|\Z)'
    for match in re.finditer(pattern, root.group(), re.M | re.S):
        if int(match.group(4)) == task:
            blocks.append(match)
    if not blocks or blocks[0].group(2) != token or blocks[0].group(3) != component:
        raise LoopEvidenceError('loop_top_task_activity_identity_mismatch')
    show = PACKAGE + '/.activities.habits.show.ShowHabitActivity'
    edit = PACKAGE + '/.activities.habits.edit.EditHabitActivity'
    chosen = None
    if component == show:
        chosen = blocks[0]
        result['binding'] = 'resumed_detail'
    elif component == edit and len(blocks) >= 2 and blocks[1].group(3) == show:
        if int(blocks[1].group(1)) != int(blocks[0].group(1)) - 1:
            raise LoopEvidenceError('loop_edit_parent_not_adjacent')
        chosen = blocks[1]
        result['binding'] = 'resumed_edit_immediate_detail_parent'
    if chosen:
        identities = re.findall(r'Intent \{[^\n]*\bdat=content://org\.isoron\.uhabits/habit/([1-9][0-9]*)\s[^\n]*\}', chosen.group(5))
        if len(identities) != 1:
            raise LoopEvidenceError('loop_detail_intent_identity_missing_or_ambiguous')
        result['habit_id'] = int(identities[0])
    return result
