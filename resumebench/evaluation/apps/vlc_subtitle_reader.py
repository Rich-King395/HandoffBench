"""Narrow read-only VLC 3.7.1 Room subtitle bindings for task 2030."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import stat
import time

DATABASE = '/data/data/org.videolan.vlc/databases/vlc_database'
PREFIX = 'file:///storage/emulated/0/ResumeBench/2030/'
COLUMNS = ('slave_media_mrl', 'slave_type', 'slave_priority', 'slave_uri')
CONSISTENCY = 'matching_room_db_wal_around_readonly_subtitle_projection'


def validate_bindings(rows):
    from .vlc_evidence import VlcEvidenceError
    if not isinstance(rows, list) or len(rows) > 32:
        raise VlcEvidenceError('invalid_vlc_subtitle_bindings')
    identities = []
    for row in rows:
        if (not isinstance(row, dict) or set(row) != set(COLUMNS)
                or any(type(row[k]) is not str or not row[k].startswith('file:///')
                       or len(row[k]) > 1024 or '\x00' in row[k] for k in ('slave_media_mrl', 'slave_uri'))
                or not row['slave_media_mrl'].startswith(PREFIX)
                or any(type(row[k]) is not int or not 0 <= row[k] <= 100 for k in ('slave_type', 'slave_priority'))):
            raise VlcEvidenceError('invalid_vlc_subtitle_binding_row')
        identities.append((row['slave_media_mrl'], row['slave_uri']))
    if identities != sorted(set(identities)):
        raise VlcEvidenceError('duplicate_or_unordered_vlc_subtitle_bindings')
    return rows


def fingerprint(reader):
    from .vlc_evidence import VlcReadError
    journal = reader._stat(DATABASE + '-journal', private=True, optional=True)
    if journal is not None and journal[1] != 0:
        raise VlcReadError('vlc_subtitle_rollback_journal_not_supported')
    result = {}
    for key, suffix in (('db', ''), ('wal', '-wal')):
        path = DATABASE + suffix
        record = reader._stat(path, private=True, optional=bool(suffix))
        if record is None:
            result[key] = None
            continue
        if not stat.S_ISREG(record[0]) or (not suffix and not record[1]):
            raise VlcReadError('invalid_vlc_subtitle_database')
        digest = reader._hash(path, private=True)
        if reader._stat(path, private=True) != record:
            raise VlcReadError('vlc_evidence_changed_during_read')
        result[key] = {'bytes': record[1], 'sha256': digest, 'stat': record}
    return result


def read_copy(reader, directory, fingerprints):
    from .vlc_evidence import VlcReadError, MAX_BYTES
    for key, suffix in (('db', ''), ('wal', '-wal')):
        expected = fingerprints[key]
        if expected is None:
            continue
        data = reader._run(['su', '0', 'head', '-c', str(expected['bytes'] + 1), '--', DATABASE + suffix], output_limit=MAX_BYTES)
        if len(data) != expected['bytes'] or hashlib.sha256(data).hexdigest() != expected['sha256']:
            raise VlcReadError('vlc_evidence_changed_during_read')
        (Path(directory) / ('subtitle.db' + suffix)).write_bytes(data)
    try:
        with closing(sqlite3.connect((Path(directory) / 'subtitle.db').resolve().as_uri() + '?mode=ro', uri=True, timeout=0)) as db:
            db.execute('PRAGMA query_only=ON')
            db.execute('PRAGMA trusted_schema=OFF')
            db.set_progress_handler(lambda: int(time.monotonic() >= reader.deadline), 1000)
            db.execute('BEGIN')
            if (db.execute('PRAGMA user_version').fetchall() != [(37,)]
                    or db.execute('SELECT identity_hash FROM room_master_table').fetchall() != [('99ed2fc1b6b4295f5682e10256cc01db',)]):
                raise VlcReadError('unsupported_vlc_subtitle_schema')
            def authorize(action, table, column, database, context):
                if action in (sqlite3.SQLITE_SELECT, sqlite3.SQLITE_TRANSACTION):
                    return sqlite3.SQLITE_OK
                if (action == sqlite3.SQLITE_READ and table == 'SLAVES_table'
                        and column in COLUMNS and database == 'main' and context is None):
                    return sqlite3.SQLITE_OK
                if action == sqlite3.SQLITE_FUNCTION and column == 'substr':
                    return sqlite3.SQLITE_OK
                return sqlite3.SQLITE_DENY
            db.set_authorizer(authorize)
            values = db.execute('SELECT slave_media_mrl,slave_type,slave_priority,slave_uri FROM SLAVES_table '
                'WHERE substr(slave_media_mrl,1,?)=? ORDER BY slave_media_mrl,slave_uri LIMIT 33', (len(PREFIX), PREFIX)).fetchall()
            db.execute('COMMIT')
        return validate_bindings([dict(zip(COLUMNS, value)) for value in values])
    except sqlite3.Error as exc:
        raise VlcReadError('vlc_subtitle_readonly_sql_failed') from exc
