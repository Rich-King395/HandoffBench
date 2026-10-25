"""Configured budgets have no fixed ceiling or hidden phase allocation."""
import unittest

from resumebench.core.budgets import decision_budget, resolve_budgets


class BudgetTests(unittest.TestCase):
    def test_default_shared_total_is_thirty(self):
        for mode in ("no_takeover", "takeover"):
            self.assertEqual(resolve_budgets(mode), {"task": 30, "prefix": None, "resume": None})

    def test_any_positive_integer_is_the_shared_total(self):
        for mode in ("no_takeover", "takeover"):
            for total in (1, 20, 30, 200, 250, 10000):
                with self.subTest(mode=mode, total=total):
                    self.assertEqual(resolve_budgets(mode, max_decisions=total),
                                     {"task": total, "prefix": None, "resume": None})

    def test_invalid_totals_are_rejected(self):
        for total in (0, -1, True, False, 20.0, "30", None):
            with self.subTest(total=total), self.assertRaisesRegex(ValueError, "positive integer"):
                decision_budget(total, "max_decisions")

    def test_legacy_phase_fields_do_not_limit_or_refill_the_total(self):
        self.assertEqual(resolve_budgets(
            "takeover", max_decisions=250,
            scenario={"prefix_max_decisions": 20, "resume_max_decisions": 20},
            prefix_max_decisions=1, resume_max_decisions=10000),
            {"task": 250, "prefix": None, "resume": None})
        for field in ("prefix_max_decisions", "resume_max_decisions"):
            with self.subTest(field=field), self.assertRaises(ValueError):
                resolve_budgets("takeover", **{field: 0})
            with self.subTest(field=field), self.assertRaises(ValueError):
                resolve_budgets("no_takeover", **{field: 30})
