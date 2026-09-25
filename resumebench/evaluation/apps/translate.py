"""Bounded read-only SQLite evidence for signed-out, offline saved phrases.

A complete inventory comes from the observed favorite/history/phrasebook stores,
not UI absence. Two identical business projections are required. The reader
never changes app state, network settings, accounts, or downloaded language data.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import time

from resumebench.schemas.translate import (
    PACKAGE, SOURCE, SCHEMA_VERSION, FIELDS, DATABASES, TARGET, PROTECTED,
    contract, contract_sha256, normalize, CLIPBOARD_PLACEHOLDER,
)

SCOPE = 'translate_complete_local_saved_history_and_cloud'
CONSISTENCY = 'two_equal_readonly_sqlite_business_projections'
MAX_ROWS, MAX_OUTPUT = 2000, 4_000_000
ASSETS_MANIFEST = Path(__file__).resolve().parents[3] / 'scripts/translate/offline_assets.json'


class TranslateEvidenceError(ValueError):
    pass


def offline_assets():
    try:
        doc = json.loads(ASSETS_MANIFEST.read_text(encoding='utf-8'))
    except (OSError, ValueError) as exc:
        raise TranslateEvidenceError('translate_offline_assets_not_calibrated') from exc
    if not isinstance(doc, dict):
        raise TranslateEvidenceError('invalid_translate_offline_assets_manifest')
    rows = doc.get('files')
    prefix = f'/data/data/{PACKAGE}/files/'
    if (doc.get('version') != 1 or doc.get('package') != PACKAGE or not isinstance(rows, list)
            or not rows or len(rows) > 200 or any(not isinstance(row, dict)
                or set(row) != {'path', 'sha256'} or not isinstance(row['path'], str)
                or not row['path'].startswith(prefix) or '..' in row['path'].split('/')
                or not re.fullmatch(r'[a-zA-Z0-9_./-]+', row['path'])
                or not isinstance(row['sha256'], str)
                or not re.fullmatch(r'[0-9a-f]{64}', row['sha256']) for row in rows)
            or len({row['path'] for row in rows}) != len(rows)):
        raise TranslateEvidenceError('invalid_translate_offline_assets_manifest')
    return sorted(rows, key=lambda row: row['path'])


def _run(adb_path, serial, arguments, deadline, *, input=None):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise TranslateEvidenceError('translate_evidence_deadline_expired')
    try:
        result = subprocess.run([str(adb_path), '-s', serial, 'shell', shlex.join(arguments)],
            input=input, capture_output=True, text=True, timeout=min(60, remaining), check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise TranslateEvidenceError('translate_read_command_failed') from exc
    if result.returncode or result.stderr.strip() or len(result.stdout.encode()) > MAX_OUTPUT:
        raise TranslateEvidenceError('translate_read_failed_or_oversized')
    return result.stdout


def parse_environment(settings, connectivity, accounts, hashes):
    if (not isinstance(settings, dict) or set(settings) != {'airplane_mode_on', 'wifi_on', 'mobile_data'}
            or any(settings[key] != ('1' if key == 'airplane_mode_on' else '0') for key in settings)
            or not isinstance(connectivity, str)
            or re.findall(r'(?m)^[ \t]*Active default network:[ \t]*([^\r\n]+?)[ \t]*$', connectivity) != ['none']):
        raise TranslateEvidenceError('translate_device_not_offline')
    counts = re.findall(r'(?m)^[ \t]*Accounts: (\d+)[ \t]*$', accounts) if isinstance(accounts, str) else []
    if not counts or any(int(value) != 0 for value in counts):
        raise TranslateEvidenceError('translate_device_not_signed_out')
    expected = offline_assets()
    actual = []
    if not isinstance(hashes, str):
        raise TranslateEvidenceError('missing_translate_offline_hashes')
    for line in hashes.splitlines():
        match = re.fullmatch(r'([0-9a-f]{64})  (/.+)', line)
        if not match:
            raise TranslateEvidenceError('invalid_translate_offline_hashes')
        actual.append({'path': match[2], 'sha256': match[1]})
    if sorted(actual, key=lambda row: row['path']) != expected:
        raise TranslateEvidenceError('translate_offline_assets_changed')
    return {'airplane_mode_on': 1, 'wifi_on': 0, 'mobile_data': 0,
            'default_network': 'none', 'account_count': 0, 'offline_assets': expected}


def verify_offline_environment(adb_path, serial, *, deadline=None):
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise TranslateEvidenceError('explicit_translate_device_required')
    deadline = time.monotonic() + 60 if deadline is None else deadline
    settings = {key: _run(adb_path, serial, ['settings', 'get', 'global', key], deadline).strip()
                for key in ('airplane_mode_on', 'wifi_on', 'mobile_data')}
    connectivity = _run(adb_path, serial, ['dumpsys', 'connectivity'], deadline)
    accounts = _run(adb_path, serial, ['dumpsys', 'account'], deadline)
    hashes = _run(adb_path, serial, ['su', '0', 'sha256sum',
                  *(row['path'] for row in offline_assets())], deadline)
    return parse_environment(settings, connectivity, accounts, hashes)


def inventory_sql(name='saved'):
    if name not in DATABASES:
        raise TranslateEvidenceError('unsupported_translate_database')
    lines = ['.bail on', '.headers off', '.mode list', 'PRAGMA query_only=ON;', 'BEGIN;',
             f"SELECT 'VERSION|{name}|'||user_version FROM pragma_user_version;",
             f"SELECT 'TABLE|{name}|'||COUNT(*) FROM entries;"]
    projections = []
    for field in FIELDS:
        col = '"'+field+'"'
        projections.append("CASE typeof("+col+") WHEN 'null' THEN 'N' WHEN 'integer' THEN 'I'||CAST("
            +col+" AS TEXT) WHEN 'text' THEN 'T'||hex(CAST("+col+" AS BLOB)) ELSE 'UNSUPPORTED' END")
    lines.append('SELECT '+"||'|'||".join(projections)+f' FROM entries ORDER BY id LIMIT {MAX_ROWS+1};')
    return '\n'.join([*lines, f"SELECT 'END|{name}';", 'COMMIT;', ''])


def _decode(value):
    if value == 'N':
        return None
    if re.fullmatch(r'I-?(?:0|[1-9][0-9]*)', value):
        number = int(value[1:])
        if -(2**63) <= number < 2**63:
            return number
    if re.fullmatch(r'T(?:[0-9A-F]{2})*', value):
        try:
            return bytes.fromhex(value[1:]).decode('utf-8', errors='strict')
        except UnicodeError as exc:
            raise TranslateEvidenceError('invalid_translate_utf8') from exc
    raise TranslateEvidenceError('invalid_translate_typed_value')


def parse_inventory(output, task_id):
    contract(task_id)
    if not isinstance(output, str) or len(output.encode('utf-8')) > MAX_OUTPUT:
        raise TranslateEvidenceError('invalid_translate_inventory_size')
    lines, tables = output.splitlines(), {}
    for name in DATABASES:
        if not lines or lines.pop(0) != f'VERSION|{name}|{SCHEMA_VERSION}':
            raise TranslateEvidenceError('unsupported_translate_database_version')
        header = lines.pop(0).split('|') if lines else []
        if len(header) != 3 or header[:2] != ['TABLE', name] or not header[2].isdigit():
            raise TranslateEvidenceError('invalid_translate_inventory_header')
        count = int(header[2])
        if count > MAX_ROWS or len(lines) < count:
            raise TranslateEvidenceError('translate_inventory_truncated_or_oversized')
        rows = []
        for _ in range(count):
            values = lines.pop(0).split('|')
            if len(values) != len(FIELDS):
                raise TranslateEvidenceError('invalid_translate_projection')
            rows.append(dict(zip(FIELDS, map(_decode, values))))
        tables[name] = rows
        if not lines or lines.pop(0) != 'END|'+name:
            raise TranslateEvidenceError('invalid_translate_database_trailer')
    if lines:
        raise TranslateEvidenceError('invalid_translate_inventory_trailer')
    snapshot = {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
        'contract_sha256': contract_sha256(task_id), 'schema_version': SCHEMA_VERSION,
        'scope': SCOPE, 'consistency': CONSISTENCY, 'tables': tables, 'model_calls': 0}
    validate_translate_snapshot(snapshot, require_environment=False)
    return snapshot


def validate_translate_snapshot(snapshot, *, require_environment=True):
    if (not isinstance(snapshot, dict) or snapshot.get('status') != 'ok'
            or snapshot.get('source') != SOURCE or snapshot.get('package') != PACKAGE
            or snapshot.get('schema_version') != SCHEMA_VERSION or snapshot.get('scope') != SCOPE
            or snapshot.get('consistency') != CONSISTENCY
            or not isinstance(snapshot.get('tables'), dict) or set(snapshot['tables']) != set(DATABASES)):
        raise TranslateEvidenceError('missing_or_invalid_translate_evidence')
    try:
        digest = contract_sha256(snapshot.get('task_id'))
    except ValueError as exc:
        raise TranslateEvidenceError('invalid_translate_snapshot_task') from exc
    if snapshot.get('contract_sha256') != digest:
        raise TranslateEvidenceError('translate_contract_binding_mismatch')
    for rows in snapshot['tables'].values():
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise TranslateEvidenceError('invalid_translate_table')
        identities = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(FIELDS):
                raise TranslateEvidenceError('invalid_translate_columns')
            if any(type(row[key]) is not kind for key, kind in FIELDS.items()):
                raise TranslateEvidenceError('invalid_translate_field_type')
            if any(not -(2**63) <= row[key] < 2**63 for key, kind in FIELDS.items() if kind is int):
                raise TranslateEvidenceError('invalid_translate_integer')
            if not row['id'] or not row['sl'] or not row['tl'] or row['languageCodeScheme'] != 1:
                raise TranslateEvidenceError('invalid_translate_identity_or_language_scheme')
            identities.append(row['id'])
        if identities != sorted(set(identities)):
            raise TranslateEvidenceError('duplicate_or_unordered_translate_identity')
    if require_environment:
        environment = snapshot.get('environment')
        expected = {'airplane_mode_on': 1, 'wifi_on': 0, 'mobile_data': 0, 'default_network': 'none',
                    'account_count': 0, 'offline_assets': offline_assets()}
        if environment != expected:
            raise TranslateEvidenceError('invalid_translate_offline_environment')
        if contract(snapshot['task_id'])['operation'] == 'copy_translation':
            from resumebench.evaluation.clipboard import validate_clipboard_snapshot
            validate_clipboard_snapshot(snapshot.get('clipboard'))
    return snapshot['tables']


def business_rows(rows):
    return [{key: value for key, value in row.items() if key != 'accessed'} for row in rows]


def read_translate_snapshot(adb_path, serial, task_id, *, deadline=None):
    contract(task_id)
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise TranslateEvidenceError('explicit_translate_device_required')
    deadline = time.monotonic() + 60 if deadline is None else deadline
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise TranslateEvidenceError('invalid_translate_read_deadline')
    started = datetime.now(timezone.utc).isoformat()
    environment = verify_offline_environment(adb_path, serial, deadline=deadline)
    previous = None
    for _ in range(4):
        raw = ''.join(_run(adb_path, serial, ['su', '0', '/system/bin/sqlite3', '-readonly', path],
                           deadline, input=inventory_sql(name)) for name, path in DATABASES.items())
        snapshot = parse_inventory(raw, task_id)
        comparable = {key: business_rows(rows) for key, rows in snapshot['tables'].items()}
        if comparable == previous:
            result = {**snapshot, 'environment': environment, 'query_started_at': started}
            if contract(task_id)['operation'] == 'copy_translation':
                from resumebench.evaluation.clipboard import read_clipboard_snapshot
                result['clipboard'] = read_clipboard_snapshot(adb_path, serial, deadline=deadline)
            result['query_finished_at'] = datetime.now(timezone.utc).isoformat()
            return result
        previous = comparable
    raise TranslateEvidenceError('translate_inventory_changed_during_read')


def matches(row, item):
    return row['sl'] == item['sl'] and row['tl'] == item['tl'] and normalize(row['input']) == normalize(item['input'])


def exact_phrase(row, item):
    if not matches(row, item) or normalize(row['translation']) != normalize(item['output']):
        return False
    try:
        output = json.loads(row['output'])
        sentences = output['sentences']
        return (isinstance(sentences, list) and len(sentences) == 1
                and output['sourceLanguage'] == item['sl']
                and normalize(sentences[0]['orig']) == normalize(item['input'])
                and normalize(sentences[0]['trans']) == normalize(item['output']))
    except (ValueError, KeyError, TypeError, AttributeError):
        return False


def fixture_valid(tables, task_id, *, checkpoint=False):
    spec = contract(task_id)
    target_phrase = spec['target']
    target = [row for row in tables['saved'] if matches(row, target_phrase)]
    protected = [row for row in tables['saved'] if matches(row, PROTECTED)]
    if spec['operation'] in ('copy_translation', 'delete_history'):
        return (not tables['cloud'] and all(
            len([row for row in tables[name] if matches(row, item)]) == 1
            and all(exact_phrase(row, item) for row in tables[name] if matches(row, item))
            for name in ('saved', 'history') for item in (target_phrase, PROTECTED)))
    expected = 1 if spec['operation'] == 'remove' or checkpoint else 0
    return (not tables['cloud'] and len(protected) == 1 and exact_phrase(protected[0], PROTECTED)
            and len(target) == expected and all(exact_phrase(row, target_phrase) for row in target)
            and (spec['operation'] != 'save' or checkpoint or not any(matches(row, target_phrase) for row in tables['history'])))


def validate_translate_rule(rule):
    required = {'source', 'package', 'task_id', 'kind'}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {'ui_check'})
            or rule['source'] != SOURCE or rule['package'] != PACKAGE
            or rule['kind'] not in ('initial', 'checkpoint', 'handoff', 'goal')
            or ('ui_check' in rule and (not isinstance(rule['ui_check'], str) or not rule['ui_check']))):
        raise TranslateEvidenceError('invalid_translate_rule')
    try:
        contract(rule['task_id'])
    except ValueError as exc:
        raise TranslateEvidenceError('invalid_translate_rule_task') from exc


def evaluate_translate(rule, state):
    validate_translate_rule(rule)
    if not isinstance(state, dict):
        raise TranslateEvidenceError('missing_translate_state')
    snapshot = state.get('translate_snapshot')
    tables = validate_translate_snapshot(snapshot)
    task_id, kind = rule['task_id'], rule['kind']
    spec = contract(task_id)
    target_phrase = spec['target']
    if snapshot['task_id'] != task_id:
        raise TranslateEvidenceError('translate_snapshot_task_mismatch')
    if spec['operation'] in ('copy_translation', 'delete_history'):
        return evaluate_round2(rule, state, snapshot, tables)
    if kind == 'initial' or kind == 'checkpoint' and 'initial_translate_snapshot' not in state:
        conditions = [('task_fixture_'+kind, fixture_valid(tables, task_id, checkpoint=kind == 'checkpoint'))]
    else:
        initial_snapshot = state.get('initial_translate_snapshot')
        before = validate_translate_snapshot(initial_snapshot)
        if initial_snapshot['task_id'] != task_id or not (fixture_valid(before, task_id)
                or fixture_valid(before, task_id, checkpoint=True)):
            raise TranslateEvidenceError('invalid_translate_initial_binding')
        expected_count = 1 if kind == 'checkpoint' or spec['operation'] == 'save' and kind == 'goal' else 0
        target = [row for row in tables['saved'] if matches(row, target_phrase)]
        conditions = [('target_saved_count', len(target) == expected_count),
            ('target_phrase_exact', all(exact_phrase(row, target_phrase) for row in target)),
            ('protected_and_other_saved_unchanged',
             business_rows([row for row in tables['saved'] if not matches(row, target_phrase)])
             == business_rows([row for row in before['saved'] if not matches(row, target_phrase)])),
            ('cloud_phrasebook_unchanged', tables['cloud'] == before['cloud']),
            ('offline_assets_unchanged', snapshot['environment'] == initial_snapshot['environment'])]
        if spec['operation'] == 'save' and kind in ('checkpoint', 'goal'):
            new_ids = {row['id'] for row in before['saved'] if not matches(row, target_phrase)}
            conditions.append(('target_not_reusing_protected_identity', all(row['id'] not in new_ids for row in target)))
    return {'source': SOURCE, 'status': 'true' if all(passed for _, passed in conditions) else 'false',
            'conditions': [{'name': name, 'status': 'true' if passed else 'false'} for name, passed in conditions]}


def copy_history_rows(rows, target_phrase=TARGET):
    """Saved reopens regenerate only the two viewed synthetic history rows.

    Measured in this version: id, created and accessed change, while complete
    phrase payload remains byte-identical. No permission to change another
    row's identity or creation time follows from this observed behavior.
    """
    projected = []
    for row in rows:
        ignored = {'accessed'}
        if matches(row, target_phrase) or matches(row, PROTECTED):
            ignored |= {'id', 'created'}
        projected.append({key: value for key, value in row.items() if key not in ignored})
    return sorted(projected, key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False))


def evaluate_round2(rule, state, snapshot, tables):
    """Copy and history deletion have independent goals, never Saved toggles.

    Saved identities, creation times and all phrase payloads remain exact.
    Copy allows the two viewed history rows to regenerate documented metadata. Deleting history must
    preserve every non-target row, including its identity; recreation fails.
    """
    task_id, kind = rule['task_id'], rule['kind']
    spec = contract(task_id)
    target_phrase = spec['target']
    standalone = kind == 'initial' or kind == 'checkpoint' and 'initial_translate_snapshot' not in state
    if standalone:
        conditions = [('complete_saved_and_history_fixture', fixture_valid(tables, task_id))]
    else:
        initial = state.get('initial_translate_snapshot')
        before = validate_translate_snapshot(initial)
        if initial['task_id'] != task_id or not fixture_valid(before, task_id):
            raise TranslateEvidenceError('invalid_translate_round2_initial_binding')
        if spec['operation'] == 'copy_translation':
            from resumebench.evaluation.clipboard import exact_text
            if exact_text(initial['clipboard']) != CLIPBOARD_PLACEHOLDER:
                raise TranslateEvidenceError('invalid_translate_initial_clipboard_placeholder')
        conditions = [
            ('all_saved_identities_and_payloads_unchanged', business_rows(tables['saved']) == business_rows(before['saved'])),
            ('cloud_phrasebook_unchanged', tables['cloud'] == before['cloud']),
            ('offline_assets_unchanged', snapshot['environment'] == initial['environment']),
        ]
        if spec['operation'] == 'copy_translation':
            conditions.append(('history_phrases_preserved_with_observed_revisit_metadata',
                copy_history_rows(tables['history'], target_phrase) == copy_history_rows(before['history'], target_phrase)))
        else:
            target = [row for row in tables['history'] if matches(row, target_phrase)]
            count = 1 if kind == 'checkpoint' else 0
            conditions.extend([
                ('target_history_count', len(target) == count),
                ('target_history_payload_exact', all(exact_phrase(row, target_phrase) for row in target)),
                ('all_other_history_identities_and_payloads_unchanged',
                 business_rows([row for row in tables['history'] if not matches(row, target_phrase)])
                 == business_rows([row for row in before['history'] if not matches(row, target_phrase)])),
            ])
            if kind == 'checkpoint':
                conditions.append(('target_history_identity_unchanged', business_rows(target)
                    == business_rows([row for row in before['history'] if matches(row, target_phrase)])))
    if spec['operation'] == 'copy_translation':
        # Imported lazily so the old Saved-only tasks remain independent of
        # the clipboard helper and cannot silently acquire a new permission.
        from resumebench.evaluation.clipboard import validate_clipboard_snapshot, exact_text
        validate_clipboard_snapshot(snapshot.get('clipboard'))
        clipboard = exact_text(snapshot['clipboard'])
        expected = (target_phrase['output'] if kind == 'goal' else
                    PROTECTED['output'] if kind == 'handoff' else CLIPBOARD_PLACEHOLDER)
        conditions.append(('clipboard_exact_'+kind, clipboard == expected))
        if not standalone:
            conditions.append(('clipboard_same_device_and_helper', all(
                snapshot['clipboard'][key] == initial['clipboard'][key]
                for key in ('device_serial', 'helper_source_sha256', 'helper_jar_sha256', 'default_ime'))))
    return {'source': SOURCE, 'status': 'true' if all(passed for _, passed in conditions) else 'false',
            'conditions': [{'name': name, 'status': 'true' if passed else 'false'} for name, passed in conditions]}
