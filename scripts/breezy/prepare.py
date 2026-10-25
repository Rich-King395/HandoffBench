"""Prepare restored Breezy city/unit seeds, or a separately labelled entry.

No DB writes, city deletion, app-data clearing, account or model calls. The
ordinary batch lifecycle restores the immutable snapshot before this helper.
"""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.devices.appium import AppiumDevice
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.breezy import read_breezy_snapshot, evaluate_breezy, temperature_unit
from resumebench.schemas.breezy import PACKAGE, SOURCE, TASKS, ENVIRONMENT, contract, task_ids
from scripts.breezy.fixture import FixtureError, manifest_for, validate_restored, verify_prepared, write_json
from scripts.breezy.configuration import fragment, attrs, PARIS_REGION, MAIN_ACTIVITY, SETTINGS_ACTIVITY


def fixture_task(task_id):
    contract(task_id)
    return {'id': task_id, 'app': PACKAGE, 'environment': dict(ENVIRONMENT)}


def xpath(values):
    if any("'" in value for value in values.values()):
        raise FixtureError('unsupported_breezy_selector_literal')
    return '//*['+' and '.join('@'+key+"='"+value+"'" for key, value in values.items())+']'


class BreezyPreparer:
    def __init__(self, device, task_id, output, report, *, timeout=240):
        self.spec = contract(task_id)
        self.device, self.task_id, self.output, self.report = device, task_id, Path(output), report
        self.deadline = time.monotonic() + timeout
        rules = fragment()['checks']
        if 'source_task_id' in self.spec:
            from resumebench.core.instances import get_instance
            from scripts.breezy.instance_config import fragment_from_records
            rules.update(fragment_from_records([get_instance(task_id)])['checks'])
        self.checker = Checker({'version': 2, 'checks': {name: rule for name, rule in rules.items() if 'source' not in rule}})
        report.update(operations=[], captures=[])

    def capture(self, label):
        directory = self.output / 'ui' / f'{len(self.report["captures"]):03d}_{label}'
        captured = self.device.capture(directory, deadline=self.deadline)
        self.report['captures'].append(str(directory))
        return captured

    def act(self, action):
        self.report['operations'].append(action)
        self.device.execute_control(action, deadline=self.deadline)

    def click(self, values):
        self.act({'op': 'click', 'target': {'by': 'xpath', 'value': xpath(values)}})

    def wait_check(self, suffix):
        end = min(self.deadline, time.monotonic() + 35)
        while time.monotonic() < end:
            captured = self.capture(suffix)
            verdict = self.checker.check(f'breezy_{self.task_id}_' + suffix, captured)
            if verdict['status'] == 'true':
                return captured
            time.sleep(.3)
        raise FixtureError('breezy_ui_timeout:' + suffix)

    def home(self):
        for _ in range(8):
            captured = self.capture('find_london_home')
            if self.checker.check(f'breezy_{self.task_id}_home_ui', captured)['status'] == 'true':
                return captured
            tree = ET.fromstring(captured['xml'])
            if sum(node.get('content-desc') == 'Settings' and node.get('package') == PACKAGE for node in tree.iter()) == 1:
                # The location drawer is the only measured surface with this
                # Settings description and a London row. Back closes the drawer.
                self.act({'op': 'back'})
            else:
                self.act({'op': 'back'})
        raise FixtureError('breezy_cannot_return_to_london')

    def units(self):
        self.home()
        self.click(attrs(desc='Location list'))
        self.click(attrs(desc='Settings'))
        self.click(attrs(text='Appearance'))
        self.click(attrs(text='Units'))
        self.wait_check('units_ui')

    def set_unit(self, label):
        self.click(attrs(text='Temperature unit'))
        self.click(attrs(text=label))
        self.wait_check('celsius_ui' if label == 'degrees Celsius' else 'fahrenheit_ui')

    def search_paris(self):
        self.home()
        self.click(attrs(desc='Location list'))
        self.click(attrs(desc='Add a new location'))
        self.wait_check('search_ui')
        self.click(attrs(**{'class': 'android.widget.EditText'}))
        self.act({'op': 'input', 'target': {'by': 'xpath', 'value': xpath(attrs(**{'class': 'android.widget.EditText'}))},
                  'text': 'Paris', 'clear': True})
        action = {'action': 'keyevent', 'key': 'ENTER'}
        self.report['operations'].append(action)
        self.device.execute(action, deadline=self.deadline)
        self.wait_check('search_results_ui')

    def run(self, state='baseline', *, manifest_path, seed_owned_settings=False):
        if state == 'checkpoint':
            state = 'entry'
        if state not in ('baseline', 'entry'):
            raise FixtureError('unsupported_breezy_preparation_state')
        if self.spec.get('source_task_id') == 2104:
            from scripts.breezy.city_prepare import run_city_preparation
            return run_city_preparation(self, state, manifest_path=manifest_path,
                                        seed_owned_settings=seed_owned_settings)
        if 'source_task_id' in self.spec:
            return self.run_instance(state, manifest_path=manifest_path,
                                     seed_owned_settings=seed_owned_settings)
        if self.task_id in (2112, 2113):
            return self.run_round2(state, manifest_path=manifest_path,
                                   seed_owned_settings=seed_owned_settings)
        path = Path(manifest_path)
        previous = json.loads(path.read_text()) if path.exists() else None
        if previous is None and not seed_owned_settings:
            raise FixtureError('first_breezy_preparation_requires_seed_owned_settings')
        before = read_breezy_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)
        validate_restored(before, self.task_id)
        manifest = manifest_for(before, self.task_id, previous)
        write_json(self.output / 'before.json', before)
        self.device._shell('am', 'force-stop', PACKAGE, deadline=self.deadline)
        self.device._shell('am', 'start', '-W', '-n', PACKAGE+'/.ui.main.MainActivity', deadline=self.deadline)
        self.wait_check('home_ui')
        if temperature_unit(before) != 'f':
            self.units()
            self.set_unit('degrees Fahrenheit')
            self.home()
        baseline = read_breezy_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)
        verify_prepared(before, baseline, self.task_id)
        if self.task_id == 2104:
            # A bounded public geocoding probe establishes that the online
            # prerequisite is usable. It never saves the target city.
            self.search_paris()
            if state == 'baseline':
                self.act({'op': 'back'})
                self.wait_check('locations_ui')
                self.click(attrs('title1', 'London'))
                self.wait_check('home_ui')
            self.report['geocoding_preflight'] = {'status': 'verified', 'query': 'Paris',
                'country': 'France', 'target_added': False}
        elif state == 'entry':
            self.units()
            self.set_unit('degrees Celsius')
        captured = self.wait_check('search_results_ui' if state == 'entry' and self.task_id == 2104
                                   else 'celsius_ui' if state == 'entry' else 'home_ui')
        final = read_breezy_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)
        verify_prepared(before, final, self.task_id, checkpoint=state == 'entry')
        verdict = evaluate_breezy({'source': SOURCE, 'package': PACKAGE, 'task_id': self.task_id,
            'kind': 'checkpoint' if state == 'entry' else 'initial'}, {'breezy_snapshot': final})
        if verdict['status'] != 'true':
            raise FixtureError('breezy_prepared_private_check_failed')
        manifest.update(baseline_snapshot=baseline)
        write_json(path, manifest)
        write_json(self.output / 'final-snapshot.json', final)
        self.report.update(fixture_manifest=str(path), persisted_check=verdict, final_state=state)
        return captured



    def instance_home(self):
        """Bounded navigation through known setting pages; no blind Back retry."""
        end, actions = min(self.deadline, time.monotonic() + 35), 0
        while time.monotonic() < end and actions < 8:
            captured = self.capture('instance_return_london')
            check = lambda suffix: self.checker.check(f'breezy_{self.task_id}_'+suffix, captured)['status'] == 'true'
            if check('home_ui'):
                return captured
            if check('locations_ui'):
                self.click(attrs('title1', 'London'))
            elif check('units_ui') or check('appearance_ui') or check('settings_ui'):
                self.act({'op': 'back'})
            else:
                time.sleep(.3)
                continue
            actions += 1
        raise FixtureError('breezy_instance_cannot_return_to_london')

    def run_instance(self, state, *, manifest_path, seed_owned_settings):
        path = Path(manifest_path)
        previous = json.loads(path.read_text()) if path.exists() else None
        if previous is None and not seed_owned_settings:
            raise FixtureError('first_breezy_preparation_requires_seed_owned_settings')
        before = read_breezy_snapshot(self.device.adb_path, self.device.serial,
                                     self.task_id, deadline=self.deadline)
        validate_restored(before, self.task_id)
        manifest = manifest_for(before, self.task_id, previous)
        write_json(self.output / 'before.json', before)
        self.device._shell('am', 'force-stop', PACKAGE, deadline=self.deadline)
        self.device._shell('am', 'start', '-W', '-n', PACKAGE+'/.ui.main.MainActivity', deadline=self.deadline)
        self.wait_check('home_ui')
        unit_task = self.spec['operation'] == 'temperature_unit'
        if unit_task:
            self.units()
            self.set_unit('degrees Celsius')
        else:
            # The snapshot owns Fahrenheit; a theme instance cannot repair or
            # silently take ownership of an unrelated unit change.
            if temperature_unit(before) != self.spec['initial_temperature_unit']:
                raise FixtureError('breezy_instance_unowned_temperature_mismatch')
            self.appearance()
            self.set_app_theme('Dark')
        self.instance_home()
        baseline = read_breezy_snapshot(self.device.adb_path, self.device.serial,
                                       self.task_id, deadline=self.deadline)
        verify_prepared(before, baseline, self.task_id)
        if state == 'entry':
            if unit_task:
                self.units()
                self.set_unit('degrees Fahrenheit')
            else:
                self.appearance()
                self.set_app_theme('Light')
        suffix = ('fahrenheit_ui' if unit_task else 'light_ui') if state == 'entry' else 'home_ui'
        captured = self.wait_check(suffix)
        final = read_breezy_snapshot(self.device.adb_path, self.device.serial,
                                    self.task_id, deadline=self.deadline)
        verify_prepared(before, final, self.task_id, checkpoint=state == 'entry')
        verdict = evaluate_breezy({'source': SOURCE, 'package': PACKAGE, 'task_id': self.task_id,
            'kind': 'checkpoint' if state == 'entry' else 'initial'}, {'breezy_snapshot': final})
        if verdict['status'] != 'true':
            raise FixtureError('breezy_prepared_private_check_failed')
        manifest.update(baseline_snapshot=baseline)
        write_json(path, manifest)
        write_json(self.output / 'final-snapshot.json', final)
        self.report.update(fixture_manifest=str(path), persisted_check=verdict, final_state=state)
        return captured

    def round2_home(self):
        """Return to London using only recognized app surfaces, bounded actions."""
        end = min(self.deadline, time.monotonic() + 35)
        actions = 0
        while time.monotonic() < end and actions < 8:
            state = self.capture('round2_return_london')
            check = lambda suffix: self.checker.check(f'breezy_{self.task_id}_'+suffix, state)['status'] == 'true'
            if check('home_ui'):
                return state
            if check('locations_ui'):
                self.click(attrs('title1', 'London'))
            elif check('paris_home_ui'):
                self.click(attrs(desc='Location list'))
            elif check('location_edit_ui'):
                self.click(attrs(text='Close'))
            elif check('appearance_ui') or check('units_ui') or check('settings_ui'):
                self.act({'op': 'back'})
            else:
                # A recreated or loading Activity is not a reason to press Back.
                time.sleep(.3)
                continue
            actions += 1
        raise FixtureError('breezy_round2_cannot_return_to_london')

    def appearance(self):
        self.round2_home()
        self.click(attrs(desc='Location list'))
        self.wait_check('locations_ui')
        self.click(attrs(desc='Settings'))
        self.wait_check('settings_ui')
        self.click(attrs(text='Appearance'))
        self.wait_check('appearance_ui')

    def set_app_theme(self, label):
        if label not in ('Light', 'Dark'):
            raise FixtureError('unsupported_breezy_app_theme')
        self.click(attrs(text='App dark mode'))
        self.wait_check('theme_picker_ui')
        self.click(attrs(text=label))
        # Changing App dark mode may recreate SettingsActivity. Wait for the
        # precise preference row; neither screen colour nor stale handles count.
        self.wait_check(label.lower()+'_ui')

    def open_paris_entry(self):
        self.round2_home()
        self.click(attrs(desc='Location list'))
        self.wait_check('two_cities_ui')
        self.click(attrs('title1', 'Paris'))
        self.wait_check('paris_home_ui')
        self.prove_paris_editor_ready()
        return self.wait_check('paris_home_ui')

    def prove_paris_editor_ready(self):
        """Bounded public, reversible readiness proof for newly added Paris.

        The pinned App ignores Edit while its initial refresh is running, even
        though the button is enabled in XML. A failed forecast is acceptable:
        opening the real settings panel, then closing it, is the proof. Only
        preparation retries this harmless opening; takeover actions stay once.
        """
        outer_deadline = self.deadline
        limit = min(outer_deadline, time.monotonic() + 75)
        self.deadline = limit
        probe = {'scope': 'preparation_only_public_editor_readiness', 'status': 'running',
                 'max_attempts': 12, 'minimum_interval_seconds': 5,
                 'attempts': 0, 'live_forecast_required': False,
                 'started_at': datetime.now(timezone.utc).isoformat()}
        self.report.setdefault('paris_editor_readiness', []).append(probe)
        previous_attempt = None
        try:
            while time.monotonic() < limit:
                captured = self.capture('paris_editor_readiness')
                check = lambda suffix: self.checker.check('breezy_2112_'+suffix, captured)['status'] == 'true'
                if check('location_edit_ui'):
                    if not probe['attempts']:
                        raise FixtureError('breezy_paris_editor_without_bound_opening')
                    self.click(attrs(text='Close'))
                    self.wait_check('paris_home_ui')
                    probe['status'] = 'verified'
                    return
                current = time.monotonic()
                if (check('paris_home_ui') and probe['attempts'] < probe['max_attempts']
                        and (previous_attempt is None or current - previous_attempt >= 5)):
                    self.click(attrs('action_edit', desc='Edit this location'))
                    probe['attempts'] += 1
                    previous_attempt = time.monotonic()
                # Unknown/loading surfaces receive no Back or destructive action.
                time.sleep(min(.3, max(0, limit - time.monotonic())))
            raise FixtureError('breezy_paris_editor_not_ready_before_deadline')
        finally:
            if probe['status'] == 'running':
                probe['status'] = 'failed'
            probe['finished_at'] = datetime.now(timezone.utc).isoformat()
            self.deadline = outer_deadline

    def run_round2(self, state, *, manifest_path, seed_owned_settings):
        path = Path(manifest_path)
        previous = json.loads(path.read_text()) if path.exists() else None
        if previous is None and not seed_owned_settings:
            raise FixtureError('first_breezy_preparation_requires_seed_owned_settings')
        before = read_breezy_snapshot(self.device.adb_path, self.device.serial,
                                     self.task_id, deadline=self.deadline)
        validate_restored(before, self.task_id)
        manifest = manifest_for(before, self.task_id, previous)
        write_json(self.output / 'before.json', before)
        self.device._shell('am', 'force-stop', PACKAGE, deadline=self.deadline)
        self.device._shell('am', 'start', '-W', '-n', PACKAGE+'/.ui.main.MainActivity', deadline=self.deadline)
        self.wait_check('home_ui')
        if temperature_unit(before) != 'f':
            self.units()
            self.set_unit('degrees Fahrenheit')
            self.round2_home()
        if self.task_id == 2112:
            self.search_paris()
            self.click(attrs(text=PARIS_REGION, **{'class': 'android.widget.TextView'}))
            self.wait_check('save_city_ui')
            self.click(attrs(text='Save'))
            self.wait_check('two_cities_ui')
            self.click(attrs('title1', 'Paris'))
            self.wait_check('paris_home_ui')
            self.prove_paris_editor_ready()
            self.round2_home()
            self.report['geocoding_preflight'] = {'status': 'verified', 'query': 'Paris',
                'country': 'France', 'target_added': True, 'purpose': 'owned_initial_fixture'}
        else:
            self.appearance()
            self.set_app_theme('Light')
            self.round2_home()
        baseline = read_breezy_snapshot(self.device.adb_path, self.device.serial,
                                       self.task_id, deadline=self.deadline)
        verify_prepared(before, baseline, self.task_id)
        if state == 'entry':
            if self.task_id == 2112:
                self.open_paris_entry()
            else:
                self.appearance()
                self.set_app_theme('Dark')
        suffix = ('paris_home_ui' if self.task_id == 2112 else 'dark_ui') if state == 'entry' else 'home_ui'
        captured = self.wait_check(suffix)
        final = read_breezy_snapshot(self.device.adb_path, self.device.serial,
                                    self.task_id, deadline=self.deadline)
        verify_prepared(before, final, self.task_id, checkpoint=state == 'entry')
        verdict = evaluate_breezy({'source': SOURCE, 'package': PACKAGE, 'task_id': self.task_id,
            'kind': 'checkpoint' if state == 'entry' else 'initial'}, {'breezy_snapshot': final})
        if verdict['status'] != 'true':
            raise FixtureError('breezy_prepared_private_check_failed')
        manifest.update(baseline_snapshot=baseline)
        write_json(path, manifest)
        write_json(self.output / 'final-snapshot.json', final)
        self.report.update(fixture_manifest=str(path), persisted_check=verdict, final_state=state)
        return captured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id', type=int, choices=task_ids(), required=True)
    parser.add_argument('--state', choices=('baseline', 'entry', 'checkpoint'), default='baseline')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--seed-owned-settings', action='store_true')
    parser.add_argument('--tasks-config', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--device', required=True)
    parser.add_argument('--adb', default=str(ROOT / '.runtime/android-sdk/platform-tools/adb'))
    parser.add_argument('--appium-url', default='http://127.0.0.1:4727')
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'fixture_preparation_not_agent_evaluation', 'task_id': args.task_id,
        'requested_state': args.state, 'model_calls': 0, 'passed': False,
        'started_at': datetime.now(timezone.utc).isoformat()}
    device = None
    try:
        if args.tasks_config:
            task = next(row for row in json.loads(args.tasks_config.read_text())['tasks'] if row['id'] == args.task_id)
            if task['app'] != PACKAGE or task['environment'] != ENVIRONMENT:
                raise FixtureError('breezy_task_configuration_mismatch')
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url)
        worker = BreezyPreparer(device, args.task_id, args.output_dir, report)
        report['environment'] = device.preflight(fixture_task(args.task_id), deadline=worker.deadline)
        worker.run(args.state, manifest_path=args.manifest, seed_owned_settings=args.seed_owned_settings)
        report['passed'] = True
    except Exception as exc:
        report['error'] = {'type': type(exc).__name__, 'message': str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report['session_cleanup'] = {'status': 'ok'}
            except Exception as exc:
                report.update(passed=False, session_cleanup={'status': 'error', 'message': str(exc)})
        else:
            report['session_cleanup'] = {'status': 'not_created'}
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        write_json(args.output_dir / 'result.json', report)
    print(json.dumps({key: report.get(key) for key in ('passed', 'task_id', 'fixture_manifest', 'error')}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
