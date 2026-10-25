"""Prepare declared new replay progress through existing public GUI helpers."""
import json
from resumebench.evaluation.apps.chrome import evaluate_chrome, SOURCE, PACKAGE
from scripts.chrome.extension_prepare import edit_name


def run(p,state,*,manifest_path,seed_owned_bookmarks=False):
    variant=p.spec['takeover_variant']
    if variant=='rollback_move':
        return p._run_original(state,manifest_path=manifest_path,seed_owned_bookmarks=seed_owned_bookmarks)
    p._run_original('baseline',manifest_path=manifest_path,seed_owned_bookmarks=seed_owned_bookmarks)
    initial=p.snapshot()
    if p.spec['source_task_id']==2082 and (state=='entry' or variant=='additional_title'):
        p.click(xpath=f"//*[@resource-id='{PACKAGE}:id/tab_title' and @content-desc='{p.target['name']}, tab']")
        p.wait(lambda s:p.page(s,p.target),'takeover_target_page')
    if state=='entry' and variant.startswith('rollback_'):
        if variant=='rollback_save':p.bookmark(p.target,True)
        elif variant=='rollback_delete':p.bookmark(p.target,False)
        elif variant=='rollback_rename':
            p.open_bookmarks();edit_name(p,p.target['name'],p.spec['new_name']);p.click('close_menu_id')
    elif variant=='rollback_rename':
        p.open_bookmarks()
    if state=='entry':p.open_bookmarks()
    final_ui=p.capture('takeover_'+state);final=p.snapshot()
    kind='rollback_checkpoint' if state=='entry' and variant.startswith('rollback_') else 'initial'
    check=evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':p.task_id,'kind':kind},
                          {'chrome_snapshot':final,'initial_chrome_snapshot':initial})
    if check['status']!='true':
        from scripts.chrome.prepare import PreparationError
        raise PreparationError('chrome_takeover_prepared_inventory_incorrect')
    (p.output/'final-snapshot.json').write_text(json.dumps(final,indent=2)+'\n')
    p.report.update(persisted_check=check,final_state=state,final_ui=final_ui.get('directory'))
    return final_ui
