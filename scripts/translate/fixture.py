"""Task-owned phrase reset SQL, used only while preparation has stopped the app."""
from copy import deepcopy
import json
from pathlib import Path

from resumebench.schemas.translate import PACKAGE, SCHEMA_VERSION, PROTECTED, contract, contract_sha256
from resumebench.evaluation.apps.translate import (
    validate_translate_snapshot, business_rows, exact_phrase, matches, fixture_valid,
)


class FixtureError(ValueError):
    pass


def literal(value):
    if type(value) is int:
        return str(value)
    if isinstance(value, str):
        return "CAST(X'"+value.encode('utf-8').hex()+"' AS TEXT)"
    raise FixtureError('unsupported_translate_sql_value')


def write_json(path, value, *, exclusive=False):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink():
        raise FixtureError('refuse_symlink_translate_manifest')
    with path.open('x' if exclusive else 'w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def validate_ownership(before, task_id, serial, manifest=None, *, seed_owned_phrases=False):
    tables = validate_translate_snapshot(before)
    target_phrase = contract(before['task_id'])['target']
    if before['task_id'] != task_id:
        raise FixtureError('translate_fixture_task_mismatch')
    if manifest is None:
        if not seed_owned_phrases:
            raise FixtureError('first_translate_preparation_requires_explicit_seed')
        if any(matches(row, target_phrase) for row in tables['saved']):
            raise FixtureError('preexisting_target_saved_without_ownership')
        if tables['cloud']:
            raise FixtureError('translate_cloud_data_present')
        return
    if (not isinstance(manifest, dict) or manifest.get('version') != 1
            or manifest.get('package') != PACKAGE or manifest.get('task_id') != task_id
            or manifest.get('serial') != serial or manifest.get('contract_sha256') != contract_sha256(task_id)
            or manifest.get('initial_contract') != 'translate_offline_phrases_v1'):
        raise FixtureError('invalid_translate_ownership_manifest')
    original = validate_translate_snapshot(manifest.get('original_snapshot'))
    baseline = validate_translate_snapshot(manifest.get('baseline_snapshot'))
    if not fixture_valid(baseline, task_id) or any(matches(row, target_phrase) for row in original['saved']):
        raise FixtureError('invalid_translate_manifest_initial_fixture')
    for stored in ('original_snapshot', 'baseline_snapshot'):
        if manifest[stored]['task_id'] != task_id:
            raise FixtureError('translate_manifest_snapshot_task_mismatch')
    if manifest['original_snapshot']['environment'] != before['environment']:
        raise FixtureError('translate_manifest_environment_mismatch')
    untouched = lambda rows: business_rows([row for row in rows if not matches(row, target_phrase)])
    if untouched(tables['saved']) != untouched(baseline['saved']) or tables['cloud'] != original['cloud']:
        raise FixtureError('translate_unowned_saved_state_changed_restore_snapshot')
    if (contract(task_id)['operation'] in ('copy_translation', 'delete_history')
            and untouched(tables['history']) != untouched(baseline['history'])):
        raise FixtureError('translate_unowned_history_state_changed_restore_snapshot')


def reset_sql(before, table):
    """Remove exact task phrase records only, guarded against any stale inventory.

    The three synthetic calibration histories are not a wildcard ownership
    grant. Non-target histories and all other saved rows remain untouched.
    """
    tables = validate_translate_snapshot(before)
    target_phrase = contract(before['task_id'])['target']
    if table not in ('saved', 'history'):
        raise FixtureError('unsupported_translate_reset_table')
    target = [row for row in tables[table] if matches(row, target_phrase)]
    if len(target) > 1 or any(not exact_phrase(row, target_phrase) for row in target):
        raise FixtureError('ambiguous_or_modified_owned_translate_phrase')
    lines = ['.bail on', 'BEGIN IMMEDIATE;',
             'CREATE TEMP TABLE rb_translate_guard(value INTEGER CHECK(value=1));',
             f'INSERT INTO rb_translate_guard SELECT user_version={SCHEMA_VERSION} FROM pragma_user_version;',
             f'INSERT INTO rb_translate_guard SELECT COUNT(*)={len(tables[table])} FROM entries;']
    for row in tables[table]:
        where = ' AND '.join('"'+key+'" IS '+literal(value) for key, value in row.items())
        lines.append('INSERT INTO rb_translate_guard SELECT COUNT(*)=1 FROM entries WHERE '+where+';')
    for row in target:
        where = ' AND '.join('"'+key+'" IS '+literal(value) for key, value in row.items())
        lines.append('DELETE FROM entries WHERE '+where+';')
    return '\n'.join([*lines, 'DROP TABLE rb_translate_guard;', 'COMMIT;', ''])


def manifest_for(task_id, serial, original, baseline):
    validate_translate_snapshot(original)
    validate_translate_snapshot(baseline)
    return {'version': 1, 'package': PACKAGE, 'task_id': task_id, 'serial': serial,
            'contract_sha256': contract_sha256(task_id), 'initial_contract': 'translate_offline_phrases_v1',
            'original_snapshot': deepcopy(original), 'baseline_snapshot': deepcopy(baseline)}


def validate_protected_history_rebuild(before, after):
    """Only a missing protected history may be rebuilt through its Saved row.

    This is preparation, before normal initial capture. Preserve every Saved
    identity/payload and every existing history identity/payload. It is not a
    grant to recreate a modified or already present history entry.
    """
    first, second = validate_translate_snapshot(before), validate_translate_snapshot(after)
    task_id = before['task_id']
    if (contract(task_id)['operation'] not in ('copy_translation', 'delete_history')
            or after['task_id'] != task_id):
        raise FixtureError('protected_history_rebuild_requires_round2_task')
    for tables in (first, second):
        protected = [row for row in tables['saved'] if matches(row, PROTECTED)]
        if len(protected) != 1 or not exact_phrase(protected[0], PROTECTED):
            raise FixtureError('protected_saved_phrase_missing_or_modified')
    initial_history = [row for row in first['history'] if matches(row, PROTECTED)]
    new_history = [row for row in second['history'] if matches(row, PROTECTED)]
    if initial_history or len(new_history) != 1 or not exact_phrase(new_history[0], PROTECTED):
        raise FixtureError('protected_history_rebuild_not_exact_missing_to_present')
    if (business_rows(first['saved']) != business_rows(second['saved'])
            or business_rows(first['history']) != business_rows([row for row in second['history'] if not matches(row, PROTECTED)])
            or first['cloud'] != second['cloud'] or before['environment'] != after['environment']):
        raise FixtureError('protected_history_rebuild_modified_other_business_state')
