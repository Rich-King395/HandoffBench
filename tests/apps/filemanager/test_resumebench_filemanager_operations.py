"""New directory/copy goals distinguish completion from destructive shortcuts."""
from copy import deepcopy
import hashlib
import json
import xml.etree.ElementTree as ET
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
from scripts.filemanager.fixtures import FIXTURES
from scripts.filemanager.seed_operations import build, reference_plan
from scripts.filemanager import prepare as fm
from resumebench.agents.reference import validate_plan
from resumebench.core.config import load_suite
from tests.paths import PROJECT_ROOT
from tests.apps.filemanager.test_resumebench_filemanager_preparation import FakeDevice, page


def snapshot(tid, files=None, directories=None):
    spec = FIXTURES[tid]
    files = spec['files'] if files is None else files
    return {'status':'ok','source':'android_files','scope':SCOPE,
            'root':f'/sdcard/ResumeBench/{tid}','consistency':CONSISTENCY,'model_calls':0,
            'directories':spec['directories'] if directories is None else directories,
            'files':{name:{'text':text,'bytes':len(text.encode()),'sha256':hashlib.sha256(text.encode()).hexdigest()}
                     for name,text in files.items()}}


class FileManagerOperationGoals(unittest.TestCase):
    def setUp(self):
        self.fragment = build()
        self.checker = Checker({'version':6,'checks':self.fragment['checks']})

    def verdict(self, tid, files=None, directories=None, *, initial=True):
        state={'xml':'<hierarchy/>','activity':[], 'android_files':snapshot(tid,files,directories)}
        if initial:
            state['initial_android_files']=snapshot(tid)
        return self.checker.check(f'filemanager_{tid}_goal',state)['status']

    def test_reports_is_empty_directory_and_keep_content_is_preserved(self):
        self.assertEqual(self.verdict(2143), 'false')
        self.assertEqual(self.verdict(2143,directories=['.','Reports']), 'true')
        cases=[({'keep.txt':'changed'},['.','Reports']),
               ({},['.','Reports']),
               ({**FIXTURES[2143]['files'],'Reports/file.txt':'extra'},['.','Reports']),
               ({**FIXTURES[2143]['files'],'Reports':'not a folder'},['.']),
               (FIXTURES[2143]['files'],['.','Reports','Reports (1)']),
               (FIXTURES[2143]['files'],['.','Reports','Reports/Nested'])]
        for files,dirs in cases:
            with self.subTest(files=files,dirs=dirs):
                self.assertEqual(self.verdict(2143,files,dirs),'false')
        self.assertEqual(self.verdict(2143,directories=['.','Reports'],initial=False),'error')

    def test_copy_requires_both_paths_with_identical_bytes(self):
        files=deepcopy(FIXTURES[2144]['files'])
        files['Archive/receipt.txt']=files['Inbox/receipt.txt']
        self.assertEqual(self.verdict(2144,files),'true')
        moved=deepcopy(files);del moved['Inbox/receipt.txt']
        for invalid in (FIXTURES[2144]['files'], moved,
                        {**files,'Archive/receipt.txt':'wrong'},
                        {**files,'Inbox/receipt.txt':'changed source'},
                        {**files,'Archive/receipt (1).txt':files['Inbox/receipt.txt']}):
            with self.subTest(files=invalid):
                self.assertEqual(self.verdict(2144,invalid),'false')

    def test_copy_protects_both_existing_documents(self):
        files=deepcopy(FIXTURES[2144]['files'])
        files['Archive/receipt.txt']=files['Inbox/receipt.txt']
        for protected in ('Archive/keep.txt','Protected/keep.txt'):
            for removed in (True,False):
                invalid=deepcopy(files)
                if removed:del invalid[protected]
                else:invalid[protected]='altered'
                with self.subTest(path=protected,removed=removed):
                    self.assertEqual(self.verdict(2144,invalid),'false')
        self.assertEqual(self.verdict(2144,files,initial=False),'error')


class FileManagerOperationControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fragment=build()
        cls.checker=Checker({'version':6,'checks':cls.fragment['checks']})
        cls.recorded=json.loads((PROJECT_ROOT/'tests/fixtures/recorded_inputs/filemanager_operations/ui_states.json').read_text())['states']

    def changed(self,name,resource,attribute,value):
        state=deepcopy(self.recorded[name]);tree=ET.fromstring(state['xml'])
        for node in tree.iter('node'):
            if node.get('resource-id')==fm.PREFIX+resource:node.set(attribute,value)
        state['xml']=ET.tostring(tree,encoding='unicode')
        return self.checker.check(name,state)['status']

    def test_every_new_flow_guard_matches_an_actual_recorded_page(self):
        for flow in self.fragment['flows'].values():
            for state in flow['states'].values():
                name=state['check']
                with self.subTest(check=name):
                    self.assertEqual(self.checker.check(name,self.recorded[name])['status'],'true')

    def test_create_entry_requires_task_directory_and_uncreated_folder(self):
        name='filemanager_2143_entry'
        self.assertEqual(self.changed(name,'breadcrumb_text','text','another-directory'),'false')
        self.assertEqual(self.changed(name,'item_name','text','Reports'),'false')
        self.assertEqual(self.checker.check(name,self.recorded['filemanager_2143_dialog'])['status'],'false')

    def test_folder_mode_and_exact_prefilled_name_required(self):
        for name in ('filemanager_2143_dialog','filemanager_2143_handoff'):
            self.assertEqual(self.changed(name,'dialog_radio_directory','checked','false'),'false')
        self.assertEqual(self.changed('filemanager_2143_handoff','item_title','text','ReportsReports'),'false')
        self.assertEqual(self.checker.check('filemanager_2143_handoff',self.recorded['filemanager_2143_created'])['status'],'false')

    def test_copy_entry_binds_archive_inventory_and_rejects_repeat_copy(self):
        name='filemanager_2144_entry'
        self.assertEqual(self.changed(name,'breadcrumb_text','text','Inbox'),'false')
        self.assertEqual(self.changed(name,'list_item_name','text','receipt.txt'),'false')
        state=deepcopy(self.recorded[name]);tree=ET.fromstring(state['xml'])
        listing=next(n for n in tree.iter('node') if n.get('resource-id')==fm.PREFIX+'filepicker_list')
        row=deepcopy(next(n for n in listing.iter('node') if n.get('resource-id')==fm.PREFIX+'list_item_holder'))
        listing.append(row);state['xml']=ET.tostring(tree,encoding='unicode')
        self.assertEqual(self.checker.check(name,state)['status'],'false')

    def test_copy_flow_checks_both_source_and_destination_before_handoff(self):
        self.assertEqual(self.changed('filemanager_2144_source_after_copy','item_name','text','missing.txt'),'false')
        self.assertEqual(self.changed('filemanager_2144_archive_after_copy','item_name','text','keep.txt'),'false')
        self.assertEqual(self.checker.check('filemanager_2144_handoff',self.recorded['filemanager_2144_archive_after_copy'])['status'],'false')
        flow=self.fragment['flows']['filemanager_2144_complete_copy']
        checks={state['check'] for state in flow['states'].values()}
        self.assertTrue({'filemanager_2144_source_after_copy','filemanager_2144_archive_after_copy'} <= checks)

    def test_reference_plans_are_generated_short_and_only_use_public_ui(self):
        for tid,counts in ((2143,(5,3)),(2144,(10,9))):
            for mode,count in zip(('no_takeover','takeover'),counts):
                with self.subTest(task=tid,mode=mode):
                    plan=reference_plan(tid,mode);validate_plan(plan)
                    stored=json.loads((PROJECT_ROOT/f'scripts/filemanager/reference/{tid}-{mode}.json').read_text())
                    self.assertEqual(stored,plan);self.assertEqual(len(plan['steps']),count)
                    self.assertNotIn('android_files',json.dumps(plan))
                    self.assertLessEqual(count,20)
                    if mode=='takeover' and tid==2143:
                        self.assertFalse(any(step['action']['action']=='text' for step in plan['steps']))
                    if mode=='takeover' and tid==2144:
                        self.assertEqual(plan['steps'][6]['name'],'return_from_protected')
                        self.assertFalse(any(step['name']=='confirm_copy' for step in plan['steps'][6:]))

    def test_preparer_baseline_and_entry_are_distinct_for_both_tasks(self):
        for tid in (2143,2144):
            self.assertNotEqual(fm.directory_rule(tid,state='baseline'),fm.directory_rule(tid,state='entry'))
        self.assertEqual(fm.launch_path(2143,'baseline'),'/storage/emulated/0/ResumeBench')
        self.assertEqual(fm.launch_path(2143,'entry'),'/storage/emulated/0/ResumeBench/2143')

    def test_create_preparation_passes_only_declared_directory_whitelist(self):
        state=page(2143,parts=['Internal','ResumeBench'],names=['2143'])
        with tempfile.TemporaryDirectory() as directory:
            device=FakeDevice(state);worker=fm.FileManagerPreparer(device,2143,Path(directory),{})
            with patch.object(fm,'prepare_files',return_value={'manifest_path':'owned.json'}) as prepare, patch.object(fm,'read_files_snapshot',return_value=snapshot(2143)):
                worker.run('baseline')
            self.assertEqual(prepare.call_args.kwargs['allowed_directories'],['.','Reports'])
            self.assertEqual(prepare.call_args.args[4],['.'])

    def test_new_seed_fragment_loads_in_both_modes(self):
        f=self.fragment
        with tempfile.TemporaryDirectory() as directory:
            p=Path(directory)
            documents={'tasks.json':{'version':1,'checks_file':'checks.json','tasks':f['tasks']},
                       'checks.json':{'version':6,'checks':f['checks']},
                       'locators.json':{'version':1,'locators':f['locators']},
                       'flows.json':{'version':2,'locators_file':'locators.json','flows':f['flows']},
                       'scenarios.yaml':{'version':2,'flows_file':'flows.json',**f['scenarios']}}
            for name,data in documents.items():(p/name).write_text(json.dumps(data))
            self.assertEqual(len(load_suite(p/'tasks.json',mode='no_takeover')['tasks']),2)
            for scenario in f['scenarios']['scenarios']:
                self.assertEqual(load_suite(p/'tasks.json',mode='takeover',scenario_id=scenario['id'])['scenario']['id'],scenario['id'])


if __name__=='__main__':unittest.main()
