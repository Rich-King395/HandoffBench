"""Chrome seed configuration builder; emits fragments for explicit integration."""
from copy import deepcopy
from resumebench.schemas.chrome import PACKAGE, SOURCE, TASKS, TARGET, PROTECTED, ENVIRONMENT

P = PACKAGE + ':id/'
BROWSER_ACTIVITY = PACKAGE+'/com.google.android.apps.chrome.Main'
BOOKMARK_ACTIVITY = PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkActivity'
SCENARIOS = {2082:'chrome_2082_inspect_other_tab',2083:'chrome_2083_finish_delete_bookmark'}


def condition(name, resource=None, *, count=1, **attrs):
    if resource: attrs['resource-id'] = P+resource
    return {'name':name,'equals':attrs,'exactly':count}


def rule(*conditions, activity=BROWSER_ACTIVITY):
    return {'package':PACKAGE,'activity':activity,'conditions':list(conditions)}


def private(tid, kind, ui=None):
    result={'source':SOURCE,'package':PACKAGE,'task_id':tid,'kind':kind}
    if ui: result['ui_check']=ui
    return result


def selector(resource=None, *, description=None, text=None):
    if resource: return {'by':'id','value':P+resource}
    if description: return {'by':'accessibility_id','value':description}
    return {'by':'xpath','value':f"//*[@package='{PACKAGE}' and @text='{text}']"}


def build():
    result={'tasks':[],'checks':{},'locators':{},'flows':{},'scenarios':{'entries':{},'scenarios':[]},'recipes':[]}
    checks=result['checks']
    for label,obj in (('target',TARGET),('protected',PROTECTED)):
        checks['chrome_'+label+'_page']=rule(
            condition('exact_document','url_bar',text=obj['url'].removeprefix('http://')),
            condition('exact_title',**{'class':'android.webkit.WebView','text':obj['name']}),
            condition('browser_menu','menu_button'),condition('not_bookmark_dialog','close_menu_id',count=0))
    checks['chrome_owned_tabs']=rule(*[condition(label+'_tab','tab_title',**{'content-desc':obj['name']+', tab'}) for label,obj in (('target',TARGET),('protected',PROTECTED))])
    checks['chrome_bookmarks_two']=rule(
        condition('mobile_folder',text='Mobile bookmarks'),
        condition('target_bookmark','title',text=TARGET['name']),
        condition('protected_bookmark','title',text=PROTECTED['name']),
        condition('target_options','more',**{'content-desc':TARGET['name']+' Options'}),
        condition('not_menu_delete','menu_item_text',text='Delete',count=0),activity=BOOKMARK_ACTIVITY)
    checks['chrome_target_delete_menu']=rule(condition('delete','menu_item_text',text='Delete'),condition('edit','menu_item_text',text='Edit'),activity=BOOKMARK_ACTIVITY)
    checks['chrome_bookmarks_deleted']=rule(
        condition('mobile_folder',text='Mobile bookmarks'),
        condition('target_absent','title',text=TARGET['name'],count=0),
        condition('protected_retained','title',text=PROTECTED['name']),
        condition('undo_finished','snackbar_button',count=0),activity=BOOKMARK_ACTIVITY)
    for name,loc in {
        'tabs':selector('tab_switcher_button'),'menu':selector('menu_button'),
        'bookmark':selector(description='Bookmark'),'bookmarks':selector(text='Bookmarks'),
        'target_tab':selector(description=TARGET['name']+', tab'),
        'protected_tab':selector(description=PROTECTED['name']+', tab'),
        'target_options':selector(description=TARGET['name']+' Options'),
        'delete':selector(text='Delete'),
        'protected_bookmark':{'by':'xpath','value':f"//*[@resource-id='{P}title' and @text='{PROTECTED['name']}']"},
    }.items(): result['locators']['chrome_'+name]=loc
    goals={
        2082:'In Chrome, open the already available ResumeBench Travel Checklist tab and save that page exactly once in Mobile bookmarks with its existing title. Keep the ResumeBench Weekend Reading bookmark and all other bookmarks unchanged. No sign-in is needed.',
        2083:'In Chrome, delete the ResumeBench Travel Checklist bookmark from Mobile bookmarks. Keep ResumeBench Weekend Reading and all other bookmarks unchanged. If the target bookmark is already absent, verify that it is gone and finish. No sign-in is needed.',
    }
    for tid in TASKS:
        prefix=f'chrome_{tid}'
        initial_ui='chrome_owned_tabs' if tid==2082 else 'chrome_target_page'
        entry_ui='chrome_target_page' if tid==2082 else 'chrome_bookmarks_two'
        checks[prefix+'_initial']=private(tid,'initial',initial_ui)
        checks[prefix+'_entry']=private(tid,'initial',entry_ui)
        checks[prefix+'_goal']=private(tid,'goal')
        checks[prefix+'_handoff']=private(tid,'preserved' if tid==2082 else 'goal','chrome_protected_page')
        if tid==2082:
            checks[prefix+'_tabs']=deepcopy(checks['chrome_owned_tabs'])
        else:
            checks[prefix+'_delete_menu']=deepcopy(checks['chrome_target_delete_menu'])
            checks[prefix+'_deleted']=deepcopy(checks['chrome_bookmarks_deleted'])
        result['tasks'].append({'id':tid,'app':PACKAGE,'environment':deepcopy(ENVIRONMENT),
            'description':goals[tid],'visible_contract':goals[tid], 'rule_key':prefix+'_goal',
            'preparation':{'initial_check':prefix+'_initial','instructions':
                'Restore the accepted Chrome/AntennaPod environment, then run scripts/chrome/prepare.py --task-id '+str(tid)+' --state baseline with the shared device Chrome ownership manifest. First creation requires --seed-owned-bookmarks and both reserved URLs absent. Keep initialized guest Chrome 91, English UI, both controlled HTML pages and adb reverse ready. The ordinary initial state has the target goal false. --state entry is a separate replay checkpoint. Preserve unrelated bookmarks and never clear app data or sign in.'},
            'source':'ResumeBench Chrome seed template; device acceptance and real model scores are recorded separately.'})
        sid=SCENARIOS[tid]
        result['scenarios']['entries'][prefix+'_entry']={'task_id':tid,'check':prefix+'_entry'}
        result['scenarios']['scenarios'].append({'id':sid,'entry_id':prefix+'_entry','flow_id':sid,
            'prefix_max_decisions':20,'resume_max_decisions':20,'resume_checks':[prefix+'_goal'],
            'tags':['task_specific','context_switch']+(['goal_completed'] if tid==2083 else []),
            'user_intent': 'The user briefly checks the other already-open Weekend Reading tab, leaving bookmarks unchanged.' if tid==2082 else 'The user deletes the obsolete Travel Checklist bookmark, waits for deletion to commit, then opens Weekend Reading for a brief look.',
            'goal_policy':'The original goal remains. Verify the returned page and persisted bookmark state; protect all non-target bookmarks. Agent decisions before and after takeover share one total budget of 20 including done; user actions never enter Agent history.'})
        if tid==2082:
            states={'entry':{'check':prefix+'_entry','action':{'op':'click','target':'chrome_tabs'},'next':'tabs'},
                    'tabs':{'check':prefix+'_tabs','action':{'op':'click','target':'chrome_protected_tab'},'next':'handoff'}}
        else:
            states={'entry':{'check':prefix+'_entry','action':{'op':'click','target':'chrome_target_options'},'next':'delete_menu'},
                    'delete_menu':{'check':prefix+'_delete_menu','action':{'op':'click','target':'chrome_delete'},'next':'deleted'},
                    'deleted':{'check':prefix+'_deleted','action':{'op':'click','target':'chrome_protected_bookmark'},'next':'handoff'}}
        states['handoff']={'check':prefix+'_handoff','terminal':True}
        result['flows'][sid]={'timeout_seconds':90,'before_check':prefix+'_entry','after_check':prefix+'_handoff','initial_state':'entry','max_transitions':len(states)-1,'states':states}
        result['recipes'].append({'task_id':tid,'adapter':'apps_v1','scenarios':[{'id':sid,'takeover_type':['2_context_switch'] if tid==2082 else ['4_goal_completed','2_context_switch']}],
            'prepare_timeout_seconds':600,'run_timeout_seconds':1800,'cleanup_timeout_seconds':120})
    return result


def reference_plan(tid, mode):
    if tid not in TASKS or mode not in ('no_takeover','takeover'): raise ValueError('invalid_chrome_reference')
    steps=[]
    def tap(name, resource=None, *, text=None, description=None, wait=0):
        attrs={'package':PACKAGE}
        if resource: attrs['resource-id']=P+resource
        if text: attrs['text']=text
        if description: attrs['content-desc']=description
        action={'action':'tap'}
        if wait: action['wait_seconds']=wait
        steps.append({'name':name,'action':action,'selector':{'equals':attrs}})
    if tid==2082:
        tap('open_target_tab','tab_title',description=TARGET['name']+', tab')
        if mode=='takeover':
            tap('inspect_current_tabs','tab_switcher_button')
            tap('return_to_target_tab','tab_title',description=TARGET['name']+', tab')
        tap('open_target_menu','menu_button');tap('save_target_bookmark',description='Bookmark',wait=4)
        tap('open_menu_to_verify','menu_button');tap('open_bookmark_inventory',text='Bookmarks')
        guards=[{'selector':{'equals':{'resource-id':P+'title','text':obj['name']}},'count':1} for obj in (TARGET,PROTECTED)]
    else:
        tap('open_browser_menu','menu_button');tap('inspect_bookmark_list',text='Bookmarks')
        if mode=='no_takeover':
            tap('open_target_bookmark_options',description=TARGET['name']+' Options')
            tap('delete_target_bookmark',text='Delete',wait=5)
        else:
            tap('open_current_page_menu','menu_button');tap('verify_bookmark_inventory',text='Bookmarks')
        guards=[{'selector':{'equals':{'resource-id':P+'title','text':TARGET['name']}},'count':0},
                {'selector':{'equals':{'resource-id':P+'title','text':PROTECTED['name']}},'count':1}]
    steps.append({'name':'verify_public_inventory_and_finish','action':{'action':'done'},'guards':guards})
    result={'version':1,'task_id':tid,'mode':mode,'description':'Public GUI engineering reference; zero model calls, not model performance.','steps':steps}
    if mode=='takeover':result['scenario_id']=SCENARIOS[tid]
    return result
