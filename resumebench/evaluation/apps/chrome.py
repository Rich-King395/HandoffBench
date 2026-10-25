"""Read-only Chrome bookmark evidence, independent of foreground UI.

Chrome atomically replaces its Bookmarks JSON. Require two equal consecutive
business inventories; do not stop Chrome or open its bookmark interface during
evaluation. Timestamps and the file checksum are not business identities.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import math
import re
import shlex
import subprocess
import time

from resumebench.schemas.chrome import BOOKMARKS, PACKAGE, SOURCE, task_spec


class ChromeEvidenceError(ValueError):
    pass


class ChromeReadError(ChromeEvidenceError):
    pass


def _spec(task_id):
    try:
        return task_spec(task_id)
    except ValueError as exc:
        raise ChromeEvidenceError('invalid_chrome_task_contract') from exc


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ChromeEvidenceError('duplicate_chrome_json_field')
        obj[key] = value
    return obj


def parse_bookmarks(raw):
    if not isinstance(raw, (str, bytes)) or len(raw) > 4_000_000:
        raise ChromeEvidenceError('invalid_chrome_bookmarks_size')
    try:
        doc = json.loads(raw, object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError) as exc:
        raise ChromeEvidenceError('malformed_chrome_bookmarks_json') from exc
    if (not isinstance(doc, dict) or type(doc.get('version')) is not int or doc['version'] != 1
            or not isinstance(doc.get('roots'), dict)
            or set(doc['roots']) != {'bookmark_bar', 'other', 'synced'}):
        raise ChromeEvidenceError('unsupported_chrome_bookmarks_schema')
    rows, ids, guids = [], set(), set()
    def visit(node, parent, root, position, depth):
        if not isinstance(node, dict) or depth > 24 or len(rows) >= 10000:
            raise ChromeEvidenceError('invalid_chrome_bookmark_tree')
        identifier, guid, name, kind = (node.get(k) for k in ('id', 'guid', 'name', 'type'))
        if (not isinstance(identifier, str) or not re.fullmatch(r'[1-9][0-9]*', identifier)
                or not isinstance(guid, str) or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', guid)
                or not isinstance(name, str) or kind not in ('folder', 'url')
                or identifier in ids or guid in guids):
            raise ChromeEvidenceError('invalid_or_duplicate_chrome_bookmark_identity')
        ids.add(identifier); guids.add(guid)
        row = {'id': identifier, 'guid': guid, 'name': name, 'type': kind,
               'parent': parent, 'root': root, 'position': position}
        if kind == 'url':
            if not isinstance(node.get('url'), str) or not node['url'] or 'children' in node:
                raise ChromeEvidenceError('invalid_chrome_url_node')
            row['url'] = node['url']
        elif not isinstance(node.get('children'), list) or 'url' in node:
            raise ChromeEvidenceError('invalid_chrome_folder_node')
        rows.append(row)
        if kind == 'folder':
            for index, child in enumerate(node['children']):
                visit(child, identifier, root, index, depth + 1)
    for key in ('bookmark_bar', 'other', 'synced'):
        if not isinstance(doc['roots'][key], dict) or doc['roots'][key].get('type') != 'folder':
            raise ChromeEvidenceError('invalid_chrome_root')
        visit(doc['roots'][key], None, key, 0, 0)
    return rows


def business_inventory(rows, *, exclude_urls=()):
    """Retain sibling relative order when one legitimate bookmark is removed."""
    result, positions = [], {}
    for row in rows:
        if row.get('url') in exclude_urls:
            continue
        copy = dict(row)
        key = (copy['root'], copy['parent'])
        copy['position'] = positions.get(key, 0)
        positions[key] = copy['position'] + 1
        result.append(copy)
    return sorted(result, key=lambda row: int(row['id']))


def validate_chrome_snapshot(snapshot):
    if (not isinstance(snapshot, dict) or snapshot.get('status') != 'ok'
            or snapshot.get('source') != SOURCE or snapshot.get('package') != PACKAGE
            or type(snapshot.get('task_id')) is not int
            or snapshot.get('consistency') != 'two_equal_atomic_json_reads'
            or not isinstance(snapshot.get('rows'), list)):
        raise ChromeEvidenceError('invalid_chrome_snapshot')
    spec = _spec(snapshot['task_id'])
    if (spec['instance'] or spec.get('extension')) and (snapshot.get('source_task_id') != spec['source_task_id']
            or snapshot.get('parameters_sha256') != spec['parameters_sha256']):
        raise ChromeEvidenceError('chrome_snapshot_parameter_binding_mismatch')
    rows = snapshot['rows']
    if not 3 <= len(rows) <= 10000:
        raise ChromeEvidenceError('invalid_chrome_row_count')
    ids, guids, parents, positions = set(), set(), {}, {}
    for row in rows:
        if not isinstance(row, dict):
            raise ChromeEvidenceError('invalid_chrome_row')
        fields = {'id', 'guid', 'name', 'type', 'parent', 'root', 'position'}
        if row.get('type') == 'url': fields.add('url')
        if (set(row) != fields or row.get('type') not in ('url', 'folder')
                or not isinstance(row.get('id'), str) or not re.fullmatch(r'[1-9][0-9]*', row['id'])
                or row['id'] in ids or not isinstance(row.get('guid'), str)
                or not re.fullmatch(r'[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}', row['guid'])
                or row['guid'] in guids or not isinstance(row.get('name'), str)
                or row.get('root') not in ('bookmark_bar', 'other', 'synced')
                or type(row.get('position')) is not int or row['position'] < 0
                or (row.get('parent') is not None and row['parent'] not in parents)
                or (row['type'] == 'url' and (not isinstance(row.get('url'), str) or not row['url']))):
            raise ChromeEvidenceError('invalid_chrome_row_or_parent')
        parent=row['parent']
        if parent is not None and parents[parent] != row['root']:
            raise ChromeEvidenceError('chrome_parent_root_mismatch')
        key=(row['root'],parent)
        if row['position'] != positions.get(key,0):
            raise ChromeEvidenceError('invalid_chrome_sibling_order')
        positions[key]=row['position']+1
        ids.add(row['id']); guids.add(row['guid'])
        if row['type'] == 'folder': parents[row['id']]=row['root']
    roots = [row for row in rows if row['parent'] is None]
    if len(roots) != 3 or {r['root'] for r in roots} != {'bookmark_bar', 'other', 'synced'} or any(r['type'] != 'folder' for r in roots):
        raise ChromeEvidenceError('invalid_chrome_snapshot_roots')
    return rows


def read_chrome_snapshot(adb_path, serial, task_id, *, deadline=None):
    if not isinstance(serial, str) or not serial or any(c.isspace() for c in serial):
        raise ChromeReadError('explicit_device_serial_required')
    try:
        spec = _spec(task_id)
    except ChromeEvidenceError as exc:
        raise ChromeReadError('unsupported_chrome_task') from exc
    deadline = time.monotonic() + 25 if deadline is None else deadline
    if type(deadline) not in (int, float) or not math.isfinite(deadline) or deadline <= time.monotonic():
        raise ChromeReadError('expired_chrome_read_deadline')
    started, previous = datetime.now(timezone.utc).isoformat(), None
    for attempt in range(4):
        remaining = deadline - time.monotonic()
        if remaining <= 0: raise ChromeReadError('expired_chrome_read_deadline')
        try:
            result = subprocess.run([str(adb_path), '-s', serial, 'shell',
                    shlex.join(['su', '0', 'cat', BOOKMARKS])], stdin=subprocess.DEVNULL,
                    capture_output=True, timeout=min(10, remaining))
        except (OSError, subprocess.SubprocessError) as exc:
            raise ChromeReadError('chrome_bookmarks_read_failed') from exc
        if result.returncode or result.stderr.strip() or time.monotonic() >= deadline:
            raise ChromeReadError('chrome_bookmarks_read_failed')
        rows = parse_bookmarks(result.stdout)
        if previous == rows:
            binding = ({'source_task_id': spec['source_task_id'], 'parameters_sha256': spec['parameters_sha256']}
                       if spec['instance'] or spec.get('extension') else {})
            return {'status': 'ok', 'source': SOURCE, 'package': PACKAGE, 'task_id': task_id,
                    'consistency': 'two_equal_atomic_json_reads', 'rows': rows,
                    'query_started_at': started, 'query_finished_at': datetime.now(timezone.utc).isoformat(),
                    'model_calls': 0, **binding}
        previous = rows
        if attempt < 3:
            time.sleep(min(.15, max(0, deadline - time.monotonic())))
    raise ChromeReadError('chrome_bookmarks_changed_during_read')


def matching(rows, item):
    return [row for row in rows if row.get('url') == item['url']]


def exact_mobile(row, item, rows):
    mobile = next(row for row in rows if row['root'] == 'synced' and row['parent'] is None)
    return row.get('name') == item['name'] and row.get('url') == item['url'] and row['parent'] == mobile['id']


def fixture_valid(rows, task_id):
    spec = _spec(task_id)
    if spec.get('extension'):
        return extension_fixture_valid(rows, spec)
    target_obj, protected_obj = spec['target'], spec['protected']
    target, protected = matching(rows, target_obj), matching(rows, protected_obj)
    return (len(protected) == 1 and exact_mobile(protected[0], protected_obj, rows)
            and (not target if spec['source_task_id'] == 2082
                 else len(target) == 1 and exact_mobile(target[0], target_obj, rows)))


def validate_chrome_rule(rule):
    required = {'source', 'package', 'task_id', 'kind'}
    if (not isinstance(rule, dict) or not required <= set(rule) or set(rule) - (required | {'ui_check'})
            or rule['source'] != SOURCE or rule['package'] != PACKAGE
            or type(rule['task_id']) is not int
            or rule['kind'] not in ('initial', 'goal', 'preserved', 'archived_checkpoint',
                                    'rollback_checkpoint', 'rollback_handoff', 'user_title_handoff', 'user_title_resume')
            or ('ui_check' in rule and (not isinstance(rule['ui_check'], str) or not rule['ui_check']))):
        raise ChromeEvidenceError('invalid_chrome_rule')
    spec = _spec(rule['task_id'])
    if rule['kind'].startswith('rollback_') and spec.get('takeover_variant') not in {'rollback_save','rollback_delete','rollback_rename'}:
        raise ChromeEvidenceError('rollback_boundary_requires_registered_chrome_variant')
    if rule['kind'].startswith('user_title_') and spec.get('takeover_variant') != 'additional_title':
        raise ChromeEvidenceError('title_boundary_requires_registered_chrome_variant')
    if rule['kind'] == 'archived_checkpoint' and spec.get('operation') != 'move':
        raise ChromeEvidenceError('checkpoint_only_for_chrome_move')


def evaluate_chrome(rule, state):
    validate_chrome_rule(rule)
    if not isinstance(state, dict): raise ChromeEvidenceError('missing_chrome_state')
    snapshot, task_id = state.get('chrome_snapshot'), rule['task_id']
    spec = _spec(task_id)
    target_obj = spec['target']
    rows = validate_chrome_snapshot(snapshot)
    if snapshot['task_id'] != task_id: raise ChromeEvidenceError('chrome_snapshot_task_mismatch')
    if spec.get('takeover_variant'):
        from resumebench.evaluation.apps.chrome_takeover import KINDS, evaluate_boundary, normalize_title
        if rule['kind'] in KINDS:
            return evaluate_boundary(rule,state,spec,rows)
        if rule['kind']=='goal' and spec['takeover_variant']=='additional_title':
            state,valid=normalize_title(state,spec)
            if not valid:return {'source':SOURCE,'status':'false'}
            rows=state['chrome_snapshot']['rows']
    if spec.get('extension'):
        return evaluate_extension(rule, state, spec, rows)
    if rule['kind'] == 'initial':
        passed = fixture_valid(rows, task_id)
        return {'source': SOURCE, 'status': 'true' if passed else 'false', 'conditions': [
            {'name': 'target_initial_membership_and_protected_bookmark', 'status': 'true' if passed else 'false'}]}
    initial_snapshot = state.get('initial_chrome_snapshot')
    initial = validate_chrome_snapshot(initial_snapshot)
    if initial_snapshot['task_id'] != task_id or not fixture_valid(initial, task_id):
        raise ChromeEvidenceError('invalid_chrome_initial_binding')
    conditions = []
    def condition(name, passed):
        conditions.append({'name': name, 'status': 'true' if passed else 'false'})
    if rule['kind'] == 'preserved':
        condition('all_bookmark_identities_preserved', business_inventory(rows) == business_inventory(initial))
    else:
        target = matching(rows, target_obj)
        if spec['source_task_id'] == 2082:
            condition('exactly_one_target_saved_in_mobile_bookmarks', len(target) == 1 and exact_mobile(target[0], target_obj, rows))
            condition('target_does_not_reuse_existing_identity', len(target) == 1 and target[0]['id'] not in {r['id'] for r in initial} and target[0]['guid'] not in {r['guid'] for r in initial})
        else:
            old_target = matching(initial, target_obj)[0]
            condition('target_url_and_original_identity_absent', not target and not any(
                r['id'] == old_target['id'] or r['guid'] == old_target['guid'] for r in rows))
        condition('every_other_bookmark_and_folder_preserved',
                  business_inventory(rows, exclude_urls=(target_obj['url'],)) == business_inventory(initial, exclude_urls=(target_obj['url'],)))
    return {'source': SOURCE, 'status': 'true' if all(c['status'] == 'true' for c in conditions) else 'false', 'conditions': conditions}


def extension_folder(rows, spec):
    mobile = next(r for r in rows if r['root'] == 'synced' and r['parent'] is None)
    folders = [r for r in rows if r['name'] == spec.get('folder_name')]
    if (len(folders) != 1 or folders[0]['type'] != 'folder'
            or folders[0]['parent'] != mobile['id']):
        return None
    return folders[0]


def extension_fixture_valid(rows, spec, *, archived=False):
    target, protected = matching(rows, spec['target']), matching(rows, spec['protected'])
    if (len(target) != 1 or len(protected) != 1
            or not exact_mobile(protected[0], spec['protected'], rows)
            or target[0]['name'] != spec['target']['name']):
        return False
    if spec['operation'] == 'rename':
        return not archived and exact_mobile(target[0], spec['target'], rows)
    folder = extension_folder(rows, spec)
    if folder is None:
        return False
    children = [r for r in rows if r['parent'] == folder['id']]
    if archived:
        return target[0]['parent'] == folder['id'] and len(children) == 1
    return exact_mobile(target[0], spec['target'], rows) and not children


def evaluate_extension(rule, state, spec, rows):
    """Exact object and protected inventory; completed replay is not ordinary initial."""
    kind = rule['kind']
    conditions = []
    def condition(name, passed):
        conditions.append({'name': name, 'status': 'true' if passed else 'false'})
    if kind == 'initial':
        condition('uncompleted_exact_target_and_protected_fixture', extension_fixture_valid(rows, spec))
    elif kind == 'archived_checkpoint' and state.get('initial_chrome_snapshot') is None:
        condition('target_is_archived_in_exact_folder', extension_fixture_valid(rows, spec, archived=True))
    else:
        initial_snapshot = state.get('initial_chrome_snapshot')
        initial = validate_chrome_snapshot(initial_snapshot)
        if (initial_snapshot['task_id'] != spec['task_id'] or not (
                extension_fixture_valid(initial, spec)
                or (spec['operation'] == 'move' and extension_fixture_valid(initial, spec, archived=True)))):
            raise ChromeEvidenceError('invalid_chrome_extension_initial_binding')
        old = matching(initial, spec['target'])[0]
        targets = matching(rows, spec['target'])
        actual = targets[0] if len(targets) == 1 else None
        condition('same_unique_target_id_guid_url', actual is not None and all(
            actual[k] == old[k] for k in ('id', 'guid', 'url')))
        condition('every_other_bookmark_folder_and_relative_order_preserved',
                  business_inventory(rows, exclude_urls=(spec['target']['url'],)) ==
                  business_inventory(initial, exclude_urls=(spec['target']['url'],)))
        if kind == 'preserved':
            mobile = next(r for r in initial if r['root'] == 'synced' and r['parent'] is None)
            condition('original_target_name_and_mobile_parent_restored', actual is not None
                      and actual['name'] == spec['target']['name'] and actual['parent'] == mobile['id'])
        elif spec['operation'] == 'rename':
            condition('target_name_changed_only', actual is not None and actual['name'] == spec['new_name']
                      and actual['parent'] == old['parent'])
        else:
            folder = extension_folder(initial, spec)
            condition('original_target_moved_into_original_folder', actual is not None
                      and actual['name'] == old['name'] and actual['parent'] == folder['id'])
    return {'source': SOURCE, 'status': 'true' if all(c['status'] == 'true' for c in conditions) else 'false',
            'conditions': conditions}
