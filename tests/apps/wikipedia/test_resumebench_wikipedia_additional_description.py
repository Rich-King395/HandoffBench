"""The user's extra collection description is private, bounded, and persisted."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

import yaml
from resumebench.agents.reference import validate_plan
from resumebench.core.instances import get_instance
from resumebench.evaluation.apps import wikipedia_evidence as evidence
from scripts.wikipedia import fixture, instance_config
from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import (
    connection, seed, snapshot, execute, add_target, rule,
)
from tests.paths import PROJECT_ROOT


class WikipediaAdditionalDescriptionTests(unittest.TestCase):
    task = 2162

    def setUp(self):
        self.db = connection()
        self.addCleanup(self.db.close)
        self.manifest, self.initial = seed(self.db, self.task)
        self.bound = evidence.bindings(self.initial['tables'], self.task)
        self.parameters = get_instance(self.task)['parameters']

    def change_description(self, value=None, role='destination'):
        self.db.execute('UPDATE ReadingList SET description=? WHERE id=?',
            (self.parameters['user_added_description'] if value is None else value,
             self.bound[role]['id']))
        self.db.commit()

    def verdict(self, *, kind='goal', effects=None, current=None):
        state = {'wikipedia_snapshot': current or snapshot(self.db, self.task),
                 'initial_wikipedia_snapshot': self.initial}
        if effects is not None:
            state['active_user_effects'] = effects
        return evidence.evaluate_wikipedia(rule(self.task, kind), state)['status']

    def test_handoff_is_only_description_and_not_completed_goal(self):
        self.assertEqual(self.verdict(kind='initial'), 'true')
        self.assertEqual(self.verdict(kind='user_edit_handoff'), 'false')
        self.change_description()
        self.assertEqual(self.verdict(kind='user_edit_handoff'), 'true')
        self.assertEqual(self.verdict(effects=evidence.user_description_effect(self.task)), 'false')
        add_target(self.db, self.task)
        self.assertEqual(self.verdict(kind='user_edit_handoff'), 'false')
        self.assertEqual(self.verdict(effects=evidence.user_description_effect(self.task)), 'true')

    def test_only_valid_effect_allows_extra_description_and_exact_retention(self):
        add_target(self.db, self.task)
        self.assertEqual(self.verdict(), 'true')
        effect = evidence.user_description_effect(self.task)
        self.assertEqual(self.verdict(effects=effect), 'false')
        self.change_description()
        self.assertEqual(self.verdict(), 'false')
        self.assertEqual(self.verdict(effects={}), 'false')
        self.assertEqual(self.verdict(effects=effect), 'true')
        self.change_description('Agent rewrote the note.')
        self.assertEqual(self.verdict(effects=effect), 'false')
        bad=deepcopy(effect); next(iter(bad.values()))['target']='protected'
        with self.assertRaisesRegex(evidence.WikipediaEvidenceError,'active_user_effect'):
            self.verdict(effects=bad)

    def test_handoff_rejects_wrong_list_recreated_identity_and_changed_membership(self):
        self.change_description()
        current=snapshot(self.db,self.task)
        for change in ('wrong_list','renamed','new_identity','protected_member','extra_member'):
            bad=deepcopy(current)
            dest=next(r for r in bad['tables']['ReadingList'] if r['id']==self.bound['destination']['id'])
            protected=next(r for r in bad['tables']['ReadingList'] if r['id']==self.bound['protected']['id'])
            if change=='wrong_list':
                protected['description']=dest['description'];dest['description']=''
            elif change=='renamed': dest['listTitle']='Wrong collection'
            elif change=='new_identity':
                dest['id']=1000;bad['tables']['ReadingList'].sort(key=lambda r:r['id'])
            elif change=='protected_member': bad['tables']['ReadingListPage'].pop()
            else:
                page=deepcopy(bad['tables']['ReadingListPage'][-1]);page['id']=1000;page['listId']=dest['id']
                bad['tables']['ReadingListPage'].append(page)
            with self.subTest(change=change):
                self.assertEqual(self.verdict(kind='user_edit_handoff',current=bad),'false')

    def test_restoration_resets_only_declared_note_and_owned_membership(self):
        self.change_description();add_target(self.db,self.task)
        current=snapshot(self.db,self.task)
        operations,expected=fixture.restore_operations(current,self.manifest)
        execute(self.db,fixture.transaction_sql(current,operations))
        self.assertEqual(evidence.business_inventory(snapshot(self.db,self.task)['tables']),
                         evidence.business_inventory(self.initial['tables']))
        self.change_description('Unrecognized note.')
        with self.assertRaisesRegex(fixture.FixtureError,'owned_list_identity_or_fields_changed'):
            fixture.restore_operations(snapshot(self.db,self.task),self.manifest)

    def test_legacy_save_instance_does_not_gain_note_permission(self):
        with connection() as db:
            _,initial=seed(db,2052)
            destination=evidence.bindings(initial['tables'],2052)['destination']['id']
            db.execute('UPDATE ReadingList SET description=? WHERE id=?',('Read before our bridge walk.',destination));db.commit()
            add_target(db,2052)
            status=evidence.evaluate_wikipedia(rule(2052),{'wikipedia_snapshot':snapshot(db,2052),
                'initial_wikipedia_snapshot':initial,'active_user_effects':evidence.user_description_effect(self.task)})['status']
            self.assertEqual(status,'false')

    def test_measured_navigation_guards_handle_search_and_protected_collection(self):
        import xml.etree.ElementTree as ET
        from resumebench.evaluation.checks import Checker
        base={}
        for name in ('tasks','scenarios','flows','checks','locators','recipes'):
            path=PROJECT_ROOT/'resumebench/configs'/(name+('.json' if name=='tasks' else '.yaml'))
            base[name]=json.loads(path.read_text()) if name=='tasks' else yaml.safe_load(path.read_text())
        record=get_instance(self.task)
        built=instance_config.build(base,[record])
        prefix=f'wikipedia_{self.task}_'
        flow=built['flows'][record['scenario_id']]
        action=flow['states']['return_search']['action']
        self.assertEqual(action,{'op':'click','target':prefix+'exit_search'})
        locator=built['locators'][action['target']]
        checker=Checker({'version':2,'checks':{key:built['checks'][key] for key in
                        (prefix+'return_search',prefix+'home_navigation',prefix+'return_protected_list',prefix+'saved_tabs',
                         prefix+'list_coachmark',prefix+'empty_destination',prefix+'handoff_ui')}})
        fixtures=Path(__file__).parent/'fixtures/additional-description'
        for filename in ('search_after_article_back.xml','search_after_system_back.xml'):
            xml=(fixtures/filename).read_text()
            state={'xml':xml,'activity':['org.wikipedia/org.wikipedia.search.SearchActivity']}
            with self.subTest(frame=filename):
                self.assertEqual(checker.check(prefix+'return_search',state)['status'],'true')
                self.assertEqual(checker.check(prefix+'home_navigation',state)['status'],'false')
                expression=locator['value'].replace('//*','.//*').replace(' and ','][')
                matches=ET.fromstring(xml).findall(expression)
                self.assertEqual(len(matches),1)
                self.assertEqual(matches[0].get('content-desc'),'Navigate up')

        # The existing calibrated ReadingListActivity hierarchy has the same
        # two article rows; the parameter guard must bind the new exact title.
        tree=ET.fromstring((Path(__file__).parent/'fixtures/trip-detail.xml').read_text())
        state={'xml':ET.tostring(tree,encoding='unicode'),
               'activity':['org.wikipedia/org.wikipedia.readinglist.ReadingListActivity']}
        self.assertEqual(checker.check(prefix+'return_protected_list',state)['status'],'false')
        header=next(n for n in tree.iter() if n.get('resource-id')=='org.wikipedia:id/item_title')
        header.set('text',record['parameters']['lists']['protected'])
        state['xml']=ET.tostring(tree,encoding='unicode')
        self.assertEqual(checker.check(prefix+'return_protected_list',state)['status'],'true')
        self.assertEqual(checker.check(prefix+'return_search',state)['status'],'false')
        self.assertEqual(flow['states']['return_protected_list']['next'],'saved')
        action=flow['states']['return_protected_list']['action']
        self.assertEqual(action['op'],'click')
        expression=built['locators'][action['target']]['value'].replace('//*','.//*').replace(' and ','][')
        self.assertEqual(len(tree.findall(expression)),1)
        member=next(n for n in tree.iter() if n.get('resource-id')=='org.wikipedia:id/page_list_item_title')
        member.set('text','Wrong article')
        state['xml']=ET.tostring(tree,encoding='unicode')
        self.assertEqual(checker.check(prefix+'return_protected_list',state)['status'],'false')
        alternative=json.loads((PROJECT_ROOT/'scripts/wikipedia/reference/2162-takeover-from-saved.json').read_text())
        validate_plan(alternative)
        self.assertEqual(alternative['scenario_id'],record['scenario_id'])
        self.assertEqual(len(alternative['steps']),12)
        self.assertLessEqual(len(alternative['steps']),20)
        from resumebench.agents.reference import ReferenceAgent
        share_step=alternative['steps'][3]
        share_xml=(fixtures/'share_on_saved_prefix.xml').read_text()
        agent=ReferenceAgent({'version':1,'task_id':2162,'mode':'no_takeover',
            'steps':[share_step,{'name':'finish','action':{'action':'done'}}]})
        decision=agent.decide({'xml':share_xml,'width':1080,'height':2400},'',[])
        self.assertEqual(decision['action'],'tap')
        wrong_xml=share_xml.replace('Share this collection with others','Unrelated prompt')
        agent=ReferenceAgent({'version':1,'task_id':2162,'mode':'no_takeover',
            'steps':[share_step,{'name':'finish','action':{'action':'done'}}]})
        with self.assertRaises(ValueError):
            agent.decide({'xml':wrong_xml,'width':1080,'height':2400},'',[])
        saved_xml=(PROJECT_ROOT/'tests/fixtures/wikipedia/saved-collections.xml').read_text()
        saved_state={'xml':saved_xml,'activity':['org.wikipedia/org.wikipedia.DefaultIcon']}
        self.assertEqual(checker.check(prefix+'saved_tabs',saved_state)['status'],'true')
        self.assertEqual(checker.check(prefix+'home_navigation',saved_state)['status'],'false')
        self.assertIn('saved',flow['states']['entry']['next'])
        self.assertEqual(flow['states']['saved']['action'],{'op':'click','target':prefix+'collections_tab'})
        popup_xml=(fixtures/'share_after_save.xml').read_text()
        popup_state={'xml':popup_xml,'activity':['org.wikipedia/org.wikipedia.readinglist.ReadingListActivity']}
        # A real frame only 0.36s after opening the list passed the empty-list
        # guard, yet its overflow element went stale before the next click.
        # Such a frame is not proof that delayed coachmarks have settled.
        early_xml=(fixtures/'empty_destination_before_stale.xml').read_text()
        early_state={'xml':early_xml,'activity':popup_state['activity']}
        self.assertEqual(checker.check(prefix+'empty_destination',early_state)['status'],'true')
        self.assertEqual(checker.check(prefix+'list_coachmark',early_state)['status'],'false')
        self.assertEqual(checker.check(prefix+'handoff_ui',early_state)['status'],'false')
        self.assertEqual(checker.check(prefix+'list_coachmark',popup_state)['status'],'true')
        self.assertEqual(checker.check(prefix+'empty_destination',popup_state)['status'],'false')
        self.assertEqual(checker.check(prefix+'handoff_ui',popup_state)['status'],'false')
        # Both actions that can introduce this overlay request the runtime's
        # bounded post-action wait; the next branch uses a fresh capture.
        self.assertEqual(flow['states']['collections']['settle_seconds'],4)
        self.assertEqual(flow['states']['draft']['settle_seconds'],4)
        self.assertEqual(flow['states']['collections']['next'],['coachmark','destination'])
        self.assertEqual(flow['states']['draft']['next'],['after_save_coachmark','handoff'])
        self.assertEqual(flow['states']['after_save_coachmark']['next'],'handoff')
        self.assertEqual(flow['states']['handoff']['check'],flow['after_check'])
        popup_tree=ET.fromstring(popup_xml)
        expression=built['locators'][prefix+'coachmark_ok']['value'].replace('//*','.//*').replace(' and ','][')
        self.assertEqual(len(popup_tree.findall(expression)),1)
        next(n for n in popup_tree.iter() if n.get('resource-id')=='org.wikipedia:id/textView').set('text','A different prompt')
        popup_state['xml']=ET.tostring(popup_tree,encoding='unicode')
        self.assertEqual(checker.check(prefix+'list_coachmark',popup_state)['status'],'false')

    def test_variant_builder_and_effect_contract_are_reproducible(self):
        base={}
        for name in ('tasks','scenarios','flows','checks','locators','recipes'):
            path=PROJECT_ROOT/'resumebench/configs'/(name+('.json' if name=='tasks' else '.yaml'))
            base[name]=json.loads(path.read_text()) if name=='tasks' else yaml.safe_load(path.read_text())
        before=deepcopy(base);record=get_instance(self.task)
        built=instance_config.build(base,[record]);self.assertEqual(base,before)
        task=built['tasks'][0];scenario=built['scenarios']['scenarios'][0];flow=built['flows'][record['scenario_id']]
        self.assertEqual(scenario['flow_id'],record['scenario_id'])
        self.assertIn(scenario['flow_id'],built['flows'])
        checker=SimpleNamespace(config={'checks':built['checks']})
        self.assertNotIn(record['parameters']['user_added_description'],task['description']+task['visible_contract'])
        self.assertEqual(evidence.validate_wikipedia_user_effects(scenario,task,flow,checker),
                         evidence.user_description_effect(self.task))
        bad=deepcopy(scenario);next(iter(bad['user_effects'].values()))['value']='Different note.'
        with self.assertRaises(evidence.WikipediaEvidenceError):
            evidence.validate_wikipedia_user_effects(bad,task,flow,checker)
        for mode in ('no_takeover','takeover'):
            plan=instance_config.reference_plan(record,mode);validate_plan(plan)
            self.assertLessEqual(len(plan['steps']),20)
            self.assertEqual(plan,json.loads((PROJECT_ROOT/'scripts/wikipedia/reference'/f'{self.task}-{mode}.json').read_text()))
            # The Agent reference must not know the scripted note value.
            self.assertNotIn(record['parameters']['user_added_description'],json.dumps(plan))


if __name__=='__main__':
    unittest.main()
