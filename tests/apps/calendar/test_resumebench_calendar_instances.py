"""Synthetic instance contracts, date isolation, identity and wrong-target checks.

Recorded 2010 structures are transformed only for offline assertions. Separate
2048 schedule recordings cover the measured post-save viewport change; every
registered source-2010 instance reuses these structures for offline assertions. Neither
fixture collection counts as full task acceptance or a model result.
"""
from copy import deepcopy
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
import yaml

from tests.paths import PROJECT_ROOT as ROOT
from resumebench.core.instances import instances_for_source
from scripts.calendar.instance_contract import validate_record, contract_for_date, read_device_contract
from scripts.calendar.instance_config import build, reference_plan
from scripts.calendar.calendar_delete_fixture import fixture_manifest, validate_manifest, assert_delete_fixture, FixtureError
from resumebench.evaluation.apps.calendar_instance_date import (
    DECLARATION, freeze_calendar_fixture_date, resolve_instance_calendar_rule, validate_device_date_rule)
from resumebench.evaluation.apps.calendar_transition_checks import evaluate_calendar_transition
from tests.apps.calendar.test_resumebench_calendar_ui_time import captured


def instance_ids():
    return tuple(row["task_id"] for row in instances_for_source(2010))


def record(task_id=2048):
    return next(row for row in json.loads((ROOT / 'resumebench/configs/instances.json').read_text())['instances']
                if row['task_id'] == task_id)


def fixture_contract(task_id=2048, local_date='2026-09-20'):
    contract=contract_for_date(record(task_id),local_date)
    epoch=int(datetime.fromisoformat(local_date+'T12:00:00').replace(tzinfo=ZoneInfo('Asia/Shanghai')).timestamp())
    contract['clock']={'source':'android_device_clock','device':'emulator-fixture','timezone':'Asia/Shanghai',
                       'before_epoch_seconds':epoch,'after_epoch_seconds':epoch+2,'local_date':local_date}
    return contract


def provider(contract, aliases=('A', 'B'), note=None):
    result = json.loads((ROOT / 'tests/fixtures/calendar_2010/provider_initial.json').read_text())
    templates = deepcopy(result['events'])
    rows = []
    for index, alias in enumerate(('A', 'B')):
        if alias not in aliases:
            continue
        spec = contract['events'][alias]
        row = templates[index]
        row.update(title=spec['title'], dtstart=spec['start_ms'], dtend=spec['end_ms'],
                   description=note if alias == 'B' else None)
        rows.append(row)
    result.update(events=rows, event_count=len(rows))
    return result


def frozen_state(before='2026-09-20T04:00:00'):
    state = captured(before)
    state['calendar_fixture_date'] = freeze_calendar_fixture_date(state)
    return state


def schedule_state(stage, task_id=2048):
    """Recorded public XML with an explicit synthetic offline clock binding."""
    xml=(ROOT/'tests/fixtures/calendar_instances_schedule'/f'{stage}.xml').read_text()
    original, selected = record(2048)['parameters'], record(task_id)['parameters']
    for alias in ('A', 'B'):
        xml=xml.replace(original['events'][alias]['title'],selected['events'][alias]['title'])
    xml=xml.replace(original['note'], selected['note'])
    state=captured()
    state.update(xml=xml, width=1080, height=2400,
                 activity=['com.google.android.calendar/com.google.android.calendar.AllInOneCalendarActivity'])
    state['calendar_device_time']['xml_sha256']=hashlib.sha256(xml.encode()).hexdigest()
    state['calendar_fixture_date']=freeze_calendar_fixture_date(state)
    return state


class CalendarInstanceDateTests(unittest.TestCase):
    def test_clock_freeze_is_device_local_and_does_not_read_host_date(self):
        state = frozen_state('2026-09-19T16:01:00')
        self.assertEqual(state['calendar_fixture_date']['date'], '2026-09-20')
        state['calendar_device_time']['before']['epoch_seconds'] += 86400
        self.assertEqual(state['calendar_fixture_date']['date'], '2026-09-20')

    def test_freeze_rejects_stale_xml_other_device_and_midnight_crossing(self):
        for mutation in (lambda s: s.update(xml=s['xml']+' '),
                         lambda s: s['calendar_device_time'].update(serial='other')):
            state = captured();mutation(state)
            with self.assertRaises(ValueError): freeze_calendar_fixture_date(state)
        with self.assertRaises(ValueError):
            freeze_calendar_fixture_date(captured('2026-09-20T15:59:59','2026-09-20T16:00:01'))

    def test_resolver_requires_device_evidence_and_keeps_static_rule_immutable(self):
        spec = contract_for_date(record(), '2026-09-21')
        rule = {'source': 'android_calendar', 'package': 'com.google.android.calendar',
                'calendar_device_date': DECLARATION, 'events': spec['events']}
        before = deepcopy(rule)
        state = frozen_state()
        resolved = resolve_instance_calendar_rule(rule, state)
        self.assertEqual(rule,before)
        self.assertEqual(resolved['events']['A']['start_ms'],spec['events']['A']['start_ms']-86400000)
        self.assertNotIn('calendar_device_date', resolved)
        with self.assertRaises(ValueError): resolve_instance_calendar_rule(rule, {})
        state['serial'] = 'another-device'
        with self.assertRaises(ValueError): resolve_instance_calendar_rule(rule, state)

    def test_resolver_rejects_tampered_frozen_date_and_bad_reference(self):
        rule = {'package': 'com.google.android.calendar', 'calendar_device_date': DECLARATION}
        state=frozen_state();state['calendar_fixture_date']['date']='2026-09-21'
        with self.assertRaises(ValueError): resolve_instance_calendar_rule(rule,state)
        for mutation in ({'source':'host_today'}, {'timezone':'UTC'}, {'reference_date':'2026-09-20'}):
            with self.assertRaises(ValueError): validate_device_date_rule({**rule,'calendar_device_date':{**DECLARATION,**mutation}})

    def test_editor_and_saved_detail_share_frozen_day_even_after_midnight(self):
        state=frozen_state()
        rule={'package':'com.google.android.calendar','calendar_device_date':DECLARATION,
              'calendar_saved_time':{'date':'2026-09-21','start':'2:00 PM','end':'2:30 PM','timezone':'Asia/Shanghai'},
              'conditions':[{'equals':{'content-desc':'Start date: Mon, Sep 21, 2026'},
                             'descendants':[{'equals':{'content-desc':'End date: Mon, Sep 21, 2026'}}]}]}
        state['calendar_device_time']=captured('2026-09-22T04:00:00')['calendar_device_time']
        result=resolve_instance_calendar_rule(rule,state)
        self.assertEqual(result['calendar_saved_time']['date'],'2026-09-20')
        self.assertEqual(result['conditions'][0]['equals']['content-desc'],'Start date: Sun, Sep 20, 2026')
        self.assertEqual(result['conditions'][0]['descendants'][0]['equals']['content-desc'],'End date: Sun, Sep 20, 2026')

    def test_today_label_requires_matching_observed_date_and_full_clock_binding(self):
        from resumebench.evaluation.apps.calendar_ui_time import saved_time_matches
        spec={'date':'2026-09-20','start':'10:00 AM','end':'10:30 AM','timezone':'Asia/Shanghai'}
        label='Today, 10:00 AM – 10:30 AM'
        self.assertTrue(saved_time_matches(label,captured(),spec))
        self.assertFalse(saved_time_matches(label,captured(),{**spec,'date':'2026-09-21'}))
        with self.assertRaises(ValueError):saved_time_matches(label,{},spec)

    def test_legacy_rules_do_not_require_instance_clock(self):
        rule={'calendar_saved_time':{'date':'2026-09-21'}}
        self.assertIs(resolve_instance_calendar_rule(rule,{}),rule)


class CalendarInstanceFixtureTests(unittest.TestCase):
    def test_prepare_reads_device_clock_before_generating_two_events(self):
        selected=record(); reader=Mock(device='emulator-fixture')
        epoch=int(datetime(2026,9,20,12,tzinfo=ZoneInfo('Asia/Shanghai')).timestamp())
        reader.shell.side_effect=['Asia/Shanghai\n',str(epoch),str(epoch+2)]
        contract=read_device_contract(reader,selected)
        self.assertEqual(contract['local_date'],'2026-09-20')
        self.assertEqual(contract['events']['A']['title'], selected['parameters']['events']['A']['title'])
        self.assertEqual(contract['events']['A']['start_ms'],1789869600000)
        self.assertEqual(reader.shell.call_count,3)
        self.assertEqual(contract['clock']['device'],'emulator-fixture')

    def test_instance_manifest_preserves_true_task_date_original_ids(self):
        for task_id in instance_ids():
            contract=fixture_contract(task_id)
            manifest=fixture_manifest(provider(contract),device='emulator-fixture',contract=contract)
            self.assertEqual(manifest['task_id'],task_id)
            self.assertEqual(manifest['fixture_date'],'2026-09-20')
            _,bound=validate_manifest(manifest,serial='emulator-fixture',contract=contract)
            self.assertEqual({alias:r['_id'] for alias,r in bound.items()},{'A':10,'B':11})
            others=[contract_for_date(record(other),'2026-09-20')
                    for other in instance_ids() if other != task_id]
            others.append(contract_for_date(record(task_id),'2026-09-21'))
            for other in others:
                with self.subTest(task_id=task_id,other_task=other['task_id'],date=other['local_date']):
                    with self.assertRaises(FixtureError):
                        validate_manifest(manifest,serial='emulator-fixture',contract=other)

    def test_unknown_existing_data_or_recreated_protected_identity_cannot_be_reset(self):
        contract=fixture_contract();initial=provider(contract)
        with self.assertRaises(FixtureError):assert_delete_fixture(initial,contract=contract)
        manifest=fixture_manifest(initial,device='emulator-fixture',contract=contract)
        final=provider(contract,('B',),contract['note'])
        self.assertEqual(set(assert_delete_fixture(final,manifest,contract=contract)[1]),{'B'})
        final['events'][0]['_id']=999
        with self.assertRaises(FixtureError):assert_delete_fixture(final,manifest,contract=contract)

    def test_invalid_date_policy_and_instance_identity_are_rejected(self):
        original=record()
        for patch in ({'task_id':2010},{'app':'other.app'},{'source_task_id':2003}):
            with self.assertRaises(ValueError):validate_record({**original,**patch})
        modified=deepcopy(original);modified['parameters']['date']['source']='host_clock'
        with self.assertRaises(ValueError):validate_record(modified)


class CalendarInstanceFragmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base={name:json.loads((ROOT/'resumebench/configs'/f'{name}.json').read_text()) if name=='tasks'
              else yaml.safe_load((ROOT/'resumebench/configs'/f'{name}.yaml').read_text())
              for name in ('tasks','checks','flows','locators','scenarios','recipes')}
        cls.fragment=build(base,[record(task_id) for task_id in instance_ids()])
        cls.base=base

    def rule(self,task_id,kind,state):
        return resolve_instance_calendar_rule(self.fragment['checks'][f'calendar_{task_id}_{kind}'],state)

    def test_all_instances_initial_goal_false_and_correct_delete_true(self):
        for task_id in instance_ids():
            state=frozen_state();contract=contract_for_date(record(task_id),'2026-09-20')
            initial=provider(contract)
            state.update(calendar_provider=initial,initial_calendar_provider=deepcopy(initial))
            self.assertEqual(evaluate_calendar_transition(self.rule(task_id,'home',state),state)['status'],'true')
            self.assertEqual(evaluate_calendar_transition(self.rule(task_id,'goal',state),state)['status'],'false')
            state['calendar_provider']=provider(contract,('B',))
            self.assertEqual(evaluate_calendar_transition(self.rule(task_id,'goal',state),state)['status'],'true')

    def test_user_note_requires_valid_effect_and_survives_original_identity(self):
        for task_id in instance_ids():
            selected=record(task_id);state=frozen_state();contract=contract_for_date(selected,'2026-09-20')
            state.update(calendar_provider=provider(contract,('B',),contract['note']),initial_calendar_provider=provider(contract))
            rule=self.rule(task_id,'goal',state)
            self.assertEqual(evaluate_calendar_transition(rule,state)['status'],'false')
            state['active_user_effects']={selected['parameters']['effect_id']:{'source':'android_calendar','target':'B','field':'description','value':contract['note']}}
            self.assertEqual(evaluate_calendar_transition(rule,state)['status'],'true')
            for field,value in (('_id',999),('title',contract['events']['A']['title']),('description',None),('dtstart',0)):
                changed=deepcopy(state);changed['calendar_provider']['events'][0][field]=value
                self.assertEqual(evaluate_calendar_transition(rule,changed)['status'],'false')
            state['calendar_provider']=provider(contract,('A',))
            self.assertEqual(evaluate_calendar_transition(rule,state)['status'],'false')

    def test_wrong_expected_day_is_false_even_when_rows_are_self_consistent(self):
        state=frozen_state();contract=contract_for_date(record(),'2026-09-21')
        state.update(calendar_provider=provider(contract),initial_calendar_provider=provider(contract))
        self.assertEqual(evaluate_calendar_transition(self.rule(2048,'home',state),state)['status'],'false')
        with self.assertRaises(ValueError):evaluate_calendar_transition(self.rule(2048,'goal',state),state)

    def test_checker_resolves_recorded_ui_structure_and_provider_dates_together(self):
        from resumebench.evaluation.checks import Checker
        checker=Checker({'version':9,'checks':self.fragment['checks']})
        old={'A':'ResumeBench cancelled briefing','B':'ResumeBench review checkpoint'}
        stages={'baseline':'home_ui','entry':'entry','B_detail':'B_detail','B_editor':'B_editor',
                'B_ready':'B_ready','B_note_filled':'B_note_filled','B_ready_to_save':'B_ready_to_save',
                'saved_schedule':'home_ui','handoff':'handoff'}
        for task_id in instance_ids():
            contract=fixture_contract(task_id)
            for filename,suffix in stages.items():
                folder=ROOT/'tests/fixtures/calendar_2010'
                state=json.loads((folder/f'{filename}.json').read_text())
                xml=(folder/f'{filename}.xml').read_text()
                for alias,title in old.items():xml=xml.replace(title,contract['events'][alias]['title'])
                xml=xml.replace('Bring the review checklist.',contract['note'])
                xml=xml.replace('Mon, Sep 21, 2026','Sun, Sep 20, 2026')
                xml=xml.replace('Monday, September 21,','Sunday, September 20,')
                state.update(xml=xml,serial='emulator-fixture',directory='/synthetic/calendar/'+filename)
                clock=captured()['calendar_device_time']
                clock.update(serial=state['serial'],directory=state['directory'],xml_sha256=hashlib.sha256(xml.encode()).hexdigest())
                state['calendar_device_time']=clock
                state['calendar_fixture_date']=freeze_calendar_fixture_date(state)
                with self.subTest(task_id=task_id,stage=filename):
                    self.assertEqual(checker.check(f'calendar_{task_id}_{suffix}',state)['status'],'true')
                if filename=='baseline':
                    state.update(calendar_provider=provider(contract),initial_calendar_provider=provider(contract))
                    self.assertEqual(checker.check(f'calendar_{task_id}_home',state)['status'],'true')
                    self.assertEqual(checker.check(f'calendar_{task_id}_goal',state)['status'],'false')
                    state.pop('calendar_fixture_date')
                    self.assertEqual(checker.check(f'calendar_{task_id}_home',state)['status'],'error')

    def test_reference_plans_are_public_and_within_twenty_decisions(self):
        for task_id in instance_ids():
            for mode,count in (('no_takeover',5),('takeover',8)):
                plan=reference_plan(record(task_id),mode)
                saved=json.loads((ROOT/'scripts/calendar/reference'/f'{task_id}-{mode}.json').read_text())
                self.assertEqual(plan,saved);self.assertEqual(len(plan['steps']),count)
                text=json.dumps(plan)
                self.assertNotIn('calendar_provider',text);self.assertNotIn('dtstart',text)
                self.assertNotIn('bounds',text)

    def test_post_save_viewport_rule_does_not_relax_initial_state_or_other_flow_states(self):
        from resumebench.evaluation.checks import Checker
        checker=Checker({'version':9,'checks':self.fragment['checks']})
        for task_id in instance_ids():
            prefix=f'calendar_{task_id}_'
            state=schedule_state('before',task_id)
            contract=fixture_contract(task_id)
            state.update(calendar_provider=provider(contract),initial_calendar_provider=provider(contract))
            self.assertEqual(checker.check(prefix+'schedule_after_save_ui',state)['status'],'true')
            self.assertEqual(checker.check(prefix+'home_ui',state)['status'],'false')
            self.assertEqual(checker.check(prefix+'home',state)['status'],'false')
            restored=schedule_state('jump-today',task_id)
            self.assertEqual(checker.check(prefix+'home_ui',restored)['status'],'true')
            self.assertEqual(checker.check(prefix+'home_ui',schedule_state('close-B',task_id))['status'],'true')
            flow=self.fragment['flows'][record(task_id)['scenario_id']]
            self.assertEqual(flow['states']['schedule_after_save']['check'],prefix+'schedule_after_save_ui')
            self.assertEqual(flow['states']['schedule_before_edit']['check'],prefix+'home_ui')
            self.assertEqual(flow['max_transitions'],8)
            self.assertEqual(sum('action' in state for state in flow['states'].values()),8)
            initial_names={c['name'] for c in self.fragment['checks'][prefix+'home_ui']['conditions']}
            intermediate_names={c['name'] for c in self.fragment['checks'][prefix+'schedule_after_save_ui']['conditions']}
            self.assertEqual(initial_names-intermediate_names,{'saved_event_A'})
        old_flow=self.base['flows']['flows']['calendar_2010_protect_review_note']
        self.assertEqual(old_flow['states']['schedule_after_save']['check'],'calendar_2010_home_ui')
        self.assertNotIn('calendar_2010_schedule_after_save_ui',self.base['checks']['checks'])

    def test_post_save_viewport_rule_rejects_wrong_protected_event_and_open_editor(self):
        from resumebench.evaluation.checks import Checker
        checker=Checker({'version':9,'checks':self.fragment['checks']})
        for task_id in instance_ids():
            original=schedule_state('before',task_id)
            for kind in ('wrong_B','editor','save_button','detail_overlay'):
                state=deepcopy(original);tree=ET.fromstring(state['xml'])
                if kind=='wrong_B':
                    title=record(task_id)['parameters']['events']['B']['title']
                    for node in tree.iter('node'):
                        if title in node.get('content-desc',''):
                            node.set('content-desc',node.get('content-desc').replace(title,'Wrong saved event'))
                else:
                    resource={'editor':'expanded_recycler','save_button':'save','detail_overlay':'event_info_overlay_view'}[kind]
                    ET.SubElement(tree,'node',{'resource-id':'com.google.android.calendar:id/'+resource,
                                              'package':'com.google.android.calendar'})
                state['xml']=ET.tostring(tree,encoding='unicode')
                state['calendar_device_time']['xml_sha256']=hashlib.sha256(state['xml'].encode()).hexdigest()
                state['calendar_fixture_date']=freeze_calendar_fixture_date(state)
                with self.subTest(task_id=task_id,mutation=kind):
                    self.assertEqual(checker.check(f'calendar_{task_id}_schedule_after_save_ui',state)['status'],'false')

    def test_reference_today_navigation_uses_one_visible_control_and_rejects_ambiguity(self):
        from resumebench.agents.reference import ReferenceAgent, matching_nodes
        for task_id in instance_ids():
            plan=reference_plan(record(task_id),'takeover')
            step=plan['steps'][2]
            self.assertEqual(step['name'],'show_whole_current_day')
            self.assertEqual(plan['steps'][1]['name'],'close_protected_noted_event')
            self.assertEqual(plan['steps'][3]['name'],'return_to_cancelled_event')
            state=schedule_state('before',task_id)
            self.assertEqual(len(matching_nodes(state['xml'],step['selector'])),1)
            agent=ReferenceAgent(plan);agent.index=2
            self.assertEqual(agent.decide(state,'unused',[])['action'],'tap')
            restored=schedule_state('jump-today',task_id)
            self.assertEqual(agent.decide(restored,'unused',[])['action'],'tap')
            for duplicate in (False,True):
                changed=deepcopy(state);tree=ET.fromstring(changed['xml'])
                node=next(n for n in tree.iter('node') if n.get('resource-id')=='com.google.android.calendar:id/action_today')
                if duplicate:tree.append(deepcopy(node))
                else:node.set('resource-id','unrelated-control')
                changed['xml']=ET.tostring(tree,encoding='unicode')
                agent=ReferenceAgent(plan);agent.index=2
                with self.assertRaisesRegex(ValueError,'Reference target must be unique'):
                    agent.decide(changed,'unused',[])

    def test_new_guards_are_explicitly_device_dated_and_no_private_note_in_agent_task(self):
        self.assertTrue(all(c['calendar_device_date']==DECLARATION for c in self.fragment['checks'].values()))
        for task in self.fragment['tasks']:
            self.assertNotIn(record(task['id'])['parameters']['note'],task['description'])
            self.assertNotIn(record(task['id'])['parameters']['note'],task['visible_contract'])


if __name__=='__main__':unittest.main()
