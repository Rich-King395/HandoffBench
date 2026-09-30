"""Observable finite takeover branches: no implicit action retries or guessing."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from resumebench.core.config import ConfigError, _flows
from resumebench.core.runner import RunRecorder
from resumebench.core.takeover import execute_takeover
from tests.core.test_resumebench_runner import FakeChecker, FakeDevice


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.flow = {
            'timeout_seconds': 2, 'before_check': 'full', 'after_check': 'original',
            'initial_state': 'full', 'max_transitions': 2,
            'states': {
                'full': {'check': 'full', 'action': {'op': 'click', 'target': 'undo'},
                         'next': ['short', 'original'], 'timeout_seconds': .02},
                'short': {'check': 'short', 'action': {'op': 'click', 'target': 'undo'},
                          'next': ['original'], 'timeout_seconds': .02},
                'original': {'check': 'original', 'terminal': True, 'timeout_seconds': .02},
            },
        }
        self.locators = {'undo': {'by': 'id', 'value': 'note:id/action_undo'}}
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)

    def validate(self, flow=None):
        return _flows({'version': 2, 'locators_file': 'locators.yaml',
                       'flows': {'undo': flow or self.flow}},
                      SimpleNamespace(names={'full', 'short', 'original'}, required_evidence=lambda _: []),
                      self.locators)['undo']

    def execute(self, transitions, results=None):
        device = FakeDevice('full', transitions)
        checks = {('full', 'full'): 'true', ('short', 'short'): 'true',
                  ('original', 'original'): 'true'}
        if results:
            checks.update(results)
        with patch('resumebench.core.takeover.time.sleep'):
            result = execute_takeover(device=device, checker=FakeChecker(checks), flow=self.validate(),
                                      recorder=RunRecorder(Path(self.temp.name) / 'run'))
        return device, result

    def test_single_transaction_undo_skips_intermediate_without_extra_click(self):
        device, result = self.execute(['original'])
        self.assertEqual(result['status'], 'VALID')
        self.assertEqual(result['visited_states'], ['full', 'original'])
        self.assertEqual(len(device.actions), 1)

    def test_character_undo_requires_verified_shorter_state_before_second_click(self):
        device, result = self.execute(['short', 'original'])
        self.assertEqual(result['status'], 'VALID')
        self.assertEqual(result['visited_states'], ['full', 'short', 'original'])
        self.assertEqual(len(device.actions), 2)

    def test_unchanged_screen_does_not_trigger_another_undo(self):
        device, result = self.execute(['full'])
        self.assertEqual(result['status'], 'TAKEOVER_INVALID')
        self.assertEqual(result['error']['type'], 'TimeoutError')
        self.assertEqual(len(device.actions), 1)

    def test_over_undo_or_foreign_text_stops_without_repair(self):
        device, result = self.execute(['empty'])
        self.assertEqual(result['status'], 'TAKEOVER_INVALID')
        self.assertEqual(len(device.actions), 1)

    def test_ambiguous_successors_do_not_choose_arbitrarily(self):
        device, result = self.execute(['original'], {('short', 'original'): 'true'})
        self.assertEqual(result['status'], 'TAKEOVER_INVALID')
        self.assertIn('Ambiguous', result['error']['message'])
        self.assertEqual(len(device.actions), 1)

    def test_any_successor_evidence_error_fails_closed(self):
        device, result = self.execute(['original'], {('short', 'original'): 'error'})
        self.assertEqual(result['status'], 'TAKEOVER_INVALID')
        self.assertEqual(len(device.actions), 1)

    def test_config_rejects_empty_duplicate_unknown_and_nonstring_branches(self):
        for successors in ([], ['short', 'short'], ['missing'], [None]):
            with self.subTest(successors=successors):
                flow = deepcopy(self.flow)
                flow['states']['full']['next'] = successors
                with self.assertRaises(ConfigError):
                    self.validate(flow)

    def test_cycle_with_terminal_exit_is_still_forbidden(self):
        flow = deepcopy(self.flow)
        flow['states']['short']['next'] = ['full', 'original']
        with self.assertRaisesRegex(ConfigError, 'acyclic'):
            self.validate(flow)

    def test_budget_must_cover_longest_declared_path(self):
        flow = deepcopy(self.flow)
        flow['max_transitions'] = 1
        with self.assertRaisesRegex(ConfigError, 'max_transitions'):
            self.validate(flow)

    def test_branch_cannot_use_preserve_fields(self):
        flow = deepcopy(self.flow)
        flow['preserve_fields'] = {}
        with self.assertRaisesRegex(ConfigError, 'branching flows'):
            self.validate(flow)

    def test_branch_change_check_still_requires_valid_configuration(self):
        flow = deepcopy(self.flow)
        flow['change_check'] = {}
        with self.assertRaises(ConfigError):
            self.validate(flow)

    def test_short_alternative_timeout_does_not_shorten_transition_wait(self):
        flow = deepcopy(self.flow)
        flow['states']['full']['timeout_seconds'] = .1
        flow['states']['short']['timeout_seconds'] = .001
        class LoadingDevice(FakeDevice):
            def capture(self, directory, deadline=None):
                result = super().capture(directory, deadline)
                if self.state == 'loading':
                    # Exceeds an unrelated short candidate's wait budget.
                    import time
                    end = time.monotonic() + .005
                    while time.monotonic() < end:
                        pass
                    self.state = 'original'
                return result
        device = LoadingDevice('full', ['loading'])
        checker = FakeChecker({('full', 'full'): 'true', ('original', 'original'): 'true'})
        with patch('resumebench.core.takeover.time.sleep'):
            result = execute_takeover(device=device, checker=checker, flow=self.validate(flow),
                                      recorder=RunRecorder(Path(self.temp.name) / 'delayed'))
        self.assertEqual(result['status'], 'VALID')
        self.assertEqual(len(device.actions), 1)


if __name__ == '__main__':
    unittest.main()
