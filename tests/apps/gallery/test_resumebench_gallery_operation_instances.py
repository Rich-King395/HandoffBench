"""Restore/favorite parameter adaptation preserves exact objects and recovery state."""
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import yaml

from resumebench.core.instances import get_instance
from resumebench.evaluation.apps import gallery_evidence as ge
from scripts.gallery import files as fixture, prepare as prep
from scripts.gallery.fixtures import (PATHS, DIRECTORIES, assets, allowed_assets, file_rule,
                                    operation_paths)
from scripts.gallery.instance_config import build, replacements, _replace
from tests.apps.gallery.test_resumebench_gallery_prepare import GalleryDevice
from tests.apps.gallery.test_resumebench_gallery_round2 import Round2MemoryDevice
from tests.apps.gallery.test_resumebench_gallery_round2_prepare import page
from tests.paths import PROJECT_ROOT


def snapshot(tid, *, goal=False, checkpoint=False):
    rule = file_rule(tid, goal=goal, checkpoint=checkpoint)
    live, trash, rows, favorites = {}, {}, [], []
    for index, (path, spec) in enumerate(rule['media'].items(), 1):
        metadata = ge.image_metadata(allowed_assets(tid)[path])
        (live if spec['state'] == 'live' else trash)[path] = metadata
        rows.append({'id': index, 'path': path, 'state': spec['state'],
                     'deleted_ts': 100 if spec['state'] == 'trash' else 0,
                     'favorite': 0, 'type': 1, 'size': metadata['bytes']})
        if spec.get('favorite') == 1:
            favorites.append({'id': index, 'path': path})
    return {'status': 'ok', 'source': ge.SOURCE, 'package': ge.PACKAGE, 'root': rule['root'],
            'scope': ge.SCOPE, 'consistency': ge.CONSISTENCY,
            'live': {'directories': DIRECTORIES[tid], 'files': live},
            'trash_storage': {'directories': ['.', *sorted({str(Path(p).parent) for p in trash})] if trash else [],
                              'files': trash}, 'media': rows, 'favorites': favorites}


class RestoreDevice:
    """Reuse the existing source UI simulator with only declared names changed."""
    adb_path, serial = GalleryDevice.adb_path, GalleryDevice.serial

    def __init__(self, tid):
        self.tid, self.base = tid, GalleryDevice(2018)
        self.mapping = replacements(tid, get_instance(tid)['parameters'], 2018)

    def _shell(self, *args, **kwargs):
        return self.base._shell(*args, **kwargs)

    def capture(self, *args, **kwargs):
        return _replace(self.base.capture(*args, **kwargs), self.mapping, 2018, self.tid)

    def execute_control(self, action, **kwargs):
        reverse = [(new, old) for old, new in self.mapping if old != new]
        return self.base.execute_control(_replace(action, reverse, self.tid, 2018), **kwargs)

    def evidence(self, adb, serial, root, **kwargs):
        assert root == f'/sdcard/ResumeBench/{self.tid}'
        evidence = self.base.evidence(adb, serial, '/sdcard/ResumeBench/2018', **kwargs)
        evidence = _replace(evidence, self.mapping, 2018, self.tid)
        evidence['favorites'] = []
        return evidence


class GalleryOperationInstanceTests(unittest.TestCase):
    def score(self, tid, current, initial=None):
        return ge.evaluate_gallery(file_rule(tid, goal=True),
            {'gallery': current, 'initial_gallery': initial or snapshot(tid)})['status']

    def test_restore_requires_exact_target_and_preserves_deleted_and_live_protection(self):
        tid, paths = 2136, PATHS[2136]
        self.assertEqual(self.score(tid, snapshot(tid)), 'false')
        final = snapshot(tid, goal=True)
        self.assertEqual(self.score(tid, final), 'true')
        # Gallery may retain an inactive original private mirror after restoring.
        final['trash_storage']['files'][paths['restore']] = deepcopy(final['live']['files'][paths['restore']])
        self.assertEqual(self.score(tid, final), 'true')
        for role in ('keep_deleted', 'weekend'):
            wrong = snapshot(tid, goal=True)
            row = next(r for r in wrong['media'] if r['path'] == paths[role])
            source, dest = ('trash_storage', 'live') if role == 'keep_deleted' else ('live', 'trash_storage')
            row.update(state='live' if dest == 'live' else 'trash', deleted_ts=0 if dest == 'live' else 100)
            wrong[dest]['files'][paths[role]] = wrong[source]['files'].pop(paths[role])
            parent = str(Path(paths[role]).parent)
            if parent not in wrong[dest]['directories']: wrong[dest]['directories'].append(parent)
            self.assertEqual(self.score(tid, wrong), 'false')
        for role, section in (('restore', 'live'), ('keep_deleted', 'trash_storage'), ('weekend', 'live')):
            wrong = snapshot(tid, goal=True)
            wrong[section]['files'][paths[role]]['sha256'] = '0' * 64
            self.assertEqual(self.score(tid, wrong), 'false')
        wrong = snapshot(tid, goal=True)
        wrong['media'].append({**deepcopy(wrong['media'][0]), 'id': 10})
        self.assertEqual(self.score(tid, wrong), 'false')
        wrong = snapshot(tid, goal=True)
        wrong['favorites'].append({'id': 10, 'path': paths['weekend']})
        self.assertEqual(self.score(tid, wrong), 'false')

    def test_favorites_recheck_both_targets_and_reject_wrong_duplicate_or_missing_evidence(self):
        tid, paths = 2137, PATHS[2137]
        for kwargs in ({}, {'checkpoint': True}):
            self.assertEqual(self.score(tid, snapshot(tid, **kwargs)), 'false')
        self.assertEqual(self.score(tid, snapshot(tid, goal=True)), 'true')
        for path in (paths['keep'], paths['target_a']):
            wrong = snapshot(tid, goal=True)
            wrong['favorites'].append({'id': 10, 'path': path})
            self.assertEqual(self.score(tid, wrong), 'false')
        wrong = snapshot(tid, goal=True)
        wrong['favorites'] = [{'id': 1, 'path': paths['target_b']}]
        self.assertEqual(self.score(tid, wrong), 'false')
        wrong = snapshot(tid, goal=True)
        wrong['live']['files'][paths['keep']]['sha256'] = '0' * 64
        self.assertEqual(self.score(tid, wrong), 'false')
        for tid in (2136, 2137):
            wrong = snapshot(tid, goal=True)
            del wrong['favorites']
            with self.assertRaises(ge.GalleryEvidenceError): self.score(tid, wrong)
            with self.assertRaises(ge.GalleryEvidenceError): self.score(tid, {'status': 'error'})

    def test_restore_prepare_reuses_ui_only_deletion_for_baseline_and_entry(self):
        for state in ('baseline', 'entry'):
            with self.subTest(state=state), tempfile.TemporaryDirectory() as directory:
                device, report = RestoreDevice(2136), {}
                worker = prep.GalleryPreparer(device, 2136, directory, report)
                with patch.object(prep, 'prepare_gallery_files', return_value={'status': 'ok'}), \
                     patch.object(prep, 'read_gallery_snapshot', side_effect=device.evidence):
                    worker.run(state)
                self.assertEqual(report['final_check'], 'gallery_2136_' + ('initial' if state == 'baseline' else 'entry'))
                self.assertEqual(device.base.deleted, {'restore.png', 'keep_deleted.png'})
                self.assertEqual(device.base.state, 'main' if state == 'baseline' else 'album:Recycle bin')
                self.assertEqual(device.base.shells, [('am', 'start', '-W', '-n', prep.MAIN)])

    def test_favorite_entry_binds_the_star_to_picnic_and_keeps_baseline_distinct(self):
        record = get_instance(2137)
        state = _replace(page('favorite-a-entry'), replacements(2137, record['parameters'], 2022), 2022, 2137)
        with tempfile.TemporaryDirectory() as directory:
            worker = prep.GalleryPreparer(object(), 2137, directory, {})
            self.assertEqual(worker.checker.check('favorites_checkpoint', state)['status'], 'true')
            self.assertEqual(worker.checker.check('favorites_empty', state)['status'], 'false')
            wrong = deepcopy(state)
            wrong['xml'] = wrong['xml'].replace('picnic.png', 'SWAP').replace('museum.png', 'picnic.png').replace('SWAP', 'museum.png')
            self.assertEqual(worker.checker.check('favorites_checkpoint', wrong)['status'], 'false')
            for checkpoint in (False, True):
                current = {'gallery': snapshot(2137, checkpoint=checkpoint)}
                self.assertEqual(worker.checker.check('initial_media', current)['status'], 'false' if checkpoint else 'true')
                self.assertEqual(worker.checker.check('checkpoint_media', current)['status'], 'true' if checkpoint else 'false')

    def test_v2_ownership_resets_both_operations_without_touching_sibling_and_rejects_wrong_bytes(self):
        for tid in (2136, 2137):
            with self.subTest(tid=tid), tempfile.TemporaryDirectory() as directory:
                root, memory = Path(directory), Round2MemoryDevice()
                memory.manifest = root / 'seed/gallery_fixture_manifest.json'
                with patch.object(fixture, 'GalleryReader', side_effect=memory.reader), \
                     patch.object(fixture.subprocess, 'run', side_effect=memory.write):
                    seed = fixture.prepare_gallery_files('adb', 'emulator-5554', tid, root / 'seed')
                    manifest = Path(seed['manifest_path'])
                    self.assertEqual(json.loads(manifest.read_text())['version'], 2)
                    sibling = '/storage/emulated/0/ResumeBench/9999/foreign.png'
                    memory.files[sibling] = b'foreign'
                    memory.favorite_rows = [{'id': 1, 'path': next(iter(PATHS[tid].values()))}]
                    reset = fixture.prepare_gallery_files('adb', 'emulator-5554', tid, root / 'reset', reset=True, manifest_path=manifest)
                    self.assertEqual(reset['action'], 'reset')
                    self.assertEqual(memory.files[sibling], b'foreign')
                    self.assertEqual(memory.favorite_rows, [])
                    self.assertEqual(set(memory.mtimes.values()), {memory.device_seconds})
                    self.assertTrue(all('full_path IN (' in call[-1] and 'substr(' not in call[-1]
                                        for call in memory.calls if call[0] == 'sqlite3'))
                    owned = f'/storage/emulated/0/ResumeBench/{tid}/' + next(iter(PATHS[tid].values()))
                    memory.files[owned] = b'foreign bytes at owned name'
                    start = len(memory.calls)
                    with self.assertRaisesRegex(fixture.GalleryFixtureError, 'Unrecognized'):
                        fixture.prepare_gallery_files('adb', 'emulator-5554', tid, root / 'refused', reset=True, manifest_path=manifest)
                    self.assertFalse(any(c[0] in {'sqlite3', 'rm', 'rmdir', 'mkdir', 'touch'} for c in memory.calls[start:]))

    def test_generator_scopes_restore_locators_and_reference_modes_remain_under_budget(self):
        base = {name: yaml.safe_load((PROJECT_ROOT / 'resumebench/configs' / (name + ('.json' if name == 'tasks' else '.yaml'))).read_text())
                for name in ('tasks', 'scenarios', 'flows', 'locators', 'checks', 'recipes')}
        records = [get_instance(tid) for tid in (2136, 2137)]
        rendered = build(base, records)
        locator = rendered['locators']['gallery_2136_weekend_folder']
        self.assertIn('RB2136Weekend', locator['value'])
        self.assertNotIn('gallery_weekend_folder', rendered['locators'])
        for record, counts in zip(records, ((5, 8), (8, 12))):
            tid, source = record['task_id'], record['source_task_id']
            for mode, count in zip(('no_takeover', 'takeover'), counts):
                plan = json.loads((PROJECT_ROOT / f'scripts/gallery/reference/{tid}-{mode}.json').read_text())
                self.assertEqual((plan['task_id'], plan['mode'], len(plan['steps'])), (tid, mode, count))
                self.assertLessEqual(len(plan['steps']), 20)
                self.assertEqual(plan['steps'][-1]['action'], {'action': 'done'})
                if mode == 'takeover': self.assertEqual(plan['scenario_id'], record['scenario_id'])
                self.assertNotIn(str(source), json.dumps(plan))
            for suffix in ('initial', 'goal'):
                self.assertEqual(rendered['checks'][f'gallery_{tid}_{suffix}'], file_rule(tid, goal=suffix == 'goal',
                    ui_check=f'gallery_{tid}_home' if suffix == 'initial' else None))
        self.assertEqual(rendered['checks']['gallery_2137_replay_initial'],
                         file_rule(2137, checkpoint=True, ui_check='gallery_2137_entry'))

    def test_paths_cannot_escape_scope_alias_roles_or_collapse_album_identity(self):
        for tid, key in ((2136, 'restore_path'), (2137, 'first_target_path')):
            record = get_instance(tid)
            for path in ('../foreign.png', record['parameters']['protected_path']):
                bad = deepcopy(record['parameters']); bad[key] = path
                with self.assertRaises(ValueError): operation_paths(record['source_task_id'], tid, bad)
        for tid in (2136, 2137):
            record = get_instance(tid)
            bad = deepcopy(record['parameters']); bad['root'] = '/sdcard/ResumeBench/2018'
            with self.assertRaises(ValueError): operation_paths(record['source_task_id'], tid, bad)
        with self.assertRaises(ValueError): file_rule(9999)
        with self.assertRaises(ValueError): file_rule(2136, checkpoint=True)


if __name__ == '__main__':
    unittest.main()
