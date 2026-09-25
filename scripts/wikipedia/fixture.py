"""Manifest-owned Wikipedia reading lists, outside evaluated Agent execution.

The caller must stop Wikipedia before writes and restart it afterwards so Room
does not retain stale objects. No app clearing, account access, or UI action is
performed here. All SQLite writes are bounded to manifest-owned list IDs and
guarded against the complete just-read two-table snapshot in one transaction.
Run preparation immediately before each isolated attempt. Endpoint snapshots
cannot establish the provenance of an article created and moved between lists
entirely within that attempt; unrelated writers must remain inactive.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

from resumebench.evaluation.apps.wikipedia_evidence import (
    DATABASE, PACKAGE, SCHEMA, SCHEMA_VERSION, TASKS, LIST_FIELDS,
    task_article, instance_parameters_sha256, user_description_parameters,
    article_key, business_inventory, columns, fixture_valid,
    fixture_articles, operation_source, metadata_parameters,
    read_wikipedia_snapshot, validate_wikipedia_snapshot,
)


class FixtureError(RuntimeError):
    pass


SOURCE_SAVE_INITIAL_CONTRACT = 'wikipedia_2026_presaved_target_in_keep_v2'


def validate_initial_contract(manifest):
    """Old 2026 ownership cannot authorize a different initial fixture shape."""
    if (manifest.get('task_id') == 2026
            and manifest.get('initial_contract') != SOURCE_SAVE_INITIAL_CONTRACT):
        raise FixtureError(
            'wikipedia_2026_initial_contract_changed: restore a clean shared snapshot '
            'and prepare a fresh ownership manifest; preserve the old manifest '
            'as historical evidence, do not adopt or migrate existing lists')


def literal(value):
    if value is None:
        return "NULL"
    if type(value) is int:
        return str(value)
    if type(value) is str:
        return "CAST(X'" + value.encode("utf-8").hex() + "' AS TEXT)"
    raise FixtureError("unsupported_fixture_sql_value")


def insert_sql(table, row):
    if table not in SCHEMA or set(row) != set(columns(table)):
        raise FixtureError("unknown_fixture_table_or_columns")
    return ('INSERT INTO "' + table + '" (' + ','.join('"'+key+'"' for key in row)
            + ') VALUES (' + ','.join(literal(value) for value in row.values()) + ');')


def guard_sql(tables):
    result = ["CREATE TEMP TABLE rb_wikipedia_guard(value INTEGER CHECK(value=1));",
              f"INSERT INTO rb_wikipedia_guard SELECT user_version={SCHEMA_VERSION} FROM pragma_user_version;"]
    for table, rows in tables.items():
        if table not in SCHEMA:
            raise FixtureError("unknown_guard_table")
        result.append(f'INSERT INTO rb_wikipedia_guard SELECT COUNT(*)={len(rows)} FROM "{table}";')
        for row in rows:
            terms = ['"' + name + '" IS ' + literal(row[name]) for name in columns(table)]
            result.append('INSERT INTO rb_wikipedia_guard SELECT COUNT(*)=1 FROM "' + table
                          + '" WHERE ' + ' AND '.join(terms) + ';')
    return result


def transaction_sql(snapshot, operations):
    tables = validate_wikipedia_snapshot(snapshot)
    return '\n'.join(['.bail on', 'BEGIN IMMEDIATE;', *guard_sql(tables), *operations,
                      'DROP TABLE temp.rb_wikipedia_guard;', 'COMMIT;', ''])


def fresh_list(identity, title, now):
    return dict(listTitle=title, description='', mtime=now, atime=now, id=identity,
                sizeBytes=0, dirty=1, remoteId=-1)


def fresh_page(identity, list_id, article, now):
    wiki, lang, namespace, title = article
    return dict(wiki=wiki, namespace=namespace, displayTitle=title.replace('_', ' '), apiTitle=title,
                description=None, thumbUrl=None, listId=list_id, id=identity, mtime=now, atime=now,
                offline=0, status=0, sizeBytes=0, lang=lang, revId=0, remoteId=-1)


def validate_timestamp_ms(timestamp_ms):
    if type(timestamp_ms) is not int or not 0 < timestamp_ms <= 2**63 - 1:
        raise FixtureError('invalid_fixture_timestamp')
    return timestamp_ms


def seed_operations(snapshot, task_id, *, timestamp_ms):
    timestamp_ms = validate_timestamp_ms(timestamp_ms)
    tables = validate_wikipedia_snapshot(snapshot)
    if task_id not in TASKS or snapshot['task_id'] != task_id:
        raise FixtureError('invalid_fixture_task')
    names = set(TASKS[task_id].values())
    if any(row['listTitle'] in names for row in tables['ReadingList']):
        raise FixtureError('named_list_exists_without_ownership_manifest')
    next_list = max((row['id'] for row in tables['ReadingList']), default=0) + 1
    next_page = max((row['id'] for row in tables['ReadingListPage']), default=0) + 1
    now, lists, pages = timestamp_ms, [], []
    for offset, (role, title) in enumerate(TASKS[task_id].items()):
        owned = fresh_list(next_list + offset, title, now)
        if operation_source(task_id) == 2031 and role == 'source':
            owned['description'] = metadata_parameters(task_id)['initial_description']
        lists.append(owned)
        articles = fixture_articles(task_id, role)
        for article in articles:
            pages.append(fresh_page(next_page + len(pages), owned['id'], article, now))
    expected = deepcopy(snapshot)
    expected['tables']['ReadingList'].extend(lists)
    expected['tables']['ReadingListPage'].extend(pages)
    validate_wikipedia_snapshot(expected)
    if not fixture_valid(expected['tables'], task_id):
        raise FixtureError('existing_reading_list_inventory_not_consistent')
    manifest = {'version': 1, 'package': PACKAGE, 'schema_version': SCHEMA_VERSION, 'task_id': task_id,
                'ownership': 'new_reading_lists_and_created_persistent_ids', 'lists': deepcopy(lists),
                'pages': deepcopy(pages), 'original_snapshot': deepcopy(snapshot),
                'baseline_snapshot': deepcopy(expected)}
    digest = instance_parameters_sha256(task_id)
    if digest is not None:
        manifest['instance_parameters_sha256'] = digest
    if task_id == 2026:
        manifest['initial_contract'] = SOURCE_SAVE_INITIAL_CONTRACT
    operations = [insert_sql('ReadingList', row) for row in lists]
    operations += [insert_sql('ReadingListPage', row) for row in pages]
    return manifest, operations, expected


def _manifest_snapshot(manifest):
    if (not isinstance(manifest, dict) or manifest.get('version') != 1 or manifest.get('package') != PACKAGE
            or manifest.get('schema_version') != SCHEMA_VERSION or type(manifest.get('task_id')) is not int
            or manifest['task_id'] not in TASKS
            or manifest.get('ownership') != 'new_reading_lists_and_created_persistent_ids'):
        raise FixtureError('invalid_wikipedia_ownership_manifest')
    validate_initial_contract(manifest)
    try:
        digest = instance_parameters_sha256(manifest['task_id'])
        if digest is not None and manifest.get('instance_parameters_sha256') != digest:
            raise FixtureError('wikipedia_manifest_parameter_mismatch')
        original = manifest['original_snapshot']
        validate_wikipedia_snapshot(original)
        if original['task_id'] != manifest['task_id']:
            raise FixtureError('manifest_original_task_mismatch')
        # Reconstruct the deterministic shape, then verify all recorded IDs and
        # values against the seed plan. Only the creation timestamp varies.
        if not isinstance(manifest['lists'], list) or not isinstance(manifest['pages'], list):
            raise FixtureError('invalid_manifest_rows')
        if not manifest['lists']:
            raise FixtureError('invalid_manifest_row_count')
        regenerated, _, expected = seed_operations(
            original, manifest['task_id'], timestamp_ms=manifest['lists'][0]['mtime'])
        for table, key in (('ReadingList', 'lists'), ('ReadingListPage', 'pages')):
            actual, planned = manifest[key], regenerated[key]
            if len(actual) != len(planned):
                raise FixtureError('invalid_manifest_row_count')
            for row, plan in zip(actual, planned):
                if set(row) != set(plan) or any(row[k] != plan[k] for k in row if k not in ('mtime', 'atime')):
                    raise FixtureError('manifest_does_not_match_owned_seed_plan')
            expected['tables'][table] = deepcopy(original['tables'][table]) + deepcopy(actual)
        validate_wikipedia_snapshot(expected)
        baseline = manifest['baseline_snapshot']
        validate_wikipedia_snapshot(baseline)
        if baseline['task_id'] != manifest['task_id'] or not fixture_valid(baseline['tables'], manifest['task_id']):
            raise FixtureError('invalid_manifest_prepared_baseline')
        for owned in manifest['lists']:
            actual = next((r for r in baseline['tables']['ReadingList'] if r['id'] == owned['id']), {})
            if any(actual.get(k) != owned[k] for k in LIST_FIELDS):
                raise FixtureError('baseline_changed_owned_list_identity')
        return expected
    except (KeyError, TypeError, ValueError) as exc:
        raise FixtureError('invalid_wikipedia_ownership_manifest') from exc


def restore_operations(snapshot, manifest, *, cleanup=False):
    tables = validate_wikipedia_snapshot(snapshot)
    _manifest_snapshot(manifest)
    if snapshot['task_id'] != manifest['task_id']:
        raise FixtureError('manifest_task_mismatch')
    if operation_source(manifest['task_id']) in (2031, 2032, 2033):
        return _restore_round2(snapshot, manifest, cleanup=cleanup)
    target = task_article(manifest['task_id'])
    ids = {row['id'] for row in manifest['lists']}
    description_variant = user_description_parameters(manifest['task_id'])
    for owned in manifest['lists']:
        matches = [row for row in tables['ReadingList'] if row['id'] == owned['id']]
        if len(matches) != 1:
            raise FixtureError('owned_list_identity_or_fields_changed')
        allowed_description = (description_variant is not None
            and owned['listTitle'] == TASKS[manifest['task_id']]['destination'])
        if any(matches[0][key] != owned[key] for key in ('id', 'listTitle')) or (
                matches[0]['description'] not in {owned['description'], description_variant['user_added_description']}
                if allowed_description else matches[0]['description'] != owned['description']):
            raise FixtureError('owned_list_identity_or_fields_changed')
    unrelated = {table: [deepcopy(row) for row in rows if row['id' if table == 'ReadingList' else 'listId'] not in ids]
                 for table, rows in tables.items()}
    original = manifest['original_snapshot']['tables']
    # Independent fixtures may have been added after this manifest. Preserve
    # those too; every originally observed active identity must still match.
    observed_business, original_business = business_inventory(unrelated), business_inventory(original)
    for table, rows in original_business.items():
        current_by_id = {row['id']: row for row in observed_business[table]}
        if any(current_by_id.get(row['id']) != row for row in rows):
            raise FixtureError('unowned_reading_lists_or_memberships_changed')
    baseline_tables = manifest['baseline_snapshot']['tables']
    baseline_unrelated = {table: [row for row in rows if row['id' if table == 'ReadingList' else 'listId'] not in ids]
                          for table, rows in baseline_tables.items()}
    original_ids = {row['id'] for row in original['ReadingListPage']}
    original_ids.update(row['id'] for row in baseline_unrelated['ReadingListPage'])
    owned_initial = {row['id']: row for row in manifest['pages']}
    destination = next(row['id'] for row in manifest['lists'] if row['listTitle'] == TASKS[manifest['task_id']]['destination'])
    unknown_addition = False
    for row in tables['ReadingListPage']:
        if row['listId'] not in ids:
            if row['id'] in owned_initial:
                raise FixtureError('owned_member_moved_outside_owned_lists')
            continue
        if row['id'] in original_ids:
            raise FixtureError('preexisting_membership_entered_owned_list')
        initial = owned_initial.get(row['id'])
        if initial is not None:
            allowed_lists = {initial['listId']}
            if article_key(initial) == target:
                allowed_lists.add(destination)
            if article_key(row) != article_key(initial) or row['listId'] not in allowed_lists:
                raise FixtureError('owned_membership_identity_changed')
        else:
            if article_key(row) != target or row['listId'] != destination:
                raise FixtureError('unrecognized_member_in_owned_list')
            unknown_addition = True
    if unknown_addition and business_inventory(unrelated) != business_inventory(baseline_unrelated):
        raise FixtureError('cannot_adopt_new_target_after_unrelated_inventory_changed')
    # Refuse duplicate active destination additions, even if their titles match.
    destination_targets = [r for r in tables['ReadingListPage'] if r['listId'] == destination
                           and article_key(r) == target and r['status'] != 2]
    if len(destination_targets) > 1:
        raise FixtureError('ambiguous_destination_additions')
    owned_ids = ','.join(str(identity) for identity in sorted(ids))
    operations = [f'DELETE FROM ReadingListPage WHERE listId IN ({owned_ids});']
    expected = deepcopy(snapshot)
    expected['tables']['ReadingListPage'] = deepcopy(unrelated['ReadingListPage'])
    if cleanup:
        operations.append(f'DELETE FROM ReadingList WHERE id IN ({owned_ids});')
        expected['tables']['ReadingList'] = deepcopy(unrelated['ReadingList'])
    else:
        # A declared additional-description variant also restores its one
        # owned description. Do not authorize arbitrary renamed/protected lists.
        if description_variant is not None:
            owned = next(row for row in manifest['lists'] if row['id'] == destination)
            operations.append('UPDATE ReadingList SET description=' + literal(owned['description'])
                              + ' WHERE id=' + str(destination) + ';')
            next(row for row in expected['tables']['ReadingList'] if row['id'] == destination)['description'] = owned['description']
        # Preserve list bookkeeping observed immediately before the write. Only
        # fixture-owned memberships are restored to their original persistent IDs.
        operations.extend(insert_sql('ReadingListPage', row) for row in manifest['pages'])
        expected['tables']['ReadingListPage'].extend(deepcopy(manifest['pages']))
        expected['tables']['ReadingListPage'].sort(key=lambda row: row['id'])
        if not fixture_valid(expected['tables'], manifest['task_id']):
            raise FixtureError('restore_does_not_match_initial_memberships')
    validate_wikipedia_snapshot(expected)
    return operations, expected


def _restore_round2(snapshot, manifest, *, cleanup):
    """Restore only the declared metadata edit/deletion, retaining original IDs."""
    task_id, tables = manifest['task_id'], snapshot['tables']
    source = next(row for row in manifest['lists'] if row['listTitle'] == TASKS[task_id]['source'])
    source_id = source['id']
    ids = {row['id'] for row in manifest['lists']}
    current = business_inventory(tables)
    baseline = business_inventory(manifest['baseline_snapshot']['tables'])
    # Every original unowned identity, and both protected-list memberships, must
    # still be present. Independent later fixtures are preserved, never adopted.
    for table, rows in baseline.items():
        index = {row['id']: row for row in current[table]}
        key = 'id' if table == 'ReadingList' else 'listId'
        for row in rows:
            if row[key] != source_id and index.get(row['id']) != row:
                raise FixtureError('protected_wikipedia_inventory_changed')
    source_rows = [r for r in current['ReadingList'] if r['id'] == source_id]
    source_pages = [r for r in current['ReadingListPage'] if r['listId'] == source_id]
    initial_pages = [r for r in baseline['ReadingListPage'] if r['listId'] == source_id]
    if operation_source(task_id) == 2032 and not source_rows:
        if source_pages:
            raise FixtureError('deleted_source_has_active_memberships')
    else:
        if len(source_rows) != 1 or source_pages != initial_pages:
            raise FixtureError('owned_source_identity_or_memberships_changed')
        row = source_rows[0]
        titles = {source['listTitle'], metadata_parameters(task_id)['goal_title']} if operation_source(task_id) == 2031 else {source['listTitle']}
        descriptions = {source['description'], metadata_parameters(task_id)['goal_description']} if operation_source(task_id) == 2031 else {source['description']}
        if row['listTitle'] not in titles or row['description'] not in descriptions:
            raise FixtureError('unexpected_owned_source_metadata')
    owned_pages = {r['id']: r for r in manifest['pages']}
    for row in tables['ReadingListPage']:
        initial = owned_pages.get(row['id'])
        if initial and (row['listId'] != initial['listId'] or article_key(row) != article_key(initial)):
            raise FixtureError('owned_membership_identity_changed')
        if row['listId'] in ids and initial is None:
            raise FixtureError('unrecognized_member_in_owned_list')
    expected = deepcopy(snapshot)
    if cleanup:
        owned_ids = ','.join(map(str, sorted(ids)))
        operations = [f'DELETE FROM ReadingListPage WHERE listId IN ({owned_ids});',
                      f'DELETE FROM ReadingList WHERE id IN ({owned_ids});']
        expected['tables'] = {table: [r for r in rows if r['id' if table == 'ReadingList' else 'listId'] not in ids]
                              for table, rows in tables.items()}
    else:
        operations = [f'DELETE FROM ReadingListPage WHERE listId={source_id};',
                      f'DELETE FROM ReadingList WHERE id={source_id};', insert_sql('ReadingList', source)]
        pages = [r for r in manifest['pages'] if r['listId'] == source_id]
        operations.extend(insert_sql('ReadingListPage', row) for row in pages)
        for table, field, additions in [('ReadingList', 'id', [source]), ('ReadingListPage', 'listId', pages)]:
            expected['tables'][table] = sorted([r for r in tables[table] if r[field] != source_id] + deepcopy(additions), key=lambda r:r['id'])
        if not fixture_valid(expected['tables'], task_id):
            raise FixtureError('round2_restore_does_not_match_fixture')
    validate_wikipedia_snapshot(expected)
    return operations, expected


def _write_json(path, data, *, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FixtureError('refuse_symlink_manifest_or_report')
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        if exclusive:
            os.link(temporary, path)
        else:
            os.replace(temporary, path)
        directory_fd = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory_fd)
        finally:
            os.close(directory_fd)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def device_timestamp_ms(adb_path, serial, output_dir):
    """Read the target clock; host wall time must never enter stored app rows."""
    command = [str(adb_path), '-s', serial, 'shell', 'date', '+%s']
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise FixtureError('wikipedia_fixture_device_clock_failed') from exc
    raw = result.stdout.strip()
    if result.returncode or result.stderr.strip() or not re.fullmatch(r'[0-9]{1,16}', raw):
        raise FixtureError('wikipedia_fixture_device_clock_invalid')
    timestamp_ms = validate_timestamp_ms(int(raw) * 1000)
    _write_json(Path(output_dir) / 'device-clock.json', {
        'source': 'adb_shell_date', 'serial': serial, 'epoch_seconds': int(raw),
        'timestamp_ms': timestamp_ms, 'precision': 'seconds',
    })
    return timestamp_ms


def prepare_wikipedia_fixture(adb_path, serial, task_id, output_dir, *, manifest_path=None,
                              reset=False, cleanup=False):
    """Create, explicitly reset, or clean up owned lists; caller stops the app.

    A durable planned manifest precedes the first mutation. If execution stops
    before the applied manifest is recorded, retries fail closed; inspect the
    saved before/after evidence before recovery rather than adopting names.
    """
    if type(task_id) is not int or task_id not in TASKS or (reset and cleanup):
        raise FixtureError('invalid_fixture_request')
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise FixtureError('explicit_device_serial_required')
    output_dir = Path(output_dir)
    manifest_path = Path(manifest_path) if manifest_path else output_dir / f'wikipedia-{task_id}-ownership.json'
    if manifest_path.is_symlink():
        raise FixtureError('refuse_symlink_manifest')
    existing = manifest_path.exists()
    if existing and not (reset or cleanup):
        raise FixtureError('existing_manifest_requires_explicit_reset_or_cleanup')
    if not existing and (reset or cleanup):
        raise FixtureError('reset_or_cleanup_requires_ownership_manifest')
    manifest = json.loads(manifest_path.read_text()) if existing else None
    if existing and (manifest.get('serial') != serial or manifest.get('task_id') != task_id or manifest.get('stage') != 'applied'):
        raise FixtureError('manifest_device_task_or_stage_mismatch')
    if existing:
        validate_initial_contract(manifest)
    before = read_wikipedia_snapshot(adb_path, serial, task_id)
    _write_json(output_dir / 'before.json', before)
    if existing:
        operations, expected = restore_operations(before, manifest, cleanup=cleanup)
    else:
        manifest, operations, expected = seed_operations(
            before, task_id, timestamp_ms=device_timestamp_ms(adb_path, serial, output_dir))
        manifest.update(serial=serial, stage='planned')
        _write_json(manifest_path, manifest, exclusive=True)
    command = [str(adb_path), '-s', serial, 'shell', shlex.join(['su', '0', '/system/bin/sqlite3', DATABASE])]
    try:
        result = subprocess.run(command, input=transaction_sql(before, operations), capture_output=True,
                                text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise FixtureError('wikipedia_fixture_transaction_failed') from exc
    if result.returncode or result.stderr.strip():
        raise FixtureError('wikipedia_fixture_transaction_failed')
    after = read_wikipedia_snapshot(adb_path, serial, task_id)
    _write_json(output_dir / 'after.json', after)
    if after['tables'] != expected['tables']:
        raise FixtureError('fixture_after_differs_from_exact_expected_inventory')
    manifest['stage'] = 'cleaned' if cleanup else 'applied'
    if not cleanup:
        manifest['baseline_snapshot'] = deepcopy(after)
    _write_json(manifest_path, manifest)
    report = {'scope': 'external_wikipedia_fixture', 'task_id': task_id, 'package': PACKAGE,
              'model_calls': 0, 'manifest_path': str(manifest_path), 'operation': 'cleanup' if cleanup else 'reset' if reset else 'create',
              'write_count': len(operations), 'unrelated_business_data_preserved': True,
              'baseline_valid': False if cleanup else fixture_valid(after['tables'], task_id),
              'owned_list_ids': [row['id'] for row in manifest['lists']]}
    _write_json(output_dir / 'fixture-result.json', report)
    return {**report, 'before': before, 'after': after, 'operations': operations}
