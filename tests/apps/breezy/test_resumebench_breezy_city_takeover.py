"""City identity, real rollback, private authorization and preparation ownership."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from resumebench.schemas.breezy import contract, contract_sha256, validate_record
from resumebench.evaluation.apps.breezy import evaluate_breezy, BreezyEvidenceError
from resumebench.evaluation.apps.breezy_takeover import theme_effect
from resumebench.core.config import load_suite
from resumebench.core.user_effects import validate_user_effects, UserEffectConfigError
from resumebench.evaluation.checks import Checker
from resumebench.paths import CONFIG_DIR
from resumebench.agents.reference import validate_plan
from scripts.breezy.configuration import fragment
from scripts.breezy.instance_config import fragment_from_records, reference_plan_from_record
from scripts.breezy.fixture import manifest_for, verify_prepared, FixtureError
from scripts.breezy.prepare import BreezyPreparer
from tests.apps.breezy.test_resumebench_breezy import initial, city

RECORDS = json.loads((Path(__file__).parent/'fixtures/takeover-seven-records.json').read_text())


def start(tid=2217):
    value = initial(tid)
    value['parameters_sha256'] = contract(tid)['parameters_sha256']
    value['preferences']['dark_mode'] = {'type': 'string', 'value': 'light'}
    return value


def added(before):
    value = deepcopy(before)
    value['tables']['locations'].append(city(contract(before['task_id'])['target_city'], order=2))
    value['tables']['locations'].sort(key=lambda r: r['formatted_id'])
    return value


def verdict(now, before=None, kind='goal', effects=None):
    state = {'breezy_snapshot': now}
    if before is not None: state['initial_breezy_snapshot'] = before
    if effects is not None: state['active_user_effects'] = effects
    return evaluate_breezy({'source': 'android_breezy', 'package': 'org.breezyweather',
                            'task_id': now['task_id'], 'kind': kind}, state)['status']


class CityTakeoverTests(unittest.TestCase):
    def test_registered_city_contracts_and_generated_configs_match(self):
        old = fragment(); result = fragment_from_records(RECORDS)
        self.assertEqual(fragment(), old)
        self.assertEqual(len(result['tasks']), 7)
        for record in RECORDS:
            spec = contract(record['task_id'])
            self.assertEqual(spec['source_task_id'], 2104)
            self.assertEqual(spec['target_city'], record['parameters']['target_city'])
        self.assertEqual([r['parameters']['target_city']['city'] for r in RECORDS],
                         ['Rome', 'Berlin', 'Madrid', 'Vienna', 'Lisbon', 'Amsterdam', 'Prague'])

    def test_parameters_fail_closed_for_missing_identity_bad_coordinates_and_variant(self):
        for change in ('missing', 'coordinates', 'variant', 'extra', 'scenario', 'region', 'unit'):
            r = deepcopy(RECORDS[0]); p = r['parameters']
            if change == 'missing': p['target_city'].pop('country_code')
            elif change == 'coordinates': p['target_city']['latitude'] = float('nan')
            elif change == 'variant': p['takeover_variant'] = 'completion'
            elif change == 'extra': p['unknown'] = True
            elif change == 'scenario': p['proposed_scenario_id'] += '_wrong'
            elif change == 'region': p['search_region'] = 'United States, Georgia'
            else: p['initial_temperature_unit'] = 'c'
            with self.assertRaises(ValueError, msg=change): validate_record(r)

    def test_rollback_requires_saved_progress_and_actual_removal(self):
        for tid in range(2217, 2221):
            before = start(tid); saved = added(before)
            self.assertEqual(verdict(before, kind='initial'), 'true')
            self.assertEqual(verdict(before, before), 'false')
            self.assertEqual(verdict(before, kind='checkpoint'), 'false')
            self.assertEqual(verdict(saved, before, 'checkpoint'), 'true')
            self.assertEqual(verdict(saved, kind='checkpoint'), 'true')
            self.assertEqual(verdict(saved, before, 'handoff'), 'false')
            self.assertEqual(verdict(before, saved, 'handoff'), 'true')
            self.assertEqual(verdict(saved, saved), 'true')
            self.assertEqual(verdict(saved, before), 'true')

    def test_wrong_country_coordinates_or_id_never_match(self):
        before = start()
        for key, value in [('country_code', 'US'), ('city_id', '1'), ('longitude', 0.0), ('timezone', 'UTC')]:
            now = added(before)
            next(r for r in now['tables']['locations'] if r['city'] == 'Rome')[key] = value
            self.assertEqual(verdict(now, before), 'false', key)

    def test_extra_city_duplicate_target_and_protected_city_changes_fail(self):
        before = start()
        for variant in ('extra', 'duplicate', 'source', 'parameter', 'preference'):
            now = added(before)
            if variant in ('extra', 'duplicate'):
                identity = deepcopy(contract(2217)['target_city'])
                if variant == 'extra': identity.update(city='Other', city_id='99')
                now['tables']['locations'].append(city(identity, order=3, source='other'))
                now['tables']['locations'].sort(key=lambda r:r['formatted_id'])
            elif variant == 'source': next(r for r in now['tables']['locations'] if r['city']=='London')['weather_source']='other'
            elif variant == 'parameter': now['tables']['location_parameters'][0]['value']='wrong'
            else: now['preferences']['wind_speed_unit']={'type':'string','value':'mph'}
            self.assertEqual(verdict(now, before), 'false', variant)

    def test_only_synthetic_parameter_ids_may_change(self):
        before = start(); now = added(before)
        now['tables']['location_parameters'][0]['_id'] += 100
        self.assertEqual(verdict(now, before), 'true')
        now['tables']['location_parameters'][0]['source'] = 'other'
        self.assertEqual(verdict(now, before), 'false')

    def test_additional_theme_needs_exact_valid_effect_on_goal(self):
        for tid in range(2221, 2224):
            before = start(tid); dark = deepcopy(before); dark['preferences']['dark_mode']['value']='dark'
            effect = theme_effect(contract(tid))
            self.assertEqual(verdict(before, kind='checkpoint'), 'true')
            self.assertEqual(verdict(before, before, 'handoff'), 'false')
            self.assertEqual(verdict(dark, before, 'handoff'), 'true')
            self.assertEqual(verdict(added(before), before), 'true')
            self.assertEqual(verdict(added(dark), before), 'false')
            self.assertEqual(verdict(added(dark), before, effects=effect), 'true')
            self.assertEqual(verdict(added(before), before, effects=effect), 'false')
            wrong = deepcopy(effect); next(iter(wrong.values()))['value'] = 'system'
            with self.assertRaises(BreezyEvidenceError): verdict(added(dark), before, effects=wrong)
            dark['preferences']['temperature_unit']['value']='c'
            self.assertEqual(verdict(dark, before, 'handoff'), 'false')

    def test_rollback_cannot_receive_theme_authorization(self):
        before = start()
        with self.assertRaises(BreezyEvidenceError):
            verdict(added(before), before, effects=theme_effect(contract(2221)))

    def test_cross_task_and_parameter_hash_evidence_rejected(self):
        before = start(); now = added(before)
        with self.assertRaises(BreezyEvidenceError): verdict(now, start(2218))
        now['parameters_sha256']='bad'
        with self.assertRaises(BreezyEvidenceError): verdict(now, before)

    def test_ownership_and_preparation_protect_every_unowned_setting(self):
        for tid in (2217, 2221):
            before = start(tid); manifest = manifest_for(before, tid)
            self.assertTrue(verify_prepared(before, before, tid))
            self.assertTrue(verify_prepared(before, added(before) if tid==2217 else before, tid, checkpoint=True))
            for field in ('contract_sha256', 'parameters_sha256', 'owned', 'initial_contract'):
                bad = deepcopy(manifest); bad.pop(field)
                with self.assertRaises(FixtureError): manifest_for(before, tid, bad)
            with self.assertRaises(FixtureError): manifest_for(added(before), tid)
            wrong = deepcopy(before); wrong['preferences']['temperature_unit']['value']='c'
            with self.assertRaises(FixtureError): manifest_for(wrong, tid)
            wrong = deepcopy(before); wrong['preferences']['unrelated']={'type':'boolean','value':True}
            with self.assertRaises(FixtureError): verify_prepared(before, wrong, tid)

    def test_references_two_modes_short_prefix_and_shared_budget(self):
        for record in RECORDS:
            for mode in ('no_takeover', 'takeover'):
                plan = reference_plan_from_record(record, mode); validate_plan(plan)
                self.assertEqual(len(plan['steps']), 7 if mode=='no_takeover' else 13 if record['task_id']<2221 else 11)
                if mode == 'takeover' and record['task_id'] < 2221:
                    enter = next(s for s in plan['steps'] if s['name'] == 'resume_search')
                    self.assertEqual(enter['action']['wait_seconds'], 15)
                self.assertEqual(plan['steps'][-1]['action']['action'], 'done')
                self.assertFalse(any(s['action']['action']=='done' for s in plan['steps'][:-1]))

    def test_user_effect_binding_rejects_unrelated_task_flow_or_resume(self):
        data = fragment_from_records([RECORDS[4]])
        task = data['tasks'][0]; scenario = data['scenarios']['scenarios'][0]; flow = data['flows'][scenario['id']]
        checker = Checker({'version':11,'checks':data['checks']})
        expected = theme_effect(contract(task['id']))
        self.assertEqual(validate_user_effects(scenario,task,flow,checker),expected)
        for variant in ('field', 'evidence', 'resume', 'kind', 'ui'):
            s,t,f,c = deepcopy(scenario),deepcopy(task),deepcopy(flow),deepcopy(data['checks'])
            if variant=='field':next(iter(s['user_effects'].values()))['field']='temperature_unit'
            elif variant=='evidence':next(iter(s['user_effects'].values()))['evidence_check']=f['before_check']
            elif variant=='resume':s['resume_checks']=[f['after_check']]
            elif variant=='kind':c[f['after_check']]['kind']='goal'
            else:c[c[f['after_check']]['ui_check']]['conditions']=[{'name':'unrelated','equals':{'text':'Paris'}}]
            with self.assertRaises(UserEffectConfigError,msg=variant):validate_user_effects(s,t,f,Checker({'version':11,'checks':c}))

    def test_suite_and_lifecycle_bind_all_new_ids(self):
        from resumebench.batch.lifecycle_apps import build_stage, helper_path
        suite=load_suite(CONFIG_DIR/'tasks.json', mode='takeover',scenario_id=RECORDS[0]['scenario_id'],include_all_scenarios=True)
        for r in RECORDS:
            tid=r['task_id']
            self.assertTrue(any(t['id']==tid for t in suite['tasks']))
            argv=build_stage(tid,'prepare',state='baseline',initialize=True,output='/tmp/test',python='python')
            self.assertEqual(str(helper_path(tid)), str(CONFIG_DIR.parents[1]/'scripts/breezy/prepare.py'))
            self.assertIn(str(tid), argv['argv'])

    def test_city_home_requires_london_and_closed_drawer_not_live_temperature(self):
        import xml.etree.ElementTree as ET
        from tests.apps.breezy.test_resumebench_breezy_configuration import screen
        state = screen('london-weather'); tree = ET.fromstring(state['xml'])
        for parent in tree.iter():
            for node in list(parent):
                if node.get('resource-id','').endswith('container_main_header_temperature_unit'):
                    parent.remove(node)
        state['xml'] = ET.tostring(tree,encoding='unicode')
        data = fragment_from_records([RECORDS[0]])
        checker = Checker({'version':11,'checks':data['checks']})
        self.assertEqual(checker.check('breezy_2217_home_ui',state)['status'],'true')
        self.assertEqual(Checker({'version':11,'checks':fragment()['checks']}).check('breezy_2104_home_ui',state)['status'],'false')
        wrong_unit = start(); wrong_unit['preferences']['temperature_unit']['value']='c'
        self.assertEqual(verdict(wrong_unit,kind='initial'),'false')
        ET.SubElement(tree,'node',{'package':'org.breezyweather','text':'Locations'})
        state['xml'] = ET.tostring(tree,encoding='unicode')
        self.assertEqual(checker.check('breezy_2217_home_ui',state)['status'],'false')

    def test_save_dialog_belongs_to_search_activity(self):
        from tests.apps.breezy.test_resumebench_breezy_round2_configuration import screen
        from scripts.breezy.configuration import SEARCH_ACTIVITY, MAIN_ACTIVITY
        checker = Checker({'version':11,'checks':fragment_from_records([RECORDS[0]])['checks']})
        state = screen('save-city-dialog',SEARCH_ACTIVITY)
        self.assertEqual(checker.check('breezy_2217_save_city_ui',state)['status'],'true')
        state['activity'] = [MAIN_ACTIVITY]
        self.assertEqual(checker.check('breezy_2217_save_city_ui',state)['status'],'false')

    def test_search_focuses_the_public_field_before_input_and_enter(self):
        from scripts.breezy.city_prepare import search_city
        from scripts.breezy.configuration import attrs
        worker = MagicMock()
        worker.spec = contract(2217)
        worker.device.TEXT_FOCUS_SECONDS = .5
        worker.deadline = 100
        search_city(worker)
        calls = worker.mock_calls
        focus = next(i for i,c in enumerate(calls) if c[0]=='click' and c.args==(attrs(**{'class':'android.widget.EditText'}),))
        text = next(i for i,c in enumerate(calls) if c[0]=='act' and c.args[0].get('op')=='input')
        enter = next(i for i,c in enumerate(calls) if c[0]=='device.execute')
        settle = next(i for i,c in enumerate(calls) if c[0]=='device._wait')
        self.assertLess(focus,text); self.assertLess(text,settle); self.assertLess(settle,enter)
        self.assertEqual(calls[settle].args,(.5,100))
        self.assertEqual(calls[text].args[0]['text'],'Rome')

    def test_prepare_baseline_probes_without_saving_and_entry_saves_only_rollback(self):
        for tid in (2217,2221):
            for state in ('baseline','entry'):
                before=start(tid); final=added(before) if tid==2217 and state=='entry' else before
                with tempfile.TemporaryDirectory() as directory:
                    worker=BreezyPreparer(MagicMock(adb_path='adb',serial='test'),tid,directory,{})
                    for name in ('wait_check','appearance','set_app_theme','instance_home','click','act'):
                        setattr(worker,name,MagicMock(return_value={}))
                    with patch('scripts.breezy.city_prepare.read_breezy_snapshot',side_effect=[before,before,final]), \
                            patch('scripts.breezy.city_prepare.search_city',return_value={}) as search, \
                            patch('scripts.breezy.city_prepare.open_ready_editor',return_value={}) as editor:
                        worker.run(state,manifest_path=Path(directory)/'manifest.json',seed_owned_settings=True)
                    search.assert_called_once()
                    self.assertEqual(editor.call_count,int(tid==2217 and state=='entry'))
                    self.assertEqual(worker.set_app_theme.call_count,int(tid==2221))
                    self.assertFalse(any(call.args[0].get('op') in ('delete','clear') for call in worker.act.call_args_list))


if __name__ == '__main__':unittest.main()
