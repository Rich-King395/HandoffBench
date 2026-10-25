"""Public GUI preparation for parameter-bound cities; no destructive cleanup."""
from copy import deepcopy
import json
from pathlib import Path
import time
from resumebench.schemas.breezy import PACKAGE, SOURCE, contract, contract_sha256
from resumebench.evaluation.apps.breezy import read_breezy_snapshot, fixture_valid, temperature_unit, evaluate_breezy
from resumebench.evaluation.apps.breezy_takeover import city_inventory, targets
from scripts.breezy.configuration import attrs
from scripts.breezy.fixture import FixtureError, validate_restored, write_json


def preparation_inventory(snapshot, spec):
    result = city_inventory(snapshot, spec, omit_theme=spec['takeover_variant'] == 'additional_theme')
    return result


def city_manifest(snapshot, task_id, london_id, previous):
    spec = contract(task_id)
    if targets(snapshot, spec):
        raise FixtureError('breezy_target_already_exists_restore_snapshot_before_trial')
    if temperature_unit(snapshot) != 'f':
        raise FixtureError('breezy_city_unowned_temperature_mismatch')
    owned = {'london_formatted_id': london_id, 'target_city_must_be_absent': deepcopy(spec['target_city'])}
    if spec['takeover_variant'] == 'additional_theme':
        owned['dark_mode'] = spec['initial_dark_mode']
    result = {'version': 1, 'package': PACKAGE, 'task_id': task_id,
              'contract_sha256': contract_sha256(task_id), 'parameters_sha256': spec['parameters_sha256'],
              'owned': owned, 'initial_contract': 'breezy_parameter_bound_city_v1'}
    if previous is not None:
        if not isinstance(previous, dict) or any(previous.get(k) != v for k, v in result.items()):
            raise FixtureError('breezy_fixture_ownership_mismatch')
        original = previous.get('original_snapshot')
        validate_restored(original, task_id)
        if targets(original, spec) or preparation_inventory(original, spec) != preparation_inventory(snapshot, spec):
            raise FixtureError('breezy_protected_baseline_changed')
    result['original_snapshot'] = deepcopy(snapshot) if previous is None else previous['original_snapshot']
    return result


def verify_city_prepared(before, after, task_id, *, checkpoint=False):
    spec = contract(task_id)
    if (not fixture_valid(after, task_id, checkpoint=checkpoint)
            or preparation_inventory(before, spec) != preparation_inventory(after, spec)):
        raise FixtureError('breezy_prepared_state_or_protection_failed')
    return True


def search_city(worker):
    from scripts.breezy.prepare import xpath
    worker.instance_home()
    worker.click(attrs(desc='Location list'))
    worker.click(attrs(desc='Add a new location'))
    worker.wait_check('search_ui')
    selector = attrs(**{'class': 'android.widget.EditText'})
    worker.click(selector)
    worker.act({'op': 'input', 'target': {'by': 'xpath', 'value': xpath(selector)},
                'text': worker.spec['target_city']['city'], 'clear': True})
    # Match the native text action's bounded IME readiness delay before submit.
    worker.device._wait(worker.device.TEXT_FOCUS_SECONDS, worker.deadline)
    action = {'action': 'keyevent', 'key': 'ENTER'}
    worker.report['operations'].append(action)
    worker.device.execute(action, deadline=worker.deadline)
    return worker.wait_check('search_results_ui')


def open_ready_editor(worker):
    """Preparation only: retry a harmless editor opening while refresh runs."""
    worker.click(attrs('title1', worker.spec['target_city']['city']))
    end = min(worker.deadline, time.monotonic() + 75)
    previous = None; attempts = 0
    while time.monotonic() < end:
        captured = worker.capture('target_editor_readiness')
        check = lambda suffix: worker.checker.check(f'breezy_{worker.task_id}_'+suffix, captured)['status'] == 'true'
        if check('location_edit_ui') and attempts:
            worker.report['editor_readiness'] = {'status': 'verified', 'attempts': attempts, 'scope': 'preparation_only'}
            return captured
        if check('target_home_ui') and attempts < 12 and (previous is None or time.monotonic() - previous >= 5):
            worker.click(attrs('action_edit', desc='Edit this location'))
            attempts += 1; previous = time.monotonic()
        time.sleep(.3)
    raise FixtureError('breezy_target_editor_not_ready_before_deadline')


def run_city_preparation(worker, state, *, manifest_path, seed_owned_settings):
    path = Path(manifest_path); spec = worker.spec
    previous = json.loads(path.read_text()) if path.exists() else None
    if previous is None and not seed_owned_settings:
        raise FixtureError('first_breezy_preparation_requires_seed_owned_settings')
    before = read_breezy_snapshot(worker.device.adb_path, worker.device.serial, worker.task_id, deadline=worker.deadline)
    london_id = validate_restored(before, worker.task_id)
    manifest = city_manifest(before, worker.task_id, london_id, previous)
    write_json(worker.output / 'before.json', before)
    worker.device._shell('am', 'force-stop', PACKAGE, deadline=worker.deadline)
    worker.device._shell('am', 'start', '-W', '-n', PACKAGE+'/.ui.main.MainActivity', deadline=worker.deadline)
    worker.wait_check('home_ui')
    if spec['takeover_variant'] == 'additional_theme':
        worker.appearance()
        worker.set_app_theme('Light')
        worker.instance_home()
    baseline = read_breezy_snapshot(worker.device.adb_path, worker.device.serial, worker.task_id, deadline=worker.deadline)
    verify_city_prepared(before, baseline, worker.task_id)
    captured = search_city(worker)
    worker.report['geocoding_preflight'] = {'status': 'verified', 'query': spec['target_city']['city'],
                                          'country': spec['target_city']['country'], 'target_added': False}
    if state == 'baseline':
        worker.act({'op': 'back'}); worker.wait_check('locations_ui')
        worker.click(attrs('title1', 'London')); captured = worker.wait_check('home_ui')
    elif spec['takeover_variant'] == 'rollback_city':
        worker.click(attrs(text=spec['search_region'], **{'class': 'android.widget.TextView'}))
        worker.wait_check('save_city_ui'); worker.click(attrs(text='Save'))
        worker.wait_check('two_cities_ui'); open_ready_editor(worker)
        worker.click(attrs(text='Close')); worker.wait_check('target_home_ui')
        worker.click(attrs(desc='Location list')); captured = worker.wait_check('two_cities_ui')
    final = read_breezy_snapshot(worker.device.adb_path, worker.device.serial, worker.task_id, deadline=worker.deadline)
    verify_city_prepared(before, final, worker.task_id, checkpoint=state == 'entry')
    verdict = evaluate_breezy({'source': SOURCE, 'package': PACKAGE, 'task_id': worker.task_id,
                             'kind': 'checkpoint' if state == 'entry' else 'initial'}, {'breezy_snapshot': final})
    if verdict['status'] != 'true':
        raise FixtureError('breezy_prepared_private_check_failed')
    manifest['baseline_snapshot'] = baseline
    write_json(path, manifest); write_json(worker.output / 'final-snapshot.json', final)
    worker.report.update(fixture_manifest=str(path), persisted_check=verdict, final_state=state)
    return captured
