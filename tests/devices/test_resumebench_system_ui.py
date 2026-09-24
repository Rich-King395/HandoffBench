"""Android framework UI can be observed/guarded without becoming a task App."""
from copy import deepcopy
import unittest

from resumebench.evaluation.checks import Checker, CheckConfigError
from resumebench.core.config import ConfigError, _tasks
from scripts.gallery.fixtures import file_rule
from tests.integration.test_resumebench_private_apps_integration import task


def rule():
    return {"package": "android", "activity": "android/com.android.internal.app.ResolverActivity",
        "conditions": [{"name": "explicit_editor", "equals": {"resource-id": "android:id/text2", "text": "Basic Editor"}, "exactly": 1}]}


class SystemUiTests(unittest.TestCase):
    def test_exact_framework_resolver_check_and_package_scoping(self):
        checker = Checker({"version": 7, "checks": {"resolver": rule()}})
        state = {"activity": [rule()["activity"]], "xml": '<hierarchy><node package="android" resource-id="android:id/text2" text="Basic Editor"/></hierarchy>'}
        self.assertEqual(checker.check("resolver", state)["status"], "true")
        state["xml"] = state["xml"].replace('package="android"', 'package="other.app"')
        self.assertEqual(checker.check("resolver", state)["status"], "false")
        state["activity"] = ["other.app/.Main"]
        self.assertEqual(checker.check("resolver", state)["status"], "false")

    def test_other_single_label_or_malformed_packages_are_still_rejected(self):
        for package in ("system", "androidx", "android ", "com..app", "android;id"):
            invalid = rule()
            invalid.update(package=package, activity=package + "/.Main")
            with self.subTest(package=package), self.assertRaises(CheckConfigError):
                Checker({"version": 7, "checks": {"resolver": invalid}})
        invalid = rule()
        invalid["activity"] = "another.app/.Main"
        with self.assertRaises(CheckConfigError):
            Checker({"version": 7, "checks": {"resolver": invalid}})

    def test_framework_ui_exception_does_not_relax_task_or_private_app(self):
        checker = Checker({"version": 7, "checks": {"home": rule(), "goal": rule()}})
        current_task = task("android_tasks")
        current_task["app"] = "android"
        with self.assertRaises(ConfigError):
            _tasks({"tasks": [current_task]}, checker)
        private = deepcopy(file_rule(2019))
        private["package"] = "android"
        with self.assertRaises(CheckConfigError):
            Checker({"version": 7, "checks": {"private": private}})


if __name__ == "__main__":
    unittest.main()
