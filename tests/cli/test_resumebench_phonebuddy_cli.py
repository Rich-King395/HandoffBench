"""PhoneBuddy is selectable in both maintained experiment entry points."""
import unittest
from resumebench.cli import build_parser
from scripts.run_resumebench_batch import parser


class PhoneBuddyCliTests(unittest.TestCase):
    def test_single_task_modes(self):
        for mode in ('no_takeover', 'takeover'):
            args = build_parser().parse_args(['--mode', mode, '--agent', 'phonebuddy', '--validate-only'])
            self.assertEqual(args.agent, 'phonebuddy')
            self.assertTrue(args.validate_only)

    def test_batch_keeps_shared_budget_and_selected_device(self):
        args = parser().parse_args(['--tasks', '97', '--agent', 'phonebuddy', '--device', 'emulator-5556', '--modes', 'no_takeover', 'takeover', '--max-decisions', '20'])
        self.assertEqual(args.agent, 'phonebuddy')
        self.assertEqual(args.device, 'emulator-5556')
        self.assertEqual(args.normal_max_decisions, 20)
        self.assertEqual(args.modes, ['no_takeover', 'takeover'])


if __name__ == '__main__':
    unittest.main()
