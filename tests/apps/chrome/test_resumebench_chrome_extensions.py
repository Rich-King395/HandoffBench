from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
import yaml
from resumebench.schemas.chrome import PACKAGE,SOURCE,task_spec
from resumebench.evaluation.apps import chrome as e
from scripts.chrome.extension_prepare import seed,validate
from scripts.chrome.prepare import PreparationError,validate_content_assets
from scripts.chrome.extension_config import build,reference_plan
from resumebench.agents.reference import validate_plan
from resumebench.core.config import load_suite
from tests.apps.chrome.test_resumebench_chrome import document


def doc(tid,stage='initial'):
    s=task_spec(tid);d=document(False);children=d['roots']['synced']['children']
    children[0].update(s['protected'])
    children.append({'id':'6','guid':'00000000-0000-4000-a000-000000000006','type':'url',**s['target']})
    if tid==2090 and stage=='goal':children[-1]['name']=s['new_name']
    if tid==2091:
        folder={'id':'7','guid':'00000000-0000-4000-a000-000000000007','type':'folder','name':s['folder_name'],'children':[]}
        if stage=='goal':folder['children'].append(children.pop())
        children.append(folder)
    if stage=='empty':d['roots']['synced']['children']=[children[1]]
    return d


def snap(d,tid):
    s=task_spec(tid)
    return {'status':'ok','source':SOURCE,'package':PACKAGE,'task_id':tid,'source_task_id':tid,
        'parameters_sha256':s['parameters_sha256'],'consistency':'two_equal_atomic_json_reads',
        'rows':e.parse_bookmarks(json.dumps(d))}


def score(tid,initial,final,kind='goal'):
    return e.evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':tid,'kind':kind},
        {'initial_chrome_snapshot':snap(initial,tid),'chrome_snapshot':snap(final,tid)})['status']


class ChromeExtensionTests(unittest.TestCase):
    def test_fixed_new_seeds_cannot_be_redeclared_as_old_parameter_instances(self):
        from resumebench.core.instances import get_instance
        from resumebench.schemas.chrome import spec_from_record
        for tid in (2090,2091):
            record=deepcopy(get_instance(2086));record['task_id']=tid
            record['scenario_id']=record['scenario_id'].replace('2086',str(tid))
            params=record['parameters'];params['proposed_scenario_id']=record['scenario_id']
            for key in ('target','protected'):params[key]['url']=params[key]['url'].replace('2086',str(tid))
            with self.assertRaises(ValueError):spec_from_record(record)

    def test_initial_goals_false_and_valid_operations_true(self):
        for tid in (2090,2091):
            initial=doc(tid);final=doc(tid,'goal')
            self.assertEqual(score(tid,initial,initial,'initial'),'true')
            self.assertEqual(score(tid,initial,initial),'false')
            self.assertEqual(score(tid,initial,final),'true')
            self.assertEqual(score(tid,initial,final,'initial'),'false')
            validate_content_assets(task_spec(tid))

    def test_rename_rejects_deletion_recreation_wrong_url_parent_and_other_edits(self):
        initial=doc(2090)
        for change in ('identity','url','parent','protected','wrong_name','delete'):
            d=doc(2090,'goal');children=d['roots']['synced']['children'];target=children[-1]
            if change=='identity':target.update(id='99',guid='00000000-0000-4000-a000-000000000099')
            elif change=='url':target['url']+='?copy'
            elif change=='parent':d['roots']['other']['children'].append(children.pop())
            elif change=='protected':children[0]['name']='Changed'
            elif change=='wrong_name':target['name']='Dinner Ideas'
            else:children.pop()
            self.assertEqual(score(2090,initial,d),'false',change)

    def test_move_rejects_new_folder_identity_missing_folder_and_target_duplicates(self):
        initial=doc(2091)
        for change in ('folder_identity','folder_name','target_identity','duplicate','protected_order','foreign_child'):
            d=doc(2091,'goal');children=d['roots']['synced']['children'];folder=children[-1];target=folder['children'][0]
            if change=='folder_identity':folder.update(id='99',guid='00000000-0000-4000-a000-000000000099')
            elif change=='folder_name':folder['name']='Another Travel'
            elif change=='target_identity':target.update(id='99',guid='00000000-0000-4000-a000-000000000099')
            elif change=='duplicate':
                duplicate=deepcopy(target);duplicate.update(id='99',guid='00000000-0000-4000-a000-000000000099');children.append(duplicate)
            elif change=='protected_order':children[0],children[1]=children[1],children[0]
            else:folder['children'].append(children.pop(1))
            self.assertEqual(score(2091,initial,d),'false',change)

    def test_archived_replay_is_explicit_and_never_normal_initial(self):
        initial=doc(2091);archived=doc(2091,'goal')
        for base in (initial,archived):
            self.assertEqual(score(2091,base,archived,'archived_checkpoint'),'true')
            self.assertEqual(score(2091,base,archived),'true')
            self.assertEqual(score(2091,base,initial,'preserved'),'true')
            self.assertEqual(score(2091,base,archived,'preserved'),'false')
        self.assertEqual(score(2091,archived,archived,'initial'),'false')
        self.assertEqual(e.evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':2091,'kind':'archived_checkpoint'},
            {'chrome_snapshot':snap(archived,2091)})['status'],'true')
        with self.assertRaises(e.ChromeEvidenceError):
            e.validate_chrome_rule({'source':SOURCE,'package':PACKAGE,'task_id':2090,'kind':'archived_checkpoint'})

    def test_new_snapshot_contract_hash_task_and_source_required(self):
        for tid in (2090,2091):
            for key,value in [('task_id',2082),('source_task_id',2082),('parameters_sha256','wrong')]:
                bad=snap(doc(tid),tid);bad[key]=value
                if key=='task_id':
                    with self.assertRaises(e.ChromeEvidenceError):e.evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':tid,'kind':'initial'},{'chrome_snapshot':bad})
                else:
                    with self.assertRaises(e.ChromeEvidenceError):e.validate_chrome_snapshot(bad)

    def test_manifest_bound_to_exact_task_and_absent_reserved_objects(self):
        for tid in (2090,2091):
            empty=snap(doc(tid,'empty'),tid);manifest=seed(empty,'device')
            self.assertEqual(manifest['version'],3)
            validate(manifest,snap(doc(tid),tid),'device')
            validate(manifest,snap(doc(tid,'goal'),tid),'device')
            with self.assertRaises(PreparationError):seed(snap(doc(tid),tid),'device')
            for key,value in [('version',1),('task_id',2082),('device','other'),('parameters_sha256','wrong')]:
                bad=deepcopy(manifest);bad[key]=value
                with self.assertRaises(PreparationError):validate(bad,empty,'device')
            final=snap(doc(tid),tid)
            manifest['identities']={key:{k:e.matching(final['rows'],task_spec(tid)[key])[0][k] for k in ('id','guid')} for key in ('target','protected')}
            if tid==2091:manifest['identities']['folder']={k:e.extension_folder(final['rows'],task_spec(tid))[k] for k in ('id','guid')}
            validate(manifest,snap(doc(tid,'goal'),tid),'device')
            with self.assertRaises(PreparationError):validate(manifest,empty,'device')

    def test_manifest_rejects_foreign_folder_content_and_owned_recreation(self):
        tid=2091;manifest=seed(snap(doc(tid,'empty'),tid),'device')
        d=doc(tid);d['roots']['synced']['children'][-1]['children'].append(d['roots']['synced']['children'].pop(1))
        with self.assertRaises(PreparationError):validate(manifest,snap(d,tid),'device')
        d=doc(tid);d['roots']['synced']['children'][1]['name']='Foreign change'
        with self.assertRaises(PreparationError):validate(manifest,snap(d,tid),'device')

    def test_folder_commit_wait_rejects_old_activity_and_old_parent(self):
        from scripts.chrome.extension_prepare import wait_editor
        from scripts.chrome.prepare import ChromePreparer
        spec=task_spec(2091)
        states=[
            {'activity':[PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkFolderSelectActivity'],
             'xml':'<hierarchy><node content-desc="Navigate up" text="Choose folder" /></hierarchy>'},
            {'activity':[PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkEditActivity'],
             'xml':f'<hierarchy><node class="android.widget.EditText" text="{spec["target"]["url"]}" /><node resource-id="{PACKAGE}:id/folder_text" text="ResumeBench Travel" /></hierarchy>'},
            {'activity':[PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkEditActivity'],
             'xml':f'<hierarchy><node class="android.widget.EditText" text="{spec["target"]["url"]}" /><node resource-id="{PACKAGE}:id/folder_text" text="Mobile bookmarks" /></hierarchy>'}]
        class Observations:
            target=spec['target']
            nodes=staticmethod(ChromePreparer.nodes)
            def wait(self,predicate,label):
                self.outcomes=[predicate(state) for state in states]
                return next(state for state in states if predicate(state))
        observations=Observations()
        self.assertEqual(wait_editor(observations,'Mobile bookmarks'),states[-1])
        self.assertEqual(observations.outcomes,[False,False,True])

    def test_actual_2090_title_exposes_select_all_in_first_toolbar(self):
        from resumebench.agents.reference import matching_nodes
        xml=(Path(__file__).parent/'fixtures/2090-select-all.xml').read_text()
        for mode in ('no_takeover','takeover'):
            steps=reference_plan(2090,mode)['steps']
            index=next(i for i,row in enumerate(steps) if row['name']=='select_name_word')
            following=steps[index+1]
            self.assertEqual(following['name'],'select_whole_name')
            self.assertEqual(len(matching_nodes(xml,following['selector'])),1)
            self.assertEqual(steps[index+2]['action']['input_text'],'ResumeBench Dinner Ideas')

    def test_fragments_and_references_load_and_fit_shared_twenty(self):
        fragment=build();self.assertEqual([t['id'] for t in fragment['tasks']],[2090,2091])
        for tid,counts in ((2090,(9,11)),(2091,(7,15))):
            for mode,count in zip(('no_takeover','takeover'),counts):
                plan=reference_plan(tid,mode);validate_plan(plan);self.assertEqual(len(plan['steps']),count)
                self.assertEqual(json.loads(Path(f'scripts/chrome/reference/{tid}-{mode}.json').read_text()),plan)
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            documents={'tasks.json':{'version':1,'checks_file':'checks.yaml','tasks':fragment['tasks']},
                'checks.yaml':{'version':11,'checks':fragment['checks']},
                'scenarios.yaml':{'version':2,'flows_file':'flows.yaml',**fragment['scenarios']},
                'flows.yaml':{'version':2,'locators_file':'locators.yaml','flows':fragment['flows']},
                'locators.yaml':{'version':1,'locators':fragment['locators']}}
            for name,data in documents.items():(p/name).write_text(json.dumps(data) if name.endswith('.json') else yaml.safe_dump(data))
            for scenario in fragment['scenarios']['scenarios']:load_suite(p/'tasks.json',mode='takeover',scenario_id=scenario['id'])


if __name__=='__main__':unittest.main()
