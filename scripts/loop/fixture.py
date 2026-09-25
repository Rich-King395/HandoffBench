"""Manifest-bound Loop preparation; writes are confined to controlled targets.

The accepted baseline contains the two measured seeds. Fresh manifests bind
those exact identities and all protected state. Creation trials start with the
requested habit absent; a completed creation requires snapshot restore, not a
name-based deletion. Archive/delete instances may add a fresh owned target and
its fixed history; all preexisting records remain unchanged. No app-wide cleanup
or rewriting of existing check-ins is performed.
"""
from copy import deepcopy
import json
from pathlib import Path
import shlex
import subprocess
import time

from resumebench.schemas.loop import PACKAGE, DATABASE, SCHEMA_VERSION, contract, contract_sha256
from resumebench.evaluation.apps.loop import (
    read_loop_snapshot, validate_loop_snapshot, fixture_valid, habits_named, business_inventory,
)


class FixtureError(ValueError):
    pass


def write_json(path, value, *, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FixtureError('refuse_symlink_loop_manifest')
    with path.open('x' if exclusive else 'w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def literal(value):
    if value is None:
        return 'NULL'
    if type(value) is int:
        return str(value)
    if type(value) is float:
        import math
        if math.isfinite(value):
            return repr(value)
    if type(value) is str:
        return "CAST(X'" + value.encode('utf-8').hex() + "' AS TEXT)"
    raise FixtureError('invalid_loop_sql_literal')


def bound_owned(tables, task_id):
    spec = contract(task_id)
    if spec.get('source_task_id', task_id) == 2102:
        return {}
    rows = habits_named(tables, spec['target']['name'])
    if len(rows) != 1:
        raise FixtureError('loop_missing_or_ambiguous_owned_habit')
    return {'target': {'id': rows[0]['id'], 'uuid': rows[0]['uuid']}}


def seed_parameter_target(before, spec):
    """Add a new owned fixture without claiming or changing an existing object."""
    source = spec['source_task_id']
    tables = before['tables']
    if not fixture_valid(tables, source):
        raise FixtureError('loop_missing_measured_baseline_restore_required')
    identity, history = spec['target_identity'], spec['target_history']
    if (habits_named(tables, spec['target']['name'])
            or any(row['id'] == identity['id'] or row['uuid'] == identity['uuid'] for row in tables['Habits'])
            or {row['id'] for row in history} & {row['id'] for row in tables['Repetitions']}):
        raise FixtureError('loop_refuse_preexisting_parameter_target')
    template = habits_named(tables, contract(source)['target']['name'])[0]
    target = dict(template, **identity, **spec['target'])
    target['position'] = max(row['position'] for row in tables['Habits']) + 1
    expected = deepcopy(before)
    expected['tables']['Habits'].append(target)
    expected['tables']['Repetitions'].extend(deepcopy(history))
    for rows in expected['tables'].values():
        rows.sort(key=lambda row: row['id'])
    validate_loop_snapshot(expected)
    operations = []
    for table, rows in (('Habits', [target]), ('Repetitions', history)):
        for row in rows:
            columns = ','.join('"' + field + '"' for field in row)
            values = ','.join(literal(value) for value in row.values())
            operations.append(f'INSERT INTO "{table}" ({columns}) VALUES ({values});')
    return expected, operations


def prepare_operations(before, task_id, serial, *, manifest=None, seed_owned_habits=False):
    spec = contract(task_id)
    tables = validate_loop_snapshot(before)
    if before['task_id'] != task_id or not isinstance(serial, str) or not serial:
        raise FixtureError('loop_fixture_task_or_device_mismatch')
    source = spec.get('source_task_id', task_id)
    controlled_target = source in (2110, 2111) and task_id != source
    initial_contract = ('loop_owned_archive_delete_instance_v1' if controlled_target else
        'loop_habits_round2_v1' if source in (2110, 2111) else 'loop_habits_v1')
    operations = []
    if manifest is None:
        if not seed_owned_habits:
            raise FixtureError('first_loop_preparation_requires_explicit_seed')
        original = deepcopy(before)
        if controlled_target:
            baseline, operations = seed_parameter_target(before, spec)
        else:
            if not fixture_valid(tables, task_id):
                raise FixtureError('loop_missing_measured_baseline_restore_required')
            baseline = deepcopy(before)
        owned = bound_owned(baseline['tables'], task_id)
    else:
        if (not isinstance(manifest, dict) or manifest.get('version') != 1
                or manifest.get('package') != PACKAGE or manifest.get('task_id') != task_id
                or manifest.get('serial') != serial or manifest.get('contract_sha256') != contract_sha256(task_id)
                or manifest.get('initial_contract') != initial_contract
                or ('parameters_sha256' in spec and manifest.get('parameters_sha256') != spec['parameters_sha256'])):
            raise FixtureError('invalid_loop_ownership_manifest')
        original, baseline = manifest.get('original_snapshot'), manifest.get('baseline_snapshot')
        for snapshot, fixture_task_id in ((original, source if controlled_target else task_id), (baseline, task_id)):
            stored = validate_loop_snapshot(snapshot)
            if snapshot['task_id'] != task_id or not fixture_valid(stored, fixture_task_id):
                raise FixtureError('invalid_loop_manifest_initial_fixture')
        original_expected = seed_parameter_target(original, spec)[0] if controlled_target else original
        if original_expected['tables'] != baseline['tables']:
            raise FixtureError('loop_manifest_initial_fixture_changed')
        owned = bound_owned(baseline['tables'], task_id)
        if manifest.get('owned') != owned:
            raise FixtureError('loop_owned_identity_mismatch')
    expected = deepcopy(baseline if controlled_target and manifest is None else before)
    if source == 2102:
        if tables != baseline['tables']:
            raise FixtureError('loop_creation_or_protected_data_changed_restore_snapshot')
    elif source in (2110, 2111):
        if expected['tables'] != baseline['tables']:
            raise FixtureError('loop_archive_or_delete_changed_restore_snapshot')
    else:
        target = owned['target']
        rows = [row for row in tables['Habits'] if row['id'] == target['id']]
        if (len(rows) != 1 or rows[0]['uuid'] != target['uuid']
                or rows[0]['name'] not in (spec['target']['name'], spec['target']['new_name'])):
            raise FixtureError('loop_modified_or_replaced_owned_habit')
        if business_inventory(tables, target_id=target['id'], omit_target_name=True) != business_inventory(
                baseline['tables'], target_id=target['id'], omit_target_name=True):
            raise FixtureError('loop_unowned_fields_or_history_changed_restore_snapshot')
        row = next(row for row in expected['tables']['Habits'] if row['id'] == target['id'])
        if row['name'] != spec['target']['name']:
            operations.append('UPDATE Habits SET name=' + literal(spec['target']['name'])
                + ' WHERE id=' + str(target['id']) + ' AND uuid IS ' + literal(target['uuid']) + ';')
            row['name'] = spec['target']['name']
    if expected['tables'] != baseline['tables'] or not fixture_valid(expected['tables'], task_id):
        raise FixtureError('invalid_loop_prepared_fixture')
    result = {'version': 1, 'package': PACKAGE, 'task_id': task_id, 'serial': serial,
              'contract_sha256': contract_sha256(task_id), 'initial_contract': initial_contract,
              'owned': owned, 'original_snapshot': deepcopy(original), 'baseline_snapshot': deepcopy(baseline),
              **({'parameters_sha256': spec['parameters_sha256']} if 'parameters_sha256' in spec else {})}
    return result, operations, expected


def transaction_sql(before, operations):
    tables = validate_loop_snapshot(before)
    lines = ['.bail on', 'BEGIN IMMEDIATE;', 'CREATE TEMP TABLE rb_loop_guard(value INTEGER CHECK(value=1));',
             f'INSERT INTO rb_loop_guard SELECT user_version={SCHEMA_VERSION} FROM pragma_user_version;']
    for table, rows in tables.items():
        lines.append(f'INSERT INTO rb_loop_guard SELECT COUNT(*)={len(rows)} FROM "{table}";')
        for row in rows:
            terms = ['"' + key + '" IS ' + literal(value) for key, value in row.items()]
            lines.append(f'INSERT INTO rb_loop_guard SELECT COUNT(*)=1 FROM "{table}" WHERE ' + ' AND '.join(terms) + ';')
    return '\n'.join(lines + list(operations) + ['DROP TABLE rb_loop_guard;', 'COMMIT;', ''])


def prepare_fixture(adb_path, serial, task_id, output, *, manifest_path, seed_owned_habits=False, deadline=None):
    output, manifest_path = Path(output), Path(manifest_path)
    output.mkdir(parents=True, exist_ok=False)
    if manifest_path.is_symlink():
        raise FixtureError('refuse_symlink_loop_manifest')
    deadline = time.monotonic() + 60 if deadline is None else deadline
    before = read_loop_snapshot(adb_path, serial, task_id, deadline=deadline, include_foreground=False)
    present = manifest_path.exists()
    manifest = json.loads(manifest_path.read_text()) if present else None
    manifest, operations, expected = prepare_operations(before, task_id, serial,
        manifest=manifest, seed_owned_habits=seed_owned_habits)
    write_json(output / 'before.json', before)
    if operations:
        sql = transaction_sql(before, operations)
        (output / 'transaction.sql').write_text(sql)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise FixtureError('expired_loop_fixture_deadline')
        result = subprocess.run([str(adb_path), '-s', serial, 'shell',
            shlex.join(['su', '0', '/system/bin/sqlite3', DATABASE])],
            input=sql, capture_output=True, text=True, timeout=min(30, remaining), check=False)
        if result.returncode or result.stderr.strip():
            raise FixtureError('loop_fixture_transaction_failed')
    after = read_loop_snapshot(adb_path, serial, task_id, deadline=deadline, include_foreground=False)
    write_json(output / 'after.json', after)
    if after['tables'] != expected['tables']:
        raise FixtureError('loop_fixture_verification_failed')
    write_json(manifest_path, manifest, exclusive=not present)
    return {'passed': True, 'fixture_manifest': str(manifest_path), 'model_calls': 0,
            'scope': 'owned_fixture_preparation_not_agent_execution', 'write_operations': len(operations)}
