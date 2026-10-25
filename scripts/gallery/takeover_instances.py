"""Seven-instance expansion: persisted favorite rollback and protected user edits."""
from copy import deepcopy
from pathlib import PurePosixPath
from scripts.gallery.fixtures import PATHS, file_rule
from scripts.gallery.prepare import album_rule, viewer_rule, favorites_album_rule, image_selector, album_selector, PREFIX


def extend(fragment, record):
    tid,source,p=record['task_id'],record['source_task_id'],record['parameters']
    variant=p.get('takeover_variant')
    if variant not in {'rollback_favorite','additional_favorite'}:
        return
    prefix=f'gallery_{tid}_'; rules=fragment['checks'];locators=fragment['locators']
    scenario=next(s for s in fragment['scenarios']['scenarios'] if s['id']==record['scenario_id'])
    task=next(t for t in fragment['tasks'] if t['id']==tid)
    task['preparation']['instructions'] = (
        f'Use scripts/gallery/prepare.py --task-id {tid} with the pinned Gallery environment. '
        'Baseline is Main folders with filenames shown and the exact owned PNG inventory. '
        'Reset/clean require the original ownership manifest. Standalone entry is '
        + ('the album with the declared replay favorites already saved; it is not a normal initial state.'
           if variant == 'rollback_favorite' else
           'the recycle bin with both declared deleted images.' if source == 2018 else
           'the album before any target operation or protected favorite change.'))
    names={role:PurePosixPath(path).name for role,path in PATHS[tid].items()}
    protected=p['protected_path'];keeper=PurePosixPath(protected).name
    rules[prefix+'protected_viewer']=viewer_rule(keeper)
    locators[prefix+'keep_image']=image_selector(keeper)
    locators[prefix+'favorite_button']={'by':'id','value':PREFIX+'bottom_favorite'}
    def private(name,ui,*,choices=None,goal=False):
        rule=file_rule(tid,goal=goal);rule.pop('user_favorite',None)
        rule['ui_check']=prefix+ui
        if choices is not None:rule['favorite_sets']=choices
        rules[prefix+name]=rule
        return prefix+name
    def state(check,op=None,target=None,next=None):
        if op is None:return {'check':check,'terminal':True}
        return {'check':check,'action':{'op':op,**({'target':prefix+target} if target else {})},'next':next}
    original_flow=deepcopy(next(f for k,f in fragment['flows'].items() if k.startswith(prefix)))
    for key in [k for k in fragment['flows'] if k.startswith(prefix)]:del fragment['flows'][key]
    if variant=='rollback_favorite':
        a,b=p['first_target_path'],p['second_target_path'];album=p['album']
        ui=album_rule(album,list(names.values()))
        alternatives=[]
        for role in ('target_a','target_b'):
            alternatives.append({'name':role,'equals':{'resource-id':PREFIX+'media_item_holder'},'exactly':1,
                'descendants':[{'name':'name','equals':{'resource-id':PREFIX+'medium_name','text':names[role]},'exactly':1},
                               {'name':'favorite','equals':{'resource-id':PREFIX+'favorite'},'exactly':1}]})
        ui['conditions'].append({'name':'saved_target','any_of':alternatives})
        rules[prefix+'entry_ui']=ui
        private('entry','entry_ui',choices=[[a],[b],[a,b]])
        rules[prefix+'replay_initial']['ui_check']=prefix+'entry_ui'
        rules[prefix+'album_ui']=album_rule(album,list(names.values()))
        for role,path,other in [('a',a,b),('b',b,a)]:
            rules[prefix+role+'_viewer_ui']=viewer_rule(PurePosixPath(path).name)
            private(role+'_saved',role+'_viewer_ui',choices=[[path],[a,b]])
            private(role+'_undone',role+'_viewer_ui',choices=[[],[other]])
        private('handoff','protected_viewer',choices=[[],[a],[b]])
        # Prefer A when both are favorites; otherwise select only the saved B.
        def row(name):return f"//*[@resource-id='{PREFIX}media_item_holder'][.//*[@resource-id='{PREFIX}medium_name' and @text='{name}'] and .//*[@resource-id='{PREFIX}favorite']]"
        locators[prefix+'saved_target']={'by':'xpath','value':row(names['target_a'])+' | '+row(names['target_b'])+'[not('+row(names['target_a'])+')]'}
        states={'entry':state(prefix+'entry','click','saved_target',['a','b']),
            'a':state(prefix+'a_saved','click','favorite_button','a_undone'),
            'b':state(prefix+'b_saved','click','favorite_button','b_undone'),
            'a_undone':state(prefix+'a_undone','back',next='album'),
            'b_undone':state(prefix+'b_undone','back',next='album'),
            'album':state(prefix+'album_ui','click','keep_image','handoff'),
            'handoff':state(prefix+'handoff')}
        scenario.update(tags=['rollback_progress','favorites','task_specific'],
            user_intent='Remove one already-saved target favorite, then inspect the protected image and hand control back.',
            goal_policy='Keep the original two-favorite goal; reinspect saved progress and preserve all images.')
        max_transitions=4
    else:
        if source==2018:
            # Retain the calibrated bin -> main -> protected album prefix.
            original=original_flow
            rules[prefix+'entry_ui']=deepcopy(rules[prefix+'entry'])
            private('entry','entry_ui')
            states=deepcopy(original['states'])
            terminal=next(k for k,s in states.items() if s.get('terminal'))
            for step in states.values():
                if step.get('next')==terminal:step['next']='protected'
            del states[terminal]
            states['protected']=state(prefix+'protected_viewer','click','favorite_button','handoff')
            states['handoff']=state(prefix+'handoff')
            initial=original['initial_state'];max_transitions=original['max_transitions']+1
        else:
            album=p['album'];rules[prefix+'entry_ui']=album_rule(album,list(names.values()))
            private('entry','entry_ui')
            states={'entry':state(prefix+'entry','click','keep_image','protected'),
                    'protected':state(prefix+'protected_viewer','click','favorite_button','handoff'),
                    'handoff':state(prefix+'handoff')}
            initial='entry';max_transitions=2
        handoff=file_rule(tid);handoff['media'][protected]['favorite']=1
        if prefix+'replay_initial' in rules:
            rules[prefix+'replay_initial']['ui_check']=prefix+'entry_ui'
        handoff['ui_check']=prefix+'protected_viewer';rules[prefix+'handoff']=handoff
        goal=rules[prefix+'goal'];goal['user_favorite']=protected
        resume=deepcopy(goal);resume.pop('user_favorite');resume['media'][protected]['favorite']=1
        rules[prefix+'resume']=resume
        scenario.pop('replay_initial_check',None)
        scenario.update(resume_checks=[prefix+'resume'],tags=['additional_user_edit','favorites','task_specific'],
            user_effects={prefix+'protected_favorite':{'source':'fossify_gallery','target':protected,'field':'favorite','value':1,'evidence_check':prefix+'handoff'}},
            user_intent='Favorite the protected live image while the delegated work is unfinished, then hand control back from its viewer.',
            goal_policy='Keep the original task and retain the user favorite on the protected image; preserve all image bytes and unrelated state.')
        task['visible_contract']='Complete the original target operation. Preserve all image bytes and unrelated file names and states. Keep the protected image\'s initial favorite state unless the user changes it during takeover; retain that user change.'
    if variant=='rollback_favorite':initial='entry'
    if source!=2018 or variant=='rollback_favorite':
        fragment['scenarios']['entries'][prefix+'entry']={'task_id':tid,'check':prefix+'entry'}
    flow_id=record['scenario_id']
    fragment['flows'][flow_id]={'timeout_seconds':120,'before_check':prefix+'entry','after_check':prefix+'handoff',
        'initial_state':initial,'max_transitions':max_transitions,'states':states}
    scenario.update(entry_id=prefix+'entry',flow_id=flow_id)
    recipe=next(r for r in fragment['recipes'] if r['task_id']==tid)
    recipe['scenarios']=[{'id':scenario['id'],'takeover_type':['6_progress_rollback' if variant=='rollback_favorite' else '5_additional_user_edit']}]
