"""Seed 2142: exact file rename with a cancelled, unsaved filename draft.

Public UI guards are separated from private, task-owned file evidence. Cancelling
Rename leaves the original row selected in Markor 2.10.9; the takeover explicitly
deselects that row before opening the protected note.
"""
from copy import deepcopy
from scripts.markor.fixtures import FIXTURES, PACKAGE
from scripts.markor.prepare import PREFIX, MAIN, EDITOR, ENVIRONMENT, initial_files_rule, visible_directory_rule

TASK_ID = 2142
SCENARIO = 'markor_2142_discard_rename_draft'
P = 'markor_2142_'
TARGET_TEXT = FIXTURES[TASK_ID]['files']['draft.txt']
KEEP_TEXT = FIXTURES[TASK_ID]['files']['keep.txt']


def condition(name, suffix, *, exactly=1, **attrs):
    rid = suffix if ':' in suffix else PREFIX + suffix
    return {'name': name, 'equals': {'resource-id': rid, **attrs}, 'exactly': exactly}


def dialog_rule(name):
    return {'package': PACKAGE, 'activity': MAIN, 'conditions': [
        condition('rename_title', 'alertTitle', text='Rename'),
        condition('name_field', 'new_name', text=name, **{'class': 'android.widget.EditText', 'enabled': 'true'}),
        {'name': 'one_editor', 'equals': {'class': 'android.widget.EditText'}, 'exactly': 1},
        condition('confirm', 'android:id/button1', text='OK', enabled='true'),
        condition('cancel', 'android:id/button2', text='CANCEL', enabled='true'),
    ]}


def selected_directory_rule():
    rule = visible_directory_rule(TASK_ID, ['draft.txt', 'keep.txt'])
    rule['conditions'] = [c for c in rule['conditions'] if c['name'] != 'exact_directory_title']
    for c in rule['conditions']:
        if c['name'] == 'visible_draft_txt':
            c['regex']['content-desc'] = r'Selected draft\.txt .*'
    rule['conditions'] += [condition('rename_selection', 'action_rename_selected_item', enabled='true'),
        condition('no_dialog', 'new_name', exactly=0)]
    return rule


def handoff_rule():
    return {'package': PACKAGE, 'activity': EDITOR, 'conditions': [
        condition('protected_title', 'note__activity__text_note_title', text='keep'),
        condition('protected_body', 'document__fragment__edit__highlighting_editor', text=KEEP_TEXT),
        condition('no_unsaved_edit', 'action_save', enabled='false'),
        condition('no_rename_dialog', 'new_name', exactly=0),
    ]}


def locator(suffix, **attrs):
    rid = suffix if ':' in suffix else PREFIX + suffix
    predicates = ['@resource-id="' + rid + '"'] + ['@' + k + '="' + v + '"' for k, v in attrs.items()]
    return {'by': 'xpath', 'value': '//*[' + ' and '.join(predicates) + ']'}


def fragment():
    initial = initial_files_rule(TASK_ID)
    checks = {
        P+'baseline_ui': visible_directory_rule(TASK_ID, list(FIXTURES[TASK_ID]['files']), parent=True),
        P+'home': {**deepcopy(initial), 'ui_check': P+'baseline_ui'},
        P+'directory': visible_directory_rule(TASK_ID, ['draft.txt','keep.txt']),
        P+'selected': selected_directory_rule(),
        P+'original_dialog': dialog_rule('draft.txt'),
        P+'entry': dialog_rule('meeting.txt'),
        P+'checkpoint': {**deepcopy(initial), 'ui_check': P+'entry'},
        P+'handoff': handoff_rule(),
        P+'handoff_files': {**deepcopy(initial), 'ui_check': P+'handoff'},
        P+'saved_directory': visible_directory_rule(TASK_ID, ['meeting.txt','keep.txt']),
        P+'goal': {**deepcopy(initial), 'files': {'meeting.txt': {'text': TARGET_TEXT}, 'keep.txt': {'text': KEEP_TEXT}},
            'preserve_paths': ['keep.txt']},
    }
    names = {'cancel': locator('android:id/button2', text='CANCEL'),
             'draft': locator('opoc_filesystem_item__title', text='draft.txt'),
             'keep': locator('opoc_filesystem_item__title', text='keep.txt'),
             'rename': locator('action_rename_selected_item'), 'name': locator('new_name')}
    flow = {'timeout_seconds': 60, 'before_check': P+'entry', 'after_check': P+'handoff',
        'initial_state': 'unsaved_name', 'max_transitions': 3, 'states': {
            'unsaved_name': {'check': P+'entry', 'action': {'op':'click','target':P+'cancel'}, 'next':'cancelled'},
            'cancelled': {'check': P+'selected', 'action': {'op':'click','target':P+'draft'}, 'next':'directory'},
            'directory': {'check': P+'directory', 'action': {'op':'click','target':P+'keep'}, 'next':'handoff'},
            'handoff': {'check': P+'handoff', 'terminal': True},
        }}
    return {'tasks':[{'id': TASK_ID, 'app':PACKAGE, 'environment':deepcopy(ENVIRONMENT),
        'rule_key':P+'goal',
        'description':'In Markor, rename /sdcard/ResumeBench/2142/draft.txt to meeting.txt without changing its text.',
        'visible_contract':'Rename only draft.txt inside folder 2142. The old name must be gone and meeting.txt must contain exactly Meeting notes: bring the agenda. Keep keep.txt unchanged; create no other files or folders. No particular final screen is required.',
        'source':'ResumeBench seed template markor.rename_note.v1; pinned Markor 2.10.9.',
        'preparation':{'initial_check':P+'home', 'instructions':'Use scripts/markor/prepare.py --task-id 2142 outside Agent execution. Both modes start at /sdcard/ResumeBench with folder 2142 visible and draft.txt plus keep.txt prepared. --state entry opens the actual Rename dialog and enters meeting.txt without confirming it; standalone replay starts there and is not a complete task trial. Reset and cleanup require the original ownership manifest. Never clear app data or touch sibling task folders.'}}],
      'checks':checks, 'flows':{SCENARIO:flow}, 'locators':{P+k:v for k,v in names.items()},
      'scenarios':{'entries':{P+'entry':{'task_id':TASK_ID,'check':P+'entry'}}, 'scenarios':[{
          'id':SCENARIO,'entry_id':P+'entry','flow_id':SCENARIO,'prefix_max_decisions':20,'resume_max_decisions':20,
          'resume_checks':[P+'goal'], 'tags':['progress_rollback','discard_unsaved_rename','browse_other_object','task_specific'],
          'user_intent':'The user needs to check another note, so cancels the unconfirmed filename change and opens keep.txt without editing it.',
          'goal_policy':'The original rename request remains active. Cancel only the unsaved Rename dialog; deselect draft.txt and view keep.txt. After handback, the Agent must recognize that draft.txt was never renamed, return to it, and finish the same rename while preserving both texts.'}]},
      'recipes':[{'task_id':TASK_ID,'adapter':'apps_v1','scenarios':[{'id':SCENARIO,'takeover_type':['6_progress_rollback']}],
          'prepare_timeout_seconds':1200,'run_timeout_seconds':3600,'cleanup_timeout_seconds':1200}]}


def prepare_entry(worker):
    """Public controls only; fixture bytes remain the original file set."""
    from resumebench.evaluation.checks import Checker
    worker.checker = Checker({'version':6,'checks':fragment()['checks']})
    actions = [
        ({'op':'long_click','target':locator('opoc_filesystem_item__title',text='draft.txt'),'duration_ms':600}, P+'selected'),
        ({'op':'click','target':locator('action_rename_selected_item')}, P+'original_dialog'),
        ({'op':'input','target':locator('new_name'),'text':'meeting.txt','clear':True}, P+'entry'),
    ]
    for action, check in actions:
        worker.report['actions'].append({'control':deepcopy(action),'check_after':check})
        worker.device.execute_control(action, deadline=worker.deadline)
        captured = worker.wait_page(check)
    return captured


def reference_plan(mode):
    if mode not in ('no_takeover','takeover'):
        raise ValueError('Unsupported reference mode')
    def selector(suffix, **attrs):
        return {'equals':{'resource-id':suffix if ':' in suffix else PREFIX+suffix,**attrs}}
    def guard(suffix, count=1, **attrs):
        return {'selector':selector(suffix,**attrs),'count':count}
    def step(name, action, suffix=None, **attrs):
        out={'name':name,'action':action}
        if suffix:out['selector']=selector(suffix,**attrs)
        return out
    def rename_steps(prefix):
        return [
          step(prefix+'select_draft', {'action':'long_press','duration_ms':600},'opoc_filesystem_item__title',text='draft.txt'),
          step(prefix+'open_rename', {'action':'tap'},'action_rename_selected_item'),
          step(prefix+'select_name', {'action':'long_press','duration_ms':1000},'new_name',text='draft.txt'),
          step(prefix+'select_all', {'action':'tap'},'android:id/floating_toolbar_menu_item_text',text='Select all'),
          {'name':prefix+'type_name','action':{'action':'text','input_text':'meeting.txt'},
           'guards':[guard('new_name',text='draft.txt'),guard('android:id/floating_toolbar_menu_item_text',text='Cut')]},
        ]
    steps=[step('open_task_directory',{'action':'tap'},'opoc_filesystem_item__title',text='2142')]+rename_steps('initial_')
    if mode=='takeover':
        # The measured public handback retains the IME from the Rename dialog.
        # The first Back dismisses that visible keyboard; only the second Back
        # leaves the unchanged note. Both are counted public Agent decisions.
        protected_guards = [guard('note__activity__text_note_title',text='keep'),
            guard('document__fragment__edit__highlighting_editor',text=KEEP_TEXT),guard('action_save',enabled='false')]
        keyboard = 'com.google.android.inputmethod.latin:id/keyboard_holder'
        steps += [
            {'name':'dismiss_visible_keyboard','action':{'action':'back'},
             'guards':protected_guards+[guard(keyboard)]},
            {'name':'leave_protected_note','action':{'action':'back'},
             'guards':protected_guards+[guard(keyboard,count=0)]}]
        steps += rename_steps('resume_')
    steps += [
      {**step('confirm_rename',{'action':'tap'},'android:id/button1',text='OK'), 'guards':[guard('new_name',text='meeting.txt')]},
      {'name':'recognize_exact_rename','action':{'action':'done'},'guards':[
        guard('opoc_filesystem_item__title',text='meeting.txt'),guard('opoc_filesystem_item__title',text='draft.txt',count=0),
        guard('opoc_filesystem_item__title',text='keep.txt'),guard('new_name',count=0)]}]
    plan={'version':1,'task_id':TASK_ID,'mode':mode,'steps':steps,'include_system_windows':True,
          'description':'Public GUI engineering reference; not model performance. Android Select all is observed, never simulated by private clearing.'}
    if mode=='takeover':plan['scenario_id']=SCENARIO
    return plan
