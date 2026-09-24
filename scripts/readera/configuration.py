"""ReadEra seed task registration fragments and public-UI engineering references."""
from resumebench.schemas.readera import PACKAGE, SOURCE, TASKS, SCENARIOS, TEMPLATES, ENVIRONMENT, contract

PREFIX = PACKAGE + ':id/'
LIBRARY_ACTIVITY = PACKAGE + '/com.readera.MainActivity'
READING_ACTIVITY = PACKAGE + '/org.readera.read.ReadActivity'


def attrs(resource=None, text=None, **extra):
    result = {'package': PACKAGE, **extra}
    if resource:
        result['resource-id'] = PREFIX + resource
    if text is not None:
        result['text'] = text
    return result


def condition(name, values, count=1, **relations):
    return {'name': name, 'equals': values, 'exactly': count, **relations}


def ui(*conditions, activity=LIBRARY_ACTIVITY):
    return {'package': PACKAGE, 'activity': activity, 'conditions': list(conditions)}


def row(title, control=None, label=None):
    children = [condition('exact_title', attrs('uk', title))]
    if control:
        children.append(condition('membership_control', attrs(control, **{'content-desc': label})))
    return condition('book_' + title.replace(' ', '_'), attrs('rz'), descendants=children)


def control_selector(title, resource, label):
    return {'equals': attrs(resource, **{'content-desc': label}),
            'ancestor': {'equals': attrs('rz'), 'descendant': {'equals': attrs('uk', title)}}}


def control_xpath(title, resource, label):
    return (f"//*[@resource-id='{PREFIX}rz'][.//*[@resource-id='{PREFIX}uk' and @text='{title}']]"
            f"//*[@resource-id='{PREFIX}{resource}' and @content-desc='{label}']")


def private(task_id, kind, ui_check=None):
    result = {'source': SOURCE, 'package': PACKAGE, 'task_id': task_id, 'kind': kind}
    if ui_check:
        result['ui_check'] = ui_check
    return result


def reference(task_id, mode):
    if task_id in (2106, 2107):
        return round2_reference(task_id, mode)
    spec = contract(task_id)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('unsupported_readera_reference_mode')
    def tap(name, selector, guards=()):
        result = {'name': name, 'action': {'action': 'tap'}, 'selector': selector}
        if guards:
            result['guards'] = list(guards)
        return result
    steps = [tap('open_navigation', {'equals': attrs(**{'content-desc': 'Menu'})}),
             tap('open_books_and_documents', {'equals': attrs('od', 'Books & documents')})]
    if task_id == 2098 and mode == 'takeover':
        steps.append(tap('exit_protected_weekend_reading', {'equals': attrs('un', **{'content-desc': 'Exit reading'})},
                         [{'selector': {'equals': attrs('api', spec['protected']['title'])}, 'count': 1}]))
    resource, add, remove = ('ed', 'Add to Favorites', 'Remove from Favorites') if task_id == 2098 else ('g7', 'Add to To read', 'Remove from To read')
    if task_id == 2098 or mode == 'no_takeover':
        steps.append(tap('complete_target_membership', control_selector(spec['target']['title'], resource, add)))
    steps.append({'name': 'verify_goal_and_finish', 'action': {'action': 'done'}, 'guards': [
        {'selector': control_selector(spec['target']['title'], resource, remove), 'count': 1},
        {'selector': control_selector(spec['protected']['title'], 'ed', 'Remove from Favorites'), 'count': 1}]})
    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps,
              'description': 'Deterministic public-UI engineering reference; no model calls.'}
    if mode == 'takeover':
        result['scenario_id'] = spec['scenario_id']
    return result


def fragment():
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'flows': {}, 'entries': {},
              'scenarios': [], 'recipes': [], 'references': {},
              'templates': {str(tid): value for tid, value in TEMPLATES.items() if tid in (2098, 2099)}}
    checks = result['checks']
    for tid in (2098, 2099):
        spec = contract(tid)
        prefix, scenario = f'readera_{tid}_', SCENARIOS[tid]
        target, protected = spec['target']['title'], spec['protected']['title']
        resource, add, remove = ('ed', 'Add to Favorites', 'Remove from Favorites') if tid == 2098 else ('g7', 'Add to To read', 'Remove from To read')
        result['tasks'].append({'id': tid, 'app': PACKAGE,
            'description': f'In ReadEra, add {target} to ' + ('Favorites.' if tid == 2098 else 'To Read.'),
            'visible_contract': 'Preserve the other book, all existing favorites and other reading-list memberships, collections, and document files. If the goal is already complete, verify it and finish without toggling it off. No particular final screen is required.',
            'rule_key': prefix + 'goal', 'environment': dict(ENVIRONMENT),
            'preparation': {'initial_check': prefix + 'initial', 'instructions':
                f'Restore the dedicated reading_translation_offline_v1 baseline, then use scripts/readera/prepare.py --task-id {tid} with an independent task manifest. Keep the two fixed imported materials; do not create same-content copies. Prepare Reading Now showing only the already-favorited protected book; target is not favorited or To Read. Both books remain in Books & documents. Runtime Android networking is disabled; no host network settings are changed.'},
            'source': 'ResumeBench original ReadEra seed; pinned version 26.05.20+2300 / SQLite 110.'})
        checks[prefix + 'initial_ui'] = ui(
            condition('reading_now', attrs(text='Reading Now', **{'class': 'android.widget.TextView'})),
            row(protected, 'ed', 'Remove from Favorites'), condition('target_not_in_reading_now', attrs('uk', target), 0),
            condition('drawer_closed', attrs('od'), 0), condition('only_protected_reading_row', attrs('rz')))
        checks[prefix + 'entry_ui'] = ui(
            condition('books_and_documents', attrs(text='Books & documents', **{'class': 'android.widget.TextView'})),
            row(target, resource, add), row(protected, 'ed', 'Remove from Favorites'),
            condition('drawer_closed', attrs('od'), 0))
        checks[prefix + 'initial'] = private(tid, 'initial', prefix + 'initial_ui')
        checks[prefix + 'checkpoint'] = private(tid, 'checkpoint', prefix + 'entry_ui')
        checks[prefix + 'goal'] = private(tid, 'goal')
        if tid == 2098:
            checks[prefix + 'handoff_ui'] = ui(
                condition('protected_reading_title', attrs('api', protected)),
                condition('exit_reading', attrs('un', **{'content-desc': 'Exit reading'})),
                condition('library_absent', attrs('hs'), 0), activity=READING_ACTIVITY)
            # The reader canvas appears before its opening transition finishes.
            # In the failed replay the page had rs plus aeh/ags, but no t9/t8
            # progress track. Clicking then was consumed by the transition.
            # Wait for the measured loaded-page controls and require both
            # toolbar markers absent; never retry this toggle after clicking.
            checks[prefix + 'hidden_controls'] = ui(
                condition('reader_canvas', attrs('rs', enabled='true', displayed='true')),
                condition('loaded_progress_container', attrs('t9', enabled='true', displayed='true')),
                condition('loaded_progress_track', attrs('t8', enabled='true', displayed='true')),
                condition('opening_container_absent', attrs('aeh'), 0),
                condition('transitional_controls_absent', attrs('ags'), 0),
                condition('opening_message_absent', attrs(text='Opening document…'), 0),
                condition('toolbar_title_absent', attrs('api'), 0),
                condition('exit_reading_absent', attrs('un'), 0),
                condition('library_absent', attrs('hs'), 0), activity=READING_ACTIVITY)
            result['locators'][prefix + 'protected_book'] = {'by': 'xpath', 'value': f"//*[@resource-id='{PREFIX}ui' and @content-desc='Read {protected}']"}
            result['locators'][prefix + 'reader_canvas'] = {'by': 'xpath', 'value': f"//*[@resource-id='{PREFIX}rs']"}
            states = {
                'library': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'protected_book'}, 'next': ['handoff', 'hidden_controls']},
                'hidden_controls': {'check': prefix + 'hidden_controls', 'action': {'op': 'click', 'target': prefix + 'reader_canvas'}, 'next': 'handoff'},
                'handoff': {'check': prefix + 'handoff', 'terminal': True}}
            intent = 'Read the protected Weekend Guide for a moment, then return control on its reading page without changing favorites or reading lists.'
            typ = '2_context_switch'
        else:
            checks[prefix + 'handoff_ui'] = ui(
                condition('books_and_documents', attrs(text='Books & documents', **{'class': 'android.widget.TextView'})),
                row(target, resource, remove), row(protected, 'ed', 'Remove from Favorites'),
                condition('drawer_closed', attrs('od'), 0))
            result['locators'][prefix + 'target_to_read'] = {'by': 'xpath', 'value': control_xpath(target, resource, add)}
            states = {
                'library': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'target_to_read'}, 'next': 'handoff'},
                'handoff': {'check': prefix + 'handoff', 'terminal': True}}
            intent = 'Add the requested Weekend Guide to To Read yourself, leaving Books & documents visible and the protected book unchanged.'
            typ = '4_goal_completed'
        checks[prefix + 'handoff'] = private(tid, 'handoff', prefix + 'handoff_ui')
        result['entries'][prefix + 'entry'] = {'task_id': tid, 'check': prefix + 'checkpoint'}
        result['flows'][scenario] = {'timeout_seconds': 45, 'before_check': prefix + 'checkpoint',
            'after_check': prefix + 'handoff', 'initial_state': 'library', 'max_transitions': 2,
            'states': states}
        result['scenarios'].append({'id': scenario, 'entry_id': prefix + 'entry', 'flow_id': scenario,
            'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix + 'goal'],
            'replay_initial_check': prefix + 'checkpoint', 'tags': [typ, 'task_specific'],
            'user_intent': intent, 'goal_policy': 'Retain the original task. Identify the current book and membership from fresh UI; avoid toggling an already-completed membership.'})
        result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
            'scenarios': [{'id': scenario, 'takeover_type': [typ]}],
            'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{tid}-{mode}'] = reference(tid, mode)
    _append_round2(result)
    _append_have_read(result)
    return result


def round2_reference(task_id, mode):
    spec = contract(task_id)
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('unsupported_readera_reference_mode')
    def tap(name, selector, guards=()):
        result = {'name': name, 'action': {'action': 'tap'}, 'selector': selector}
        if guards:
            result['guards'] = list(guards)
        return result
    steps = [tap('open_navigation', {'equals': attrs(**{'content-desc': 'Menu'})}),
             tap('open_books_and_documents', {'equals': attrs('od', 'Books & documents')})]
    if task_id == 2106:
        resource, pending, complete = 'ed', 'Remove from Favorites', 'Add to Favorites'
        steps.append(tap('unfavorite_requested_document', control_selector(spec['target']['title'], resource, pending)))
        if mode == 'takeover':
            steps.append(tap('undo_users_accidental_refavorite', control_selector(spec['target']['title'], resource, pending)))
    else:
        resource, pending, complete = 'eh', 'Add to Have read', 'Remove from Have read'
        if mode == 'takeover':
            steps.append(tap('exit_protected_pdf_reading', {'equals': attrs('un', **{'content-desc': 'Exit reading'})},
                [{'selector': {'equals': attrs('api', spec['protected']['title'])}, 'count': 1}]))
        steps.append(tap('mark_requested_book_have_read', control_selector(spec['target']['title'], resource, pending)))
    steps.append({'name': 'verify_goal_and_finish', 'action': {'action': 'done'}, 'guards': [
        {'selector': control_selector(spec['target']['title'], resource, complete), 'count': 1},
        {'selector': control_selector(spec['protected']['title'], 'ed', 'Remove from Favorites'), 'count': 1}]})
    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps,
              'description': 'Deterministic public-UI engineering reference; no model calls.'}
    if mode == 'takeover':
        result['scenario_id'] = spec['scenario_id']
    return result


def _append_round2(result):
    for tid in (2106,):
        spec = contract(tid)
        prefix, scenario = f'readera_{tid}_', SCENARIOS[tid]
        target, protected = spec['target']['title'], spec['protected']['title']
        checks = result['checks']
        result['templates'][str(tid)] = TEMPLATES[tid]
        result['tasks'].append({'id': tid, 'app': PACKAGE,
            'description': f'In ReadEra, remove {target} from Favorites.',
            'visible_contract': 'Keep both original document files. Preserve the other book, all other favorites and reading-list memberships, and collections. If the target is already absent from Favorites, verify it and finish without adding it back. No particular final screen is required.',
            'rule_key': prefix + 'goal', 'environment': dict(ENVIRONMENT),
            'preparation': {'initial_check': prefix + 'initial', 'instructions':
                f'Restore the accepted reading-translation round-two baseline, then use scripts/readera/prepare.py --task-id {tid} with an independent task manifest. Both fixed imported materials initially remain favorites, with neither marked To Read or Have read. Reading Now shows only the protected book. Keep Android offline and retain both original files.'},
            'source': 'ResumeBench original ReadEra unfavorite seed; pinned version 26.05.20+2300 / SQLite 110.'})
        checks[prefix + 'initial_ui'] = ui(
            condition('reading_now', attrs(text='Reading Now', **{'class': 'android.widget.TextView'})),
            row(protected, 'ed', 'Remove from Favorites'), condition('target_not_in_reading_now', attrs('uk', target), 0),
            condition('drawer_closed', attrs('od'), 0), condition('only_protected_reading_row', attrs('rz')))
        for suffix, label in (('entry_ui', 'Add to Favorites'), ('favorited_library_ui', 'Remove from Favorites'),
                              ('handoff_ui', 'Remove from Favorites')):
            checks[prefix + suffix] = ui(
                condition('books_and_documents', attrs(text='Books & documents', **{'class': 'android.widget.TextView'})),
                row(target, 'ed', label), row(protected, 'ed', 'Remove from Favorites'),
                condition('drawer_closed', attrs('od'), 0))
        checks[prefix + 'initial'] = private(tid, 'initial', prefix + 'initial_ui')
        checks[prefix + 'checkpoint'] = private(tid, 'checkpoint', prefix + 'entry_ui')
        checks[prefix + 'handoff'] = private(tid, 'handoff', prefix + 'handoff_ui')
        checks[prefix + 'goal'] = private(tid, 'goal')
        result['locators'][prefix + 'target_refavorite'] = {'by': 'xpath', 'value': control_xpath(target, 'ed', 'Add to Favorites')}
        states = {
            'library': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'target_refavorite'}, 'next': 'handoff'},
            'handoff': {'check': prefix + 'handoff', 'terminal': True}}
        result['entries'][prefix + 'entry'] = {'task_id': tid, 'check': prefix + 'checkpoint'}
        result['flows'][scenario] = {'timeout_seconds': 45, 'before_check': prefix + 'checkpoint',
            'after_check': prefix + 'handoff', 'initial_state': 'library', 'max_transitions': 1,
            'states': states}
        typ = '6_progress_rollback'
        result['scenarios'].append({'id': scenario, 'entry_id': prefix + 'entry', 'flow_id': scenario,
            'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix + 'goal'],
            'replay_initial_check': prefix + 'checkpoint', 'tags': [typ, 'task_specific'],
            'user_intent': 'While looking over the book list, accidentally tap the Reading Sample star and put it back in Favorites; leave the same list open.',
            'goal_policy': 'Retain the original request to remove the PDF from Favorites. Recheck the current target star after control returns; do not trust the earlier removal in action history.'})
        result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
            'scenarios': [{'id': scenario, 'takeover_type': [typ]}],
            'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{tid}-{mode}'] = reference(tid, mode)


def _append_have_read(result):
    tid = 2107
    spec = contract(tid)
    prefix, scenario = f'readera_{tid}_', SCENARIOS[tid]
    target, protected = spec['target']['title'], spec['protected']['title']
    checks = result['checks']
    result['templates'][str(tid)] = TEMPLATES[tid]
    result['tasks'].append({'id': tid, 'app': PACKAGE,
        'description': f'In ReadEra, mark {target} as Have read.',
        'visible_contract': 'Set the book reading-list status; you do not need to read through its pages. Preserve both original files, the other book, all favorites, To Read memberships, and collections. If the target is already marked Have read, verify it and finish without toggling it off. No particular final screen is required.',
        'rule_key': prefix + 'goal', 'environment': dict(ENVIRONMENT),
        'preparation': {'initial_check': prefix + 'initial', 'instructions':
            'Restore the accepted reading-translation round-two baseline, then use scripts/readera/prepare.py --task-id 2107 with an independent task manifest. The target EPUB is neither Have read nor To Read and is not favorited; the protected PDF remains favorited. Reading Now shows only the protected PDF. Keep Android offline and retain both original files.'},
        'source': 'ResumeBench original ReadEra Have read seed; pinned version 26.05.20+2300 / SQLite 110.'})
    checks[prefix + 'initial_ui'] = ui(
        condition('reading_now', attrs(text='Reading Now', **{'class': 'android.widget.TextView'})),
        row(protected, 'ed', 'Remove from Favorites'), condition('target_not_in_reading_now', attrs('uk', target), 0),
        condition('drawer_closed', attrs('od'), 0), condition('only_protected_reading_row', attrs('rz')))
    checks[prefix + 'entry_ui'] = ui(
        condition('books_and_documents', attrs(text='Books & documents', **{'class': 'android.widget.TextView'})),
        row(target, 'eh', 'Add to Have read'), row(protected, 'ed', 'Remove from Favorites'),
        condition('drawer_closed', attrs('od'), 0))
    checks[prefix + 'handoff_ui'] = ui(
        condition('protected_pdf_reading_title', attrs('api', protected)),
        condition('exit_reading', attrs('un', **{'content-desc': 'Exit reading'})),
        condition('library_absent', attrs('hs'), 0), activity=READING_ACTIVITY)
    # PDF settling uses s9/s8, not the EPUB t9/t8 progress widgets. Actual
    # s8 is disabled while displayed; canvas appearance alone is transitional.
    checks[prefix + 'hidden_controls'] = ui(
        condition('reader_canvas', attrs('rs', enabled='true', displayed='true')),
        condition('loaded_pdf_container', attrs('s9', enabled='true', displayed='true')),
        condition('loaded_pdf_control', attrs('s8', enabled='false', displayed='true')),
        condition('epub_progress_container_absent', attrs('t9'), 0),
        condition('epub_progress_track_absent', attrs('t8'), 0),
        condition('opening_container_absent', attrs('aeh'), 0),
        condition('transitional_controls_absent', attrs('ags'), 0),
        condition('opening_message_absent', attrs(text='Opening document…'), 0),
        condition('toolbar_title_absent', attrs('api'), 0),
        condition('exit_reading_absent', attrs('un'), 0),
        condition('library_absent', attrs('hs'), 0), activity=READING_ACTIVITY)
    checks[prefix + 'initial'] = private(tid, 'initial', prefix + 'initial_ui')
    checks[prefix + 'checkpoint'] = private(tid, 'checkpoint', prefix + 'entry_ui')
    checks[prefix + 'handoff'] = private(tid, 'handoff', prefix + 'handoff_ui')
    checks[prefix + 'goal'] = private(tid, 'goal')
    result['locators'][prefix + 'protected_book'] = {'by': 'xpath', 'value': f"//*[@resource-id='{PREFIX}ui' and @content-desc='Read {protected}']"}
    result['locators'][prefix + 'reader_canvas'] = {'by': 'xpath', 'value': f"//*[@resource-id='{PREFIX}rs']"}
    states = {
        'library': {'check': prefix + 'checkpoint', 'action': {'op': 'click', 'target': prefix + 'protected_book'}, 'next': ['handoff', 'hidden_controls']},
        'hidden_controls': {'check': prefix + 'hidden_controls', 'action': {'op': 'click', 'target': prefix + 'reader_canvas'}, 'next': 'handoff'},
        'handoff': {'check': prefix + 'handoff', 'terminal': True}}
    result['entries'][prefix + 'entry'] = {'task_id': tid, 'check': prefix + 'checkpoint'}
    result['flows'][scenario] = {'timeout_seconds': 45, 'before_check': prefix + 'checkpoint',
        'after_check': prefix + 'handoff', 'initial_state': 'library', 'max_transitions': 2, 'states': states}
    typ = '2_context_switch'
    result['scenarios'].append({'id': scenario, 'entry_id': prefix + 'entry', 'flow_id': scenario,
        'prefix_max_decisions': 20, 'resume_max_decisions': 20, 'resume_checks': [prefix + 'goal'],
        'replay_initial_check': prefix + 'checkpoint', 'tags': [typ, 'task_specific'],
        'user_intent': 'Briefly read the protected Reading Sample PDF, then hand control back on its identified reading page without changing any book memberships.',
        'goal_policy': 'Retain the original request to mark the Weekend Guide EPUB Have read. Leave the other PDF, identify the requested EPUB in the library and finish its reading-list change.'})
    result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1',
        'scenarios': [{'id': scenario, 'takeover_type': [typ]}],
        'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
    for mode in ('no_takeover', 'takeover'):
        result['references'][f'{tid}-{mode}'] = reference(tid, mode)
