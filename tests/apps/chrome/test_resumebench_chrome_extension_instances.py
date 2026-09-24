from copy import deepcopy
from contextlib import contextmanager
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from resumebench.schemas import chrome as schema
from resumebench.evaluation.apps import chrome as evidence
from resumebench.core.instances import get_instance
from scripts.chrome.instance_config import build,reference_plan,reference_plan_from_record
from scripts.chrome.extension_config import build as seeds
from scripts.chrome.extension_prepare import seed,validate
from scripts.chrome.prepare import PreparationError,validate_content_assets
from resumebench.agents.reference import validate_plan
from tests.apps.chrome.test_resumebench_chrome_extensions import doc as seed_doc

RECORDS={row['task_id']:row for row in json.loads((Path(__file__).parent/'fixtures/extension-instance-records.json').read_text())}


@contextmanager
def instances():
    with patch.object(schema,'get_instance',side_effect=lambda tid:deepcopy(RECORDS[tid]) if tid in RECORDS else get_instance(tid)):
        yield


def document(tid,stage='initial'):
    row=RECORDS[tid];source=row['source_task_id'];source_spec=schema.task_spec(source);spec=schema.spec_from_record(row)
    d=seed_doc(source,stage)
    def replace(value):
        if isinstance(value,dict):return {k:replace(v) for k,v in value.items()}
        if isinstance(value,list):return [replace(v) for v in value]
        if isinstance(value,str):
            for key in ('target','protected'):
                for field in ('name','url'):value=value.replace(source_spec[key][field],spec[key][field])
            for key in ('new_name','folder_name'):
                if key in spec:value=value.replace(source_spec[key],spec[key])
        return value
    return replace(d)


def snapshot(tid,d):
    spec=schema.task_spec(tid)
    return {'status':'ok','source':schema.SOURCE,'package':schema.PACKAGE,'task_id':tid,
        'source_task_id':spec['source_task_id'],'parameters_sha256':spec['parameters_sha256'],
        'consistency':'two_equal_atomic_json_reads','rows':evidence.parse_bookmarks(json.dumps(d))}


def score(tid,initial,final,kind='goal'):
    return evidence.evaluate_chrome({'source':schema.SOURCE,'package':schema.PACKAGE,'task_id':tid,'kind':kind},
        {'initial_chrome_snapshot':snapshot(tid,initial),'chrome_snapshot':snapshot(tid,final)})['status']


class ChromeExtensionInstanceTests(unittest.TestCase):
    def test_exact_source_specific_parameter_shape(self):
        for tid in RECORDS:
            row=deepcopy(RECORDS[tid]);spec=schema.spec_from_record(row)
            self.assertTrue(spec['extension']);self.assertTrue(spec['instance']);self.assertEqual(spec['task_id'],tid)
            other='folder_name' if tid==2094 else 'new_name'
            bad=deepcopy(row);bad['parameters'][other]='ResumeBench Invalid extra'
            with self.assertRaises(ValueError):schema.spec_from_record(bad)
            required='new_name' if tid==2094 else 'folder_name'
            for value in (None,True,'Mobile bookmarks',row['parameters']['target']['name'],row['parameters']['protected']['name'],"ResumeBench Owner's Notes"):
                bad=deepcopy(row);bad['parameters'][required]=value
                with self.subTest(tid=tid,value=value),self.assertRaises(ValueError):schema.spec_from_record(bad)
            bad=deepcopy(row);del bad['parameters'][required]
            with self.assertRaises(ValueError):schema.spec_from_record(bad)

    def test_fixed_seed_ids_cross_source_cross_task_urls_and_scenarios_rejected(self):
        for tid in RECORDS:
            original=deepcopy(RECORDS[tid])
            for field,value in [('source_task_id',2082),('template_id','chrome.delete_bookmark.v1'),('source_scenario_id','chrome_2091_wrong'),('scenario_id','chrome_2094_wrong')]:
                bad=deepcopy(original);bad[field]=value
                with self.assertRaises(ValueError):schema.spec_from_record(bad)
            bad=deepcopy(original);bad['parameters']['target']['url']=schema.task_spec(original['source_task_id'])['target']['url']
            with self.assertRaises(ValueError):schema.spec_from_record(bad)
        for reserved in (2090,2091,2092,2093):
            bad=deepcopy(RECORDS[2094]);bad['task_id']=reserved
            bad['scenario_id']=bad['scenario_id'].replace('2094',str(reserved));bad['parameters']['proposed_scenario_id']=bad['scenario_id']
            for key in ('target','protected'):bad['parameters'][key]['url']=bad['parameters'][key]['url'].replace('2094',str(reserved))
            with self.assertRaises(ValueError):schema.spec_from_record(bad)

    def test_instances_initial_false_goal_correct_and_old_seed_objects_rejected(self):
        with instances():
            for tid in RECORDS:
                initial,final=document(tid),document(tid,'goal')
                self.assertEqual(score(tid,initial,initial,'initial'),'true');self.assertEqual(score(tid,initial,initial),'false')
                self.assertEqual(score(tid,initial,final),'true');self.assertEqual(score(tid,initial,final,'initial'),'false')
                self.assertEqual(score(tid,initial,seed_doc(RECORDS[tid]['source_task_id'],'goal')),'false')
                validate_content_assets(schema.task_spec(tid))

    def test_same_identity_protection_and_folder_identity_are_required(self):
        with instances():
            for tid in RECORDS:
                initial=document(tid)
                for mutation in ('target_identity','protected','url'):
                    final=document(tid,'goal');children=final['roots']['synced']['children'];target=children[-1] if tid==2094 else children[-1]['children'][0]
                    if mutation=='target_identity':target.update(id='99',guid='00000000-0000-4000-a000-000000000099')
                    elif mutation=='protected':children[0]['name']='Changed protected name'
                    else:target['url']+='?copy'
                    self.assertEqual(score(tid,initial,final),'false')
            final=document(2095,'goal');final['roots']['synced']['children'][-1].update(id='99',guid='00000000-0000-4000-a000-000000000099')
            self.assertEqual(score(2095,document(2095),final),'false')

    def test_replay_checkpoint_binding_and_real_progress_reversal(self):
        with instances():
            initial,archived=document(2095),document(2095,'goal')
            self.assertEqual(score(2095,initial,archived,'archived_checkpoint'),'true')
            self.assertEqual(score(2095,archived,archived,'initial'),'false')
            self.assertEqual(score(2095,archived,initial,'preserved'),'true')
            self.assertEqual(score(2095,archived,archived,'preserved'),'false')
            self.assertEqual(score(2095,archived,archived),'true')
            with self.assertRaises(ValueError):evidence.validate_chrome_rule({'source':schema.SOURCE,'package':schema.PACKAGE,'task_id':2094,'kind':'archived_checkpoint'})

    def test_private_snapshot_requires_real_id_source_and_new_parameters(self):
        with instances():
            for tid in RECORDS:
                for field,value in [('source_task_id',2082),('parameters_sha256','0'*64)]:
                    bad=snapshot(tid,document(tid));bad[field]=value
                    with self.assertRaises(ValueError):evidence.validate_chrome_snapshot(bad)
                state={'chrome_snapshot':snapshot(2095 if tid==2094 else 2094,document(2095 if tid==2094 else 2094))}
                with self.assertRaises(ValueError):evidence.evaluate_chrome({'source':schema.SOURCE,'package':schema.PACKAGE,'task_id':tid,'kind':'initial'},state)

    def test_v4_manifest_binds_source_parameters_and_cannot_adopt_seed_v3(self):
        with instances():
            for tid in RECORDS:
                empty=snapshot(tid,document(tid,'empty'));m=seed(empty,'device')
                self.assertEqual(m['version'],4);self.assertEqual(m['source_task_id'],RECORDS[tid]['source_task_id'])
                validate(m,snapshot(tid,document(tid)),'device');validate(m,snapshot(tid,document(tid,'goal')),'device')
                for field,value in [('version',3),('source_task_id',2083),('device','other'),('parameters_sha256','stale'),('task_id',RECORDS[tid]['source_task_id'])]:
                    bad=deepcopy(m);bad[field]=value
                    with self.assertRaises(PreparationError):validate(bad,empty,'device')
                bad=deepcopy(m);del bad['source_task_id']
                with self.assertRaises(PreparationError):validate(bad,empty,'device')
                with self.assertRaises(PreparationError):seed(snapshot(tid,document(tid)),'device')
                source=RECORDS[tid]['source_task_id'];source_snapshot=snapshot(source,seed_doc(source,'empty'))
                old=seed(source_snapshot,'device');self.assertEqual(old['version'],3)
                with self.assertRaises(PreparationError):validate(old,empty,'device')

    def test_builder_closure_has_real_namespace_and_unchanged_source_fragments(self):
        fragment=seeds();base={key:({key:value} if key!='scenarios' else value) for key,value in fragment.items()};before=deepcopy(base)
        generated=build(base,list(RECORDS.values()));self.assertEqual(base,before)
        self.assertEqual([t['id'] for t in generated['tasks']],[2094,2095])
        for name,check in generated['checks'].items():
            self.assertTrue(name.startswith(('chrome_2094_','chrome_2095_')))
            if check.get('source')==schema.SOURCE:self.assertIn(check['task_id'],RECORDS)
            if check.get('ui_check'):self.assertIn(check['ui_check'],generated['checks'])
        for scene in generated['scenarios']['scenarios']:
            entry=generated['scenarios']['entries'][scene['entry_id']]
            self.assertIn(entry['task_id'],RECORDS)
            if entry['task_id']==2095:self.assertEqual(scene['replay_initial_check'],'chrome_2095_replay_initial')
        for value in generated['flows'].values():
            for state in value['states'].values():
                self.assertIn(state['check'],generated['checks'])
                if 'action' in state:self.assertIn(state['action']['target'],generated['locators'])
        serialized=json.dumps(generated)
        for source in (2090,2091):
            spec=schema.task_spec(source)
            for field in ('target','protected'):self.assertNotIn(spec[field]['url'],serialized)
        with self.assertRaises(ValueError):build(base,[RECORDS[2094],RECORDS[2094]])

    def test_bound_references_keep_twenty_and_public_controls(self):
        with instances():
            for tid,counts in ((2094,(9,11)),(2095,(7,15))):
                for mode,count in zip(('no_takeover','takeover'),counts):
                    plan=reference_plan(tid,mode);validate_plan(plan)
                    self.assertEqual(plan,reference_plan_from_record(RECORDS[tid],mode))
                    self.assertEqual(plan,json.loads(Path(f'scripts/chrome/reference/{tid}-{mode}.json').read_text()))
                    self.assertEqual(plan['task_id'],tid);self.assertEqual(len(plan['steps']),count)
                    if mode=='takeover':self.assertEqual(plan['scenario_id'],RECORDS[tid]['scenario_id'])
                    encoded=json.dumps(plan)
                    self.assertNotIn(schema.task_spec(RECORDS[tid]['source_task_id'])['target']['name'],encoded)


if __name__=='__main__':unittest.main()
