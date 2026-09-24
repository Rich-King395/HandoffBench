"""Stable test-data paths, independent of test module nesting and working directory."""

from pathlib import Path

TESTS_ROOT = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_ROOT.parent
