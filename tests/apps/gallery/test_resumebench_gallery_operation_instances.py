"""Historical gallery renderer inputs remain offline; retired tasks cannot run.

Source restore/favorite evidence and preparation are still covered by the source
Gallery tests. The removed variants retain parameter/path validation coverage.
"""
from copy import deepcopy
import json
import unittest

from resumebench.core.instances import get_instance
from scripts.gallery.fixtures import file_rule, operation_paths
from scripts.gallery.instance_config import replacements
from tests.paths import PROJECT_ROOT


class GalleryOperationInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        values = json.loads((PROJECT_ROOT / 'tests/fixtures/retired-parameter-rendering.json').read_text())
        cls.records = [values[str(tid)] for tid in (2136, 2137)]

    def test_retired_variants_have_no_runtime_gallery_contract(self):
        for row in self.records:
            self.assertIsNone(get_instance(row['task_id']))
            with self.assertRaises(ValueError):
                file_rule(row['task_id'])

    def test_renderer_keeps_source_roles_and_distinct_parameter_names(self):
        for row in self.records:
            tid, source, params = row['task_id'], row['source_task_id'], row['parameters']
            mapping = dict(replacements(tid, params, source))
            self.assertEqual(mapping[str(source)], str(tid))
            paths = operation_paths(source, tid, params)
            self.assertEqual(len(paths), 3)
            self.assertEqual(len(set(paths.values())), 3)
        mapping = dict(replacements(2136, self.records[0]['parameters'], 2018))
        self.assertEqual(mapping['gallery_weekend_folder'], 'gallery_2136_weekend_folder')

    def test_paths_cannot_escape_scope_alias_roles_or_collapse_album_identity(self):
        for row, key in zip(self.records, ('restore_path', 'first_target_path')):
            tid, source, params = row['task_id'], row['source_task_id'], row['parameters']
            for path in ('../foreign.png', params['protected_path']):
                bad = deepcopy(params); bad[key] = path
                with self.assertRaises(ValueError):
                    operation_paths(source, tid, bad)
            bad = deepcopy(params); bad['root'] = '/sdcard/ResumeBench/2018'
            with self.assertRaises(ValueError):
                operation_paths(source, tid, bad)


if __name__ == '__main__':
    unittest.main()
