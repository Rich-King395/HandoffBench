"""Fossify preparation boundaries and UI guards, without device mutation."""

from tests.paths import PROJECT_ROOT
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker
from resumebench.core.config import load_suite
from resumebench.evaluation.apps.file_evidence import CONSISTENCY, SCOPE
from scripts.filemanager import prepare as fm
from scripts.filemanager.fixtures import FIXTURES

ROOT = PROJECT_ROOT
ARTIFACT = ROOT / 'tests/fixtures/recorded_inputs/markor_files'


def page(task_id=2014, state='entry', *, parts=None, names=None, selected=None):
    if parts is None:
        parts = ['Internal', 'ResumeBench']
        if task_id != 2015 or state != 'baseline':
            parts += [str(task_id)]
        if task_id == 2014 and state == 'entry':
            parts += ['Inbox']
    if names is None:
        names = (['Archive', 'Inbox'] if state == 'baseline' else ['flight.txt', 'hotel.txt', 'keep.txt']) if task_id == 2014 else (['2015'] if state == 'baseline' else ['draft.txt', 'keep.txt'])
    root = ET.Element('hierarchy')
    def node(parent, **attrs):
        return ET.SubElement(parent, 'node', {'package': fm.PACKAGE, 'class': 'android.widget.TextView', 'enabled': 'true', **attrs})
    crumbs = node(root, **{'resource-id': fm.PREFIX + 'breadcrumbs', 'scrollable': 'false'})
    for index, label in enumerate(parts):
        node(crumbs, **{'resource-id': fm.PREFIX + 'breadcrumb_text', 'text': label, 'index': str(index)})
    listing = node(root, **{'resource-id': fm.PREFIX + 'items_list', 'scrollable': 'false'})
    for name in names:
        row = node(listing, **{'resource-id': fm.PREFIX + 'item_frame', 'clickable': 'true', 'selected': 'true' if name == selected else 'false'})
        node(row, **{'resource-id': fm.PREFIX + 'item_name', 'text': name})
    node(root, **{'resource-id': fm.PREFIX + 'top_toolbar_search', 'text': 'Search'})
    node(root, **{'resource-id': fm.PREFIX + 'tab_item_label', 'text': 'Files', 'selected': 'true'})
    if selected:
        node(root, **{'resource-id': fm.PREFIX + 'action_mode_bar'})
        node(root, **{'resource-id': fm.PREFIX + 'actionbar_title', 'text': f'1 / {len(names)}'})
    return {'xml': ET.tostring(root, encoding='unicode'), 'activity': [fm.MAIN]}


def snapshot(task_id=2014, *, files=None):
    spec = FIXTURES[task_id]
    files = spec['files'] if files is None else files
    return {'status': 'ok', 'source': 'android_files', 'scope': SCOPE,
            'root': f'/sdcard/ResumeBench/{task_id}', 'consistency': CONSISTENCY,
            'model_calls': 0, 'directories': spec['directories'],
            'files': {name: {'text': text, 'bytes': len(text.encode()),
                'sha256': hashlib.sha256(text.encode()).hexdigest()} for name, text in files.items()}}


def mutate(state, function):
    result = deepcopy(state)
    tree = ET.fromstring(result['xml'])
    function(tree)
    result['xml'] = ET.tostring(tree, encoding='unicode')
    return result


class FakeDevice:
    adb_path = '/fake/adb'
    serial = 'emulator-5554'
    def __init__(self, captured):
        self.page, self.shell, self.closed = captured, [], False
    def _shell(self, *arguments, deadline):
        self.shell.append(arguments)
        return b'Status: ok\n' if arguments[:2] == ('am', 'start') else b''
    def capture(self, directory, deadline):
        return deepcopy(self.page)
    def preflight(self, task, deadline):
        return {'validated': True}
    def close(self):
        self.closed = True


class FileManagerGuardTests(unittest.TestCase):
    def setUp(self):
        self.rules = {f'{tid}_{kind}': fm.directory_rule(tid, state=kind)
                      for tid in (2014, 2015) for kind in ('baseline', 'entry')}
        self.rules['flight_selected'] = fm.visible_directory_rule(['Internal','ResumeBench','2014','Inbox'], ['flight.txt','hotel.txt','keep.txt'], selected='flight.txt')
        self.checker = Checker({'version': 6, 'checks': self.rules})
    def verdict(self, name, state):
        return self.checker.check(name, state)['status']
    def test_all_four_start_pages_are_distinct(self):
        pages = {f'{tid}_{kind}': page(tid,kind) for tid in (2014,2015) for kind in ('baseline','entry')}
        for name, state in pages.items():
            for rule in self.rules.keys() - {'flight_selected'}:
                with self.subTest(page=name,rule=rule):
                    self.assertEqual(self.verdict(rule,state), 'true' if name == rule else 'false')
    def test_full_ordered_canonical_breadcrumbs_required(self):
        for parts in (['Root','sdcard','ResumeBench','2014','Inbox'], ['Internal','Personal','2014','Inbox'],
                      ['Internal','2014','ResumeBench','Inbox'], ['Internal','ResumeBench','2015','Inbox'],
                      ['Internal','ResumeBench','2014','Inbox','Nested']):
            with self.subTest(parts=parts):
                self.assertEqual(self.verdict('2014_entry',page(parts=parts)),'false')
    def test_missing_duplicate_extra_or_wrong_file_refuses_entry(self):
        for names in (['flight.txt','keep.txt'], ['flight.txt','hotel.txt','keep.txt','other.txt'],
                      ['flight.txt','flight.txt','keep.txt'], ['hotel.txt','keep.txt','other.txt']):
            with self.subTest(names=names):
                self.assertEqual(self.verdict('2014_entry',page(names=names)),'false')
    def test_selected_wrong_file_or_multiple_selection_refused(self):
        self.assertEqual(self.verdict('flight_selected',page(selected='flight.txt')),'true')
        self.assertEqual(self.verdict('flight_selected',page(selected='hotel.txt')),'false')
        self.assertEqual(self.verdict('2014_entry',page(selected='flight.txt')),'false')
        def select_all(tree):
            for n in tree.iter('node'):
                if n.get('resource-id') == fm.PREFIX+'item_frame': n.set('selected','true')
        self.assertEqual(self.verdict('flight_selected',mutate(page(selected='flight.txt'),select_all)),'false')
    def test_scroll_filter_dialog_or_wrong_tab_refuses_entry(self):
        for suffix,key,val in [('items_list','scrollable','true'),('top_toolbar_search','text','flight'),('tab_item_label','selected','false')]:
            def change(tree):
                for n in tree.iter('node'):
                    if n.get('resource-id') == fm.PREFIX+suffix:n.set(key,val)
            self.assertEqual(self.verdict('2014_entry',mutate(page(),change)),'false')
        def dialog(tree):
            ET.SubElement(tree,'node',{'package':fm.PACKAGE,'resource-id':fm.PREFIX+'parentPanel'})
        self.assertEqual(self.verdict('2014_entry',mutate(page(),dialog)),'false')
    def test_parent_allows_sibling_tasks_but_requires_target_visible(self):
        self.assertEqual(self.verdict('2015_baseline',page(2015,'baseline',names=['2012','2013','2014','2015'])),'true')
        self.assertEqual(self.verdict('2015_baseline',page(2015,'baseline',names=['2012','2013','2014'])),'false')
    def test_real_calibration_entry_and_selection(self):
        pairs = [('2015_entry','files-10-canonical2015/final'),
                 ('2014_entry','files-13-canonical-inbox/final'),
                 ('flight_selected','files-14-canonical-move-dialog/01_before')]
        for rule,relative in pairs:
            with self.subTest(rule=rule):
                state=json.loads((ARTIFACT/'calibration'/relative/'state.json').read_text())
                self.assertEqual(self.verdict(rule,state),'true')


class FileManagerPreparationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup); self.path=Path(self.temp.name)
    def worker(self,tid=2014,state='baseline'):
        device=FakeDevice(page(tid,state)); report={}
        return device,fm.FileManagerPreparer(device,tid,self.path,report),report
    def fixture_result(self,*args,**kwargs):
        return {'status':'ok','action':'created','manifest_path':str(self.path/'manifest.json')}
    def test_force_stop_fixture_launch_and_read_boundaries(self):
        for tid in (2014,2015):
            for state in ('baseline','entry'):
                with self.subTest(tid=tid,state=state):
                    device,worker,report=self.worker(tid,state)
                    def prep(*args,**kwargs):
                        self.assertEqual(device.shell,[('am','force-stop',fm.PACKAGE)])
                        self.assertEqual(args[:3],('/fake/adb','emulator-5554',tid))
                        self.assertEqual(args[3:6],(FIXTURES[tid]['files'],FIXTURES[tid]['directories'],FIXTURES[tid]['allowed_paths']))
                        return self.fixture_result()
                    with patch.object(fm,'prepare_files',side_effect=prep),patch.object(fm,'read_files_snapshot',return_value=snapshot(tid)) as read:
                        worker.run(state)
                    self.assertEqual(device.shell[1],('am','start','-W','-n',fm.MAIN,'-a','android.intent.action.VIEW','-d','file://'+fm.launch_path(tid,state),'-t','resource/folder'))
                    self.assertEqual(read.call_args.args,('/fake/adb','emulator-5554',f'/sdcard/ResumeBench/{tid}'))
                    self.assertEqual(report['final_directory'],fm.launch_path(tid,state))
                    self.assertFalse(any('clear' in a or 'pm' in a for a in device.shell))
    def test_reset_and_cleanup_require_explicit_manifest_before_mutation(self):
        for state,reset,manifest in [('baseline',True,None),('clean',False,None),('clean',True,None)]:
            device,worker,_=self.worker()
            with self.subTest(state=state,reset=reset),patch.object(fm,'prepare_files') as prep:
                with self.assertRaises(fm.PreparationError):worker.run(state,reset_owned_files=reset,fixture_manifest=manifest)
                self.assertEqual(device.shell,[]);prep.assert_not_called()
    def test_manifest_reset_and_cleanup_delegated_only_for_task(self):
        for state in ('baseline','clean'):
            device,worker,report=self.worker();manifest=self.path/'original.json'
            with patch.object(fm,'prepare_files',side_effect=self.fixture_result) as prep,patch.object(fm,'read_files_snapshot',return_value=snapshot()) as read:
                worker.run(state,reset_owned_files=True,fixture_manifest=manifest)
            self.assertEqual(prep.call_args.args[2],2014)
            self.assertEqual(prep.call_args.kwargs,{'reset':state!='clean','cleanup':state=='clean','manifest_path':manifest})
            if state=='clean':
                self.assertEqual(device.shell,[('am','force-stop',fm.PACKAGE)]);read.assert_not_called();self.assertIsNone(report['final_directory'])
    def test_private_evidence_after_launch_is_required(self):
        _,worker,_=self.worker()
        wrong=dict(FIXTURES[2014]['files']);wrong['Inbox/flight.txt']='changed'
        with patch.object(fm,'prepare_files',side_effect=self.fixture_result),patch.object(fm,'read_files_snapshot',return_value=snapshot(files=wrong)):
            with self.assertRaisesRegex(fm.PreparationError,'inventory changed'):worker.run('baseline')
    def test_fixture_failure_does_not_launch(self):
        device,worker,_=self.worker()
        with patch.object(fm,'prepare_files',side_effect=ValueError('unknown files')):
            with self.assertRaises(ValueError):worker.run('baseline')
        self.assertEqual(device.shell,[('am','force-stop',fm.PACKAGE)])
    def test_activity_error_on_stdout_is_failure(self):
        device,worker,_=self.worker();device._shell=Mock(return_value=b'Error: Activity missing\n')
        with self.assertRaisesRegex(fm.PreparationError,'activity preparation failed'):worker.shell('am','start')
    def test_wrong_task_environment_or_contract_refused(self):
        for tid in (2012,0,True):
            with self.assertRaises(fm.PreparationError):fm.fixture_task(tid)
        registered=fm.fixture_task(2014);registered['environment']['app_version']='other'
        with self.assertRaises(fm.PreparationError):fm.fixture_task(2014,registered)
    def test_cli_saves_receipt_and_closes(self):
        device=FakeDevice(page(2015,'baseline'))
        with patch('resumebench.devices.appium.AppiumDevice',return_value=device),patch.object(fm,'prepare_files',side_effect=self.fixture_result),patch.object(fm,'read_files_snapshot',return_value=snapshot(2015)),patch('builtins.print'):
            code=fm.main(2015,['--output-dir',str(self.path)])
        report=json.loads(next(self.path.glob('preparation-*/result.json')).read_text())
        self.assertEqual(code,0);self.assertTrue(device.closed)
        self.assertEqual({k:report[k] for k in ('passed','task_id','requested_state','model_calls')},{'passed':True,'task_id':2015,'requested_state':'baseline','model_calls':0})
        self.assertEqual(report['session_cleanup']['status'],'ok');self.assertIn('file_fixture',report)


class FileManagerFragmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fragment=json.loads((ARTIFACT/'filemanager-fragment.json').read_text())
        cls.checker=Checker({'version':6,'checks':cls.fragment['checks']})
    def test_goal_requires_move_not_copy_and_protected_contents(self):
        files=deepcopy(FIXTURES[2014]['files'])
        for name in ('flight','hotel'):files[f'Archive/{name}.txt']=files.pop(f'Inbox/{name}.txt')
        state={**page(), 'android_files':snapshot(files=files), 'initial_android_files':snapshot()}
        self.assertEqual(self.checker.check('filemanager_2014_goal',state)['status'],'true')
        for changed in ({**files,'Inbox/flight.txt':FIXTURES[2014]['files']['Inbox/flight.txt']},
                        {**files,'Archive/hotel.txt':'wrong content'}, {**files,'Inbox/keep.txt':'changed'},
                        {**files,'Archive/archive-note.txt':'changed'}, {**files,'extra.txt':'duplicate'}):
            state['android_files']=snapshot(files=changed)
            self.assertEqual(self.checker.check('filemanager_2014_goal',state)['status'],'false')
    def test_rename_goal_requires_original_absent_and_exact_content(self):
        files={'review.txt':FIXTURES[2015]['files']['draft.txt'],'keep.txt':FIXTURES[2015]['files']['keep.txt']}
        state={**page(2015),'android_files':snapshot(2015,files=files),'initial_android_files':snapshot(2015)}
        self.assertEqual(self.checker.check('filemanager_2015_goal',state)['status'],'true')
        for changed in ({**files,'draft.txt':files['review.txt']},{**files,'review.txt':'changed'},{**files,'keep.txt':'changed'}):
            state['android_files']=snapshot(2015,files=changed)
            self.assertEqual(self.checker.check('filemanager_2015_goal',state)['status'],'false')
    def test_fragment_loads_in_both_modes(self):
        f=self.fragment
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            documents={'tasks.json':{'version':1,'checks_file':'checks.json','tasks':f['tasks']},
                       'checks.json':{'version':6,'checks':f['checks']},
                       'locators.json':{'version':1,'locators':f['locators']},
                       'flows.json':{'version':2,'locators_file':'locators.json','flows':f['flows']},
                       'scenarios.yaml':{'version':2,'flows_file':'flows.json','entries':f['entries'],'scenarios':f['scenarios']}}
            for name,data in documents.items():(p/name).write_text(json.dumps(data))
            self.assertEqual(len(load_suite(p/'tasks.json',mode='no_takeover')['tasks']),2)
            for scenario in f['scenarios']:
                self.assertEqual(load_suite(p/'tasks.json',mode='takeover',scenario_id=scenario['id'])['scenario']['id'],scenario['id'])

    def test_every_calibrated_flow_state_matches_its_recorded_page(self):
        recorded = {
            'filemanager_2014_entry': 'files-14-canonical-move-dialog/00_before',
            'filemanager_2014_flight_selected': 'files-14-canonical-move-dialog/01_before',
            'filemanager_2014_move_menu': 'files-14-canonical-move-dialog/02_before',
            'filemanager_2014_picker_open': 'files-14-canonical-move-dialog/final',
            'filemanager_2014_picker_internal': 'files-15-picker-root/final',
            'filemanager_2014_picker_parent_visible': 'files-17-canonical-destination/00_before',
            'filemanager_2014_picker_parent': 'files-17-canonical-destination/01_before',
            'filemanager_2014_picker_task': 'files-17-canonical-destination/02_before',
            'filemanager_2014_picker_archive': 'files-17-canonical-destination/final',
            'filemanager_2014_source_after_move': 'files-19-handoff-archive/00_before',
            'filemanager_2014_task_after_move': 'files-19-handoff-archive/01_before',
            'filemanager_2014_handoff': 'files-19-handoff-archive/final',
            'filemanager_2015_entry': 'files-10-canonical2015/final',
            'filemanager_2015_draft_selected': 'files-11-rename-dialog/01_before',
            'filemanager_2015_rename_dialog': 'files-12-renamed-review/00_before',
            'filemanager_2015_rename_ready': 'files-12-renamed-review/01_before',
        }
        for rule, relative in recorded.items():
            with self.subTest(rule=rule):
                state = json.loads((ARTIFACT/'calibration'/relative/'state.json').read_text())
                self.assertEqual(self.checker.check(rule, state)['status'], 'true')

    def test_move_confirmation_refuses_alias_wrong_task_destination_or_duplicate(self):
        state = json.loads((ARTIFACT/'calibration/files-17-canonical-destination/final/state.json').read_text())
        for old, new in [('Internal', 'Root'), ('2014', '2015'), ('Archive', 'Inbox')]:
            def wrong_path(tree):
                for node in tree.iter('node'):
                    if node.get('resource-id') == fm.PREFIX+'breadcrumb_text' and node.get('text') == old:
                        node.set('text', new)
            with self.subTest(old=old,new=new):
                self.assertEqual(self.checker.check('filemanager_2014_picker_archive', mutate(state,wrong_path))['status'],'false')
        def already_moved(tree):
            listing = next(n for n in tree.iter('node') if n.get('resource-id') == fm.PREFIX+'filepicker_list')
            row = deepcopy(next(n for n in listing.iter('node') if n.get('resource-id') == fm.PREFIX+'list_item_holder'))
            for n in row.iter('node'):
                if n.get('resource-id') == fm.PREFIX+'list_item_name':n.set('text','flight.txt')
            listing.append(row)
        self.assertEqual(self.checker.check('filemanager_2014_picker_archive',mutate(state,already_moved))['status'],'false')

    def test_rename_preserves_extension_and_waits_for_selection_animation(self):
        ready = json.loads((ARTIFACT/'calibration/files-12-renamed-review/01_before/state.json').read_text())
        def wrong_extension(tree):
            for n in tree.iter('node'):
                if n.get('resource-id') == fm.PREFIX+'rename_item_extension':n.set('text','md')
        self.assertEqual(self.checker.check('filemanager_2015_rename_ready',mutate(ready,wrong_extension))['status'],'false')
        transient = json.loads((ARTIFACT/'calibration/files-12-renamed-review/final/state.json').read_text())
        self.assertEqual(self.checker.check('filemanager_2015_handoff',transient)['status'],'false')
        # Synthetic removal models the animation ending, not a second device
        # observation. Real stable handoff is verified by standalone replays.
        def animation_finished(tree):
            for parent in tree.iter('node'):
                for child in list(parent):
                    if child.get('resource-id') == fm.PREFIX+'action_mode_bar':parent.remove(child)
        self.assertEqual(self.checker.check('filemanager_2015_handoff',mutate(transient,animation_finished))['status'],'true')


if __name__=='__main__':unittest.main()
