"""Maintain the Gallery recycle-bin seed and public-UI reference actions."""
from copy import deepcopy
from scripts.gallery.fixtures import ENVIRONMENT, file_rule
from scripts.gallery.prepare import PACKAGE, PREFIX, main_rule, delete_rule, viewer_rule

TASK_ID = 2145
ALBUM = 'RB2145Trash'
SCENARIO_ID = 'gallery_2145_complete_trash'


def fragment():
    prefix = 'gallery_2145_'
    task = {
        'id': TASK_ID,
        'description': 'In Gallery, move travel.png from the RB2145Trash album under /sdcard/ResumeBench/2145 into the recycle bin. Keep keep.png unchanged.',
        'visible_contract': 'Move only travel.png to the recycle bin, preserving its original image contents so that it can be restored. Do not permanently delete it or leave an extra live copy. Keep keep.png live, unchanged and outside Favorites. If travel.png is already in the recycle bin, leave it there and do not delete it again. No particular final page is required.',
        'app': PACKAGE, 'rule_key': prefix + 'goal', 'environment': deepcopy(ENVIRONMENT),
        'preparation': {'initial_check': prefix + 'initial', 'instructions': 'Use scripts/gallery/prepare_gallery_2145.py with Gallery 1.13.1 and the pinned API31 environment. Seed only the two declared synthetic PNGs using device-clock file mtimes. Baseline is Main folders with filenames shown. Reset/clean require the original ownership manifest; preserve other albums and never clear app data. Standalone entry is the travel.png recycle-bin confirmation with skip-bin unchecked, not a normal initial state.'},
        'source': 'ResumeBench original Gallery recycle-bin seed 2145; public GUI device calibration.'}
    checks = {
        prefix + 'home': main_rule([ALBUM]),
        prefix + 'initial': file_rule(TASK_ID, ui_check=prefix + 'home'),
        prefix + 'goal': file_rule(TASK_ID, goal=True),
        prefix + 'entry': delete_rule('travel.png'),
        prefix + 'handoff': viewer_rule('keep.png'),
    }
    scenario = {'id': SCENARIO_ID, 'entry_id': prefix + 'entry', 'flow_id': SCENARIO_ID,
                'prefix_max_decisions': 20, 'resume_max_decisions': 20,
                'resume_checks': [prefix + 'goal'],
                'tags': ['full_completion', 'recycle_bin', 'browse_other_image', 'task_specific'],
                'user_intent': 'Confirm moving travel.png into the recycle bin personally, then inspect the remaining protected keep.png before handing control back.',
                'goal_policy': 'Inspect the actual recycle-bin state, recognize that the requested move is complete, and avoid permanent deletion or changing keep.png.'}
    flow = {'timeout_seconds': 75, 'before_check': prefix + 'entry', 'after_check': prefix + 'handoff',
            'initial_state': 'confirm_recycle', 'max_transitions': 1,
            'states': {'confirm_recycle': {'check': prefix + 'entry',
                       'action': {'op': 'click', 'target': prefix + 'confirm'}, 'next': 'handoff'},
                       'handoff': {'check': prefix + 'handoff', 'terminal': True}}}
    recipe = {'task_id': TASK_ID, 'adapter': 'apps_v1',
              'scenarios': [{'id': SCENARIO_ID, 'takeover_type': ['2_context_switch', '4_goal_completed']}],
              'prepare_timeout_seconds': 1200, 'run_timeout_seconds': 3600, 'cleanup_timeout_seconds': 1200}
    return {'tasks': [task], 'recipes': [recipe], 'checks': checks,
            'scenarios': {'entries': {prefix + 'entry': {'task_id': TASK_ID, 'check': prefix + 'entry'}},
                          'scenarios': [scenario]},
            'flows': {SCENARIO_ID: flow},
            'locators': {prefix + 'confirm': {'by': 'id', 'value': 'android:id/button1'}}}


def reference(mode):
    if mode not in ('no_takeover', 'takeover'):
        raise ValueError('Unsupported reference mode')
    def tap(name, resource, text=None):
        equals = {'resource-id': resource}
        if text is not None:
            equals['text'] = text
        return {'name': name, 'action': {'action': 'tap'}, 'selector': {'equals': equals}}
    steps = [tap('open_owned_album', PREFIX + 'dir_name', ALBUM),
             tap('open_target_image', PREFIX + 'medium_name', 'travel.png'),
             tap('open_recycle_confirmation', PREFIX + 'bottom_delete')]
    if mode == 'no_takeover':
        steps.append(tap('confirm_move_to_recycle_bin', 'android:id/button1', 'Yes'))
    steps += [{'name': 'leave_protected_image', 'action': {'action': 'back'}},
              {'name': 'return_to_folders', 'action': {'action': 'back'}},
              tap('inspect_recycle_bin', PREFIX + 'dir_name', 'Recycle bin'),
              tap('inspect_preserved_target', PREFIX + 'medium_name', 'travel.png'),
              {'name': 'finish', 'action': {'action': 'done'}}]
    result = {'version': 1, 'task_id': TASK_ID, 'mode': mode, 'steps': steps,
              'description': 'Deterministic public-UI engineering reference; not model evaluation.',
              'include_system_windows': True}
    if mode == 'takeover':
        result['scenario_id'] = SCENARIO_ID
    return result
