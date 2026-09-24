"""Instance identity, preserved inventories and honest takeover boundaries."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import patch

import yaml

from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance
from resumebench.schemas.antennapod import (
    contract, contract_sha256, operation_task_id, validate_record,
)
from resumebench.evaluation.apps.antennapod import evaluate_antennapod, AntennaPodEvidenceError
from scripts.antennapod.configuration import reference, fragment
from scripts.antennapod.instance_config import build, reference_plan
from scripts.antennapod.fixture import restore_operations, FixtureError
from tests.apps.antennapod.test_resumebench_antennapod_evidence import (
    empty, seeded, favorite, queued, verdict,
)

ROOT=Path(__file__).resolve().parents[3]


class AntennaPodInstanceTests(unittest.TestCase):
    def test_registered_contract_preserves_real_id_and_rejects_unregistered(self):
        for tid,source,target,protected in ((2088,2084,'Morning Walk','Quick Breakfast'),
                                           (2089,2085,'Evening Wind Down','Reading Break')):
            with self.subTest(task=tid):
                spec=contract(tid)
                self.assertEqual(operation_task_id(tid),source)
                self.assertEqual((spec['target_title'],spec['protected_title']),(target,protected))
                self.assertEqual(spec['feed_url'],f'http://127.0.0.1:8765/antennapod/{tid}/feed.xml')
                self.assertEqual(spec['target_guid'],f'resumebench-{tid}-target-v1')
                self.assertNotEqual(spec['target_guid'],contract(source)['target_guid'])
        for value in (True,'2088',299999):
            with self.assertRaises(ValueError):
                contract(value)
        with patch('resumebench.schemas.antennapod.get_instance',return_value=None):
            with self.assertRaises(ValueError):
                contract(2088)

    def test_parameter_contract_rejects_ambiguous_or_unowned_values(self):
        good=get_instance(2088)
        variants=[]
        for key,value in (('target_title',"User's Episode"),('protected_title','Morning Walk'),
                          ('feed_url','http://unowned.invalid/feed'),
                          ('proposed_scenario_id','antennapod_2089_wrong')):
            bad=deepcopy(good);bad['parameters'][key]=value;variants.append(bad)
        bad=deepcopy(good);bad['source_task_id']=2085;variants.append(bad)
        bad=deepcopy(good);bad['app']='unrelated.app';variants.append(bad)
        for bad in variants:
            with self.assertRaises(ValueError):
                validate_record(bad)

    def test_both_initials_are_false_and_goals_keep_objects_and_protection(self):
        for tid,finish in ((2088,favorite),(2089,queued)):
            _,_,initial=seeded(tid)
            self.assertEqual(verdict(initial,initial,'initial'),'true')
            self.assertEqual(verdict(initial,initial),'false')
            done=finish(initial)
            self.assertEqual(verdict(done,initial),'true')
            bad=deepcopy(done);bad['tables']['Favorites']=bad['tables']['Favorites'][1:]
            self.assertEqual(verdict(bad,initial),'false')
            bad=deepcopy(done);bad['tables']['FeedItems'][0]['item_identifier']='different-guid'
            self.assertEqual(verdict(bad,initial),'false')
            bad=deepcopy(done);bad['tables']['FeedMedia'][0]['position']=1
            self.assertEqual(verdict(bad,initial),'false')
            bad=deepcopy(done);bad['playback_after']=[3]
            self.assertEqual(verdict(bad,initial),'false')

    def test_queue_checkpoint_and_handoff_require_real_progress_then_rollback(self):
        _,_,initial=seeded(2089)
        added=queued(initial)
        rule={'source':'android_antennapod','package':'de.danoeh.antennapod','task_id':2089,'kind':'checkpoint'}
        self.assertEqual(evaluate_antennapod(rule,{'antennapod_snapshot':added})['status'],'true')
        self.assertEqual(verdict(added,added,'initial'),'false')
        self.assertEqual(verdict(initial,initial,'checkpoint'),'false')
        # Merely reaching the remaining-queue page is insufficient when SQL
        # still contains the target; the formal boundary must reject it.
        self.assertEqual(verdict(added,initial,'handoff'),'false')
        self.assertEqual(verdict(initial,initial,'handoff'),'true')
        duplicate=deepcopy(added)
        duplicate['tables']['Queue'].append({**duplicate['tables']['Queue'][-1],'id':2})
        self.assertEqual(verdict(duplicate,initial),'false')
        wrong_order=deepcopy(added)
        wrong_order['tables']['Queue']=[{**row,'id':i} for i,row in enumerate(reversed(added['tables']['Queue']))]
        self.assertEqual(verdict(wrong_order,initial),'false')

    def test_wrong_instance_or_missing_private_evidence_is_error(self):
        _,_,initial=seeded(2089)
        bad=queued(initial);bad['status']='error'
        with self.assertRaises(AntennaPodEvidenceError):
            verdict(bad,initial,'handoff')
        _,_,other=seeded(2085)
        with self.assertRaises(AntennaPodEvidenceError):
            verdict(queued(initial),other)
        bad=queued(initial);bad.pop('playback_after')
        with self.assertRaises(AntennaPodEvidenceError):
            verdict(bad,initial)

    def test_instance_manifest_restores_only_owned_data_and_binds_parameters(self):
        for tid,finish in ((2088,favorite),(2089,queued)):
            manifest,_,initial=seeded(tid)
            self.assertEqual(manifest['contract_sha256'],contract_sha256(tid))
            _,restored=restore_operations(finish(initial),manifest)
            self.assertEqual(restored['tables'],initial['tables'])
            _,cleaned=restore_operations(finish(initial),manifest,cleanup=True)
            self.assertEqual(cleaned['tables'],empty(tid)['tables'])
            wrong=deepcopy(manifest);wrong.pop('contract_sha256')
            with self.assertRaises(FixtureError):
                restore_operations(finish(initial),wrong)
            # Even a change of scenario with identical episode identities
            # invalidates the original preparation authority.
            changed=get_instance(tid)
            changed['scenario_id']=changed['parameters']['proposed_scenario_id']=f'antennapod_{tid}_different'
            with patch('resumebench.schemas.antennapod.get_instance',return_value=changed):
                with self.assertRaises(FixtureError):
                    restore_operations(finish(initial),manifest)
        seed_manifest,_,_=seeded(2084)
        _,_,new_initial=seeded(2088)
        with self.assertRaises(FixtureError):
            restore_operations(new_initial,seed_manifest)

    def test_renderer_binds_private_boundaries_to_instance_and_keeps_navigation_public(self):
        base={}
        for name in ('tasks','scenarios','flows','locators','checks','recipes'):
            path=ROOT/'resumebench/configs'/(name+('.json' if name=='tasks' else '.yaml'))
            base[name]=json.loads(path.read_text()) if name=='tasks' else yaml.safe_load(path.read_text())
        result=build(base,[get_instance(2088),get_instance(2089)])
        self.assertEqual({task['id'] for task in result['tasks']},{2088,2089})
        for tid in (2088,2089):
            prefix=f'antennapod_{tid}_'
            scene=next(s for s in result['scenarios']['scenarios'] if s['entry_id']==prefix+'entry')
            flow=result['flows'][scene['flow_id']]
            for key in (flow['before_check'],flow['after_check']):
                check=result['checks'][key]
                self.assertEqual(check['task_id'],tid)
                self.assertIn(check['ui_check'],result['checks'])
            for name,state in flow['states'].items():
                if name not in (flow['initial_state'],'handoff'):
                    self.assertNotIn('source',result['checks'][state['check']])
            if tid==2089:
                self.assertEqual(scene['replay_initial_check'],prefix+'checkpoint')
            else:
                self.assertNotIn('replay_initial_check',scene)
        encoded=json.dumps(result)
        self.assertNotIn('Travel Checklist',encoded)
        self.assertNotIn('Weekend Reading',encoded)

    def test_new_reference_plans_fit_shared_budget_and_original_plans_do_not_change(self):
        for tid in (2088,2089):
            for mode in ('no_takeover','takeover'):
                plan=reference_plan(get_instance(tid),mode)
                self.assertEqual(plan,reference(tid,mode))
                validate_plan(plan)
                self.assertLessEqual(len(plan['steps']),20)
                self.assertEqual(plan['task_id'],tid)
                self.assertIn(contract(tid)['target_title'],json.dumps(plan))
        self.assertEqual(len(fragment()['tasks']),2)
        for tid in (2084,2085):
            for mode in ('no_takeover','takeover'):
                saved=json.loads((ROOT/f'scripts/antennapod/reference/{tid}-{mode}.json').read_text())
                self.assertEqual(reference(tid,mode),saved)


if __name__=='__main__':
    unittest.main()
