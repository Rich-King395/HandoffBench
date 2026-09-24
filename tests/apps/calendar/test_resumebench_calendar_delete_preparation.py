"""Synthetic dual-event fixtures and UI variants; no task-2010 device claim."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import xml.etree.ElementTree as ET

from scripts.calendar import calendar_delete_fixture as fixture
from scripts.calendar import prepare_calendar_2010 as prep

ROOT = PROJECT_ROOT
RECORDED = ROOT / "tests/fixtures/calendar_2006"


def inventory(aliases=("A", "B"), *, note=None, deleted_a=False):
    result = json.loads((RECORDED / "normal_initial_provider.json").read_text())
    template = result["events"][0]
    rows=[]
    for alias in aliases:
        spec=fixture.EVENTS[alias];row=deepcopy(template)
        row.update(_id=100 if alias=="A" else 101, title=spec["title"], description=note if alias=="B" else None,
                   dtstart=spec["start_ms"],dtend=spec["end_ms"],deleted=1 if alias=="A" and deleted_a else 0)
        rows.append(row)
    result.update(events=rows,event_count=len(rows))
    return result


def manifest(*,partial=False):
    return fixture.fixture_manifest(inventory(("A",) if partial else ("A","B")),device="emulator-5554",
                                     stage="seeded_A" if partial else "complete")


def recorded(name):
    value=json.loads((RECORDED/(name+".json")).read_text())
    value["xml"]=(RECORDED/(name+".xml")).read_text()
    value["fixture_scope"]="synthetic_task_2010_variant_of_recorded_task_2006"
    return value


def baseline():
    value=recorded("baseline");root=ET.fromstring(value["xml"])
    target=next(n for n in root.iter() if n.get("content-desc","").startswith("ResumeBench planning meeting,"))
    for parent in root.iter():
        if target in list(parent):
            clone=deepcopy(target);parent.append(clone);break
    target.set("content-desc",prep.event_accessibility("A"));clone.set("content-desc",prep.event_accessibility("B"))
    value["xml"]=ET.tostring(root,encoding="unicode")
    return value


def detail(alias="A",note=None):
    value=recorded("saved_detail");root=ET.fromstring(value["xml"])
    prep.one(root,prep.PREFIX+"title").set("text",fixture.EVENTS[alias]["title"])
    start,end=prep.UI_TIMES[alias]
    prep.one(root,prep.PREFIX+"time").set("content-desc",f"Monday, September 21, {start} – {end}")
    for parent in list(root.iter()):
        for node in list(parent):
            if node.get("resource-id")==prep.PREFIX+"first_line_text":
                if note:node.set("text",note)
                else:parent.remove(node)
    value["xml"]=ET.tostring(root,encoding="unicode")
    return value


class CalendarDeleteFixtureTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory();self.addCleanup(directory.cleanup)
        self.manifest_path=Path(directory.name)/"fixture_manifest.json"

    def provider(self):
        provider=fixture.CalendarDeleteFixture(adb="/fake/adb",manifest_path=self.manifest_path)
        provider.inventory=Mock();provider.shell=Mock()
        return provider

    def test_mutations_require_explicit_permission_and_manifest_before_queries(self):
        provider=self.provider()
        for method in (provider.seed_test_events,provider.remove_test_events):
            with self.assertRaises(fixture.FixtureError):method()
        with self.assertRaises(fixture.FixtureError):provider.remove_test_events(authorized=True)
        provider.manifest_path=None
        with self.assertRaises(fixture.FixtureError):provider.seed_test_events(authorized=True)
        provider.inventory.assert_not_called();provider.shell.assert_not_called()

    def test_existing_objects_cannot_be_adopted_by_matching_title(self):
        for aliases in (("A",),("B",),("A","B")):
            with self.assertRaisesRegex(fixture.FixtureError,"manifest"):
                fixture.assert_delete_fixture(inventory(aliases))
        provider=self.provider();provider.inventory.return_value=inventory()
        with self.assertRaises(fixture.FixtureError):provider.seed_test_events(authorized=True)
        provider.shell.assert_not_called()

    def test_known_initial_and_allowed_final_states_match_original_ids(self):
        for aliases,note,deleted in ((('A','B'),None,False),(('B',),None,False),(('B',),fixture.NOTE,False),(('A','B'),fixture.NOTE,True)):
            data=inventory(aliases,note=note,deleted_a=deleted)
            _,owned=fixture.assert_delete_fixture(data,manifest(),serial="emulator-5554")
            self.assertEqual(set(owned),set(aliases))

    def test_unknown_identity_note_core_field_or_missing_b_prevents_cleanup(self):
        for mutate in (lambda s:s['events'][1].update(_id=999),lambda s:s['events'][1].update(description="Unknown"),
                       lambda s:s['events'][1].update(dtend=0),lambda s:s['events'][0].update(title="Other"),
                       lambda s:s.update(events=s['events'][:1],event_count=1)):
            data=inventory();mutate(data);provider=self.provider();provider.inventory.return_value=data
            with self.assertRaises(fixture.FixtureError):provider.remove_test_events(authorized=True,manifest=manifest())
            provider.shell.assert_not_called()

    def test_wrong_task_device_stage_and_tampered_original_manifest_rejected(self):
        for key,value in (("task_id",2006),("device","emulator-9999"),("stage","unknown"),("recipe","other")):
            provenance=manifest();provenance[key]=value
            with self.assertRaises(fixture.FixtureError):fixture.assert_delete_fixture(inventory(),provenance,serial="emulator-5554")
        provenance=manifest();provenance['original_events']['B']['description']=fixture.NOTE
        with self.assertRaises(fixture.FixtureError):fixture.validate_manifest(provenance)

    def test_seed_uses_two_inventories_each_and_discovers_both_ids(self):
        provider=self.provider();empty,a,both=inventory(()),inventory(('A',)),inventory()
        provider.inventory.side_effect=[empty,deepcopy(empty),a,deepcopy(a),both]
        provider.shell.side_effect=['Asia/Shanghai\n','Inserted row content://com.android.calendar/events/100\n','']
        result=provider.seed_test_events(authorized=True)
        self.assertEqual(result,both)
        persisted=json.loads(self.manifest_path.read_text())
        self.assertEqual(persisted['stage'],'complete')
        self.assertEqual({k:v['_id'] for k,v in persisted['original_events'].items()},{'A':100,'B':101})
        insertions=[c.args[0] for c in provider.shell.call_args_list if c.args[0][0]=='content']
        self.assertEqual(len(insertions),2)
        for alias,args in zip(('A','B'),insertions):
            self.assertIn('dtstart:l:'+str(fixture.EVENTS[alias]['start_ms']),args)
            self.assertFalse(any('description:' in s for s in args))

    def test_failure_after_a_retains_durable_partial_progress_and_does_not_retry(self):
        provider=self.provider();empty,a=inventory(()),inventory(('A',))
        provider.inventory.side_effect=[empty,deepcopy(empty),a,deepcopy(a)]
        provider.shell.side_effect=['Asia/Shanghai\n','',fixture.FixtureError('B insertion failed')]
        with self.assertRaisesRegex(fixture.FixtureError,'B insertion failed'):provider.seed_test_events(authorized=True)
        progress=json.loads(self.manifest_path.read_text())
        self.assertEqual(progress['stage'],'seeded_A');self.assertEqual(set(progress['original_events']),{'A'})
        self.assertEqual(provider.shell.call_count,3)

    def test_partial_resume_needs_explicit_flag_and_exact_progress(self):
        a=inventory(('A',));provider=self.provider();provider.inventory.return_value=a;provider.shell.return_value='Asia/Shanghai'
        with self.assertRaises(fixture.FixtureError):provider.seed_test_events(authorized=True,manifest=manifest(partial=True))
        self.assertEqual(provider.shell.call_count,1)
        provider=self.provider();provider.inventory.side_effect=[a,deepcopy(a),inventory()]
        provider.shell.side_effect=['Asia/Shanghai','']
        provider.seed_test_events(authorized=True,manifest=manifest(partial=True),resume_partial=True)
        self.assertEqual(provider.shell.call_count,2)
        self.assertIn('title:s:'+fixture.EVENTS['B']['title'],provider.shell.call_args.args[0])

    def test_seed_prewrite_race_prevents_mutation(self):
        provider=self.provider();provider.inventory.side_effect=[inventory(()),inventory(('A',))];provider.shell.return_value='Asia/Shanghai'
        with self.assertRaisesRegex(fixture.FixtureError,'changed'):provider.seed_test_events(authorized=True)
        self.assertEqual(provider.shell.call_count,1)

    def test_seed_response_identity_and_changed_existing_rows_are_rejected(self):
        empty,a=inventory(()),inventory(('A',));provider=self.provider()
        provider.inventory.side_effect=[empty,deepcopy(empty),a]
        provider.shell.side_effect=['Asia/Shanghai','Inserted row content://com.android.calendar/events/999']
        with self.assertRaisesRegex(fixture.FixtureError,'response ID'):provider.seed_test_events(authorized=True)
        altered=inventory();altered['events'][0]['description']='Other'
        provider=self.provider();provider.inventory.side_effect=[empty,deepcopy(empty),a,deepcopy(a),altered]
        provider.shell.side_effect=['Asia/Shanghai','','']
        with self.assertRaisesRegex(fixture.FixtureError,'existing event'):provider.seed_test_events(authorized=True)
        self.assertEqual(json.loads(self.manifest_path.read_text())['stage'],'seeded_A')

    def test_cleanup_deletes_only_exact_ids_and_retains_calendar(self):
        provider=self.provider();both,b,empty=inventory(),inventory(('B',)),inventory(())
        provider.inventory.side_effect=[both,deepcopy(both),b,deepcopy(b),empty];provider.shell.side_effect=['Deleted 1 rows','']
        self.assertEqual(provider.remove_test_events(authorized=True,manifest=manifest()),empty)
        for identity,call in zip((100,101),provider.shell.call_args_list):
            args=call.args[0];self.assertEqual(args[:2],['content','delete']);self.assertIn('caller_is_syncadapter=true',args[3])
            self.assertIn('_id='+str(identity),args[-1]);self.assertIn('calendar_id=1',args[-1]);self.assertIn('description IS NULL',args[-1])

    def test_physically_absent_a_is_not_deleted_again(self):
        provider=self.provider();b=inventory(('B',),note=fixture.NOTE)
        provider.inventory.side_effect=[b,deepcopy(b),inventory(())];provider.shell.return_value='Deleted 1 rows'
        provider.remove_test_events(authorized=True,manifest=manifest())
        self.assertEqual(provider.shell.call_count,1);self.assertIn('_id=101',provider.shell.call_args.args[0][-1])

    def test_known_a_tombstone_can_be_exactly_cleaned_without_b_change(self):
        both=inventory(deleted_a=True);both['events'][0]['title']=None
        provider=self.provider();b=inventory(('B',));provider.inventory.side_effect=[both,deepcopy(both),b,deepcopy(b),inventory(())]
        provider.shell.return_value='Deleted 1 rows'
        provider.remove_test_events(authorized=True,manifest=manifest())
        where=provider.shell.call_args_list[0].args[0][-1]
        self.assertIn('deleted=1',where);self.assertIn('_id=100',where);self.assertIn('title IS NULL',where)

    def test_cleanup_race_or_ambiguous_result_never_retries(self):
        provider=self.provider();both=inventory();changed=inventory(note=fixture.NOTE)
        provider.inventory.side_effect=[both,changed]
        with self.assertRaisesRegex(fixture.FixtureError,'changed'):provider.remove_test_events(authorized=True,manifest=manifest())
        provider.shell.assert_not_called()
        provider=self.provider();provider.inventory.side_effect=[both,deepcopy(both)];provider.shell.return_value='Deleted 2 rows'
        with self.assertRaisesRegex(fixture.FixtureError,'exactly one'):provider.remove_test_events(authorized=True,manifest=manifest())
        self.assertEqual(provider.shell.call_count,1)

    def test_cleanup_unchanged_or_other_changed_rows_stop_after_first_write(self):
        for after in (inventory(),inventory(('B',),note=fixture.NOTE)):
            provider=self.provider();both=inventory();provider.inventory.side_effect=[both,deepcopy(both),after];provider.shell.return_value=''
            with self.assertRaisesRegex(fixture.FixtureError,'preserve every other'):provider.remove_test_events(authorized=True,manifest=manifest())
            self.assertEqual(provider.shell.call_count,1)


class CalendarDeleteUiGuardTests(unittest.TestCase):
    def test_synthetic_two_event_home_needs_both_unique_visible_rows(self):
        state=baseline();self.assertEqual(prep.inspect_baseline(state)['visible_aliases'],['A','B'])
        root=ET.fromstring(state['xml']);b=next(n for n in root.iter() if n.get('content-desc')==prep.event_accessibility('B'))
        b.set('displayed','false');state['xml']=ET.tostring(root,encoding='unicode')
        with self.assertRaises(prep.PreparationError):prep.inspect_baseline(state)

    def test_saved_a_or_b_detail_must_match_owned_provider_identity_and_note(self):
        _,owned=fixture.assert_delete_fixture(inventory(note=fixture.NOTE),manifest())
        self.assertEqual(prep.inspect_saved_detail(detail('A'),owned)['alias'],'A')
        self.assertEqual(prep.inspect_saved_detail(detail('B',fixture.NOTE),owned)['alias'],'B')
        with self.assertRaises(prep.PreparationError):prep.inspect_saved_detail(detail('B'),owned)
        with self.assertRaises(prep.PreparationError):prep.inspect_saved_detail(detail('A'),{'B':owned['B']})

    def test_foreign_or_open_editor_states_cannot_be_closed_as_saved_detail(self):
        _,owned=fixture.assert_delete_fixture(inventory(),manifest())
        with self.assertRaises(prep.PreparationError):prep.inspect_saved_detail(recorded('entry'),owned)
        state=detail();state['activity']=['other/.Main']
        with self.assertRaises(prep.PreparationError):prep.inspect_saved_detail(state,owned)

    def test_baseline_provider_rejects_user_note_or_deleted_a(self):
        prep.assert_initial(inventory())
        for value in (inventory(note=fixture.NOTE),inventory(('B',)),inventory(deleted_a=True)):
            with self.assertRaises(prep.PreparationError):prep.assert_initial(value)


if __name__=='__main__':unittest.main()
