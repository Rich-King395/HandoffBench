"""Branched scroll evidence requires an unavoidable, adjacent swipe pair."""
from copy import deepcopy
from types import SimpleNamespace
import unittest

from resumebench.core.config import ConfigError, _flows


class BranchChangeTests(unittest.TestCase):
    def flow(self):
        return {
            "timeout_seconds": 30, "before_check": "entry", "after_check": "done",
            "initial_state": "entry", "max_transitions": 20,
            "states": {
                "entry": {"check": "entry", "action": {"op": "click", "target": "open"},
                          "next": ["seek", "gallery"]},
                "seek": {"check": "seek", "action": {"op": "click", "target": "open"},
                         "next": "gallery"},
                "gallery": {"check": "gallery", "action": {"op": "swipe", "target": "list",
                            "direction": "up", "percent": 0.5}, "next": "handoff"},
                "handoff": {"check": "done", "terminal": True},
            },
            "change_check": {"type": "thumbnail_scroll", "before_state": "gallery",
                             "after_state": "handoff", "container_resource_id": "gallery:list",
                             "min_up_fraction": 0.1},
        }

    def validate(self, flow):
        return _flows(
            {"version": 2, "locators_file": "locators.yaml", "flows": {"gallery": flow}},
            SimpleNamespace(names={"entry", "seek", "gallery", "done"},
                            required_evidence=lambda _: []),
            {"open": {"by": "id", "value": "open"}, "list": {"by": "id", "value": "gallery:list"}},
        )["gallery"]

    def test_search_branches_merge_before_the_required_scroll_pair(self):
        flow = self.flow()
        self.assertEqual(self.validate(flow)["change_check"], flow["change_check"])
        # A bounded seek chain can reach the gallery after any declared click.
        for index in range(1, 13):
            flow["states"][f"seek_{index}"] = {
                "check": "seek", "action": {"op": "click", "target": "open"},
                "next": [f"seek_{index + 1}", "gallery"] if index < 12 else "gallery",
            }
        del flow["states"]["seek"]
        flow["states"]["entry"]["next"] = ["seek_1", "gallery"]
        self.assertEqual(self.validate(flow)["change_check"], flow["change_check"])

    def test_required_scroll_pair_may_precede_multiple_terminals(self):
        flow = self.flow()
        flow["states"]["handoff"] = {
            "check": "done", "action": {"op": "click", "target": "open"},
            "next": ["finish", "alternative"],
        }
        for name in ("finish", "alternative"):
            flow["states"][name] = {"check": "done", "terminal": True}
        self.assertEqual(self.validate(flow)["change_check"], flow["change_check"])

    def test_a_branch_cannot_skip_before_state_or_both_evidence_states(self):
        for bypass in ("handoff", "alternative"):
            with self.subTest(bypass=bypass):
                flow = self.flow()
                if bypass == "alternative":
                    flow["states"][bypass] = {"check": "done", "terminal": True}
                flow["states"]["entry"]["next"].append(bypass)
                with self.assertRaisesRegex(ConfigError, "every terminal path"):
                    self.validate(flow)

    def test_a_branch_cannot_skip_after_state(self):
        flow = self.flow()
        flow["states"]["alternative"] = {"check": "done", "terminal": True}
        flow["states"]["gallery"]["next"] = ["handoff", "alternative"]
        with self.assertRaisesRegex(ConfigError, "every terminal path"):
            self.validate(flow)

    def test_before_state_cannot_select_a_branch_even_when_after_is_unavoidable(self):
        for detour in (False, True):
            with self.subTest(detour=detour):
                flow = self.flow()
                flow["states"]["gallery"]["next"] = ["handoff"]
                if detour:
                    flow["states"]["gallery"]["next"].append("detour")
                    flow["states"]["detour"] = {
                        "check": "gallery", "action": {"op": "click", "target": "open"},
                        "next": "handoff",
                    }
                with self.assertRaisesRegex(ConfigError, "adjacent ordered states"):
                    self.validate(flow)

    def test_reversed_equal_or_nonadjacent_pairs_are_rejected(self):
        for relation in ("reversed", "equal", "nonadjacent"):
            with self.subTest(relation=relation):
                flow = self.flow()
                if relation == "reversed":
                    flow["change_check"].update(before_state="handoff", after_state="gallery")
                elif relation == "equal":
                    flow["change_check"]["after_state"] = "gallery"
                else:
                    flow["states"]["gallery"]["next"] = "middle"
                    flow["states"]["middle"] = {
                        "check": "gallery", "action": {"op": "click", "target": "open"},
                        "next": "handoff",
                    }
                with self.assertRaisesRegex(ConfigError, "states must differ|adjacent ordered states"):
                    self.validate(flow)

    def test_before_state_still_requires_a_swipe(self):
        flow = self.flow()
        flow["states"]["gallery"]["action"] = {"op": "click", "target": "open"}
        with self.assertRaisesRegex(ConfigError, "must execute a swipe"):
            self.validate(flow)

    def test_branching_does_not_enable_other_change_types_or_preserved_fields(self):
        flow = self.flow()
        for change in ({}, {**flow["change_check"], "type": "text_changed"}):
            with self.subTest(change=change):
                modified = deepcopy(flow)
                modified["change_check"] = change
                with self.assertRaises(ConfigError):
                    self.validate(modified)
        flow["preserve_fields"] = {}
        with self.assertRaisesRegex(ConfigError, "branching flows cannot use preserve_fields"):
            self.validate(flow)


if __name__ == "__main__":
    unittest.main()
