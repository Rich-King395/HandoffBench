"""Deterministic UI reference trajectories for engineering validation only.

No model, private evaluator evidence, or device handle is available here.
Selectors resolve against the same fresh public XML received by an Agent;
the returned actions use the ordinary executor and shared decision budget.
This tests a declared reference path, not natural model behavior.
"""
from copy import deepcopy
import re
import xml.etree.ElementTree as ET

from resumebench.devices.android import validate_action
from resumebench.devices.geometry import point_in_rect, validate_destination_anchor


def validate_selector(selector, depth=0):
    if (depth > 4 or not isinstance(selector, dict)
            or set(selector) - {"equals", "prefixes", "ancestor", "descendant", "not_descendant", "any_of"}
            or not isinstance(selector.get("equals"), dict) or not selector["equals"]):
        raise ValueError("Reference selector requires nonempty equals and optional prefixes or node relationships")
    if any(not isinstance(k, str) or not k or not isinstance(v, str)
           for k, v in selector["equals"].items()):
        raise ValueError("Reference selector attributes must be strings")
    if "prefixes" in selector:
        prefixes = selector["prefixes"]
        if (not isinstance(prefixes, dict) or not prefixes
                or any(not isinstance(k, str) or not k or not isinstance(v, str) or not v
                       for k, v in prefixes.items())):
            raise ValueError("Reference prefixes must be nonempty string attributes")
    for relationship in ("ancestor", "descendant", "not_descendant"):
        if relationship in selector:
            validate_selector(selector[relationship], depth + 1)
    if "any_of" in selector:
        variants = selector["any_of"]
        if not isinstance(variants, list) or not 1 <= len(variants) <= 8:
            raise ValueError("Reference any_of requires one to eight explicit selectors")
        for variant in variants:
            validate_selector(variant, depth + 1)


def matching_nodes(xml, selector):
    return _matching_nodes(ET.fromstring(xml), selector)


def _matching_nodes(root, selector):
    validate_selector(selector)
    if root.tag != "hierarchy":
        raise ValueError("Reference requires normalized Android UI hierarchy")
    parents = {child: parent for parent in root.iter() for child in parent}

    def matches(node, spec):
        if node.tag != "node" or any(node.get(k) != v for k, v in spec["equals"].items()):
            return False
        if any(not node.get(k, "").startswith(v) for k, v in spec.get("prefixes", {}).items()):
            return False
        if "any_of" in spec and not any(matches(node, variant) for variant in spec["any_of"]):
            return False
        if "descendant" in spec and not any(
                child is not node and matches(child, spec["descendant"]) for child in node.iter("node")):
            return False
        if "not_descendant" in spec and any(
                child is not node and matches(child, spec["not_descendant"]) for child in node.iter("node")):
            return False
        if "ancestor" not in spec:
            return True
        parent = parents.get(node)
        while parent is not None:
            if matches(parent, spec["ancestor"]):
                return True
            parent = parents.get(parent)
        return False

    return [node for node in root.iter("node") if matches(node, selector)]


def validate_plan(plan):
    required = {"version", "task_id", "mode", "steps"}
    if (not isinstance(plan, dict) or set(plan) - required - {"scenario_id", "description", "include_system_windows"}
            or not required <= set(plan) or type(plan["version"]) is not int or plan["version"] != 1
            or type(plan["task_id"]) is not int or plan["task_id"] <= 0
            or plan["mode"] not in {"no_takeover", "takeover"}):
        raise ValueError("Invalid reference plan contract")
    if "include_system_windows" in plan and type(plan["include_system_windows"]) is not bool:
        raise ValueError("Reference include_system_windows must be a boolean")
    if plan["mode"] == "takeover":
        if not isinstance(plan.get("scenario_id"), str) or not plan["scenario_id"]:
            raise ValueError("Takeover reference requires scenario_id")
    elif "scenario_id" in plan:
        raise ValueError("Normal reference must not include a scenario")
    steps = plan["steps"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= 20:
        raise ValueError("Reference path must fit the shared 20-decision budget")
    names = set()
    for step in steps:
        if (not isinstance(step, dict) or set(step) - {"name", "action", "selector", "guards", "direction", "destination", "destination_anchor", "wait_if_visible"}
                or not isinstance(step.get("name"), str) or not step["name"]
                or step["name"] in names or not isinstance(step.get("action"), dict)):
            raise ValueError("Reference steps require unique name and action")
        names.add(step["name"])
        action = deepcopy(step["action"])
        if action.get("action") == "drag":
            if "selector" not in step or "destination" not in step:
                raise ValueError("Reference drag requires source and destination UI selectors")
            validate_selector(step["destination"])
            if step["selector"] == step["destination"]:
                raise ValueError("Reference drag selectors must differ")
            if "destination_anchor" in step:
                validate_destination_anchor(step["destination_anchor"])
        elif "destination" in step or "destination_anchor" in step:
            raise ValueError("Reference destination and destination_anchor are only valid for drag")
        if action.get("action") == "swipe":
            if not isinstance(step.get("direction"), str) or step["direction"] not in {"up", "down", "left", "right"} or "selector" not in step:
                raise ValueError("Reference swipe requires a visible control selector and up/down/left/right direction")
        elif "direction" in step:
            raise ValueError("Reference direction is only valid for swipe")
        if "selector" in step:
            validate_selector(step["selector"])
            if action.get("action") not in {"tap", "text", "long_press", "swipe", "drag"} or "coords" in action:
                raise ValueError("Selectors resolve only supported spatial actions without declared coordinates")
            action["coords"] = [1, 1, 1, 2] if action["action"] in {"swipe", "drag"} else [1, 1]
        elif action.get("coords"):
            raise ValueError("Reference spatial actions must use a UI selector")
        validate_action(action, 1080, 2400, allow_done=True)
        guards = step.get("guards", [])
        if not isinstance(guards, list):
            raise ValueError("Reference guards must be a list")
        if "wait_if_visible" in step:
            if action.get("action") not in {"swipe", "back"} or not guards:
                raise ValueError("wait_if_visible requires a guarded public swipe or back step")
            validate_selector(step["wait_if_visible"])
        for guard in guards:
            if not isinstance(guard, dict) or set(guard) != {"selector", "count"}:
                raise ValueError("Reference guard requires selector and count")
            validate_selector(guard["selector"])
            if type(guard["count"]) is not int or guard["count"] < 0:
                raise ValueError("Reference guard count must be nonnegative")
    if steps[-1]["action"].get("action") != "done":
        raise ValueError("Reference must terminate with an explicit done decision")
    if any(s["action"].get("action") in {"done", "fail"} for s in steps[:-1]):
        raise ValueError("Only the final reference decision may terminate")


class ReferenceAgent:
    descriptor = {"name": "deterministic_reference", "model_calls": 0,
                  "scope": "reference_validation_not_model_evaluation"}

    def __init__(self, plan):
        validate_plan(plan)
        self.plan = deepcopy(plan)
        self.index = 0

    @staticmethod
    def _clipped_rect(root, node, observation, *, require_enabled_ancestors=True, clip_hierarchy_dimensions=True):
        """Intersect public ancestor bounds; WebView children may exceed them."""
        def bounds(item):
            match = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", item.get("bounds", ""))
            if not match:
                raise ValueError("Reference visibility needs valid public bounds")
            value = tuple(map(int, match.groups()))
            if value[0] >= value[2] or value[1] >= value[3]:
                raise ValueError("Reference visibility needs nonempty public bounds")
            return value
        raw = bounds(node)
        rect = [0, 0, observation["width"], observation["height"]]
        for index, name in ((2, "width"), (3, "height")):
            value = root.get(name)
            if value is not None:
                if not value.isdigit() or int(value) <= 0:
                    raise ValueError("Invalid public hierarchy dimensions")
                if clip_hierarchy_dimensions:
                    rect[index] = min(rect[index], int(value))
        parents = {child: parent for parent in root.iter() for child in parent}
        current = node
        while current is not None:
            if (current.get("displayed") == "false" or current.get("enabled") == "false"
                    and (current is node or require_enabled_ancestors)):
                return raw, None
            if "bounds" in current.attrib:
                x1, y1, x2, y2 = bounds(current)
                rect = [max(rect[0], x1), max(rect[1], y1), min(rect[2], x2), min(rect[3], y2)]
            current = parents.get(current)
        if rect[0] >= rect[2] or rect[1] >= rect[3]:
            return raw, None
        return raw, tuple(rect)

    @classmethod
    def _fully_visible(cls, root, selector, observation):
        nodes = _matching_nodes(root, selector)
        if len(nodes) > 1:
            raise ValueError("Reference visibility target must be unique")
        if not nodes:
            return False
        raw, clipped = cls._clipped_rect(root, nodes[0], observation)
        return raw == clipped

    @staticmethod
    def _target(xml, selector, observation, name, *, root=None):
        nodes = matching_nodes(xml, selector) if root is None else _matching_nodes(root, selector)
        if len(nodes) != 1:
            raise ValueError(f"Reference target must be unique ({len(nodes)}): {name}")
        node = nodes[0]
        if node.get("enabled") == "false" or node.get("displayed") == "false":
            raise ValueError("Reference target is disabled or hidden: " + name)
        match = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
        if not match:
            raise ValueError("Reference target has invalid bounds")
        x1, y1, x2, y2 = map(int, match.groups())
        if not (0 <= x1 < x2 <= observation["width"] and 0 <= y1 < y2 <= observation["height"]):
            raise ValueError("Reference target must be fully within the screen")
        return node, (x1, y1, x2, y2)

    def decide(self, observation, goal, history):
        if self.index >= len(self.plan["steps"]):
            raise ValueError("Reference trajectory exhausted")
        step = self.plan["steps"][self.index]
        xml = observation["xml"]
        root = ET.fromstring(xml)
        for guard in step.get("guards", []):
            if len(_matching_nodes(root, guard["selector"])) != guard["count"]:
                raise ValueError("Reference page guard failed: " + step["name"])
        if "wait_if_visible" in step and self._fully_visible(root, step["wait_if_visible"], observation):
            # This is one ordinary, recorded decision, never a hidden scroll
            # loop or a skipped budget entry. Later steps still run normally.
            action = {"action": "wait", "seconds": 0.1}
            validate_action(action, observation["width"], observation["height"], allow_done=True)
            self.index += 1
            return action
        action = deepcopy(step["action"])
        if "selector" in step:
            node, (x1, y1, x2, y2) = self._target(xml, step["selector"], observation, step["name"], root=root)
            if action["action"] == "swipe":
                if step["direction"] in {"left", "right"}:
                    # Swipe-to-dismiss rows are clickable but not scrollable.
                    # Derive the entire gesture from the exact current public
                    # control; unlike a scroll viewport it must not be clipped.
                    # Disabled ViewGroup handling applies to that container,
                    # not its explicitly enabled interactive child rows.
                    # Appium hierarchy height is a usable-height metadata value
                    # without a screen-space origin, not an absolute bottom.
                    # Screenshot size and ancestor bounds define this viewport.
                    raw, clipped = self._clipped_rect(root, node, observation,
                        require_enabled_ancestors=False, clip_hierarchy_dimensions=False)
                    if raw != clipped:
                        raise ValueError("Reference horizontal swipe target must be fully visible")
                    if (node.get("enabled") != "true"
                            or not (node.get("clickable") == "true" or node.get("scrollable") == "true")
                            or x2 - x1 < 10 or y2 - y1 < 2):
                        raise ValueError("Reference horizontal swipe requires an enabled interactive control with usable width")
                    center_y = (y1 + y2) // 2
                    start_x, end_x = x1 + (x2 - x1) * 9 // 10, x1 + (x2 - x1) // 10
                    if step["direction"] == "right":
                        start_x, end_x = end_x, start_x
                    action["coords"] = [start_x, center_y, end_x, center_y]
                else:
                    if "wait_if_visible" in step:
                        _, clipped = self._clipped_rect(root, node, observation)
                        if clipped is None:
                            raise ValueError("Reference scroll container is not visible")
                        x1, y1, x2, y2 = clipped
                    # Material bottom sheets expose dragging through their container,
                    # while Android reports scrollable=false until expanded.
                    bottom_sheet = (node.get("class") == "android.widget.FrameLayout"
                                    and node.get("dismissable") == "true"
                                    and node.get("resource-id", "").endswith(":id/design_bottom_sheet"))
                    if (node.get("scrollable") != "true" and not bottom_sheet) or y2 - y1 < 4:
                        raise ValueError("Reference swipe requires a scrollable container or dismissable bottom sheet with usable height")
                    center_x = (x1 + x2) // 2
                    start_y, end_y = y1 + (y2 - y1) // 4, y2 - (y2 - y1) // 4
                    if step["direction"] == "up":
                        start_y, end_y = end_y, start_y
                    action["coords"] = [center_x, start_y, center_x, end_y]
            else:
                action["coords"] = [(x1 + x2) // 2, (y1 + y2) // 2]
                if action["action"] == "drag":
                    destination, bounds = self._target(xml, step["destination"], observation, step["name"], root=root)
                    if destination is node or action["coords"] == point_in_rect(bounds, [0.5, 0.5]):
                        raise ValueError("Reference drag targets must be different nodes with different centers")
                    action["coords"] += point_in_rect(bounds, step.get("destination_anchor", [0.5, 0.5]))
        validate_action(action, observation["width"], observation["height"], allow_done=True)
        self.index += 1
        return action
