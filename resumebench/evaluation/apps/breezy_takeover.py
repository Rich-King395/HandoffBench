"""Private saved-city rollback and explicitly authorized app-theme preservation."""
from copy import deepcopy
from resumebench.schemas.breezy import LONDON, PACKAGE, SOURCE, contract
from resumebench.evaluation.apps import breezy as ge


def targets(snapshot, spec):
    return [r for r in snapshot['tables']['locations'] if ge.matches_city(r, spec['target_city'])]


def city_fixture_valid(snapshot, spec, *, checkpoint=False):
    cities = snapshot['tables']['locations']
    london = [r for r in cities if ge.matches_city(r, LONDON)]
    saved = checkpoint and spec['takeover_variant'] == 'rollback_city'
    return (snapshot['task_id'] == spec['task_id'] and len(london) == 1
            and london[0]['weather_source'] == 'metno' and ge.temperature_unit(snapshot) == 'f'
            and len(targets(snapshot, spec)) == int(saved) and len(cities) == 1 + int(saved)
            and (spec['takeover_variant'] != 'additional_theme'
                 or ge.app_dark_mode(snapshot) == spec['initial_dark_mode']))


def city_inventory(snapshot, spec, *, omit_theme=False):
    """Protect every business field and relative city order, excluding the target.

    Like the existing round-2 tasks, compare parameter business keys and values,
    not synthetic SQLite IDs that Breezy replaces during refresh. Raw evidence
    retains and validates those IDs. Original seed scoring is untouched.
    """
    ge.validate_breezy_snapshot(snapshot)
    matched = targets(snapshot, spec)
    omit = matched[0]['formatted_id'] if len(matched) == 1 else None
    result = deepcopy(ge.protected_inventory(snapshot, omit_city=omit))
    for row in result['parameters']:
        row.pop('_id')
    result['parameters'].sort(key=lambda r: (r['location_formatted_id'], r['source'], r['parameter']))
    if omit_theme:
        result['preferences'].pop('dark_mode', None)
    return result


def theme_effect(spec):
    return {f"breezy_{spec['task_id']}_app_theme": {
        'source': SOURCE, 'target': PACKAGE, 'field': 'dark_mode', 'value': spec['user_dark_mode']}}


def evaluate_city(snapshot, initial, spec, kind, state):
    additional = spec['takeover_variant'] == 'additional_theme'
    active = state.get('active_user_effects', {})
    if not isinstance(active, dict) or active and (not additional or active != theme_effect(spec)):
        raise ge.BreezyEvidenceError('invalid_active_breezy_theme_effect')
    expected = int(kind == 'goal' or kind == 'checkpoint' and not additional)
    # Only an exact target identity may be added, removed or re-added.
    preserved = city_inventory(snapshot, spec, omit_theme=additional) == city_inventory(initial, spec, omit_theme=additional)
    checks = [('unique_exact_target_city_count', len(targets(snapshot, spec)) == expected),
              ('complete_existing_city_sources_order_parameters_and_preferences_preserved', preserved)]
    if additional:
        desired = spec['user_dark_mode'] if kind == 'handoff' or kind == 'goal' and active else spec['initial_dark_mode']
        checks.append(('explicit_authorized_app_theme', ge.app_dark_mode(snapshot) == desired))
    return checks


def validate_user_effects(scenario, task, flow, checker):
    from resumebench.core.user_effects import UserEffectConfigError, _required_exact
    spec = contract(task['id']); rules = checker.config['checks']; prefix = f"breezy_{task['id']}_"
    if spec.get('takeover_variant') != 'additional_theme' or task['app'] != PACKAGE:
        raise UserEffectConfigError('Breezy effect requires a registered additional-theme instance')
    effects = theme_effect(spec)
    declaration = {key: {**value, 'evidence_check': flow['after_check']} for key, value in effects.items()}
    if scenario['user_effects'] != declaration:
        raise UserEffectConfigError('Breezy effect must match the exact registered app-theme edit')
    for name, kind in ((task['preparation']['initial_check'], 'initial'), (task['rule_key'], 'goal'),
                       (flow['before_check'], 'checkpoint'), (flow['after_check'], 'handoff')):
        rule = rules[name]; ge.validate_breezy_rule(rule)
        if rule['task_id'] != task['id'] or rule['kind'] != kind:
            raise UserEffectConfigError('Breezy effect must bind exact task and persisted boundary kinds')
    if scenario['resume_checks'] != [task['rule_key']]:
        raise UserEffectConfigError('Breezy effect requires its exact theme-preserving goal on resume')
    ui = rules.get(rules[flow['after_check']].get('ui_check'), {})
    if ui.get('package') != PACKAGE or not _required_exact(ui.get('conditions', []), 'London'):
        raise UserEffectConfigError('Breezy handoff must show London and prove persisted Dark privately')
    return effects
