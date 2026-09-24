"""Explicit Toast readiness guard without widening ordinary package scope."""
from copy import deepcopy
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker, CheckConfigError

PACKAGE = 'com.google.android.apps.translate'
ACTIVITY = PACKAGE + '/' + PACKAGE + '.TranslateActivity'
_UNSET = object()


def config(option=_UNSET, version=11):
    rule = {'package': PACKAGE, 'activity': ACTIVITY, 'conditions': [
        {'name': 'home_control', 'equals': {'resource-id': PACKAGE + ':id/enter_text_label',
         'text': 'Translate text'}, 'exactly': 1}]}
    if option is not _UNSET:
        rule['require_no_toasts'] = option
    return {'version': version, 'checks': {'ready': rule}}


def evidence(*toasts, activity=ACTIVITY):
    root = ET.Element('hierarchy')
    ET.SubElement(root, 'node', {'package': PACKAGE, 'class': 'android.widget.TextView',
        'resource-id': PACKAGE + ':id/enter_text_label', 'text': 'Translate text', 'displayed': 'true'})
    for values in toasts:
        ET.SubElement(root, 'node', {'class': 'android.widget.Toast', 'text': 'Google Play services error', **values})
    return {'xml': ET.tostring(root, encoding='unicode'), 'activity': [activity]}


class ToastReadinessTests(unittest.TestCase):
    def test_visible_toasts_from_missing_foreign_or_app_package_are_blocked(self):
        checker = Checker(config(True))
        for values in ({}, {'package': 'com.android.settings'}, {'package': PACKAGE},
                       {'package': 'com.google.android.gms', 'displayed': 'true'},
                       {'package': 'com.android.systemui', 'enabled': 'false'}):
            with self.subTest(values=values):
                result = checker.check('ready', evidence(values))
                self.assertEqual(result['status'], 'false')
                self.assertEqual(result['conditions'][-1],
                    {'name': 'no_visible_toasts', 'status': 'false', 'matches': 1})
        result = checker.check('ready', evidence({}, {'package': 'com.android.settings'}))
        self.assertEqual(result['conditions'][-1]['matches'], 2)

    def test_explicitly_hidden_toast_does_not_block_but_missing_displayed_does(self):
        checker = Checker(config(True))
        for state in (evidence(), evidence({'displayed': 'false'})):
            self.assertEqual(checker.check('ready', state), {'status': 'true', 'conditions': [
                {'name': 'home_control', 'status': 'true', 'matches': 1},
                {'name': 'no_visible_toasts', 'status': 'true', 'matches': 0}]})
        self.assertEqual(checker.check('ready', evidence({}))['status'], 'false')

    def test_same_error_text_in_regular_textview_is_not_a_toast(self):
        state = evidence({'class': 'android.widget.TextView', 'package': 'com.android.settings'})
        self.assertEqual(Checker(config(True)).check('ready', state)['status'], 'true')

    def test_disabled_or_unspecified_option_preserves_exact_old_output(self):
        state = evidence({}, {'package': 'com.android.settings', 'displayed': 'true'})
        old = Checker(config(version=10)).check('ready', state)
        self.assertEqual(old, {'status': 'true', 'conditions': [
            {'name': 'home_control', 'status': 'true', 'matches': 1}]})
        self.assertEqual(Checker(config()).check('ready', state), old)
        self.assertEqual(Checker(config(False)).check('ready', state), old)

    def test_ordinary_predicates_still_cannot_match_foreign_or_unowned_nodes(self):
        for option in (_UNSET, False, True):
            data = config(option)
            data['checks']['ready']['conditions'].append({
                'name': 'old_package_scoped_no_toast', 'equals': {'class': 'android.widget.Toast'}, 'exactly': 0})
            result = Checker(data).check('ready', evidence({}, {'package': 'com.android.settings'}))
            self.assertEqual(result['conditions'][1],
                             {'name': 'old_package_scoped_no_toast', 'status': 'true', 'matches': 0})
            self.assertEqual(result['status'], 'false' if option is True else 'true')
        root = ET.fromstring(evidence()['xml'])
        root[0].set('package', 'com.android.settings')
        ET.SubElement(root, 'node', {'package': PACKAGE, 'text': 'Some unrelated app node'})
        result = Checker(config(True)).check('ready', {'xml': ET.tostring(root, encoding='unicode'), 'activity': [ACTIVITY]})
        self.assertEqual(result['conditions'][0]['matches'], 0)
        self.assertEqual(result['status'], 'false')

    def test_wrong_activity_or_missing_app_package_is_not_overridden_by_toast_guard(self):
        for with_toast in (False, True):
            state = evidence({}) if with_toast else evidence()
            state['activity'] = ['com.android.settings/.Settings']
            self.assertEqual(Checker(config(True)).check('ready', state),
                {'status': 'false', 'reason': 'foreground_activity_or_package_mismatch'})
            state = evidence({}) if with_toast else evidence()
            state['xml'] = state['xml'].replace('package="' + PACKAGE + '"', 'package="com.android.settings"')
            self.assertEqual(Checker(config(True)).check('ready', state),
                {'status': 'false', 'reason': 'foreground_activity_or_package_mismatch'})

    def test_option_requires_version_eleven_and_real_boolean(self):
        for version in range(1, 11):
            for option in (True, False):
                with self.subTest(version=version, option=option), self.assertRaises(CheckConfigError):
                    Checker(config(option, version=version))
        for option in (None, 0, 1, 'true', 'false', [], {}):
            with self.subTest(option=option), self.assertRaises(CheckConfigError):
                Checker(config(option))
        Checker(config(True)); Checker(config(False))

    def test_private_rules_require_referenced_ui_instead_of_direct_toast_option(self):
        data = config(True)
        private = {'source': 'android_translate', 'package': PACKAGE, 'task_id': 2109,
                   'kind': 'initial', 'ui_check': 'ready'}
        data['checks']['private_initial'] = private
        Checker(data)
        for option in (True, False):
            invalid = deepcopy(data)
            invalid['checks']['private_initial']['require_no_toasts'] = option
            with self.assertRaisesRegex(CheckConfigError, 'referenced UI rule'):
                Checker(invalid)

    def test_actual_gms_toast_frame_no_longer_passes_home_readiness(self):
        fixture = Path(__file__).parents[1] / 'apps/translate/fixtures/round2-home-service-toast.xml'
        state = {'xml': fixture.read_text(), 'activity': [ACTIVITY]}
        self.assertEqual(Checker(config()).check('ready', state)['status'], 'true')
        result = Checker(config(True)).check('ready', state)
        self.assertEqual(result['status'], 'false')
        self.assertEqual(result['conditions'][-1],
                         {'name': 'no_visible_toasts', 'status': 'false', 'matches': 1})
        state['activity'] = ['com.android.settings/.Settings']
        self.assertEqual(Checker(config(True)).check('ready', state)['reason'],
                         'foreground_activity_or_package_mismatch')


if __name__ == '__main__':
    unittest.main()
