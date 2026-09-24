from copy import deepcopy
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from resumebench.evaluation.apps import chrome as e
from resumebench.schemas.chrome import PACKAGE,SOURCE,TARGET,PROTECTED
from scripts.chrome.prepare import seed_manifest,validate_manifest,PreparationError
from scripts.chrome.seed_config import reference_plan,build
from resumebench.agents.reference import validate_plan
from resumebench.core.config import load_suite
from resumebench.evaluation.checks import Checker
import yaml


def document(target=False):
    roots={}
    for index,key in enumerate(('bookmark_bar','other','synced'),1):
        roots[key]={'type':'folder','id':str(index),'guid':f'00000000-0000-4000-a000-{index:012d}',
                    'name':{'bookmark_bar':'Bookmarks bar','other':'Other bookmarks','synced':'Mobile bookmarks'}[key],'children':[]}
    def url(identifier,obj):
        return {'type':'url','id':str(identifier),'guid':f'00000000-0000-4000-a000-{identifier:012d}',**obj}
    roots['synced']['children']=[url(4,PROTECTED),url(5,{'name':'User Keep','url':'https://example.org/keep'})]
    if target:roots['synced']['children'].insert(1,url(6,TARGET))
    return {'version':1,'roots':roots,'checksum':'ignored'}


def snapshot(doc,tid=2082):
    return {'status':'ok','source':SOURCE,'package':PACKAGE,'task_id':tid,
            'consistency':'two_equal_atomic_json_reads','rows':e.parse_bookmarks(json.dumps(doc))}


def score(initial,final=None,kind='goal'):
    return e.evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':initial['task_id'],'kind':kind},
        {'chrome_snapshot':final or initial,'initial_chrome_snapshot':initial})['status']


class ChromeEvidenceTests(unittest.TestCase):
    def test_save_requires_exact_url_parent_title_unique_and_protection(self):
        initial=snapshot(document()); final=snapshot(document(True))
        self.assertEqual(score(initial,kind='initial'),'true')
        self.assertEqual(score(initial),'false');self.assertEqual(score(initial,final),'true')
        for field,value in [('name','Wrong title'),('url',TARGET['url']+'?copy=1')]:
            changed=document(True);changed['roots']['synced']['children'][1][field]=value
            self.assertEqual(score(initial,snapshot(changed)),'false')
        changed=document(True);target=changed['roots']['synced']['children'].pop(1)
        changed['roots']['other']['children'].append(target)
        self.assertEqual(score(initial,snapshot(changed)),'false')
        changed=document(True);changed['roots']['synced']['children'][0]['name']='Changed user bookmark'
        self.assertEqual(score(initial,snapshot(changed)),'false')

    def test_deletion_requires_original_identity_and_url_absent(self):
        initial=snapshot(document(True),2083); final=snapshot(document(),2083)
        self.assertEqual(score(initial),'false');self.assertEqual(score(initial,final),'true')
        changed=document(True);changed['roots']['synced']['children'][1]['url']='https://renamed.invalid/'
        self.assertEqual(score(initial,snapshot(changed,2083)),'false')
        changed=document(True);row=changed['roots']['synced']['children'][1]
        row['id']='7';row['guid']='00000000-0000-4000-a000-000000000007'
        self.assertEqual(score(initial,snapshot(changed,2083)),'false')

    def test_protected_identity_recreation_and_order_change_fail(self):
        initial=snapshot(document()); final=document(True)
        final['roots']['synced']['children'][0]['id']='99'
        final['roots']['synced']['children'][0]['guid']='00000000-0000-4000-a000-000000000099'
        self.assertEqual(score(initial,snapshot(final)),'false')
        final=document(True);final['roots']['synced']['children'].reverse()
        self.assertEqual(score(initial,snapshot(final)),'false')

    def test_duplicate_target_and_identity_and_json_fields_rejected(self):
        initial=snapshot(document());changed=document(True)
        extra=deepcopy(changed['roots']['synced']['children'][1]);extra.update(id='7',guid='00000000-0000-4000-a000-000000000007')
        changed['roots']['synced']['children'].append(extra)
        self.assertEqual(score(initial,snapshot(changed)),'false')
        changed['roots']['synced']['children'][-1]['id']='6'
        with self.assertRaises(e.ChromeEvidenceError):snapshot(changed)
        with self.assertRaises(e.ChromeEvidenceError):e.parse_bookmarks('{"version":1,"version":1}')

    def test_missing_or_cross_task_evidence_is_error(self):
        initial=snapshot(document())
        with self.assertRaises(e.ChromeEvidenceError):score(initial,{'status':'error'})
        with self.assertRaises(e.ChromeEvidenceError):score(initial,snapshot(document(True),2083))
        with self.assertRaises(e.ChromeEvidenceError):e.evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':2082,'kind':'goal'},{'chrome_snapshot':initial})

    def test_root_reader_never_kills_or_mutates_and_requires_two_equal_reads(self):
        raw=json.dumps(document()).encode(); result=SimpleNamespace(returncode=0,stderr=b'',stdout=raw)
        with patch.object(e.subprocess,'run',return_value=result) as run,patch.object(e.time,'sleep'):
            obtained=e.read_chrome_snapshot('adb','emulator-test',2082)
        self.assertEqual(len(run.call_args_list),2);self.assertEqual(obtained['rows'],snapshot(document())['rows'])
        self.assertIn('su 0 cat ',run.call_args.args[0][-1]);self.assertNotIn('force-stop',str(run.call_args_list))
        a=SimpleNamespace(returncode=0,stderr=b'',stdout=json.dumps(document(True)).encode())
        with patch.object(e.subprocess,'run',side_effect=[result,a,result,a]),patch.object(e.time,'sleep'):
            with self.assertRaisesRegex(e.ChromeReadError,'changed_during_read'):e.read_chrome_snapshot('adb','device',2082)

    def test_fixture_refuses_adoption_and_preserves_all_unrelated_objects(self):
        empty=document();empty['roots']['synced']['children']=[empty['roots']['synced']['children'][1]]
        original=snapshot(empty);manifest=seed_manifest(original,'test')
        validate_manifest(manifest,snapshot(document()),'test')
        with self.assertRaises(PreparationError):seed_manifest(snapshot(document()),'test')
        changed=document();changed['roots']['synced']['children'][1]['name']='foreign edit'
        with self.assertRaises(PreparationError):validate_manifest(manifest,snapshot(changed),'test')
        with self.assertRaises(PreparationError):validate_manifest(manifest,original,'other_device')

    def test_reference_paths_share_twenty_decisions_and_finish(self):
        for tid in (2082,2083):
            for mode in ('no_takeover','takeover'):
                plan=reference_plan(tid,mode);validate_plan(plan)
                self.assertLessEqual(len(plan['steps']),20)
        fragment=build();self.assertEqual([t['id'] for t in fragment['tasks']],[2082,2083])
        self.assertEqual(len(fragment['scenarios']['scenarios']),2)

    def test_registered_shapes_and_recorded_object_identity_views(self):
        fragment=build();checker=Checker({'version':11,'checks':fragment['checks']})
        fixtures=Path(__file__).parent/'fixtures'
        for name,filename,activity in (
                ('chrome_owned_tabs','two-tabs.xml','com.google.android.apps.chrome.Main'),
                ('chrome_target_page','target-page.xml','com.google.android.apps.chrome.Main'),
                ('chrome_bookmarks_two','two-bookmarks.xml','org.chromium.chrome.browser.bookmarks.BookmarkActivity')):
            state={'xml':(fixtures/filename).read_text(),'activity':[PACKAGE+'/'+activity]}
            self.assertEqual(checker.check(name,state)['status'],'true')
            state['xml']=state['xml'].replace(TARGET['name'],'Wrong target')
            self.assertEqual(checker.check(name,state)['status'],'false')
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            documents={'tasks.json':{'version':1,'checks_file':'checks.yaml','tasks':fragment['tasks']},
                'checks.yaml':{'version':11,'checks':fragment['checks']},
                'scenarios.yaml':{'version':2,'flows_file':'flows.yaml',**fragment['scenarios']},
                'flows.yaml':{'version':2,'locators_file':'locators.yaml','flows':fragment['flows']},
                'locators.yaml':{'version':1,'locators':fragment['locators']}}
            for name,data in documents.items():
                (p/name).write_text(json.dumps(data) if name.endswith('.json') else yaml.safe_dump(data))
            for scenario in fragment['scenarios']['scenarios']:
                load_suite(p/'tasks.json',mode='takeover',scenario_id=scenario['id'])

    def test_private_handoff_rejects_correct_page_with_wrong_storage(self):
        fragment=build();checker=Checker({'version':11,'checks':fragment['checks']})
        xml=(Path(__file__).parent/'fixtures/target-page.xml').read_text()
        xml=xml.replace(TARGET['name'],PROTECTED['name']).replace('travel.html','weekend.html')
        ui={'xml':xml,'activity':[PACKAGE+'/com.google.android.apps.chrome.Main']}
        for tid in (2082,2083):
            initial=snapshot(document(tid==2083),tid)
            good=snapshot(document(),tid)
            state={**ui,'initial_chrome_snapshot':initial,'chrome_snapshot':good}
            self.assertEqual(checker.check(f'chrome_{tid}_handoff',state)['status'],'true')
            if tid==2082:
                bad=document();bad['roots']['synced']['children'][0]['name']='changed'
            else:bad=document(True)
            state['chrome_snapshot']=snapshot(bad,tid)
            self.assertEqual(checker.check(f'chrome_{tid}_handoff',state)['status'],'false')


if __name__=='__main__':unittest.main()
