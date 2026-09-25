"""Render create-note instances with exact owned-file and saved-prefix contracts."""
from copy import deepcopy
from scripts.file_fixture import instance_file_spec
from scripts.markor.prepare import visible_directory_rule


def build(base, records):
    result = {"tasks": [], "scenarios": {"entries": {}, "scenarios": []},
              "flows": {}, "locators": {}, "checks": {}, "recipes": []}
    for record in records:
        spec = instance_file_spec(record, source_task_id=2012)
        tid, p = record['task_id'], record['parameters']
        prefix = f'markor_{tid}'
        if record['source_scenario_id'] != 'markor_2012_write_first_item' or record['scenario_id'] != prefix + '_write_first_item':
            raise ValueError('Unsupported create-note takeover')
        def bind(value):
            if isinstance(value, dict):
                return {bind(k): bind(v) for k, v in value.items()}
            if isinstance(value, list):
                return [bind(v) for v in value]
            if isinstance(value, str) and value.startswith('markor_2012_'):
                return prefix + value[len('markor_2012'):]
            return deepcopy(value)
        checks = {bind(k): bind(v) for k, v in base['checks']['checks'].items() if k.startswith('markor_2012_')}
        initial = {'source': 'android_files', 'package': record['app'], 'root': p['root'],
                   'expectation': 'file_set', 'directories': p['directories'],
                   'files': {name: {'text': text} for name, text in spec['files'].items()}}
        checks[prefix + '_home'] = {**deepcopy(initial), 'ui_check': prefix + '_baseline_ui'}
        checks[prefix + '_goal'] = {**deepcopy(initial),
            'files': {name: {'text': text} for name, text in p['goal_files'].items()},
            'preserve_paths': deepcopy(p['preserve_paths'])}
        checks[prefix + '_baseline_ui'] = visible_directory_rule(tid, list(spec['files']), parent=True)
        checks[prefix + '_entry'] = visible_directory_rule(tid, list(spec['files']))
        checks[prefix + '_entry']['conditions'].append({'name': 'target_not_created',
            'equals': {'resource-id': record['app'] + ':id/opoc_filesystem_item__title', 'text': p['target_filename']}, 'exactly': 0})
        for suffix in ('named_dialog', 'txt_dialog'):
            for condition in checks[prefix + '_' + suffix]['conditions']:
                if condition['name'] == 'name_field':
                    condition['equals']['text'] = p['target_editor_title']
        for suffix in ('empty_editor', 'handoff', 'prefix_unsaved'):
            for condition in checks[prefix + '_' + suffix]['conditions']:
                if condition['name'] == 'document_title':
                    condition['equals']['text'] = p['target_editor_title']
                if condition['name'] == 'document_body':
                    condition['equals']['text'] = '' if suffix == 'empty_editor' else p['partial_text']
        result['checks'].update(checks)
        flow = bind(base['flows']['flows'][record['source_scenario_id']])
        flow['states']['new_dialog']['action']['text'] = p['target_editor_title']
        flow['states']['empty_note']['action']['text'] = p['partial_text']
        result['flows'][record['scenario_id']] = flow
        task = bind(next(t for t in base['tasks']['tasks'] if t['id'] == 2012))
        task.update(id=tid, description=record['description'], environment=deepcopy(p['environment']),
            visible_contract=f"The complete saved text must be exactly {p['final_text']} with no extra lines or repeated text. "
                f"Keep {p['protected_filename']} unchanged and create no other files. Reuse requested text already present. "
                "No particular final screen or action sequence is prescribed.",
            source=f"ResumeBench create-note parameter instance {tid}, source template 2012; device acceptance is instance-specific.")
        task['preparation']['instructions'] = (f'Use scripts/markor/prepare.py --task-id {tid} outside Agent execution. '
            f'Both modes begin in /sdcard/ResumeBench with folder {tid} visible and only the protected file prepared. '
            f'Standalone replay begins inside {tid}. Keep the original ownership manifest for reset/cleanup; '
            'never clear app data or touch sibling directories.')
        result['tasks'].append(task)
        result['scenarios']['entries'][prefix + '_entry'] = {'task_id': tid, 'check': prefix + '_entry'}
        scenario = bind(next(s for s in base['scenarios']['scenarios'] if s['id'] == record['source_scenario_id']))
        scenario.update(user_intent=f"The user starts {p['target_filename']} with {p['partial_text']} and saves it before handing the remaining item to the Agent.",
            goal_policy=f"Keep the original {p['target_filename']} creation goal. Create the target through the visible dialog, write and save only {p['partial_text']}, "
                f"then hand back the saved editor. The Agent completes the exact original text without duplicating the existing prefix; preserve {p['protected_filename']}.")
        result['scenarios']['scenarios'].append(scenario)
        recipe = deepcopy(next(r for r in base['recipes']['recipes'] if r['task_id'] == 2012))
        recipe.update(task_id=tid, scenarios=[{'id': record['scenario_id'], 'takeover_type': ['3_partial_completion']}])
        result['recipes'].append(recipe)
    return result


def reference_plan(record, mode):
    instance_file_spec(record, source_task_id=2012)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('Unknown reference mode')
    tid, p = record['task_id'], record['parameters']
    prefix = record['app'] + ':id/'
    def selector(suffix, **attributes):
        return {'equals': {'resource-id': prefix + suffix, **attributes}}
    def guard(suffix, **attributes):
        return {'selector': selector(suffix, **attributes), 'count': 1}
    def tap(name, suffix, **attributes):
        return {'name': name, 'action': {'action': 'tap'}, 'selector': selector(suffix, **attributes)}
    editor = 'document__fragment__edit__highlighting_editor'
    steps = [tap('open_instance_directory', 'opoc_filesystem_item__title', text=str(tid))]
    if mode == 'no_takeover':
        steps += [tap('create_note', 'fab_add_new_item'),
            {'name': 'name_note', 'action': {'action': 'text', 'input_text': p['target_editor_title']}, 'selector': selector('new_file_dialog__name')},
            tap('open_file_type', 'new_file_dialog__type'),
            {'name': 'choose_plain_text', 'action': {'action': 'tap'},
             'selector': {'equals': {'resource-id': 'android:id/text1', 'text': 'Plain Text'}}},
            {'name': 'confirm_txt', 'action': {'action': 'tap'},
             'selector': {'equals': {'resource-id': 'android:id/button1', 'text': 'OK'}},
             'guards': [guard('new_file_dialog__name', text=p['target_editor_title']), guard('new_file_dialog__ext', text='.txt')]}]
    steps += [{'name': 'complete_body', 'action': {'action': 'text', 'input_text': p['final_text'] if mode == 'no_takeover' else ' ' + p['remaining_text'], 'wait_seconds': 2},
        'selector': selector(editor, text='' if mode == 'no_takeover' else p['partial_text']),
        'guards': [guard('note__activity__text_note_title', text=p['target_editor_title'])]},
        {'name': 'save_complete_body', 'action': {'action': 'tap', 'wait_seconds': 2},
         'selector': selector('action_save', enabled='true'), 'guards': [guard(editor, text=p['final_text'])]},
        {'name': 'finish_saved_note', 'action': {'action': 'done'},
         'guards': [guard(editor, text=p['final_text']), guard('action_save', enabled='false')]}]
    plan = {'version': 1, 'task_id': tid, 'mode': mode, 'steps': steps}
    if mode == 'takeover':
        plan['scenario_id'] = record['scenario_id']
    return plan
