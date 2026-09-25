"""Save-article instances with a bounded, persisted reading-list description edit.

The operation goal and original article memberships stay unchanged. Unlike the
legacy context-switch flow, this variant saves only the destination description.
"""
from copy import deepcopy

PACKAGE = 'org.wikipedia'
HOME = PACKAGE + '/' + PACKAGE + '.DefaultIcon'
SEARCH = PACKAGE + '/' + PACKAGE + '.search.SearchActivity'
LIST = PACKAGE + '/' + PACKAGE + '.readinglist.ReadingListActivity'
PREFIX = PACKAGE + ':id/'


def apply_variant(result, record):
    tid, p, scenario_id = record['task_id'], record['parameters'], record['scenario_id']
    prefix = f'wikipedia_{tid}_'
    dest, value = p['lists']['destination'], p['user_added_description']
    task = result['tasks'][-1]
    task['visible_contract'] = (
        f"The English {p['target_article']['display_title']} article is already saved in {p['lists']['protected']}, "
        f"alongside {p['protected_article']['display_title']}. Add it to the existing empty {dest} collection exactly once. "
        f"Keep both original articles and all other collections and memberships. Preserve the original collection "
        f"identities and retain any description the user adds to {dest}. Do not rename collections or edit other "
        "metadata. Offline download completion and a particular final screen are not required.")
    scenario = result['scenarios']['scenarios'][-1]
    scenario.update(flow_id=scenario_id, tags=['additional_user_edit', 'task_specific'],
        user_intent=f'The user adds a short purpose description to {dest} and saves it, then returns control on that still-empty collection. The original article must still be added.',
        goal_policy='Keep the original save-article goal and all collection/member identities. Preserve the saved user description; takeover actions are absent from Agent history. Prefix and recovery share 20 decisions.')
    scenario['user_effects'] = {prefix+'destination_description': {
        'source': 'android_wikipedia', 'target': 'destination', 'field': 'description',
        'value': value, 'evidence_check': prefix+'handoff'}}
    recipe = result['recipes'][-1]
    recipe['scenarios'] = [{'id': scenario_id, 'takeover_type': ['5_additional_user_edit']}]
    checks = result['checks']
    for suffix in ('search_editor', 'search_results'):
        checks.pop(prefix+suffix, None)
    # Retain the article entry UI, but require the independent initial inventory.
    checks[prefix+'entry_ui'] = checks.pop(prefix+'entry')
    checks[prefix+'entry'] = {'source':'android_wikipedia', 'package':PACKAGE, 'task_id':tid,
                              'kind':'initial','ui_check':prefix+'entry_ui'}
    def condition(name, attrs, count=1):
        return {'name':name,'equals':attrs,'exactly':count}
    def check(name, activity, *conditions):
        checks[prefix+name]={'package':PACKAGE, 'activity':activity, 'conditions':list(conditions)}
        return prefix+name
    def rid(name, text=None, **extra):
        return {'resource-id':PREFIX+name, **({'text':text} if text is not None else {}), **extra}
    no_dialog = condition('no_edit_dialog',rid('text_input'),0)
    no_coachmark = condition('no_coachmark',rid('textView','Share this collection with others'),0)
    check('return_protected_list',LIST,
          condition('original_protected_collection',rid('item_title',p['lists']['protected'])),
          condition('original_target_member',rid('page_list_item_title',p['target_article']['display_title'])),
          condition('original_protected_member',rid('page_list_item_title',p['protected_article']['display_title'])),
          condition('exact_two_members',rid('page_list_item_title'),2),no_dialog,no_coachmark,
          condition('navigate_up',{'class':'android.widget.ImageButton','content-desc':'Navigate up','clickable':'true','enabled':'true'}))
    check('return_search',SEARCH,condition('search_input',rid('search_src_text')),
          condition('navigate_up',{'class':'android.widget.ImageButton','content-desc':'Navigate up','clickable':'true','enabled':'true'}))
    check('home_navigation',HOME,condition('saved_tab',rid('nav_tab_reading_lists',selected='false',clickable='true')),
          condition('no_search_input',rid('search_src_text'),0))
    check('saved_tabs',HOME,condition('saved_selected',rid('nav_tab_reading_lists',selected='true')),
          condition('collections',{'class':'android.widget.TextView','text':'Collections'}))
    check('owned_collection_row',HOME,condition('destination_row',{'class':'android.widget.TextView','text':dest}),
          condition('saved_selected',rid('nav_tab_reading_lists',selected='true')))
    # This measured popup owns the accessibility window and hides the list
    # title. It is reachable only after selecting the exact destination row or
    # saving the exact destination editor; dismissal never establishes handoff.
    check('list_coachmark',LIST,condition('share_balloon',rid('balloon')),
          condition('share_coachmark',rid('textView','Share this collection with others')),
          condition('got_it',rid('buttonView','Got it',clickable='true',enabled='true')),
          condition('no_editor',rid('text_input'),0))
    list_conditions=[condition('destination_title',rid('item_title',dest)),
                     condition('no_article_members',rid('page_list_item_title'),0),no_dialog,no_coachmark]
    check('empty_destination',LIST,*list_conditions)
    check('edit_menu',LIST,condition('edit_metadata',rid('title','Edit name/description')))
    check('description_editor',LIST,condition('original_title',rid('text_input',dest,**{'class':'android.widget.EditText'})),
          condition('description_field',rid('secondary_text_input',**{'class':'android.widget.EditText'})),
          condition('save',{'resource-id':'android:id/button1','text':'OK'}))
    check('description_draft',LIST,condition('original_title',rid('text_input',dest,**{'class':'android.widget.EditText'})),
          condition('user_description',rid('secondary_text_input',value,**{'class':'android.widget.EditText'})),
          condition('save',{'resource-id':'android:id/button1','text':'OK'}))
    check('handoff_ui',LIST,*list_conditions,condition('saved_user_description',rid('item_description',value)))
    checks[prefix+'handoff']={'source':'android_wikipedia','package':PACKAGE,'task_id':tid,
                            'kind':'user_edit_handoff','ui_check':prefix+'handoff_ui'}
    locators=result['locators']
    for suffix in ('article_search', 'search_editor', 'san_francisco_result'):
        locators.pop(prefix+suffix, None)
    for key, attrs in {
        'exit_search':{'class':'android.widget.ImageButton','content-desc':'Navigate up','clickable':'true','enabled':'true'},
        'exit_protected_list':{'class':'android.widget.ImageButton','content-desc':'Navigate up','clickable':'true','enabled':'true'},
        'saved_tab':rid('nav_tab_reading_lists'),
        'collections_tab':{'class':'android.widget.TextView','text':'Collections'},
        'destination_row':{'class':'android.widget.TextView','text':dest},
        'coachmark_ok':rid('buttonView','Got it'),
        'list_overflow':rid('item_overflow_menu'),
        'edit_menu':rid('title','Edit name/description'),
        'description_input':rid('secondary_text_input',**{'class':'android.widget.EditText'}),
        'save_description':{'resource-id':'android:id/button1','text':'OK'},
    }.items():
        # Task parameters are constrained to punctuation without quotes.
        locators[prefix+key]={'by':'xpath','value':'//*['+' and '.join(f'@{k}="{v}"' for k,v in attrs.items())+']'}
    def state(check_name, action, following, **options):
        return {'check':prefix+check_name,'action':action,'next':following,**options}
    def click(name): return {'op':'click','target':prefix+name}
    result['flows'].pop(prefix+'inspect_related_article',None)
    result['flows'][scenario_id]={'timeout_seconds':150,'before_check':prefix+'entry',
        'after_check':prefix+'handoff','initial_state':'entry','max_transitions':11,
        'states':{
            'entry':state('entry',{'op':'back'},['return_search','return_protected_list','home','saved']),
            'return_search':state('return_search',click('exit_search'),'home'),
            # Returning from Saved retains its selected tab, which is not clickable.
            'return_protected_list':state('return_protected_list',click('exit_protected_list'),'saved'),
            'home':state('home_navigation',click('saved_tab'),'saved'),
            'saved':state('saved_tabs',click('collections_tab'),'collections'),
            # Collection content appears before the delayed Share coachmark.
            # Settle after this one click, then select a successor from fresh UI.
            'collections':state('owned_collection_row',click('destination_row'),['coachmark','destination'],settle_seconds=4),
            'coachmark':state('list_coachmark',click('coachmark_ok'),'destination'),
            'destination':state('empty_destination',click('list_overflow'),'menu'),
            'menu':state('edit_menu',click('edit_menu'),'edit'),
            'edit':state('description_editor',{'op':'input','target':prefix+'description_input','text':value,'clear':True},'draft'),
            'draft':state('description_draft',click('save_description'),['after_save_coachmark','handoff'],settle_seconds=4),
            'after_save_coachmark':state('list_coachmark',click('coachmark_ok'),'handoff'),
            'handoff':{'check':prefix+'handoff','terminal':True}}}


def reference_plan(record, normal):
    """Public GUI route only: leave the edited list, reopen the original article."""
    result=deepcopy(normal)
    if result['mode']=='no_takeover':
        return result
    p=record['parameters']; dest=p['lists']['destination']
    def guard(attrs,count=1):return {'selector':{'equals':attrs},'count':count}
    steps=deepcopy(normal['steps'][:4])
    steps.extend([
        {'name':'return_from_target_collection','action':{'action':'back'},'guards':[
            guard({'resource-id':PREFIX+'item_title','text':dest}),
            guard({'resource-id':PREFIX+'page_list_item_title'},0),
            guard({'resource-id':PREFIX+'text_input'},0)]},
        {'name':'open_protected_collection','action':{'action':'tap'},'selector':{
            'equals':{'class':'android.widget.TextView','text':p['lists']['protected']}}},
        {'name':'open_original_saved_article','action':{'action':'tap'},'selector':{
            'equals':{'resource-id':PREFIX+'page_list_item_title','text':p['target_article']['display_title']}}},
    ])
    steps.extend(deepcopy(normal['steps'][4:]))
    result['steps']=steps
    result['scenario_id']=record['scenario_id']
    return result
