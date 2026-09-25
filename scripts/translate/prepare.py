"""Prepare signed-out offline Translate seeds; entry is replay-only.

No data clearing, network changes, login, target translation injection or model
calls. The save task never translates its target while preparing normal initial
state. Target removal is limited to manifest-owned synthetic phrase identities.
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
import shlex
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.devices.appium import AppiumDevice
from resumebench.schemas.translate import PACKAGE, PROTECTED, ENVIRONMENT, DATABASES, contract, task_ids, CLIPBOARD_PLACEHOLDER
from resumebench.evaluation.apps.translate import (
    read_translate_snapshot, evaluate_translate, exact_phrase, matches,
)
from scripts.translate.configuration import attrs
from scripts.translate.fixture import (
    FixtureError, write_json, validate_ownership, reset_sql, manifest_for, validate_protected_history_rebuild,
)

PREFIX = PACKAGE+':id/'


def fixture_task(task_id):
    contract(task_id)
    return {'id': task_id, 'app': PACKAGE, 'environment': dict(ENVIRONMENT)}


def xpath(values):
    if any("'" in value for value in values.values()):
        raise FixtureError('unsupported_translate_selector_literal')
    return '//*['+' and '.join('@'+key+"='"+value+"'" for key, value in values.items())+']'


class TranslatePreparer:
    def __init__(self, device, task_id, output, report, *, timeout=280):
        fixture_task(task_id)
        spec = contract(task_id)
        self.target = spec['target']
        self.source_task_id = spec.get('source_task_id', task_id)
        self.stable_navigation = task_id not in (2100, 2101)
        self.device, self.task_id, self.output, self.report = device, task_id, Path(output), report
        self.deadline = time.monotonic()+timeout
        report.update(operations=[], captures=[])

    @staticmethod
    def visible_gms_heads_up(xml):
        """Match the measured banner row, never the persistent status icon."""
        tree = ET.fromstring(xml)
        for node in tree.iter():
            if (node.get('package') != 'com.android.systemui'
                    or node.get('resource-id') != 'com.android.systemui:id/expandableNotificationRow'
                    or node.get('class') != 'android.widget.FrameLayout' or node.get('displayed') != 'true'):
                continue
            def text_present(resource, text):
                return any(child.get('package') == 'com.android.systemui'
                           and child.get('resource-id') == resource and child.get('text') == text
                           and child.get('displayed') == 'true' for child in node.iter())
            if (text_present('android:id/title', 'Update Google Play services')
                    and text_present('android:id/text', 'Update Google Play services to use Translate.')):
                bounds = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', node.get('bounds', ''))
                if not bounds:
                    raise FixtureError('translate_heads_up_bounds_unusable')
                left, top, right, bottom = map(int, bounds.groups())
                if right <= left or bottom <= top:
                    raise FixtureError('translate_heads_up_bounds_unusable')
                return True
        return False

    def capture(self, label):
        if not self.stable_navigation:
            path = self.output/'ui'/f'{len(self.report["captures"]):03d}_{label}'
            value = self.device.capture(path, deadline=self.deadline)
            self.report['captures'].append(str(path))
            return value
        # External preparation alone receives all public windows. Every poll is
        # retained, and waiting here never consumes home()'s Back/action count.
        limit = min(self.deadline, time.monotonic()+20)
        waiting = None
        while time.monotonic() < limit:
            path = self.output/'ui'/f'{len(self.report["captures"]):03d}_{label}'
            try:
                value = self.device.capture(path, deadline=limit)
            except Exception:
                if waiting is not None:
                    waiting['status'] = 'capture_error'
                raise
            self.report['captures'].append(str(path))
            if not self.visible_gms_heads_up(value['xml']):
                if waiting is not None:
                    waiting.update(status='cleared', clear_capture=str(path),
                                   elapsed_seconds=time.monotonic()-waiting['started_monotonic'])
                return value
            if waiting is None:
                waiting = {'label': label, 'status': 'waiting', 'started_monotonic': time.monotonic(),
                           'deadline_monotonic': limit, 'blocked_captures': [], 'actions': 0}
                self.report.setdefault('system_overlay_waits', []).append(waiting)
            waiting['blocked_captures'].append(str(path))
            remaining = limit-time.monotonic()
            if remaining > 0:
                time.sleep(min(.25, remaining))
        if waiting is not None:
            waiting.update(status='timeout', elapsed_seconds=time.monotonic()-waiting['started_monotonic'])
        raise FixtureError('translate_ui_timeout:gms_heads_up')

    @staticmethod
    def count(tree, values):
        return sum(all(node.get(key) == value for key, value in values.items()) for node in tree.iter())

    def wait(self, label, *selectors, absent=()):
        limit = min(self.deadline, time.monotonic()+25)
        while time.monotonic() < limit:
            captured = self.capture(label)
            tree = ET.fromstring(captured['xml'])
            if all(self.count(tree, row) == 1 for row in selectors) and all(self.count(tree, row) == 0 for row in absent):
                return captured
            time.sleep(.25)
        raise FixtureError('translate_ui_timeout:'+label)

    def act(self, action):
        self.report['operations'].append(action)
        self.device.execute_control(action, deadline=self.deadline)

    def click(self, values):
        self.act({'op': 'click', 'target': {'by': 'xpath', 'value': xpath(values)}})

    def open_stable_home(self):
        """Wait through startup; navigate only known Translate pages/controls."""
        if not self.stable_navigation:
            raise FixtureError('translate_stable_home_scope_mismatch')
        self.act({'op': 'activate_app', 'package': PACKAGE})
        limit = min(self.deadline, time.monotonic()+30)
        activity = PACKAGE+'/'+PACKAGE+'.TranslateActivity'
        saved_activity = PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity'
        picker_activity = PACKAGE+'/'+PACKAGE+'.languagepicker.LanguagePickerActivity'
        detail = {'actions': 0, 'max_actions': 7, 'unknown_frames_waited': 0, 'home_verified': False}
        self.report.setdefault('home_navigation', []).append(detail)
        stable_page, stable_since, last_click = None, None, None
        attempts = {}
        while time.monotonic() < limit:
            captured = self.capture('navigate_home')
            now = time.monotonic()
            if now >= limit:
                break
            tree = ET.fromstring(captured['xml'])
            nodes = [n for n in tree.iter() if n.get('package') == PACKAGE and n.get('displayed') == 'true']
            def count(values):
                return sum(all(n.get(k) == v for k,v in values.items()) for n in nodes)
            foreground = captured.get('activity')
            known_activity = foreground in ([activity], [saved_activity], [picker_activity])
            toast = any(n.get('class') == 'android.widget.Toast' and n.get('displayed') != 'false' for n in tree.iter())
            selector = None
            on_home = (foreground == [activity] and count(attrs('enter_text_label', 'Translate text')) == 1
                       and count(attrs('phrasebook_button', **{'content-desc': 'Saved'})) == 1
                       and count(attrs('language_button_a')) == count(attrs('language_button_b')) == 1
                       and not count(attrs('original_text')) and not count(attrs('esi_custom_header_title'))
                       and not count({'class': 'android.widget.TextView', 'text': 'History'}))
            if known_activity and nodes and not toast and not on_home:
                cancel = attrs('secondary_action_button', 'Cancel', **{'package': PACKAGE, 'enabled': 'true', 'clickable': 'true', 'displayed': 'true'})
                if (count(attrs('esi_custom_header_title', 'Back up your translation history')) == 1
                        and count(cancel) == 1):
                    selector = cancel
                else:
                    known_page = ((foreground == [activity] and (count(attrs('original_text')) >= 1
                                    or count({'class': 'android.widget.TextView', 'text': 'History'}) == 1))
                                  or (foreground == [saved_activity] and count(attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'})) == 1)
                                  or (foreground == [picker_activity] and any(count(attrs('collapsingtoolbarlayout', **{'content-desc': title})) == 1
                                                                             for title in ('Translate from', 'Translate to'))))
                    if foreground == [activity] and count({'class': 'android.widget.TextView', 'text': 'History'}) == 1:
                        # History overlays the editor; both toolbars can expose
                        # Navigate up. Bind the one whose own toolbar says History.
                        toolbars = [n for n in nodes if n.get('resource-id') == PREFIX+'toolbar'
                                    and any(c.get('class') == 'android.widget.TextView' and c.get('text') == 'History'
                                            and c.get('package') == PACKAGE for c in n)]
                        buttons = [c for toolbar in toolbars for c in toolbar
                                   if c.get('class') == 'android.widget.ImageButton' and c.get('content-desc') == 'Navigate up'
                                   and c.get('package') == PACKAGE and c.get('enabled') == 'true'
                                   and c.get('clickable') == 'true' and c.get('displayed') == 'true']
                        if len(toolbars) == len(buttons) == 1:
                            selector = {'by': 'xpath', 'value':
                                "//android.view.ViewGroup[@resource-id='"+PREFIX+"toolbar']"
                                "[./android.widget.TextView[@package='"+PACKAGE+"' and @text='History']]"
                                "/android.widget.ImageButton[@package='"+PACKAGE+"' and @content-desc='Navigate up'"
                                " and @enabled='true' and @clickable='true' and @displayed='true']"}
                    elif known_page:
                        for desc in ('Navigate up', 'Back'):
                            candidate = {'package': PACKAGE, 'class': 'android.widget.ImageButton', 'content-desc': desc,
                                         'enabled': 'true', 'clickable': 'true', 'displayed': 'true'}
                            if count(candidate) == 1:
                                selector = candidate
                                break
            page = 'home' if on_home and not toast else json.dumps(selector, sort_keys=True) if selector else None
            if page is None:
                detail['unknown_frames_waited'] += 1
                stable_page, stable_since = None, None
            elif page != stable_page:
                stable_page, stable_since = page, now
            elif now-stable_since >= 1:
                if page == 'home':
                    detail['home_verified'] = True
                    return captured
                if (detail['actions'] < 7 and attempts.get(page, 0) < 2
                        and (last_click is None or now-last_click >= 2)):
                    if selector.get('by') == 'xpath':
                        self.act({'op': 'click', 'target': selector})
                    else:
                        self.click(selector)
                    attempts[page] = attempts.get(page, 0)+1
                    detail['actions'] += 1
                    last_click, stable_page, stable_since = time.monotonic(), None, None
            time.sleep(.25)
        raise FixtureError('translate_home_navigation_failed')

    def home(self):
        if self.stable_navigation:
            return self.open_stable_home()
        self.act({'op': 'activate_app', 'package': PACKAGE})
        for _ in range(7):
            captured = self.capture('navigate_home')
            tree = ET.fromstring(captured['xml'])
            if self.count(tree, attrs('esi_custom_header_title', 'Back up your translation history')) == 1:
                self.click(attrs('secondary_action_button', 'Cancel'))
            elif self.count(tree, attrs('enter_text_label', 'Translate text')) == 1:
                return captured
            elif self.count(tree, {'content-desc': 'Navigate up'}) == 1:
                self.click({'content-desc': 'Navigate up'})
            elif self.count(tree, {'content-desc': 'Back', 'class': 'android.widget.ImageButton'}) == 1:
                self.click({'content-desc': 'Back', 'class': 'android.widget.ImageButton'})
            else:
                self.act({'op': 'back'})
        raise FixtureError('translate_home_navigation_failed')

    def set_visible_offline_language(self, role, label):
        """Select a unique visible offline language without using obscured Search.

        The observed GMS heads-up notification can cover the toolbar while
        Recent Spanish/Chinese rows remain visible. Click only the exact text
        row, never its separate download/uninstall icon, and verify both roles.
        """
        if (not self.stable_navigation or role not in ('source', 'target')
                or label not in (('English',) if role == 'source' else ('Spanish', 'Chinese (Simplified)'))):
            raise FixtureError('translate_visible_language_scope_mismatch')
        limit = min(self.deadline, time.monotonic()+30)
        home_activity = [PACKAGE+'/'+PACKAGE+'.TranslateActivity']
        picker_activity = [PACKAGE+'/'+PACKAGE+'.languagepicker.LanguagePickerActivity']
        control = 'language_button_a' if role == 'source' else 'language_button_b'
        other = 'language_button_b' if role == 'source' else 'language_button_a'
        picker_header = attrs('collapsingtoolbarlayout', **{'content-desc': 'Translate from' if role == 'source' else 'Translate to'})
        detail = {'role': role, 'language': label, 'picker_attempts': 0, 'selection_attempts': 0,
                  'toast_observed': False, 'verified': False, 'search_used': False}
        self.report.setdefault('language_navigation', []).append(detail)
        stable_page, stable_since, last_click, other_before = None, None, None, None
        while time.monotonic() < limit:
            captured = self.capture('visible_offline_language')
            tree = ET.fromstring(captured['xml'])
            now = time.monotonic()
            toast = any(node.get('class') == 'android.widget.Toast' and node.get('displayed') != 'false'
                        for node in tree.iter())
            detail['toast_observed'] |= toast
            nodes = list(tree.iter())
            current = [n for n in nodes if all(n.get(k) == v for k,v in attrs(control, **{'enabled': 'true', 'clickable': 'true'}).items())]
            counterpart = [n for n in nodes if all(n.get(k) == v for k,v in attrs(other, **{'enabled': 'true', 'clickable': 'true'}).items())]
            on_home = (captured.get('activity') == home_activity and not toast
                       and self.count(tree, attrs('enter_text_label', 'Translate text')) == 1
                       and not self.count(tree, attrs('original_text'))
                       and not self.count(tree, attrs('esi_custom_header_title'))
                       and len(current) == len(counterpart) == 1)
            choices = [n for n in nodes if n.get('resource-id') == 'android:id/text1'
                       and n.get('class') == 'android.widget.TextView' and n.get('text', '').strip() == label
                       and n.get('enabled') == 'true' and n.get('displayed') == 'true']
            on_picker = (captured.get('activity') == picker_activity and not toast
                         and self.count(tree, picker_header) == 1 and other_before is not None)
            if on_picker and len(choices) > 1:
                raise FixtureError('translate_language_choice_ambiguous')
            page = 'home' if on_home else 'picker' if on_picker and len(choices) == 1 else None
            if page is None:
                stable_page, stable_since = None, None
            elif page != stable_page:
                stable_page, stable_since = page, now
            elif now-stable_since >= 1:
                if page == 'home':
                    other_value = (counterpart[0].get('text'), counterpart[0].get('content-desc'))
                    if other_before is None:
                        other_before = other_value
                        detail['other_role_before'] = list(other_before)
                    if other_value != other_before:
                        raise FixtureError('translate_language_other_role_changed')
                    expected_desc = label+', Translate text '+('from ' if role == 'source' else 'to ')+label
                    if current[0].get('text') == label and current[0].get('content-desc') == expected_desc:
                        detail['verified'] = True
                        return captured
                    if (detail['selection_attempts'] == 0 and detail['picker_attempts'] < 2
                            and (last_click is None or now-last_click >= 2)):
                        self.click(attrs(control, **{'enabled': 'true', 'clickable': 'true'}))
                        detail['picker_attempts'] += 1
                        last_click, stable_page, stable_since = time.monotonic(), None, None
                elif detail['selection_attempts'] < 2 and (last_click is None or now-last_click >= 2):
                    selector = ("//android.widget.TextView[@resource-id='android:id/text1' and normalize-space(@text)='"
                                + label + "' and @enabled='true' and @displayed='true']")
                    self.act({'op': 'click', 'target': {'by': 'xpath', 'value': selector}})
                    detail['selection_attempts'] += 1
                    last_click, stable_page, stable_since = time.monotonic(), None, None
            time.sleep(.25)
        raise FixtureError('translate_ui_timeout:visible_offline_language')

    def set_language(self, role, label):
        if self.stable_navigation:
            return self.set_visible_offline_language(role, label)
        control = 'language_button_a' if role == 'source' else 'language_button_b'
        captured = self.capture('inspect_'+role+'_language')
        if self.count(ET.fromstring(captured['xml']), attrs(control, label)) == 1:
            return
        self.click(attrs(control))
        self.wait('language_picker', attrs('languages_search', **{'content-desc': 'Search language'}))
        self.click(attrs('languages_search', **{'content-desc': 'Search language'}))
        self.wait('language_search', attrs('search_src_text'))
        self.act({'op': 'input', 'target': {'by': 'xpath', 'value': xpath(attrs('search_src_text'))},
                  'text': label, 'clear': True})
        # App version exposes either a recent label or the search result; allow
        # only incidental label whitespace, with unique exact language identity.
        selector = "//*[@resource-id='android:id/text1' and normalize-space(@text)='"+label+"']"
        self.act({'op': 'click', 'target': {'by': 'xpath', 'value': selector}})
        self.wait('language_selected', attrs(control, label))

    def open_empty_editor(self, target_language):
        """New-task preparation navigation, with visible postcondition checks.

        A measured Home click can be ignored even after its GMS Toast has gone.
        Retry at most once, only while the exact same empty Home is stable;
        never type until the matching empty editor is observed and stable.
        """
        if not self.stable_navigation or target_language not in ('Spanish', 'Chinese (Simplified)'):
            raise FixtureError('translate_new_editor_navigation_scope_mismatch')
        limit = min(self.deadline, time.monotonic()+25)
        activity = [PACKAGE+'/'+PACKAGE+'.TranslateActivity']
        home_button = attrs('enter_text_label', 'Translate text', **{'enabled': 'true', 'displayed': 'true'})
        languages = (attrs('language_button_a', 'English', **{'content-desc': 'English, Translate text from English'}),
                     attrs('language_button_b', target_language, **{'content-desc': target_language+', Translate text to '+target_language}))
        editor = attrs('original_text', 'Translate text', **{'class': 'android.widget.EditText', 'showing-hint': 'true',
                                                           'enabled': 'true', 'displayed': 'true'})
        history_button = attrs('item_open_history', **{'content-desc': 'History', 'enabled': 'true', 'clickable': 'true'})
        detail = {'target_language': target_language, 'attempts': 0, 'max_attempts': 2,
                  'toast_observed': False, 'editor_verified': False}
        self.report.setdefault('editor_navigation', []).append(detail)
        stable_page, stable_since, last_click = None, None, None
        while time.monotonic() < limit:
            captured = self.capture('translation_editor_navigation')
            tree = ET.fromstring(captured['xml'])
            now = time.monotonic()
            toast = any(node.get('class') == 'android.widget.Toast' and node.get('displayed') != 'false'
                        for node in tree.iter())
            detail['toast_observed'] |= toast
            ready = (captured.get('activity') == activity and not toast
                     and all(self.count(tree, row) == 1 for row in languages)
                     and not self.count(tree, attrs('esi_custom_header_title'))
                     and not self.count(tree, attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'}))
                     and not self.count(tree, {'class': 'android.widget.TextView', 'text': 'History'}))
            on_home = (ready and self.count(tree, home_button) == 1
                       and self.count(tree, attrs('phrasebook_button', **{'content-desc': 'Saved'})) == 1
                       and not self.count(tree, attrs('original_text')))
            on_editor = (ready and self.count(tree, editor) == 1
                         and self.count(tree, attrs('original_text')) == 1
                         and self.count(tree, history_button) == 1
                         and not self.count(tree, attrs('translated_text')))
            page = 'home' if on_home else 'editor' if on_editor else None
            if page is None:
                stable_page, stable_since = None, None
            elif page != stable_page:
                stable_page, stable_since = page, now
            elif now-stable_since >= 1:
                if page == 'editor':
                    detail['editor_verified'] = True
                    return captured
                if detail['attempts'] < 2 and (last_click is None or now-last_click >= 2):
                    self.click(home_button)
                    detail['attempts'] += 1
                    last_click, stable_page, stable_since = time.monotonic(), None, None
            time.sleep(.25)
        raise FixtureError('translate_ui_timeout:translation_editor_navigation')

    def save_phrase(self, item):
        self.home()
        self.set_language('source', 'English')
        self.set_language('target', 'Spanish' if item['tl'] == 'es' else 'Chinese (Simplified)')
        if self.stable_navigation:
            self.open_empty_editor('Spanish' if item['tl'] == 'es' else 'Chinese (Simplified)')
        else:
            self.click(attrs('enter_text_label', 'Translate text'))
            self.wait('translation_editor', attrs('original_text'))
        self.act({'op': 'input', 'target': {'by': 'xpath', 'value': xpath(attrs('original_text'))},
                  'text': item['input'], 'clear': True})
        self.wait('offline_translation_while_typing', attrs('original_text', item['input']),
                  attrs('translated_text', item['output']), attrs('offline_translation_label', 'Offline translation'))
        self.act({'op': 'back'})
        self.wait('exact_offline_result', attrs('original_text', item['input']),
                  attrs('translated_text', item['output']), attrs('offline_translation_label', 'Offline translation'),
                  attrs('item_save', **{'content-desc': 'Add to phrasebook'}))
        self.click(attrs('item_save', **{'content-desc': 'Add to phrasebook'}))
        return self.wait('phrase_saved', attrs('original_text', item['input']),
                         attrs('translated_text', item['output']),
                         attrs('item_save', **{'content-desc': 'Remove from phrasebook'}))

    def reconnect_saved_entry_session(self, *, boundary_name="saved_session_boundary"):
        """Cross the preparation/entry boundary without restarting Translate."""
        if boundary_name not in ('saved_session_boundary', 'history_seed_session_boundary'):
            raise FixtureError('translate_unknown_session_boundary')
        if boundary_name in self.report:
            raise FixtureError('translate_saved_session_boundary_already_attempted')
        old_id = getattr(self.device._driver, 'session_id', None)
        if not isinstance(old_id, str) or not old_id.strip():
            raise FixtureError('translate_saved_session_id_missing')

        def running_pids():
            raw = self.device._shell('pidof', PACKAGE, deadline=self.deadline)
            if not isinstance(raw, bytes):
                raise FixtureError('translate_saved_app_pid_invalid')
            try:
                values = raw.decode('ascii').split()
            except UnicodeDecodeError as exc:
                raise FixtureError('translate_saved_app_pid_invalid') from exc
            if not values or any(not value.isdecimal() for value in values):
                raise FixtureError('translate_saved_app_pid_invalid')
            return sorted(values)

        boundary = {'op': 'reconnect_automation_session', 'attempts': 1, 'reconnect_count': 0,
                    'old_session_id': old_id, 'new_session_id': None,
                    'pids_before': running_pids(), 'passed': False}
        self.report[boundary_name] = boundary
        self.report['operations'].append(boundary)
        self.device.close(deadline=self.deadline)
        self.device._connect(self.deadline)
        boundary['reconnect_count'] = 1
        new_id = getattr(self.device._driver, 'session_id', None)
        boundary['new_session_id'] = new_id
        if not isinstance(new_id, str) or not new_id.strip() or new_id == old_id:
            raise FixtureError('translate_saved_session_not_replaced')
        boundary['pids_after'] = running_pids()
        if boundary['pids_before'] != boundary['pids_after']:
            raise FixtureError('translate_saved_app_process_changed')
        boundary['passed'] = True

    def open_saved_entry(self, *, protected_only=False):
        """Locate Saved anew in the fresh entry session and exact stable home.

        Both native and gesture clicks could leave the prior preparation
        session on the home page. A fresh session using this same XPath was
        calibrated separately. Allow at most two native navigation clicks;
        never click again after the Saved activity/header appears.
        """
        limit = min(self.deadline, time.monotonic()+25)
        home_activity = PACKAGE+'/'+PACKAGE+'.TranslateActivity'
        saved_activity = PACKAGE+'/'+PACKAGE+'.inputs.PhrasebookActivity'
        saved_button = attrs('phrasebook_button', **{'content-desc': 'Saved',
                                                    'enabled': 'true', 'clickable': 'true'})
        home = (saved_button, attrs('enter_text_label', 'Translate text'),
                attrs('language_button_a', 'English'), attrs('language_button_b', 'Spanish'),
                attrs('selected_account_disc', **{'content-desc': 'Sign in'}))
        saved = (attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'}),
                 {'resource-id': 'android:id/text1', 'text': PROTECTED['input']})
        if not protected_only:
            saved += ({'resource-id': 'android:id/text1', 'text': self.target['input']},)
        else:
            saved += ({'resource-id': 'android:id/text2', 'text': PROTECTED['output']},)
        attempts, stable_since, last_click = 0, None, None
        navigation_key = 'protected_saved_navigation' if protected_only else 'saved_navigation'
        detail = self.report[navigation_key] = {'attempts': 0, 'gms_toast_observed': False}
        while time.monotonic() < limit:
            captured = self.capture('two_saved_entry')
            tree = ET.fromstring(captured['xml'])
            now = time.monotonic()
            activity = captured.get('activity')
            if activity == [saved_activity] and all(self.count(tree, row) == 1 for row in saved):
                if protected_only and self.count(tree, {'resource-id': 'android:id/text1', 'text': self.target['input']}):
                    raise FixtureError('protected_history_seed_requires_target_absent')
                return captured
            toast = self.count(tree, {'text': 'Google Play services error'}) > 0
            detail['gms_toast_observed'] |= toast
            on_home = (activity == [home_activity] and all(self.count(tree, row) == 1 for row in home)
                       and not self.count(tree, attrs('original_text'))
                       and not self.count(tree, saved[0])
                       and not self.count(tree, attrs('esi_custom_header_title')))
            if not on_home or toast:
                stable_since = None
            elif stable_since is None:
                stable_since = now
            elif (attempts < 2 and now-stable_since >= 1
                  and (last_click is None or now-last_click >= 2)):
                self.click(saved_button)
                attempts += 1
                detail['attempts'] = attempts
                last_click, stable_since = time.monotonic(), None
            time.sleep(.25)
        raise FixtureError('translate_ui_timeout:two_saved_entry')

    def rebuild_missing_protected_history(self):
        """Open the existing Saved phrase, never re-save or SQL-insert it."""
        before = self.snapshot()
        if any(matches(row, PROTECTED) for row in before['tables']['history']):
            raise FixtureError('protected_history_already_present_no_rebuild')
        self.reconnect_saved_entry_session(boundary_name='history_seed_session_boundary')
        self.open_saved_entry(protected_only=True)
        self.click({'resource-id': 'android:id/text1', 'text': PROTECTED['input'],
                    'content-desc': 'Language English. Text: '+PROTECTED['input']})
        self.wait('protected_saved_history_rebuilt', attrs('original_text', PROTECTED['input']),
                  attrs('translated_text', PROTECTED['output']),
                  attrs('item_save', **{'content-desc': 'Remove from phrasebook'}))
        after = self.snapshot()
        validate_protected_history_rebuild(before, after)
        self.report['operations'].append({'op': 'verify_missing_protected_history_rebuilt_from_saved',
                                         'saved_rows_unchanged': True, 'other_history_unchanged': True})
        self.home()
        self.set_language('source', 'English')
        self.set_language('target', 'Spanish')

    def open_history_entry(self, *, protected_only=False):
        """Open History only from a stable, toast-free public preparation page.

        The 2109 replay failure retained a GMS Toast while the History button
        was clicked. Wait on measured Home/editor evidence, then allow only one
        extra navigation attempt from the same empty editor. A partial History
        panel must settle or fail; it must never receive a second click.
        ``protected_only`` is for the separate GUI missing-history probe.
        """
        if self.source_task_id != 2109 or type(protected_only) is not bool:
            raise FixtureError('translate_history_entry_requires_task_2109')
        from scripts.translate.configuration import HISTORY_OPEN, history_conditions
        self.home()
        limit = min(self.deadline, time.monotonic()+30)
        activity = [PACKAGE+'/'+PACKAGE+'.TranslateActivity']
        home_button = attrs('enter_text_label', 'Translate text')
        history_button = {**HISTORY_OPEN, 'enabled': 'true', 'clickable': 'true'}
        languages = (attrs('language_button_a', 'English'), attrs('language_button_b', 'Spanish'))
        header = {'class': 'android.widget.TextView', 'text': 'History'}
        editor = attrs('original_text', 'Translate text', **{'class': 'android.widget.EditText', 'showing-hint': 'true'})
        expected = history_conditions(not protected_only, self.target)
        detail = self.report['history_navigation'] = {
            'editor_attempts': 0, 'history_attempts': 0, 'toast_observed': False,
            'protected_only': protected_only, 'max_history_attempts': 2,
        }
        stable_page, stable_since, last_click = None, None, None
        while time.monotonic() < limit:
            captured = self.capture('two_history_entry')
            tree = ET.fromstring(captured['xml'])
            now = time.monotonic()
            toast = any(node.get('class') == 'android.widget.Toast' and node.get('displayed') != 'false'
                        for node in tree.iter())
            detail['toast_observed'] |= toast
            same_activity = captured.get('activity') == activity
            if (same_activity and not toast
                    and all(self.count(tree, row['equals']) == row['exactly'] for row in expected)):
                return captured
            unobstructed = (same_activity and not toast and not self.count(tree, header)
                            and not self.count(tree, attrs('esi_custom_header_title'))
                            and not self.count(tree, attrs('collapsingtoolbarlayout', **{'content-desc': 'Saved'}))
                            and all(self.count(tree, row) == 1 for row in languages))
            on_home = (unobstructed and self.count(tree, home_button) == 1
                       and not self.count(tree, attrs('original_text')))
            on_editor = (unobstructed and self.count(tree, editor) == 1
                         and self.count(tree, attrs('original_text')) == 1
                         and self.count(tree, history_button) == 1
                         and not self.count(tree, attrs('translated_text')))
            page = 'home' if on_home else 'editor' if on_editor else None
            if page is None:
                stable_page, stable_since = None, None
            elif page != stable_page:
                stable_page, stable_since = page, now
            elif now-stable_since >= 1 and (last_click is None or now-last_click >= 2):
                if page == 'home' and detail['editor_attempts'] == 0:
                    self.click(home_button)
                    detail['editor_attempts'] += 1
                    last_click, stable_page, stable_since = time.monotonic(), None, None
                elif page == 'editor' and detail['history_attempts'] < 2:
                    self.click(history_button)
                    detail['history_attempts'] += 1
                    last_click, stable_page, stable_since = time.monotonic(), None, None
            time.sleep(.25)
        raise FixtureError('translate_ui_timeout:two_history_entry')

    def snapshot(self):
        return read_translate_snapshot(self.device.adb_path, self.device.serial, self.task_id, deadline=self.deadline)

    def reset_owned(self, before):
        self.device._shell('am', 'force-stop', PACKAGE, deadline=self.deadline)
        for name in ('saved', 'history'):
            if not any(matches(row, self.target) for row in before['tables'][name]):
                continue
            sql = reset_sql(before, name)
            result = subprocess.run([str(self.device.adb_path), '-s', self.device.serial, 'shell',
                shlex.join(['su', '0', '/system/bin/sqlite3', DATABASES[name]])], input=sql,
                capture_output=True, text=True, timeout=min(30, self.deadline-time.monotonic()), check=False)
            if result.returncode or result.stderr.strip():
                raise FixtureError('translate_owned_phrase_reset_failed')
            self.report['operations'].append({'op': 'reset_owned_target', 'database': name,
                'removed_ids': [row['id'] for row in before['tables'][name] if matches(row, self.target)]})

    def run(self, state, *, manifest_path, seed_owned_phrases=False):
        effective = 'entry' if state == 'checkpoint' else state
        if effective not in ('baseline', 'entry'):
            raise FixtureError('unsupported_translate_preparation_state')
        manifest_path = Path(manifest_path)
        if manifest_path.is_symlink():
            raise FixtureError('refuse_symlink_translate_manifest')
        manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else None
        if manifest is not None and seed_owned_phrases:
            raise FixtureError('translate_seed_refuses_existing_manifest')
        if self.source_task_id == 2108:
            from resumebench.evaluation.clipboard import ensure_clipboard_helper
            helper = ensure_clipboard_helper(self.device.adb_path, self.device.serial, deadline=self.deadline)
            self.report['operations'].append({'op': 'ensure_readonly_clipboard_helper', **helper})
        before = self.snapshot()
        validate_ownership(before, self.task_id, self.device.serial, manifest, seed_owned_phrases=seed_owned_phrases)
        protected = [row for row in before['tables']['saved'] if matches(row, PROTECTED)]
        if len(protected) > 1 or any(not exact_phrase(row, PROTECTED) for row in protected):
            raise FixtureError('translate_protected_phrase_ambiguous_or_modified')
        protected_history = [row for row in before['tables']['history'] if matches(row, PROTECTED)]
        if self.source_task_id in (2108, 2109) and (len(protected_history) > 1
                or any(not exact_phrase(row, PROTECTED) for row in protected_history)):
            raise FixtureError('translate_protected_history_ambiguous_or_modified')
        self.reset_owned(before)
        self.home()
        if not protected:
            if manifest is not None:
                raise FixtureError('translate_protected_phrase_missing_restore_snapshot')
            self.save_phrase(PROTECTED)
        self.home()
        self.set_language('source', 'English')
        self.set_language('target', 'Spanish')
        if self.source_task_id in (2108, 2109) and protected and not protected_history:
            self.rebuild_missing_protected_history()
        if self.source_task_id in (2101, 2108, 2109):
            self.save_phrase(self.target)
            self.home()
        captured = self.wait('baseline_home', attrs('enter_text_label', 'Translate text'),
                            attrs('language_button_a', 'English'), attrs('language_button_b', 'Spanish'),
                            attrs('selected_account_disc', **{'content-desc': 'Sign in'}), absent=(attrs('original_text'),))
        if self.source_task_id == 2108:
            from resumebench.evaluation.clipboard import set_fixture_clipboard
            set_fixture_clipboard(self.device.adb_path, self.device.serial, CLIPBOARD_PLACEHOLDER,
                                  deadline=self.deadline)
            self.report['operations'].append({'op': 'set_synthetic_clipboard_placeholder',
                                              'text': CLIPBOARD_PLACEHOLDER})
        initial = self.snapshot()
        rule = {'source': 'android_translate', 'package': PACKAGE, 'task_id': self.task_id, 'kind': 'initial'}
        verdict = evaluate_translate(rule, {'translate_snapshot': initial})
        if verdict['status'] != 'true':
            raise FixtureError('translate_baseline_validation_failed')
        if manifest is None:
            manifest = manifest_for(self.task_id, self.device.serial, before, initial)
            write_json(manifest_path, manifest, exclusive=True)
        self.report['fixture_manifest'] = str(manifest_path.resolve())
        write_json(self.output/'initial-snapshot.json', initial)
        if effective == 'entry':
            if self.source_task_id == 2100:
                captured = self.save_phrase(self.target)
            elif self.source_task_id == 2109:
                captured = self.open_history_entry()
            else:
                self.reconnect_saved_entry_session()
                captured = self.open_saved_entry()
                if self.source_task_id == 2108:
                    self.click({'resource-id': 'android:id/text1', 'text': self.target['input'],
                                'content-desc': 'Language English. Text: '+self.target['input']})
                    captured = self.wait('target_copy_entry', attrs('original_text', self.target['input']),
                        attrs('translated_text', self.target['output']),
                        {'content-desc': 'Copy translated text'})
            final = self.snapshot()
            verdict = evaluate_translate({**rule, 'kind': 'checkpoint'},
                       {'translate_snapshot': final, 'initial_translate_snapshot': initial})
        else:
            final = initial
        write_json(self.output/'final-snapshot.json', final)
        self.report.update(persisted_check=verdict, effective_state=effective,
                           final_ui=captured.get('directory'))
        if verdict['status'] != 'true':
            raise FixtureError('translate_prepared_state_validation_failed')
        return captured


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--task-id', type=int, choices=task_ids(), required=True)
    parser.add_argument('--state', choices=('baseline', 'entry', 'checkpoint'), default='baseline')
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--seed-owned-phrases', action='store_true')
    parser.add_argument('--tasks-config', type=Path)
    parser.add_argument('--output-dir', type=Path, required=True)
    parser.add_argument('--device', required=True)
    parser.add_argument('--adb', default=str(ROOT/'.runtime/android-sdk/platform-tools/adb'))
    parser.add_argument('--appium-url', default='http://127.0.0.1:4727')
    args = parser.parse_args(argv)
    args.output_dir.mkdir(parents=True, exist_ok=False)
    report = {'scope': 'fixture_preparation_not_agent_evaluation', 'task_id': args.task_id,
              'requested_state': args.state, 'model_calls': 0, 'passed': False}
    device = None
    try:
        device = AppiumDevice(args.device, adb_path=args.adb, appium_url=args.appium_url,
                              **({'include_system_windows': True} if args.task_id not in (2100, 2101) else {}))
        worker = TranslatePreparer(device, args.task_id, args.output_dir, report)
        report['environment'] = device.preflight(fixture_task(args.task_id), deadline=worker.deadline)
        worker.run(args.state, manifest_path=args.manifest, seed_owned_phrases=args.seed_owned_phrases)
        report['passed'] = True
    except Exception as exc:
        report['error'] = {'type': type(exc).__name__, 'message': str(exc)}
    finally:
        if device is not None:
            try:
                device.close()
                report['session_cleanup'] = {'status': 'ok'}
            except Exception as exc:
                report.update(passed=False, session_cleanup={'status': 'error', 'message': str(exc)})
        else:
            report['session_cleanup'] = {'status': 'not_created'}
        write_json(args.output_dir/'result.json', report)
    print(json.dumps({key: report.get(key) for key in ('passed', 'task_id', 'fixture_manifest', 'error')}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
