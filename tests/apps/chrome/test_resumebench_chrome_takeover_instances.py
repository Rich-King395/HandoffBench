"""Persisted rollback and narrow user-title authorization; no device or model access."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import tempfile
import xml.etree.ElementTree as ET
from resumebench.schemas.chrome import task_spec, spec_from_record, PACKAGE, SOURCE
from resumebench.evaluation.apps import chrome as ge
from resumebench.core.replay_checkpoint import validate_replay_checkpoint, ReplayCheckpointConfigError
from resumebench.core.user_effects import validate_user_effects, UserEffectConfigError
from resumebench.core.takeover import execute_takeover
from resumebench.evaluation.checks import Checker
from resumebench.agents.reference import validate_plan
from scripts.chrome import instance_config, seed_config, extension_config
from scripts.chrome.prepare import validate_content_assets
from tests.apps.chrome.test_resumebench_chrome import document
from tests.apps.maps.test_resumebench_maps_units_fragment import Recorder

RECORDS=json.loads((Path(__file__).parent/'fixtures/takeover-seven-records.json').read_text())


def doc(tid,stage='initial'):
    spec=task_spec(tid);source=spec['source_task_id'];d=document(source!=2082)
    children=d['roots']['synced']['children']
    for row in children:
        if row.get('id')=='4':row.update(spec['protected'])
        if row.get('id')=='6':row.update(spec['target'])
    def target():return {'id':'6','guid':'00000000-0000-4000-a000-000000000006','type':'url',**spec['target']}
    if source==2091:
        children.append({'id':'7','guid':'00000000-0000-4000-a000-000000000007','type':'folder','name':spec['folder_name'],'children':[]})
    if stage=='goal':
        if source==2082:children.insert(1,target())
        elif source==2083:children[:]=[r for r in children if r['id']!='6']
        elif source==2090:next(r for r in children if r['id']=='6')['name']=spec['new_name']
        else:children[-1]['children'].append(children.pop(next(i for i,r in enumerate(children) if r['id']=='6')))
    if stage=='resaved':
        row=next(r for r in children if r['id']=='6');row.update(id='8',guid='00000000-0000-4000-a000-000000000008')
    if stage=='user_title':next(r for r in children if r['id']=='4')['name']=spec['protected_new_name']
    return d


def snap(tid,stage='initial',data=None):
    spec=task_spec(tid)
    return dict(status='ok',source=SOURCE,package=PACKAGE,task_id=tid,source_task_id=spec['source_task_id'],
        parameters_sha256=spec['parameters_sha256'],consistency='two_equal_atomic_json_reads',
        rows=ge.parse_bookmarks(json.dumps(data if data is not None else doc(tid,stage))))


class ChromeTakeoverInstancesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base=seed_config.build();extra=extension_config.build()
        for key in ('tasks','recipes'):base[key]+=extra[key]
        for key in ('checks','flows','locators'):base[key].update(extra[key])
        base['scenarios']['entries'].update(extra['scenarios']['entries']);base['scenarios']['scenarios']+=extra['scenarios']['scenarios']
        cls.base={k:({k:v} if k!='scenarios' else v) for k,v in base.items()}
        cls.fragment=instance_config.build(cls.base,RECORDS)
        cls.checker=Checker({'version':11,'checks':cls.fragment['checks']})

    def contract(self,r):
        tid=r['task_id'];task=next(t for t in self.fragment['tasks'] if t['id']==tid)
        scene=deepcopy(next(s for s in self.fragment['scenarios']['scenarios'] if s['id']==r['scenario_id']))
        scene.update(task_id=tid,entry_check=f'chrome_{tid}_entry')
        flow=deepcopy(self.fragment['flows'][scene['flow_id']]);flow['locators']=self.fragment['locators']
        return task,scene,flow

    def state(self,tid,stage='initial',initial='initial'):
        return {'chrome_snapshot':snap(tid,stage),'initial_chrome_snapshot':snap(tid,initial)}

    def test_builder_registry_parameters_and_both_reference_modes(self):
        from resumebench.core.instances import get_instance
        before=deepcopy(self.base);self.assertEqual(instance_config.build(self.base,RECORDS),self.fragment);self.assertEqual(before,self.base)
        for r in RECORDS:
            self.assertEqual(get_instance(r['task_id']),r);validate_content_assets(task_spec(r['task_id']))
            for mode in ('no_takeover','takeover'):
                plan=instance_config.reference_plan_from_record(r,mode);validate_plan(plan)
                self.assertLessEqual(len(plan['steps']),20)
                self.assertEqual(plan.get('scenario_id'),r['scenario_id'] if mode=='takeover' else None)
            bad=deepcopy(r);bad['parameters']['takeover_variant']='unknown'
            with self.assertRaises(ValueError):spec_from_record(bad)
            bad=deepcopy(r);bad['parameters']['takeover_variant']=[]
            with self.assertRaises(ValueError):spec_from_record(bad)

    def test_initial_is_not_progress_and_original_goals_are_preserved(self):
        for r in RECORDS:
            tid=r['task_id'];goal={'source':SOURCE,'package':PACKAGE,'task_id':tid,'kind':'goal'}
            self.assertEqual(ge.evaluate_chrome(goal,self.state(tid))['status'],'false')
            self.assertEqual(ge.evaluate_chrome(goal,self.state(tid,'goal'))['status'],'true')
            self.assertEqual(ge.evaluate_chrome({**goal,'kind':'initial'},self.state(tid))['status'],'true')
        for r in RECORDS[:3]:
            tid=r['task_id'];rule={'source':SOURCE,'package':PACKAGE,'task_id':tid,'kind':'rollback_checkpoint'}
            self.assertEqual(ge.evaluate_chrome(rule,self.state(tid))['status'],'false')
            self.assertEqual(ge.evaluate_chrome(rule,self.state(tid,'goal'))['status'],'true')
            self.assertEqual(ge.evaluate_chrome(rule,{'chrome_snapshot':snap(tid,'goal')})['status'],'true')
            self.assertEqual(ge.evaluate_chrome({**rule,'kind':'initial'},self.state(tid,'goal'))['status'],'false')
            old={**rule,'task_id':r['source_task_id']}
            with self.assertRaises(ValueError):ge.validate_chrome_rule(old)

    def test_replay_contract_binds_only_its_exact_progress_and_public_entry(self):
        for r in RECORDS[:4]:
            task,scene,_=self.contract(r);name=scene['replay_initial_check']
            self.assertEqual(validate_replay_checkpoint(scene,task,self.checker),name)
            for change in (lambda rule:rule.update(task_id=2082),lambda rule:rule.update(kind='initial'),lambda rule:rule.update(ui_check='chrome_target_page')):
                checker=deepcopy(self.checker);change(checker.config['checks'][name])
                with self.assertRaises(ReplayCheckpointConfigError):validate_replay_checkpoint(scene,task,checker)

    def test_saved_rollback_rejects_changed_protected_object_and_unrelated_inventory(self):
        for r in RECORDS[:3]:
            tid=r['task_id'];rule={'source':SOURCE,'package':PACKAGE,'task_id':tid,'kind':'rollback_handoff'}
            stage='resaved' if r['source_task_id']==2083 else 'initial'
            for initial in ('initial','goal'):
                state=self.state(tid,stage,initial=initial)
                self.assertEqual(ge.evaluate_chrome(rule,state)['status'],'true')
                row=state['chrome_snapshot']['rows'][-1];row['name']='Changed unrelated bookmark'
                self.assertEqual(ge.evaluate_chrome(rule,state)['status'],'false')
            state=self.state(tid,'goal')
            self.assertEqual(ge.evaluate_chrome(rule,state)['status'],'false')
        state=self.state(2212);row=ge.matching(state['chrome_snapshot']['rows'],task_spec(2212)['target'])[0]
        row.update(id='8',guid='00000000-0000-4000-a000-000000000008')
        self.assertEqual(ge.evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':2212,'kind':'rollback_handoff'},state)['status'],'false')

    def test_user_title_requires_valid_effect_and_retains_same_identity_url_and_parent(self):
        for r in RECORDS[4:]:
            tid=r['task_id'];task,scene,flow=self.contract(r);effects=validate_user_effects(scene,task,flow,self.checker)
            data=doc(tid,'goal');next(x for x in data['roots']['synced']['children'] if x['id']=='4')['name']=r['parameters']['protected_new_name']
            state={'chrome_snapshot':snap(tid,data=data),'initial_chrome_snapshot':snap(tid)}
            rule={'source':SOURCE,'package':PACKAGE,'task_id':tid,'kind':'goal'}
            self.assertEqual(ge.evaluate_chrome(rule,state)['status'],'false')
            state['active_user_effects']=effects;self.assertEqual(ge.evaluate_chrome(rule,state)['status'],'true')
            self.assertEqual(ge.evaluate_chrome({**rule,'kind':'user_title_resume'},state)['status'],'true')
            for field,value in (('id','99'),('url','https://wrong.invalid/'),('name','Wrong title')):
                changed=deepcopy(state);ge.matching(changed['chrome_snapshot']['rows'],task_spec(tid)['protected'])[0][field]=value
                self.assertEqual(ge.evaluate_chrome(rule,changed)['status'],'false')
            changed=deepcopy(scene);next(iter(changed['user_effects'].values()))['value']='Unauthorized'
            with self.assertRaises(UserEffectConfigError):validate_user_effects(changed,task,flow,self.checker)
            bad=deepcopy(self.checker);bad.config['checks'][flow['after_check']]['kind']='preserved'
            with self.assertRaises(UserEffectConfigError):validate_user_effects(scene,task,flow,bad)
            state['active_user_effects']={'foreign':next(iter(effects.values()))}
            with self.assertRaises(ge.ChromeEvidenceError):ge.evaluate_chrome(rule,state)

    def flow_state(self,tid,check,stage):
        checks=self.checker.config['checks'];rule=checks[check];ui=checks[rule['ui_check']] if 'source' in rule else rule
        root=ET.Element('hierarchy')
        for condition in ui['conditions']:
            for _ in range(condition.get('exactly',1)):
                ET.SubElement(root,'node',{'package':PACKAGE,**condition.get('equals',{})})
        return dict(self.state(tid,stage),activity=[ui['activity']],xml=ET.tostring(root,encoding='unicode'))

    def test_new_flow_families_mutate_once_and_require_saved_business_state(self):
        for r in RECORDS:
            if r['parameters']['takeover_variant']=='rollback_move':continue  # Existing move family has its own characterization tests.
            tid=r['task_id'];_,_,flow=self.contract(r);additional=r['parameters']['takeover_variant']=='additional_title'
            states=[];name=flow['initial_state']
            while True:
                item=flow['states'][name]
                stage='initial' if additional else 'goal'
                if name in ('after_list','handoff','resaved_page','browser_menu'):
                    stage='user_title' if additional else 'resaved' if r['source_task_id']==2083 else 'initial'
                states.append(self.flow_state(tid,item['check'],stage))
                if item.get('terminal'):break
                name=item['next']
            device=Mock();device.execute_control.return_value={'success':True}
            result=execute_takeover(device=device,checker=self.checker,flow=flow,recorder=Recorder(states))
            self.assertEqual(result['status'],'VALID',result)
            self.assertEqual(device.execute_control.call_count,flow['max_transitions'])
            device.reset_mock();device.execute_control.return_value={'success':False}
            result=execute_takeover(device=device,checker=self.checker,flow=flow,recorder=Recorder(states))
            self.assertEqual(result['status'],'TAKEOVER_INVALID');self.assertEqual(device.execute_control.call_count,1)

    def test_preparer_keeps_ordinary_initial_separate_from_replay_progress(self):
        from scripts.chrome.takeover_prepare import run
        for r in RECORDS:
            tid=r['task_id'];spec=task_spec(tid);variant=spec['takeover_variant']
            if variant=='rollback_move':continue
            for state in ('baseline','entry'):
                with self.subTest(tid=tid,state=state),tempfile.TemporaryDirectory() as directory:
                    p=Mock();p.spec=spec;p.task_id=tid;p.target=spec['target'];p.protected=spec['protected']
                    p.output=Path(directory);p.report={};p.capture.return_value={}
                    goal=state=='entry' and variant.startswith('rollback_')
                    p.snapshot.side_effect=[snap(tid),snap(tid,'goal' if goal else 'initial')]
                    with patch('scripts.chrome.takeover_prepare.edit_name') as edit:
                        run(p,state,manifest_path='owned.json',seed_owned_bookmarks=True)
                    p._run_original.assert_called_once_with('baseline',manifest_path='owned.json',seed_owned_bookmarks=True)
                    if goal and spec['source_task_id'] in (2082,2083):p.bookmark.assert_called_once_with(p.target,spec['source_task_id']==2082)
                    else:p.bookmark.assert_not_called()
                    self.assertEqual(edit.call_count,int(goal and variant=='rollback_rename'))
                    if tid==2210 and state=='baseline':
                        p.click.assert_not_called();p.open_bookmarks.assert_not_called()
                    self.assertEqual(p.report['persisted_check']['status'],'true')


if __name__=='__main__':unittest.main()
