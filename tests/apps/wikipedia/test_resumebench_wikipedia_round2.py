"""Round-2 identity, rollback, minimal preference and recorded UI regressions."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.evaluation.apps import wikipedia_evidence as e
from resumebench.evaluation.apps.wikipedia_preferences import (
    parse_appearance_preferences, INITIAL_APPEARANCE, CHECKPOINT_APPEARANCE, GOAL_APPEARANCE)
from scripts.wikipedia import fixture, prepare
from resumebench.agents.reference import validate_plan, ReferenceAgent
from resumebench.evaluation.checks import Checker
from resumebench.core.config import _read
from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import connection, seed, snapshot, score, execute
from tests.apps.wikipedia.test_resumebench_wikipedia_prepare import PROFILE, captured

FIXTURES = Path(__file__).parent / 'fixtures'


class Round2EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.db = connection(); self.addCleanup(self.db.close)

    def test_metadata_must_change_original_id_and_preserve_memberships(self):
        _, initial = seed(self.db, 2031)
        self.assertEqual(score(initial, kind='initial'), 'true')
        final = deepcopy(initial)
        row = e.bindings(final['tables'], 2031)['source']
        row.update(listTitle=e.METADATA_GOAL_TITLE, description=e.METADATA_GOAL_DESCRIPTION)
        self.assertEqual(score(initial, final), 'true')
        row['id'] += 100
        final['tables']['ReadingList'].sort(key=lambda r:r['id'])
        self.assertEqual(score(initial, final), 'false')

    def test_one_metadata_field_only_and_unrelated_changes_fail(self):
        _, initial = seed(self.db, 2031)
        for field, value in [('listTitle', e.METADATA_GOAL_TITLE), ('description', e.METADATA_GOAL_DESCRIPTION)]:
            final = deepcopy(initial);e.bindings(final['tables'],2031)['source'][field]=value
            self.assertEqual(score(initial,final),'false')
        final = deepcopy(initial);e.bindings(final['tables'],2031)['source'].update(listTitle=e.METADATA_GOAL_TITLE,description=e.METADATA_GOAL_DESCRIPTION)
        final['tables']['ReadingListPage'][0]['id'] += 100
        final['tables']['ReadingListPage'].sort(key=lambda r:r['id'])
        self.assertEqual(score(initial,final),'false')

    def deletion(self):
        manifest, initial = seed(self.db,2032)
        sid=e.bindings(initial['tables'],2032)['source']['id']
        self.db.execute('DELETE FROM ReadingListPage WHERE listId=?',(sid,))
        self.db.execute('DELETE FROM ReadingList WHERE id=?',(sid,));self.db.commit()
        return manifest,initial,snapshot(self.db,2032)

    def test_deletion_requires_list_absence_with_cross_list_memberships_intact(self):
        _,initial,final=self.deletion()
        self.assertEqual(score(initial,initial),'false')
        self.assertEqual(score(initial,final),'true')
        protected=e.bindings(initial['tables'],2032)['protected']['id']
        final['tables']['ReadingListPage']=[r for r in final['tables']['ReadingListPage'] if not(r['listId']==protected and e.article_key(r)==e.TARGET)]
        self.assertEqual(score(initial,final),'false')

    def test_empty_source_or_recreated_keep_does_not_satisfy_deletion(self):
        _,initial=seed(self.db,2032)
        source=e.bindings(initial['tables'],2032)['source']['id']
        final=deepcopy(initial);final['tables']['ReadingListPage']=[r for r in final['tables']['ReadingListPage'] if r['listId']!=source]
        self.assertEqual(score(initial,final),'false')
        final['tables']['ReadingList']=[r for r in final['tables']['ReadingList'] if r['id']!=source]
        next(r for r in final['tables']['ReadingList'] if r['listTitle']==e.TASKS[2032]['protected'])['id']+=100
        self.assertEqual(score(initial,final),'false')

    def test_metadata_restore_accepts_only_declared_edit_and_retains_original_ids(self):
        manifest,initial=seed(self.db,2031)
        sid=e.bindings(initial['tables'],2031)['source']['id']
        self.db.execute('UPDATE ReadingList SET listTitle=?,description=? WHERE id=?',(e.METADATA_GOAL_TITLE,e.METADATA_GOAL_DESCRIPTION,sid));self.db.commit()
        current=snapshot(self.db,2031);ops,expected=fixture.restore_operations(current,manifest)
        execute(self.db,fixture.transaction_sql(current,ops))
        self.assertEqual(e.business_inventory(snapshot(self.db,2031)['tables']),e.business_inventory(initial['tables']))
        self.assertEqual(snapshot(self.db,2031)['tables'],expected['tables'])
        self.db.execute('UPDATE ReadingList SET listTitle=? WHERE id=?',('Unexpected',sid));self.db.commit()
        with self.assertRaises(fixture.FixtureError):fixture.restore_operations(snapshot(self.db,2031),manifest)

    def test_deleted_list_restore_recreates_original_ids_without_touching_keep(self):
        manifest,initial,current=self.deletion()
        ops,expected=fixture.restore_operations(current,manifest)
        execute(self.db,fixture.transaction_sql(current,ops))
        self.assertEqual(snapshot(self.db,2032)['tables'],expected['tables'])
        self.assertEqual(e.business_inventory(expected['tables']),e.business_inventory(initial['tables']))

    def test_restore_rejects_protected_change_and_moved_owned_identity(self):
        manifest,initial=seed(self.db,2032)
        for kind in ('protected','moved','unknown'):
            current=deepcopy(initial)
            if kind=='protected':e.bindings(current['tables'],2032)['protected']['description']='changed'
            elif kind=='moved':next(r for r in current['tables']['ReadingListPage'] if r['listId']==e.bindings(current['tables'],2032)['source']['id'])['listId']=1
            else:current['tables']['ReadingListPage'].append(fixture.fresh_page(100,e.bindings(current['tables'],2032)['source']['id'],e.TARGET,100))
            with self.subTest(kind=kind),self.assertRaises(fixture.FixtureError):fixture.restore_operations(current,manifest)

    def test_appearance_initial_checkpoint_goal_and_unchanged_inventory(self):
        _,initial=seed(self.db,2033);initial['appearance']=deepcopy(INITIAL_APPEARANCE)
        self.assertEqual(score(initial,kind='initial'),'true')
        self.assertEqual(score(initial,kind='checkpoint'),'false')
        checkpoint=deepcopy(initial);checkpoint['appearance']=deepcopy(CHECKPOINT_APPEARANCE)
        self.assertEqual(score(checkpoint,kind='checkpoint'),'true')
        self.assertEqual(score(checkpoint,kind='initial'),'false')
        final=deepcopy(initial);final['appearance']=deepcopy(GOAL_APPEARANCE)
        self.assertEqual(score(initial,final),'true')
        self.assertEqual(score(checkpoint,final),'true')
        final['tables']['ReadingListPage'].pop()
        self.assertEqual(score(initial,final),'false')

    def test_appearance_missing_guessed_defaults_wrong_theme_size_system_fail(self):
        _,initial=seed(self.db,2033)
        self.assertEqual(score(initial,kind='initial'),'false')
        initial['appearance']=deepcopy(INITIAL_APPEARANCE)
        for key,value in [('colorTheme',0),('colorTheme',2),('textSizeMultiplier',1),('matchSystemTheme',True),('colorTheme',True)]:
            final=deepcopy(initial);final['appearance']={**GOAL_APPEARANCE,key:value}
            self.assertEqual(score(initial,final),'false')

    def test_minimal_preferences_do_not_publish_other_fields_and_reject_wrong_types(self):
        raw=b'<map><string name="unrelated">do-not-return</string><int name="colorTheme" value="1"/><int name="textSizeMultiplier" value="2"/><boolean name="matchSystemTheme" value="false"/></map>'
        self.assertEqual(parse_appearance_preferences(raw),GOAL_APPEARANCE)
        self.assertEqual(parse_appearance_preferences(b'<map/>'),{})
        for malformed in [b'<map><boolean name="colorTheme" value="true"/></map>',b'<map><int name="colorTheme" value="1"/><int name="colorTheme" value="1"/></map>',b'<map><boolean name="matchSystemTheme" value="0"/></map>']:
            with self.assertRaises(ValueError):parse_appearance_preferences(malformed)

    def test_snapshot_rejects_appearance_change_during_database_read(self):
        from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import output
        from types import SimpleNamespace
        with patch.object(e,'read_appearance_preferences',side_effect=[INITIAL_APPEARANCE,CHECKPOINT_APPEARANCE]),patch.object(e.subprocess,'run',return_value=SimpleNamespace(stdout=output(self.db),stderr='',returncode=0)):
            with self.assertRaisesRegex(e.WikipediaReadError,'changed_during'):e.read_wikipedia_snapshot('adb','test',2033)


class Round2RecordedUiTests(unittest.TestCase):
    def test_formal_2027_home_rejects_coachmark_even_over_complete_list(self):
        root=Path(__file__).resolve().parents[3]
        checker=Checker(_read(root/'resumebench/configs/checks.yaml'))
        tree=ET.parse(FIXTURES/'trip-detail.xml').getroot()
        for node in tree.iter():
            if node.get('resource-id')=='org.wikipedia:id/item_title':node.set('text',e.TASKS[2027]['source'])
        state={'xml':ET.tostring(tree,encoding='unicode'),'activity':[prepare.LIST_ACTIVITY]}
        self.assertEqual(checker.check('wikipedia_2027_home',state)['status'],'true')
        coach=ET.parse(FIXTURES/'share-coachmark.xml').getroot()
        state['xml']=ET.tostring(coach,encoding='unicode')
        self.assertEqual(checker.check('wikipedia_2027_home',state)['status'],'false')
        for node in coach.iter():
            if node.get('resource-id')=='org.wikipedia:id/textView':ET.SubElement(tree,'node',node.attrib)
        state['xml']=ET.tostring(tree,encoding='unicode')
        self.assertEqual(checker.check('wikipedia_2027_home',state)['status'],'false')

    def test_coachmark_is_not_a_ready_list_and_dismissal_requires_exact_prompt(self):
        worker=prepare.WikipediaPreparer(Mock(),2031,Path('/tmp/unused-wikipedia-test'),{})
        self.assertFalse(worker.is_inbox(ET.parse(FIXTURES/'share-coachmark.xml').getroot()))
        self.assertTrue(worker.is_inbox(ET.parse(FIXTURES/'trip-detail.xml').getroot()))
        tree=ET.parse(FIXTURES/'trip-detail.xml').getroot()
        ET.SubElement(tree,'node',prepare.SELECTORS['share_coachmark'])
        self.assertFalse(worker.is_inbox(tree))

    def test_delayed_coachmark_resets_stability_interval(self):
        clock=[0.0]
        def sleep(seconds):clock[0]+=1
        clean=captured(('reading_list_header',{'text':e.TASKS[2031]['source']}),('article_row_title',{'text':'Golden Gate Bridge'}),('article_row_title',{'text':'San Francisco'}),activity=prepare.LIST_ACTIVITY)
        coach=captured(('share_coachmark',{}),('share_got_it',{}),activity=prepare.LIST_ACTIVITY)
        worker=prepare.WikipediaPreparer(Mock(),2031,Path('/tmp/unused-wikipedia-test'),{},selectors=PROFILE)
        worker.capture=Mock(side_effect=[clean,clean,coach]+[clean]*5)
        with patch.object(prepare.time,'monotonic',side_effect=lambda:clock[0]),patch.object(prepare.time,'sleep',side_effect=sleep),patch.object(worker,'click') as click:
            worker.wait_stable_list()
        click.assert_called_once_with('share_got_it')
        self.assertGreaterEqual(clock[0],7)

    def test_recorded_appearance_distinguishes_dark_100_light_100_and_dark_120(self):
        expected={'appearance-dark.xml':('button_theme_dark','100% (Default)'), 'appearance-goal.xml':('button_theme_dark','120%'),'appearance-light.xml':('button_theme_light','100% (Default)')}
        for filename,(theme,size) in expected.items():
            tree=ET.parse(FIXTURES/filename).getroot()
            self.assertEqual(sum(n.get('resource-id')=='org.wikipedia:id/'+theme and n.get('clickable')=='false' for n in tree.iter()),1)
            self.assertEqual(sum(n.get('resource-id')=='org.wikipedia:id/text_size_percent' and n.get('text')==size for n in tree.iter()),1)

    def test_2033_reference_steps_use_calibrated_public_controls_and_shared_budget(self):
        root=Path(__file__).resolve().parents[3]
        for mode in ('no_takeover','takeover'):
            plan=json.loads((root/'scripts/wikipedia/reference'/f'2033-{mode}.json').read_text())
            validate_plan(plan)
            self.assertEqual(len(plan['steps']),6 if mode=='no_takeover' else 7)
            files=['reading-article.xml','appearance-light.xml']
            if mode=='takeover':files.append('appearance-light.xml')
            files+=['appearance-dark.xml','appearance-110.xml','appearance-goal.xml','reading-article.xml']
            agent=ReferenceAgent(plan)
            for step,filename in zip(plan['steps'],files):
                action=agent.decide({'xml':(FIXTURES/filename).read_text(),'width':1080,'height':2400},'',[])
                self.assertEqual(action['action'],step['action']['action'])

    def test_2031_public_selection_reference_matches_recorded_controls(self):
        root=Path(__file__).resolve().parents[3]
        normal=['trip-detail.xml','list-options.xml','selection-entry.xml','selection-title-replaced.xml',
                'selection-description-focused.xml','selection-description-toolbar.xml',
                'selection-description-all.xml','selection-description-replaced.xml','selection-saved.xml']
        takeover=['trip-detail.xml','list-options.xml','edit-handoff.xml','selection-old-title-unfocused.xml',
                  'selection-title-toolbar.xml','selection-title-all.xml','selection-title-final.xml','selection-saved.xml']
        for mode,files in [('no_takeover',normal),('takeover',takeover)]:
            plan=json.loads((root/'scripts/wikipedia/reference'/f'2031-{mode}.json').read_text())
            validate_plan(plan);self.assertTrue(plan['include_system_windows'])
            self.assertEqual(len(plan['steps']),len(files))
            agent=ReferenceAgent(plan)
            for step,filename in zip(plan['steps'],files):
                with self.subTest(mode=mode,step=step['name']):
                    action=agent.decide({'xml':(FIXTURES/filename).read_text(),'width':1080,'height':2400},'',[])
                    self.assertEqual(action['action'],step['action']['action'])
                    if action['action']=='text':self.assertFalse(action.get('coords'))


if __name__=='__main__':unittest.main()
