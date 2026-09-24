"""Object-bound checks and three-valued alternatives without device or SDK I/O."""

from copy import deepcopy
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker, CheckConfigError


PACKAGE = "org.example.clock"
ACTIVITY = PACKAGE + "/.Main"


def node(*children, **attributes):
    element = ET.Element("node", {"package": PACKAGE, **attributes})
    element.extend(children)
    return element


def field(identifier, text="", **attributes):
    return node(**{"resource-id": identifier, "text": text, **attributes})


def row(*children):
    return node(*children, **{"class": "android.view.ViewGroup", "content-desc": " Alarm"})


def evidence(*children):
    hierarchy = ET.Element("hierarchy")
    hierarchy.extend(children)
    return {"xml": ET.tostring(hierarchy, encoding="unicode"), "activity": [ACTIVITY]}


def predicate(name, **attributes):
    return {"name": name, "equals": attributes, "exactly": 1}


def target_row(*conditions, exactly=1):
    return {"name": "target_alarm", "equals": {"class": "android.view.ViewGroup", "content-desc": " Alarm"},
            "descendants": list(conditions), "exactly": exactly}


def configuration(*conditions, version=2):
    return {"version": version, "checks": {"target": {
        "activity": ACTIVITY, "package": PACKAGE, "conditions": list(conditions)}}}


class ScopedCheckTests(unittest.TestCase):
    def setUp(self):
        self.time = predicate("time", **{"resource-id": "digital_clock", "text": "7:15 AM"})
        self.enabled = predicate("enabled", **{"resource-id": "onoff", "checked": "true"})
        self.label = predicate("label", **{"resource-id": "label", "text": "Morning exercise"})
        self.good = row(field("digital_clock", "7:15 AM"), field("onoff", checked="true"),
                        field("label", "Morning exercise"))

    def verdict(self, condition, *rows):
        return Checker(configuration(condition)).check("target", evidence(*rows))

    def test_fields_must_belong_to_the_same_alarm(self):
        check = target_row(self.time, self.enabled, self.label)
        split = [row(field("digital_clock", "7:15 AM"), field("onoff", checked="false")),
                 row(field("digital_clock", "9:00 AM"), field("onoff", checked="true"),
                     field("label", "Morning exercise"))]
        self.assertEqual(self.verdict(check, *split)["status"], "false")
        self.assertEqual(self.verdict(check, self.good, split[1])["status"], "true")

    def test_exact_container_count_rejects_duplicate_matching_alarms(self):
        check = target_row(self.time, self.enabled, self.label)
        self.assertEqual(self.verdict(check, self.good, deepcopy(self.good))["status"], "false")
        self.assertEqual(self.verdict(check, self.good)["conditions"][0]["matches"], 1)

    def test_identity_count_rejects_incomplete_duplicate(self):
        identity_count = {"name": "one_target_time", "equals": {"resource-id": "digital_clock", "text": "7:15 AM"},
                          "exactly": 1}
        checker = Checker(configuration(target_row(self.time, self.enabled), identity_count))
        duplicate = row(field("digital_clock", "7:15 AM"), field("onoff", checked="false"))
        self.assertEqual(checker.check("target", evidence(self.good, duplicate))["status"], "false")

    def test_negative_child_predicate_is_scoped_to_target_alarm(self):
        no_weekends = {"name": "no_weekend", "equals": {"resource-id": "day", "text": "Sun", "checked": "true"},
                       "exactly": 0}
        other = row(field("digital_clock", "9:00 AM"), field("day", "Sun", checked="true"))
        check = target_row(self.time, no_weekends)
        self.assertEqual(self.verdict(check, self.good, other)["status"], "true")
        target_with_sunday = deepcopy(self.good)
        target_with_sunday.append(field("day", "Sun", checked="true"))
        self.assertEqual(self.verdict(check, target_with_sunday, other)["status"], "false")

    def test_proper_descendants_do_not_include_candidate_itself(self):
        check = target_row(predicate("not_self", **{"class": "android.view.ViewGroup"}))
        self.assertEqual(self.verdict(check, self.good)["status"], "false")

    def test_foreign_package_descendant_cannot_supply_label(self):
        target = row(field("digital_clock", "7:15 AM"), field("onoff", checked="true"),
                     field("label", "Morning exercise", package="org.other.app"))
        self.assertEqual(self.verdict(target_row(self.time, self.label), target)["status"], "false")

    def test_nested_resource_scope_cannot_escape_its_alarm(self):
        label = {**self.label, "within_resource_id": "details"}
        target = row(field("digital_clock", "7:15 AM"), node(field("label", "Wrong"), **{"resource-id": "details"}))
        other = row(node(field("label", "Morning exercise"), **{"resource-id": "details"}))
        self.assertEqual(self.verdict(target_row(self.time, label), target, other)["status"], "false")

    def test_nested_candidates_are_supported(self):
        label = {"name": "details", "equals": {"resource-id": "details"}, "descendants": [self.label], "exactly": 1}
        target = row(field("digital_clock", "7:15 AM"), node(field("label", "Morning exercise"), **{"resource-id": "details"}))
        self.assertEqual(self.verdict(target_row(self.time, label), target)["status"], "true")

    def test_nested_error_does_not_become_zero_matches(self):
        point = {**self.time, "point_inside": [1, 1]}
        for count in (0, 1):
            with self.subTest(exactly=count):
                verdict = self.verdict(target_row(point, exactly=count), self.good)
                self.assertEqual(verdict["status"], "error")
                self.assertEqual(verdict["conditions"][0]["reason"], "descendant_check_error")

    def test_ambiguous_candidate_error_propagates_despite_one_confirmed_match(self):
        point = {**self.time, "point_inside": [1, 1]}
        known = row(field("digital_clock", "7:15 AM", bounds="[0,0][4,4]"))
        self.assertEqual(self.verdict(target_row(point), known, self.good)["status"], "error")

    def test_any_of_recognizes_collapsed_or_expanded_weekdays(self):
        collapsed = predicate("summary", **{"resource-id": "days", "text": "Mon–Fri"})
        expanded = {"name": "expanded", "equals": {"resource-id": "week"}, "exactly": 1,
                    "descendants": [predicate(day, **{"resource-id": "day", "text": day, "checked": "true"})
                                    for day in ("Mon", "Tue", "Wed", "Thu", "Fri")] +
                                   [predicate(day, **{"resource-id": "day", "text": day, "checked": "false"})
                                    for day in ("Sat", "Sun")]}
        alternatives = {"name": "weekdays", "any_of": [collapsed, expanded]}
        collapsed_row = row(field("digital_clock", "7:15 AM"), field("days", "Mon–Fri"))
        week = node(*(field("day", day, checked="true" if day not in ("Sat", "Sun") else "false")
                      for day in ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")), **{"resource-id": "week"})
        expanded_row = row(field("digital_clock", "7:15 AM"), week)
        check = target_row(self.time, alternatives)
        self.assertEqual(self.verdict(check, collapsed_row)["status"], "true")
        self.assertEqual(self.verdict(check, expanded_row)["status"], "true")
        week[-1].set("checked", "true")
        self.assertEqual(self.verdict(check, expanded_row)["status"], "false")

    def test_any_of_three_valued_logic(self):
        true = predicate("true", **{"resource-id": "digital_clock", "text": "7:15 AM"})
        false = predicate("false", text="absent")
        unknown = {**true, "name": "unknown", "point_inside": [1, 1]}
        cases = [([true, false], "true"), ([false], "false"), ([unknown, false], "error"),
                 ([true, unknown], "true")]
        for alternatives, expected in cases:
            with self.subTest(expected=expected, names=[x["name"] for x in alternatives]):
                verdict = self.verdict({"name": "alternative", "any_of": alternatives}, self.good)
                self.assertEqual(verdict["status"], expected)

    def test_new_operators_work_in_applicability(self):
        config = configuration(self.time)
        config["checks"]["target"]["applicability"] = {
            "conditions": [{"name": "view", "any_of": [self.time, self.label]}], "on_mismatch": "unsupported"}
        self.assertEqual(Checker(config).check("target", evidence(self.good))["status"], "true")
        self.assertEqual(Checker(config).check("target", evidence(row(field("other"))))["status"], "error")


class ScopedCheckContractTests(unittest.TestCase):
    def test_v1_leaf_behavior_is_unchanged(self):
        condition = predicate("time", **{"resource-id": "time", "text": "7:15"})
        checker = Checker(configuration(condition, version=1))
        self.assertEqual(checker.check("target", evidence(field("time", "7:15"))),
                         {"status": "true", "conditions": [{"name": "time", "status": "true", "matches": 1}]})

    def test_v1_rejects_new_operators(self):
        leaf = predicate("label", text="x")
        for condition in (target_row(leaf), {"name": "or", "any_of": [leaf]}):
            with self.subTest(condition=condition), self.assertRaises(CheckConfigError):
                Checker(configuration(condition, version=1))

    def test_malformed_new_conditions_rejected(self):
        leaf = predicate("label", text="x")
        invalid = [
            {"name": "or", "any_of": []},
            {"name": "or", "any_of": [leaf], "exactly": 1},
            {"name": "or", "any_of": [leaf], "equals": {"text": "x"}},
            {"name": "or", "any_of": [leaf], "within_resource_id": "container"},
            {"name": "or", "any_of": [leaf], "descendants": [leaf]},
            {"name": "or", "any_of": [leaf, deepcopy(leaf)]},
            {"name": "desc", "descendants": [leaf]},
            {"name": "desc", "equals": {"class": "row"}, "descendants": []},
            {"name": "desc", "equals": {"class": "row"}, "descendants": {"name": "x"}},
            {"name": "desc", "equals": {"class": "row"}, "descendants": [{**leaf, "unknown": 1}]},
            {"name": "desc", "equals": {"class": "row"}, "descendants": [{**leaf, "exactly": True}]},
        ]
        for condition in invalid:
            with self.subTest(condition=condition), self.assertRaises(CheckConfigError):
                Checker(configuration(condition))

    def test_cycles_rejected_for_lists_and_condition_objects(self):
        for operator in ("descendants", "any_of"):
            condition = {"name": "cycle", operator: []}
            if operator == "descendants":
                condition["equals"] = {"class": "row"}
            condition[operator].append(condition)
            with self.subTest(operator=operator), self.assertRaisesRegex(CheckConfigError, "cycle"):
                Checker(configuration(condition))
        conditions = []
        conditions.append({"name": "cycle", "any_of": conditions})
        config = configuration(predicate("placeholder", text="x"))
        config["checks"]["target"]["conditions"] = conditions
        with self.assertRaisesRegex(CheckConfigError, "cycle"):
            Checker(config)

    def test_shared_acyclic_conditions_are_allowed(self):
        shared = predicate("label", text="x")
        Checker(configuration({"name": "first", "any_of": [shared]},
                              {"name": "second", "any_of": [shared]}))

    def test_depth_limit_is_eight_nested_levels(self):
        condition = predicate("leaf", text="x")
        for index in range(8):
            condition = {"name": str(index), "any_of": [condition]}
        Checker(configuration(condition))
        with self.assertRaisesRegex(CheckConfigError, "nesting exceeds"):
            Checker(configuration({"name": "too_deep", "any_of": [condition]}))

    def test_unsupported_and_boolean_versions_rejected(self):
        for version in (10, 11):
            with self.subTest(supported_version=version):
                supported = Checker(configuration(predicate("x", text="x"), version=version))
                self.assertEqual(supported.check("target", evidence(field("x", "x")))["status"], "true")
        for version in (0, 12, 13, 9999, True, False, "2", 10.0, 11.0):
            with self.subTest(version=version), self.assertRaises(CheckConfigError):
                Checker(configuration(predicate("x", text="x"), version=version))


if __name__ == "__main__":
    unittest.main()
