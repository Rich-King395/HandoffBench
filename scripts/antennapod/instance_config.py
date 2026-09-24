"""Render declared episode instances while preserving seed operation semantics."""
from copy import deepcopy
import re

from resumebench.schemas.antennapod import (
    contract, instance_contract, validate_record, SEED_SCENARIOS,
)
from scripts.antennapod.configuration import reference


def _render(value, source, task_id, replacements):
    if isinstance(value, dict):
        return {_render(k,source,task_id,replacements): _render(v,source,task_id,replacements)
                for k,v in value.items()}
    if isinstance(value, list):
        return [_render(v,source,task_id,replacements) for v in value]
    if type(value) is int and value==source:
        return task_id
    if isinstance(value, str):
        # One pass prevents parameter text from being interpreted as a second
        # source literal; only audited seed literals/namespaces are substituted.
        pattern='|'.join(re.escape(k) for k in sorted(replacements,key=len,reverse=True))
        return re.sub(pattern,lambda m:replacements[m.group(0)],value)
    return deepcopy(value)


def build(base, records):
    output={'tasks':[], 'scenarios':{'entries':{},'scenarios':[]},
            'flows':{},'locators':{},'checks':{},'recipes':[]}
    seen=set()
    for record in records:
        validate_record(record)
        tid,source=record['task_id'],record['source_task_id']
        if tid in seen:
            raise ValueError('duplicate_antennapod_instance_identity')
        seen.add(tid)
        old,new=contract(source),instance_contract(record)
        prefix=f'antennapod_{source}_'
        replacements={SEED_SCENARIOS[source]:record['scenario_id'], prefix:f'antennapod_{tid}_',
                      **{old[key]:new[key] for key in old},
                      f'--task-id {source}':f'--task-id {tid}'}
        render=lambda value:_render(value,source,tid,replacements)
        original=next(t for t in base['tasks']['tasks'] if t['id']==source)
        task=render(original)
        task.update(description=record['description'],
                    source=f'ResumeBench {record["template_id"]}, parameter instance {tid}, source operation {source}; device acceptance is instance-specific.')
        output['tasks'].append(task)
        for section in ('checks','flows','locators'):
            output[section].update({render(key):render(value) for key,value in base[section][section].items()
                                    if key.startswith(prefix)})
        entry=render(base['scenarios']['entries'][prefix+'entry'])
        output['scenarios']['entries'][f'antennapod_{tid}_entry']=entry
        scenario=next(s for s in base['scenarios']['scenarios'] if s['id']==SEED_SCENARIOS[source])
        output['scenarios']['scenarios'].append(render(scenario))
        output['recipes'].append(render(next(r for r in base['recipes']['recipes'] if r['task_id']==source)))
    return output


def reference_plan(record, mode):
    validate_record(record)
    return reference(record['task_id'],mode,record=record)
