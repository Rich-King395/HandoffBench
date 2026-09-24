"""Create/reset only manifest-owned offline podcast rows outside task execution.

The app must be stopped by the caller. A guarded SQLite transaction never
clears application data, replaces the DB, adopts a matching preexisting name,
or removes another podcast. Repeated trials normally restore the shared clean
snapshot and create a fresh ownership manifest.
"""
from __future__ import annotations

from copy import deepcopy
import json
import os
from pathlib import Path
import re
import shlex
import subprocess

from resumebench.schemas.antennapod import (
    PACKAGE, DATABASE, SCHEMA_VERSION, SCHEMA, SEED_TASKS, EXTENSION_TASKS, contract, contract_sha256, operation_task_id,
)
from resumebench.evaluation.apps.antennapod import (
    read_antennapod_snapshot, validate_antennapod_snapshot, fixture_valid, members, bindings,
)


class FixtureError(RuntimeError):
    pass


def literal(value):
    if value is None:
        return 'NULL'
    if type(value) is int:
        return str(value)
    if type(value) is str:
        return "CAST(X'" + value.encode('utf-8').hex() + "' AS TEXT)"
    raise FixtureError('invalid_antennapod_sql_literal')


def insert(table, row):
    if table not in SCHEMA or any(not re.fullmatch(r'[A-Za-z_]+', key) for key in row):
        raise FixtureError('invalid_antennapod_insert')
    return f'INSERT INTO "{table}" (' + ','.join('"'+key+'"' for key in row) + ') VALUES (' + ','.join(map(literal, row.values())) + ');'


def transaction_sql(before, operations):
    tables = validate_antennapod_snapshot(before)
    lines = ['.bail on', 'BEGIN IMMEDIATE;', 'CREATE TEMP TABLE rb_antennapod_guard(value INTEGER CHECK(value=1));',
             f'INSERT INTO rb_antennapod_guard SELECT user_version={SCHEMA_VERSION} FROM pragma_user_version;']
    for table, rows in tables.items():
        lines.append(f'INSERT INTO rb_antennapod_guard SELECT COUNT(*)={len(rows)} FROM "{table}";')
        for row in rows:
            terms = ['"'+key+'" IS '+literal(value) for key, value in row.items()]
            lines.append(f'INSERT INTO rb_antennapod_guard SELECT COUNT(*)=1 FROM "{table}" WHERE ' + ' AND '.join(terms) + ';')
    return '\n'.join(lines + list(operations) + ['DROP TABLE rb_antennapod_guard;', 'COMMIT;', ''])


def seed_operations(before, task_id, timestamp_ms):
    tables, spec = validate_antennapod_snapshot(before), contract(task_id)
    if before['task_id'] != task_id or type(timestamp_ms) is not int or timestamp_ms <= 86400000:
        raise FixtureError('invalid_antennapod_fixture_request')
    if any(row['download_url'] == spec['feed_url'] or row['title'] == spec['feed_title'] for row in tables['Feeds']):
        raise FixtureError('antennapod_named_feed_exists_without_ownership')
    if tables['Queue']:
        raise FixtureError('antennapod_requires_empty_queue_clean_baseline')
    next_id = lambda table: max((row['id'] for row in tables[table]), default=0)+1
    feed_id, item_id, media_id = next_id('Feeds'), next_id('FeedItems'), next_id('FeedMedia')
    feed = {'id': feed_id, 'title': spec['feed_title'], 'custom_title': None,
            'download_url': spec['feed_url'], 'type': 'rss', 'auto_download': 0,
            'keep_updated': 0, 'state': 0}
    # Non-projected UI defaults are explicit; this is a subscribed offline feed
    # with no background updates or automatic downloads.
    full_feed = {**feed, 'downloaded': timestamp_ms, 'description': 'Fixed offline ResumeBench podcast.',
                 'language': 'en', 'hide': '', 'tags': '#root', 'new_episodes_action': 0,
                 'image_url': 'antennapod_generative_cover:'+spec['feed_url']}
    items, media, operations = [], [], [insert('Feeds', full_feed)]
    for offset, role in enumerate(('target', 'protected')):
        item = {'id': item_id+offset, 'title': spec[role+'_title'], 'feed': feed_id,
                'item_identifier': spec[role+'_guid'], 'read': 0}
        full_item = {**item, 'pubDate': timestamp_ms-offset*86400000,
                     'description': (('Pack your passport and train tickets.' if role == 'target' else 'Read a short story this weekend.')
                                     if task_id in SEED_TASKS else 'Short offline episode: '+spec[role+'_title']+'.'),
                     'has_simple_chapters': 0, 'auto_download': 0}
        audio = {'id': media_id+offset, 'feeditem': item['id'],
                 'download_url': 'http://127.0.0.1:8765/'+('travel.wav' if role == 'target' else 'weekend.wav'),
                 'file_url': None, 'downloaded': 0, 'position': 0, 'played_duration': 0,
                 'playback_completion_date': 0, 'last_played_time': 0}
        full_audio = {**audio, 'duration': 40000, 'filesize': 1280044,
                      'mime_type': 'audio/wav', 'has_embedded_picture': 0}
        items.append(item); media.append(audio)
        operations += [insert('FeedItems', full_item), insert('FeedMedia', full_audio)]
    favorite = {'id': next_id('Favorites'), 'feeditem': item_id+1, 'feed': feed_id}
    queue = {'id': 0, 'feeditem': item_id+1, 'feed': feed_id}
    favorites, queue_rows = [favorite], [queue]
    if operation_task_id(task_id) == 2092:
        favorites.append({'id': favorite['id']+1, 'feeditem': item_id, 'feed': feed_id})
    elif operation_task_id(task_id) == 2093:
        queue_rows.append({'id': 1, 'feeditem': item_id, 'feed': feed_id})
    operations += [insert('Favorites', row) for row in favorites]
    operations += [insert('Queue', row) for row in queue_rows]
    expected = deepcopy(before)
    for table, rows in [('Feeds', [feed]), ('FeedItems', items), ('FeedMedia', media),
                        ('Favorites', favorites), ('Queue', queue_rows)]:
        expected['tables'][table].extend(rows)
    if not fixture_valid(expected['tables'], task_id):
        raise FixtureError('invalid_antennapod_seed')
    manifest = {'version': 1, 'task_id': task_id, 'package': PACKAGE,
                'feed_id': feed_id, 'item_ids': [row['id'] for row in items],
                'media_ids': [row['id'] for row in media], 'original_snapshot': deepcopy(before),
                'baseline_snapshot': deepcopy(expected), 'initial_contract': 'antennapod_offline_seed_v1',
                'contract_sha256': contract_sha256(task_id)}
    return manifest, operations, expected


def restore_operations(before, manifest, *, cleanup=False):
    tables = validate_antennapod_snapshot(before)
    baseline = validate_antennapod_snapshot(manifest.get('baseline_snapshot'))
    original = validate_antennapod_snapshot(manifest.get('original_snapshot'))
    task_id = before['task_id']
    if (manifest.get('initial_contract') != 'antennapod_offline_seed_v1'
            or manifest.get('task_id') != task_id or manifest.get('package') != PACKAGE
            or manifest['baseline_snapshot']['task_id'] != task_id
            or manifest['original_snapshot']['task_id'] != task_id
            or not fixture_valid(baseline, task_id)
            or ((task_id not in SEED_TASKS or 'contract_sha256' in manifest)
                and manifest.get('contract_sha256') != contract_sha256(task_id))):
        raise FixtureError('invalid_antennapod_ownership_manifest')
    if operation_task_id(task_id) in EXTENSION_TASKS:
        # New task manifests must describe exactly the generated owned rows.
        # Never trust a caller-edited item_ids/media_ids deletion scope.
        bound = bindings(baseline, task_id)
        expected_items = [bound['target']['id'], bound['protected']['id']]
        expected_media = [row['id'] for row in baseline['FeedMedia'] if row['feeditem'] in expected_items]
        if (manifest.get('feed_id') != bound['feed']['id']
                or manifest.get('item_ids') != expected_items
                or manifest.get('media_ids') != expected_media):
            raise FixtureError('invalid_antennapod_owned_identity_scope')
        _, _, expected_seed = seed_operations(manifest['original_snapshot'], task_id, 1790150400000)
        if expected_seed['tables'] != baseline:
            raise FixtureError('invalid_antennapod_owned_baseline_delta')
    # Only the favorite/queue effects declared by these tasks are resettable.
    # Unsubscribe, media playback/download or edits require snapshot restore.
    for table in ('Feeds', 'FeedItems', 'FeedMedia'):
        if tables[table] != baseline[table]:
            raise FixtureError('antennapod_non_membership_state_changed_restore_snapshot')
    owned = set(manifest['item_ids'])
    for table in ('Favorites', 'Queue'):
        nonowned = [pair for pair in members(tables, table) if pair[1] not in owned]
        if nonowned != members(original, table):
            raise FixtureError('antennapod_unowned_membership_changed')
        own = [pair for pair in members(tables, table) if pair[1] in owned]
        if len(own) != len(set(own)):
            raise FixtureError('antennapod_duplicate_owned_membership')
    ids = ','.join(map(str, sorted(owned)))
    operations = [f'DELETE FROM Favorites WHERE feeditem IN ({ids});',
                  f'DELETE FROM Queue WHERE feeditem IN ({ids});']
    expected = deepcopy(before)
    for table in ('Favorites', 'Queue'):
        expected['tables'][table] = [row for row in tables[table] if row['feeditem'] not in owned]
    if cleanup:
        for table, field, owned_ids in [('FeedMedia','id',manifest['media_ids']),
                                       ('FeedItems','id',manifest['item_ids']),
                                       ('Feeds','id',[manifest['feed_id']])]:
            allowed = ','.join(map(str, owned_ids))
            operations.append(f'DELETE FROM "{table}" WHERE "{field}" IN ({allowed});')
            expected['tables'][table] = [r for r in tables[table] if r[field] not in owned_ids]
    else:
        for table in ('Favorites', 'Queue'):
            additions = [row for row in baseline[table] if row['feeditem'] in owned]
            operations.extend(insert(table, row) for row in additions)
            expected['tables'][table] = sorted(expected['tables'][table]+deepcopy(additions), key=lambda row:row['id'])
    validate_antennapod_snapshot(expected)
    return operations, expected


def write_json(path, data, *, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FixtureError('refuse_symlink_antennapod_manifest')
    with path.open('x' if exclusive else 'w') as stream:
        json.dump(data, stream, indent=2, ensure_ascii=False)
        stream.write('\n'); stream.flush(); os.fsync(stream.fileno())


def prepare_fixture(adb_path, serial, task_id, output, *, manifest_path=None, reset=False, cleanup=False):
    contract(task_id)
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    manifest_path = Path(manifest_path) if manifest_path else output/'ownership.json'
    if reset and cleanup:
        raise FixtureError('choose_reset_or_cleanup')
    exists = manifest_path.exists()
    if exists != bool(reset or cleanup) or manifest_path.is_symlink():
        raise FixtureError('new_seed_requires_new_manifest_reset_requires_existing_manifest')
    before = read_antennapod_snapshot(adb_path, serial, task_id)
    write_json(output/'before.json', before)
    if exists:
        manifest = json.loads(manifest_path.read_text())
        if manifest.get('serial') != serial or manifest.get('stage') != 'applied':
            raise FixtureError('antennapod_manifest_serial_or_stage_mismatch')
        operations, expected = restore_operations(before, manifest, cleanup=cleanup)
    else:
        result = subprocess.run([str(adb_path), '-s', serial, 'shell', 'date', '+%s'],
                                capture_output=True, text=True, timeout=30, check=False)
        if result.returncode or result.stderr.strip() or not re.fullmatch(r'[0-9]+', result.stdout.strip()):
            raise FixtureError('antennapod_device_clock_unavailable')
        timestamp_ms = int(result.stdout.strip())*1000
        write_json(output/'device-clock.json', {'source':'adb_shell_date', 'serial':serial, 'timestamp_ms':timestamp_ms})
        manifest, operations, expected = seed_operations(before, task_id, timestamp_ms)
        manifest.update(serial=serial, stage='planned')
        write_json(manifest_path, manifest, exclusive=True)
    command = [str(adb_path), '-s', serial, 'shell', shlex.join(['su','0','/system/bin/sqlite3',DATABASE])]
    result = subprocess.run(command, input=transaction_sql(before, operations),
                            capture_output=True, text=True, timeout=45, check=False)
    if result.returncode or result.stderr.strip():
        raise FixtureError('antennapod_fixture_guarded_transaction_failed')
    after = read_antennapod_snapshot(adb_path, serial, task_id)
    write_json(output/'after.json', after)
    if after['tables'] != expected['tables']:
        raise FixtureError('antennapod_fixture_postcondition_mismatch')
    manifest['stage'] = 'cleaned' if cleanup else 'applied'
    write_json(manifest_path, manifest)
    return {'passed': True, 'fixture_manifest': str(manifest_path), 'snapshot': after,
            'scope': 'owned_antennapod_offline_fixture', 'model_calls': 0}
