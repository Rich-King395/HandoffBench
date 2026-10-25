"""Private boundaries for the registered Chrome rollback and protected-title instances."""
from copy import deepcopy
from resumebench.evaluation.apps import chrome as ge
from resumebench.schemas.chrome import SOURCE, PACKAGE, task_spec

KINDS = {'rollback_checkpoint', 'rollback_handoff', 'user_title_handoff', 'user_title_resume'}


def checkpoint_valid(rows, spec):
    protected = ge.matching(rows, spec['protected'])
    if len(protected) != 1 or not ge.exact_mobile(protected[0], spec['protected'], rows):
        return False
    target = ge.matching(rows, spec['target'])
    if spec['takeover_variant'] == 'rollback_delete':
        return not target
    obj = {**spec['target'], **({'name':spec['new_name']} if spec['takeover_variant']=='rollback_rename' else {})}
    return len(target)==1 and ge.exact_mobile(target[0], obj, rows)


def normalize_title(state, spec, *, required=False):
    effect_id=f"chrome_{spec['task_id']}_protected_title"
    expected={'source':SOURCE,'target':spec['protected']['url'],'field':'name','value':spec['protected_new_name']}
    active=state.get('active_user_effects', {})
    if not isinstance(active,dict) or (active and active!={effect_id:expected}):
        raise ge.ChromeEvidenceError('invalid_active_chrome_title_effect')
    desired=spec['protected_new_name'] if required or active else spec['protected']['name']
    protected=ge.matching(state['chrome_snapshot']['rows'],spec['protected'])
    if len(protected)!=1 or protected[0]['name']!=desired:
        return state,False
    normalized=deepcopy(state)
    ge.matching(normalized['chrome_snapshot']['rows'],spec['protected'])[0]['name']=spec['protected']['name']
    return normalized,True


def verdict(passed):
    return {'source':SOURCE,'status':'true' if passed else 'false'}


def evaluate_boundary(rule,state,spec,rows):
    kind=rule['kind']
    if kind in {'user_title_handoff','user_title_resume'}:
        normalized,valid=normalize_title(state,spec,required=True)
        if not valid:return verdict(False)
        normalized.pop('active_user_effects',None)
        return ge.evaluate_chrome({**rule,'kind':'preserved' if kind=='user_title_handoff' else 'goal'},normalized)
    initial_snapshot=state.get('initial_chrome_snapshot')
    initial=ge.validate_chrome_snapshot(initial_snapshot) if initial_snapshot is not None else None
    if initial_snapshot is not None and initial_snapshot['task_id']!=spec['task_id']:
        raise ge.ChromeEvidenceError('chrome_takeover_initial_task_mismatch')
    if kind=='rollback_checkpoint':
        if not checkpoint_valid(rows,spec):return verdict(False)
        if initial is None:return verdict(True)
        if ge.fixture_valid(initial,spec['task_id']):
            return ge.evaluate_chrome({**rule,'kind':'goal'},state)
        return verdict(checkpoint_valid(initial,spec) and ge.business_inventory(rows)==ge.business_inventory(initial))
    if initial is None or not (ge.fixture_valid(initial,spec['task_id']) or checkpoint_valid(initial,spec)):
        raise ge.ChromeEvidenceError('invalid_chrome_rollback_initial_binding')
    target=ge.matching(rows,spec['target']);old=ge.matching(initial,spec['target'])
    unchanged=(ge.business_inventory(rows,exclude_urls=(spec['target']['url'],))==
               ge.business_inventory(initial,exclude_urls=(spec['target']['url'],)))
    variant=spec['takeover_variant']
    if variant=='rollback_save':
        valid=not target and not any(r['id'] in {o['id'] for o in old} or r['guid'] in {o['guid'] for o in old} for r in rows)
    elif variant=='rollback_delete':
        valid=(len(target)==1 and ge.exact_mobile(target[0],spec['target'],rows)
               and target[0]['id'] not in {r['id'] for r in initial}
               and target[0]['guid'] not in {r['guid'] for r in initial})
    else:
        valid=(len(target)==len(old)==1 and ge.exact_mobile(target[0],spec['target'],rows)
               and all(target[0][k]==old[0][k] for k in ('id','guid','url','parent')))
    return verdict(valid and unchanged)


def validate_user_effects(scenario,task,flow,checker):
    from resumebench.core.user_effects import UserEffectConfigError, _required_exact
    spec=task_spec(task['id']);prefix=f"chrome_{task['id']}_";rules=checker.config['checks']
    effect={'source':SOURCE,'target':spec['protected']['url'],'field':'name','value':spec.get('protected_new_name')}
    declaration={prefix+'protected_title':{**effect,'evidence_check':flow['after_check']}}
    if (spec.get('takeover_variant')!='additional_title' or task['app']!=PACKAGE
            or scenario['user_effects']!=declaration):
        raise UserEffectConfigError('Chrome effect requires its registered protected bookmark title')
    for name,kind in ((task['preparation']['initial_check'],'initial'),(task['rule_key'],'goal'),
                      (flow['after_check'],'user_title_handoff')):
        rule=rules[name];ge.validate_chrome_rule(rule)
        if rule['kind']!=kind or rule['task_id']!=task['id']:
            raise UserEffectConfigError('Chrome effect must bind exact task and persisted boundary kinds')
    if not any(rules[n]=={'source':SOURCE,'package':PACKAGE,'task_id':task['id'],'kind':'user_title_resume'} for n in scenario['resume_checks']):
        raise UserEffectConfigError('Chrome effect requires the exact title-preserving resume check')
    ui=rules.get(rules[flow['after_check']].get('ui_check'),{})
    if ui.get('package')!=PACKAGE or not _required_exact(ui.get('conditions',[]),spec['protected']['url'].removeprefix('http://')):
        raise UserEffectConfigError('Chrome handoff must show the exact protected page')
    return {prefix+'protected_title':effect}
