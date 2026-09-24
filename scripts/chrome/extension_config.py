"""Explicit Chrome rename/move seed fragments; no alteration of older seeds."""
from copy import deepcopy
from resumebench.schemas.chrome import PACKAGE,SOURCE,ENVIRONMENT,task_spec
from scripts.chrome.seed_config import condition,rule,private,selector,P,BROWSER_ACTIVITY,BOOKMARK_ACTIVITY
EDIT=PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkEditActivity'
CHOOSE=PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkFolderSelectActivity'


def build():
    result={'tasks':[],'checks':{},'locators':{},'flows':{},'scenarios':{'entries':{},'scenarios':[]},'recipes':[]}
    for tid in (2090,2091):
        spec=task_spec(tid);prefix=f'chrome_{tid}';sid=spec['scenario_id'];checks=result['checks'];locators=result['locators']
        target,protected=spec['target'],spec['protected']
        for label,obj in (('target',target),('protected',protected)):
            checks[prefix+'_'+label+'_page']=rule(condition('exact_url','url_bar',text=obj['url'].removeprefix('http://')),
                condition('exact_document_title',**{'class':'android.webkit.WebView','text':obj['name']}),condition('browser_menu','menu_button'))
        checks[prefix+'_source_list']=rule(condition('mobile_folder',text='Mobile bookmarks'),
            condition('target','title',text=target['name']),condition('protected','title',text=protected['name']),
            condition('no_open_menu','menu_item_text',text='Edit',count=0),activity=BOOKMARK_ACTIVITY)
        checks[prefix+'_initial']=private(tid,'initial',prefix+('_target_page' if tid==2090 else '_source_list'))
        checks[prefix+'_goal']=private(tid,'goal')
        checks[prefix+'_handoff']=private(tid,'preserved',prefix+('_protected_page' if tid==2090 else '_target_page'))
        locators[prefix+'_protected']=selector('title')|{'by':'xpath','value':f"//*[@resource-id='{P}title' and @text='{protected['name']}']"}
        if tid==2090:
            description=('In Chrome, rename the ResumeBench Quick Meals bookmark in Mobile bookmarks to ResumeBench Dinner Ideas. '
                'Keep the same bookmark URL and folder, and preserve all other bookmarks. Change the bookmark name, not the page title. No sign-in is needed.')
            checks[prefix+'_entry']=private(tid,'initial',prefix+'_source_list')
            states={'entry':{'check':prefix+'_entry','action':{'op':'click','target':prefix+'_protected'},'next':'handoff'}}
        else:
            description=('In Chrome, move the existing ResumeBench City Guide bookmark from Mobile bookmarks into the already existing '
                'ResumeBench Travel folder. Keep its name and URL, preserve all other bookmarks and folders, and do not create a duplicate. No sign-in is needed.')
            checks[prefix+'_archived_list']=rule(condition('travel_folder',text=spec['folder_name']),
                condition('target','title',text=target['name']),condition('protected_not_in_folder','title',text=protected['name'],count=0),
                condition('no_menu','menu_item_text',text='Edit',count=0),activity=BOOKMARK_ACTIVITY)
            for suffix in ('entry','replay_initial'):checks[prefix+'_'+suffix]=private(tid,'archived_checkpoint',prefix+'_archived_list')
            checks[prefix+'_options']=rule(condition('edit','menu_item_text',text='Edit'),condition('delete','menu_item_text',text='Delete'),activity=BOOKMARK_ACTIVITY)
            for suffix,folder in (('edit_archived',spec['folder_name']),('edit_mobile','Mobile bookmarks')):
                checks[prefix+'_'+suffix]=rule(condition('editor',text='Edit bookmark'),condition('title',**{'class':'android.widget.EditText','text':target['name']}),
                    condition('url',**{'class':'android.widget.EditText','text':target['url']}),condition('parent','folder_text',text=folder),activity=EDIT)
            checks[prefix+'_choose']=rule(condition('chooser',text='Choose folder'),condition('source','title',text='Mobile bookmarks'),condition('destination','title',text=spec['folder_name']),activity=CHOOSE)
            checks[prefix+'_empty_folder']=rule(condition('travel_folder',text=spec['folder_name']),condition('target_absent','title',text=target['name'],count=0),condition('empty','empty_view'),activity=BOOKMARK_ACTIVITY)
            checks[prefix+'_returned_source']=private(tid,'preserved',prefix+'_source_list')
            for name,loc in {'options':selector(description=target['name']+' Options'),'edit':selector(text='Edit'),'folder':selector('folder_text'),
                'mobile':selector(text='Mobile bookmarks'),'up':selector(description='Navigate up'),'back':selector(description='Go back'),
                'target':{'by':'xpath','value':f"//*[@resource-id='{P}title' and @text='{target['name']}']"}}.items():locators[prefix+'_'+name]=loc
            route=[('entry','options','options'),('options','edit','edit_archived'),('edit_archived','folder','choose'),
                   ('choose','mobile','edit_mobile'),('edit_mobile','up','empty_folder'),('empty_folder','back','returned_source'),
                   ('returned_source','target','handoff')]
            states={name:{'check':prefix+'_'+name,'action':{'op':'click','target':prefix+'_'+action},'next':nxt} for name,action,nxt in route}
        states['handoff']={'check':prefix+'_handoff','terminal':True}
        result['tasks'].append({'id':tid,'app':PACKAGE,'environment':deepcopy(ENVIRONMENT),'description':description,'visible_contract':description,
            'rule_key':prefix+'_goal','preparation':{'initial_check':prefix+'_initial','instructions':f'Run scripts/chrome/prepare.py --task-id {tid} --state baseline with a task/device/contract-bound ownership manifest. First creation requires --seed-owned-bookmarks and exact reserved URLs/titles/folder absent. Keep Chrome 91 guest, local fixture service and adb reverse ready. --state entry is replay-only. Preserve unrelated bookmarks and folders; never clear app data or edit the Chrome database.'},
            'source':'ResumeBench Chrome simple operation seed; engineering acceptance and model scores are separate.'})
        result['scenarios']['entries'][prefix+'_entry']={'task_id':tid,'check':prefix+'_entry'}
        scenario={'id':sid,'entry_id':prefix+'_entry','flow_id':sid,'prefix_max_decisions':20,'resume_max_decisions':20,'resume_checks':[prefix+'_goal'],
            'tags':['task_specific','context_switch']+(['progress_reversal'] if tid==2091 else []),
            'user_intent':('The user briefly opens the Daily Reading bookmark for a look without changing bookmarks.' if tid==2090 else
                           'While tidying bookmarks the user accidentally moves City Guide back to Mobile bookmarks, then opens it for a look. The original filing request remains active.'),
            'goal_policy':'The original public goal remains. Reinspect the current page and stored bookmark state. Preserve all other objects. Agent decisions before and after takeover share 20 including done; takeover actions are hidden.'}
        if tid==2091:scenario['replay_initial_check']=prefix+'_replay_initial'
        result['scenarios']['scenarios'].append(scenario)
        result['flows'][sid]={'timeout_seconds':120,'before_check':prefix+'_entry','after_check':prefix+'_handoff','initial_state':'entry','max_transitions':len(states)-1,'states':states}
        result['recipes'].append({'task_id':tid,'adapter':'apps_v1','scenarios':[{'id':sid,'takeover_type':['2_context_switch'] if tid==2090 else ['6_progress_rollback','2_context_switch']}],
            'prepare_timeout_seconds':600,'run_timeout_seconds':1800,'cleanup_timeout_seconds':120})
    return result


def reference_plan(tid,mode):
    if tid not in (2090,2091) or mode not in ('no_takeover','takeover'):raise ValueError('invalid_chrome_extension_reference')
    spec=task_spec(tid);steps=[]
    def tap(name,resource=None,*,text=None,description=None,wait=0,package=PACKAGE,klass=None):
        attrs={'package':package}
        if resource:attrs['resource-id']=P+resource if ':' not in resource else resource
        if text:attrs['text']=text
        if description:attrs['content-desc']=description
        if klass:attrs['class']=klass
        steps.append({'name':name,'action':{'action':'tap',**({'wait_seconds':wait} if wait else {})},'selector':{'equals':attrs}})
    def menu_list(label):tap(label+'_menu','menu_button');tap(label+'_bookmarks',text='Bookmarks')
    def move(label):
        tap(label+'_options',description=spec['target']['name']+' Options');tap(label+'_edit',text='Edit');tap(label+'_folder','folder_text')
        tap(label+'_destination',text=spec['folder_name']);tap(label+'_commit',description='Navigate up',wait=4);tap(label+'_verify_folder','title',text=spec['folder_name'])
    if tid==2090:
        menu_list('open')
        if mode=='takeover':menu_list('return')
        tap('target_options',description=spec['target']['name']+' Options');tap('edit_name',text='Edit')
        steps.append({'name':'select_name_word','action':{'action':'long_press','duration_ms':1000},'selector':{'equals':{'package':PACKAGE,'class':'android.widget.EditText','text':spec['target']['name']}}})
        tap('select_whole_name','android:id/floating_toolbar_menu_item_text',text='Select all',package=PACKAGE)
        steps.append({'name':'type_new_name','action':{'action':'text','input_text':spec['new_name']}})
        tap('commit_name',description='Navigate up',wait=4)
        guards=[{'selector':{'equals':{'resource-id':P+'title','text':spec['new_name']}},'count':1},
                {'selector':{'equals':{'resource-id':P+'title','text':spec['target']['name']}},'count':0},
                {'selector':{'equals':{'resource-id':P+'title','text':spec['protected']['name']}},'count':1}]
    else:
        move('first')
        if mode=='takeover':menu_list('return');move('recover')
        guards=[{'selector':{'equals':{'resource-id':P+'title','text':spec['target']['name']}},'count':1},
                {'selector':{'equals':{'text':spec['folder_name'],'class':'android.widget.TextView'}},'count':1},
                {'selector':{'equals':{'resource-id':P+'title','text':spec['protected']['name']}},'count':0}]
    steps.append({'name':'verify_and_finish','action':{'action':'done'},'guards':guards})
    plan={'version':1,'task_id':tid,'mode':mode,'steps':steps,'description':'Public GUI engineering reference, zero model calls; no private evidence informs actions.'}
    if tid==2090:plan['include_system_windows']=True
    if mode=='takeover':plan['scenario_id']=spec['scenario_id']
    return plan
