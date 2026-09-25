"""Private read-only ReadEra evidence with persistent membership and file identity.

One SQLite read transaction collects the complete bounded business inventory.
Both fixed files are independently SHA-256 hashed before and after the read.
Collection never stops the app or changes the foreground screen. Normal reading
position/activity updates are intentionally absent from the business projection.
"""
from __future__ import annotations
from datetime import datetime, timezone
import math
import re
import shlex
import subprocess
import time

from resumebench.schemas.readera import (
    PACKAGE, SOURCE, DATABASE, SCHEMA_VERSION, SCHEMA, ORDER_BY, MATERIALS,
    MEMBERSHIP_FIELDS, contract,
)

SCOPE = 'readera_documents_files_favorites_reading_lists_collections'
CONSISTENCY = 'single_sqlite_read_transaction_with_stable_file_hashes'
MAX_ROWS, MAX_OUTPUT = 2000, 2_000_000


class ReadEraEvidenceError(ValueError):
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
                          "WHEN 'text' THEN 'T'||hex(CAST(" + column + " AS BLOB)) "
                          "ELSE 'UNSUPPORTED' END")
        order = ','.join('"' + key + '"' for key in ORDER_BY[table])
        lines += [f"SELECT 'TABLE|{table}|'||COUNT(*) FROM \"{table}\";",
                  'SELECT ' + "||'|'||".join(values) + f' FROM "{table}" ORDER BY {order} LIMIT {MAX_ROWS + 1};']
    return '\n'.join(lines + ["SELECT 'END|READERA';", 'COMMIT;', ''])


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
            raise ReadEraEvidenceError('invalid_readera_utf8') from exc
    raise ReadEraEvidenceError('invalid_readera_typed_value')


def parse_inventory(output, task_id):
    spec = contract(task_id)
    if not isinstance(output, str) or len(output.encode('utf-8')) > MAX_OUTPUT:
        raise ReadEraEvidenceError('readera_inventory_exceeds_limit')
    lines = output.splitlines()
    if not lines or lines.pop(0) != f'VERSION|{SCHEMA_VERSION}':
        raise ReadEraEvidenceError('unsupported_readera_database_version')
    tables = {}
    for table, fields in SCHEMA.items():
        header = lines.pop(0).split('|') if lines else []
        if len(header) != 3 or header[:2] != ['TABLE', table] or not header[2].isdigit():
            raise ReadEraEvidenceError('invalid_readera_inventory_header')
        count = int(header[2])
        if count > MAX_ROWS or len(lines) < count:
            raise ReadEraEvidenceError('readera_inventory_truncated_or_too_large')
        rows = []
        for _ in range(count):
            values = lines.pop(0).split('|')
            if len(values) != len(fields):
                raise ReadEraEvidenceError('invalid_readera_projection')
            rows.append(dict(zip(fields, map(_decode, values))))
        tables[table] = rows
    if lines != ['END|READERA']:
        raise ReadEraEvidenceError('invalid_readera_inventory_trailer')
    return {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
            'schema_version': SCHEMA_VERSION, 'scope': SCOPE, 'consistency': CONSISTENCY,
            'tables': tables, 'model_calls': 0,
            **({'parameters_sha256': spec['parameters_sha256']} if 'parameters_sha256' in spec else {})}


def read_readera_snapshot(adb_path, serial, task_id, *, deadline=None):
    contract(task_id)
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise ReadEraEvidenceError('explicit_readera_device_required')
    deadline = time.monotonic() + 35 if deadline is None else deadline
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise ReadEraEvidenceError('invalid_readera_read_deadline')
    started = datetime.now(timezone.utc).isoformat()
    def run(argv, stdin=None):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ReadEraEvidenceError('expired_readera_read_deadline')
        try:
            result = subprocess.run([str(adb_path), '-s', serial, 'shell', shlex.join(argv)],
                                    input=stdin, capture_output=True, text=True,
                                    timeout=min(20, remaining), check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            raise ReadEraEvidenceError('readera_read_command_failed') from exc
        if result.returncode or result.stderr.strip() or time.monotonic() >= deadline:
            raise ReadEraEvidenceError('readera_read_failed_or_expired')
        return result.stdout
    paths = sorted(item['path'] for item in MATERIALS.values())
    def hashes():
        output = run(['su', '0', 'sha256sum', *paths])
        rows = output.splitlines()
        if len(rows) != len(paths):
            raise ReadEraEvidenceError('incomplete_readera_file_hashes')
        result = {}
        for row, path in zip(rows, paths):
            if not re.fullmatch(r'[0-9a-f]{64}  ' + re.escape(path), row):
                raise ReadEraEvidenceError('invalid_readera_file_hash_output')
            result[path] = row[:64]
        return result
    before = hashes()
    snapshot = parse_inventory(run(['su', '0', '/system/bin/sqlite3', '-readonly', DATABASE], inventory_sql()), task_id)
    after = hashes()
    if before != after:
        raise ReadEraEvidenceError('readera_files_changed_during_read')
    snapshot.update(file_hashes=after, query_started_at=started,
                    query_finished_at=datetime.now(timezone.utc).isoformat())
    validate_readera_snapshot(snapshot)
    return snapshot


def validate_readera_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get('status') != 'ok'
            or snapshot.get('source') != SOURCE or snapshot.get('package') != PACKAGE
            or snapshot.get('schema_version') != SCHEMA_VERSION or snapshot.get('scope') != SCOPE
            or snapshot.get('consistency') != CONSISTENCY
            or not isinstance(snapshot.get('tables'), dict) or set(snapshot['tables']) != set(SCHEMA)):
        raise ReadEraEvidenceError('missing_or_invalid_readera_evidence')
    spec = contract(snapshot.get('task_id'))
    if 'parameters_sha256' in spec and snapshot.get('parameters_sha256') != spec['parameters_sha256']:
        raise ReadEraEvidenceError('readera_instance_parameter_mismatch')
    hashes = snapshot.get('file_hashes')
    if (not isinstance(hashes, dict) or set(hashes) != {item['path'] for item in MATERIALS.values()}
            or any(not isinstance(v, str) or not re.fullmatch(r'[0-9a-f]{64}', v) for v in hashes.values())):
        raise ReadEraEvidenceError('missing_or_invalid_readera_file_hashes')
    tables = snapshot['tables']
    for table, fields in SCHEMA.items():
        rows = tables[table]
        if not isinstance(rows, list) or len(rows) > MAX_ROWS:
            raise ReadEraEvidenceError('invalid_readera_table')
        identities = []
        for row in rows:
            if not isinstance(row, dict) or set(row) != set(fields):
                raise ReadEraEvidenceError('invalid_readera_columns')
            for field, typ in fields.items():
                value = row[field]
                if value is not None and (type(value) is not typ or (typ is int and not -(2**63) <= value < 2**63)):
                    raise ReadEraEvidenceError('invalid_readera_field_type')
            key = tuple(row[field] for field in ORDER_BY[table])
            if any(value is None or (type(value) is int and value < 1) for value in key):
                raise ReadEraEvidenceError('invalid_readera_row_identity')
            identities.append(key)
        if identities != sorted(set(identities)):
            raise ReadEraEvidenceError('unordered_or_duplicate_readera_identity')
    docs = {row['doc_id'] for row in tables['docs']}
    colls = {row['coll_id'] for row in tables['colls']}
    if any(row['doc_id'] not in docs for table in ('files', 'aliases', 'docs_to_colls') for row in tables[table]):
        raise ReadEraEvidenceError('orphan_readera_document_reference')
    if any(row['coll_id'] not in colls for row in tables['docs_to_colls']):
        raise ReadEraEvidenceError('orphan_readera_collection_reference')
    for row in tables['docs']:
        if any(type(row[field]) is not int or row[field] < 0 for field in MEMBERSHIP_FIELDS):
            raise ReadEraEvidenceError('invalid_readera_membership_timestamp')
    return tables


def bindings(snapshot, task_id):
    spec, tables = contract(task_id), snapshot['tables']
    result = {}
    for role in ('target', 'protected'):
        item = spec[role]
        matches = [row for row in tables['docs'] if row['doc_uri'] == item['uri'] or row['doc_sha1'] == item['sha1']]
        if len(matches) != 1:
            return None
        row = matches[0]
        if (row['doc_uri'] != item['uri'] or row['doc_sha1'] != item['sha1']
                or row['doc_active'] != 1 or row['doc_delete_time'] != 0
                or row['doc_format'] != item['format'] or row['doc_file_name_title'] != item['title']
                or row['doc_file_size'] != item['bytes'] or row['user_title'] not in (None, '', item['title'])
                or (row['doc_title'] not in (None, '', item['title']))):
            return None
        files = [file for file in tables['files'] if file['doc_id'] == row['doc_id'] or file['file_path'] == item['path']]
        if (len(files) != 1 or files[0]['doc_id'] != row['doc_id'] or files[0]['file_path'] != item['path']
                or files[0]['file_alive'] != 1 or files[0]['file_file_size'] != item['bytes']
                or files[0]['archive_id'] is not None or snapshot['file_hashes'][item['path']] != item['sha256']):
            return None
        result[role] = row
    return result


def fixture_valid(snapshot, task_id, *, checkpoint=False):
    bound = bindings(snapshot, task_id)
    target_favorite = contract(task_id).get('source_task_id', task_id) == 2106 and not checkpoint
    return (bound is not None and (bound['target']['doc_favorites_time'] > 0) == target_favorite
            and bound['protected']['doc_favorites_time'] > 0
            and all(bound[role][field] == 0 for role in ('target', 'protected')
                    for field in ('doc_to_read_time', 'doc_have_read_time')))


def business_inventory(tables, *, target_id=None, operation_field=None):
    result = {table: [dict(row) for row in rows] for table, rows in tables.items()}
    for row in result['docs']:
        for field in MEMBERSHIP_FIELDS:
            row[field] = row[field] > 0
        if row['doc_id'] == target_id and operation_field:
            row.pop(operation_field)
    return result


def validate_readera_rule(rule):
    required = {'source', 'package', 'task_id', 'kind'}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {'ui_check'})
            or rule['source'] != SOURCE or rule['package'] != PACKAGE
            or rule['kind'] not in ('initial', 'checkpoint', 'handoff', 'goal')
            or ('ui_check' in rule and (not isinstance(rule['ui_check'], str) or not rule['ui_check']))):
        raise ReadEraEvidenceError('invalid_readera_rule')
    contract(rule['task_id'])


def evaluate_readera(rule, state):
    validate_readera_rule(rule)
    if not isinstance(state, dict):
        raise ReadEraEvidenceError('missing_readera_state')
    task_id, kind = rule['task_id'], rule['kind']
    spec = contract(task_id)
    source = spec.get('source_task_id', task_id)
    snapshot = state.get('readera_snapshot')
    tables = validate_readera_snapshot(snapshot)
    if snapshot['task_id'] != task_id:
        raise ReadEraEvidenceError('readera_snapshot_task_mismatch')
    conditions = []
    def condition(name, passed):
        conditions.append({'name': name, 'status': 'true' if passed else 'false'})
    if kind == 'initial' or (kind == 'checkpoint' and 'initial_readera_snapshot' not in state):
        condition('unique_intact_documents_and_uncompleted_membership',
                  fixture_valid(snapshot, task_id, checkpoint=kind == 'checkpoint'))
    else:
        initial = state.get('initial_readera_snapshot')
        before = validate_readera_snapshot(initial)
        if initial['task_id'] != task_id or not (fixture_valid(initial, task_id)
                or source == 2106 and fixture_valid(initial, task_id, checkpoint=True)):
            raise ReadEraEvidenceError('invalid_readera_initial_binding')
        old = bindings(initial, task_id)
        bound = bindings(snapshot, task_id)
        target_id = old['target']['doc_id']
        field = spec['operation_field']
        complete = kind == 'goal' or (kind == 'handoff' and source == 2099)
        if source == 2106:
            # The entry is already unfavorited; the user undoes this progress.
            # A standalone replay may bind only the exact declared checkpoint.
            complete = kind in ('checkpoint', 'goal')
        expected_member = not complete if source == 2106 else complete
        condition('same_unique_documents_files_and_content', bound is not None
                  and all(bound[role]['doc_id'] == old[role]['doc_id'] for role in ('target', 'protected')))
        condition('target_membership_completed' if complete else 'target_membership_still_uncompleted',
                  bound is not None and (bound['target'][field] > 0) == expected_member)
        condition('all_other_document_identities_memberships_and_collections_preserved',
                  business_inventory(tables, target_id=target_id, operation_field=field) ==
                  business_inventory(before, target_id=target_id, operation_field=field))
        condition('both_original_files_unchanged', snapshot['file_hashes'] == initial['file_hashes'])
    return {'source': SOURCE, 'status': 'true' if all(c['status'] == 'true' for c in conditions) else 'false',
            'conditions': conditions}
