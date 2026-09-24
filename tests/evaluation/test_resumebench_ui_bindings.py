"""Cross-state UI equality and missing-evidence counterexamples; no I/O."""
from copy import deepcopy
import unittest
import xml.etree.ElementTree as ET

from resumebench.evaluation.ui_bindings import (
    MAX_PRESERVED_FIELDS, compare_preserved_fields, validate_preserve_fields,
)

PACKAGE = "com.android.contacts"
STATES = {"entry": {"next": "ready"}, "ready": {"next": "filled"},
          "filled": {"next": "handoff"}, "handoff": {"terminal": True}}


def field(**overrides):
    return {"name": "phone", "before_state": "ready", "after_state": "handoff",
            "package": PACKAGE, "match": {"equals": {"resource-id": PACKAGE + ":id/phone"}},
            "attribute": "text", **overrides}


def observation(value="2025550147", *, package=PACKAGE, copies=1, attribute="text"):
    root = ET.Element("hierarchy")
    for _ in range(copies):
        attrs = {"resource-id": PACKAGE + ":id/phone", "package": package}
        if value is not None:
            attrs[attribute] = value
        ET.SubElement(root, "node", attrs)
    return {"xml": ET.tostring(root, encoding="unicode")}


def compare(before, after, fields=None):
    return compare_preserved_fields(fields or [field()], {"ready": before, "handoff": after})


class PreserveFieldsValidationTests(unittest.TestCase):
    def test_ready_state_and_nonadjacent_endpoints_are_valid(self):
        self.assertIsNone(validate_preserve_fields([field()], STATES, "entry"))
        self.assertIsNone(validate_preserve_fields([field(before_state="entry")], STATES, "entry"))

    def test_unknown_missing_empty_and_oversized_declarations_fail(self):
        invalid = [None, {}, [], [field(extra=True)], [field(match={})], [field(match={"equals": {}})],
                   [field(match={"any_of": []})], [field(match={"equals": {"text": 1}})],
                   [field(match={"regex": {"text": "["}})], [field(attribute="")],
                   [field(package=" ")], [field(name="phone"), field(name="phone")],
                   [field(name=str(i)) for i in range(MAX_PRESERVED_FIELDS + 1)]]
        missing = field()
        del missing["match"]
        invalid.append([missing])
        for fields in invalid:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                validate_preserve_fields(fields, STATES, "entry")

    def test_missing_reversed_same_and_unreachable_endpoints_fail(self):
        invalid = [field(before_state="missing"), field(after_state="missing"),
                   field(before_state="handoff", after_state="ready"), field(after_state="ready")]
        for item in invalid:
            with self.subTest(field=item), self.assertRaises(ValueError):
                validate_preserve_fields([item], STATES, "entry")
        states = {**STATES, "other": {"terminal": True}}
        with self.assertRaises(ValueError):
            validate_preserve_fields([field(after_state="other")], states, "entry")

    def test_broken_chain_cycle_nonboolean_terminal_and_terminal_next_fail(self):
        invalid = [None, {}, {"entry": {"next": "missing"}}, {"entry": {"next": "entry"}},
                   {"entry": {}}, {"entry": {"terminal": "true"}},
                   {"entry": {"terminal": True, "next": "ready"}, "ready": {"terminal": True}},
                   {"entry": 1}]
        for states in invalid:
            with self.subTest(states=states), self.assertRaises(ValueError):
                validate_preserve_fields([field()], states, "entry")


class PreserveFieldsEvidenceTests(unittest.TestCase):
    def test_old_and_new_values_each_pass_only_when_they_stay_identical(self):
        for value in ("2025550147", "2025550158", "", "6:45\u200aAM", "7:00\u200aAM"):
            with self.subTest(value=value):
                result = compare(observation(value), observation(value))
                self.assertEqual(result["status"], "true")
                self.assertEqual(result["fields"][0]["before_value"], value)

    def test_old_to_new_new_to_old_and_format_only_changes_are_false(self):
        cases = [("2025550147", "2025550158"), ("2025550158", "2025550147"),
                 ("2025550147", "(202) 555-0147"), ("6:45\u200aAM", "7:00\u200aAM"),
                 ("7:00\u200aAM", "6:45\u200aAM"), ("Alex", "Alex "), ("", "Alex")]
        for before, after in cases:
            with self.subTest(before=before, after=after):
                result = compare(observation(before), observation(after))
                self.assertEqual(result["status"], "false")
                self.assertEqual(result["fields"][0]["reason"], "field_changed")

    def test_regex_allowing_both_values_does_not_count_as_preservation(self):
        item = field(match={"equals": {"resource-id": PACKAGE + ":id/phone"},
                            "regex": {"text": "20255501(?:47|58)"}})
        self.assertEqual(compare(observation(), observation("2025550158"), [item])["status"], "false")

    def test_missing_ambiguous_foreign_and_missing_attribute_are_errors(self):
        cases = [observation(copies=0), observation(copies=2), observation(package="com.other"),
                 observation(package=""), observation(value=None), {"xml": "<hierarchy>"}, {},
                 {"xml": "<android.widget.FrameLayout />"}, {"xml": "<hierarchy>\ud800</hierarchy>"}]
        for wrong in cases:
            for endpoint in ("before", "after"):
                with self.subTest(wrong=wrong, endpoint=endpoint):
                    result = compare(wrong, observation()) if endpoint == "before" else compare(observation(), wrong)
                    self.assertEqual(result["status"], "error")
                    self.assertEqual(result["fields"][0][endpoint]["status"], "error")

    def test_foreign_nodes_never_supply_the_compared_attribute(self):
        wrong = observation(value=None)
        root = ET.fromstring(wrong["xml"])
        root.append(ET.fromstring(observation(package="com.other")["xml"])[0])
        wrong["xml"] = ET.tostring(root, encoding="unicode")
        result = compare(wrong, observation())
        self.assertEqual(result["status"], "error")
        self.assertEqual(result["fields"][0]["before"]["reason"], "missing_attribute")

    def test_predicates_are_conjunctive_and_regex_is_fullmatch(self):
        item = field(match={"equals": {"resource-id": PACKAGE + ":id/phone"},
                            "prefixes": {"text": "202"}, "regex": {"text": "[0-9]{10}"}})
        self.assertEqual(compare(observation(), observation(), [item])["status"], "true")
        self.assertEqual(compare(observation("xx2025550147"), observation(), [item])["status"], "error")
        self.assertEqual(compare(observation("3025550147"), observation(), [item])["status"], "error")

    def test_missing_match_attribute_does_not_match_empty_prefix_or_regex(self):
        for kind in ("prefixes", "regex"):
            with self.subTest(kind=kind):
                item = field(match={kind: {"nonexistent": ""}})
                self.assertEqual(compare(observation(), observation(), [item])["status"], "error")

    def test_missing_endpoint_or_invalid_call_returns_error(self):
        self.assertEqual(compare_preserved_fields([field()], {"ready": observation()})["status"], "error")
        self.assertEqual(compare_preserved_fields([field()], None)["status"], "error")
        self.assertEqual(compare_preserved_fields([], {})["status"], "error")

    def test_error_takes_precedence_and_all_fields_are_reported(self):
        missing = field(name="other", match={"equals": {"resource-id": "missing"}})
        result = compare(observation(), observation("2025550158"), [field(), missing])
        self.assertEqual(result["status"], "error")
        self.assertEqual([item["status"] for item in result["fields"]], ["false", "error"])

    def test_comparison_does_not_modify_fields_or_evidence(self):
        fields = [field()]
        states = {"ready": observation(), "handoff": observation()}
        original = deepcopy((fields, states))
        compare_preserved_fields(fields, states)
        self.assertEqual((fields, states), original)


if __name__ == "__main__":
    unittest.main()
