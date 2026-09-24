"""Immediate-child conditions preserve candidate identity and recursive scope."""

from copy import deepcopy
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.checks import Checker, CheckConfigError


PACKAGE = "org.example.catalog"
ACTIVITY = PACKAGE + "/.Main"


def node(*children, **attributes):
    element = ET.Element("node", {"package": PACKAGE, **attributes})
    element.extend(children)
    return element


def panel(*children):
    return node(*children, **{"resource-id": "panel"})


def list_view(*children, **attributes):
    return node(*children, **{"class": "android.widget.ListView", **attributes})


def evidence(*children):
    hierarchy = ET.Element("hierarchy")
    hierarchy.extend(children)
    return {"xml": ET.tostring(hierarchy, encoding="unicode"), "activity": [ACTIVITY]}


def predicate(name, **attributes):
    return {"name": name, "equals": attributes, "exactly": 1}


def configuration(condition, *, version=2):
    return {"version": version, "checks": {"target": {
        "activity": ACTIVITY, "package": PACKAGE, "conditions": [condition]}}}


def target(*children, **extra):
    return {"name": "target", "equals": {"resource-id": "panel"},
            "exactly": 1, "children": list(children), **extra}


class ChildrenCheckTests(unittest.TestCase):
    def setUp(self):
        self.one_list = predicate("one_list", **{"class": "android.widget.ListView"})
        self.control = predicate("control", text="control")
        self.detail = predicate("detail", text="detail")

    def verdict(self, condition, *nodes):
        return Checker(configuration(condition)).check("target", evidence(*nodes))

    def test_direct_child_excludes_nested_ad_list(self):
        tree = panel(list_view(node(list_view(), **{"resource-id": "ad"})))
        direct = self.verdict(target(self.one_list), tree)
        self.assertEqual(direct["status"], "true")
        self.assertEqual(direct["conditions"][0]["children"][0]["conditions"][0]["matches"], 1)
        recursive = {"name": "target", "equals": {"resource-id": "panel"},
                     "exactly": 1, "descendants": [self.one_list]}
        self.assertEqual(self.verdict(recursive, tree)["status"], "false")

    def test_nested_node_does_not_become_a_direct_child(self):
        self.assertEqual(self.verdict(target(self.one_list), panel(node(list_view())))["status"], "false")
        self.assertEqual(self.verdict(target(self.one_list), panel(list_view()))["status"], "true")

    def test_empty_direct_children_count_and_duplicates_fail(self):
        populated = list_view(node(text="product"))
        for lists in ((list_view(),), (populated,)):
            with self.subTest(count=len(lists), empty=len(lists[0]) == 0):
                self.assertEqual(self.verdict(target(self.one_list), panel(*lists))["status"], "true")
        for lists in ((list_view(), list_view()), (populated, list_view())):
            with self.subTest(empty_first=len(lists[0]) == 0):
                result = self.verdict(target(self.one_list), panel(*lists))
                self.assertEqual(result["status"], "false")
                self.assertEqual(result["conditions"][0]["children"][0]["conditions"][0]["matches"], 2)

    def test_child_identity_count_rejects_incomplete_duplicate(self):
        with_product = {**self.one_list, "name": "list_with_product",
                        "descendants": [predicate("product", text="product")]}
        condition = target(self.one_list, with_product)
        populated = list_view(node(text="product"))
        self.assertEqual(self.verdict(condition, panel(populated))["status"], "true")
        self.assertEqual(self.verdict(condition, panel(populated, list_view()))["status"], "false")

    def test_children_are_proper_and_negative_count_is_scoped(self):
        no_panel = {"name": "not_self", "equals": {"resource-id": "panel"}, "exactly": 0}
        no_control = {**self.control, "exactly": 0}
        condition = target(no_panel, no_control)
        self.assertEqual(self.verdict(condition, panel(node(node(text="control"))), node(text="control"))["status"], "true")
        self.assertEqual(self.verdict(condition, panel(node(text="control")))["status"], "false")

    def test_foreign_package_child_cannot_supply_match_or_duplicate(self):
        foreign = list_view(package="org.other.app")
        self.assertEqual(self.verdict(target(self.one_list), panel(foreign))["status"], "false")
        self.assertEqual(self.verdict(target(self.one_list), panel(list_view(), foreign))["status"], "true")

    def test_foreign_wrapper_does_not_promote_same_package_grandchild(self):
        tree = panel(node(list_view(), package="org.other.app"))
        self.assertEqual(self.verdict(target(self.one_list), tree)["status"], "false")

    def test_nested_children_and_descendants_retain_authorized_subtree(self):
        for relation in ("children", "descendants"):
            condition = target({**self.one_list, relation: [self.detail]})
            with self.subTest(relation=relation):
                self.assertEqual(self.verdict(condition, panel(list_view(node(text="detail"))))["status"], "true")
                self.assertEqual(self.verdict(condition, panel(list_view(node(text="detail", package="org.other.app"))))["status"], "false")

    def test_any_of_preserves_recursive_child_scope(self):
        alternatives = {"name": "supported_list", "any_of": [
            {**self.one_list, "name": "with_detail", "descendants": [self.detail]},
            predicate("empty_state", text="No results")]}
        self.assertEqual(self.verdict(target(alternatives), panel(list_view(node(node(text="detail")))))["status"], "true")
        self.assertEqual(self.verdict(target(alternatives), panel(node(list_view(node(text="detail")))))["status"], "false")

    def test_descendant_then_child_nesting(self):
        condition = {"name": "target", "equals": {"resource-id": "panel"}, "exactly": 1,
                     "descendants": [{**self.one_list, "children": [self.detail]}]}
        self.assertEqual(self.verdict(condition, panel(node(list_view(node(text="detail")))))["status"], "true")
        self.assertEqual(self.verdict(condition, panel(node(list_view(node(node(text="detail"))))))["status"], "false")

    def test_nested_resource_scope_cannot_promote_grandchildren(self):
        condition = target({**self.detail, "within_resource_id": "details"})
        tree = panel(node(node(text="detail"), **{"resource-id": "details"}))
        self.assertEqual(self.verdict(condition, tree)["status"], "false")
        self.assertEqual(self.verdict(condition, panel(node(text="detail", **{"resource-id": "details"})))["status"], "true")

    def test_recursive_scope_cannot_escape_to_sibling_or_ancestor(self):
        within = {**self.detail, "within_resource_id": "details"}
        condition = target({**self.one_list, "descendants": [within]})
        list_without_detail = list_view(node(text="wrong", **{"resource-id": "details"}))
        outside = node(node(text="detail"), **{"resource-id": "details"})
        self.assertEqual(self.verdict(condition, panel(list_without_detail, outside))["status"], "false")
        self.assertEqual(self.verdict(condition, node(panel(list_without_detail), outside, **{"resource-id": "details"}))["status"], "false")

    def test_both_relations_must_hold_on_same_original_candidate(self):
        condition = target(self.control, descendants=[self.detail])
        only_child = panel(node(text="control"))
        only_descendant = panel(node(node(text="detail")))
        split = self.verdict(condition, only_child, only_descendant)
        self.assertEqual(split["status"], "false")
        detail = split["conditions"][0]
        self.assertEqual(detail["matches"], 0)
        self.assertEqual([item["candidate"] for item in detail["children"]], [0, 1])
        self.assertEqual([item["status"] for item in detail["children"]], ["true", "false"])
        self.assertEqual([item["status"] for item in detail["descendants"]], ["false", "true"])
        complete = panel(node(text="control"), node(node(text="detail")))
        self.assertEqual(self.verdict(condition, only_child, only_descendant, complete)["status"], "true")
        self.assertEqual(self.verdict(condition, complete, deepcopy(complete))["status"], "false")

    def test_child_error_is_not_zero_matches_or_hidden_by_false_descendant(self):
        unknown = {**self.control, "point_inside": [1, 1]}
        for count in (0, 1):
            with self.subTest(exactly=count):
                result = self.verdict(target(unknown, exactly=count, descendants=[self.detail]), panel(node(text="control")))
                self.assertEqual(result["status"], "error")
                self.assertEqual(result["conditions"][0]["reason"], "child_check_error")

    def test_descendant_error_is_not_hidden_by_false_children(self):
        condition = target(self.control, descendants=[{**self.detail, "point_inside": [1, 1]}])
        result = self.verdict(condition, panel(node(node(text="detail"))))
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["conditions"][0]["reason"], "descendant_check_error")

    def test_child_bounds_and_ambiguous_candidate_error(self):
        condition = target({**self.control, "point_inside": [1, 1]})
        good = panel(node(text="control", bounds="[0,0][3,3]"))
        self.assertEqual(self.verdict(condition, good)["status"], "true")
        self.assertEqual(self.verdict(condition, panel(node(text="control", bounds="[2,2][3,3]")))["status"], "false")
        self.assertEqual(self.verdict(condition, panel(node(text="control", bounds="[3,3][2,2]")))["status"], "error")
        self.assertEqual(self.verdict(condition, good, panel(node(text="control")))["status"], "error")

    def test_children_work_in_applicability(self):
        config = configuration(self.control)
        config["checks"]["target"]["applicability"] = {
            "conditions": [target(self.control)], "on_mismatch": "unsupported"}
        checker = Checker(config)
        self.assertEqual(checker.check("target", evidence(panel(node(text="control"))))["status"], "true")
        self.assertEqual(checker.check("target", evidence(panel(node(node(text="control")))))["status"], "error")

    def test_legacy_descendant_output_is_unchanged(self):
        condition = {"name": "target", "equals": {"resource-id": "panel"}, "exactly": 1,
                     "descendants": [self.control]}
        self.assertEqual(self.verdict(condition, panel(node(node(text="control")))), {
            "status": "true", "conditions": [{"name": "target", "status": "true", "matches": 1,
                "descendants": [{"candidate": 0, "status": "true", "conditions": [
                    {"name": "control", "status": "true", "matches": 1}]}]}]})


class ChildrenCheckContractTests(unittest.TestCase):
    def setUp(self):
        self.leaf = predicate("leaf", text="x")

    def test_children_require_version_two_or_later(self):
        with self.assertRaises(CheckConfigError):
            Checker(configuration(target(self.leaf), version=1))
        for version in range(2, 11):
            with self.subTest(version=version):
                Checker(configuration(target(self.leaf), version=version))

    def test_malformed_children_are_rejected(self):
        invalid = [target(children=[]), target(children={"name": "leaf"}), target(children=None),
                   target(children="leaf"), target(children=[self.leaf, deepcopy(self.leaf)]),
                   target(children=[{**self.leaf, "unknown": 1}]),
                   target(children=[{**self.leaf, "exactly": True}]),
                   target(children=[{**self.leaf, "exactly": -1}]),
                   target(children=[{"name": "leaf"}]),
                   {"name": "no_attributes", "children": [self.leaf]},
                   {"name": "exclusive_or", "any_of": [self.leaf], "children": [self.leaf]}]
        for condition in invalid:
            with self.subTest(condition=condition), self.assertRaises(CheckConfigError):
                Checker(configuration(condition))

    def test_child_list_and_condition_cycles_are_rejected(self):
        condition = target(self.leaf)
        condition["children"] = [condition]
        with self.assertRaisesRegex(CheckConfigError, "cycle"):
            Checker(configuration(condition))
        conditions = []
        conditions.append(target(children=conditions))
        config = configuration(self.leaf)
        config["checks"]["target"]["conditions"] = conditions
        with self.assertRaisesRegex(CheckConfigError, "cycle"):
            Checker(config)

    def test_children_share_existing_mixed_operator_depth_limit(self):
        for mixed in (False, True):
            condition = self.leaf
            for index in range(8):
                operator = ("children", "descendants", "any_of")[index % 3] if mixed else "children"
                condition = {"name": str(index), operator: [condition]}
                if operator != "any_of":
                    condition["equals"] = {"class": "container"}
            with self.subTest(mixed=mixed):
                Checker(configuration(condition))
                with self.assertRaisesRegex(CheckConfigError, "nesting exceeds"):
                    Checker(configuration(target(condition)))

    def test_shared_acyclic_predicate_across_relations_is_allowed(self):
        condition = target(self.leaf, descendants=[self.leaf])
        self.assertEqual(Checker(configuration(condition)).check("target", evidence(panel(node(text="x"))))["status"], "true")


if __name__ == "__main__":
    unittest.main()
