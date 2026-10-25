"""Recognize the measured guest welcome screen without entering sign-in."""
import re
import xml.etree.ElementTree as ET

PACKAGE = "com.amazon.mShop.android.shopping"
SKIP_TARGET = {"by": "id", "value": PACKAGE + ":id/skip_sign_in_button"}


def guest_welcome(state):
    if state.get("activity") != [PACKAGE + "/com.amazon.mShop.navigation.MainActivity"]:
        return False
    try:
        root = ET.fromstring(state["xml"])
    except (KeyError, TypeError, ET.ParseError):
        return False
    if root.tag != "hierarchy":
        return False
    visible = []
    for node in root.iter("node"):
        if node.get("displayed") != "true":
            continue
        bounds = re.fullmatch(r"\[(-?\d+),(-?\d+)\]\[(-?\d+),(-?\d+)\]", node.get("bounds", ""))
        if not bounds:
            continue
        left, top, right, bottom = map(int, bounds.groups())
        if min(right, 1080) <= max(left, 0) or min(bottom, 2400) <= max(top, 0):
            continue
        if node.get("package") not in {PACKAGE, "com.android.systemui"}:
            return False
        if node.get("package") == PACKAGE:
            if node.get("class", "").endswith(("EditText", "Dialog")):
                return False
            visible.append(node)
    for resource, text, cls in (
        ("signin_to_yourAccount", "Sign in to your account", "android.widget.TextView"),
        ("sign_in_button", "Already a customer? Sign in", "android.widget.Button"),
        ("new_user", "New to Amazon.com? Create an account", "android.widget.Button"),
        ("skip_sign_in_button", "Skip sign in", "android.widget.Button"),
    ):
        matches = [n for n in visible if n.get("resource-id") == PACKAGE + ":id/" + resource]
        if len(matches) != 1:
            return False
        node = matches[0]
        if node.get("text") != text or node.get("class") != cls or node.get("enabled") != "true":
            return False
        if cls == "android.widget.Button" and node.get("clickable") != "true":
            return False
    return True
