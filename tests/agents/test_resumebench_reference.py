"""Reference guards and ordinary-action semantics; no device/model calls."""
import unittest
from copy import deepcopy
from resumebench.agents.reference import ReferenceAgent, matching_nodes, validate_plan, validate_selector

XML = '''<hierarchy><node text="Alpha" resource-id="row"><node resource-id="check" enabled="true" bounds="[10,20][30,60]"/></node><node text="Beta" resource-id="row"><node resource-id="check" bounds="[40,20][60,60]"/></node></hierarchy>'''


class ReferenceTests(unittest.TestCase):
    def plan(self):
        return {"version": 1, "task_id": 2017, "mode": "no_takeover", "steps": [
            {"name": "complete_alpha", "selector": {"equals": {"resource-id": "check"},
               "ancestor": {"equals": {"text": "Alpha"}}}, "action": {"action": "tap"}},
            {"name": "finish", "action": {"action": "done"}}]}

    def observation(self):
        return {"xml": XML, "width": 1080, "height": 2400}

    def test_resolves_public_row_and_uses_current_bounds(self):
        agent = ReferenceAgent(self.plan())
        self.assertEqual(agent.decide(self.observation(), "goal", []), {"action": "tap", "coords": [20, 40]})

    def test_ambiguous_target_does_not_advance(self):
        plan = self.plan()
        del plan["steps"][0]["selector"]["ancestor"]
        agent = ReferenceAgent(plan)
        with self.assertRaisesRegex(ValueError, "unique"):
            agent.decide(self.observation(), "goal", [])
        self.assertEqual(agent.index, 0)

    def test_changed_page_fails_guard(self):
        plan = self.plan()
        plan["steps"][0]["guards"] = [{"selector": {"equals": {"text": "Missing"}}, "count": 1}]
        with self.assertRaisesRegex(ValueError, "guard"):
            ReferenceAgent(plan).decide(self.observation(), "goal", [])

    def test_select_checkbox_by_sibling_title(self):
        xml = '<hierarchy><node resource-id="row"><node text="Alpha"/><node resource-id="check" bounds="[10,20][30,60]"/></node><node resource-id="row"><node text="Beta"/><node resource-id="check" bounds="[40,20][60,60]"/></node></hierarchy>'
        plan = self.plan()
        plan["steps"][0]["selector"]["ancestor"] = {
            "equals": {"resource-id": "row"}, "descendant": {"equals": {"text": "Alpha"}}}
        result = ReferenceAgent(plan).decide({**self.observation(), "xml": xml}, "goal", [])
        self.assertEqual(result["coords"], [20, 40])

    def test_text_without_target_retains_focus(self):
        plan = self.plan()
        plan["steps"][0] = {"name": "type", "action": {"action": "text", "coords": [], "input_text": "new"}}
        result = ReferenceAgent(plan).decide(self.observation(), "goal", [])
        self.assertEqual(result["coords"], [])

    def test_hidden_and_out_of_screen_targets_rejected(self):
        for xml in (XML.replace('enabled="true"', 'enabled="false"'), XML.replace('[10,20]', '[-10,20]')):
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                ReferenceAgent(self.plan()).decide({**self.observation(), "xml": xml}, "goal", [])

    def test_empty_path_and_early_termination_rejected(self):
        for count in (0, 21):
            plan = self.plan()
            plan["steps"] = [{"name": str(i), "action": {"action": "done"}} for i in range(count)]
            with self.assertRaises(ValueError):
                validate_plan(plan)
        plan = self.plan()
        plan["steps"][0] = {"name": "early", "action": {"action": "done"}}
        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_fixed_pixel_and_scenario_leak_rejected(self):
        plan = self.plan()
        plan["steps"][0] = {"name": "pixel", "action": {"action": "tap", "coords": [1, 2]}}
        with self.assertRaises(ValueError):
            validate_plan(plan)
        plan = self.plan()
        plan["scenario_id"] = "not_allowed_in_normal"
        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_steps_copied_and_exhaustion_explicit(self):
        plan = self.plan()
        agent = ReferenceAgent(plan)
        plan["steps"].clear()
        agent.decide(self.observation(), "goal", [])
        self.assertEqual(agent.decide(self.observation(), "goal", []), {"action": "done"})
        with self.assertRaisesRegex(ValueError, "exhausted"):
            agent.decide(self.observation(), "goal", [])

    def test_multiwindow_capture_is_an_explicit_boolean_plan_option(self):
        plan = self.plan()
        for value in (True, False):
            plan["include_system_windows"] = value
            validate_plan(plan)
        for invalid in (1, "true", None):
            plan["include_system_windows"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_plan(plan)

    def test_long_reference_uses_the_runners_configured_budget(self):
        plan = self.plan()
        plan["steps"] = [{"name": str(i), "action": {"action": "wait"}} for i in range(249)]
        plan["steps"].append({"name": "finish", "action": {"action": "done"}})
        agent = ReferenceAgent(plan)
        actions = [agent.decide(self.observation(), "goal", []) for _ in range(250)]
        self.assertEqual(actions, [{"action": "wait"}] * 249 + [{"action": "done"}])

    def swipe_plan(self, direction="down"):
        plan = self.plan()
        plan["steps"][0] = {"name": "reveal_title", "selector": {"equals": {"resource-id": "scroller"}},
                            "direction": direction, "action": {"action": "swipe", "duration_ms": 500}}
        return plan

    def test_swipe_uses_current_public_container_bounds_in_both_directions(self):
        for bounds, down in (("[10,100][110,900]", [60, 300, 60, 700]),
                             ("[20,200][220,1000]", [120, 400, 120, 800])):
            xml = f'<hierarchy><node resource-id="scroller" scrollable="true" bounds="{bounds}"/></hierarchy>'
            for direction in ("up", "down"):
                action = ReferenceAgent(self.swipe_plan(direction)).decide({**self.observation(), "xml": xml}, "", [])
                self.assertEqual(action["coords"], down if direction == "down" else down[2:] + down[:2])
                self.assertEqual(action["action"], "swipe")

    def test_swipe_requires_direction_selector_and_no_fixed_coordinates(self):
        invalid = []
        plan = self.swipe_plan(); del plan["steps"][0]["direction"]; invalid.append(plan)
        plan = self.swipe_plan(); del plan["steps"][0]["selector"]; invalid.append(plan)
        plan = self.swipe_plan("diagonal"); invalid.append(plan)
        plan = self.swipe_plan(["down"]); invalid.append(plan)
        plan = self.swipe_plan(); plan["steps"][0]["action"]["coords"] = [1, 2, 3, 4]; invalid.append(plan)
        plan = self.plan(); plan["steps"][0]["direction"] = "down"; invalid.append(plan)
        for plan in invalid:
            with self.assertRaises(ValueError):
                validate_plan(plan)

    def test_expand_material_sheet_uses_visible_bounds_without_scrollable_flag(self):
        plan = self.swipe_plan("up")
        plan["steps"][0]["selector"] = {"equals": {"resource-id": "org.wikipedia:id/design_bottom_sheet"}}
        attrs = ('resource-id="org.wikipedia:id/design_bottom_sheet" '
                 'class="android.widget.FrameLayout" dismissable="true" '
                 'scrollable="false" bounds="[0,1056][1080,2274]"')
        xml = '<hierarchy><node ' + attrs + '/></hierarchy>'
        action = ReferenceAgent(plan).decide({**self.observation(), "xml": xml}, "", [])
        self.assertEqual(action["coords"], [540, 1970, 540, 1360])
        for changed in (attrs.replace('dismissable="true"', 'dismissable="false"'),
                        attrs.replace('android.widget.FrameLayout', 'android.widget.TextView')):
            with self.assertRaises(ValueError):
                ReferenceAgent(plan).decide({**self.observation(), "xml": '<hierarchy><node ' + changed + '/></hierarchy>'}, "", [])

    def test_swipe_rejects_missing_empty_outside_and_non_scrollable_bounds(self):
        for attrs in ('scrollable="true"', 'scrollable="true" bounds="[0,0][0,0]"',
                      'scrollable="true" bounds="[-1,0][100,100]"',
                      'scrollable="true" bounds="[0,0][100,2401]"',
                      'scrollable="true" bounds="[0,0][100,2]"',
                      'scrollable="false" bounds="[0,0][100,100]"',
                      'displayed="false" scrollable="true" bounds="[0,0][100,100]"'):
            xml = f'<hierarchy><node resource-id="scroller" {attrs}/></hierarchy>'
            agent = ReferenceAgent(self.swipe_plan())
            with self.subTest(attrs=attrs), self.assertRaises(ValueError):
                agent.decide({**self.observation(), "xml": xml}, "", [])
            self.assertEqual(agent.index, 0)

    def test_drag_uses_two_public_targets_and_preserves_one_decision(self):
        plan = self.plan()
        plan["steps"][0]["action"] = {"action": "drag", "duration_ms": 750, "hold_ms": 0}
        plan["steps"][0]["destination"] = {"equals": {"resource-id": "check"},
                                          "ancestor": {"equals": {"text": "Beta"}}}
        agent = ReferenceAgent(plan)
        self.assertEqual(agent.decide(self.observation(), "goal", []),
                         {"action": "drag", "coords": [20, 40, 50, 40], "duration_ms": 750, "hold_ms": 0})
        self.assertEqual(agent.index, 1)
        for change in ({"equals": {"resource-id": "check"}},
                       {"equals": {"resource-id": "missing"}}, plan["steps"][0]["selector"]):
            bad = deepcopy(plan)
            bad["steps"][0]["destination"] = change
            with self.assertRaises(ValueError):
                ReferenceAgent(bad).decide(self.observation(), "goal", [])
        for field in ("selector", "destination"):
            bad = deepcopy(plan)
            del bad["steps"][0][field]
            with self.assertRaises(ValueError):
                validate_plan(bad)
        plan["steps"][0]["action"]["coords"] = [1, 2, 3, 4]
        with self.assertRaises(ValueError):
            validate_plan(plan)

    def test_drag_anchor_tracks_public_rect_without_private_action_fields(self):
        for destination_bounds, expected in (('[40,20][60,60]', [50, 30]),
                                             ('[80,100][120,180]', [100, 120])):
            plan = self.plan()
            plan['steps'][0].update(action={'action': 'drag', 'hold_ms': 300, 'duration_ms': 650},
                destination={'equals': {'resource-id': 'check'}, 'ancestor': {'equals': {'text': 'Beta'}}},
                destination_anchor=[.5, .25])
            original = deepcopy(plan)
            agent = ReferenceAgent(plan)
            result = agent.decide({**self.observation(), 'xml': XML.replace('[40,20][60,60]', destination_bounds)}, '', [])
            self.assertEqual(result, {'action': 'drag', 'hold_ms': 300, 'duration_ms': 650,
                                      'coords': [20, 40, *expected]})
            self.assertEqual(plan, original)
            self.assertEqual(agent.index, 1)

    def test_drag_anchor_rejects_same_node_and_same_original_center(self):
        for kind in ('same_node', 'same_center', 'same_final_point'):
            plan = self.plan()
            plan['steps'][0].update(action={'action': 'drag'}, destination_anchor=[.5, .25],
                destination={'equals': {'resource-id': 'check'}, 'ancestor': {'equals': {'text': 'Beta'}}})
            xml = XML
            if kind == 'same_node':
                plan['steps'][0]['destination'] = {'equals': {'resource-id': 'check', 'enabled': 'true'}}
            elif kind == 'same_center':
                xml = XML.replace('[40,20][60,60]', '[0,0][40,80]')
            else:
                xml = XML.replace('[40,20][60,60]', '[10,30][30,70]')
            agent = ReferenceAgent(plan)
            with self.subTest(kind=kind), self.assertRaises(ValueError):
                agent.decide({**self.observation(), 'xml': xml}, '', [])
            self.assertEqual(agent.index, 0)

    def test_drag_anchor_is_step_only_and_rejects_invalid_values(self):
        plan = self.plan()
        plan['steps'][0].update(action={'action': 'drag'},
            destination={'equals': {'resource-id': 'check'}, 'ancestor': {'equals': {'text': 'Beta'}}})
        for anchor in (None, [], [.5], [False, .5], [float('nan'), .5], [.5, float('inf')],
                       [.5, -.1], [1.1, .5], ['.5', .5]):
            bad = deepcopy(plan)
            bad['steps'][0]['destination_anchor'] = anchor
            with self.subTest(anchor=anchor), self.assertRaises(ValueError):
                validate_plan(bad)
        for placement in ('non_drag', 'inside_action'):
            bad = deepcopy(plan)
            if placement == 'non_drag':
                bad = self.plan()
                bad['steps'][0]['destination_anchor'] = [.5, .25]
            else:
                bad['steps'][0]['action']['destination_anchor'] = [.5, .25]
            with self.subTest(placement=placement), self.assertRaises(ValueError):
                validate_plan(bad)


class ExcludedDescendantTests(unittest.TestCase):
    XML = '''<hierarchy><node resource-id="results">
      <node resource-id="result" content-desc="Ferry Building, San Francisco" bounds="[10,20][110,120]">
        <node text="Ferry Building"/><node text="San Francisco"/><node content-desc="Transit station"/>
      </node>
      <node resource-id="result" content-desc="Ferry Building, San Francisco" bounds="[10,220][110,320]">
        <node text="Ferry Building"/><node text="San Francisco"/><node content-desc="Landmark"/>
      </node>
    </node></hierarchy>'''

    def selector(self):
        return {"equals": {"resource-id": "result", "content-desc": "Ferry Building, San Francisco"},
                "descendant": {"equals": {"text": "Ferry Building"}},
                "not_descendant": {"equals": {"content-desc": "Transit station"}}}

    def plan(self):
        return {"version": 1, "task_id": 2046, "mode": "no_takeover", "steps": [
            {"name": "choose_landmark", "selector": self.selector(), "action": {"action": "tap"},
             "guards": [{"selector": self.selector(), "count": 1}]},
            {"name": "finish", "action": {"action": "done"}}]}

    def test_excludes_same_named_station_using_only_current_public_children(self):
        selector = self.selector()
        self.assertEqual([n.get("bounds") for n in matching_nodes(self.XML, selector)], ["[10,220][110,320]"])
        no_exclusion = deepcopy(selector)
        del no_exclusion["not_descendant"]
        self.assertEqual(len(matching_nodes(self.XML, no_exclusion)), 2)
        observation = {"xml": self.XML, "width": 1080, "height": 2400,
                       "private_evaluator_hint": "prefer first row"}
        agent = ReferenceAgent(self.plan())
        self.assertEqual(agent.decide(observation, "Ferry Building", []), {"action": "tap", "coords": [60, 270]})
        self.assertEqual(agent.index, 1)

    def test_two_remaining_matches_and_zero_matches_do_not_advance(self):
        for xml in (self.XML.replace('content-desc="Transit station"', 'content-desc="Landmark"'),
                    self.XML.replace('content-desc="Landmark"', 'content-desc="Transit station"')):
            plan = self.plan()
            plan["steps"][0].pop("guards")
            agent = ReferenceAgent(plan)
            with self.subTest(xml=xml), self.assertRaisesRegex(ValueError, "unique"):
                agent.decide({"xml": xml, "width": 1080, "height": 2400}, "", [])
            self.assertEqual(agent.index, 0)

    def test_exclusion_is_strict_descendant_not_self_or_sibling(self):
        selector = {"equals": {"resource-id": "result"},
                    "not_descendant": {"equals": {"content-desc": "Transit station"}}}
        xml = '''<hierarchy><node resource-id="result" content-desc="Transit station" bounds="[1,1][10,10]"/>
                 <node resource-id="other"><node content-desc="Transit station"/></node></hierarchy>'''
        self.assertEqual(len(matching_nodes(xml, selector)), 1)

    def test_exclusion_composes_with_ancestor_and_nested_descendant(self):
        selector = {"equals": {"text": "Ferry Building"}, "ancestor": self.selector()}
        self.assertEqual(len(matching_nodes(self.XML, selector)), 1)
        nested = self.XML.replace('<node content-desc="Transit station"/>',
                                 '<node resource-id="badge"><node content-desc="Transit station"/></node>')
        selector = self.selector()
        selector["not_descendant"] = {"equals": {"resource-id": "badge"},
                                     "descendant": {"equals": {"content-desc": "Transit station"}}}
        self.assertEqual([n.get("bounds") for n in matching_nodes(nested, selector)], ["[10,220][110,320]"])

    def test_exclusion_requires_full_valid_selector_and_bounded_recursion(self):
        for invalid in (None, [], {}, {"equals": {}}, {"equals": {"text": 1}},
                        {"equals": {"text": "x"}, "private": True}):
            selector = self.selector()
            selector["not_descendant"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                validate_selector(selector)
        selector = {"equals": {"text": "leaf"}}
        for _ in range(4):
            selector = {"equals": {"resource-id": "row"}, "not_descendant": selector}
        validate_selector(selector)
        with self.assertRaises(ValueError):
            validate_selector({"equals": {"text": "extra"}, "ancestor": selector})


if __name__ == "__main__":
    unittest.main()
