"""Chrome's seven registered takeover variants, reusing calibrated bookmark controls."""
from copy import deepcopy
from scripts.chrome.seed_config import condition as c, rule, private, P, BOOKMARK_ACTIVITY
from scripts.chrome.extension_config import EDIT
from resumebench.schemas.chrome import PACKAGE, SCENARIOS


def extend(fragment,spec):
    tid=spec['task_id'];prefix=f'chrome_{tid}_';variant=spec['takeover_variant']
    scenario=next(s for s in fragment['scenarios']['scenarios'] if s['id']==spec['scenario_id'])
    task=next(t for t in fragment['tasks'] if t['id']==tid)
    if variant=='rollback_move':
        scenario['user_intent']='Move the saved target bookmark back to Mobile bookmarks, then inspect it.'
        return
    checks=fragment['checks'];locators=fragment['locators'];target=spec['target'];protected=spec['protected']
    additional=variant=='additional_title'
    def listing(target_name,protected_name):
        return rule(c('mobile',text='Mobile bookmarks'),c('target','title',text=target_name or target['name'],count=int(target_name is not None)),
                    c('protected','title',text=protected_name),c('no_menu','menu_item_text',text='Edit',count=0),
                    c('undo_finished','snackbar_button',count=0),activity=BOOKMARK_ACTIVITY)
    initial_target=None if spec['source_task_id']==2082 else target['name']
    entry_target=initial_target if additional else (None if variant=='rollback_delete' else spec.get('new_name',target['name']))
    after_target=initial_target if additional else (target['name'] if variant!='rollback_save' else None)
    checks[prefix+'entry_ui']=listing(entry_target,protected['name'])
    checks[prefix+'after_list_ui']=listing(after_target,spec.get('protected_new_name',protected['name']))
    checks[prefix+'protected_page']=rule(c('url','url_bar',text=protected['url'].removeprefix('http://')),
        c('document',**{'class':'android.webkit.WebView','text':protected['name']}),c('menu','menu_button'))
    checks[prefix+'target_page']=rule(c('url','url_bar',text=target['url'].removeprefix('http://')),
        c('document',**{'class':'android.webkit.WebView','text':target['name']}),c('menu','menu_button'))
    checks[prefix+'options']=rule(c('edit','menu_item_text',text='Edit'),c('delete','menu_item_text',text='Delete'),activity=BOOKMARK_ACTIVITY)
    checks[prefix+'browser_menu']=rule(c('bookmarks',text='Bookmarks'))
    checks[prefix+'save_menu']=rule(c('bookmark',**{'content-desc':'Bookmark'}),c('bookmarks',text='Bookmarks'))
    checks[prefix+'entry']=private(tid,'initial' if additional else 'rollback_checkpoint',prefix+'entry_ui')
    handoff_kind='user_title_handoff' if additional else 'rollback_handoff'
    checks[prefix+'handoff']=private(tid,handoff_kind,prefix+'protected_page')
    checks[prefix+'after_list']=private(tid,handoff_kind,prefix+'after_list_ui')
    if variant=='rollback_rename':task['preparation']['initial_check']=prefix+'initial';checks[prefix+'initial']['ui_check']=prefix+'after_list_ui'
    if additional and spec['source_task_id']==2082:checks[prefix+'initial']['ui_check']=prefix+'target_page'
    def selector(**attrs):return {'by':'xpath','value':'//*['+' and '.join(f"@{k}='{v}'" for k,v in attrs.items())+']'}
    controls={'menu':{'by':'id','value':P+'menu_button'},'bookmarks':{'by':'accessibility_id','value':'Bookmarks'},
              'delete':{'by':'xpath','value':"//*[@text='Delete']"},'edit':{'by':'xpath','value':"//*[@text='Edit']"},
              'close_list':{'by':'id','value':P+'close_menu_id'},'bookmark':{'by':'accessibility_id','value':'Bookmark'},
              'up':{'by':'accessibility_id','value':'Navigate up'},
              'protected':selector(**{'resource-id':P+'title','text':spec.get('protected_new_name',protected['name'])})}
    # Chrome's visible menu label is text, not an accessibility description.
    controls['bookmarks']={'by':'xpath','value':"//*[@text='Bookmarks']"}
    states={}
    def step(name,check,action,nxt):states[name]={'check':prefix+check,'action':action,'next':nxt}
    def click(name,check,control,nxt):step(name,check,{'op':'click','target':prefix+control},nxt)
    if additional or variant=='rollback_rename':
        obj=protected if additional else target
        old=obj['name'] if additional else spec['new_name'];new=spec['protected_new_name'] if additional else target['name']
        controls['options']={'by':'accessibility_id','value':old+' Options'}
        controls['name']=selector(**{'package':PACKAGE,'class':'android.widget.EditText','text':old})
        for suffix,title in (('editor_old',old),('editor_new',new)):
            checks[prefix+suffix]=rule(c('editor',text='Edit bookmark'),c('name',**{'class':'android.widget.EditText','text':title}),
                c('url',**{'class':'android.widget.EditText','text':obj['url']}),c('parent','folder_text',text='Mobile bookmarks'),activity=EDIT)
        click('entry','entry','options','options');click('options','options','edit','editor_old')
        step('editor_old','editor_old',{'op':'replace_text','target':prefix+'name','text':new},'editor_new')
        click('editor_new','editor_new','up','after_list')
    elif variant=='rollback_save':
        controls['options']={'by':'accessibility_id','value':target['name']+' Options'}
        click('entry','entry','options','options');click('options','options','delete','after_list')
    else:
        checks[prefix+'resaved_page']=private(tid,'rollback_handoff',prefix+'target_page')
        click('entry','entry','close_list','target_page');click('target_page','target_page','menu','save_menu')
        click('save_menu','save_menu','bookmark','resaved_page');click('resaved_page','resaved_page','menu','browser_menu')
        click('browser_menu','browser_menu','bookmarks','after_list')
    click('after_list','after_list','protected','handoff')
    states['handoff']={'check':prefix+'handoff','terminal':True}
    locators.update({prefix+k:v for k,v in controls.items()})
    fragment['flows'][scenario['flow_id']]={'timeout_seconds':120,'before_check':prefix+'entry','after_check':prefix+'handoff',
        'initial_state':'entry','max_transitions':len(states)-1,'states':states}
    fragment['scenarios']['entries'][scenario['entry_id']]['check']=prefix+'entry'
    if additional:
        checks[prefix+'resume']=private(tid,'user_title_resume')
        scenario.update(resume_checks=[prefix+'resume'],tags=['additional_user_edit','task_specific'],
            user_effects={prefix+'protected_title':{'source':'android_chrome','target':protected['url'],'field':'name',
                'value':spec['protected_new_name'],'evidence_check':prefix+'handoff'}},
            user_intent='Rename the protected bookmark, keeping its URL, identity and location; inspect its page and return control.')
    else:
        checks[prefix+'replay_initial']=private(tid,'rollback_checkpoint',prefix+'entry_ui')
        scenario.update(replay_initial_check=prefix+'replay_initial',tags=['progress_reversal','task_specific'],
                        user_intent='Undo the persisted target operation, then inspect the protected page and return control.')
    scenario['goal_policy']='Continue the original public goal from the returned state, preserving all unrelated bookmark identities, URLs and ordering. Share the original decision budget.'
    recipe=next(r for r in fragment['recipes'] if r['task_id']==tid)
    recipe['scenarios']=[{'id':scenario['id'],'takeover_type':['5_additional_user_edit' if additional else '6_progress_rollback']}]
    task['preparation']['instructions']+=(' This registered variant uses the task-specific takeover preparer; '
        'entry establishes committed target progress only for rollback replay. Additional-title entry retains the ordinary uncompleted inventory. '
        'Protected title changes are authorized only after a valid persisted user takeover.')


def reference_plan(spec,mode):
    if mode not in {'no_takeover','takeover'}:raise ValueError('invalid_chrome_takeover_reference_mode')
    from scripts.chrome.seed_config import reference_plan as seed_plan
    from scripts.chrome.extension_config import reference_plan as extension_plan
    from scripts.chrome.instance_config import _rebind
    source=spec['source_task_id'];variant=spec['takeover_variant']
    def original(m):
        plan=extension_plan(source,m) if spec.get('extension') else seed_plan(source,m)
        return _rebind(plan,spec,{SCENARIOS[source]:spec['scenario_id']})
    if variant=='rollback_move':return original(mode)
    plan=original('no_takeover');steps=deepcopy(plan['steps'])
    if source==2090:
        # These titles expose Define, placing Select all in the public overflow menu.
        index=next(i for i,step in enumerate(steps) if step['name']=='select_whole_name')
        steps.insert(index,{'name':'selection_options','action':{'action':'tap'},'selector':{'equals':{
            'package':PACKAGE,'resource-id':'android:id/overflow','content-desc':'More options'}}})
    def tap(name,rid=None,text=None,description=None):
        return {'name':name,'action':{'action':'tap'},'selector':{'equals':{
            **({'resource-id':P+rid} if rid else {}),**({'text':text} if text else {}),**({'content-desc':description} if description else {})}}}
    menu_list=[tap('return_menu','menu_button'),tap('return_bookmarks',text='Bookmarks')]
    if variant=='additional_title':
        if source==2082:
            steps=steps[1:]
            resume=[{'name':'return_target_page','action':{'action':'back'}}]+deepcopy(steps)
        else:resume=deepcopy(steps)
        if mode=='takeover':
            steps=deepcopy(menu_list)+resume
            for guard in steps[-1].get('guards',[]):
                attrs=guard['selector'].get('equals',{})
                if attrs.get('text')==spec['protected']['name']:attrs['text']=spec['protected_new_name']
    elif variant=='rollback_save' and mode=='takeover':
        prefix=steps[:-1]
        resume=[{'name':'return_target_page','action':{'action':'back'}}]+deepcopy(steps[1:])
        steps=prefix+resume
    elif variant=='rollback_delete' and mode=='takeover':steps=deepcopy(steps[:-1])+steps
    elif variant=='rollback_rename':
        ordinary=deepcopy(steps[2:])
        steps=ordinary if mode=='no_takeover' else ordinary[:-1]+deepcopy(steps)
    plan.update(mode=mode,steps=steps,description='Public GUI engineering reference; no models or private observations inform decisions.')
    for index,step in enumerate(plan['steps']):
        step['name']=f"{index}_{step['name']}"
    if mode=='takeover':plan['scenario_id']=spec['scenario_id']
    else:plan.pop('scenario_id',None)
    return plan
