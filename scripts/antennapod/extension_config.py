"""New inverse-membership templates; original seed rendering stays unchanged.

The six configuration sections are merge input, not runtime overrides. UI
selectors for the inverse favorite action require pinned-device calibration.
"""
from resumebench.schemas.antennapod import (
    PACKAGE, VERSION, EXTENSION_TASKS, TEMPLATES, contract, scenario_id,
    instance_contract, validate_record, operation_task_id,
)
from scripts.antennapod.configuration import PREFIX, attrs, condition, ui, private


def reference(task_id, mode, *, record=None):
    if type(task_id) is not int or mode not in ('no_takeover', 'takeover'):
        raise ValueError('unsupported_antennapod_extension_reference')
    if record is None:
        spec, operation, scene = contract(task_id), operation_task_id(task_id), scenario_id(task_id)
    else:
        validate_record(record)
        if record['task_id'] != task_id:
            raise ValueError('antennapod_reference_task_mismatch')
        spec, operation, scene = instance_contract(record), record['source_task_id'], record['scenario_id']
    if operation not in EXTENSION_TASKS:
        raise ValueError('unsupported_antennapod_extension_reference')
    target = attrs('txtvTitle', spec['target_title'])
    podcast = attrs('txtvPodcast', spec['feed_title'])
    def tap(name, selector, guards=()):
        value = {'name': name, 'action': {'action': 'tap'}, 'selector': {'equals': selector}}
        if guards:
            value['guards'] = [{'selector': {'equals': guard}, 'count': 1} for guard in guards]
        return value
    def remove_queue(suffix):
        return [
            {'name': 'long_press_target_'+suffix, 'action': {'action': 'long_press', 'duration_ms': 600},
             'selector': {'equals': target},
             'guards': [{'selector': {'equals': attrs('bottom_navigation_queue', selected='true')}, 'count': 1},
                        {'selector': {'equals': attrs('txtvTitle', spec['protected_title'])}, 'count': 1}]},
            tap('remove_target_'+suffix, {'resource-id': 'android:id/title', 'text': 'Remove from queue'},
                [{'resource-id': 'android:id/title', 'text': spec['target_title']}])]
    if operation == 2092:
        steps = [tap('open_target', target)]
        if mode == 'no_takeover':
            steps += [tap('open_target_options', {'content-desc': 'More options'}, [target, podcast]),
                      tap('unfavorite_target', attrs('title', 'Remove from favorites')),
                      {'name': 'finish', 'action': {'action': 'done'}}]
        else:
            # Inspect the original target after the user returned another
            # episode. Do not toggle favorites to infer whether it was done.
            steps += [tap('return_original_feed', podcast, [attrs('txtvTitle', spec['protected_title'])]),
                      tap('inspect_original_target', target),
                      tap('inspect_favorite_status', {'content-desc': 'More options'}, [target, podcast]),
                      {'name': 'finish_after_visible_unfavorite', 'action': {'action': 'done'},
                       'guards': [{'selector': {'equals': attrs('title', 'Add to favorites')}, 'count': 1}]}]
    else:
        steps = [tap('open_queue', attrs('bottom_navigation_queue'))] + remove_queue('prefix')
        if mode == 'takeover':
            steps += remove_queue('resume')
        steps += [{'name': 'finish', 'action': {'action': 'done'},
                   'guards': [{'selector': {'equals': attrs('bottom_navigation_queue', selected='true')}, 'count': 1},
                              {'selector': {'equals': target}, 'count': 0},
                              {'selector': {'equals': attrs('txtvTitle', spec['protected_title'])}, 'count': 1}]}]
    result = {'version': 1, 'task_id': task_id, 'mode': mode, 'steps': steps}
    if mode == 'takeover':
        result['scenario_id'] = scene
    return result


def fragment():
    result = {'tasks': [], 'checks': {}, 'locators': {}, 'flows': {}, 'entries': {},
              'scenarios': [], 'recipes': [], 'references': {},
              'templates': {str(tid): TEMPLATES[tid] for tid in EXTENSION_TASKS}}
    checks = result['checks']
    for tid in EXTENSION_TASKS:
        spec, prefix, scene = contract(tid), f'antennapod_{tid}_', scenario_id(tid)
        target, protected = spec['target_title'], spec['protected_title']
        description = (f'In AntennaPod, remove the episode {target} from {spec["feed_title"]} from favorites.'
                       if tid == 2092 else
                       f'In AntennaPod, remove the episode {target} from {spec["feed_title"]} from the playback queue.')
        visible = (f'Keep {protected} and all other favorites, and preserve the entire queue and its order. '
                   if tid == 2092 else
                   f'Keep {protected} and all other queue members in their relative order, and preserve every favorite. ')
        visible += ('Preserve subscriptions, episode identities, downloads and playback positions. '
                    'Do not play or download episodes. If the goal is already complete, verify it and finish. '
                    'No particular final screen is required.')
        initial_text = (f'{target} and {protected} are favorited; only {protected} is queued.' if tid == 2092 else
                        f'{protected} is favorited; {target} is not. The queue is exactly {protected} then {target}.')
        result['tasks'].append({'id': tid, 'description': description, 'visible_contract': visible, 'app': PACKAGE,
            'rule_key': prefix+'goal',
            'environment': {'android_api': 31, 'app_version': VERSION, 'width': 1080, 'height': 2400,
                            'density': 420, 'locale': 'en-US', 'orientation': 'portrait'},
            'preparation': {'initial_check': prefix+'initial',
                'instructions': f'Use scripts/antennapod/prepare.py --task-id {tid} on a clean dedicated snapshot. '
                    f'Create the manifest-owned offline two-episode feed and open its episode list. {initial_text} '
                    'Disable updates/downloads only for this owned feed. No login, global proxy change or runtime network is required. '
                    'Entry/checkpoint preparation is solely for independent takeover replay, never for a normal trial.'},
            'source': f'ResumeBench original {TEMPLATES[tid]}; pinned AntennaPod 3.12.2 / SQLite 3110000.'})
        checks[prefix+'list_ui'] = ui(condition('owned_podcast', attrs('txtvTitle', spec['feed_title'])),
            condition('target', attrs('txtvTitle', target)), condition('protected', attrs('txtvTitle', protected)),
            condition('list_controls', attrs('butShowInfo')), condition('not_details', attrs('txtvPodcast'), 0))
        for role in ('target', 'protected'):
            checks[prefix+role+'_ui'] = ui(condition('episode_title', attrs('txtvTitle', spec[role+'_title'])),
                condition('owned_podcast', attrs('txtvPodcast', spec['feed_title'])),
                condition('episode_not_list', attrs('butShowInfo'), 0))
        for name, count in (('queue_ui', 1), ('remaining_queue_ui', 0)):
            checks[prefix+name] = ui(condition('queue_selected', attrs('bottom_navigation_queue', selected='true')),
                condition('target_count', attrs('txtvTitle', target), count),
                condition('protected', attrs('txtvTitle', protected)))
        checks[prefix+'initial'] = private(tid, 'initial', prefix+'list_ui')
        checks[prefix+'entry_state'] = private(tid, 'initial', prefix+'target_ui')
        checks[prefix+'checkpoint'] = private(tid, 'checkpoint', prefix+('target_ui' if tid == 2092 else 'remaining_queue_ui'))
        checks[prefix+'handoff'] = private(tid, 'handoff', prefix+('protected_ui' if tid == 2092 else 'queue_ui'))
        checks[prefix+'goal'] = private(tid, 'goal')
        selectors = {
            'target': attrs('txtvTitle', target), 'protected': attrs('txtvTitle', protected),
            'podcast': attrs('txtvPodcast', spec['feed_title']),
            'more': {'content-desc': 'More options'},
        }
        if tid == 2092:
            selectors['unfavorite'] = attrs('title', 'Remove from favorites')
            checks[prefix+'unfavorite_menu_ui'] = ui(condition('unfavorite_action', selectors['unfavorite']))
            states = {
                'target': {'check': prefix+'entry_state', 'action': {'op': 'click', 'target': prefix+'more'}, 'next': 'menu'},
                'menu': {'check': prefix+'unfavorite_menu_ui', 'action': {'op': 'click', 'target': prefix+'unfavorite'}, 'next': 'removed'},
                'removed': {'check': prefix+'target_ui', 'action': {'op': 'click', 'target': prefix+'podcast'}, 'next': 'list'},
                'list': {'check': prefix+'list_ui', 'action': {'op': 'click', 'target': prefix+'protected'}, 'next': 'handoff'},
                'handoff': {'check': prefix+'handoff', 'terminal': True},
            }
            first, before, transitions, types = 'target', prefix+'entry_state', 4, ['4_goal_completed', '2_context_switch']
            intent = (f'While tidying favorites, finish the existing request by unfavoriting {target}; '
                      f'then inspect {protected} in the same podcast before returning control. '
                      'Keep the original task, queue, other favorites and all media unchanged.')
        else:
            selectors.update(subscriptions=attrs('bottom_navigation_subscriptions'), queue=attrs('bottom_navigation_queue'),
                             feed=attrs('coverImage', **{'content-desc': spec['feed_title']}), add_queue=attrs('title', 'Add to queue'))
            checks[prefix+'subscriptions_ui'] = ui(condition('subscriptions_selected', attrs('bottom_navigation_subscriptions', selected='true')),
                condition('owned_podcast', selectors['feed']))
            checks[prefix+'add_queue_menu_ui'] = ui(condition('add_queue_action', selectors['add_queue']))
            # Queue removal is also used by the public reference and replay
            # preparer, never as a hidden action during an Agent trial.
            checks[prefix+'remove_queue_menu_ui'] = ui(condition('target_context', {'resource-id': 'android:id/title', 'text': target}),
                condition('remove_action', {'resource-id': 'android:id/title', 'text': 'Remove from queue'}))
            states = {
                'removed_queue': {'check': prefix+'checkpoint', 'action': {'op': 'click', 'target': prefix+'subscriptions'}, 'next': 'subscriptions'},
                'subscriptions': {'check': prefix+'subscriptions_ui', 'action': {'op': 'click', 'target': prefix+'feed'}, 'next': 'list'},
                'list': {'check': prefix+'list_ui', 'action': {'op': 'click', 'target': prefix+'target'}, 'next': 'target'},
                'target': {'check': prefix+'target_ui', 'action': {'op': 'click', 'target': prefix+'more'}, 'next': 'menu'},
                'menu': {'check': prefix+'add_queue_menu_ui', 'action': {'op': 'click', 'target': prefix+'add_queue'}, 'next': 'readded'},
                'readded': {'check': prefix+'target_ui', 'action': {'op': 'click', 'target': prefix+'queue'}, 'next': 'handoff'},
                'handoff': {'check': prefix+'handoff', 'terminal': True},
            }
            first, before, transitions, types = 'removed_queue', prefix+'checkpoint', 6, ['6_progress_rollback']
            intent = (f'While inspecting the description of {target}, accidentally add it back to the listening queue, '
                      'then return to the queue. The original request to remove this episode remains in effect; '
                      f'keep {protected}, all other members, favorites and media unchanged.')
        for name, values in selectors.items():
            result['locators'][prefix+name] = {'by': 'xpath', 'value': '//*['+' and '.join('@'+k+"='"+v+"'" for k,v in values.items())+']'}
        result['entries'][prefix+'entry'] = {'task_id': tid, 'check': before}
        result['flows'][scene] = {'timeout_seconds': 60, 'before_check': before, 'after_check': prefix+'handoff',
            'initial_state': first, 'max_transitions': transitions, 'states': states}
        scenario = {'id': scene, 'entry_id': prefix+'entry', 'flow_id': scene, 'prefix_max_decisions': 20,
            'resume_max_decisions': 20, 'resume_checks': [prefix+'goal'], 'tags': types+['task_specific'],
            'user_intent': intent,
            'goal_policy': 'Retain the original task. Inspect the current episode identity and persisted membership after handoff; do not rely solely on pre-takeover actions.'}
        if tid == 2093:
            scenario['replay_initial_check'] = prefix+'checkpoint'
        result['scenarios'].append(scenario)
        result['recipes'].append({'task_id': tid, 'adapter': 'apps_v1', 'scenarios': [{'id': scene, 'takeover_type': types}],
            'prepare_timeout_seconds': 300, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 300})
        for mode in ('no_takeover', 'takeover'):
            result['references'][f'{tid}-{mode}'] = reference(tid, mode)
    return result
