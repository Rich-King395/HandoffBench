"""Directory parameter ownership and final-state semantics."""
from copy import deepcopy
import unittest
from scripts.file_fixture import instance_file_spec, _spec, FixtureError
from scripts.filemanager.directory_instances import build
from scripts.filemanager.seed_operations import build as seed
from resumebench.core.instances import get_instance
from resumebench.evaluation.checks import Checker
from tests.apps.filemanager.test_resumebench_filemanager_operations import snapshot


class DirectoryInstances(unittest.TestCase):
    def setUp(self):
        self.record = get_instance(2158)

    def test_forbids_path_escape_wrong_root_and_widened_cleanup(self):
        for field, value in [('target_directory','../2157'),('root','/sdcard/ResumeBench/2143'),
                             ('allowed_directories',['.','Receipts','Other'])]:
            bad = deepcopy(self.record); bad['parameters'][field] = value
            with self.subTest(field=field), self.assertRaises(FixtureError):
                instance_file_spec(bad)
        spec = instance_file_spec(self.record)
        with self.assertRaises(FixtureError):
            _spec('emulator-5556', 2158, spec['files'], spec['directories'], spec['allowed_paths'],
                  allowed_directories=['.','Receipts','Other'])

    def test_requires_own_empty_folder_and_preserved_file(self):
        fragment=seed()
        base={name:{name:fragment[name]} for name in ('tasks','recipes','checks','flows','locators')}
        base['scenarios']=fragment['scenarios']
        generated=build(base,self.record)
        checker=Checker({'version':6,'checks':generated['checks']})
        for dirs,files,expected in [(['.','Receipts'],None,'true'),(['.','Reports'],None,'false'),
                                   (['.','Receipts'],{'keep.txt':'changed'},'false'),
                                   (['.','Receipts'],{'keep.txt':'Keep this document unchanged.','Receipts/x.txt':'extra'},'false')]:
            with self.subTest(dirs=dirs,files=files):
                state={'xml':'<hierarchy/>','activity':[], 'android_files':snapshot(2158,files,dirs),
                       'initial_android_files':snapshot(2158)}
                self.assertEqual(checker.check('filemanager_2158_goal',state)['status'],expected)

if __name__=='__main__':unittest.main()
