"""Prepare Loop seed tasks from the accepted habit/weather baseline."""
from __future__ import annotations
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.devices.appium import AppiumDevice
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.loop import read_loop_snapshot, evaluate_loop
from resumebench.schemas.loop import PACKAGE, SOURCE, TASKS, ENVIRONMENT, contract, task_ids
from scripts.loop.fixture import prepare_fixture, write_json
from scripts.loop.configuration import fragment, PREFIX
from scripts.loop.instance_config import fragment_from_records
from resumebench.core.instances import get_instance


def fixture_task(task_id):
    contract(task_id)
    return {'id': task_id, 'app': PACKAGE, 'environment': dict(ENVIRONMENT)}


class LoopPreparer:
    def __init__(self, device, task_id, output, report, *, timeout=180):
        self.device, self.task_id, self.output, self.report = device, task_id, Path(output), report
        self.spec = contract(task_id)
        self.deadline = time.monotonic() + timeout
        record = get_instance(task_id)
        data = fragment_from_records([record]) if record is not None else fragment()
        self.checker = Checker({'version': 2, 'checks': {name: rule for name, rule in data['checks'].items() if 'source' not in rule}})
        report.update(operations=[], captures=[])

    def capture(self, label):
        directory = self.output / 'ui' / f'{len(self.report["captures"]):03d}_{label}'
        captured = self.device.capture(directory, deadline=self.deadline)
        self.report['captures'].append(str(directory))
        return captured

    def act(self, action):
        self.report['operations'].append(action)
        self.device.execute_control(action, deadline=self.deadline)

    def click(self, xpath):
        self.act({'op': 'click', 'target': {'by': 'xpath', 'value': xpath}})

    def wait_check(self, suffix):
        end = min(self.deadline, time.monotonic() + 30)
        while time.monotonic() < end:
            captured = self.capture(suffix)
            verdict = self.checker.check(f'loop_{self.task_id}_' + suffix, captured)
            if verdict['status'] == 'true':
                return captured
            time.sleep(.3)
        raise RuntimeError('loop_ui_timeout:' + suffix)

    def run(self, state='baseline', *, manifest_path, seed_owned_habits=False):
        if state == 'checkpoint':
            state = 'entry'
        if state not in ('baseline', 'entry'):
            raise ValueError('unsupported_loop_preparation_state')
        self.device._shell('am', 'force-stop', PACKAGE, deadline=self.deadline)
        fixture = prepare_fixture(self.device.adb_path, self.device.serial, self.task_id, self.output / 'fixture',
            manifest_path=manifest_path, seed_owned_habits=seed_owned_habits, deadline=self.deadline)
        self.report.update(fixture_manifest=fixture['fixture_manifest'], fixture=fixture)
        self.device._shell('am', 'start', '-W', '-n', PACKAGE + '/.MainActivity', deadline=self.deadline)
        self.wait_check('initial_ui')
        if state == 'entry':
            if self.spec.get('source_task_id', self.task_id) == 2102:
                self.act({'op': 'click', 'target': {'by': 'id', 'value': PREFIX + 'actionCreateHabit'}})
                self.click(f"//*[@package='{PACKAGE}' and @text='Yes or No']")
                self.act({'op': 'input', 'target': {'by': 'id', 'value': PREFIX + 'nameInput'},
                          'text': self.spec['target']['name'], 'clear': True})
                if self.spec.get('takeover_variant') != 'additional_note':
                    self.act({'op': 'input', 'target': {'by': 'id', 'value': PREFIX + 'questionInput'},
                              'text': self.spec['target']['question'], 'clear': True})
            elif self.spec.get('source_task_id', self.task_id) == 2110:
                self.act({'op': 'long_click', 'target': {'by': 'xpath', 'value':
                    f"//*[@package='{PACKAGE}' and @class='android.widget.TextView' and @text='{self.spec['target']['name']}']"},
                    'duration_ms': 700})
            elif self.spec.get('source_task_id', self.task_id) == 2111:
                self.click(f"//*[@package='{PACKAGE}' and @class='android.widget.TextView' and @text='{self.spec['target']['name']}']")
                self.wait_check('detail_ui')
                self.act({'op': 'click', 'target': {'by': 'accessibility_id', 'value': 'More options'}})
                self.wait_check('detail_menu_ui')
                self.click(f"//*[@package='{PACKAGE}' and @resource-id='{PREFIX}title' and @text='Delete']")
            else:
                self.click(f"//*[@package='{PACKAGE}' and @class='android.widget.TextView' and @text='{self.spec['target']['name']}']")
                self.act({'op': 'click', 'target': {'by': 'id', 'value': PREFIX + 'action_edit_habit'}})
                self.act({'op': 'replace_text', 'target': {'by': 'id', 'value': PREFIX + 'nameInput'},
                          'text': self.spec['target']['new_name']})
            if self.spec.get('source_task_id', self.task_id) in (2102, 2103):
                self.act({'op': 'hide_keyboard'})
        captured = self.wait_check('initial_ui' if state == 'baseline' else 'entry_ui')
        snapshot = read_loop_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)
        verdict = evaluate_loop({'source': SOURCE, 'package': PACKAGE, 'task_id': self.task_id,
                                 'kind': 'initial' if state == 'baseline' else 'checkpoint'}, {'loop_snapshot': snapshot})
        write_json(self.output / 'final-snapshot.json', snapshot)
        self.report.update(persisted_check=verdict, final_state=state)
        if verdict['status'] != 'true':
            raise RuntimeError('loop_prepared_state_failed')
        return captured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id', type=int, choices=task_ids(), required=True)
    parser.add_argument('--state', choices=('baseline', 'entry', 'checkpoint'), default='baseline')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--seed-owned-habits', action='store_true')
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
                raise ValueError('loop_task_configuration_mismatch')
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url)
        worker = LoopPreparer(device, args.task_id, args.output_dir, report)
        report['environment'] = device.preflight(fixture_task(args.task_id), deadline=worker.deadline)
        worker.run(args.state, manifest_path=args.manifest, seed_owned_habits=args.seed_owned_habits)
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
