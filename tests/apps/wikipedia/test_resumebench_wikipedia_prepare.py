"""No-device preparation lifecycle and synthetic UI guards.

These synthetic selectors test navigation mechanics, not current-device UI
calibration. Real selectors and captured UI evidence are calibrated by root.
"""
from copy import deepcopy
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

from scripts.wikipedia import prepare
from tests.apps.wikipedia.test_resumebench_wikipedia_evidence import connection, seed
from tests.paths import TESTS_ROOT


PROFILE = {name: {'resource-id': 'org.wikipedia:id/test_' + name} for name in prepare.REQUIRED_SELECTORS}


def xml(*nodes):
    root = ET.Element('hierarchy')
    for name, attrs in nodes:
        ET.SubElement(root, 'node', {**PROFILE[name], **attrs})
    return ET.tostring(root, encoding='unicode')


def captured(*nodes, activity=prepare.PAGE_ACTIVITY):
    return {'xml': xml(*nodes), 'directory': 'fake-ui-directory', 'activity': [activity]}


class WikipediaPreparationTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(); self.addCleanup(self.directory.cleanup)
        self.output = Path(self.directory.name)
        self.device = Mock(adb_path='adb-test', serial='test-device')
        self.device._shell.return_value = b''
        self.report = {}

    def worker(self, task=2026):
        return prepare.WikipediaPreparer(self.device, task, self.output, self.report, selectors=PROFILE)

    def baseline(self, task=2026):
        db = connection()
        try:
            return seed(db, task)[1]
        finally:
            db.close()

    def test_cli_contract_and_default_manifest_location(self):
        args = prepare.build_parser().parse_args(['--task-id', '2027', '--state', 'entry', '--output-dir', 'report',
                         '--seed-owned-list', '--appium-url', 'http://localhost:7777', '--device', 'test-device'])
        self.assertEqual(args.task_id, 2027)
        self.assertEqual(args.state, 'entry')
        self.assertTrue(args.seed_owned_list)
        self.assertEqual(args.appium_url, 'http://localhost:7777')
        self.assertIsNone(args.manifest)
        self.assertTrue(str(prepare.ROOT / '.runtime/fixtures/wikipedia' / f'{args.task_id}.json').endswith('wikipedia/2027.json'))

    def test_uncalibrated_profile_fails_before_device_operation(self):
        with patch.object(prepare, 'SELECTORS', None), self.assertRaises(prepare.PreparationError):
            prepare.WikipediaPreparer(self.device, 2026, self.output, self.report)
        self.device.assert_not_called()
        self.device._shell.assert_not_called()

    def test_initial_owned_creation_requires_explicit_flag(self):
        worker = self.worker()
        with patch.object(prepare, 'prepare_wikipedia_fixture') as fixture, self.assertRaises(prepare.PreparationError):
            worker.run('baseline', manifest_path=self.output / 'missing.json')
        fixture.assert_not_called(); self.device._shell.assert_not_called()

    def test_force_stop_precedes_fixture_and_navigation_preserves_business(self):
        worker = self.worker(); baseline = self.baseline()
        fixture_result = {'manifest_path': 'owned.json', 'after': baseline}
        def fixture(*args, **kwargs):
            self.device._shell.assert_called_once()
            self.assertEqual(self.device._shell.call_args.args, ('am', 'force-stop', 'org.wikipedia'))
            self.assertFalse(kwargs['reset'])
            return fixture_result
        with patch.object(prepare, 'prepare_wikipedia_fixture', side_effect=fixture), patch.object(prepare, 'read_wikipedia_snapshot', return_value=baseline), \
             patch.object(worker, 'open_home'), patch.object(worker, 'prepare_search_widget') as warmup, \
             patch.object(worker, 'open_explore', return_value={'directory': 'explore'}):
            worker.run('baseline', manifest_path=self.output / 'owned.json', seed_owned_list=True)
        warmup.assert_called_once()
        self.assertEqual(self.report['persisted_check']['status'], 'true')
        self.assertTrue(self.report['navigation_preserved_business_inventory'])
        self.assertEqual(json.loads((self.output / 'final-snapshot.json').read_text())['task_id'], 2026)

    def test_existing_manifest_resets_and_entry_routes_are_distinct(self):
        for task in (2026, 2027):
            worker = self.worker(task); baseline = self.baseline(task)
            manifest = self.output / f'{task}.json'; manifest.write_text('{}')
            with patch.object(prepare, 'prepare_wikipedia_fixture', return_value={'manifest_path': str(manifest), 'after': baseline}) as fixture, \
                 patch.object(prepare, 'read_wikipedia_snapshot', return_value=baseline), patch.object(worker, 'open_home'), \
                 patch.object(worker, 'prepare_search_widget') as warmup, \
                 patch.object(worker, 'open_explore') as explore, patch.object(worker, 'open_inbox') as inbox, \
                 patch.object(worker, 'open_article_search', return_value={'directory': 'article'}) as search, \
                 patch.object(worker, 'click') as click, patch.object(worker, 'wait', return_value={'directory': 'article'}):
                worker.run('entry', manifest_path=manifest)
            self.assertTrue(fixture.call_args.kwargs['reset'])
            if task == 2026:
                warmup.assert_called_once()
                explore.assert_called_once(); search.assert_called_once(); inbox.assert_not_called()
            else:
                warmup.assert_not_called()
                inbox.assert_called_once(); explore.assert_not_called(); search.assert_not_called()
                click.assert_called_once_with('article_row_title', text='Golden Gate Bridge')

    def test_navigation_cannot_silently_change_other_business_members(self):
        worker = self.worker(); baseline = self.baseline()
        changed = deepcopy(baseline); changed['tables']['ReadingList'][0]['description'] = 'changed'
        with patch.object(prepare, 'prepare_wikipedia_fixture', return_value={'manifest_path': 'owned.json', 'after': baseline}), \
             patch.object(prepare, 'read_wikipedia_snapshot', return_value=changed), patch.object(worker, 'open_home'), \
             patch.object(worker, 'prepare_search_widget'), \
             patch.object(worker, 'open_explore', return_value={'directory': 'explore'}), self.assertRaises(prepare.PreparationError):
            worker.run('baseline', manifest_path=self.output / 'owned.json', seed_owned_list=True)
        self.assertEqual(self.report['persisted_check']['status'], 'true')
        self.assertFalse(self.report['navigation_preserved_business_inventory'])

    def test_explore_guard_requires_selected_tab_not_only_label(self):
        worker = self.worker()
        nodes = [('explore_tab', {}), ('saved_tab', {}), ('search_tab', {})]
        self.assertFalse(worker.is_explore(ET.fromstring(xml(*nodes))))
        self.assertTrue(worker.is_explore(ET.fromstring(xml(*nodes, ('explore_selected', {})))))
        self.assertFalse(worker.is_explore(ET.fromstring(xml(*nodes, ('explore_selected', {}), ('search_input', {})))))

    def test_article_guard_requires_body_and_no_preview_but_does_not_infer_membership(self):
        nodes = [('article_search', {}), ('article_save', {}),
                 ('article_body', {'text': 'Golden Gate Bridge'})]
        for task in (2026, 2027):
            worker = self.worker(task)
            self.assertTrue(worker.is_article(ET.fromstring(xml(*nodes))))
            self.assertFalse(worker.is_article(ET.fromstring(xml(*nodes[:-1]))))
            self.assertFalse(worker.is_article(ET.fromstring(xml(*nodes, nodes[0]))))
            self.assertFalse(worker.is_article(ET.fromstring(xml(*nodes, ('article_preview', {})))))

    def test_inbox_guard_requires_owned_title_and_both_articles(self):
        worker = self.worker(2027)
        nodes = [('reading_list_header', {'text': 'ResumeBench 2027 Inbox'}),
                 ('article_row_title', {'text': 'Golden Gate Bridge'}), ('article_row_title', {'text': 'San Francisco'})]
        self.assertTrue(worker.is_inbox(ET.fromstring(xml(*nodes))))
        self.assertFalse(worker.is_inbox(ET.fromstring(xml(*nodes[:-1]))))
        self.assertFalse(worker.is_inbox(ET.fromstring(xml(('reading_list_header', {'text': 'Wrong Inbox'}), *nodes[1:]))))

    def test_search_opens_exact_result_without_deep_link_or_saving(self):
        worker = self.worker()
        self.device.capture.side_effect = [captured(('search_open', {}), activity=prepare.HOME_ACTIVITY),
            captured(('search_input', {}), activity=prepare.SEARCH_ACTIVITY),
            captured(('search_result_title', {'text': 'Golden Gate Bridge'}), activity=prepare.SEARCH_ACTIVITY),
            captured(('article_search', {}), ('article_save', {}),
                     ('article_body', {'text': 'Golden Gate Bridge'}))]
        worker.open_article_search()
        actions = [call.args[0] for call in self.device.execute_control.call_args_list]
        self.assertEqual([a['op'] for a in actions], ['click', 'click', 'input', 'click'])
        self.assertEqual(actions[2]['text'], 'Golden Gate Bridge')
        self.assertNotIn('article_save', json.dumps(actions))
        self.device._shell.assert_not_called()

    def test_restored_article_returns_home_through_back_only(self):
        worker = self.worker()
        self.device.capture.side_effect = [captured(('article_body', {'text': 'San Francisco'})),
                                           captured(('explore_tab', {}), ('saved_tab', {}))]
        worker.open_home()
        self.assertEqual([call.args[0]['op'] for call in self.device.execute_control.call_args_list], ['activate_app', 'back'])

    def test_actual_home_article_and_preview_guards_match_captured_calibration(self):
        selectors = {name: attrs or PROFILE[name] for name, attrs in prepare.SELECTORS.items()}
        worker = prepare.WikipediaPreparer(self.device, 2026, self.output, self.report, selectors=selectors)
        fixtures = TESTS_ROOT / 'fixtures/wikipedia'
        self.assertTrue(worker.is_explore(ET.parse(fixtures / 'home.xml').getroot()))
        self.assertTrue(worker.is_article(ET.parse(fixtures / 'bridge-article.xml').getroot()))
        self.assertTrue(worker.is_article(ET.parse(fixtures / 'bridge-without-body-children.xml').getroot()))
        self.assertFalse(worker.is_article(ET.parse(fixtures / 'san-francisco-preview.xml').getroot()))
        self.assertFalse(worker.is_article(ET.parse(fixtures / 'bridge-search-results.xml').getroot()))

    def test_actual_article_without_heading_and_with_nested_webviews_is_valid(self):
        worker = prepare.WikipediaPreparer(self.device, 2026, self.output, self.report)
        path = TESTS_ROOT / 'fixtures/wikipedia/bridge-without-heading.xml'
        source = path.read_text()
        tree = ET.fromstring(source)
        self.assertFalse(any(n.get('class') == 'android.view.View' and n.get('text') == 'Golden Gate Bridge'
                             for n in tree.iter()))
        self.assertEqual(sum(n.get('class') == 'android.webkit.WebView' for n in tree.iter()), 2)
        self.assertTrue(worker.is_article(tree))
        self.device.capture.side_effect = [
            {'xml': source, 'directory': 'article', 'activity': [prepare.PAGE_ACTIVITY]},
            {'xml': (path.parent / 'home.xml').read_text(), 'directory': 'home', 'activity': [prepare.HOME_ACTIVITY]}]
        worker.open_home()
        self.assertEqual([call.args[0]['op'] for call in self.device.execute_control.call_args_list], ['activate_app', 'back'])
        for node in tree.iter():
            if node.get('class') == 'android.webkit.WebView' and node.get('text') == 'Golden Gate Bridge':
                node.set('text', 'San Francisco')
        self.assertFalse(worker.is_article(tree))

    def test_main_records_constructor_preflight_navigation_and_close_failures(self):
        for stage in ('constructor', 'preflight', 'run', 'close', 'success'):
            with self.subTest(stage=stage):
                output = self.output / stage
                device = Mock()
                device.preflight.return_value = {'status': 'ok'}
                worker = Mock(deadline=12345)
                if stage == 'preflight': device.preflight.side_effect = RuntimeError('preflight failed')
                if stage == 'run': worker.run.side_effect = RuntimeError('navigation failed')
                if stage == 'close': device.close.side_effect = RuntimeError('close failed')
                with patch.object(prepare, 'AppiumDevice', side_effect=RuntimeError('create failed') if stage == 'constructor' else None,
                                  return_value=device), patch.object(prepare, 'WikipediaPreparer', return_value=worker), redirect_stdout(io.StringIO()):
                    code = prepare.main(['--task-id', '2026', '--output-dir', str(output)])
                report = json.loads((output / 'result.json').read_text())
                self.assertEqual(code, 0 if stage == 'success' else 1)
                self.assertEqual(report['model_calls'], 0)
                self.assertFalse(report['entry_is_evaluation_baseline'])
                if stage == 'constructor':
                    self.assertEqual(report['session_cleanup']['status'], 'not_created')
                else:
                    device.close.assert_called_once()
                if stage == 'close':
                    self.assertEqual(report['session_cleanup']['status'], 'error')


if __name__ == '__main__':
    unittest.main()
