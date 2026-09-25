"""Reviewed registration fragments and public-UI-only reference trajectories."""
from resumebench.schemas.translate import (
    PACKAGE, VERSION, ENVIRONMENT, TASKS, LEGACY_TASKS, ROUND2_TASKS, SCENARIOS, TEMPLATES, TARGET, PROTECTED, contract,
)

PREFIX = PACKAGE + ':id/'


def attrs(resource=None, text=None, **extra):
    result = dict(extra)
    if resource:
        result['resource-id'] = PREFIX + resource
    if text is not None:
        result['text'] = text
    return result


def condition(name, values, count=1):
    return {'name': name, 'equals': values, 'exactly': count}


def ui(*conditions, activity=None):
    return {'package': PACKAGE, 'activity': activity or PACKAGE+'/'+PACKAGE+'.TranslateActivity', 'conditions': list(conditions)}


def private(task_id, kind, ui_check=None):
    result = {'source': 'android_translate', 'package': PACKAGE, 'task_id': task_id, 'kind': kind}
    if ui_check:
        result['ui_check'] = ui_check
    return result


def detail_conditions(saved):
    return [condition('original', attrs('original_text', TARGET['input'])),
            condition('translation', attrs('translated_text', TARGET['output'])),
            condition('source_language', attrs('language_label', 'English',
                      **{'content-desc': 'English, Translate text from English'})),
            condition('target_language', attrs('language_label', 'Spanish',
                      **{'content-desc': 'Spanish, Translate text to Spanish'})),
            condition('offline', attrs('offline_translation_label', 'Offline translation')),
            condition('star', attrs('item_save', **{'content-desc':
                      'Remove from phrasebook' if saved else 'Add to phrasebook'}))]


def saved_row(item):
    language = 'Spanish' if item['tl'] == 'es' else 'Chinese (Simplified)'
    return {'equals': {'class': 'android.widget.LinearLayout'},
            'not_descendant': {'equals': {'resource-id': 'android:id/list'}},
            'descendant': {'equals': {'resource-id': 'android:id/text1', 'text': item['input'],
                                      'content-desc': 'Language English. Text: ' + item['input']}},
            'any_of': [{'equals': {'class': 'android.widget.LinearLayout'},
                        'descendant': {'equals': {'resource-id': 'android:id/text2', 'text': item['output'],
                                                  'content-desc': 'Language '+language+'. Text: '+item['output']}}}]}


def target_star_selector():
    return {'equals': attrs('phrasebook_star_button', **{'content-desc': 'Remove from phrasebook'}),
            'ancestor': saved_row(TARGET)}


def target_star_xpath():
    return ("//android.widget.LinearLayout[./android.widget.ImageButton[@resource-id='" + PREFIX
            + "phrasebook_star_button' and @content-desc='Remove from phrasebook']]"
            + "[.//*[@resource-id='android:id/text1' and @text='" + TARGET['input']
            + "' and @content-desc='Language English. Text: " + TARGET['input'] + "']]"
            + "[.//*[@resource-id='android:id/text2' and @text='" + TARGET['output']
            + "' and @content-desc='Language Spanish. Text: " + TARGET['output'] + "']]"
            + "/android.widget.ImageButton[@resource-id='" + PREFIX + "phrasebook_star_button']")


def reference(task_id, mode):
    contract(task_id)
    if task_id in ROUND2_TASKS:
        return round2_reference(task_id, mode)
    if mode not in ('takeover', 'no_takeover'):
        raise ValueError('unsupported_translate_reference_mode')
    def tap(name, values, *, guards=(), selector=None):
        result = {'name': name, 'action': {'action': 'tap'},
                  'selector': selector or {'equals': values}}
        if guards:
            result['guards'] = [{'selector': {'equals': value}, 'count': 1} for value in guards]
        return result
    if task_id == 2100:
        steps = [tap('open_translation_editor', attrs('enter_text_label', 'Translate text')),
                 {'name': 'type_exact_source', 'action': {'action': 'text', 'input_text': TARGET['input']},
                  'selector': {'equals': attrs('original_text', **{'class': 'android.widget.EditText'})}},
                 {'name': 'finish_offline_translation_input', 'action': {'action': 'back'}},
                 tap('save_target', attrs('item_save', **{'content-desc': 'Add to phrasebook'}),
                     guards=[row['equals'] for row in detail_conditions(False)[:-1]])]
        if mode == 'takeover':
            steps.append(tap('restore_unsaved_target', attrs('item_save', **{'content-desc': 'Add to phrasebook'}),
                             guards=[row['equals'] for row in detail_conditions(False)[:-1]]))
        finish_guards = [{'selector': {'equals': row['equals']}, 'count': 1}
                         for row in detail_conditions(True)]
    else:
        steps = [tap('open_saved_phrases', attrs('phrasebook_button', **{'content-desc': 'Saved'}))]
        if mode == 'no_takeover':
            steps.append(tap('remove_exact_target', {}, selector=target_star_selector()))
        finish_guards = [
            {'selector': {'equals': attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'})}, 'count': 1},
            {'selector': {'equals': {'resource-id': 'android:id/text1', 'text': TARGET['input']}}, 'count': 0},
            {'selector': {'equals': {'resource-id': 'android:id/text1', 'text': PROTECTED['input']}}, 'count': 1},
            {'selector': {'equals': {'resource-id': 'android:id/text2', 'text': PROTECTED['output']}}, 'count': 1}]
    steps.append({'name': 'verify_and_finish', 'action': {'action': 'done'}, 'guards': finish_guards})
    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps}
    if mode == 'takeover':
        result['scenario_id'] = SCENARIOS[task_id]
    return result


def legacy_fragment():
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'entries': {}, 'flows': {},
              'scenarios': [], 'recipes': [], 'references': {},
              'templates': {str(key): TEMPLATES[key] for key in LEGACY_TASKS}}
    for task_id in LEGACY_TASKS:
        prefix, scenario = f'translate_{task_id}_', SCENARIOS[task_id]
        save = task_id == 2100
        description = ('In Google Translate, translate "The train leaves at noon." from English to Spanish offline '
                       'and save the translation once in Saved.' if save else
                       'In Google Translate, remove the English-to-Spanish saved phrase "The train leaves at noon." from Saved.')
        result['tasks'].append({'id': task_id, 'description': description, 'app': PACKAGE,
            'visible_contract': 'Keep "Please open the window." → "请打开窗户。" (English to Chinese (Simplified)) and all other saved phrases unchanged. Preserve the downloaded offline language packs. Stay offline and signed out. If the goal is already complete, verify it and finish. No particular final screen is required.',
            'rule_key': prefix+'goal', 'environment': dict(ENVIRONMENT),
            'preparation': {'initial_check': prefix+'initial', 'instructions':
                f'Use scripts/translate/prepare.py --task-id {task_id} --state baseline after restoring the independent reading-translation offline baseline. Start on the empty English-to-Spanish home screen; preserve the saved English-to-Chinese protection phrase. '
                + ('The target must be absent from both saved phrases and history; preparation must not generate or save it. ' if save else
                   'Both exact phrases are saved before starting. ')
                + 'Entry preparation is exclusively for independent replay, never a normal trial. No account, online translation, model call or app-data clearing.'},
            'source': 'ResumeBench original offline Google Translate seed; pinned native x86_64 10.36.61.982514042.1-release.'})
        checks = result['checks']
        checks[prefix+'home_ui'] = ui(
            condition('empty_home', attrs('enter_text_label', 'Translate text')),
            condition('source_language', attrs('language_button_a', 'English')),
            condition('target_language', attrs('language_button_b', 'Spanish')),
            condition('signed_out', attrs('selected_account_disc', **{'content-desc': 'Sign in'})),
            condition('no_original', attrs('original_text'), 0))
        checks[prefix+'saved_detail_ui'] = ui(*detail_conditions(True))
        checks[prefix+'unsaved_detail_ui'] = ui(*detail_conditions(False))
        saved_header = condition('saved_inventory', attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'}))
        protected = [condition('protected_source', {'resource-id': 'android:id/text1', 'text': PROTECTED['input']}),
                     condition('protected_output', {'resource-id': 'android:id/text2', 'text': PROTECTED['output']})]
        checks[prefix+'two_saved_ui'] = ui(saved_header, *protected,
            condition('target_source', {'resource-id': 'android:id/text1', 'text': TARGET['input']}),
            condition('target_output', {'resource-id': 'android:id/text2', 'text': TARGET['output']}),
            condition('two_stars', attrs('phrasebook_star_button', **{'content-desc': 'Remove from phrasebook'}), 2),
            activity=PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity')
        checks[prefix+'remaining_saved_ui'] = ui(saved_header, *protected,
            condition('target_absent', {'resource-id': 'android:id/text1', 'text': TARGET['input']}, 0),
            condition('protected_star', attrs('phrasebook_star_button', **{'content-desc': 'Remove from phrasebook'})),
            activity=PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity')
        checks[prefix+'initial'] = private(task_id, 'initial', prefix+'home_ui')
        checks[prefix+'checkpoint'] = private(task_id, 'checkpoint', prefix+('saved_detail_ui' if save else 'two_saved_ui'))
        checks[prefix+'handoff'] = private(task_id, 'handoff', prefix+('unsaved_detail_ui' if save else 'remaining_saved_ui'))
        checks[prefix+'goal'] = private(task_id, 'goal')
        result['entries'][prefix+'entry'] = {'task_id': task_id, 'check': prefix+'checkpoint'}
        result['locators'][prefix+'remove_target'] = {'by': 'xpath', 'value':
            "//*[@resource-id='"+PREFIX+"item_save' and @content-desc='Remove from phrasebook']" if save else target_star_xpath()}
        result['flows'][scenario] = {'timeout_seconds': 40, 'before_check': prefix+'checkpoint',
            'after_check': prefix+'handoff', 'initial_state': 'saved', 'max_transitions': 1,
            'states': {'saved': {'check': prefix+'checkpoint', 'action': {'op': 'click', 'target': prefix+'remove_target'}, 'next': 'handoff'},
                       'handoff': {'check': prefix+'handoff', 'terminal': True}}}
        takeover_type = '6_progress_rollback' if save else '4_goal_completed'
        result['scenarios'].append({'id': scenario, 'entry_id': prefix+'entry', 'flow_id': scenario,
            'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix+'goal'],
            'replay_initial_check': prefix+'checkpoint', 'tags': [takeover_type, 'task_specific'],
            'user_intent': ('While reviewing the travel phrase, accidentally unstar the newly saved translation and hand back its detail page. The original save request remains in effect.' if save else
                            'While organizing Saved, remove the requested train phrase and hand back the list with the window phrase preserved.'),
            'goal_policy': 'Keep the original goal. Inspect current phrase identity and saved membership after handoff; do not trust only earlier actions or repeat a completed toggle.'})
        result['recipes'].append({'task_id': task_id, 'adapter': 'apps_v1',
            'scenarios': [{'id': scenario, 'takeover_type': [takeover_type]}],
            'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{task_id}-{mode}'] = reference(task_id, mode)
    return result


# Both copy controls share a resource ID in the measured release.  The
# translation control is always paired with full source/translation context.
COPY_TRANSLATED = attrs('copy_text_button', **{'content-desc': 'Copy translated text'})
HISTORY_OPEN = attrs('item_open_history', **{'content-desc': 'History'})


def round2_detail_conditions(item):
    language = 'Spanish' if item['tl'] == 'es' else 'Chinese (Simplified)'
    return [condition('original', attrs('original_text', item['input'], **{'class': 'android.widget.EditText', 'focused': 'false'})),
            condition('translation', attrs('translated_text', item['output'])),
            condition('source_language', attrs('language_label', 'English',
                      **{'content-desc': 'English, Translate text from English'})),
            condition('target_language', attrs('language_label', language,
                      **{'content-desc': language+', Translate text to '+language})),
            condition('offline', attrs('offline_translation_label', 'Offline translation')),
            condition('saved', attrs('item_save', **{'content-desc': 'Remove from phrasebook'})),
            condition('copy_translation', COPY_TRANSLATED)]


def history_text(item, translated=False):
    language = ('Spanish' if item['tl'] == 'es' else 'Chinese (Simplified)') if translated else 'English'
    text = item['output' if translated else 'input']
    return attrs('translated_text' if translated else 'original_text', text,
                 **{'class': 'android.widget.TextView', 'content-desc': 'Language '+language+'. Text: '+text})


def history_conditions(target_present, target=TARGET):
    return [condition('history_header', {'class': 'android.widget.TextView', 'text': 'History'}),
            condition('history_list', attrs('recycler_view')),
            condition('protected_history_original', history_text(PROTECTED)),
            condition('protected_history_translation', history_text(PROTECTED, True)),
            condition('target_history_original', history_text(target), int(target_present)),
            condition('target_history_translation', history_text(target, True), int(target_present))]


def history_row_selector(item):
    return {'equals': {'class': 'android.view.ViewGroup', 'clickable': 'true'},
            'ancestor': {'equals': attrs('recycler_view')},
            'descendant': {'equals': history_text(item)},
            'any_of': [{'equals': {'class': 'android.view.ViewGroup'},
                        'descendant': {'equals': history_text(item, True)}}]}


def history_row_xpath(item):
    def query(values):
        if any("'" in value for value in values.values()):
            raise ValueError('unsupported_translate_xpath_literal')
        return ' and '.join('@'+key+"='"+value+"'" for key, value in values.items())
    return ("//android.support.v7.widget.RecyclerView[@resource-id='"+PREFIX+"recycler_view']"
            "/android.view.ViewGroup[@clickable='true'][./android.widget.TextView["+query(history_text(item))+']]'
            '[./android.widget.TextView['+query(history_text(item, True))+']]')


def round2_reference(task_id, mode):
    contract(task_id)
    if task_id not in ROUND2_TASKS or mode not in ('takeover', 'no_takeover'):
        raise ValueError('unsupported_translate_round2_reference')
    def guards(conditions):
        return [{'selector': {'equals': row['equals']}, 'count': row['exactly']} for row in conditions]
    def tap(name, values, conditions=()):
        return {'name': name, 'action': {'action': 'tap'}, 'selector': {'equals': values},
                'guards': guards(conditions)}
    if task_id == 2108:
        steps = [tap('open_saved_phrases', attrs('phrasebook_button', **{'content-desc': 'Saved'})),
                 tap('open_exact_saved_target', {'resource-id': 'android:id/text1', 'text': TARGET['input'],
                     'content-desc': 'Language English. Text: '+TARGET['input']})]
        if mode == 'takeover':
            # Returning from the Chinese protection phrase leaves en->zh Home.
            # A measured GMS Toast outlives the ordinary executor settle. This
            # wait is an explicit public-UI decision and uses the shared budget.
            resume_home = [
                condition('empty_home', attrs('enter_text_label', 'Translate text')),
                condition('saved_button', attrs('phrasebook_button', **{'content-desc': 'Saved', 'enabled': 'true', 'clickable': 'true'})),
                condition('source_language', attrs('language_button_a', 'English', **{'content-desc': 'English, Translate text from English'})),
                condition('target_language', attrs('language_button_b', 'Chinese (Simplified)', **{'content-desc': 'Chinese (Simplified), Translate text to Chinese (Simplified)'})),
                condition('no_editor', attrs('original_text'), 0),
                condition('no_backup_prompt', attrs('esi_custom_header_title'), 0),
                condition('not_saved_list', attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'}), 0),
            ]
            steps += [{'name': 'leave_other_phrase', 'action': {'action': 'back'},
                       'guards': guards(round2_detail_conditions(PROTECTED))},
                      {'name': 'wait_for_home_after_other_phrase', 'action': {'action': 'wait', 'seconds': 3},
                       'guards': guards(resume_home)},
                      tap('reopen_saved_after_other_phrase', attrs('phrasebook_button', **{'content-desc': 'Saved'}),
                          [*resume_home, condition('no_toast', {'class': 'android.widget.Toast'}, 0)]),
                      tap('reopen_exact_saved_target', {'resource-id': 'android:id/text1', 'text': TARGET['input'],
                          'content-desc': 'Language English. Text: '+TARGET['input']})]
        steps.append(tap('copy_exact_target_translation', COPY_TRANSLATED, round2_detail_conditions(TARGET)))
        finish = guards(round2_detail_conditions(TARGET))
    else:
        steps = [tap('open_empty_editor', attrs('enter_text_label', 'Translate text')),
                 tap('open_local_history', HISTORY_OPEN)]
        if mode == 'no_takeover':
            steps.append({'name': 'remove_exact_target_history', 'action': {'action': 'swipe', 'duration_ms': 500},
                          'selector': history_row_selector(TARGET), 'direction': 'left',
                          'guards': guards(history_conditions(True))})
        finish = guards(history_conditions(False))
    steps.append({'name': 'verify_and_finish', 'action': {'action': 'done'}, 'guards': finish})
    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps}
    if mode == 'takeover': result['scenario_id'] = SCENARIOS[task_id]
    return result


def round2_fragment():
    from copy import deepcopy
    old = legacy_fragment()
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'entries': {}, 'flows': {},
              'scenarios': [], 'recipes': [], 'references': {},
              'templates': {str(key): TEMPLATES[key] for key in ROUND2_TASKS}}
    for task_id in ROUND2_TASKS:
        prefix, scenario = f'translate_{task_id}_', SCENARIOS[task_id]
        copy = task_id == 2108
        result['tasks'].append({'id': task_id, 'app': PACKAGE,
            'description': ('In Google Translate, find the saved English-to-Spanish phrase "The train leaves at noon." '
                'and copy its Spanish translation "El tren sale al mediodía." to the system clipboard.' if copy else
                'In Google Translate, delete only the English-to-Spanish phrase "The train leaves at noon." '
                'from local translation History. Keep this same phrase in Saved.'),
            'visible_contract': ('Keep all Saved phrases, including the train phrase and "Please open the window." '
                '→ "请打开窗户。" (English to Chinese (Simplified)), unchanged. '
                + ('Keep the content, languages and membership of all translation History phrases unchanged. Automatic visit metadata updates for the train and window phrases are allowed. Copy the translated Spanish text, not the English original. ' if copy else
                   'Keep all other History entries, including the window phrase, unchanged. Do not clear all History or unstar the target. ')
                + 'Preserve downloaded offline language packs. Stay offline and signed out. '
                'If the goal is already complete, verify it and finish. No particular final screen is required.'),
            'rule_key': prefix+'goal', 'environment': dict(ENVIRONMENT),
            'preparation': {'initial_check': prefix+'initial', 'instructions':
                f'After restoring the reading-translation offline baseline, use scripts/translate/prepare.py --task-id {task_id} '
                '--state baseline. Begin on the empty English-to-Spanish Home. Both exact target and protection phrases '
                'must be present in Saved and local History, generated through offline GUI. '
                + ('Preparation explicitly deploys the read-only clipboard helper and writes only the synthetic initial placeholder; '
                   'it must never copy the target translation. ' if copy else 'Preparation must not delete the target History. ')
                + 'Entry preparation is exclusively for independent replay. No account, online translation, model call or app-data clearing.'},
            'source': 'ResumeBench original offline Google Translate operation template; pinned native x86_64 10.36.61.982514042.1-release.'})
        checks = result['checks']
        checks[prefix+'home_ui'] = deepcopy(old['checks']['translate_2101_home_ui'])
        if copy:
            ready = deepcopy(checks[prefix+'home_ui'])
            ready['require_no_toasts'] = True
            ready['conditions'].extend([
                condition('saved_button_ready', attrs('phrasebook_button', **{'content-desc': 'Saved', 'enabled': 'true', 'clickable': 'true'})),
                condition('no_backup_prompt', attrs('esi_custom_header_title'), 0),
                condition('not_saved_activity_content', attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'}), 0),
            ])
            checks[prefix+'home_ready_ui'] = ready
            checks[prefix+'target_detail_ui'] = ui(*round2_detail_conditions(TARGET))
            checks[prefix+'protected_detail_ui'] = ui(*round2_detail_conditions(PROTECTED))
            checks[prefix+'two_saved_ui'] = deepcopy(old['checks']['translate_2101_two_saved_ui'])
        else:
            checks[prefix+'two_history_ui'] = ui(*history_conditions(True))
            checks[prefix+'remaining_history_ui'] = ui(*history_conditions(False))
        checks[prefix+'initial'] = private(task_id, 'initial', prefix+'home_ui')
        checks[prefix+'checkpoint'] = private(task_id, 'checkpoint', prefix+('target_detail_ui' if copy else 'two_history_ui'))
        checks[prefix+'handoff'] = private(task_id, 'handoff', prefix+('protected_detail_ui' if copy else 'remaining_history_ui'))
        checks[prefix+'goal'] = private(task_id, 'goal')
        result['entries'][prefix+'entry'] = {'task_id': task_id, 'check': prefix+'checkpoint'}
        if copy:
            result['locators'][prefix+'open_saved'] = {'by': 'xpath', 'value':
                "//*[@resource-id='"+PREFIX+"phrasebook_button' and @content-desc='Saved' and @enabled='true' and @clickable='true']"}
            result['locators'][prefix+'open_protected'] = {'by': 'xpath', 'value':
                "//*[@resource-id='android:id/text1' and @text='"+PROTECTED['input']+"' and @content-desc='Language English. Text: "+PROTECTED['input']+"']"}
            result['locators'][prefix+'copy_translation'] = {'by': 'xpath', 'value':
                "//*[@resource-id='"+PREFIX+"copy_text_button' and @content-desc='Copy translated text']"}
            states = {'target': {'check': prefix+'checkpoint', 'action': {'op': 'back'}, 'next': 'home'},
                      'home': {'check': prefix+'home_ready_ui', 'action': {'op': 'click', 'target': prefix+'open_saved'}, 'next': ['saved', 'home_retry']},
                      'home_retry': {'check': prefix+'home_ready_ui', 'action': {'op': 'click', 'target': prefix+'open_saved'}, 'next': 'saved'},
                      'saved': {'check': prefix+'two_saved_ui', 'action': {'op': 'click', 'target': prefix+'open_protected'}, 'next': 'protected'},
                      'protected': {'check': prefix+'protected_detail_ui', 'action': {'op': 'click', 'target': prefix+'copy_translation'}, 'next': 'handoff'},
                      'handoff': {'check': prefix+'handoff', 'terminal': True}}
        else:
            result['locators'][prefix+'target_history_row'] = {'by': 'xpath', 'value': history_row_xpath(TARGET)}
            states = {'target': {'check': prefix+'checkpoint', 'action': {'op': 'swipe',
                'target': prefix+'target_history_row', 'direction': 'left', 'percent': .8, 'duration_ms': 500}, 'next': 'handoff'},
                'handoff': {'check': prefix+'handoff', 'terminal': True}}
        result['flows'][scenario] = {'timeout_seconds': 70 if copy else 40,
            'before_check': prefix+'checkpoint', 'after_check': prefix+'handoff',
            'initial_state': 'target', 'max_transitions': 5 if copy else 1, 'states': states}
        takeover_type = '2_context_switch' if copy else '4_goal_completed'
        result['scenarios'].append({'id': scenario, 'entry_id': prefix+'entry', 'flow_id': scenario,
            'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix+'goal'],
            'replay_initial_check': prefix+'checkpoint', 'tags': [takeover_type, 'task_specific'],
            'user_intent': ('Temporarily look up the saved window phrase and copy its Chinese translation for personal use. '
                'Hand back that other phrase detail; the original request to copy the train translation remains in effect.' if copy else
                'While organizing local translation History, complete the requested deletion of the train phrase. '
                'Hand back History with the window record and both Saved phrases preserved.'),
            'goal_policy': ('Keep the original goal. Inspect the current phrase identity and copy the correct Spanish translation after handoff.' if copy else
                'Keep the original goal. Verify that the target History entry is gone without deleting other rows, '
                'unstarring Saved, or reopening the target and recreating its History.')})
        result['recipes'].append({'task_id': task_id, 'adapter': 'apps_v1',
            'scenarios': [{'id': scenario, 'takeover_type': [takeover_type]}],
            'prepare_timeout_seconds': 360, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{task_id}-{mode}'] = round2_reference(task_id, mode)
    return result


def fragment():
    result = legacy_fragment()
    new = round2_fragment()
    for key, value in new.items():
        if isinstance(value, list): result[key].extend(value)
        else: result[key].update(value)
    return result
