"""P2 external harness manifest chaining; fake subprocesses only, no device/API."""

from tests.paths import PROJECT_ROOT
from contextlib import redirect_stdout
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.calendar.calendar_delete_fixture import fixture_manifest
from tests.apps.calendar.test_resumebench_calendar_delete_preparation import inventory

ROOT=PROJECT_ROOT
HARNESS=ROOT/'tests/support/calendar_manifest_harness.py'
spec=importlib.util.spec_from_file_location('p2_manifest_harness',HARNESS)
harness=importlib.util.module_from_spec(spec);spec.loader.exec_module(harness)


def prepare_args(state):
    return ['scripts/calendar/prepare_calendar_2010.py','--state',state,'--remove-test-events','--seed-test-events',
            '--fixture-manifest',harness.TOKEN]


def receipt(parent,*,state='entry',source=None,ids=(100,101),name='preparation-owned'):
    directory=Path(parent)/name;directory.mkdir(parents=True)
    rows=inventory()
    for row,identity in zip(rows['events'],ids):row['_id']=identity
    provenance=fixture_manifest(rows,device='emulator-5554')
    report={'scope':'fixture_preparation_not_agent_evaluation','task_id':2010,'passed':True,
            'session_cleanup':{'status':'ok'},'requested_state':state,
            'final_check':'calendar_2010_'+('entry' if state=='entry' else 'home'),
            'fixture_manifest':provenance,'final_inventory':rows,
            'source_manifest':str(source) if source else None,'seed_test_events_authorized':True,
            'remove_test_events_authorized':True,'resume_partial_seed_authorized':False}
    (directory/'result.json').write_text(json.dumps(report))
    path=directory/'fixture_manifest.json';path.write_text(json.dumps(provenance))
    return path


def mutate_report(path,fn):
    report=json.loads(Path(path).read_text());fn(report);Path(path).write_text(json.dumps(report))


class CalendarManifestChainTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.initial=receipt(self.root/'calibration')
        self.out=self.root/'experiment';self.out.mkdir()
        self.spec={'task_id':2010,'scenario':'calendar_2010_note','directory':'experiment',
                   'initial_fixture_manifest':str(self.initial),'replays':2,'agent_pair':True,
                   'prepare_entry':prepare_args('entry'),'prepare_baseline':prepare_args('baseline')}

    def chain(self):
        return harness.CalendarManifestChain(self.spec,self.out,self.root)

    def test_initial_source_is_explicit_verified_and_logged_with_hash_and_ids(self):
        self.spec['initial_fixture_manifest']=str(self.initial.relative_to(self.root))
        chain=self.chain()
        records=[json.loads(line) for line in chain.chain.read_text().splitlines()]
        self.assertEqual(len(records),1);self.assertEqual(records[0]['event_ids'],{'A':100,'B':101})
        self.assertEqual(records[0]['manifest_sha256'],harness.digest(self.initial))
        self.assertEqual(chain.current,self.initial.resolve())

    def test_static_args_are_not_modified_and_exact_token_becomes_current_manifest(self):
        chain=self.chain();args=prepare_args('entry');before=deepcopy(args)
        replaced=chain.arguments(args,'entry')
        self.assertEqual(args,before);self.assertNotIn(harness.TOKEN,replaced)
        self.assertEqual(replaced[-1],str(self.initial.resolve()))

    def test_unknown_abbreviated_duplicate_and_conflicting_flags_rejected(self):
        chain=self.chain()
        variants=[prepare_args('baseline'),prepare_args('entry')+['--fixture-ma','other'],
                  prepare_args('entry')+['--fixture-manifest=other'],prepare_args('entry')+['--state','cleanup'],
                  prepare_args('entry')+['--output-dir','elsewhere'],prepare_args('entry')+['--resume-partial-seed'],
                  prepare_args('entry')+['--seed-local-calendar'],prepare_args('entry')+['--device','emulator-99'],
                  prepare_args('entry')+['--tasks-config'],prepare_args('entry')+['--seed-test-events']]
        other=prepare_args('entry');other[0]='scripts/calendar/prepare_calendar_2006.py';variants.append(other)
        missing=prepare_args('entry');missing.remove('--remove-test-events');variants.append(missing)
        for args in variants:
            with self.subTest(args=args),self.assertRaises(harness.ManifestChainError):chain.arguments(args,'entry')

    def test_initial_manifest_without_successful_complete_receipt_is_rejected(self):
        for mutation in (lambda r:r.update(passed=False),lambda r:r.update(task_id=2006),
                         lambda r:r.update(session_cleanup={'status':'error'}),lambda r:r.update(session_cleanup=None),
                         lambda r:r.update(scope='other'),lambda r:r.update(final_check='other')):
            original=(self.initial.parent/'result.json').read_text()
            mutate_report(self.initial.parent/'result.json',mutation)
            with self.assertRaises(harness.ManifestChainError):self.chain()
            (self.initial.parent/'result.json').write_text(original)

    def test_source_mutation_is_caught_before_the_next_preparation(self):
        chain=self.chain();self.initial.write_text(self.initial.read_text()+'\n')
        with self.assertRaisesRegex(harness.ManifestChainError,'changed'):chain.arguments(prepare_args('entry'),'entry')

    def test_successful_reset_advances_ids_and_durable_chain_without_overwriting_source(self):
        chain=self.chain();old=self.initial.read_bytes();path=self.out/'prepare-replay-1'
        new=receipt(path,source=self.initial,ids=(120,121))
        chain.advance(path,'prepare-replay-1','entry')
        self.assertEqual(chain.current,new.resolve());self.assertEqual(self.initial.read_bytes(),old)
        self.assertEqual(chain.arguments(prepare_args('baseline'),'baseline')[-1],str(new.resolve()))
        records=[json.loads(line) for line in chain.chain.read_text().splitlines()]
        self.assertEqual(len(records),2);self.assertEqual(records[-1]['event_ids'],{'A':120,'B':121})
        self.assertEqual(records[-1]['previous_manifest'],str(self.initial))

    def test_zero_multiple_or_wrong_location_receipts_do_not_advance(self):
        chain=self.chain();path=self.out/'bad';path.mkdir()
        with self.assertRaisesRegex(harness.ManifestChainError,'exactly one'):chain.advance(path,'bad','entry')
        first=receipt(path,source=self.initial)
        second=receipt(path,source=self.initial,name='preparation-extra')
        with self.assertRaisesRegex(harness.ManifestChainError,'exactly one'):chain.advance(path,'bad','entry')
        (first.parent/'result.json').unlink();(second.parent/'result.json').rename(path/'result.json')
        with self.assertRaisesRegex(harness.ManifestChainError,'exactly one'):chain.advance(path,'bad','entry')
        self.assertEqual(chain.current,self.initial)
        self.assertEqual(len(chain.chain.read_text().splitlines()),1)

    def test_symlink_receipt_or_manifest_is_rejected(self):
        for filename in ('result.json','fixture_manifest.json'):
            path=self.out/filename.replace('.','_');manifest=receipt(path,source=self.initial)
            file=manifest.with_name(filename);copy=self.root/('copy-'+filename);copy.write_bytes(file.read_bytes());file.unlink();file.symlink_to(copy)
            with self.assertRaisesRegex(harness.ManifestChainError,'symlink'):harness.read_receipt(manifest.with_name('result.json'))

    def test_partial_and_report_manifest_mismatch_are_rejected(self):
        for change in ('partial','report_mismatch'):
            path=self.out/change;manifest=receipt(path,source=self.initial)
            if change=='partial':
                data=json.loads(manifest.read_text());data['stage']='seeded_A';data['original_events'].pop('B');manifest.write_text(json.dumps(data))
                mutate_report(manifest.with_name('result.json'),lambda r:r.update(fixture_manifest=data))
            else:mutate_report(manifest.with_name('result.json'),lambda r:r['fixture_manifest']['original_events']['A'].update(_id=999))
            with self.assertRaisesRegex(harness.ManifestChainError,'complete and identical'):harness.read_receipt(manifest.with_name('result.json'))

    def test_final_provider_requires_matching_ids_fields_and_original_empty_note(self):
        mutations=[lambda r:r['final_inventory']['events'][0].update(_id=999),
                   lambda r:r['final_inventory']['events'][1].update(description='Bring the review checklist.'),
                   lambda r:r['final_inventory']['events'][1].update(dtend=0),
                   lambda r:r['final_inventory'].update(event_count=3),lambda r:r.pop('final_inventory')]
        for index,mutation in enumerate(mutations):
            path=receipt(self.out/str(index),source=self.initial)
            mutate_report(path.with_name('result.json'),mutation)
            with self.subTest(index=index),self.assertRaises((ValueError,RuntimeError)):
                harness.read_receipt(path.with_name('result.json'))

    def test_even_equivalent_blank_encoding_must_match_exact_manifest_row(self):
        path=receipt(self.out/'blank',source=self.initial)
        mutate_report(path.with_name('result.json'),lambda r:r['final_inventory']['events'][1].update(description=''))
        with self.assertRaisesRegex(harness.ManifestChainError,'exactly match'):harness.read_receipt(path.with_name('result.json'))

    def test_wrong_prior_manifest_authorization_or_requested_state_do_not_advance(self):
        chain=self.chain()
        mutations=[lambda r:r.update(source_manifest='other'),lambda r:r.update(seed_test_events_authorized=False),
                   lambda r:r.update(remove_test_events_authorized=False),lambda r:r.update(resume_partial_seed_authorized=True),
                   lambda r:r.update(requested_state='baseline',final_check='calendar_2010_home')]
        for index,mutation in enumerate(mutations):
            path=self.out/str(index);manifest=receipt(path,source=self.initial,ids=(110,111))
            mutate_report(manifest.with_name('result.json'),mutation)
            with self.assertRaises(harness.ManifestChainError):chain.advance(path,str(index),'entry')
            self.assertEqual(chain.current,self.initial)

    def test_previous_manifest_mutation_during_preparation_does_not_advance(self):
        chain=self.chain();path=self.out/'prepared';receipt(path,source=self.initial,ids=(120,121))
        self.initial.write_text(self.initial.read_text()+'\n')
        with self.assertRaisesRegex(harness.ManifestChainError,'modified'):chain.advance(path,'prepared','entry')
        self.assertEqual(chain.current,self.initial)

    def test_existing_chain_and_other_task_id_are_not_silently_reused(self):
        self.chain()
        with self.assertRaises(FileExistsError):self.chain()
        self.spec['task_id']=2008
        with self.assertRaises(harness.ManifestChainError):self.chain()


class CalendarManifestHarnessTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.initial=receipt(self.root/'calibration')
        self.spec={'task_id':2010,'scenario':'calendar_note','directory':'trials','replays':2,'agent_pair':True,
                   'initial_fixture_manifest':str(self.initial),'prepare_entry':prepare_args('entry'),
                   'prepare_baseline':prepare_args('baseline')}
        self.calls=[];self.next_id=200;self.current=self.initial

    def fake_process(self,argv,**kwargs):
        self.calls.append(list(map(str,argv)))
        args=self.calls[-1];output=Path(args[args.index('--output-dir')+1])
        if args[1]=='scripts/calendar/prepare_calendar_2010.py':
            self.assertFalse(kwargs.get('shell',False))
            self.assertEqual(args[args.index('--fixture-manifest')+1],str(self.current))
            state=args[args.index('--state')+1]
            self.current=receipt(output,state=state,source=self.current,ids=(self.next_id,self.next_id+1))
            self.next_id+=2
        return SimpleNamespace(returncode=0)

    def run_spec(self,spec=None,process=None):
        with patch.object(harness,'P',self.root),patch.object(harness.subprocess,'run',side_effect=process or self.fake_process),redirect_stdout(io.StringIO()):
            return harness.run_experiment(spec or self.spec,experiment_dir=self.root)

    def test_replay_and_pair_each_reset_uses_previous_successful_manifest(self):
        out=self.run_spec()
        self.assertEqual(len(self.calls),8)
        records=[json.loads(line) for line in (out/'manifest_chain.jsonl').read_text().splitlines()]
        self.assertEqual([r['label'] for r in records],['initial','prepare-replay-1','prepare-replay-2','prepare-normal','prepare-takeover'])
        self.assertEqual([r['event_ids']['A'] for r in records],[100,200,202,204,206])
        normal=self.calls[5];takeover=self.calls[7]
        self.assertEqual(normal[normal.index('--max-decisions')+1],'40')
        self.assertEqual(takeover[takeover.index('--prefix-max-decisions')+1],'20')
        self.assertEqual(takeover[takeover.index('--resume-max-decisions')+1],'20')

    def test_failed_prepare_stops_without_advancing_or_calling_replay(self):
        def failure(argv,**kwargs):
            self.fake_process(argv,**kwargs)
            return SimpleNamespace(returncode=1)
        with self.assertRaises(SystemExit):self.run_spec(process=failure)
        self.assertEqual(len(self.calls),1)
        self.assertEqual(len((self.root/'trials/manifest_chain.jsonl').read_text().splitlines()),1)

    def test_zero_exit_with_invalid_receipt_stops_and_records_error(self):
        def bad(argv,**kwargs):
            value=self.fake_process(argv,**kwargs)
            mutate_report(self.current.with_name('result.json'),lambda r:r.update(session_cleanup={'status':'error'}))
            return value
        with self.assertRaises(harness.ManifestChainError):self.run_spec(process=bad)
        self.assertEqual(len(self.calls),1)
        self.assertTrue((self.root/'trials/prepare-replay-1/manifest_chain_error.json').exists())
        self.assertEqual(len((self.root/'trials/manifest_chain.jsonl').read_text().splitlines()),1)

    def test_nonmanifest_clock_and_contacts_keep_existing_behavior_and_agent_failure(self):
        for task in (2008,2009):
            spec={'task_id':task,'scenario':'existing','directory':str(task),'replays':1,
                  'prepare_entry':['scripts/existing.py','--state','entry'],
                  'prepare_baseline':['scripts/existing.py','--state','baseline']}
            seen=[]
            def process(argv,**kwargs):
                seen.append(list(map(str,argv)))
                return SimpleNamespace(returncode=1 if '--mode' in seen[-1] and '--replay-takeover' not in seen[-1] else 0)
            out=self.run_spec(spec,process)
            self.assertEqual(len(seen),6)
            self.assertFalse((out/'manifest_chain.jsonl').exists())
            self.assertTrue((out/'takeover/command.log').exists())

    def test_manifest_token_without_initial_source_stops_before_any_subprocess(self):
        self.spec.pop('initial_fixture_manifest')
        with self.assertRaises(harness.ManifestChainError):self.run_spec()
        self.assertFalse(self.calls)


if __name__=='__main__':unittest.main()
