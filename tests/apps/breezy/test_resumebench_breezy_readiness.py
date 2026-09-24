"""Preparation-only readiness must prove Edit opens, not assume weather loaded."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from resumebench.devices.appium import normalize_source
from scripts.breezy.configuration import MAIN_ACTIVITY, SEARCH_ACTIVITY
from scripts.breezy.prepare import BreezyPreparer, FixtureError

FIXTURES = Path(__file__).parent / 'fixtures'


def state(name):
    return {'xml': normalize_source((FIXTURES/(name+'.xml')).read_text()), 'activity': [MAIN_ACTIVITY]}


class Clock:
    def __init__(self): self.now = 0
    def monotonic(self): return self.now
    def sleep(self, duration): self.now += duration


class Device:
    def __init__(self, clock, *, open_at=1, wrong_city=False, already_dialog=False):
        self.clock, self.open_at, self.wrong_city = clock, open_at, wrong_city
        self.dialog, self.edits, self.actions, self.deadlines = already_dialog, 0, [], []
    def capture(self, directory, *, deadline):
        self.deadlines.append(deadline)
        return state('location-edit' if self.dialog else 'city-handoff' if self.wrong_city
                     else 'paris-home-before-refresh')
    def execute_control(self, action, *, deadline):
        self.actions.append((self.clock.now, action))
        selector = action['target']['value']
        if 'action_edit' in selector:
            self.edits += 1
            if self.open_at is not None and self.edits >= self.open_at: self.dialog = True
        elif "@text='Close'" in selector:
            self.dialog = False
        else:
            raise AssertionError('Unexpected or destructive readiness operation')
        return {'success': True}


class BreezyReadinessTests(unittest.TestCase):
    def run_probe(self, *, timeout=240, **kwargs):
        clock = Clock();device = Device(clock, **kwargs);report = {}
        with tempfile.TemporaryDirectory() as directory:
            with patch('scripts.breezy.prepare.time.monotonic', clock.monotonic), \
                 patch('scripts.breezy.prepare.time.sleep', clock.sleep):
                worker = BreezyPreparer(device, 2112, directory, report, timeout=timeout)
                error = None
                try: worker.prove_paris_editor_ready()
                except FixtureError as exc: error = exc
                self.assertEqual(worker.deadline, timeout)
        return clock, device, report, error

    def test_forecast_unavailable_but_editor_opens_is_ready(self):
        # This real fixture has only Paris toolbar controls, no weather values.
        clock, device, report, error = self.run_probe()
        self.assertIsNone(error)
        self.assertEqual(device.edits, 1)
        self.assertEqual(report['paris_editor_readiness'][0]['status'], 'verified')
        self.assertFalse(device.dialog)
        self.assertEqual(len(device.actions), 2)

    def test_loading_ignored_click_is_retried_only_after_minimum_interval(self):
        clock, device, report, error = self.run_probe(open_at=2)
        self.assertIsNone(error)
        self.assertEqual(device.edits, 2)
        clicks = [when for when, action in device.actions if 'action_edit' in action['target']['value']]
        self.assertGreaterEqual(clicks[1]-clicks[0], 5)
        self.assertTrue(all(deadline == 75 for deadline in device.deadlines))

    def test_permanent_loading_fails_preparation_with_bounded_open_attempts(self):
        clock, device, report, error = self.run_probe(open_at=None)
        self.assertIn('not_ready_before_deadline', str(error))
        self.assertEqual(device.edits, 12)
        self.assertLessEqual(clock.now, 75.001)
        self.assertEqual(report['paris_editor_readiness'][0]['status'], 'failed')
        self.assertFalse(any("@text='Close'" in action['target']['value'] for _, action in device.actions))

    def test_outer_preparation_deadline_is_not_extended(self):
        clock, device, report, error = self.run_probe(open_at=None, timeout=7)
        self.assertIn('not_ready_before_deadline', str(error))
        self.assertEqual(device.edits, 2)
        self.assertLessEqual(clock.now, 7.001)
        self.assertTrue(all(deadline == 7 for deadline in device.deadlines))

    def test_wrong_city_receives_no_edit_or_back_action(self):
        clock, device, report, error = self.run_probe(wrong_city=True)
        self.assertIn('not_ready_before_deadline', str(error))
        self.assertEqual(device.actions, [])
        self.assertEqual(report['paris_editor_readiness'][0]['status'], 'failed')

    def test_unbound_existing_dialog_is_not_readiness_proof(self):
        clock, device, report, error = self.run_probe(already_dialog=True)
        self.assertIn('without_bound_opening', str(error))
        self.assertEqual(device.actions, [])
        self.assertEqual(report['paris_editor_readiness'][0]['status'], 'failed')


class PrepareDevice(Device):
    """Exercise run(entry) navigation, not just the standalone readiness helper."""
    adb_path, serial = 'unused-adb', 'unit-test-device'
    def __init__(self, clock, **kwargs):
        super().__init__(clock, **kwargs)
        self.page, self.saved = 'London', False
    def _shell(self, *args, **kwargs):
        if args[:2] == ('am', 'start'): self.page = 'London'
        return ''
    def capture(self, directory, *, deadline):
        self.deadlines.append(deadline)
        if self.dialog: return state('location-edit')
        name = {'London':'city-handoff', 'Paris':'paris-home-before-refresh',
                'Locations':'two-cities' if self.saved else 'locations',
                'Search':'paris-results', 'Results':'paris-results',
                'SaveDialog':'save-city-dialog'}[self.page]
        result = state(name)
        if self.page in ('Search','Results','SaveDialog'): result['activity'] = [SEARCH_ACTIVITY]
        return result
    def execute(self, action, *, deadline):
        if action == {'action':'keyevent','key':'ENTER'}: self.page = 'Results'
        else: raise AssertionError(action)
    def execute_control(self, action, *, deadline):
        selector = action.get('target',{}).get('value','')
        if 'action_edit' in selector or "@text='Close'" in selector:
            return super().execute_control(action, deadline=deadline)
        self.actions.append((self.clock.now, action))
        if "@content-desc='Location list'" in selector: self.page = 'Locations'
        elif "@content-desc='Add a new location'" in selector: self.page = 'Search'
        elif "@text='Paris'" in selector and ':id/title1' in selector: self.page = 'Paris'
        elif "@text='London'" in selector and ':id/title1' in selector: self.page = 'London'
        elif 'France, Île-de-France Region, Paris Department, Paris' in selector: self.page = 'SaveDialog'
        elif "@text='Save'" in selector: self.page, self.saved = 'Locations', True
        elif 'android.widget.EditText' in selector: pass
        else: raise AssertionError('Unexpected preparation action: '+str(action))
        return {'success':True}


class BreezyEntryPreparationTests(unittest.TestCase):
    def test_complete_entry_preparation_closes_probe_and_hands_back_paris_detail(self):
        from tests.apps.breezy.test_resumebench_breezy_round2 import restored, prepared
        clock = Clock(); device = PrepareDevice(clock, open_at=2); report = {}
        with tempfile.TemporaryDirectory() as directory:
            with patch('scripts.breezy.prepare.time.monotonic', clock.monotonic), \
                 patch('scripts.breezy.prepare.time.sleep', clock.sleep), \
                 patch('scripts.breezy.prepare.read_breezy_snapshot',
                       side_effect=[restored(2112),prepared(2112),prepared(2112)]):
                worker = BreezyPreparer(device,2112,directory,report,timeout=240)
                captured = worker.run('entry', manifest_path=Path(directory)/'ownership.json', seed_owned_settings=True)
                self.assertEqual(worker.checker.check('breezy_2112_paris_home_ui',captured)['status'],'true')
                self.assertEqual(worker.checker.check('breezy_2112_location_edit_ui',captured)['status'],'false')
                self.assertEqual(device.page,'Paris')
                self.assertFalse(device.dialog)
                self.assertEqual([probe['status'] for probe in report['paris_editor_readiness']],['verified','verified'])
                self.assertEqual(report['final_state'],'entry')
                self.assertTrue((Path(directory)/'ownership.json').is_file())

    def test_complete_entry_preparation_stops_when_initial_editor_never_ready(self):
        from tests.apps.breezy.test_resumebench_breezy_round2 import restored
        clock=Clock();device=PrepareDevice(clock,open_at=None);report={}
        with tempfile.TemporaryDirectory() as directory:
            with patch('scripts.breezy.prepare.time.monotonic',clock.monotonic), \
                 patch('scripts.breezy.prepare.time.sleep',clock.sleep), \
                 patch('scripts.breezy.prepare.read_breezy_snapshot',return_value=restored(2112)):
                worker=BreezyPreparer(device,2112,directory,report,timeout=240)
                with self.assertRaisesRegex(FixtureError,'not_ready_before_deadline'):
                    worker.run('entry',manifest_path=Path(directory)/'ownership.json',seed_owned_settings=True)
                self.assertFalse((Path(directory)/'ownership.json').exists())
                self.assertEqual(device.edits,12)
                self.assertNotIn('final_state',report)


if __name__ == '__main__': unittest.main()
