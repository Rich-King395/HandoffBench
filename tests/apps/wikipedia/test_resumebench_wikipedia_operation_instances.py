"""Parameter edits/deletion retain original collection and membership identity."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from resumebench.core.instances import get_instance
from resumebench.agents.reference import validate_plan, ReferenceAgent
from resumebench.evaluation.apps import wikipedia_evidence as e
from scripts.wikipedia import fixture, operation_instance_config as config
from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import connection, seed, score, snapshot, execute

ROOT = Path(__file__).resolve().parents[3]


class WikipediaOperationInstances(unittest.TestCase):
    def test_metadata_uses_both_instance_fields_on_original_id_and_no_other_changes(self):
        with connection() as db:
            _, initial = seed(db, 2140)
            self.assertEqual(score(initial, kind='initial'), 'true')
            expected = deepcopy(initial)
            target = e.bindings(expected['tables'], 2140)['source']
            params = get_instance(2140)['parameters']
            target.update(listTitle=params['goal_title'], description=params['goal_description'])
            self.assertEqual(score(initial, expected), 'true')
            for field, value in [('listTitle', e.METADATA_GOAL_TITLE), ('description',e.METADATA_GOAL_DESCRIPTION), ('id',999)]:
                bad=deepcopy(expected)
                row=next(r for r in bad['tables']['ReadingList'] if r['id']==target['id'])
                row[field]=value; bad['tables']['ReadingList'].sort(key=lambda r:r['id'])
                with self.subTest(field=field): self.assertEqual(score(initial,bad),'false')
            bad=deepcopy(expected);bad['tables']['ReadingListPage'].pop()
            self.assertEqual(score(initial,bad),'false')

    def test_deletion_preserves_shared_articles_and_refuses_only_emptying_list(self):
        with connection() as db:
            _, initial = seed(db,2141)
            b=e.bindings(initial['tables'],2141)
            self.assertEqual(len([r for r in initial['tables']['ReadingListPage'] if r['listId']==b['protected']['id']]),2)
            final=deepcopy(initial)
            final['tables']['ReadingListPage']=[r for r in final['tables']['ReadingListPage'] if r['listId']!=b['source']['id']]
            self.assertEqual(score(initial,final),'false')
            final['tables']['ReadingList']=[r for r in final['tables']['ReadingList'] if r['id']!=b['source']['id']]
            self.assertEqual(score(initial,final),'true')
            final['tables']['ReadingListPage'].pop()
            self.assertEqual(score(initial,final),'false')

    def test_manifest_restore_roundtrip_and_changed_identity_digest_refused(self):
        for tid in (2140,2141):
            with self.subTest(task=tid), connection() as db:
                manifest,initial=seed(db,tid);sid=e.bindings(initial['tables'],tid)['source']['id']
                if tid==2140:
                    p=get_instance(tid)['parameters']
                    db.execute('UPDATE ReadingList SET listTitle=?,description=? WHERE id=?',(p['goal_title'],p['goal_description'],sid))
                else:
                    db.execute('DELETE FROM ReadingListPage WHERE listId=?',(sid,));db.execute('DELETE FROM ReadingList WHERE id=?',(sid,))
                db.commit();current=snapshot(db,tid)
                self.assertEqual(score(initial,current),'true')
                ops,expected=fixture.restore_operations(current,manifest)
                execute(db,fixture.transaction_sql(current,ops))
                self.assertEqual(e.business_inventory(expected['tables']),e.business_inventory(initial['tables']))
                bad=deepcopy(manifest);bad['instance_parameters_sha256']='0'*64
                with self.assertRaises(fixture.FixtureError):fixture.restore_operations(snapshot(db,tid),bad)
                with self.assertRaises(fixture.FixtureError):fixture.seed_operations(snapshot(db,tid),tid,timestamp_ms=100000)

    def test_declared_references_use_parameterized_recorded_public_ui(self):
        normal=['trip-detail.xml','list-options.xml','selection-entry.xml','selection-title-replaced.xml',
                'selection-description-focused.xml','selection-description-toolbar.xml',
                'selection-description-all.xml','selection-description-replaced.xml','selection-saved.xml']
        takeover=['trip-detail.xml','list-options.xml','edit-handoff.xml','selection-old-title-unfocused.xml',
                  'selection-title-toolbar.xml','selection-title-all.xml','selection-title-final.xml','selection-saved.xml']
        for tid in (2140,2141):
            record=get_instance(tid)
            for mode in ('no_takeover','takeover'):
                plan=json.loads((ROOT/f'scripts/wikipedia/reference/{tid}-{mode}.json').read_text())
                validate_plan(plan); self.assertEqual(plan,config.reference_plan(record,mode)); self.assertLessEqual(len(plan['steps']),20)
                if tid==2140:
                    agent=ReferenceAgent(plan)
                    for step,filename in zip(plan['steps'],normal if mode=='no_takeover' else takeover):
                        xml=config.transform((Path(__file__).parent/'fixtures'/filename).read_text(),record)
                        result=agent.decide({'xml':xml,'width':1080,'height':2400},'',[])
                        self.assertEqual(result['action'],step['action']['action'])

    def test_invalid_aliases_and_noop_edits_are_rejected(self):
        for tid in (2140,2141):
            p=deepcopy(get_instance(tid)['parameters']);p['lists']['protected']=p['lists']['source']
            with self.assertRaises(ValueError):e.validate_operation_parameters(p,e.operation_source(tid))
        p=deepcopy(get_instance(2140)['parameters']);p['goal_description']=p['initial_description']
        with self.assertRaises(ValueError):e.validate_operation_parameters(p,2031)
