"""OpenMobile-2's native Thought/XML session and AndroidWorld GUI actions."""
from __future__ import annotations

from copy import deepcopy
from decimal import Decimal, InvalidOperation
import json
import math
from pathlib import Path
import re

from resumebench.agents.phonebuddy import APP_PACKAGES
from resumebench.devices.android import validate_action
from resumebench.models import api_method_openmobile as api


_FIELDS = {'action', 'coordinate', 'coordinate2', 'text', 'time', 'button', 'status', 'app_name', 'key'}


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate native JSON key')
        result[key] = value
    return result


def _nonfinite(_value):
    raise ValueError('Nonfinite native JSON number')


def _json(text):
    return json.loads(text, object_pairs_hook=_unique_object, parse_constant=_nonfinite)


def _response_text(raw):
    if isinstance(raw, str):
        return raw
    if not isinstance(raw, dict) or set(raw) != {'content', 'tool_calls', 'reasoning'}:
        raise ValueError('OpenMobile completion must be native text or a response envelope')
    text, calls, reasoning = raw['content'], raw['tool_calls'], raw['reasoning']
    if not isinstance(text, str) or not isinstance(reasoning, str) or not isinstance(calls, list):
        raise ValueError('Malformed OpenMobile response envelope')
    if calls:
        if len(calls) != 1 or '<tool_call>' in text:
            raise ValueError('OpenMobile requires exactly one native call')
        call = calls[0]
        if not isinstance(call, dict) or set(call) != {'name', 'arguments'} or call['name'] != 'mobile_use':
            raise ValueError('Only the native mobile_use tool is available')
        args = _json(call['arguments']) if isinstance(call['arguments'], str) else call['arguments']
        if not isinstance(args, dict) or any(not isinstance(k, str) or k not in _FIELDS for k in args):
            raise ValueError('Invalid native tool arguments')
        parts = ['<tool_call>', '<function=mobile_use>']
        for key, value in args.items():
            value = json.dumps(value, ensure_ascii=False, allow_nan=False) if isinstance(value, (dict, list)) else str(value)
            parts.extend([f'<parameter={key}>', value, '</parameter>'])
        parts.extend(['</function>', '</tool_call>'])
        text = text.rstrip() + '\n' + '\n'.join(parts)
    if reasoning and not re.search(r'<think(?:ing)?>|(?im:^\s*Thought\s*:)', text):
        text = f'<thinking>{reasoning}</thinking>\n{text}'
    return text


def parse_completion(raw):
    """Return (call, thought, native history text), without a repair request."""
    text = re.sub(r'(?:<\|im_end\|>|<\|endoftext\|>)+$', '', _response_text(raw).strip()).strip()
    if text.count('<tool_call>') != 1 or text.count('</tool_call>') != 1:
        raise ValueError('OpenMobile requires exactly one complete tool_call')
    match = re.fullmatch(r'(.*?)<tool_call>\s*(.*?)\s*</tool_call>\s*', text, re.DOTALL)
    if match is None:
        raise ValueError('Unexpected text after the native call')
    prefix, body = match.groups()
    prefix = prefix.strip()
    if prefix.startswith(('<think>', '<thinking>')):
        thinking = re.fullmatch(r'<(think|thinking)>(.*?)</\1>\s*(.*)', prefix, re.DOTALL)
        if thinking is None:
            raise ValueError('Unclosed native reasoning')
        prefix = '\n'.join(p.strip() for p in thinking.groups()[1:] if p.strip())
    if re.search(r'</?think(?:ing)?>', prefix):
        raise ValueError('Misplaced native reasoning tags')
    if prefix and not re.match(r'(?i)^Thought\s*:', prefix):
        prefix = 'Thought: ' + prefix
    thought = re.sub(r'(?i)^Thought\s*:\s*', '', prefix).strip()
    if body.startswith('{'):
        call = _json(body)
        if not isinstance(call, dict) or set(call) != {'name', 'arguments'}:
            raise ValueError('Native JSON compatibility call requires name and arguments')
    else:
        function = re.fullmatch(r'<function=mobile_use>\s*(.*?)\s*</function>', body, re.DOTALL)
        if function is None:
            raise ValueError('Only one native mobile_use function is available')
        arguments, end = {}, 0
        for parameter in re.finditer(r'<parameter=([A-Za-z_][A-Za-z_0-9]*)>(.*?)</parameter>', function[1], re.DOTALL):
            if function[1][end:parameter.start()].strip():
                raise ValueError('Unexpected text between native parameters')
            key, value = parameter.groups()
            if key in arguments:
                raise ValueError('Duplicate native XML parameter')
            value = value.strip()
            if key in {'text', 'action', 'button', 'status', 'app_name', 'key'}:
                if value.startswith('"'):
                    decoded = _json(value)
                    arguments[key] = decoded
                else:
                    arguments[key] = value
            else:
                try:
                    decoded = _json(value)
                except json.JSONDecodeError:
                    decoded = value
                arguments[key] = value if type(decoded) in (int, float) else decoded
            end = parameter.end()
        if function[1][end:].strip():
            raise ValueError('Malformed native XML parameters')
        call = {'name': 'mobile_use', 'arguments': arguments}
    if call.get('name') != 'mobile_use' or not isinstance(call.get('arguments'), dict):
        raise ValueError('Only the native mobile_use GUI tool is available')
    if set(call['arguments']) - _FIELDS:
        raise ValueError('Unknown native argument')
    canonical = (prefix + '\n' if prefix else '') + text[len(match[1]):].strip()
    return call, thought, canonical


def _seconds(value):
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ValueError('Native time must be finite positive seconds')
    try:
        seconds = Decimal(str(value))
    except InvalidOperation:
        raise ValueError('Native time must be finite positive seconds') from None
    if not seconds.is_finite() or not 0 < seconds <= 60:
        raise ValueError('Native time must be within (0, 60] seconds')
    return seconds


def map_openmobile_action(call, original_size):
    validate_action({'action': 'done'}, *original_size, allow_done=True)
    if (not isinstance(call, dict) or set(call) != {'name', 'arguments'}
            or call['name'] != 'mobile_use' or not isinstance(call['arguments'], dict)):
        raise ValueError('Invalid native OpenMobile call')
    args = call['arguments']
    if set(args) - _FIELDS:
        raise ValueError('Unknown native argument')
    kind = args.get('action')
    if not isinstance(kind, str):
        raise ValueError('Native action must be text')

    def point(key):
        p = args.get(key)
        if (not isinstance(p, (list, tuple)) or len(p) != 2
                or any(type(c) not in (int, float) or not math.isfinite(c) or not 0 <= c < 1000 for c in p)):
            raise ValueError('Native coordinates must contain two finite values in [0, 1000)')
        return [int(p[0] / 1000 * original_size[0]), int(p[1] / 1000 * original_size[1])]

    result = {'coords': []}
    if kind in {'click', 'left_click', 'long_press'}:
        result.update(action='long_press' if kind == 'long_press' else 'tap', coords=point('coordinate'))
        if kind == 'long_press':
            ms = _seconds(args.get('time', 1)) * 1000
            if ms != ms.to_integral_value():
                raise ValueError('Native long_press must resolve to integer milliseconds')
            result['duration_ms'] = int(ms)
    elif kind == 'swipe':
        result.update(action='swipe', coords=point('coordinate') + point('coordinate2'), duration_ms=500)
    elif kind == 'type':
        if not isinstance(args.get('text'), str):
            raise ValueError('Native type requires string text')
        result.update(action='type_and_enter', input_text=args['text'])
    elif kind == 'system_button':
        button = args.get('button')
        if not isinstance(button, str):
            raise ValueError('Native system_button requires button')
        buttons = {'back': {'action': 'back'}, 'home': {'action': 'home'},
                   'enter': {'action': 'keyevent', 'key': 'ENTER'},
                   'menu': {'action': 'keyevent', 'key': 'APP_SWITCH'}}
        if button.lower() not in buttons:
            raise ValueError('Unknown native system button')
        result.update(buttons[button.lower()])
    elif kind == 'key':
        result.update(action='keyevent', key=args.get('key', args.get('text')))
    elif kind in {'open', 'open_app'}:
        app = args.get('text') or args.get('app_name')
        if not isinstance(app, str):
            raise ValueError('Native open requires app text')
        result.update(action='launch_app', package=APP_PACKAGES.get(app.casefold(), app))
    elif kind == 'wait':
        result.update(action='wait', seconds=float(_seconds(args.get('time', 1))))
    elif kind == 'answer':
        if not isinstance(args.get('text'), str):
            raise ValueError('Native answer requires text')
        result.update(action='done', reason='native_answer', meaning=args['text'])
    elif kind == 'terminate':
        status = args.get('status')
        if not isinstance(status, str) or status.lower() not in {'success', 'failure'}:
            raise ValueError('Native terminate requires success or failure')
        result.update(action='done' if status.lower() == 'success' else 'fail', reason='native_terminate_' + status.lower())
    else:
        raise ValueError('Unsupported native action; no silent wait fallback')
    validated = validate_action(result, *original_size, allow_done=True)
    # Leave host settling to Runner, matching the existing native adapters.
    validated.pop('wait_seconds')
    return validated


class OpenMobileAgent:
    def __init__(self, configuration=None):
        self._configuration = configuration
        self._history = []
        self._goal = None

    @property
    def descriptor(self):
        config = self._configuration
        return {'name': 'openmobile', 'adapter_version': 1,
                'model': config.model if config else api.DEFAULT_MODEL,
                'base_url': config.base_url if config else api.DEFAULT_BASE_URL,
                'timeout_seconds': config.timeout_seconds if config else api.DEFAULT_TIMEOUT_SECONDS,
                'max_tokens': config.max_tokens if config else None,
                'configuration_validated': config is not None,
                'output_limit_policy': 'required_explicit_setting_upstream_omits_limit',
                'protocol': 'qwen35_thought_session', 'enable_thinking': False, 'temperature': api.TEMPERATURE,
                'max_retries': 0, 'history_format': 'full_native_assistant_session',
                'history_image_slots_including_current': api.HISTORY_IMAGES,
                'history_scope': 'current_task_only_retained_across_takeover',
                'history_limit': None, 'task_query': 'first_user_message_only',
                'image_transport': 'original_png', 'image_resize': 'none', 'image_overlay': 'none',
                'coordinate_mapping': 'int(c / 1000 * axis_size)', 'coordinate_space': 'normalized_1000',
                'prompt_sha256': api.PROMPT_SHA256, 'upstream_commit': api.UPSTREAM_COMMIT,
                'profile': 'AndroidWorld_GUI_only', 'native_stop_policy': 'terminate_status_or_answer; independent_scoring',
                'continuous_drag_supported': False, 'formal_readiness': 'pending_native_swipe_VLC_reachability',
                'upstream_differences': ['zero_retries', 'strict_single_call', 'Menu_and_key_execute',
                                         'honor_time', 'exact_Appium_text_then_Enter', 'explicit_output_limit']}

    def validate_configuration(self):
        if self._configuration is None:
            self._configuration = api.validate_configuration()

    def validate(self):
        self.validate_configuration()

    def reset(self):
        self._history.clear()
        self._goal = None

    def decide(self, observation, goal, history):
        self.validate_configuration()
        if not isinstance(history, list):
            raise ValueError('Public own-action history must be a list')
        if not history or self._goal != goal:
            self.reset()
            self._goal = goal
        screenshot = Path(observation['screenshot'])
        size = observation['width'], observation['height']
        image = api.encode_screenshot(screenshot.read_bytes(), *size)
        raw = api.request_action(str(screenshot), self._goal, *size,
                                 configuration=self._configuration, history=deepcopy(self._history))
        try:
            call, thought, canonical = parse_completion(raw)
            result = map_openmobile_action(call, size)
        except (ValueError, OverflowError, RecursionError):
            return None
        if thought:
            result['thought'] = thought
        self._history.append({'image': image, 'raw_response': canonical})
        return result
