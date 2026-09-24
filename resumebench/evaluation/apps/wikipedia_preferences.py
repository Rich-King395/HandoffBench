"""Read only the three UI-calibrated Wikipedia appearance preferences.

Missing values stay missing: preparation writes explicit settings through UI,
and the scorer never guesses application defaults. Unrelated preferences are
neither returned nor persisted as evaluation evidence.
"""
from __future__ import annotations

import shlex
import subprocess
import time
import xml.etree.ElementTree as ET

PREFERENCES = '/data/data/org.wikipedia/shared_prefs/org.wikipedia_preferences.xml'
KEY_TYPES = {'colorTheme': 'int', 'textSizeMultiplier': 'int', 'matchSystemTheme': 'boolean'}
INITIAL_APPEARANCE = {'colorTheme': 0, 'textSizeMultiplier': 0, 'matchSystemTheme': False}
CHECKPOINT_APPEARANCE = {**INITIAL_APPEARANCE, 'colorTheme': 1}
GOAL_APPEARANCE = {**CHECKPOINT_APPEARANCE, 'textSizeMultiplier': 2}


def parse_appearance_preferences(raw):
    if len(raw) > 2_000_000:
        raise ValueError('wikipedia_preferences_exceed_limit')
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError('invalid_wikipedia_preferences_xml') from exc
    if root.tag != 'map':
        raise ValueError('invalid_wikipedia_preferences_root')
    values = {}
    for node in root:
        name = node.get('name')
        if name not in KEY_TYPES:
            continue
        if name in values or node.tag != KEY_TYPES[name] or set(node.attrib) != {'name', 'value'}:
            raise ValueError('invalid_wikipedia_appearance_preference')
        value = node.get('value')
        if node.tag == 'boolean':
            if value not in ('true', 'false'):
                raise ValueError('invalid_wikipedia_appearance_boolean')
            values[name] = value == 'true'
        else:
            if not value or value.strip() != value or str(int(value)) != value:
                raise ValueError('invalid_wikipedia_appearance_integer')
            values[name] = int(value)
    return values


def read_appearance_preferences(adb_path, serial, *, deadline):
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ValueError('expired_wikipedia_preferences_deadline')
    result = subprocess.run([str(adb_path), '-s', serial, 'shell',
                             shlex.join(['su', '0', 'cat', PREFERENCES])],
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=min(30, remaining))
    if result.returncode or result.stderr.strip() or time.monotonic() > deadline:
        raise ValueError('wikipedia_preferences_read_failed')
    return parse_appearance_preferences(result.stdout)


def valid_appearance(values):
    return (isinstance(values, dict) and set(values) == set(KEY_TYPES)
            and type(values['colorTheme']) is int and 0 <= values['colorTheme'] <= 3
            and type(values['textSizeMultiplier']) is int and -5 <= values['textSizeMultiplier'] <= 15
            and type(values['matchSystemTheme']) is bool)
