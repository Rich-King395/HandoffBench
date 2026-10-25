"""Prepare manifest-owned Chrome bookmark fixtures through public GUI.

Shared task URLs are reserved only after an explicit first seed verifies their
absence. Existing unrelated bookmarks are never adopted, deleted or rewritten.
No Chrome database writes, app reset, sync/login, proxy changes or model calls.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from html.parser import HTMLParser
from pathlib import Path
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))

from resumebench.devices.appium import AppiumDevice
from resumebench.evaluation.apps.chrome import (
    business_inventory, evaluate_chrome, fixture_valid, matching, exact_mobile,
    read_chrome_snapshot, validate_chrome_snapshot,
)
from resumebench.schemas.chrome import PACKAGE, SOURCE, task_spec, chrome_task_ids

PREFIX = PACKAGE + ':id/'


class PreparationError(RuntimeError):
    pass


def fixture_task(task_id):
    spec = preparation_spec(task_id)
    return {'id': task_id, 'app': PACKAGE, 'environment': deepcopy(spec['environment'])}


def preparation_spec(task_id):
    try:
        return task_spec(task_id)
    except ValueError as exc:
        raise PreparationError('unsupported_chrome_task_contract') from exc


def unrelated(rows, task_id=2082):
    spec = preparation_spec(task_id)
    return business_inventory(rows, exclude_urls=(spec['target']['url'], spec['protected']['url']))


def seed_manifest(snapshot, serial):
    rows = validate_chrome_snapshot(snapshot)
    spec = preparation_spec(snapshot['task_id'])
    if spec.get('extension'):
        from scripts.chrome.extension_prepare import seed
        return seed(snapshot, serial)
    target, protected = spec['target'], spec['protected']
    # Title collisions would make public row controls ambiguous even if URLs differ.
    if any(r.get('url') in (target['url'], protected['url']) or r['name'] in (target['name'], protected['name']) for r in rows):
        raise PreparationError('chrome_fixture_collision_without_ownership')
    binding = ({key: spec[key] for key in ('task_id', 'source_task_id', 'template_id', 'parameters_sha256')}
               if spec['instance'] else {})
    return {'version': 2 if spec['instance'] else 1, 'package': PACKAGE, 'device': serial,
            'ownership': 'reserved_previously_absent_exact_urls',
            'owned': [deepcopy(target), deepcopy(protected)],
            'original_snapshot': deepcopy(snapshot), 'unrelated': unrelated(rows, snapshot['task_id']),
            'created_at': datetime.now(timezone.utc).isoformat(), **binding}


def validate_manifest(manifest, snapshot, serial):
    rows = validate_chrome_snapshot(snapshot)
    spec = preparation_spec(snapshot['task_id'])
    if spec.get('extension'):
        from scripts.chrome.extension_prepare import validate
        return validate(manifest, snapshot, serial)
    target, protected = spec['target'], spec['protected']
    expected_version = 2 if spec['instance'] else 1
    if (not isinstance(manifest, dict) or type(manifest.get('version')) is not int or manifest['version'] != expected_version
            or manifest.get('package') != PACKAGE or manifest.get('device') != serial
            or manifest.get('ownership') != 'reserved_previously_absent_exact_urls'
            or manifest.get('owned') != [target, protected]
            or (spec['instance'] and any(manifest.get(key) != spec[key]
                for key in ('task_id', 'source_task_id', 'template_id', 'parameters_sha256')))):
        raise PreparationError('invalid_chrome_ownership_manifest')
    if spec['instance']:
        required = {'version', 'package', 'device', 'ownership', 'owned', 'original_snapshot',
                    'unrelated', 'created_at', 'task_id', 'source_task_id', 'template_id', 'parameters_sha256'}
        if not required <= set(manifest) or set(manifest) - (required | {'protected_identity'}):
            raise PreparationError('invalid_chrome_instance_manifest_fields')
    original = validate_chrome_snapshot(manifest.get('original_snapshot'))
    original_tid = manifest['original_snapshot']['task_id']
    if ((spec['instance'] and original_tid != spec['task_id'])
            or (not spec['instance'] and original_tid not in (2082, 2083))):
        raise PreparationError('chrome_original_manifest_task_mismatch')
    if any(matching(original, obj) for obj in (target, protected)):
        raise PreparationError('chrome_owned_urls_were_not_absent_at_seed')
    if (manifest.get('unrelated') != unrelated(original, spec['task_id'])
            or unrelated(rows, spec['task_id']) != unrelated(original, spec['task_id'])):
        raise PreparationError('chrome_unrelated_bookmarks_changed')
    for obj in (target, protected):
        entries = matching(rows, obj)
        if len(entries) > 1 or any(not exact_mobile(row, obj, rows) for row in entries):
            raise PreparationError('chrome_owned_bookmark_is_ambiguous_or_moved')
        if any(r['name'] == obj['name'] and r.get('url') != obj['url'] for r in rows):
            raise PreparationError('chrome_owned_title_collision')
    if manifest.get('protected_identity') is not None:
        entries = matching(rows, protected)
        if len(entries) != 1 or {k: entries[0][k] for k in ('id', 'guid', 'parent', 'name', 'url')} != manifest['protected_identity']:
            raise PreparationError('chrome_protected_bookmark_identity_changed')
    return rows


def validate_content_assets(spec):
    """Reject a stale parameter/file pairing before service or device mutation."""
    from scripts.controlled_content import ASSETS, FILES

    class TitleReader(HTMLParser):
        def __init__(self):
            super().__init__()
            self.in_title, self.titles, self.value = False, [], ''

        def handle_starttag(self, tag, attrs):
            if tag == 'title':
                self.in_title, self.value = True, ''

        def handle_data(self, data):
            if self.in_title:
                self.value += data

        def handle_endtag(self, tag):
            if tag == 'title' and self.in_title:
                self.titles.append(self.value)
                self.in_title = False

    for obj in (spec['target'], spec['protected']):
        filename = obj['url'].rsplit('/', 1)[-1]
        if FILES.get(filename) != 'text/html; charset=utf-8':
            raise PreparationError('chrome_fixture_asset_not_declared')
        parser = TitleReader()
        parser.feed((ASSETS / filename).read_text())
        if parser.titles != [obj['name']]:
            raise PreparationError('chrome_fixture_asset_title_mismatch')


class ChromePreparer:
    def __init__(self, device, task_id, output, report, *, timeout=240):
        fixture_task(task_id)
        self.device, self.task_id, self.output, self.report = device, task_id, Path(output), report
        self.spec = preparation_spec(task_id)
        self.target, self.protected = self.spec['target'], self.spec['protected']
        if self.spec['instance']:
            report.update({key: self.spec[key] for key in ('source_task_id', 'template_id', 'parameters_sha256')})
        self.deadline = time.monotonic() + timeout
        report.update(operations=[], captures=[], checks=[])

    def capture(self, label):
        folder = self.output / 'ui' / f'{len(self.report["captures"]):03d}_{label}'
        state = self.device.capture(folder, deadline=self.deadline)
        self.report['captures'].append(str(folder))
        return state

    @staticmethod
    def nodes(state, **attrs):
        return [n for n in ET.fromstring(state['xml']).iter() if all(n.get(k) == v for k, v in attrs.items())]

    def wait(self, predicate, label):
        deadline = min(self.deadline, time.monotonic() + 25)
        while time.monotonic() < deadline:
            state = self.capture(label)
            if predicate(state): return state
            time.sleep(.2)
        raise PreparationError('chrome_ui_not_ready:' + label)

    def act(self, action):
        self.report['operations'].append(deepcopy(action))
        self.device.execute_control(action, deadline=self.deadline)

    def click(self, resource=None, *, text=None, description=None, xpath=None):
        if xpath is not None: target = {'by': 'xpath', 'value': xpath}
        elif description is not None: target = {'by': 'accessibility_id', 'value': description}
        elif text is not None:
            target = {'by': 'xpath', 'value': f"//*[@package='{PACKAGE}' and @text='{text}']"}
        else: target = {'by': 'id', 'value': PREFIX + resource}
        self.act({'op': 'click', 'target': target})

    def snapshot(self):
        return read_chrome_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)

    def wait_inventory(self, predicate, label):
        deadline = min(self.deadline, time.monotonic() + 20)
        while time.monotonic() < deadline:
            snapshot = self.snapshot()
            if predicate(snapshot['rows']): return snapshot
            time.sleep(.25)
        raise PreparationError('chrome_bookmarks_did_not_commit:' + label)

    def page(self, state, obj):
        return (len(self.nodes(state, **{'resource-id': PREFIX+'url_bar', 'text': obj['url'].removeprefix('http://')})) == 1
                and len(self.nodes(state, **{'class': 'android.webkit.WebView', 'text': obj['name']})) == 1)

    @staticmethod
    def new_tab_menu_view(state):
        """Recognize only the ordinary browser or its exact New tab menu."""
        root = ET.fromstring(state['xml'])
        nodes = list(root.iter('node'))
        if (state.get('activity') != [PACKAGE+'/com.google.android.apps.chrome.Main']
                or root.tag != 'hierarchy' or len(root) != 1 or not nodes
                or any(n.get('package') != PACKAGE for n in nodes)):
            raise PreparationError('chrome_new_tab_unexpected_window')
        parents = {child: parent for parent in root.iter() for child in parent}

        def only_window_branch(node):
            # Refuse dialogs/windows beside the browser or its menu.
            while node is not root:
                parent = parents[node]
                if len(parent) != 1:
                    return False
                node = parent
            return True

        menus = [n for n in nodes if n.get('resource-id') == PREFIX+'app_menu_list']
        if menus:
            items = [n for n in menus[0].iter('node')
                     if n.get('resource-id') == PREFIX+'menu_item_text'
                     and n.get('text') == 'New tab'
                     and n.get('enabled') == n.get('displayed') == 'true']
            if len(menus) == len(items) == 1 and only_window_branch(menus[0]):
                return 'menu', None
            raise PreparationError('chrome_new_tab_unexpected_menu')
        browsers = [n for n in nodes if n.get('resource-id') == PREFIX+'coordinator']
        buttons = [n for n in nodes if n.get('resource-id') == PREFIX+'menu_button'
                   and n.get('enabled') == n.get('displayed') == 'true']
        addresses = [n for n in nodes if n.get('resource-id') in
                     (PREFIX+'url_bar', PREFIX+'search_box_text')]
        if (len(browsers) != 1 or len(buttons) != 1 or not addresses
                or not only_window_branch(browsers[0])
                or [n.get('resource-id') for n in browsers[0]] !=
                    [PREFIX+'compositor_view_holder', PREFIX+'control_container']):
            raise PreparationError('chrome_new_tab_not_ordinary_browser')
        # Compare all content, bounds and structure before a second click.
        # Focus and window IDs may change after a harmless toolbar click.
        for node in root.iter():
            for key in ('focused', 'a11y-focused', 'window-id'):
                node.attrib.pop(key, None)
        return 'browser', ET.tostring(root, encoding='unicode')

    def open_new_tab(self):
        kind, original = self.new_tab_menu_view(self.capture('before_new_tab_menu'))
        if kind != 'browser':
            raise PreparationError('chrome_new_tab_requires_ordinary_browser')
        for _ in range(2):
            if time.monotonic() >= self.deadline:
                break
            self.click('menu_button')
            ready_deadline = min(self.deadline, time.monotonic() + 2)
            while time.monotonic() < ready_deadline:
                kind, signature = self.new_tab_menu_view(self.capture('new_tab_menu_ready'))
                if time.monotonic() >= self.deadline:
                    break
                if kind == 'menu':
                    self.click(xpath=f"//*[@resource-id='{PREFIX}app_menu_list']"
                                     f"//*[@resource-id='{PREFIX}menu_item_text' and @text='New tab']")
                    return
                if signature != original:
                    raise PreparationError('chrome_new_tab_browser_changed')
                remaining = ready_deadline - time.monotonic()
                if remaining > 0:
                    time.sleep(min(.2, remaining))
        raise PreparationError('chrome_new_tab_menu_not_ready')

    def open_url(self, obj, *, new_tab=False):
        # Preparation may navigate by intent; evaluated Agent and takeover never do.
        if new_tab:
            self.open_new_tab()
        state=self.capture('address_entry')
        if self.nodes(state, **{'resource-id':PREFIX+'search_box_text'}):
            self.click('search_box_text')
        else:
            self.click('url_bar')
        self.act({'op': 'input', 'target': {'by': 'id', 'value': PREFIX+'url_bar'}, 'text': obj['url'], 'clear': True})
        self.device.execute({'action': 'keyevent', 'key': 'ENTER'}, deadline=self.deadline)
        return self.wait(lambda state: self.page(state, obj), 'loaded_' + obj['url'].rsplit('/', 1)[-1])

    def wait_tab_grid(self, label):
        """Do not infer absent tabs from an empty or changing RecyclerView."""
        previous = None

        def ready(state):
            nonlocal previous
            root = ET.fromstring(state['xml'])
            nodes = list(root.iter('node'))
            if (state.get('activity') != [PACKAGE+'/com.google.android.apps.chrome.Main']
                    or root.tag != 'hierarchy' or len(root) != 1 or not nodes
                    or any(n.get('package') != PACKAGE for n in nodes)):
                raise PreparationError('chrome_tab_grid_unexpected_window')
            grids = [n for n in nodes if n.get('resource-id') == PREFIX+'tab_list_view']
            toolbars = [n for n in nodes if n.get('resource-id') == PREFIX+'tab_switcher_toolbar']
            if len(grids) != 1 or len(toolbars) != 1:
                previous = None
                return False
            cards = [n for n in grids[0].iter('node') if n.get('resource-id') == PREFIX+'card_view']
            titles = [n for n in grids[0].iter('node') if n.get('resource-id') == PREFIX+'tab_title']
            if (not cards or len(cards) != len(titles)
                    or any(len([n for n in card.iter('node')
                                if n.get('resource-id') == PREFIX+'tab_title']) != 1 for card in cards)
                    or any(not n.get('text')
                           or n.get('content-desc') != n.get('text')+', tab'
                           or n.get('enabled') != 'true' or n.get('displayed') != 'true'
                           for n in titles)):
                previous = None
                return False
            signature = tuple(tuple(n.get(key) for key in
                              ('text', 'content-desc', 'bounds', 'selected')) for n in titles)
            stable = signature == previous
            previous = signature
            return stable

        return self.wait(ready, label)

    def ensure_owned_tabs(self):
        """Keep one reserved fixture tab per URL; preserve every other tab.

        Only the two fixture-specific titles are eligible for deduplication.
        UI-only tab navigation never mutates persisted bookmark identities.
        """
        self.click('tab_switcher_button')
        state = self.wait_tab_grid('inspect_owned_tabs')
        for obj in (self.target, self.protected):
            description = obj['name'] + ', tab'
            cards = self.nodes(state, **{'resource-id': PREFIX+'tab_title', 'content-desc': description})
            for _ in range(max(0, len(cards)-1)):
                self.click(xpath=f"(//*[@resource-id='{PREFIX}action_button' and @content-desc='Close {obj['name']} tab'])[1]")
                state = self.wait_tab_grid('remove_duplicate_owned_tab')
            cards = self.nodes(state, **{'resource-id': PREFIX+'tab_title', 'content-desc': description})
            if not cards:
                self.click(description='New tab')
                self.open_url(obj)
                self.click('tab_switcher_button')
                state = self.wait_tab_grid('owned_tab_created')
        self.click(xpath=f"//*[@package='{PACKAGE}' and @resource-id='{PREFIX}tab_title'"
                         f" and @content-desc='{self.target['name']}, tab']")
        return self.wait(lambda s:self.page(s,self.target),'target_owned_tab')

    def open_bookmarks(self):
        self.click('menu_button'); self.click(text='Bookmarks')
        def list_ready(state):
            return (len(self.nodes(state, text='Mobile bookmarks')) == 1 and
                    bool(self.nodes(state, **{'resource-id': PREFIX+'close_menu_id'})))
        state = self.wait(list_ready, 'mobile_bookmarks')
        if self.nodes(state, **{'resource-id': PREFIX+'signin_promo_close_button'}):
            self.click('signin_promo_close_button')
            state = self.wait(list_ready, 'mobile_bookmarks_without_promo')
        return state

    def bookmark(self, obj, present):
        rows = self.snapshot()['rows']
        matches = matching(rows, obj)
        if len(matches) > 1 or any(not exact_mobile(r, obj, rows) for r in matches):
            raise PreparationError('ambiguous_owned_bookmark')
        if bool(matches) == present: return
        if present:
            self.open_url(obj)
            self.click('menu_button'); self.click(description='Bookmark')
        else:
            self.open_bookmarks()
            self.click(description=obj['name'] + ' Options'); self.click(text='Delete')
        self.wait_inventory(lambda rs: len(matching(rs, obj)) == int(present), 'bookmark_membership')
        if not present:
            self.click('close_menu_id')

    def run(self, state, *, manifest_path, seed_owned_bookmarks=False):
        if self.spec.get('takeover_variant'):
            from scripts.chrome.takeover_prepare import run
            return run(self, state, manifest_path=manifest_path, seed_owned_bookmarks=seed_owned_bookmarks)
        return self._run_original(state, manifest_path=manifest_path, seed_owned_bookmarks=seed_owned_bookmarks)

    def _run_original(self, state, *, manifest_path, seed_owned_bookmarks=False):
        if self.spec.get('extension'):
            from scripts.chrome.extension_prepare import run
            return run(self, state, manifest_path=manifest_path, seed_owned_bookmarks=seed_owned_bookmarks)
        if state not in ('baseline', 'entry'):
            raise PreparationError('invalid_chrome_prepare_state')
        validate_content_assets(self.spec)
        from scripts.controlled_content import ensure_content_service
        self.report['content_service'] = ensure_content_service(self.device.adb_path, self.device.serial)
        path = Path(manifest_path)
        if path.is_symlink(): raise PreparationError('chrome_manifest_symlink_not_allowed')
        before = self.snapshot()
        if path.exists():
            manifest = json.loads(path.read_text()); validate_manifest(manifest, before, self.device.serial)
        elif seed_owned_bookmarks:
            manifest = seed_manifest(before, self.device.serial)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('x') as stream: stream.write(json.dumps(manifest, indent=2) + '\n')
        else:
            raise PreparationError('first_preparation_requires_seed_owned_bookmarks')
        self.report['fixture_manifest'] = str(path)
        self.act({'op': 'activate_app', 'package': PACKAGE})
        # Return from any owned bookmark editor/list to ordinary browsing without
        # deleting tabs or accepting any first-run/account prompt.
        for _ in range(5):
            visible = self.capture('find_browser')
            if (self.nodes(visible, **{'resource-id': PREFIX+'url_bar'})
                    or self.nodes(visible, **{'resource-id':PREFIX+'search_box_text'})): break
            self.act({'op': 'back'})
        else: raise PreparationError('chrome_browser_not_initialized')
        # Do not navigate an unrelated current tab away from its page.
        url_nodes=self.nodes(visible, **{'resource-id': PREFIX+'url_bar'})
        current_url=url_nodes[0].get('text') if url_nodes else None
        if current_url not in {obj['url'].removeprefix('http://') for obj in (self.target,self.protected)}:
            self.open_url(self.protected,new_tab=True)
        self.bookmark(self.protected, True)
        self.bookmark(self.target, self.spec['source_task_id'] == 2083)
        prepared = self.snapshot()
        if not fixture_valid(prepared['rows'], self.task_id) or unrelated(prepared['rows'], self.task_id) != manifest['unrelated']:
            raise PreparationError('chrome_prepared_inventory_not_exact')
        protected = matching(prepared['rows'], self.protected)[0]
        manifest['protected_identity'] = {k: protected[k] for k in ('id','guid','parent','name','url')}
        path.write_text(json.dumps(manifest, indent=2) + '\n')
        # Maintain a controlled target and alternate tab. Root device calibration
        # supplies the precise tab-card locator; no fixed coordinates are used.
        self.ensure_owned_tabs()
        if self.spec['source_task_id'] == 2082 and state == 'baseline':
            self.click('tab_switcher_button')
            final_ui = self.wait(lambda s: bool(self.nodes(s, text=self.target['name'])) and bool(self.nodes(s, text=self.protected['name'])), 'two_owned_tab_cards')
        elif self.spec['source_task_id'] == 2083 and state == 'entry':
            final_ui = self.open_bookmarks()
        else:
            final_ui = self.wait(lambda s:self.page(s,self.target), 'target_page')
        final = self.snapshot()
        check = evaluate_chrome({'source':SOURCE,'package':PACKAGE,'task_id':self.task_id,'kind':'initial'}, {'chrome_snapshot':final})
        if check['status'] != 'true' or business_inventory(final['rows']) != business_inventory(prepared['rows']):
            raise PreparationError('chrome_navigation_changed_prepared_bookmarks')
        (self.output/'final-snapshot.json').write_text(json.dumps(final,indent=2)+'\n')
        self.report.update(persisted_check=check, final_state=state, final_ui=final_ui.get('directory'))
        return final_ui


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id', type=int, choices=chrome_task_ids(), required=True)
    parser.add_argument('--state', choices=('baseline','entry'), default='baseline')
    parser.add_argument('--device', required=True)
    parser.add_argument('--adb', default=str(ROOT/'.runtime/android-sdk/platform-tools/adb'))
    parser.add_argument('--appium-url', default='http://127.0.0.1:4727')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--tasks-config', type=Path)
    parser.add_argument('--seed-owned-bookmarks', action='store_true')
    parser.add_argument('--output-dir', type=Path, required=True)
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True,exist_ok=False)
    report = {'scope':'fixture_preparation_not_agent_evaluation','task_id':args.task_id,'requested_state':args.state,
              'model_calls':0,'passed':False,'started_at':datetime.now(timezone.utc).isoformat()}
    device = None
    try:
        validate_content_assets(preparation_spec(args.task_id))
        if args.tasks_config is not None:
            catalog=json.loads(args.tasks_config.read_text())
            task=next(row for row in catalog['tasks'] if row['id']==args.task_id)
            if task.get('app')!=PACKAGE or task.get('environment')!=preparation_spec(args.task_id)['environment']:
                raise PreparationError('chrome_task_configuration_mismatch')
            if preparation_spec(args.task_id)['instance']:
                from resumebench.core.config import load_suite
                load_suite(args.tasks_config, mode='no_takeover')
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url)
        preparer = ChromePreparer(device,args.task_id,args.output_dir,report)
        report['environment'] = device.preflight(fixture_task(args.task_id),deadline=preparer.deadline)
        preparer.run(args.state,manifest_path=args.manifest,seed_owned_bookmarks=args.seed_owned_bookmarks)
        report['passed'] = True
    except Exception as exc:
        report['error'] = {'type':type(exc).__name__,'message':str(exc)}
    finally:
        if device:
            try:
                device.close(); report['session_cleanup']={'status':'ok'}
            except Exception as exc:
                report['passed']=False; report['session_cleanup']={'status':'error','type':type(exc).__name__}
        else: report['session_cleanup']={'status':'not_created'}
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        (args.output_dir/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'passed':report['passed'],'directory':str(args.output_dir),'error':report.get('error'),'fixture_manifest':report.get('fixture_manifest')}))
    return 0 if report['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
