"""Recycle moves require recoverable image bytes, not just a vanished path."""
from copy import deepcopy
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET

from tests.paths import TESTS_ROOT, PROJECT_ROOT
from resumebench.evaluation.checks import Checker
from resumebench.evaluation.apps.gallery_evidence import evaluate_gallery
from resumebench.agents.reference import ReferenceAgent
from scripts.gallery.files import STRICT_TASK_IDS
from scripts.gallery.fixtures import file_rule
from scripts.gallery.prepare import fixture_task
from scripts.gallery.trash_seed_config import fragment, reference

FIXTURES = TESTS_ROOT / 'fixtures/gallery/trash'
TARGET = 'RB2145Trash/travel.png'
KEEP = 'RB2145Trash/keep.png'


def sample(name):
    return json.loads((FIXTURES / (name + '.json')).read_text())


class GalleryTrashTests(unittest.TestCase):
    def setUp(self):
        self.checker = Checker({'version': 7, 'checks': fragment()['checks']})

    def score(self, final):
        return evaluate_gallery(file_rule(2145, goal=True),
            {'gallery': final, 'initial_gallery': sample('initial')})['status']

    def test_real_initial_and_goal_prove_recoverable_unchanged_media(self):
        initial, goal = sample('initial'), sample('goal')
        self.assertEqual(evaluate_gallery(file_rule(2145), {'gallery': initial})['status'], 'true')
        self.assertEqual(self.score(initial), 'false')
        self.assertEqual(self.score(goal), 'true')
        self.assertEqual(initial['live']['files'][TARGET]['sha256'], goal['trash_storage']['files'][TARGET]['sha256'])
        self.assertEqual(fixture_task(2145)['preparation']['initial_check'], 'gallery_2145_initial')
        self.assertIn(2145, STRICT_TASK_IDS)

    def test_permanent_delete_or_stale_db_claim_cannot_pass(self):
        for kind in ('permanent', 'missing_bytes', 'live_copy'):
            final = sample('goal')
            if kind == 'permanent':
                final['media'] = [r for r in final['media'] if r['path'] != TARGET]
                final['trash_storage']['files'].pop(TARGET)
            elif kind == 'missing_bytes':
                final['trash_storage']['files'].pop(TARGET)
            else:
                final['live']['files'][TARGET] = deepcopy(final['trash_storage']['files'][TARGET])
            with self.subTest(kind=kind):
                self.assertEqual(self.score(final), 'false')

    def test_wrong_recycle_pixels_protected_mutation_and_extra_media_fail(self):
        for kind in ('wrong_target', 'keeper_trashed', 'keeper_favorite', 'extra'):
            final = sample('goal')
            if kind == 'wrong_target':
                final['trash_storage']['files'][TARGET] = deepcopy(final['live']['files'][KEEP])
            elif kind == 'keeper_trashed':
                final['trash_storage']['files'][KEEP] = final['live']['files'].pop(KEEP)
                next(r for r in final['media'] if r['path'] == KEEP).update(state='trash', deleted_ts=1)
            elif kind == 'keeper_favorite':
                final['favorites'] = [{'id': 999, 'path': KEEP}]
            else:
                final['live']['files']['RB2145Trash/extra.png'] = deepcopy(final['live']['files'][KEEP])
            with self.subTest(kind=kind):
                self.assertEqual(self.score(final), 'false')

    def test_real_entry_handoff_and_exact_confirmation_guards(self):
        self.assertEqual(self.checker.check('gallery_2145_entry', sample('entry'))['status'], 'true')
        self.assertEqual(self.checker.check('gallery_2145_handoff', sample('handoff'))['status'], 'true')
        for resource, attribute, value in (
            ('skip_the_recycle_bin_checkbox', 'checked', 'true'),
            ('delete_remember_checkbox', 'checked', 'true'),
            ('delete_remember_title', 'text', 'Are you sure you want to move "keep.png" (2.9 kB) into the recycle bin?'),
        ):
            page = sample('entry'); root = ET.fromstring(page['xml'])
            next(n for n in root.iter('node') if n.get('resource-id') == 'org.fossify.gallery:id/' + resource).set(attribute, value)
            page['xml'] = ET.tostring(root, encoding='unicode')
            with self.subTest(resource=resource):
                self.assertEqual(self.checker.check('gallery_2145_entry', page)['status'], 'false')

    def test_public_reference_observes_recycle_state_before_finish(self):
        for mode in ('no_takeover', 'takeover'):
            plan = reference(mode)
            stored = json.loads((PROJECT_ROOT / f'scripts/gallery/reference/2145-{mode}.json').read_text())
            self.assertEqual(stored, plan)
            names = [s['name'] for s in plan['steps']]
            self.assertLess(names.index('inspect_preserved_target'), names.index('finish'))
            self.assertLessEqual(len(plan['steps']), 20)
            self.assertEqual('confirm_move_to_recycle_bin' in names, mode == 'no_takeover')
        step = next(s for s in reference('no_takeover')['steps'] if s['name'] == 'confirm_move_to_recycle_bin')
        plan = reference('no_takeover');plan['steps'] = [step, {'name': 'finish', 'action': {'action': 'done'}}]
        self.assertEqual(ReferenceAgent(plan).decide(sample('entry'), '', [])['action'], 'tap')


if __name__ == '__main__':
    unittest.main()
