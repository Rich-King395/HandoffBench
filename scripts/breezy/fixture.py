"""Ownership manifests for restored Breezy task states; no database writes.

The immutable baseline owns London and explicit Fahrenheit. Preparation never
removes arbitrary cities or clears application data. An already-added Paris
requires the ordinary pre-trial snapshot restore, not destructive cleanup.
"""
from copy import deepcopy
import json
from pathlib import Path

from resumebench.schemas.breezy import PACKAGE, LONDON, PARIS, contract, contract_sha256
from resumebench.evaluation.apps.breezy import (
    validate_breezy_snapshot, fixture_valid, matches_city, protected_inventory,
    round2_protected_inventory, instance_protected_inventory,
)


class FixtureError(RuntimeError):
    pass


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def validate_restored(snapshot, task_id):
    contract(task_id)
    tables = validate_breezy_snapshot(snapshot)
    if snapshot['task_id'] != task_id:
        raise FixtureError('breezy_fixture_task_mismatch')
    london = [row for row in tables['locations'] if matches_city(row, LONDON)]
    if len(london) != 1 or london[0]['weather_source'] != 'metno':
        raise FixtureError('breezy_restored_london_missing_or_modified')
    if any(matches_city(row, PARIS) for row in tables['locations']):
        raise FixtureError('breezy_paris_already_exists_restore_snapshot_before_trial')
    return london[0]['formatted_id']


def manifest_for(snapshot, task_id, previous=None):
    identity = validate_restored(snapshot, task_id)
    if contract(task_id).get('source_task_id') == 2104:
        from scripts.breezy.city_prepare import city_manifest
        return city_manifest(snapshot, task_id, identity, previous)
    if 'source_task_id' in contract(task_id):
        return instance_manifest(snapshot, task_id, identity, previous)
    if task_id in (2112, 2113):
        return round2_manifest(snapshot, task_id, identity, previous)
    ownership = {'london_formatted_id': identity,
                 'temperature_unit': 'f', 'target_city_must_be_absent': deepcopy(PARIS)}
    if previous is not None:
        if (not isinstance(previous, dict) or previous.get('version') != 1
                or previous.get('package') != PACKAGE or previous.get('task_id') != task_id
                or previous.get('contract_sha256') != contract_sha256(task_id)
                or previous.get('owned') != ownership):
            raise FixtureError('breezy_fixture_ownership_mismatch')
        original = previous.get('original_snapshot')
        validate_restored(original, task_id)
        if protected_inventory(original, omit_temperature=True) != protected_inventory(snapshot, omit_temperature=True):
            raise FixtureError('breezy_protected_baseline_changed')
    return {'version': 1, 'package': PACKAGE, 'task_id': task_id,
        'contract_sha256': contract_sha256(task_id), 'owned': ownership,
        'original_snapshot': deepcopy(snapshot) if previous is None else previous['original_snapshot'],
        'initial_contract': 'breezy_london_explicit_fahrenheit_v1'}


def verify_prepared(before, after, task_id, *, checkpoint=False):
    validate_restored(before, task_id)
    validate_breezy_snapshot(after)
    if after['task_id'] != task_id:
        raise FixtureError('breezy_fixture_task_mismatch')
    if contract(task_id).get('source_task_id') == 2104:
        from scripts.breezy.city_prepare import verify_city_prepared
        return verify_city_prepared(before, after, task_id, checkpoint=checkpoint)
    if 'source_task_id' in contract(task_id):
        if (not fixture_valid(after, task_id, checkpoint=checkpoint)
                or instance_protected_inventory(before, omit_setting=True)
                != instance_protected_inventory(after, omit_setting=True)):
            raise FixtureError('breezy_prepared_state_or_protection_failed')
        return True
    if task_id in (2112, 2113):
        target = next((row['formatted_id'] for row in after['tables']['locations']
                       if matches_city(row, PARIS)), None) if task_id == 2112 else None
        before_protected = round2_preparation_projection(before, task_id)
        after_protected = round2_preparation_projection(after, task_id, omit_city=target)
        if not fixture_valid(after, task_id, checkpoint=checkpoint) or before_protected != after_protected:
            raise FixtureError('breezy_prepared_state_or_protection_failed')
        return True
    if (not fixture_valid(after, task_id, checkpoint=checkpoint)
            or protected_inventory(before, omit_temperature=True)
            != protected_inventory(after, omit_temperature=True)):
        raise FixtureError('breezy_prepared_state_or_protection_failed')
    return True


def round2_preparation_projection(snapshot, task_id, *, omit_city=None):
    result = round2_protected_inventory(snapshot, omit_city=omit_city,
                                       omit_dark_mode=task_id == 2113)
    result['preferences'] = {key: value for key, value in result['preferences'].items()
                             if key != 'temperature_unit'}
    return result


def round2_manifest(snapshot, task_id, london_id, previous):
    ownership = {'london_formatted_id': london_id, 'temperature_unit': 'f',
                 'restored_target_city_must_be_absent': deepcopy(PARIS)}
    if task_id == 2112:
        ownership['prepare_owned_city'] = deepcopy(PARIS)
    else:
        ownership['dark_mode'] = 'light'
    if previous is not None:
        if (not isinstance(previous, dict) or previous.get('version') != 1
                or previous.get('package') != PACKAGE or previous.get('task_id') != task_id
                or previous.get('contract_sha256') != contract_sha256(task_id)
                or previous.get('owned') != ownership):
            raise FixtureError('breezy_fixture_ownership_mismatch')
        original = previous.get('original_snapshot')
        validate_restored(original, task_id)
        if round2_preparation_projection(original, task_id) != round2_preparation_projection(snapshot, task_id):
            raise FixtureError('breezy_protected_baseline_changed')
    return {'version': 1, 'package': PACKAGE, 'task_id': task_id,
        'contract_sha256': contract_sha256(task_id), 'owned': ownership,
        'original_snapshot': deepcopy(snapshot) if previous is None else previous['original_snapshot'],
        'initial_contract': ('breezy_london_and_owned_paris_remove_v1' if task_id == 2112
                             else 'breezy_london_explicit_light_v1')}


def instance_manifest(snapshot, task_id, london_id, previous):
    spec = contract(task_id)
    field = 'temperature_unit' if spec['operation'] == 'temperature_unit' else 'dark_mode'
    ownership = {'london_formatted_id': london_id,
                 'restored_target_city_must_be_absent': deepcopy(PARIS),
                 'setting': field, 'initial_value': spec['initial_'+field],
                 'goal_value': spec['goal_'+field]}
    if previous is not None:
        if (not isinstance(previous, dict) or previous.get('version') != 1
                or previous.get('package') != PACKAGE or previous.get('task_id') != task_id
                or previous.get('contract_sha256') != contract_sha256(task_id)
                or previous.get('parameters_sha256') != spec['parameters_sha256']
                or previous.get('initial_contract') != 'breezy_parameter_bound_setting_v1'
                or previous.get('owned') != ownership):
            raise FixtureError('breezy_fixture_ownership_mismatch')
        original = previous.get('original_snapshot')
        validate_restored(original, task_id)
        if (instance_protected_inventory(original, omit_setting=True)
                != instance_protected_inventory(snapshot, omit_setting=True)):
            raise FixtureError('breezy_protected_baseline_changed')
    return {'version': 1, 'package': PACKAGE, 'task_id': task_id,
            'contract_sha256': contract_sha256(task_id), 'parameters_sha256': spec['parameters_sha256'],
            'owned': ownership,
            'original_snapshot': deepcopy(snapshot) if previous is None else previous['original_snapshot'],
            'initial_contract': 'breezy_parameter_bound_setting_v1'}
