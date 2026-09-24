"""Manifest-bound GUI preparation for Chrome rename and folder-move seeds."""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path

from resumebench.schemas.chrome import PACKAGE, task_spec
from resumebench.evaluation.apps.chrome import (business_inventory, matching, exact_mobile,
    extension_folder, extension_fixture_valid, validate_chrome_snapshot, evaluate_chrome, SOURCE)


def unrelated(rows, spec):
    exclude={spec['target']['url'],spec['protected']['url']}
    owned_folder=extension_folder(rows,spec) if spec['operation']=='move' else None
    remaining=[r for r in rows if r.get('url') not in exclude and (owned_folder is None or r['id']!=owned_folder['id'])]
    return business_inventory(remaining)


def seed(snapshot, serial):
    from scripts.chrome.prepare import PreparationError
    rows=validate_chrome_snapshot(snapshot);spec=task_spec(snapshot['task_id'])
    names={spec['target']['name'],spec['protected']['name'],spec.get('new_name'),spec.get('folder_name')}-{None}
    if any(r['name'] in names or r.get('url') in (spec['target']['url'],spec['protected']['url']) for r in rows):
        raise PreparationError('chrome_extension_collision_without_ownership')
    return {'version':4 if spec['instance'] else 3,'package':PACKAGE,'device':serial,'task_id':spec['task_id'],
        'template_id':spec['template_id'],'parameters_sha256':spec['parameters_sha256'],
        'ownership':'reserved_previously_absent_exact_urls_and_folder','owned':[spec['target'],spec['protected']],
        'owned_folder':spec.get('folder_name'),'original_snapshot':deepcopy(snapshot),
        'unrelated':unrelated(rows,spec),'created_at':datetime.now(timezone.utc).isoformat(),
        **({'source_task_id':spec['source_task_id']} if spec['instance'] else {})}


def validate(manifest,snapshot,serial):
    from scripts.chrome.prepare import PreparationError
    rows=validate_chrome_snapshot(snapshot);spec=task_spec(snapshot['task_id'])
    fields={'version','package','device','task_id','template_id','parameters_sha256','ownership','owned','owned_folder','original_snapshot','unrelated','created_at'}
    if spec['instance']:
        fields.add('source_task_id')
    if (not isinstance(manifest,dict) or not fields<=set(manifest) or set(manifest)-fields-{'identities'}
        or type(manifest['version']) is not int or manifest['version']!=(4 if spec['instance'] else 3)
        or (spec['instance'] and manifest['source_task_id']!=spec['source_task_id'])
        or manifest['package']!=PACKAGE or manifest['device']!=serial
        or any(manifest[k]!=spec[k] for k in ('task_id','template_id','parameters_sha256'))
        or manifest['ownership']!='reserved_previously_absent_exact_urls_and_folder'
        or manifest['owned']!=[spec['target'],spec['protected']] or manifest['owned_folder']!=spec.get('folder_name')):
        raise PreparationError('invalid_chrome_extension_manifest')
    original=validate_chrome_snapshot(manifest['original_snapshot'])
    if manifest['original_snapshot']['task_id']!=spec['task_id']:
        raise PreparationError('chrome_extension_original_task_mismatch')
    expected=seed(manifest['original_snapshot'],serial)
    if manifest['unrelated']!=expected['unrelated'] or unrelated(rows,spec)!=expected['unrelated']:
        raise PreparationError('chrome_extension_unrelated_inventory_changed')
    mobile=next(r for r in rows if r['root']=='synced' and r['parent'] is None)
    folder=extension_folder(rows,spec) if spec['operation']=='move' else None
    if spec['operation']=='move':
        named=[r for r in rows if r['name']==spec['folder_name']]
        if named and folder is None:
            raise PreparationError('chrome_owned_folder_ambiguous_or_moved')
        if folder and any(r['parent']==folder['id'] and r.get('url')!=spec['target']['url'] for r in rows):
            raise PreparationError('chrome_owned_folder_contains_foreign_data')
    for key in ('target','protected'):
        obj=spec[key];entries=matching(rows,obj)
        allowed_names={obj['name']} | ({spec['new_name']} if key=='target' and spec['operation']=='rename' else set())
        allowed_parents={mobile['id']}|({folder['id']} if key=='target' and folder else set())
        if len(entries)>1 or any(r['name'] not in allowed_names or r['parent'] not in allowed_parents for r in entries):
            raise PreparationError('chrome_extension_owned_object_ambiguous')
        if any(r['name'] in allowed_names and r.get('url')!=obj['url'] for r in rows):
            raise PreparationError('chrome_extension_owned_title_collision')
    identities=manifest.get('identities')
    if identities is not None:
        expected_keys={'target','protected'}|({'folder'} if spec['operation']=='move' else set())
        if not isinstance(identities,dict) or set(identities)!=expected_keys:
            raise PreparationError('chrome_extension_identity_inventory_invalid')
        for key,identity in identities.items():
            found=([folder] if folder else []) if key=='folder' else matching(rows,spec[key])
            if len(found)!=1 or {k:found[0][k] for k in ('id','guid')}!=identity:
                raise PreparationError('chrome_extension_owned_identity_changed')
    return rows


def run(p,state,*,manifest_path,seed_owned_bookmarks=False):
    from scripts.chrome.prepare import PreparationError,validate_content_assets,PREFIX
    from scripts.controlled_content import ensure_content_service
    if state not in ('baseline','entry'):raise PreparationError('invalid_chrome_prepare_state')
    validate_content_assets(p.spec)
    p.report['content_service']=ensure_content_service(p.device.adb_path,p.device.serial)
    path=Path(manifest_path)
    if path.is_symlink():raise PreparationError('chrome_manifest_symlink_not_allowed')
    before=p.snapshot()
    if path.exists():
        manifest=json.loads(path.read_text());validate(manifest,before,p.device.serial)
    elif seed_owned_bookmarks:
        manifest=seed(before,p.device.serial);path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('x') as f:f.write(json.dumps(manifest,indent=2)+'\n')
    else:raise PreparationError('first_preparation_requires_seed_owned_bookmarks')
    p.report['fixture_manifest']=str(path)
    p.act({'op':'activate_app','package':PACKAGE})
    for _ in range(8):
        visible=p.capture('find_browser')
        if p.nodes(visible,**{'resource-id':PREFIX+'url_bar'}) or p.nodes(visible,**{'resource-id':PREFIX+'search_box_text'}):break
        p.act({'op':'back'})
    else:raise PreparationError('chrome_browser_not_initialized')
    urls=p.nodes(visible,**{'resource-id':PREFIX+'url_bar'})
    current=urls[0].get('text') if urls else None
    if current not in {o['url'].removeprefix('http://') for o in (p.target,p.protected)}:
        p.open_url(p.protected,new_tab=True)
    p.bookmark(p.protected,True)
    targets=matching(p.snapshot()['rows'],p.target)
    if not targets:p.bookmark(p.target,True)
    p.open_url(p.target)
    p.open_bookmarks()
    if p.spec['operation']=='move':
        rows=p.snapshot()['rows'];folder=extension_folder(rows,p.spec)
        if folder is None:
            create_folder(p)
        rows=p.snapshot()['rows'];target=matching(rows,p.target)[0]
        if target['parent']==extension_folder(rows,p.spec)['id']:
            p.click(text=p.spec['folder_name']);move_target(p,'Mobile bookmarks')
            # Return to source list after the editor commits.
            p.click(description='Go back')
    elif matching(p.snapshot()['rows'],p.target)[0]['name']!=p.target['name']:
        edit_name(p,p.spec['new_name'],p.target['name'])
    prepared=p.wait_inventory(lambda rows:extension_fixture_valid(rows,p.spec),'extension_baseline')
    validate(manifest,prepared,p.device.serial)
    identities={key:{k:matching(prepared['rows'],p.spec[key])[0][k] for k in ('id','guid')} for key in ('target','protected')}
    if p.spec['operation']=='move':identities['folder']={k:extension_folder(prepared['rows'],p.spec)[k] for k in ('id','guid')}
    manifest['identities']=identities;path.write_text(json.dumps(manifest,indent=2)+'\n')
    # Actual calibrated navigation is shared by preparation and never by Agent.
    if p.spec['operation']=='move' and state=='entry':
        move_target(p,p.spec['folder_name']);p.click(text=p.spec['folder_name'])
    elif p.spec['operation']=='rename' and state=='baseline':
        p.click('close_menu_id')
    final_ui=p.capture('extension_'+state)
    final=p.snapshot()
    kind='archived_checkpoint' if p.spec['operation']=='move' and state=='entry' else 'initial'
    check=evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':p.task_id,'kind':kind},{'chrome_snapshot':final})
    if check['status']!='true':raise PreparationError('chrome_extension_prepared_state_incorrect')
    validate(manifest,final,p.device.serial)
    (p.output/'final-snapshot.json').write_text(json.dumps(final,indent=2)+'\n')
    p.report.update(persisted_check=check,final_state=state,final_ui=final_ui.get('directory'))
    return final_ui


def edit_name(p,old,new):
    p.click(description=old+' Options');p.click(text='Edit')
    p.act({'op':'replace_text','target':{'by':'xpath','value':f"//*[@package='{PACKAGE}' and @class='android.widget.EditText' and @text='{old}']"},'text':new})
    p.click(description='Navigate up')
    p.wait_inventory(lambda rows: len([r for r in matching(rows,p.target) if r['name']==new])==1,'name_commit')


def wait_editor(p, folder=None):
    """Wait for the destination Activity before resolving its shared Up control.

    Chrome's chooser and editor both expose Navigate up. Resolving Up while
    the chooser is being dismissed can target a stale control from that page.
    This is an observation wait, never a repeated mutating click.
    """
    def ready(state):
        return (PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkEditActivity' in state.get('activity',[])
            and bool(p.nodes(state,**{'class':'android.widget.EditText','text':p.target['url']}))
            and bool(p.nodes(state,**{'resource-id':PACKAGE+':id/folder_text',**({'text':folder} if folder else {})})))
    return p.wait(ready,'editor_'+(folder or 'current'))


def wait_list(p, folder):
    return p.wait(lambda state: PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkActivity' in state.get('activity',[])
        and bool(p.nodes(state,text=folder)) and bool(p.nodes(state,**{'resource-id':PACKAGE+':id/close_menu_id'})),
        'list_'+folder)


def choose_folder(p):
    p.click('folder_text')
    return p.wait(lambda state: PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkFolderSelectActivity' in state.get('activity',[])
        and bool(p.nodes(state,text='Choose folder')),'choose_folder')


def create_folder(p):
    p.click(description=p.target['name']+' Options');p.click(text='Edit');wait_editor(p,'Mobile bookmarks');choose_folder(p)
    p.click(text='New folder…')
    p.wait(lambda state: PACKAGE+'/org.chromium.chrome.browser.bookmarks.BookmarkAddEditFolderActivity' in state.get('activity',[])
        and bool(p.nodes(state,text='Add folder')),'add_folder')
    p.act({'op':'replace_text','target':{'by':'xpath','value':f"//*[@package='{PACKAGE}' and @class='android.widget.EditText']"},'text':p.spec['folder_name']})
    p.click(description='Save');wait_editor(p,p.spec['folder_name']);p.click(description='Navigate up')
    wait_list(p,'Mobile bookmarks')
    p.wait_inventory(lambda rows:extension_fixture_valid(rows,p.spec,archived=True),'created_folder_committed')


def move_target(p,folder):
    archived=folder==p.spec['folder_name']
    source_folder='Mobile bookmarks' if archived else p.spec['folder_name']
    wait_list(p,source_folder)
    p.click(description=p.target['name']+' Options');p.click(text='Edit');wait_editor(p,source_folder);choose_folder(p)
    p.click(text=folder);wait_editor(p,folder);p.click(description='Navigate up')
    wait_list(p,source_folder)
    p.wait_inventory(lambda rows:extension_fixture_valid(rows,p.spec,archived=archived),'move_commit')
