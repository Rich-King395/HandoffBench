import unittest

from resumebench.paths import experiment_name


class ExperimentNameTests(unittest.TestCase):
    def test_includes_shared_budget_steps(self):
        self.assertEqual(
            experiment_name("qwen", ["takeover"], [2001], budget=20, run_id="run"),
            "qwen_takeover_1tasks_20steps_run",
        )
        self.assertEqual(
            experiment_name("qwen", ["takeover"], [2001], budget=30, run_id="run"),
            "qwen_takeover_1tasks_30steps_run",
        )

    def test_model_free_runs_use_zero_steps(self):
        self.assertEqual(
            experiment_name("qwen", ["replay"], [2001], budget=0, run_id="run"),
            "no_model_replay_1tasks_0steps_run",
        )

    def test_budget_must_be_nonnegative_integer(self):
        with self.assertRaises(ValueError):
            experiment_name("qwen", ["takeover"], [2001], budget=-1, run_id="run")
        with self.assertRaises(ValueError):
            experiment_name("qwen", ["takeover"], [2001], budget="20", run_id="run")


if __name__ == "__main__":
    unittest.main()
