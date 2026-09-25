"""Prepare owned Wikipedia lists and visible pages outside Agent evaluation.

baseline is the normal trial start; entry is an engineering replay state.
Articles are opened through Wikipedia's visible search/list UI, never through
ADB deep links. This helper neither clears app data nor calls a model.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.devices.appium import AppiumDevice
from resumebench.evaluation.apps.wikipedia_evidence import (
    PACKAGE, TASKS, SAVE_TASKS, task_article_title, operation_source, metadata_parameters,
    business_inventory, evaluate_wikipedia, read_wikipedia_snapshot,
)
from scripts.wikipedia.fixture import prepare_wikipedia_fixture

VERSION = '50608-r-2026-09-15'
ENVIRONMENT = {'android_api': 31, 'app_version': VERSION, 'width': 1080, 'height': 2400,
               'density': 420, 'locale': 'en-US', 'orientation': 'portrait'}
# Original calibration 052–081 plus round-2 calibration-02 captures 004–028.
# Synthetic profiles may be injected into tests; the CLI uses observed controls.
PREFIX = 'org.wikipedia:id/'
HOME_ACTIVITY = 'org.wikipedia/org.wikipedia.DefaultIcon'
SEARCH_ACTIVITY = 'org.wikipedia/org.wikipedia.search.SearchActivity'
PAGE_ACTIVITY = 'org.wikipedia/org.wikipedia.page.PageActivity'
LIST_ACTIVITY = 'org.wikipedia/org.wikipedia.readinglist.ReadingListActivity'
SELECTORS = {
    'explore_tab': {'resource-id': PREFIX + 'nav_tab_home'},
    'explore_selected': {'resource-id': PREFIX + 'nav_tab_home', 'selected': 'true'},
    'saved_tab': {'resource-id': PREFIX + 'nav_tab_reading_lists'},
    'saved_selected': {'resource-id': PREFIX + 'nav_tab_reading_lists', 'selected': 'true'},
    'search_tab': {'resource-id': PREFIX + 'nav_tab_search'},
    'search_open': {'resource-id': PREFIX + 'search_text_view'},
    'search_input': {'resource-id': PREFIX + 'search_src_text', 'class': 'android.widget.AutoCompleteTextView'},
    'search_result_title': {'class': 'android.widget.TextView'},
    'collections_tab': {'class': 'android.widget.TextView', 'text': 'Collections'},
    'reading_list_title': {'class': 'android.widget.TextView'},
    'reading_list_header': {'resource-id': PREFIX + 'item_title'},
    'article_row_title': {'resource-id': PREFIX + 'page_list_item_title'},
    'article_search': {'resource-id': PREFIX + 'page_toolbar_button_search'},
    'article_body': {'class': 'android.webkit.WebView'},
    'article_save': {'resource-id': PREFIX + 'page_save', 'text': 'Save'},
    'article_preview': {'resource-id': PREFIX + 'link_preview_title'},
    'share_coachmark': {'resource-id': PREFIX + 'textView', 'text': 'Share this collection with others'},
    'share_got_it': {'resource-id': PREFIX + 'buttonView', 'text': 'Got it'},
    'list_overflow': {'resource-id': PREFIX + 'item_overflow_menu'},
    'edit_menu': {'resource-id': PREFIX + 'title', 'text': 'Edit name/description'},
    'delete_menu': {'resource-id': PREFIX + 'title', 'text': 'Delete collection'},
    'edit_title': {'resource-id': PREFIX + 'text_input', 'class': 'android.widget.EditText'},
    'edit_description': {'resource-id': PREFIX + 'secondary_text_input', 'class': 'android.widget.EditText'},
    'confirm_message': {'resource-id': 'android:id/message'},
    'confirm_ok': {'resource-id': 'android:id/button1', 'text': 'OK'},
    'appearance_open': {'resource-id': PREFIX + 'page_theme', 'text': 'Theme'},
    'appearance_size': {'resource-id': PREFIX + 'text_size_percent'},
    'appearance_increase': {'resource-id': PREFIX + 'buttonIncreaseTextSize'},
    'appearance_decrease': {'resource-id': PREFIX + 'buttonDecreaseTextSize'},
    'appearance_light': {'resource-id': PREFIX + 'button_theme_light'},
    'appearance_dark': {'resource-id': PREFIX + 'button_theme_dark'},
    'appearance_system': {'resource-id': PREFIX + 'theme_chooser_match_system_theme_switch'},
}
REQUIRED_SELECTORS = set(SELECTORS)
WIDGET_TITLE = 'A Faster way to Search'
WIDGET_BODY = 'Install the Wikipedia Search widget for instant access to knowledge from your home screen.'
WIDGET_CLOSE_XPATH = (
    "//*[@resource-id='org.wikipedia:id/design_bottom_sheet']"
    "[.//*[@text='" + WIDGET_TITLE + "'] and .//*[@text='" + WIDGET_BODY + "']]"
    "//android.view.View[@package='org.wikipedia' and @clickable='true' and @enabled='true'"
    " and ./android.view.View[@content-desc='Close' and @enabled='true']]")


class PreparationError(RuntimeError):
    pass


def fixture_task(task_id):
    if type(task_id) is not int or task_id not in TASKS:
        raise PreparationError('unsupported_wikipedia_task')
    return {'id': task_id, 'app': PACKAGE, 'environment': deepcopy(ENVIRONMENT)}


def _xpath_literal(value):
    if "'" not in value:
        return "'" + value + "'"
    if '"' not in value:
        return '"' + value + '"'
    return 'concat(' + ',"\'",'.join("'" + part + "'" for part in value.split("'")) + ')'


class WikipediaPreparer:
    def __init__(self, device, task_id, output, report, *, selectors=None, timeout=240):
        fixture_task(task_id)
        selected = SELECTORS if selectors is None else selectors
        if (not isinstance(selected, dict) or set(selected) != REQUIRED_SELECTORS
                or any(not isinstance(attrs, dict) or not attrs or any(
                    not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]*', key) or not isinstance(value, str)
                    for key, value in attrs.items()) for attrs in selected.values())):
            raise PreparationError('wikipedia_ui_selectors_not_calibrated')
        self.device, self.task_id, self.output, self.report = device, task_id, Path(output), report
        self.selectors, self.deadline = deepcopy(selected), time.monotonic() + timeout
        report.update(operations=[], captures=[], checks=[])

    def attrs(self, name, **extra):
        return {**self.selectors[name], **extra}

    @staticmethod
    def count(tree, attrs):
        return sum(all(node.get(key) == value for key, value in attrs.items()) for node in tree.iter())

    def unique(self, tree, name, **extra):
        return self.count(tree, self.attrs(name, **extra)) == 1

    def capture(self, label):
        directory = self.output / 'ui' / f'{len(self.report["captures"]):03d}_{label}'
        state = self.device.capture(directory, deadline=self.deadline)
        self.report['captures'].append(str(directory))
        if not isinstance(state, dict) or not isinstance(state.get('xml'), str):
            raise PreparationError('wikipedia_capture_missing_xml')
        return state

    def wait(self, predicate, label, *, activity=None):
        deadline = min(self.deadline, time.monotonic() + 30)
        while time.monotonic() < deadline:
            state = self.capture(label)
            try:
                tree = ET.fromstring(state['xml'])
            except ET.ParseError as exc:
                raise PreparationError('wikipedia_capture_invalid_xml') from exc
            activities = state.get('activity', [])
            if isinstance(activities, str):
                activities = [activities]
            passed = predicate(tree) and (activity is None or activities == [activity])
            self.report['checks'].append({'name': label, 'status': 'true' if passed else 'false'})
            if passed:
                return state
            time.sleep(min(.25, max(0, deadline - time.monotonic())))
        raise PreparationError('wikipedia_ui_guard_timed_out:' + label)

    def act(self, action):
        item = {'action': deepcopy(action), 'status': 'attempted'}
        self.report['operations'].append(item)
        self.device.execute_control(action, deadline=self.deadline)
        item['status'] = 'completed'

    def click(self, name, **extra):
        attrs = self.attrs(name, **extra)
        expression = '//*[' + ' and '.join('@'+key+'='+_xpath_literal(value) for key, value in attrs.items()) + ']'
        self.act({'op': 'click', 'target': {'by': 'xpath', 'value': expression}})

    def is_home(self, tree):
        return self.unique(tree, 'explore_tab') and self.unique(tree, 'saved_tab')

    def is_explore(self, tree):
        return (self.is_home(tree) and self.unique(tree, 'explore_selected')
                and self.unique(tree, 'search_tab') and not self.count(tree, self.attrs('search_input')))

    def is_inbox(self, tree):
        return (self.unique(tree, 'reading_list_header', text=TASKS[self.task_id]['source'])
                and self.unique(tree, 'article_row_title', text=task_article_title(self.task_id))
                and self.unique(tree, 'article_row_title', text=task_article_title(self.task_id, 'protected'))
                and not self.count(tree, self.attrs('search_input'))
                and not self.count(tree, self.attrs('share_coachmark')))

    def wait_stable_list(self):
        # The calibrated share coachmark can arrive several seconds after the
        # first correct list frame. Observe a complete four-second interval,
        # dismiss only the exact known prompt, then require a new interval.
        limit, stable_since = min(self.deadline, time.monotonic() + 25), None
        while time.monotonic() < limit:
            state = self.capture('owned_list_settling')
            tree = ET.fromstring(state['xml'])
            if self.unique(tree, 'share_coachmark') and self.unique(tree, 'share_got_it'):
                self.click('share_got_it')
                stable_since = None
            elif self.is_inbox(tree) and state.get('activity') == [LIST_ACTIVITY]:
                stable_since = time.monotonic() if stable_since is None else stable_since
                if time.monotonic() - stable_since >= 4:
                    self.report['checks'].append({'name': 'owned_list_without_delayed_coachmark', 'status': 'true'})
                    return state
            else:
                stable_since = None
            time.sleep(.25)
        raise PreparationError('wikipedia_list_did_not_stabilize')

    def is_article(self, tree):
        # Save is the same label whether the article belongs to another list.
        # Membership is checked by the private snapshot after navigation.
        return (self.unique(tree, 'article_search')
                and self.unique(tree, 'article_body', text=task_article_title(self.task_id))
                and self.unique(tree, 'article_save') and not self.count(tree, self.attrs('article_preview'))
                and not self.count(tree, self.attrs('search_input'))
                and not self.count(tree, self.attrs('appearance_size')))

    def search_warmup_state(self, tree):
        """Recognize one exact public first-use sheet; never dismiss generic modals."""
        sheets = [node for node in tree.iter() if node.get('resource-id') == PREFIX+'design_bottom_sheet']
        titles = [node for node in tree.iter() if node.get('text') == WIDGET_TITLE]
        bodies = [node for node in tree.iter() if node.get('text') == WIDGET_BODY]
        if sheets or titles or bodies:
            if len(sheets) != 1 or len(titles) != 1 or len(bodies) != 1:
                raise PreparationError('unexpected_or_duplicate_wikipedia_search_prompt')
            sheet = sheets[0]
            children = list(sheet.iter())
            if (sheet.get('package') != PACKAGE or titles[0] not in children or bodies[0] not in children
                    or any(node.get('package') != PACKAGE for node in (titles[0], bodies[0]))):
                raise PreparationError('wikipedia_search_prompt_identity_mismatch')
            closes = [node for node in children if node.get('content-desc') == 'Close']
            parents = [node for node in children if node.get('class') == 'android.view.View'
                       and node.get('package') == PACKAGE and node.get('enabled') == 'true'
                       and node.get('clickable') == 'true' and any(child in closes for child in node)]
            if (len(closes) != 1 or len(parents) != 1 or closes[0].get('class') != 'android.view.View'
                    or closes[0].get('enabled') != 'true' or closes[0].get('package') != PACKAGE):
                raise PreparationError('wikipedia_search_prompt_close_not_unique')
            return 'widget_prompt'
        if self.unique(tree, 'search_open') and self.unique(tree, 'search_tab', selected='true'):
            return 'ready'
        return 'loading'

    def prepare_search_widget(self):
        """Normalize save-task search entry, then return to the declared Home.

        Search is observed for four stable seconds because the first-use sheet
        may appear after the first ordinary Search frame. Opening or declining
        the widget does not save an article; run() independently checks storage.
        """
        if self.task_id not in SAVE_TASKS:
            raise PreparationError('search_widget_warmup_is_for_registered_save_tasks_only')
        self.click('search_tab')
        limit, stable_since, dismissed_at = min(self.deadline, time.monotonic()+30), None, None
        ready_after_dismissal = False
        while time.monotonic() < limit:
            state = self.capture('search_widget_warmup')
            if state.get('activity') != [HOME_ACTIVITY]:
                raise PreparationError('unexpected_activity_during_wikipedia_search_warmup')
            kind = self.search_warmup_state(ET.fromstring(state['xml']))
            if kind == 'widget_prompt':
                if dismissed_at is not None:
                    if ready_after_dismissal or time.monotonic()-dismissed_at >= 3:
                        raise PreparationError('wikipedia_search_widget_prompt_reappeared_or_not_closed')
                    # A closing animation may retain the old frame. Observe it
                    # briefly without clicking Close a second time.
                else:
                    self.act({'op': 'click', 'target': {'by': 'xpath', 'value': WIDGET_CLOSE_XPATH}})
                    dismissed_at = time.monotonic()
                stable_since = None
            elif kind == 'ready':
                ready_after_dismissal = dismissed_at is not None
                stable_since = time.monotonic() if stable_since is None else stable_since
                if time.monotonic()-stable_since >= 4:
                    self.report['checks'].append({'name': 'search_ready_without_first_use_widget', 'status': 'true',
                                                  'widget_dismissed': dismissed_at is not None})
                    self.click('explore_tab')
                    return self.wait(self.is_explore, 'home_after_search_warmup', activity=HOME_ACTIVITY)
            else:
                stable_since = None
            time.sleep(min(.25,max(0,limit-time.monotonic())))
        raise PreparationError('wikipedia_search_widget_warmup_did_not_stabilize')

    def open_home(self):
        self.act({'op': 'activate_app', 'package': PACKAGE})
        # Launcher activation may restore a prior article/list. Only ordinary
        # back navigation is used; no article activity or URI is injected.
        for _ in range(5):
            state = self.wait(lambda tree: self.is_home(tree)
                              or self.count(tree, self.attrs('article_body')) >= 1
                              or self.unique(tree, 'article_preview')
                              or self.unique(tree, 'reading_list_header')
                              or self.unique(tree, 'search_input'), 'launch_navigation')
            tree = ET.fromstring(state['xml'])
            if self.is_home(tree):
                return state
            self.act({'op': 'back'})
        return self.wait(self.is_home, 'main_navigation')

    def open_explore(self):
        # The selected Home tab is not clickable in this version.
        state = self.capture('home_tab_state')
        if not self.unique(ET.fromstring(state['xml']), 'explore_selected'):
            self.click('explore_tab')
        return self.wait(self.is_explore, 'home_baseline', activity=HOME_ACTIVITY)

    def open_inbox(self):
        state = self.capture('saved_tab_state')
        if not self.unique(ET.fromstring(state['xml']), 'saved_selected'):
            self.click('saved_tab')
        self.wait(lambda tree: self.unique(tree, 'saved_selected') and self.unique(tree, 'collections_tab'),
                  'saved_tabs', activity=HOME_ACTIVITY)
        self.click('collections_tab')
        self.wait(lambda tree: self.unique(tree, 'saved_selected')
                  and self.unique(tree, 'reading_list_title', text=TASKS[self.task_id]['source']),
                  'saved_owned_inbox', activity=HOME_ACTIVITY)
        self.click('reading_list_title', text=TASKS[self.task_id]['source'])
        return self.wait_stable_list()

    def open_list_dialog(self):
        self.click('list_overflow')
        key = 'edit_menu' if operation_source(self.task_id) == 2031 else 'delete_menu'
        self.wait(lambda tree: self.unique(tree, key), 'owned_list_menu', activity=LIST_ACTIVITY)
        self.click(key)
        if operation_source(self.task_id) == 2031:
            from resumebench.evaluation.apps.wikipedia_evidence import METADATA_INITIAL_DESCRIPTION
            return self.wait(lambda tree: self.unique(tree, 'edit_title', text=TASKS[self.task_id]['source'])
                             and self.unique(tree, 'edit_description', text=metadata_parameters(self.task_id)['initial_description'])
                             and self.unique(tree, 'confirm_ok'), 'edit_original_list', activity=LIST_ACTIVITY)
        return self.wait(lambda tree: self.unique(tree, 'confirm_message',
                         text='Are you sure you want to delete '+TASKS[self.task_id]['source']+'?')
                         and self.unique(tree, 'confirm_ok'), 'delete_original_list', activity=LIST_ACTIVITY)

    def prepare_appearance(self, state):
        self.click('article_row_title', text='Golden Gate Bridge')
        self.wait(self.is_article, 'reading_article', activity=PAGE_ACTIVITY)
        self.click('appearance_open')
        captured = self.wait(lambda tree: self.unique(tree, 'appearance_size')
                             and self.unique(tree, 'appearance_system'), 'appearance_panel', activity=PAGE_ACTIVITY)
        tree = ET.fromstring(captured['xml'])
        if self.unique(tree, 'appearance_system', checked='true'):
            self.click('appearance_system')
        # Explicitly persist colorTheme even when the starting Light value was
        # an absent app default; no preference file writes are used.
        captured = self.capture('appearance_manual')
        if not self.unique(ET.fromstring(captured['xml']), 'appearance_dark', clickable='false'):
            self.click('appearance_dark')
        self.wait(lambda tree: self.unique(tree, 'appearance_dark', clickable='false'), 'explicit_dark')
        self.click('appearance_light')
        self.wait(lambda tree: self.unique(tree, 'appearance_light', clickable='false'), 'explicit_light')
        for _ in range(25):
            captured = self.capture('normalize_font')
            tree = ET.fromstring(captured['xml'])
            nodes = [n for n in tree.iter() if all(n.get(k) == v for k, v in self.attrs('appearance_size').items())]
            if len(nodes) != 1 or not re.fullmatch(r'\d+%(?: \(Default\))?', nodes[0].get('text', '')):
                raise PreparationError('unknown_wikipedia_font_size_label')
            size = int(nodes[0].get('text').split('%')[0])
            if size == 100:
                # One up/down cycle records an explicit zero multiplier.
                self.click('appearance_increase')
                self.wait(lambda tree: self.unique(tree, 'appearance_size', text='110%'), 'font_increment')
                self.click('appearance_decrease')
                break
            self.click('appearance_decrease' if size > 100 else 'appearance_increase')
        captured = self.wait(lambda tree: self.unique(tree, 'appearance_size', text='100% (Default)')
                             and self.unique(tree, 'appearance_light', clickable='false')
                             and self.unique(tree, 'appearance_system', checked='false'), 'light_100_percent')
        if state == 'entry':
            self.click('appearance_dark')
            return self.wait(lambda tree: self.unique(tree, 'appearance_dark', clickable='false')
                             and self.unique(tree, 'appearance_size', text='100% (Default)'), 'dark_100_checkpoint')
        self.act({'op': 'back'})
        return self.wait(self.is_article, 'reading_baseline', activity=PAGE_ACTIVITY)

    def open_article_search(self):
        self.click('search_tab')
        self.wait(lambda tree: self.unique(tree, 'search_open'), 'search_tab', activity=HOME_ACTIVITY)
        self.click('search_open')
        self.wait(lambda tree: self.unique(tree, 'search_input'), 'search_input', activity=SEARCH_ACTIVITY)
        attrs = self.attrs('search_input')
        target = {'by': 'xpath', 'value': '//*[' + ' and '.join('@'+k+'='+_xpath_literal(v) for k, v in attrs.items()) + ']'}
        title = task_article_title(self.task_id)
        self.act({'op': 'input', 'target': target, 'text': title, 'clear': True})
        self.wait(lambda tree: self.unique(tree, 'search_result_title', text=title), 'exact_search_result', activity=SEARCH_ACTIVITY)
        self.click('search_result_title', text=title)
        return self.wait(self.is_article, 'target_article_entry', activity=PAGE_ACTIVITY)

    def run(self, state, *, manifest_path, seed_owned_list=False):
        if state not in ('baseline', 'entry') or type(seed_owned_list) is not bool:
            raise PreparationError('invalid_wikipedia_preparation_request')
        manifest_path = Path(manifest_path)
        if not manifest_path.exists() and not seed_owned_list:
            raise PreparationError('first_preparation_requires_seed_owned_list')
        self.report['operations'].append({'shell': ['am', 'force-stop', PACKAGE], 'status': 'attempted'})
        output = self.device._shell('am', 'force-stop', PACKAGE, deadline=self.deadline)
        decoded = output.decode('utf-8', errors='replace') if isinstance(output, bytes) else str(output)
        if re.search(r'(?im)^\s*(?:Error:|Exception)', decoded):
            raise PreparationError('wikipedia_force_stop_failed')
        self.report['operations'][-1]['status'] = 'completed'
        result = prepare_wikipedia_fixture(self.device.adb_path, self.device.serial, self.task_id,
                    self.output / 'fixture', manifest_path=manifest_path, reset=manifest_path.exists())
        self.report['fixture'] = result
        self.report['fixture_manifest'] = result['manifest_path']
        self.open_home()
        if self.task_id in SAVE_TASKS:
            self.prepare_search_widget()
        captured = self.open_explore() if self.task_id in SAVE_TASKS else self.open_inbox()
        if self.task_id == 2033:
            captured = self.prepare_appearance(state)
        elif state == 'entry':
            if self.task_id in SAVE_TASKS:
                captured = self.open_article_search()
            elif operation_source(self.task_id) in (2031, 2032):
                captured = self.open_list_dialog()
            else:
                self.click('article_row_title', text=task_article_title(self.task_id))
                captured = self.wait(self.is_article, 'target_article_entry', activity=PAGE_ACTIVITY)
        current = read_wikipedia_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)
        (self.output / 'final-snapshot.json').write_text(json.dumps(current, ensure_ascii=False, indent=2) + '\n')
        verdict = evaluate_wikipedia({'source': 'android_wikipedia', 'package': PACKAGE,
                    'task_id': self.task_id, 'kind': 'checkpoint' if self.task_id == 2033 and state == 'entry' else 'initial'}, {'wikipedia_snapshot': current})
        unchanged = business_inventory(result['after']['tables']) == business_inventory(current['tables'])
        self.report.update(persisted_check=verdict, navigation_preserved_business_inventory=unchanged,
                           final_ui=captured.get('directory'), final_state=state)
        if verdict['status'] != 'true' or not unchanged:
            raise PreparationError('wikipedia_navigation_changed_prepared_business_inventory')
        return captured


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id', type=int, choices=tuple(TASKS), required=True)
    parser.add_argument('--state', choices=('baseline', 'entry'), default='baseline')
    parser.add_argument('--seed-owned-list', action='store_true')
    parser.add_argument('--manifest', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--device', default='emulator-5554')
    parser.add_argument('--adb', default=str(ROOT / '.runtime/android-sdk/platform-tools/adb'))
    parser.add_argument('--appium-url', default='http://127.0.0.1:4723')
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    manifest = args.manifest or ROOT / '.runtime/fixtures/wikipedia' / f'{args.task_id}.json'
    report = {'scope': 'external_wikipedia_preparation', 'task_id': args.task_id, 'requested_state': args.state,
              'model_calls': 0, 'entry_is_evaluation_baseline': False, 'passed': False,
              'started_at': datetime.now(timezone.utc).isoformat()}
    device = None
    def event(payload):
        with (args.output_dir / 'events.jsonl').open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(payload, ensure_ascii=False) + '\n')
    try:
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url, event_callback=event)
        worker = WikipediaPreparer(device, args.task_id, args.output_dir, report)
        report['environment'] = device.preflight(fixture_task(args.task_id), deadline=worker.deadline)
        worker.run(args.state, manifest_path=manifest, seed_owned_list=args.seed_owned_list)
        report['passed'] = True
    except Exception as exc:
        report['error'] = {'type': type(exc).__name__, 'message': str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report['session_cleanup'] = {'status': 'ok'}
            except Exception as exc:
                report['passed'] = False
                report['session_cleanup'] = {'status': 'error', 'type': type(exc).__name__, 'message': str(exc)}
        else:
            report['session_cleanup'] = {'status': 'not_created'}
        report['finished_at'] = datetime.now(timezone.utc).isoformat()
        (args.output_dir / 'result.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'directory': str(args.output_dir), 'task_id': args.task_id, 'passed': report['passed'],
                      'fixture_manifest': report.get('fixture_manifest'), 'error': report.get('error')}, ensure_ascii=False))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
