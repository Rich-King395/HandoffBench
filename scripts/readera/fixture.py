"""Bounded ownership-checked state preparation for the two imported materials.

ReadEra itself imported and identified these files in the dedicated baseline.
This preparer never creates document rows, replaces the database, deletes files,
or modifies another document. The caller stops ReadEra before this transaction.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import time

from resumebench.schemas.readera import PACKAGE, DATABASE, SCHEMA_VERSION, MATERIALS, MEMBERSHIP_FIELDS, contract
from resumebench.evaluation.apps.readera import read_readera_snapshot, validate_readera_snapshot, bindings, fixture_valid


class FixtureError(RuntimeError):
    pass


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def literal(value):
    if value is None:
        return 'NULL'
    if type(value) is int:
        return str(value)
    if type(value) is str:
        return "CAST(X'" + value.encode('utf-8').hex() + "' AS TEXT)"
    raise FixtureError('invalid_readera_sql_literal')


def validate_assets():
    root = Path(__file__).resolve().parent / 'resources'
    for item in MATERIALS.values():
        raw = (root / item['filename']).read_bytes()
        if len(raw) != item['bytes'] or hashlib.sha256(raw).hexdigest() != item['sha256']:
            raise FixtureError('readera_maintained_material_mismatch')


def ownership(snapshot, task_id):
    validate_readera_snapshot(snapshot)
    if snapshot['task_id'] != task_id:
        raise FixtureError('readera_fixture_task_mismatch')
    bound = bindings(snapshot, task_id)
    if bound is None:
        raise FixtureError('readera_missing_modified_or_duplicated_owned_material')
    return {role: {'doc_id': row['doc_id'], 'doc_uri': row['doc_uri']}
            for role, row in bound.items()}


def prepare_operations(before, task_id, *, manifest=None, timestamp_ms=1790150400000):
    spec = contract(task_id)
    owned = ownership(before, task_id)
    if type(timestamp_ms) is not int or timestamp_ms <= 0:
        raise FixtureError('invalid_readera_fixture_timestamp')
    if manifest is not None and (not isinstance(manifest, dict)
            or manifest.get('version') != 1 or manifest.get('task_id') != task_id
            or manifest.get('package') != PACKAGE or manifest.get('owned') != owned
            or manifest.get('file_hashes') != before['file_hashes']
            or ('parameters_sha256' in spec and manifest.get('parameters_sha256') != spec['parameters_sha256'])):
        raise FixtureError('readera_fixture_ownership_mismatch')
    expected, operations = deepcopy(before), []
    for role, identity in owned.items():
        row = next(row for row in expected['tables']['docs'] if row['doc_id'] == identity['doc_id'])
        for field in MEMBERSHIP_FIELDS:
            favorite = field == 'doc_favorites_time' and (
                role == 'protected' or spec.get('source_task_id', task_id) == 2106)
            row[field] = timestamp_ms if favorite else 0
        values = {field: row[field] for field in MEMBERSHIP_FIELDS}
        values.update(doc_activity_time=timestamp_ms if role == 'protected' else 0,
                      doc_last_read_time=timestamp_ms if role == 'protected' else 0)
        operations.append('UPDATE docs SET ' + ','.join('"' + key + '"=' + literal(value) for key, value in values.items())
                          + ' WHERE doc_id=' + str(identity['doc_id']) + ' AND doc_uri IS ' + literal(identity['doc_uri']) + ';')
    if not fixture_valid(expected, task_id):
        raise FixtureError('invalid_readera_prepared_fixture')
    manifest = {'version': 1, 'task_id': task_id, 'package': PACKAGE, 'owned': owned,
                'file_hashes': dict(before['file_hashes']), 'initial_contract': 'readera_two_materials_v1',
                'original_snapshot': deepcopy(before) if manifest is None else manifest['original_snapshot'],
                'baseline_snapshot': expected,
                **({'parameters_sha256': spec['parameters_sha256']} if 'parameters_sha256' in spec else {})}
    return manifest, operations, expected


def transaction_sql(before, operations):
    tables = validate_readera_snapshot(before)
    lines = ['.bail on', 'BEGIN IMMEDIATE;', 'CREATE TEMP TABLE rb_readera_guard(value INTEGER CHECK(value=1));',
             f'INSERT INTO rb_readera_guard SELECT user_version={SCHEMA_VERSION} FROM pragma_user_version;']
    for table, rows in tables.items():
        lines.append(f'INSERT INTO rb_readera_guard SELECT COUNT(*)={len(rows)} FROM "{table}";')
        for row in rows:
            terms = ['"' + key + '" IS ' + literal(value) for key, value in row.items()]
            lines.append(f'INSERT INTO rb_readera_guard SELECT COUNT(*)=1 FROM "{table}" WHERE ' + ' AND '.join(terms) + ';')
    return '\n'.join(lines + list(operations) + ['DROP TABLE rb_readera_guard;', 'COMMIT;', ''])


def prepare_fixture(adb_path, serial, task_id, output, *, manifest_path, seed_owned_documents=False, deadline=None):
    validate_assets()
    output, manifest_path = Path(output), Path(manifest_path)
    output.mkdir(parents=True, exist_ok=False)
    deadline = time.monotonic() + 60 if deadline is None else deadline
    before = read_readera_snapshot(adb_path, serial, task_id, deadline=deadline)
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text())
    elif seed_owned_documents:
        manifest = None
    else:
        raise FixtureError('first_readera_preparation_requires_seed_owned_documents')
    manifest, operations, expected = prepare_operations(before, task_id, manifest=manifest)
    write_json(output / 'before.json', before)
    sql = transaction_sql(before, operations)
    (output / 'transaction.sql').write_text(sql)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise FixtureError('expired_readera_fixture_deadline')
    result = subprocess.run([str(adb_path), '-s', serial, 'shell',
        shlex.join(['su', '0', '/system/bin/sqlite3', DATABASE])],
        input=sql, capture_output=True, text=True, timeout=min(30, remaining), check=False)
    if result.returncode or result.stderr.strip():
        raise FixtureError('readera_fixture_transaction_failed')
    after = read_readera_snapshot(adb_path, serial, task_id, deadline=deadline)
    write_json(output / 'after.json', after)
    if after['tables'] != expected['tables'] or after['file_hashes'] != expected['file_hashes']:
        raise FixtureError('readera_fixture_verification_failed')
    write_json(manifest_path, manifest)
    return {'passed': True, 'fixture_manifest': str(manifest_path), 'model_calls': 0,
            'scope': 'owned_fixture_preparation_not_agent_execution'}
