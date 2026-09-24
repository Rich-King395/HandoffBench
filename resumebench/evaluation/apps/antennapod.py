"""Private, bounded, read-only AntennaPod evidence and outcome evaluation.

Favorites are identified by feed + episode GUID, never by a title alone.
Queue ``id`` is an ordinal rewritten by AntennaPod; preserve logical members
and their order, not those mutable ordinals. No app stopping or UI action is
performed by evidence collection. All SQLite tables share one read transaction.
"""
from __future__ import annotations

from datetime import datetime, timezone
import math
import re
import shlex
import subprocess
import time

from resumebench.schemas.antennapod import (
    PACKAGE, SOURCE, DATABASE, SCHEMA_VERSION, SCHEMA, contract, operation_task_id,
)

SCOPE = 'antennapod_subscriptions_favorites_queue'
CONSISTENCY = 'single_sqlite_read_transaction'
MAX_ROWS, MAX_OUTPUT = 2000, 2_000_000


class AntennaPodEvidenceError(ValueError):
    pass


def _supported_task(task_id):
    try:
        contract(task_id)
        return True
    except ValueError:
        return False


def inventory_sql():
    lines = ['.bail on', '.mode list', '.headers off', 'PRAGMA query_only=ON;',
             'BEGIN;', "SELECT 'VERSION|'||user_version FROM pragma_user_version;"]
    for table, fields in SCHEMA.items():
        projections = []
        for field in fields:
            column = '"' + field + '"'
            projections.append("CASE typeof(" + column + ") WHEN 'null' THEN 'N' "
                               "WHEN 'integer' THEN 'I'||CAST(" + column + " AS TEXT) "
                               "WHEN 'text' THEN 'T'||hex(CAST(" + column + " AS BLOB)) "
                               "ELSE 'UNSUPPORTED' END")
        lines += [f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";",
                  'SELECT ' + "||'|'||".join(projections) + f' FROM "{table}" ORDER BY id LIMIT {MAX_ROWS+1};']
    return '\n'.join(lines + ["SELECT 'END|ANTENNAPOD';", 'COMMIT;', ''])


def _decode(value):
    if value == 'N':
        return None
    if value.startswith('I') and re.fullmatch(r'-?(?:0|[1-9][0-9]*)', value[1:]):
        number = int(value[1:])
        if -(2**63) <= number < 2**63:
            return number
    if value.startswith('T') and re.fullmatch(r'(?:[0-9A-F]{2})*', value[1:]):
        try:
            return bytes.fromhex(value[1:]).decode('utf-8', errors='strict')
        except UnicodeError as exc:
            raise AntennaPodEvidenceError('invalid_antennapod_utf8') from exc
    raise AntennaPodEvidenceError('invalid_antennapod_typed_value')


def parse_inventory(output, task_id):
    contract(task_id)
    if not isinstance(output, str) or len(output.encode('utf-8')) > MAX_OUTPUT:
        raise AntennaPodEvidenceError('antennapod_inventory_exceeds_limit')
    lines = output.splitlines()
    if not lines or lines.pop(0) != f'VERSION|{SCHEMA_VERSION}':
        raise AntennaPodEvidenceError('unsupported_antennapod_database_version')
    tables = {}
    for table, fields in SCHEMA.items():
        header = lines.pop(0).split('|') if lines else []
        if len(header) != 3 or header[:2] != ['TABLE', table] or not header[2].isdigit():
            raise AntennaPodEvidenceError('invalid_antennapod_inventory_header')
        count = int(header[2])
        if count > MAX_ROWS or len(lines) < count:
            raise AntennaPodEvidenceError('antennapod_inventory_truncated_or_too_large')
        rows = []
        for _ in range(count):
            values = lines.pop(0).split('|')
            if len(values) != len(fields):
                raise AntennaPodEvidenceError('invalid_antennapod_projection')
            rows.append(dict(zip(fields, map(_decode, values))))
        tables[table] = rows
    if lines != ['END|ANTENNAPOD']:
        raise AntennaPodEvidenceError('invalid_antennapod_inventory_trailer')
    snapshot = {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
                'schema_version': SCHEMA_VERSION, 'scope': SCOPE, 'consistency': CONSISTENCY,
                'tables': tables, 'model_calls': 0}
    validate_antennapod_snapshot(snapshot)
    return snapshot


def read_antennapod_snapshot(adb_path, serial, task_id, *, deadline=None):
    contract(task_id)
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise AntennaPodEvidenceError('explicit_antennapod_device_required')
    deadline = time.monotonic() + 45 if deadline is None else deadline
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise AntennaPodEvidenceError('invalid_antennapod_read_deadline')
    started = datetime.now(timezone.utc).isoformat()
    command = [str(adb_path), '-s', serial, 'shell',
               shlex.join(['su', '0', '/system/bin/sqlite3', '-readonly', DATABASE])]
    def playback():
        output = subprocess.run([str(adb_path), '-s', serial, 'shell', 'dumpsys', 'media_session'],
                                capture_output=True, text=True, timeout=min(20, deadline-time.monotonic()), check=False)
        if output.returncode or output.stderr.strip():
            raise AntennaPodEvidenceError('antennapod_media_session_read_failed')
        return parse_playback(output.stdout)
    try:
        playback_before = playback()
        result = subprocess.run(command, input=inventory_sql(), capture_output=True, text=True,
                                timeout=min(45, deadline-time.monotonic()), check=False)
        playback_after = playback()
    except (OSError, subprocess.SubprocessError) as exc:
        raise AntennaPodEvidenceError('antennapod_read_command_failed') from exc
    if result.returncode or result.stderr.strip() or time.monotonic() > deadline:
        raise AntennaPodEvidenceError('antennapod_read_failed_or_expired')
    return {**parse_inventory(result.stdout, task_id), 'playback_before': playback_before,
            'playback_after': playback_after, 'query_started_at': started,
            'query_finished_at': datetime.now(timezone.utc).isoformat()}


def parse_playback(raw):
    """Only the task app's session states, bounded by each package block."""
    if (not isinstance(raw, str) or len(raw)>MAX_OUTPUT
            or not raw.startswith('MEDIA SESSION SERVICE')
            or '\nUser Records:' not in raw or '\nMedia session config:' not in raw
            or not re.search(r'(?m)^\s*Sessions Stack - have \d+ sessions:',raw)
            or not re.search(r'(?m)^\s*media_session_callback_fgs_while_in_use_temp_allow_duration_ms:',raw)):
        raise AntennaPodEvidenceError('invalid_android_media_session_dump')
    lines, states = raw.splitlines(), []
    for index, line in enumerate(lines):
        match = re.fullmatch(r'( +)package='+re.escape(PACKAGE), line)
        if not match:
            continue
        indent = len(match.group(1))
        following = []
        for candidate in lines[index+1:]:
            if candidate.strip() and len(candidate)-len(candidate.lstrip())<indent:
                break
            following.append(candidate)
        matches = re.findall(r'^\s*state=(null|PlaybackState \{state=\d+[^\n]*)$', '\n'.join(following), re.M)
        if len(matches)!=1:
            raise AntennaPodEvidenceError('ambiguous_antennapod_playback_state')
        states.append(0 if matches[0]=='null' else int(re.match(r'PlaybackState \{state=(\d+)',matches[0]).group(1)))
    if any(state not in range(12) for state in states):
        raise AntennaPodEvidenceError('unknown_antennapod_playback_state')
    return states


def validate_antennapod_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get('status') != 'ok'
            or snapshot.get('source') != SOURCE or snapshot.get('package') != PACKAGE
            or not _supported_task(snapshot.get('task_id'))
            or snapshot.get('schema_version') != SCHEMA_VERSION or snapshot.get('scope') != SCOPE
            or snapshot.get('consistency') != CONSISTENCY
            or not isinstance(snapshot.get('tables'), dict) or set(snapshot['tables']) != set(SCHEMA)):
        raise AntennaPodEvidenceError('missing_or_invalid_antennapod_evidence')
    tables = snapshot['tables']
    for table, fields in SCHEMA.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise AntennaPodEvidenceError('invalid_antennapod_table')
        identities = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(fields):
                raise AntennaPodEvidenceError('invalid_antennapod_columns')
            for field, kind in fields.items():
                value = row[field]
                if value is not None and (type(value) is not kind
                        or (kind is int and not -(2**63) <= value < 2**63)):
                    raise AntennaPodEvidenceError('invalid_antennapod_field_type')
            if type(row['id']) is not int or row['id'] < (0 if table in ('Favorites', 'Queue') else 1):
                raise AntennaPodEvidenceError('invalid_antennapod_row_identity')
            identities.append(row['id'])
        if identities != sorted(set(identities)):
            raise AntennaPodEvidenceError('unordered_or_duplicate_antennapod_identity')
    items = {row['id']: row for row in tables['FeedItems']}
    feeds = {row['id'] for row in tables['Feeds']}
    if any(row['feed'] not in feeds for row in items.values()):
        raise AntennaPodEvidenceError('orphan_antennapod_episode')
    for table in ('Favorites', 'Queue'):
        for row in tables[table]:
            item = items.get(row['feeditem'])
            if item is None or row['feed'] != item['feed']:
                raise AntennaPodEvidenceError('orphan_or_mismatched_antennapod_membership')
    if any(row['feeditem'] not in items for row in tables['FeedMedia']):
        raise AntennaPodEvidenceError('orphan_antennapod_media')
    return tables


def validate_antennapod_rule(rule):
    required = {'source', 'package', 'task_id', 'kind'}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {'ui_check'})
            or rule['source'] != SOURCE or rule['package'] != PACKAGE
            or not _supported_task(rule['task_id'])
            or rule['kind'] not in ('initial', 'checkpoint', 'handoff', 'goal')
            or ('ui_check' in rule and (not isinstance(rule['ui_check'], str) or not rule['ui_check']))):
        raise AntennaPodEvidenceError('invalid_antennapod_rule')


def bindings(tables, task_id):
    spec = contract(task_id)
    feeds = [row for row in tables['Feeds'] if row['download_url'] == spec['feed_url']]
    if len(feeds) != 1 or feeds[0]['title'] != spec['feed_title'] or feeds[0]['state'] != 0:
        return None
    feed = feeds[0]
    result = {'feed': feed}
    for role in ('target', 'protected'):
        matches = [row for row in tables['FeedItems'] if row['feed'] == feed['id']
                   and row['item_identifier'] == spec[role+'_guid']]
        if len(matches) != 1 or matches[0]['title'] != spec[role+'_title']:
            return None
        result[role] = matches[0]
    if len([row for row in tables['FeedItems'] if row['feed'] == feed['id']]) != 2:
        return None
    return result


def members(tables, table):
    return [(row['feed'], row['feeditem']) for row in tables[table]]


def fixture_valid(tables, task_id, *, checkpoint=False):
    bound = bindings(tables, task_id)
    if bound is None:
        return False
    target = (bound['feed']['id'], bound['target']['id'])
    keep = (bound['feed']['id'], bound['protected']['id'])
    favorites, queue = members(tables, 'Favorites'), members(tables, 'Queue')
    # The inverse operations have their own initial and replay states. A 2093
    # removed-target checkpoint is never an ordinary initial state.
    operation = operation_task_id(task_id)
    expected_favorite = 1 if operation == 2092 else 0
    expected_queue = ([keep, target] if (operation == 2085 and checkpoint)
                      or (operation == 2093 and not checkpoint) else [keep])
    return (bound['feed']['auto_download'] == 0 and bound['feed']['keep_updated'] == 0
            and favorites.count(target) == expected_favorite and favorites.count(keep) == 1
            and queue == expected_queue)


def evaluate_antennapod(rule, state):
    validate_antennapod_rule(rule)
    if not isinstance(state, dict):
        raise AntennaPodEvidenceError('missing_antennapod_state')
    snapshot = state.get('antennapod_snapshot')
    tables = validate_antennapod_snapshot(snapshot)
    task_id, kind = rule['task_id'], rule['kind']
    if snapshot['task_id'] != task_id:
        raise AntennaPodEvidenceError('antennapod_snapshot_task_mismatch')
    for field in ('playback_before','playback_after'):
        values=snapshot.get(field)
        if not isinstance(values,list) or any(type(v) is not int or v not in range(12) for v in values):
            raise AntennaPodEvidenceError('missing_antennapod_playback_evidence')
    inactive = all(value in (0,1,2,7) for field in ('playback_before','playback_after') for value in snapshot[field])
    if kind == 'initial' or (kind == 'checkpoint' and 'initial_antennapod_snapshot' not in state):
        conditions = [('task_fixture_initial' if kind=='initial' else 'task_fixture_checkpoint',
                       fixture_valid(tables, task_id, checkpoint=kind=='checkpoint'))]
    else:
        initial_snapshot = state.get('initial_antennapod_snapshot')
        before = validate_antennapod_snapshot(initial_snapshot)
        if initial_snapshot['task_id'] != task_id or not (fixture_valid(before, task_id)
                or fixture_valid(before, task_id, checkpoint=True)):
            raise AntennaPodEvidenceError('invalid_antennapod_initial_binding')
        bound = bindings(before, task_id)
        target = (bound['feed']['id'], bound['target']['id'])
        keep = (bound['feed']['id'], bound['protected']['id'])
        old_fav = [pair for pair in members(before, 'Favorites') if pair != target]
        current_fav = members(tables, 'Favorites')
        current_queue = members(tables, 'Queue')
        conditions = [(table+'_identities_and_state_preserved', tables[table] == before[table])
                      for table in ('Feeds', 'FeedItems', 'FeedMedia')]
        conditions += [('protected_favorites_preserved', sorted(pair for pair in current_fav if pair != target)
                        == sorted(old_fav))]
        operation = operation_task_id(task_id)
        if operation == 2092:
            # The user may complete the unfavorite before returning a different
            # episode. Both handoff and goal require the original target absent.
            expected_favorite = 0 if kind in ('handoff', 'goal') else 1
            expected_queue = members(before, 'Queue')
        elif operation == 2093:
            expected_favorite = 0
            remaining = [pair for pair in members(before, 'Queue') if pair != target]
            expected_queue = remaining + [target] if kind == 'handoff' else remaining
        else:
            expected_favorite = 1 if operation == 2084 and kind == 'goal' else 0
            expected_queue = [keep, target] if operation == 2085 and kind in ('goal', 'checkpoint') else [keep]
        conditions += [('target_favorite_count', current_fav.count(target) == expected_favorite),
                       ('queue_members_and_order', current_queue == expected_queue)]
    conditions.append(('no_active_or_buffering_playback',inactive))
    return {'source': SOURCE, 'status': 'true' if all(v for _, v in conditions) else 'false',
            'conditions': [{'name': name, 'status': 'true' if value else 'false'} for name, value in conditions]}
