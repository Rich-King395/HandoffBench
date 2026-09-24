"""Private Android API-31 clipboard evidence without changing foreground UI.

The rooted test emulator runs a bounded reader under the current default IME
UID and its matching package. Android 12 explicitly exempts the default IME
from clipboard-access toasts. The default IME is verified before and after
reading; no input method, AppOp, permission, or setting is changed.
No APK, accessibility service, foreground helper, URI coercion, or clipboard
write is used while reading. A missing helper/permission/locked device is an
error, never an empty clipboard. Installation and the single synthetic fixture
write are separate, explicitly named preparation operations.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import shlex
import subprocess
import tempfile
import time
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]
HELPER_SOURCE = Path(__file__).parent / 'helpers' / 'ResumeBenchClipboard.java'
BUILD_ROOT = ROOT / '.runtime' / 'clipboard-helper'
SOURCE = 'android_clipboard'
CONSISTENCY = 'two_equal_readonly_binder_reads'
FIXTURE_TEXT = 'ResumeBench clipboard baseline 2108'
MAX_OUTPUT = 1_200_000
BINDING_KEYS = ('status', 'schema_version', 'source', 'sdk', 'uid', 'user_id', 'access',
                'calling_package', 'has_primary_clip', 'items', 'mime_types')


class ClipboardEvidenceError(ValueError):
    pass


def _digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def helper_source_sha256():
    return _digest(HELPER_SOURCE)


def build_clipboard_helper():
    """Build a content-addressed DEX jar locally; never touches any device."""
    BUILD_ROOT.mkdir(parents=True, exist_ok=True)
    source_hash = helper_source_sha256()
    path = BUILD_ROOT / f'clipboard-api31-{source_hash[:16]}.jar'
    # A metadata digest catches modified/partial cached binaries. The Java source
    # is the authority; no independently downloaded executable is accepted.
    metadata_path = path.with_suffix('.json')
    try:
        metadata = json.loads(metadata_path.read_text())
        if metadata == {'source_sha256': source_hash, 'jar_sha256': _digest(path)}:
            return path
    except (OSError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix='build-', dir=BUILD_ROOT) as directory:
        temp = Path(directory)
        classes, dex = temp / 'classes', temp / 'dex'
        classes.mkdir(); dex.mkdir()
        commands = [
            ['java', '-m', 'jdk.compiler/com.sun.tools.javac.Main', '--release', '8', '-encoding',
             'UTF-8', '-d', str(classes), str(HELPER_SOURCE)],
            [str(ROOT / '.runtime/android-sdk/build-tools/35.0.0/d8'), '--min-api', '31',
             '--output', str(dex), str(classes / 'ResumeBenchClipboard.class')],
        ]
        for command in commands:
            try:
                result = subprocess.run(command, capture_output=True, text=True,
                                        timeout=60, check=False)
            except (OSError, subprocess.SubprocessError) as exc:
                raise ClipboardEvidenceError('clipboard_helper_build_failed') from exc
            if result.returncode:
                raise ClipboardEvidenceError('clipboard_helper_build_failed')
        temporary_jar = temp / 'helper.jar'
        with zipfile.ZipFile(temporary_jar, 'w', compression=zipfile.ZIP_STORED) as archive:
            info = zipfile.ZipInfo('classes.dex', date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100444 << 16
            archive.writestr(info, (dex / 'classes.dex').read_bytes())
        temporary_jar.replace(path)
        metadata_path.write_text(json.dumps({'source_sha256': source_hash,
                                            'jar_sha256': _digest(path)}, indent=2) + '\n')
    return path



def source_paths():
    """Read-only provenance paths; include a built jar/manifest when present.

    Planning never builds. Fresh environments explicitly build during fixture
    preparation, and each clipboard receipt binds the exact source/jar hashes.
    """
    paths = [Path(__file__), HELPER_SOURCE, HELPER_SOURCE.parent / 'README.md']
    jar = BUILD_ROOT / ('clipboard-api31-' + helper_source_sha256()[:16] + '.jar')
    paths.extend(path for path in (jar, jar.with_suffix('.json')) if path.is_file())
    return paths


def _validate_call(serial, deadline):
    if not isinstance(serial, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', serial):
        raise ClipboardEvidenceError('explicit_clipboard_device_required')
    if deadline is None:
        deadline = time.monotonic() + 45
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise ClipboardEvidenceError('invalid_clipboard_deadline')
    return deadline


def _adb(adb_path, serial, arguments, deadline, *, allow_missing=False, allow_transfer_progress=False):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ClipboardEvidenceError('clipboard_evidence_deadline_expired')
    try:
        result = subprocess.run([str(adb_path), '-s', serial, *arguments], capture_output=True,
                                text=True, timeout=min(remaining, 45), check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ClipboardEvidenceError('clipboard_command_failed') from exc
    if len(result.stdout.encode()) > MAX_OUTPUT or len(result.stderr.encode()) > 65536:
        raise ClipboardEvidenceError('clipboard_output_oversized')
    # adb push writes successful transfer statistics to stderr. Only this
    # explicit fixture transfer may accept them; reads remain fail-closed.
    transfer = allow_transfer_progress and arguments[:1] == ['push']
    if result.returncode or (result.stderr.strip() and not transfer):
        if allow_missing and result.returncode == 1 and not result.stderr.strip() and not result.stdout.strip():
            return None
        raise ClipboardEvidenceError('clipboard_command_unavailable')
    return result.stdout


def _shell(adb_path, serial, arguments, deadline, **kwargs):
    return _adb(adb_path, serial, ['shell', shlex.join(arguments)], deadline, **kwargs)


def helper_device_path():
    return '/data/local/tmp/clipboard-api31-' + helper_source_sha256()[:16] + '.jar'


def ensure_clipboard_helper(adb_path, serial, *, deadline=None):
    """Explicit fixture setup: install this jar only, without changing app/UI state."""
    deadline = _validate_call(serial, deadline)
    jar = build_clipboard_helper()
    remote = helper_device_path()
    exists = _shell(adb_path, serial, ['test', '-f', remote], deadline, allow_missing=True)
    if exists is None:
        _adb(adb_path, serial, ['push', str(jar), remote], deadline, allow_transfer_progress=True)
        _shell(adb_path, serial, ['chmod', '444', remote], deadline)
    expected = _digest(jar)
    result = _shell(adb_path, serial, ['sha256sum', remote], deadline)
    if result.strip() != expected + '  ' + remote:
        raise ClipboardEvidenceError('clipboard_helper_digest_mismatch')
    return {'device_path': remote, 'source_sha256': helper_source_sha256(), 'jar_sha256': expected}


def _validate_payload(value, *, allow_fixture=False):
    if not isinstance(value, dict) or any(value.get(key) != expected for key, expected in {
        'status': 'ok', 'schema_version': 1, 'source': SOURCE, 'sdk': 31, 'user_id': 0,
    }.items()) or any(type(value.get(key)) is not int for key in ('schema_version', 'sdk', 'uid', 'user_id')):
        raise ClipboardEvidenceError('invalid_or_unreadable_clipboard')
    fixture = allow_fixture and value.get('access') == 'shell_fixture_setup'
    if fixture:
        if value.get('uid') != 2000 or value.get('calling_package') != 'com.android.shell':
            raise ClipboardEvidenceError('invalid_clipboard_fixture_identity')
    elif (value.get('access') != 'default_ime_uid' or not 10000 <= value['uid'] < 100000
            or not isinstance(value.get('calling_package'), str)
            or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+', value['calling_package'])):
        raise ClipboardEvidenceError('invalid_clipboard_default_ime_identity')
    has, rows, mimes = value.get('has_primary_clip'), value.get('items'), value.get('mime_types')
    if (type(has) is not bool or not isinstance(rows, list) or not isinstance(mimes, list)
            or len(rows) > 16 or len(mimes) > 16 or has != bool(rows) or has != bool(mimes)
            or any(not isinstance(item, str) or not re.fullmatch(r'[A-Za-z0-9.+_-]+/[A-Za-z0-9.+_*-]+', item)
                   for item in mimes) or len(set(mimes)) != len(mimes)):
        raise ClipboardEvidenceError('invalid_clipboard_items_or_mime_types')
    for row in rows:
        if (not isinstance(row, dict) or set(row) != {'text', 'has_uri', 'has_intent', 'has_html'}
                or any(type(row[key]) is not bool for key in ('has_uri', 'has_intent', 'has_html'))
                or row['text'] is not None and (not isinstance(row['text'], str) or len(row['text']) > 16384)):
            raise ClipboardEvidenceError('invalid_clipboard_item')
        if row['text'] is not None:
            try:
                row['text'].encode('utf-8', errors='strict')
            except UnicodeError as exc:
                raise ClipboardEvidenceError('invalid_clipboard_text_encoding') from exc
    return value


def parse_clipboard_output(output, request_nonce, *, allow_fixture=False):
    if not isinstance(output, str) or len(output.encode()) > MAX_OUTPUT:
        raise ClipboardEvidenceError('invalid_clipboard_output')
    try:
        value = json.loads(output)
    except (ValueError, TypeError) as exc:
        raise ClipboardEvidenceError('invalid_clipboard_json') from exc
    _validate_payload(value, allow_fixture=allow_fixture)
    if (set(value) != {*BINDING_KEYS, 'request_nonce'}
            or not isinstance(request_nonce, str) or not re.fullmatch('[0-9a-f]{32}', request_nonce)
            or value.get('request_nonce') != request_nonce):
        raise ClipboardEvidenceError('clipboard_request_binding_mismatch')
    return value


def _ime_identity(adb_path, serial, deadline):
    user = _shell(adb_path, serial, ['am', 'get-current-user'], deadline).strip()
    component = _shell(adb_path, serial, ['settings', 'get', 'secure', 'default_input_method'], deadline).strip()
    match = re.fullmatch(r'([A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+)/[A-Za-z0-9_.$]+', component)
    if user != '0' or not match:
        raise ClipboardEvidenceError('unsupported_clipboard_user_or_default_ime')
    package = match[1]
    packages = _shell(adb_path, serial, ['cmd', 'package', 'list', 'packages', '-U', package], deadline).strip()
    match = re.fullmatch(r'package:' + re.escape(package) + r' uid:([1-9][0-9]{4})', packages)
    if not match:
        raise ClipboardEvidenceError('ambiguous_clipboard_default_ime_uid')
    return {'component': component, 'package': package, 'uid': int(match[1]), 'user_id': 0}


def _read_once(adb_path, serial, deadline, *, action='read', identity=None):
    nonce = uuid.uuid4().hex
    args = ['env', 'CLASSPATH=' + helper_device_path(), '/system/bin/app_process',
            '/system/bin', 'ResumeBenchClipboard', action, nonce]
    if action == 'read':
        if identity is None:
            raise ClipboardEvidenceError('clipboard_default_ime_identity_required')
        args = ['su', str(identity['uid']), *args, identity['package'], str(identity['uid'])]
    elif action != 'fixture-set-2108':
        raise ClipboardEvidenceError('unsupported_clipboard_action')
    output = _shell(adb_path, serial, args, deadline)
    value = parse_clipboard_output(output, nonce, allow_fixture=(action == 'fixture-set-2108'))
    if action == 'read' and (value['uid'] != identity['uid'] or value['calling_package'] != identity['package']):
        raise ClipboardEvidenceError('clipboard_ime_output_identity_mismatch')
    return value


def _verify_helper(adb_path, serial, deadline):
    remote = helper_device_path()
    # Binary verification is read-only. Require prior explicit preparation.
    jar = BUILD_ROOT / Path(remote).name
    try:
        expected = _digest(jar)
        meta = json.loads(jar.with_suffix('.json').read_text())
    except (OSError, ValueError) as exc:
        raise ClipboardEvidenceError('clipboard_helper_not_prepared') from exc
    if meta != {'source_sha256': helper_source_sha256(), 'jar_sha256': expected}:
        raise ClipboardEvidenceError('clipboard_local_helper_digest_mismatch')
    digest = _shell(adb_path, serial, ['sha256sum', remote], deadline)
    if digest.strip() != expected + '  ' + remote:
        raise ClipboardEvidenceError('clipboard_helper_digest_mismatch')
    return expected


def read_clipboard_snapshot(adb_path, serial, *, deadline=None):
    """Read two matching inventories; no implicit install or clipboard mutation."""
    deadline = _validate_call(serial, deadline)
    started = datetime.now(timezone.utc).isoformat()
    expected = _verify_helper(adb_path, serial, deadline)
    identity = _ime_identity(adb_path, serial, deadline)
    previous = None
    for _ in range(4):
        current = _read_once(adb_path, serial, deadline, identity=identity)
        business = {key: current[key] for key in BINDING_KEYS}
        if previous is not None and business == {key: previous[key] for key in BINDING_KEYS}:
            if _ime_identity(adb_path, serial, deadline) != identity:
                raise ClipboardEvidenceError('clipboard_default_ime_changed_during_read')
            snapshot = {**business, 'consistency': CONSISTENCY, 'device_serial': serial,
                'default_ime': identity,
                'helper_source_sha256': helper_source_sha256(), 'helper_jar_sha256': expected,
                'read_nonces': [previous['request_nonce'], current['request_nonce']],
                'query_started_at': started, 'query_finished_at': datetime.now(timezone.utc).isoformat()}
            validate_clipboard_snapshot(snapshot)
            return snapshot
        previous = current
    raise ClipboardEvidenceError('clipboard_changed_during_read')


def validate_clipboard_snapshot(snapshot):
    _validate_payload(snapshot)
    nonces = snapshot.get('read_nonces')
    identity = snapshot.get('default_ime')
    if (not isinstance(identity, dict) or set(identity) != {'component', 'package', 'uid', 'user_id'}
            or identity.get('package') != snapshot['calling_package'] or identity.get('uid') != snapshot['uid']
            or type(identity.get('uid')) is not int or type(identity.get('user_id')) is not int
            or identity['user_id'] != 0 or not isinstance(identity.get('component'), str)
            or not re.fullmatch(re.escape(identity['package']) + r'/[A-Za-z0-9_.$]+', identity['component'])):
        raise ClipboardEvidenceError('invalid_clipboard_default_ime_binding')
    if (snapshot.get('consistency') != CONSISTENCY
            or not isinstance(snapshot.get('device_serial'), str)
            or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', snapshot['device_serial'])
            or snapshot.get('helper_source_sha256') != helper_source_sha256()
            or not isinstance(snapshot.get('helper_jar_sha256'), str)
            or not re.fullmatch('[0-9a-f]{64}', snapshot['helper_jar_sha256'])
            or not isinstance(nonces, list) or len(nonces) != 2
            or any(not isinstance(nonce, str) or not re.fullmatch('[0-9a-f]{32}', nonce) for nonce in nonces)
            or len(set(nonces)) != 2):
        raise ClipboardEvidenceError('invalid_clipboard_evidence_binding')
    try:
        start, end = (datetime.fromisoformat(snapshot[key]) for key in ('query_started_at', 'query_finished_at'))
        if start.utcoffset() is None or end.utcoffset() is None or end < start:
            raise ValueError('invalid_time')
    except (KeyError, TypeError, ValueError) as exc:
        raise ClipboardEvidenceError('invalid_clipboard_evidence_time') from exc
    return snapshot


def exact_text(snapshot):
    """Return only one plain textual item; never coerce URI/Intent content."""
    validate_clipboard_snapshot(snapshot)
    rows = snapshot['items']
    if (len(rows) != 1 or 'text/plain' not in snapshot['mime_types']
            or rows[0]['has_uri'] or rows[0]['has_intent']):
        return None
    return rows[0]['text']


def set_fixture_clipboard(adb_path, serial, text=FIXTURE_TEXT, *, deadline=None):
    """Preparation only: set exactly task-2108's synthetic initial placeholder."""
    if text != FIXTURE_TEXT:
        raise ClipboardEvidenceError('only_synthetic_task2108_fixture_is_supported')
    deadline = _validate_call(serial, deadline)
    _verify_helper(adb_path, serial, deadline)
    _read_once(adb_path, serial, deadline, action='fixture-set-2108')
    snapshot = read_clipboard_snapshot(adb_path, serial, deadline=deadline)
    if exact_text(snapshot) != FIXTURE_TEXT:
        raise ClipboardEvidenceError('clipboard_fixture_write_not_verified')
    return snapshot
