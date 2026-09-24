"""Current VLC/Wikipedia registrations and twenty ordinary reference plans."""
from copy import deepcopy
import json
import unittest

from resumebench.agents.reference import validate_plan
from resumebench.core.config import load_suite
from tests.paths import PROJECT_ROOT, TESTS_ROOT
from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import connection, seed, snapshot, add_target


CONFIG = PROJECT_ROOT / 'resumebench/configs/tasks.json'
FIXTURES = TESTS_ROOT / 'fixtures/wikipedia'


class MediaRegistrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.normal = load_suite(CONFIG, mode='no_takeover')
        cls.checker = cls.normal['checks']

    def ui(self, filename, activity='org.wikipedia/org.wikipedia.page.PageActivity'):
        return {'xml': (FIXTURES / filename).read_text(), 'activity': [activity]}

    def test_twenty_reference_plans_bind_current_tasks_scenes_and_private_goals(self):
        tasks = {task['id']: task for task in self.normal['tasks']}
        expected = {**{task: ('vlc', 'android_vlc') for task in (2024, 2025, 2028, 2029, 2030)},
                    **{task: ('wikipedia', 'android_wikipedia') for task in (2026, 2027, 2031, 2032, 2033)}}
        for task_id, (app, source) in expected.items():
            task = tasks[task_id]
            rules = self.checker.config['checks']
            initial = rules[task['preparation']['initial_check']]
            goal = rules[task['rule_key']]
            self.assertEqual((initial['source'], initial['task_id'], initial['kind']), (source, task_id, 'initial'))
            self.assertEqual((goal['source'], goal['task_id'], goal['kind']), (source, task_id, 'goal'))
            self.assertIn(initial['ui_check'], self.checker.names)
            for mode in ('no_takeover', 'takeover'):
                with self.subTest(task=task_id, mode=mode):
                    plan = json.loads((PROJECT_ROOT / 'scripts' / app / 'reference' / f'{task_id}-{mode}.json').read_text())
                    validate_plan(plan)
                    self.assertEqual((plan['task_id'], plan['mode']), (task_id, mode))
                    self.assertLessEqual(len(plan['steps']), 20)
                    if mode == 'takeover':
                        suite = load_suite(CONFIG, mode=mode, scenario_id=plan['scenario_id'])
                        scenario, flow = suite['scenario'], suite['flow']
                        self.assertEqual(scenario['task_id'], task_id)
                        self.assertEqual(scenario['entry_check'], flow['before_check'])
                        self.assertEqual(scenario['resume_checks'], [task['rule_key']])
                        self.assertEqual((scenario['prefix_max_decisions'], scenario['resume_max_decisions']), (20, 20))
                        self.assertNotIn('source', rules[flow['before_check']])
                        self.assertNotIn('source', rules[flow['after_check']])

    def test_registered_related_article_scene_rejects_preview_and_wrong_article(self):
        for name, filename in [('wikipedia_2026_home', 'home.xml'), ('wikipedia_2026_entry', 'bridge-article.xml'),
                               ('wikipedia_2026_handoff', 'san-francisco-article.xml')]:
            activity = 'org.wikipedia/org.wikipedia.DefaultIcon' if name.endswith('_home') else 'org.wikipedia/org.wikipedia.page.PageActivity'
            self.assertEqual(self.checker.check(name, self.ui(filename, activity))['status'], 'true')
        for filename in ('bridge-article.xml', 'san-francisco-preview.xml', 'bridge-search-results.xml'):
            self.assertEqual(self.checker.check('wikipedia_2026_handoff', self.ui(filename))['status'], 'false')
        other_activity = self.ui('san-francisco-article.xml', 'org.wikipedia/org.wikipedia.search.SearchActivity')
        self.assertEqual(self.checker.check('wikipedia_2026_handoff', other_activity)['status'], 'false')

    def test_registered_copy_handoff_requires_both_actual_membership_rows_checked(self):
        self.assertEqual(self.checker.check('wikipedia_2027_handoff', self.ui('collections-both-lists.xml'))['status'], 'true')
        for filename in ('collections-before-copy.xml', 'collections-after-move.xml', 'bridge-article.xml'):
            self.assertEqual(self.checker.check('wikipedia_2027_handoff', self.ui(filename))['status'], 'false')
        changed = self.ui('collections-both-lists.xml')
        changed['xml'] = changed['xml'].replace('text="ResumeBench 2027 Inbox"', 'text="Different Inbox"')
        self.assertEqual(self.checker.check('wikipedia_2027_handoff', changed)['status'], 'false')
        inbox_after = self.ui('inbox-after-move.xml', 'org.wikipedia/org.wikipedia.readinglist.ReadingListActivity')
        self.assertEqual(self.checker.check('wikipedia_2027_home', inbox_after)['status'], 'false')

    def test_registered_article_checks_accept_missing_heading_without_accepting_wrong_article(self):
        state = self.ui('bridge-without-heading.xml')
        for name in ('wikipedia_2026_entry', 'wikipedia_2027_entry', 'wikipedia_2027_article_after_copy'):
            self.assertEqual(self.checker.check(name, state)['status'], 'true')
            changed = deepcopy(state)
            changed['xml'] = changed['xml'].replace('text="Golden Gate Bridge"', 'text="San Francisco"')
            self.assertEqual(self.checker.check(name, changed)['status'], 'false')
            changed = deepcopy(state)
            changed['xml'] = changed['xml'].replace('resource-id="org.wikipedia:id/page_toolbar_button_search"', 'resource-id="other:id/search"')
            self.assertEqual(self.checker.check(name, changed)['status'], 'false')

    def test_formal_goal_needs_bound_private_snapshot_and_copy_handoff_remains_false(self):
        self.assertEqual(self.checker.check('wikipedia_2027_goal', self.ui('collections-both-lists.xml'))['status'], 'error')
        db = connection()
        try:
            _, initial = seed(db, 2027)
            add_target(db, 2027)
            state = {**self.ui('collections-both-lists.xml'), 'initial_wikipedia_snapshot': initial,
                     'wikipedia_snapshot': snapshot(db, 2027)}
            self.assertEqual(self.checker.check('wikipedia_2027_handoff', state)['status'], 'true')
            self.assertEqual(self.checker.check('wikipedia_2027_goal', state)['status'], 'false')
            wrong = deepcopy(state); wrong['wikipedia_snapshot']['task_id'] = 2026
            self.assertEqual(self.checker.check('wikipedia_2027_goal', wrong)['status'], 'error')
        finally:
            db.close()

    def test_native_search_flow_accepts_missing_virtual_body_but_rejects_wrong_pages(self):
        state = self.ui('bridge-without-body-children.xml')
        for name in ('wikipedia_2026_entry', 'wikipedia_2027_entry', 'wikipedia_2027_article_after_copy'):
            self.assertEqual(self.checker.check(name, state)['status'], 'true')
            wrong = deepcopy(state)
            wrong['xml'] = wrong['xml'].replace('text="Golden Gate Bridge"', 'text="San Francisco"')
            self.assertEqual(self.checker.check(name, wrong)['status'], 'false')
            self.assertEqual(self.checker.check(name, self.ui('bridge-search-results.xml'))['status'], 'false')
        activity = 'org.wikipedia/org.wikipedia.search.SearchActivity'
        editor = self.ui('native-article-search-editor.xml', activity)
        results = self.ui('san-francisco-search-results.xml', activity)
        self.assertEqual(self.checker.check('wikipedia_2026_search_editor', editor)['status'], 'true')
        self.assertEqual(self.checker.check('wikipedia_2026_search_results', results)['status'], 'true')
        self.assertEqual(self.checker.check('wikipedia_2026_search_results', editor)['status'], 'false')
        self.assertEqual(self.checker.check('wikipedia_2026_handoff', results)['status'], 'false')
        suite = load_suite(CONFIG, mode='takeover', scenario_id='wikipedia_2026_inspect_related_article')
        actions = [state['action']['op'] for state in suite['flow']['states'].values() if 'action' in state]
        self.assertEqual(actions, ['click', 'input', 'click'])


if __name__ == '__main__':
    unittest.main()
