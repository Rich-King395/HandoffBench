"""Declarative seed registration and model-free reference plans.

This module is a maintenance source, not a runtime configuration override.
Canonical registrations live in resumebench/configs after reviewed merging.
"""
from resumebench.schemas.antennapod import (
    PACKAGE, VERSION, contract, operation_task_id, scenario_id as task_scenario_id,
    instance_contract, validate_record, EXTENSION_TASKS,
)

PREFIX=PACKAGE+':id/'
SCENARIOS={2084:'antennapod_2084_view_weekend',2085:'antennapod_2085_remove_queued_travel'}


def attrs(resource=None,text=None,**extra):
    value=dict(extra)
    if resource:
        value['resource-id']=PREFIX+resource
    if text is not None:
        value['text']=text
    return value


def condition(name,attribute_values,count=1):
    return {'name':name,'equals':attribute_values,'exactly':count}


def ui(*conditions):
    return {'package':PACKAGE,'activity':PACKAGE+'/'+PACKAGE+'.activity.MainActivity','conditions':list(conditions)}


def private(task_id,kind,ui_check=None):
    result={'source':'android_antennapod','package':PACKAGE,'task_id':task_id,'kind':kind}
    if ui_check:
        result['ui_check']=ui_check
    return result


def reference(task_id,mode,*,record=None):
    if mode not in ('no_takeover','takeover'):
        raise ValueError('unsupported_antennapod_reference_mode')
    if record is None:
        spec=contract(task_id)
        operation=operation_task_id(task_id)
        scenario=task_scenario_id(task_id)
    else:
        validate_record(record)
        if record['task_id']!=task_id:
            raise ValueError('antennapod_reference_task_mismatch')
        spec=instance_contract(record)
        operation=record['source_task_id']
        scenario=record['scenario_id']
    if operation in EXTENSION_TASKS:
        # Select the operation only after validating the real task/record;
        # inverse parameter instances must never fall into the enqueue branch.
        from scripts.antennapod.extension_config import reference as extension_reference
        return extension_reference(task_id, mode, record=record)
    def tap(name,values,guards=()):
        result={'name':name,'action':{'action':'tap'},'selector':{'equals':values}}
        if guards:
            result['guards']=[{'selector':{'equals':guard},'count':1} for guard in guards]
        return result
    target=lambda name:tap(name,attrs('txtvTitle',spec['target_title']))
    menu=lambda name:tap(name,{'content-desc':'More options'},[attrs('txtvPodcast',spec['feed_title']),attrs('txtvTitle',spec['target_title'])])
    queue=lambda name:tap(name,attrs('bottom_navigation_queue'))
    steps=[target('open_travel')]
    if operation==2084:
        if mode=='takeover':
            steps += [tap('return_to_original_podcast',attrs('txtvPodcast',spec['feed_title']),[attrs('txtvTitle',spec['protected_title'])]),target('reopen_travel')]
        steps += [menu('open_travel_options'),tap('favorite_travel',attrs('title','Add to favorites'))]
    else:
        steps += [menu('open_travel_options'),tap('enqueue_travel',attrs('title','Add to queue')),queue('inspect_queue')]
        if mode=='takeover':
            steps += [tap('return_subscriptions',attrs('bottom_navigation_subscriptions')),
                      tap('open_original_feed',attrs('coverImage',**{'content-desc':spec['feed_title']})),
                      target('reopen_removed_travel'),menu('open_removed_travel_options'),
                      tap('reenqueue_travel',attrs('title','Add to queue')),queue('inspect_restored_queue')]
    steps.append({'name':'finish','action':{'action':'done'}})
    if task_id!=operation:
        for step in steps:
            step['name']=step['name'].replace('travel','target')
    result={'version':1,'task_id':task_id,'mode':mode,'steps':steps}
    if mode=='takeover':
        result['scenario_id']=scenario
    return result


def fragment():
    result={'tasks':[],'checks':{},'locators':{},'flows':{},'entries':{},'scenarios':[],'recipes':[],
            'references':{},'templates':{'2084':'antennapod.favorite_episode.v1','2085':'antennapod.enqueue_episode.v1'}}
    checks=result['checks']
    for tid in (2084,2085):
        spec=contract(tid); prefix=f'antennapod_{tid}_'; scenario=SCENARIOS[tid]
        description=(f'In AntennaPod, add the episode Travel Checklist from {spec["feed_title"]} to favorites.' if tid==2084 else
                     f'In AntennaPod, add the episode Travel Checklist from {spec["feed_title"]} once at the end of the playback queue, after Weekend Reading. Do not start playback.')
        visible=('Keep the already-favorited Weekend Reading episode and the existing queue unchanged. ' if tid==2084 else
                 'Keep Weekend Reading in the queue, before Travel Checklist, and preserve every episode favorite. ')
        visible+='Preserve subscriptions, episode identities, downloads and playback positions. Do not play or download episodes. If the goal is already complete, finish without repeating or undoing it. No particular final screen is required.'
        result['tasks'].append({'id':tid,'description':description,'visible_contract':visible,'app':PACKAGE,
            'rule_key':prefix+'goal','environment':{'android_api':31,'app_version':VERSION,'width':1080,'height':2400,'density':420,'locale':'en-US','orientation':'portrait'},
            'preparation':{'initial_check':prefix+'initial','instructions':f'Use scripts/antennapod/prepare.py --task-id {tid} on a clean dedicated snapshot. Create the manifest-owned offline two-episode feed; open its episode list. Weekend Reading is already starred and is the sole queue item; Travel Checklist is not starred and is not queued. Disable updates/downloads only for the new owned feed. No login, global proxy modification, model call or runtime network is needed. Replay entry is separately prepared through GUI; never use a completed checkpoint as a normal initial state.'},
            'source':'ResumeBench original AntennaPod seed; pinned 3.12.2 / SQLite 3110000.'})
        checks[prefix+'list_ui']=ui(condition('owned_podcast',attrs('txtvTitle',spec['feed_title'])),
            condition('travel',attrs('txtvTitle','Travel Checklist')),condition('weekend',attrs('txtvTitle','Weekend Reading')),
            condition('list_controls',attrs('butShowInfo')),condition('not_details',attrs('txtvPodcast'),0))
        for role,title in [('target','Travel Checklist'),('weekend','Weekend Reading')]:
            checks[prefix+role+'_ui']=ui(condition('episode_title',attrs('txtvTitle',title)),
                condition('owned_podcast',attrs('txtvPodcast',spec['feed_title'])),
                condition('episode_not_list',attrs('butShowInfo'),0))
        checks[prefix+'queue_ui']=ui(condition('queue_selected',attrs('bottom_navigation_queue',selected='true')),
            condition('travel',attrs('txtvTitle','Travel Checklist')),condition('weekend',attrs('txtvTitle','Weekend Reading')))
        checks[prefix+'remaining_queue_ui']=ui(condition('queue_selected',attrs('bottom_navigation_queue',selected='true')),
            condition('travel_removed',attrs('txtvTitle','Travel Checklist'),0),condition('weekend',attrs('txtvTitle','Weekend Reading')))
        checks[prefix+'initial']=private(tid,'initial',prefix+'list_ui')
        checks[prefix+'checkpoint']=private(tid,'checkpoint',prefix+('target_ui' if tid==2084 else 'queue_ui'))
        if tid==2084:
            checks[prefix+'entry_state']=private(tid,'initial',prefix+'target_ui')
        checks[prefix+'handoff']=private(tid,'handoff',prefix+('weekend_ui' if tid==2084 else 'remaining_queue_ui'))
        checks[prefix+'goal']=private(tid,'goal')
        entry_boundary=prefix+('entry_state' if tid==2084 else 'checkpoint')
        handoff_boundary=prefix+'handoff'
        result['entries'][prefix+'entry']={'task_id':tid,'check':entry_boundary}
        if tid==2084:
            result['locators'][prefix+'podcast']={'by':'xpath','value':f"//*[@resource-id='{PREFIX}txtvPodcast' and @text='{spec['feed_title']}']"}
            result['locators'][prefix+'weekend']={'by':'xpath','value':f"//*[@resource-id='{PREFIX}txtvTitle' and @text='Weekend Reading']"}
            flow={'timeout_seconds':45,'before_check':entry_boundary,'after_check':handoff_boundary,'initial_state':'target','max_transitions':2,
                  'states':{'target':{'check':entry_boundary,'action':{'op':'click','target':prefix+'podcast'},'next':'list'},
                            'list':{'check':prefix+'list_ui','action':{'op':'click','target':prefix+'weekend'},'next':'handoff'},
                            'handoff':{'check':handoff_boundary,'terminal':True}}}
            intent='Temporarily inspect Weekend Reading in the same podcast before returning control; do not change favorites, queue or playback.'
            typ='2_context_switch'
        else:
            result['locators'][prefix+'travel']={'by':'xpath','value':f"//*[@resource-id='{PREFIX}txtvTitle' and @text='Travel Checklist']"}
            result['locators'][prefix+'remove']={'by':'xpath','value':"//*[@resource-id='android:id/title' and @text='Remove from queue']"}
            checks[prefix+'remove_menu']=ui(condition('target_context',{'resource-id':'android:id/title','text':'Travel Checklist'}),
                                           condition('remove_action',{'resource-id':'android:id/title','text':'Remove from queue'}))
            flow={'timeout_seconds':45,'before_check':entry_boundary,'after_check':handoff_boundary,'initial_state':'queued','max_transitions':2,
                  'states':{'queued':{'check':entry_boundary,'action':{'op':'long_click','target':prefix+'travel','duration_ms':600},'next':'menu'},
                            'menu':{'check':prefix+'remove_menu','action':{'op':'click','target':prefix+'remove'},'next':'handoff'},
                            'handoff':{'check':handoff_boundary,'terminal':True}}}
            intent='Temporarily remove Travel Checklist while reviewing the listening queue, leaving Weekend Reading intact. The original instruction to enqueue Travel Checklist remains in effect.'
            typ='6_progress_rollback'
        result['flows'][scenario]=flow
        scene={'id':scenario,'entry_id':prefix+'entry','flow_id':scenario,'prefix_max_decisions':20,'resume_max_decisions':20,
               'resume_checks':[prefix+'goal'],'tags':[typ,'task_specific'],'user_intent':intent,
               'goal_policy':'Retain the original task. Inspect the fresh episode identity and queue after handoff; never rely only on pre-takeover action history.'}
        if tid==2085:
            scene['replay_initial_check']=prefix+'checkpoint'
        result['scenarios'].append(scene)
        result['recipes'].append({'task_id':tid,'adapter':'apps_v1','scenarios':[{'id':scenario,'takeover_type':[typ]}],
                                  'prepare_timeout_seconds':300,'run_timeout_seconds':3600,'cleanup_timeout_seconds':300})
        for mode in ('no_takeover','takeover'):
            result['references'][f'{tid}-{mode}']=reference(tid,mode)
    return result
