"""Seven Gallery instances: persisted rollback and narrowly authorized user favorites."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import yaml
from resumebench.agents.reference import validate_plan
from resumebench.core.runner import RunRecorder
from resumebench.core.takeover import execute_takeover
from resumebench.core.user_effects import validate_user_effects, UserEffectConfigError
from resumebench.core.replay_checkpoint import validate_replay_checkpoint, ReplayCheckpointConfigError
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps import gallery_evidence as ge
from scripts.gallery.fixtures import file_rule, allowed_assets, DIRECTORIES
from scripts.gallery.instance_config import build
from tests.paths import PROJECT_ROOT
from tests.apps.gallery.test_resumebench_gallery_round2_prepare import page, P
from tests.apps.maps.test_resumebench_maps_units_fragment import Recorder

RECORDS = json.loads((Path(__file__).parent/'fixtures/takeover-seven-records.json').read_text())['instances']


def snapshot(tid, *, goal=False, favorites=None):
    rule=file_rule(tid,goal=goal); assets=allowed_assets(tid)
    live,trash,rows,saved={},{},[],[]
    for i,(path,spec) in enumerate(rule['media'].items(),1):
        metadata=ge.image_metadata(assets[path]); state=spec['state']
        (live if state=='live' else trash)[path]=metadata
        rows.append(dict(id=i,path=path,state=state,deleted_ts=100 if state=='trash' else 0,
                         favorite=0,type=1,size=metadata['bytes']))
        is_favorite = path in favorites if favorites is not None else spec.get('favorite',0)
        if is_favorite:
            saved.append(dict(id=i,path=path))
    return dict(status='ok',source=ge.SOURCE,package=ge.PACKAGE,root=rule['root'],scope=ge.SCOPE,
                consistency=ge.CONSISTENCY,live=dict(directories=DIRECTORIES[tid],files=live),
                trash_storage=dict(directories=DIRECTORIES[tid] if trash else [],files=trash),media=rows,favorites=saved)


def album(record, favorites):
    state=page('favorite-a-entry'); p=record['parameters']
    state['xml']=state['xml'].replace('RB2022Favorites',p['album'])
    for old,key in [('target_a.png','first_target_path'),('target_b.png','second_target_path'),('keep.png','protected_path')]:
        state['xml']=state['xml'].replace(old,p[key].rsplit('/',1)[-1])
    root=ET.fromstring(state['xml'])
    for row in [n for n in root.iter('node') if n.get('resource-id')==P+'media_item_holder']:
        name=next(n.get('text') for n in row.iter('node') if n.get('resource-id')==P+'medium_name')
        for parent in row.iter('node'):
            for child in list(parent):
                if child.get('resource-id')==P+'favorite':parent.remove(child)
        if name in {p.rsplit('/',1)[-1] for p in favorites}:
            ET.SubElement(row,'node',{'package':ge.PACKAGE,'resource-id':P+'favorite'})
    state['xml']=ET.tostring(root,encoding='unicode')
    state['gallery']=snapshot(record['task_id'],favorites=favorites)
    return state


def viewer(record,path,favorites):
    state=json.loads((PROJECT_ROOT/'tests/fixtures/gallery/trash/handoff.json').read_text())
    state['xml']=state['xml'].replace('keep.png',path.rsplit('/',1)[-1])
    state['gallery']=snapshot(record['task_id'],favorites=favorites)
    return state


class GalleryTakeoverInstancesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root=PROJECT_ROOT/'resumebench/configs'
        cls.base={k:yaml.safe_load((root/(k+('.json' if k=='tasks' else '.yaml'))).read_text())
                  for k in ('tasks','checks','locators','flows','scenarios','recipes')}
        cls.fragment=build(cls.base,RECORDS)
        cls.checker=Checker({'version':7,'checks':cls.fragment['checks']})

    def contract(self,r):
        tid=r['task_id'];p=f'gallery_{tid}_'
        task=next(t for t in self.fragment['tasks'] if t['id']==tid)
        scenario=deepcopy(next(s for s in self.fragment['scenarios']['scenarios'] if s['id']==r['scenario_id']))
        scenario.update(task_id=tid,entry_check=p+'entry')
        flow=deepcopy(self.fragment['flows'][r['scenario_id']]);flow['locators']=self.fragment['locators']
        return task,scenario,flow

    def test_builder_preserves_sources_registry_and_reference_plans(self):
        from resumebench.core.instances import load_instances
        original=deepcopy(self.base);generated=build(self.base,RECORDS)
        self.assertEqual(self.base,original)
        self.assertEqual(generated,self.fragment)
        for r in RECORDS:
            self.assertEqual(load_instances()[r['task_id']],r)
            for mode in ('no_takeover','takeover'):
                plan=json.loads((PROJECT_ROOT/f"scripts/gallery/reference/{r['task_id']}-{mode}.json").read_text())
                validate_plan(plan)
                self.assertEqual(plan.get('scenario_id'),r['scenario_id'] if mode=='takeover' else None)
                if r['source_task_id']==2023:self.assertTrue(plan['include_system_windows'])

    def test_rollback_requires_authoritative_saved_target_and_accepts_a_b_or_both(self):
        for r in RECORDS[:4]:
            tid=r['task_id'];p=r['parameters'];a,b=[p[k] for k in ('first_target_path','second_target_path')]
            for favorites in ([],[a],[b],[a,b],[p['protected_path']]):
                state=album(r,favorites)
                self.assertEqual(self.checker.check(f'gallery_{tid}_entry',state)['status'],
                                 'true' if favorites in ([a],[b],[a,b]) else 'false')
            state=album(r,[a]);state['gallery']['favorites']=[]
            self.assertEqual(self.checker.check(f'gallery_{tid}_entry',state)['status'],'false')
            del state['gallery']['favorites']
            self.assertEqual(self.checker.check(f'gallery_{tid}_entry',state)['status'],'error')
            task,scene,_=self.contract(r)
            self.assertEqual(validate_replay_checkpoint(scene,task,self.checker),f'gallery_{tid}_replay_initial')
            state=album(r,[a]);self.assertEqual(ge.evaluate_gallery(file_rule(tid),state)['status'],'false')
            invalid=deepcopy(self.checker);invalid.config['checks'][scene['replay_initial_check']]['ui_check']='gallery_2022_entry'
            with self.assertRaises(ReplayCheckpointConfigError):validate_replay_checkpoint(scene,task,invalid)

    def test_rollback_flow_covers_a_b_and_both_without_changing_unrelated_favorites(self):
        r=RECORDS[0];p=r['parameters'];a,b=p['first_target_path'],p['second_target_path'];keep=p['protected_path']
        _,_,flow=self.contract(r)
        # Use the actual configured viewer rule to construct the minimal synthetic UI.
        for favorites in ([a],[b],[a,b]):
            target=a if a in favorites else b;remaining=[x for x in favorites if x!=target]
            device=Mock();device.execute_control.return_value={'success':True}
            result=execute_takeover(device=device,checker=self.checker,flow=flow,
                recorder=Recorder([album(r,favorites),viewer(r,target,favorites),viewer(r,target,remaining),album(r,remaining),viewer(r,keep,remaining)]))
            self.assertEqual(result['status'],'VALID',result)
            self.assertEqual(device.execute_control.call_count,4)
            self.assertEqual(result['visited_states'][1],'a' if target==a else 'b')

    def test_user_favorite_requires_exact_valid_effect_and_preserves_other_bytes(self):
        for r in RECORDS[4:]:
            tid=r['task_id'];task,scene,flow=self.contract(r);path=r['parameters']['protected_path']
            effects=validate_user_effects(scene,task,flow,self.checker)
            goal=file_rule(tid,goal=True);final=snapshot(tid,goal=True)
            state={'gallery':final,'initial_gallery':snapshot(tid)}
            self.assertEqual(ge.evaluate_gallery(goal,state)['status'],'true')
            final['favorites'].append({'id':100,'path':path})
            self.assertEqual(ge.evaluate_gallery(goal,state)['status'],'false')
            state['active_user_effects']=effects
            self.assertEqual(ge.evaluate_gallery(goal,state)['status'],'true')
            final['favorites'].pop()
            self.assertEqual(ge.evaluate_gallery(goal,state)['status'],'false')
            final['favorites'].append({'id':100,'path':path})
            final['live']['files'][path]['sha256']='0'*64
            self.assertEqual(ge.evaluate_gallery(goal,state)['status'],'false')
            for change in (lambda e:e.update(value=True),lambda e:e.update(target='foreign.png'),lambda e:e.update(field='name')):
                bad=deepcopy(scene);change(next(iter(bad['user_effects'].values())))
                with self.assertRaises(UserEffectConfigError):validate_user_effects(bad,task,flow,self.checker)
            state['active_user_effects']={next(iter(effects)):{**next(iter(effects.values())),'value':True}}
            with self.assertRaises(ge.GalleryEvidenceError):ge.evaluate_gallery(goal,state)

    def test_private_gallery_capture_never_reaches_agent_or_legacy_instances(self):
        with tempfile.TemporaryDirectory() as directory:
            device=Mock(adb_path='adb',serial='offline')
            def capture(path,deadline=None):
                Path(path).mkdir(parents=True);return {'package':ge.PACKAGE,'xml':'<hierarchy/>'}
            device.capture.side_effect=capture
            with patch.object(ge,'read_gallery_snapshot',return_value=snapshot(2203)) as read:
                recorder=RunRecorder(Path(directory)/'new',task_app=ge.PACKAGE,task_id=2203)
                private=recorder.capture(device,actor='evaluator',phase='takeover')
                self.assertIn('gallery',private);read.assert_called_once_with('adb','offline','/sdcard/ResumeBench/2203',deadline=None)
                read.reset_mock()
                public=recorder.capture(device,actor='agent',phase='task')
                self.assertNotIn('gallery',public);read.assert_not_called()
                recorder=RunRecorder(Path(directory)/'old',task_app=ge.PACKAGE,task_id=2022)
                self.assertNotIn('gallery',recorder.capture(device,actor='evaluator',phase='takeover'))
                read.assert_not_called()


if __name__=='__main__':unittest.main()
