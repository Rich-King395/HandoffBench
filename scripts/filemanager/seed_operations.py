"""Maintained configuration for create-directory and copy-file seed operations.

Public selectors are calibrated against Fossify File Manager 1.6.1. Task-scoped
file evidence stays outside reference observations and takeover decisions.
"""
from copy import deepcopy
import json
from pathlib import Path

from scripts.filemanager.fixtures import FIXTURES, PACKAGE
from scripts.filemanager.prepare import ENVIRONMENT, MAIN, PREFIX, visible_directory_rule

TASK_IDS = (2143, 2144)
SCENARIOS = {2143: 'filemanager_2143_fill_folder_name', 2144: 'filemanager_2144_complete_copy'}


def condition(name, suffix, *, count=1, **attributes):
    resource = suffix if ':' in suffix else PREFIX + suffix
    return {'name': name, 'equals': {'resource-id': resource, **attributes}, 'exactly': count}


def page_rule(conditions):
    return {'package': PACKAGE, 'activity': MAIN, 'conditions': conditions}


def baseline_rule(tid):
    if tid == 2143:
        return visible_directory_rule(['Internal', 'ResumeBench'], ['2143'], exact_inventory=False)
    names = ['keep.txt'] if tid == 2143 else ['Archive', 'Inbox', 'Protected']
    return visible_directory_rule(['Internal', 'ResumeBench', str(tid)], names)


def folder_dialog_rule(text):
    return page_rule([
        condition('create_title', 'alertTitle', text='Create new'),
        condition('folder_selected', 'dialog_radio_directory', checked='true'),
        condition('exact_name', 'item_title', text=text),
        condition('confirm', 'android:id/button1', text='OK', enabled='true'),
        condition('cancel', 'android:id/button2', text='Cancel'),
    ])


def picker_rule(parts, names, *, exact=True):
    conditions = [condition('picker_title', 'alertTitle', text='Select a folder'),
                  condition('one_picker', 'filepicker_holder'),
                  condition('picker_list', 'filepicker_list', scrollable='false'),
                  condition('confirm', 'android:id/button1', text='OK', enabled='true'),
                  condition('crumb_count', 'breadcrumb_text', count=len(parts))]
    conditions[-1]['within_resource_id'] = PREFIX + 'filepicker_breadcrumbs'
    for index, part in enumerate(parts):
        c = condition(f'crumb_{index}', 'breadcrumb_text', text=part, index=str(index))
        c['within_resource_id'] = PREFIX + 'filepicker_breadcrumbs'
        conditions.append(c)
    for index, name in enumerate(names):
        c = condition(f'row_{index}', 'list_item_holder', enabled='true', clickable='true')
        c['within_resource_id'] = PREFIX + 'filepicker_list'
        c['descendants'] = [condition('name', 'list_item_name', text=name)]
        conditions.append(c)
    if exact:
        c = condition('exact_inventory', 'list_item_holder', count=len(names))
        c['within_resource_id'] = PREFIX + 'filepicker_list'
        conditions.append(c)
    return page_rule(conditions)


def entry_rule(tid):
    if tid == 2143:
        return visible_directory_rule(['Internal','ResumeBench','2143'],['keep.txt'])
    return picker_rule(['Internal', 'ResumeBench', '2144', 'Archive'], ['keep.txt'])


def locator(suffix, *, text=None, within=None):
    resource = suffix if ':' in suffix else PREFIX + suffix
    result = {'by': 'id', 'value': resource} if text is None else {
        'by': 'xpath', 'value': f'.//*[@resource-id="{resource}" and @text="{text}"]'}
    if within:
        result['within'] = {'by': 'id', 'value': PREFIX + within}
    return result


def build():
    result = {'tasks': [], 'scenarios': {'entries': {}, 'scenarios': []},
              'flows': {}, 'locators': {}, 'checks': {}, 'recipes': []}
    c, l = result['checks'], result['locators']
    for tid in TASK_IDS:
        p = f'filemanager_{tid}'; spec = FIXTURES[tid]; sid = SCENARIOS[tid]
        root = f'/sdcard/ResumeBench/{tid}'
        description = (f'In File Manager, create an empty folder named Reports inside {root}.' if tid == 2143 else
            f'In File Manager, copy {root}/Inbox/receipt.txt to {root}/Archive/receipt.txt, keeping the source file in Inbox.')
        contract = ('Create exactly one empty Reports directory. Keep keep.txt unchanged and create no other files or folders. If the folder name is already filled in, confirm that name without appending it again.' if tid == 2143 else
            'Keep the original receipt.txt in Inbox and an identical copy in Archive. Preserve Archive/keep.txt and Protected/keep.txt unchanged. Create no duplicate or other files. If the copy is already complete, recognize it instead of copying again. No particular final page is required.')
        result['tasks'].append({'id': tid, 'app': PACKAGE, 'environment': deepcopy(ENVIRONMENT),
            'description': description, 'visible_contract': contract, 'rule_key': p+'_goal',
            'source': 'ResumeBench '+ ('filemanager.create_directory.v1' if tid == 2143 else 'filemanager.copy_file.v1') +' seed; device-calibrated public GUI and manifest-owned files.',
            'preparation': {'initial_check': p+'_home', 'instructions':
                f'Use scripts/filemanager/prepare.py --task-id {tid} outside Agent execution. Both modes start at the declared visible baseline with original fixture files (2143: ResumeBench parent; 2144: task directory). Standalone entry preparation opens the measured dialog through the public GUI; report entry-started trials separately. Retain the ownership manifest for reset and cleanup. Never clear app data or modify sibling directories. Private file inventories are initial and terminal evidence only.'}})
        initial = {'source': 'android_files', 'package': PACKAGE, 'root': root,
            'expectation': 'file_set', 'directories': deepcopy(spec['directories']),
            'files': {k: {'text': v} for k,v in spec['files'].items()}}
        goal = deepcopy(initial)
        goal['preserve_paths'] = list(spec['files'])
        if tid == 2143:
            goal['directories'] = ['.', 'Reports']
        else:
            goal['files']['Archive/receipt.txt'] = deepcopy(goal['files']['Inbox/receipt.txt'])
        c[p+'_baseline_ui'] = baseline_rule(tid)
        c[p+'_home'] = {**initial, 'ui_check': p+'_baseline_ui'}
        c[p+'_goal'] = goal
        c[p+'_entry'] = entry_rule(tid)
        result['scenarios']['entries'][p+'_entry'] = {'task_id':tid,'check':p+'_entry'}
        result['recipes'].append({'task_id':tid,'adapter':'apps_v1', 'scenarios':[{'id':sid,
            'takeover_type':['3_partial_completion' if tid==2143 else '4_goal_completed']}],
            'prepare_timeout_seconds':1200,'run_timeout_seconds':3600,'cleanup_timeout_seconds':1200})
        result['scenarios']['scenarios'].append({'id':sid,'entry_id':p+'_entry','flow_id':sid,
            'prefix_max_decisions':20,'resume_max_decisions':20,'resume_checks':[p+'_goal'],
            'tags':['partial_completion' if tid==2143 else 'goal_completed','task_specific'],
            'user_intent':('When the Agent opens the task directory, the user opens Create new, types Reports with Folder selected, then hands back the unconfirmed dialog for the Agent to finish.' if tid==2143 else
                'The user finishes copying the receipt to Archive, then checks the Protected directory and hands control back.'),
            'goal_policy':('Keep the original folder-creation goal. From the fully identified task directory open the creation dialog, fill the folder name and do not confirm creation. The Agent must confirm the existing text once and preserve keep.txt.' if tid==2143 else
                'Keep the original copy goal and the source receipt. Confirm the chosen Archive destination, check that Inbox retains receipt.txt and Archive contains the new copy, then navigate to Protected without opening its file. The Agent must inspect actual directory contents, avoid another copy, and preserve all protected files.')})
    l['filemanager_2143_name'] = locator('item_title')
    c['filemanager_2143_handoff'] = folder_dialog_rule('Reports')
    c['filemanager_2143_created'] = visible_directory_rule(['Internal','ResumeBench','2143'],['Reports','keep.txt'])
    l['filemanager_2143_add'] = locator('items_fab')
    c['filemanager_2143_dialog'] = folder_dialog_rule('Title')
    result['flows'][SCENARIOS[2143]] = {'timeout_seconds':60,'before_check':'filemanager_2143_entry',
        'after_check':'filemanager_2143_handoff','initial_state':'directory','max_transitions':2,
        'states':{'directory':{'check':'filemanager_2143_entry','action':{'op':'click','target':'filemanager_2143_add'},'next':'empty'},
                  'empty':{'check':'filemanager_2143_dialog','action':{'op':'input','target':'filemanager_2143_name','text':'Reports','clear':True},'next':'ready'},
                  'ready':{'check':'filemanager_2143_handoff','terminal':True}}}
    c['filemanager_2144_source_after_copy'] = visible_directory_rule(['Internal','ResumeBench','2144','Inbox'],['receipt.txt'])
    c['filemanager_2144_root_after_copy'] = baseline_rule(2144)
    c['filemanager_2144_archive_after_copy'] = visible_directory_rule(['Internal','ResumeBench','2144','Archive'],['receipt.txt','keep.txt'])
    c['filemanager_2144_handoff'] = visible_directory_rule(['Internal','ResumeBench','2144','Protected'],['keep.txt'])
    l['filemanager_2144_confirm'] = locator('android:id/button1')
    l['filemanager_2144_task_crumb'] = locator('breadcrumb_text',text='2144',within='breadcrumbs')
    l['filemanager_2144_archive'] = locator('item_name',text='Archive',within='items_list')
    l['filemanager_2144_protected'] = locator('item_name',text='Protected',within='items_list')
    result['flows'][SCENARIOS[2144]] = {'timeout_seconds':90,'before_check':'filemanager_2144_entry',
        'after_check':'filemanager_2144_handoff','initial_state':'destination','max_transitions':5,
        'states':{'destination':{'check':'filemanager_2144_entry','action':{'op':'click','target':'filemanager_2144_confirm'},'next':'copied'},
            'copied':{'check':'filemanager_2144_source_after_copy','action':{'op':'click','target':'filemanager_2144_task_crumb'},'next':'root'},
            'root':{'check':'filemanager_2144_root_after_copy','action':{'op':'click','target':'filemanager_2144_archive'},'next':'verify_copy'},
            'verify_copy':{'check':'filemanager_2144_archive_after_copy','action':{'op':'click','target':'filemanager_2144_task_crumb'},'next':'return_root'},
            'return_root':{'check':'filemanager_2144_root_after_copy','action':{'op':'click','target':'filemanager_2144_protected'},'next':'handoff'},
            'handoff':{'check':'filemanager_2144_handoff','terminal':True}}}
    return result


def prepare_entry(worker):
    """Open the measured entry using reference GUI actions, with no private progress writes."""
    from resumebench.agents.reference import ReferenceAgent
    import time
    plan = reference_plan(worker.task_id, 'no_takeover')
    agent = ReferenceAgent(plan)
    count = len(reference_prefix(worker.task_id))
    for index in range(count):
        deadline = min(worker.deadline, time.monotonic() + 25)
        last_error = None
        while time.monotonic() < deadline:
            path = worker.directory / 'captures' / f'{len(worker.report["captures"]):03d}_entry_prefix_{index}'
            state = worker.device.capture(path, deadline=deadline)
            worker.report['captures'].append(str(path))
            try:
                action = agent.decide(state, '', [])
                break
            except ValueError as exc:
                last_error = exc
                time.sleep(.3)
        else:
            raise ValueError(f'Entry preparation GUI prefix did not match step {index}: {last_error}')
        receipt = worker.device.execute(action, deadline=worker.deadline)
        worker.report['actions'].append({'scope':'public_gui_entry_preparation','action':action,'result':receipt})
        if receipt is False or (isinstance(receipt,dict) and receipt.get('success') is False):
            raise ValueError('Entry preparation GUI action failed')


if __name__ == '__main__':
    print(json.dumps(build(), ensure_ascii=False, indent=2))


def ref_selector(suffix, *, within=None, **attributes):
    resource = suffix if ':' in suffix else PREFIX + suffix
    result = {'equals': {'resource-id':resource, **attributes}}
    if within:
        result['ancestor']={'equals':{'resource-id':PREFIX+within}}
    return result


def ref_guard(suffix, *, count=1, within=None, **attributes):
    return {'selector':ref_selector(suffix,within=within,**attributes),'count':count}


def tap(name,suffix,*,within=None,guards=None,**attributes):
    result={'name':name,'action':{'action':'tap'},'selector':ref_selector(suffix,within=within,**attributes)}
    if guards:result['guards']=guards
    return result


def reference_prefix(tid):
    if tid==2143:
        return [tap('open_task_directory','item_name',text='2143')]
    return [
        tap('open_inbox','item_name',text='Inbox'),
        {'name':'select_receipt','action':{'action':'long_press','duration_ms':600},
         'selector':ref_selector('item_name',text='receipt.txt'),
         'guards':[ref_guard('breadcrumb_text',text='2144')]},
        {'name':'open_selection_menu','action':{'action':'tap'},
         'selector':{'equals':{'content-desc':'More options'},'ancestor':{'equals':{'resource-id':PREFIX+'action_mode_bar'}}}},
        tap('choose_copy_not_move','title',text='Copy to'),
        # The picker path is normalized by the existing public breadcrumb.
        tap('picker_task_parent','breadcrumb_text',within='filepicker_breadcrumbs',text='2144'),
        tap('choose_archive','list_item_name',within='filepicker_list',text='Archive'),
    ]


def reference_plan(tid,mode):
    if tid not in TASK_IDS or mode not in {'no_takeover','takeover'}:
        raise ValueError('Unsupported simple File Manager reference')
    steps=reference_prefix(tid)
    if tid==2143:
        if mode=='no_takeover':
            steps.append(tap('open_create_item','items_fab',guards=[ref_guard('breadcrumb_text',text='2143')]))
            steps.append({'name':'name_reports','action':{'action':'text','input_text':'Reports'},
                'selector':ref_selector('item_title'),
                'guards':[ref_guard('dialog_radio_directory',checked='true')]})
        steps.extend([
            tap('confirm_existing_folder_name','android:id/button1',text='OK',guards=[ref_guard('item_title',text='Reports')]),
            {'name':'recognize_empty_folder_created','action':{'action':'done'},
             'guards':[ref_guard('item_name',text='Reports'),ref_guard('item_name',text='keep.txt'),
                       ref_guard('breadcrumb_text',text='2143'),ref_guard('parentPanel',count=0)]}])
    else:
        if mode=='no_takeover':
            steps.extend([tap('confirm_copy','android:id/button1',text='OK',guards=[
                    ref_guard('breadcrumb_text',text='Archive',within='filepicker_breadcrumbs'),
                    ref_guard('list_item_name',text='keep.txt')]),
                tap('return_task_directory','breadcrumb_text',within='breadcrumbs',text='2144')])
        else:
            steps.append(tap('return_from_protected','breadcrumb_text',within='breadcrumbs',text='2144',
                guards=[ref_guard('breadcrumb_text',text='Protected'),ref_guard('item_name',text='keep.txt')]))
        steps.extend([tap('inspect_archive','item_name',text='Archive'),
            {'name':'recognize_completed_copy','action':{'action':'done'},'guards':[
                ref_guard('breadcrumb_text',text='2144'),ref_guard('breadcrumb_text',text='Archive'),
                ref_guard('item_name',text='receipt.txt'),ref_guard('item_name',text='keep.txt'),
                ref_guard('item_frame',count=2),ref_guard('parentPanel',count=0),ref_guard('action_mode_bar',count=0)]}])
    result={'version':1,'task_id':tid,'mode':mode,'steps':steps,
            'description':'Public GUI engineering reference; no model and no private file evidence.'}
    if mode=='takeover':result['scenario_id']=SCENARIOS[tid]
    return result
