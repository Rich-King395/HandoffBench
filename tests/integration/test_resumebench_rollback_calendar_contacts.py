"""Recorded UI guards and synthetic counterexamples for unsaved progress rollback.

No device/API calls. The fragment is tested before registration; once registered,
current deployed rules are used so later calibration changes remain covered.
"""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET
import yaml

from resumebench.evaluation.checks import Checker
from resumebench.core.config import load_suite
from scripts.calendar import prepare_calendar_2006 as calendar
from scripts.contacts import prepare_contacts_2004 as contacts
from tests.apps.calendar.test_resumebench_calendar_reschedule_preparation import inventory
from tests.apps.contacts.test_resumebench_contacts_edit_preparation import editor, recorded as contact_recorded
from tests.apps.contacts.test_resumebench_contacts_provider import synthetic_snapshot

ROOT = PROJECT_ROOT
SCENARIOS = ('calendar_2006_discard_reschedule', 'contacts_2004_discard_update')


def recorded(app, name):
    p = ROOT / 'tests/fixtures' / app / name
    state = json.loads(p.with_suffix('.json').read_text())
    state['xml'] = p.with_suffix('.xml').read_text()
    return state


def mutate(state, fn):
    state = deepcopy(state)
    root = ET.fromstring(state['xml'])
    fn(root)
    state['xml'] = ET.tostring(root, encoding='unicode')
    state['fixture_scope'] = 'synthetic_counterexample_of_recorded_ui'
    return state


def configured():
    deployed = yaml.safe_load((ROOT / 'resumebench/configs/scenarios.yaml').read_text())
    scenarios = {value['id']: value for value in deployed['scenarios']}
    # Registered regression tests must not depend on experimental artifacts.
    selected = [scenarios[sid] for sid in SCENARIOS]
    doc = {'scenarios': selected, 'entries': {
        scenario['entry_id']: deployed['entries'][scenario['entry_id']] for scenario in selected}}
    for name in ('checks', 'flows', 'locators'):
        document = yaml.safe_load((ROOT / 'resumebench/configs' / (name + '.yaml')).read_text())
        doc[name] = document[name]
        if name == 'checks':
            doc['checks_version'] = document['version']
    doc['flows'] = {scenario['flow_id']: doc['flows'][scenario['flow_id']] for scenario in selected}
    return deepcopy(doc)


class RollbackGuardTests(unittest.TestCase):
    def setUp(self):
        self.fragment = configured()
        self.checker = Checker({'version': self.fragment.get('checks_version', 6),
                                'checks': self.fragment['checks']})

    def assert_check(self, name, state, expected='true'):
        self.assertEqual(self.checker.check(name, state)['status'], expected)

    def test_merged_suite_preserves_old_scenarios_and_accepts_both_new_ones(self):
        documents = {name: yaml.safe_load((ROOT / 'resumebench/configs' / name).read_text())
                     for name in ('tasks.json', 'checks.yaml', 'locators.yaml', 'flows.yaml', 'scenarios.yaml')}
        for key in ('checks', 'flows', 'locators'):
            documents[key + '.yaml'][key].update(self.fragment[key])
        scenarios = documents['scenarios.yaml']
        scenarios['entries'].update(self.fragment['entries'])
        scenarios['scenarios'] = [v for v in scenarios['scenarios'] if v['id'] not in SCENARIOS] + self.fragment['scenarios']
        old_ids = {v['id'] for v in scenarios['scenarios']}
        self.assertTrue({'contacts_2004_fill_email', 'calendar_2006_set_start'}.issubset(old_ids))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            for name, document in documents.items():
                (path / name).write_text(json.dumps(document))
            for name in ('instances.json', 'suite_bindings.json'):
                source = ROOT / 'resumebench/configs' / name
                if source.is_file():
                    (path / name).write_bytes(source.read_bytes())
            for sid in SCENARIOS:
                suite = load_suite(path / 'tasks.json', mode='takeover', scenario_id=sid)
                self.assertEqual(suite['flow']['max_transitions'], 4 if sid.startswith('calendar') else 3)
                self.assertEqual(suite['scenario']['prefix_max_decisions'], 20)
                self.assertEqual(suite['scenario']['resume_max_decisions'], 20)
                for state in suite['flow']['states'].values():
                    self.assertEqual(suite['checks'].required_evidence([state['check']]), set())

    def test_calendar_requires_actual_visible_start_progress(self):
        self.assert_check('calendar_2006_rollback_entry', recorded('calendar_2006', 'handoff'))
        self.assert_check('calendar_2006_rollback_entry', recorded('calendar_2006', 'entry'), 'false')
        original = recorded('calendar_2006', 'handoff')
        for end, expected in [('4:00 PM', 'true'), ('3:30 PM', 'true'), ('10:30 AM', 'false'), ('9:00 PM', 'false')]:
            changed = mutate(original, lambda root: next(n for n in root.iter()
                if n.get('content-desc', '').startswith('End time:')).set('content-desc', 'End time: ' + end))
            self.assert_check('calendar_2006_rollback_entry', changed, expected)

    def test_calendar_cannot_discard_other_title_description_date_or_location(self):
        cases = [('text', 'ResumeBench planning meeting', 'Another event'),
                 ('text', 'Bring the planning checklist.', 'Personal notes'),
                 ('content-desc', 'Start date: Mon, Sep 21, 2026', 'Start date: Tue, Sep 22, 2026'),
                 ('text', 'Add location', 'Private location')]
        for attr, old, new in cases:
            changed = mutate(recorded('calendar_2006', 'handoff'), lambda root: next(
                n for n in root.iter() if n.get(attr) == old).set(attr, new))
            self.assert_check('calendar_2006_rollback_entry', changed, 'false')

    def test_calendar_confirm_and_original_detail_are_real_recorded_evidence(self):
        self.assert_check('calendar_2006_rollback_confirm', recorded('calendar_2006', 'discard_existing_dialog'))
        self.assert_check('calendar_2006_rollback_handoff', recorded('calendar_2006', 'saved_detail'))
        self.assert_check('calendar_2006_rollback_handoff', recorded('calendar_2006', 'handoff'), 'false')
        wrong = mutate(recorded('calendar_2006', 'saved_detail'), lambda root: next(n for n in root.iter()
            if n.get('resource-id') == calendar.PREFIX + 'time').set('content-desc', 'Monday, September 21, 3:00 PM – 4:00 PM'))
        self.assert_check('calendar_2006_rollback_handoff', wrong, 'false')

    def test_current_device_discard_returns_to_schedule_before_original_detail(self):
        for check, name in [('entry', 'calendar_unsaved'), ('confirm', 'calendar_confirm'),
                            ('original_schedule', 'calendar_original_schedule')]:
            state = recorded('rollback_calendar_contacts', name)
            self.assert_check('calendar_2006_rollback_' + check, state)
        state = recorded('rollback_calendar_contacts', 'calendar_original_schedule')
        self.assert_check('calendar_2006_rollback_handoff', state, 'false')
        self.assert_check('calendar_2006_rollback_entry', state, 'false')
        self.assert_check('calendar_2006_rollback_handoff',
                          recorded('rollback_calendar_contacts', 'calendar_original_detail'))

    def test_calendar_new_event_confirmation_never_substitutes_for_discard_changes(self):
        bad = mutate(recorded('calendar_2006', 'discard_existing_dialog'), lambda root: next(n for n in root.iter()
            if n.get('resource-id') == 'android:id/message').set('text', 'Discard this event?'))
        self.assert_check('calendar_2006_rollback_confirm', bad, 'false')

    def test_calendar_added_attendee_or_editable_field_is_not_discardable(self):
        for attrs in ({'text': 'private@example.com'}, {'content-desc': 'Remove private attendee'},
                      {'class': 'android.widget.EditText', 'text': 'Private note'}):
            def change(root):
                parent = next(n for n in root.iter() if n.get('content-desc') == 'Add people')
                ET.SubElement(parent, 'node', {'package': calendar.PACKAGE, **attrs})
            self.assert_check('calendar_2006_rollback_entry',
                              mutate(recorded('calendar_2006', 'handoff'), change), 'false')

    def test_contacts_requires_new_phone_but_accepts_old_or_new_email(self):
        for email in (contacts.OLD_EMAIL, contacts.NEW_EMAIL):
            self.assert_check('contacts_2004_rollback_entry', editor(contacts.NEW_PHONE, email))
        self.assert_check('contacts_2004_rollback_entry', editor(), 'false')
        self.assert_check('contacts_2004_rollback_entry', editor(contacts.NEW_PHONE, 'other@example.com'), 'false')
        self.assert_check('contacts_2004_rollback_entry', editor('2025550199', contacts.OLD_EMAIL), 'false')

    def test_contacts_current_scrollable_editor_has_a_known_accessible_six_field_inventory(self):
        state = recorded('rollback_calendar_contacts', 'contacts_unsaved_ready')
        for name in ('entry', 'ready'):
            self.assert_check('contacts_2004_rollback_' + name, state)
        root = ET.fromstring(state['xml'])
        scroller = next(n for n in root.iter() if n.get('resource-id') == contacts.PREFIX + 'contact_editor_scroller')
        self.assertEqual(scroller.get('scrollable'), 'true')
        self.assertEqual(len([n for n in root.iter() if n.get('class') == 'android.widget.EditText']), 6)

    def test_contacts_current_discard_returns_to_original_saved_details(self):
        for check, name in [('entry', 'contacts_unsaved'), ('confirm', 'contacts_confirm'),
                            ('handoff', 'contacts_original_detail')]:
            self.assert_check('contacts_2004_rollback_' + check,
                              recorded('rollback_calendar_contacts', name))
        self.assert_check('contacts_2004_rollback_handoff',
                          recorded('rollback_calendar_contacts', 'contacts_unsaved'), 'false')

    def test_contacts_unknown_accessible_field_or_modified_placeholder_blocks_discard(self):
        state = recorded('rollback_calendar_contacts', 'contacts_unsaved_ready')
        for attrs in ({'class': 'android.widget.EditText', 'hint': 'Notes', 'text': 'Private draft',
                       'showing-hint': 'false', 'displayed': 'true'},
                      {'class': 'android.widget.EditText', 'hint': 'Company', 'text': 'Company',
                       'showing-hint': 'true', 'displayed': 'true'}):
            bad = mutate(state, lambda root: root.append(ET.Element('node', {'package': contacts.PACKAGE, **attrs})))
            self.assert_check('contacts_2004_rollback_ready', bad, 'false')
        for hint in ('Phone', 'Email'):
            bad = mutate(state, lambda root: next(n for n in root.iter() if n.get('hint') == hint
                and n.get('showing-hint') == 'true').set('hint', 'Notes'))
            self.assert_check('contacts_2004_rollback_ready', bad, 'false')

    def test_contacts_rejects_duplicate_phone_and_wrong_field_type(self):
        state = editor(contacts.NEW_PHONE)
        duplicate = mutate(state, lambda root: root.append(deepcopy(next(n for n in root.iter()
            if n.get('hint') == 'Phone' and n.get('showing-hint') == 'false'))))
        self.assert_check('contacts_2004_rollback_entry', duplicate, 'false')
        wrong_type = mutate(state, lambda root: next(n for n in root.iter()
            if n.get('resource-id') == 'android:id/text1' and n.get('text') == 'Mobile').set('text', 'Home'))
        self.assert_check('contacts_2004_rollback_entry', wrong_type, 'false')

    def test_contacts_handoff_requires_original_saved_fields(self):
        state = contact_recorded('detail')
        self.assert_check('contacts_2004_rollback_handoff', state)
        self.assert_check('contacts_2004_rollback_handoff', editor(contacts.NEW_PHONE), 'false')
        changed = mutate(state, lambda root: next(n for n in root.iter()
            if n.get('text') == 'alex.old@example.com').set('text', 'alex.new@example.com'))
        self.assert_check('contacts_2004_rollback_handoff', changed, 'false')

    def test_contacts_confirmation_requires_the_recorded_discard_prompt_and_button(self):
        state = recorded('contacts_2004', 'discard_existing_dialog')
        self.assert_check('contacts_2004_rollback_confirm', state)
        for resource, text in [('android:id/message', 'Delete this contact?'),
                               ('android:id/button1', 'DELETE')]:
            changed = mutate(state, lambda root: next(n for n in root.iter()
                if n.get('resource-id') == resource).set('text', text))
            self.assert_check('contacts_2004_rollback_confirm', changed, 'false')

    def test_every_flow_requires_confirmation_and_saved_original_handoff(self):
        for name, flow in self.fragment['flows'].items():
            self.assertEqual(flow['states']['ready']['next'], 'confirm')
            if name.startswith('calendar'):
                self.assertEqual(flow['states']['confirm']['next'], 'original_schedule')
                self.assertEqual(flow['states']['original_schedule']['next'], 'handoff')
            else:
                self.assertEqual(flow['states']['confirm']['next'], 'handoff')
            self.assertTrue(flow['states']['handoff']['terminal'])
            self.assertEqual(flow['states']['handoff']['check'], flow['after_check'])
            self.assertEqual([s['action']['op'] for s in flow['states'].values() if 'action' in s],
                             ['hide_keyboard', 'click', 'click'] + (['click'] if name.startswith('calendar') else []))


class RollbackPreparationTests(unittest.TestCase):
    def test_calendar_preparation_uses_four_visible_picker_controls_and_no_save(self):
        with tempfile.TemporaryDirectory() as path:
            device, provider, report = Mock(), Mock(), {}
            helper = calendar.CalendarReschedulePreparer(device, provider, Mock(), Path(path), report)
            helper.act = Mock()
            helper.wait_check = Mock(side_effect=[{}, {}, {}, recorded('calendar_2006', 'handoff')])
            helper.prepare_rollback_entry(recorded('calendar_2006', 'entry'))
            self.assertEqual(report['rollback_entry_editor']['time_state'], 'partial')
            targets = [call.args[0]['target']['value'] for call in helper.act.call_args_list]
            self.assertEqual(targets, ['Start time: 10:00 AM', 'android:id/pm_label', '3', 'android:id/button1'])
            provider.inventory.assert_not_called()
            provider.seed_test_event.assert_not_called()

    def test_calendar_preparation_refuses_wrong_initial_editor_before_touch(self):
        with tempfile.TemporaryDirectory() as path:
            helper = calendar.CalendarReschedulePreparer(Mock(), Mock(), Mock(), Path(path), {})
            helper.act = Mock()
            with self.assertRaises(calendar.PreparationError):
                helper.prepare_rollback_entry(recorded('calendar_2006', 'handoff'))
            helper.act.assert_not_called()

    def contact_helper(self, path, changed_provider=False):
        initial = contacts.inspect_provider(synthetic_snapshot())
        helper = contacts.ContactsEditPreparer(Mock(), Mock(), Path(path), {}, Mock())
        helper.provider = Mock(side_effect=[initial, initial,
            contacts.inspect_provider(synthetic_snapshot({**contacts.CONTACT, 'phone': contacts.NEW_PHONE}))
            if changed_provider else initial])
        helper.capture = Mock(return_value=contact_recorded('home'))
        helper.verify_navigation = Mock()
        helper.wait = Mock(return_value=contact_recorded('home'))
        helper.open_editor = Mock(return_value=editor())
        helper.input_field = Mock(return_value=editor(contacts.NEW_PHONE))
        return helper

    def test_contacts_rollback_entry_does_not_save_and_verifies_persisted_values(self):
        with tempfile.TemporaryDirectory() as path:
            helper = self.contact_helper(path)
            helper.run('rollback_entry')
            helper.input_field.assert_called_once_with('Phone', contacts.NEW_PHONE)
            self.assertEqual(helper.report['rollback_entry_editor']['phone'], contacts.NEW_PHONE)
            self.assertEqual(helper.report['final_provider_fixture']['contact'], contacts.CONTACT)
            self.assertEqual(helper.report['final_check'], 'contacts_2004_rollback_entry')
            self.assertEqual(helper.provider.call_args_list[-1].args, ('rollback_entry_unsaved',))
            helper.device.execute_control.assert_not_called()

    def test_contacts_provider_changes_after_unsaved_input_are_rejected(self):
        with tempfile.TemporaryDirectory() as path:
            helper = self.contact_helper(path, changed_provider=True)
            with self.assertRaisesRegex(contacts.PreparationError, 'persisted original contact'):
                helper.run('rollback_entry')

    def test_contacts_wrong_resulting_phone_refuses_rollback_entry(self):
        with tempfile.TemporaryDirectory() as path:
            helper = self.contact_helper(path)
            helper.input_field.return_value = editor()
            with self.assertRaisesRegex(contacts.PreparationError, 'unsaved new phone'):
                helper.run('rollback_entry')


if __name__ == '__main__':
    unittest.main()
