"""MAI-Gym's native mobile_use JSON, 999 coordinates and window-wise history."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import re

from resumebench.agents.phonebuddy import APP_PACKAGES
from resumebench.core.agent_protocol import PUBLIC_PROTOCOL_VERSION
from resumebench.devices.android import validate_action
from resumebench.models import api_method_mai_gym as api


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('Duplicate native JSON key')
        result[key] = value
    return result


def _nonfinite(value):
    raise ValueError('Nonfinite native JSON number')


def parse_completion(raw):
    """Parse one native JSON call without executing, repairing or adding tools."""
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError('MAIGym completion must be nonempty native text')
    text = re.sub(r'(?:<\|im_end\|>|<\|endoftext\|>)+$', '', raw.strip()).strip()
    thought = ''
    remainder = text
    if remainder.startswith('<think>'):
        remainder = remainder[len('<think>'):]
        if '</think>' not in remainder:
            raise ValueError('MAIGym reasoning must be closed')
        thought, remainder = remainder.split('</think>', 1)
    elif '</think>' in remainder:
        thought, remainder = remainder.split('</think>', 1)
    if '<think>' in remainder or '</think>' in remainder:
        raise ValueError('Misplaced native reasoning')
    match = re.fullmatch(r'\s*<tool_call>\s*(.*?)\s*</tool_call>\s*', remainder, re.DOTALL)
    if match is None:
        raise ValueError('MAIGym requires exactly one native JSON tool_call')
    call = json.loads(match[1], object_pairs_hook=_unique, parse_constant=_nonfinite)
    json.dumps(call, allow_nan=False)
    if (not isinstance(call, dict) or set(call) != {'name', 'arguments'}
            or call['name'] != 'mobile_use' or not isinstance(call['arguments'], dict)):
        raise ValueError('Only the native mobile_use GUI tool is available')
    return call, thought.strip(), text


def map_mai_gym_action(call, original_size):
    validate_action({'action': 'done'}, *original_size, allow_done=True)
    if (not isinstance(call, dict) or set(call) != {'name', 'arguments'}
            or call['name'] != 'mobile_use' or not isinstance(call['arguments'], dict)):
        raise ValueError('Invalid MAIGym native call')
    args = call['arguments']
    kind = args.get('action_type', args.get('action'))
    if 'action_type' in args and 'action' in args and args['action_type'] != args['action']:
        raise ValueError('Conflicting native action fields')
    fields = {'click': {'coordinate'}, 'double_click': {'coordinate'}, 'long_press': {'coordinate'},
              'type': {'text'}, 'open': {'text'}, 'drag': {'start_coordinate', 'end_coordinate'},
              'system_button': {'button'}, 'wait': {'waiting_time'}, 'ask_user': {'text'},
              'terminate': {'answer', 'status'}, 'answer': {'answer', 'text'}}
    if not isinstance(kind, str) or kind not in fields or set(args) - fields[kind] - {'action_type', 'action'}:
        raise ValueError('Unsupported native MAIGym action or arguments')

    def point(key):
        value = args.get(key)
        if not isinstance(value, (list, tuple)) or len(value) != 2:
            raise ValueError('Native coordinate requires two values')
        result = []
        for c, size in zip(value, original_size):
            if type(c) not in (int, float, str):
                raise ValueError('Native coordinate must be numeric')
            try:
                number = float(c)
            except ValueError:
                raise ValueError('Native coordinate must be finite within [0,999]') from None
            if not math.isfinite(number) or not 0 <= number <= 999:
                raise ValueError('Native coordinate must be finite within [0,999]')
            result.append(min(int(number / 999 * size), size - 1))
        return result

    def text(key='text'):
        value = args.get(key, '')
        if not isinstance(value, str):
            raise ValueError('Native text must be a string')
        return value

    result = {'coords': []}
    if kind in {'click', 'double_click', 'long_press'}:
        result.update(action={'click': 'tap', 'double_click': 'double_tap', 'long_press': 'long_press'}[kind],
                      coords=point('coordinate'))
    elif kind == 'drag':
        result.update(action='drag', coords=point('start_coordinate') + point('end_coordinate'),
                      duration_ms=600, hold_ms=600)
    elif kind == 'type':
        result.update(action='append_text', input_text=text())
    elif kind == 'open':
        app = text()
        result.update(action='launch_app', package=APP_PACKAGES.get(app.casefold(), app))
    elif kind == 'system_button':
        button = args.get('button')
        if not isinstance(button, str) or button.lower() not in {'back', 'home', 'menu', 'enter'}:
            raise ValueError('Unknown native system button')
        # Preserve the pinned official parser's menu->Home compatibility behavior.
        result.update({'action': 'keyevent', 'key': 'ENTER'} if button.lower() == 'enter'
                      else {'action': 'back' if button.lower() == 'back' else 'home'})
    elif kind == 'wait':
        value = args.get('waiting_time', 1)
        if type(value) not in (int, float, str):
            raise ValueError('Native waiting_time must be nonnegative finite seconds')
        seconds = float(value)
        if not math.isfinite(seconds) or seconds < 0:
            raise ValueError('Native waiting_time must be nonnegative finite seconds')
        result.update(action='wait', seconds=seconds)
    elif kind == 'ask_user':
        result.update(action='fail', reason='requires_user_input', meaning=text())
    elif kind == 'answer' or args.get('answer') is not None:
        # Official terminate(answer=...) is an answer, irrespective of its status.
        answer = args.get('answer', args.get('text', ''))
        if not isinstance(answer, (str, int, float, bool)) and answer is not None:
            raise ValueError('Native answer must be a scalar')
        result.update(action='done', reason='native_answer', meaning=str(answer if answer is not None else args.get('text', '')))
    else:
        status = args.get('status', 'success')
        if not isinstance(status, str) or status not in {'success', 'failed', 'failure'}:
            raise ValueError('Native termination status is unknown')
        result.update(action='done' if status == 'success' else 'fail', reason='native_terminate_' + status)
    validated = validate_action(result, *original_size, allow_done=True)
    # Leave host settling to Runner, matching the existing native adapters.
    validated.pop('wait_seconds')
    return validated


class MAIGymAgent:
    public_protocol_version = PUBLIC_PROTOCOL_VERSION

    def __init__(self, configuration=None):
        self._configuration = configuration
        self._history = []
        self._goal = None

    @property
    def descriptor(self):
        config = self._configuration
        return {'name': 'mai_gym', 'adapter_version': 1, 'model': config.model if config else api.DEFAULT_MODEL,
                'base_url': config.base_url if config else api.DEFAULT_BASE_URL,
                'timeout_seconds': config.timeout_seconds if config else api.DEFAULT_TIMEOUT_SECONDS,
                'max_tokens': config.max_tokens if config else None,
                'temperature': config.temperature if config else api.TEMPERATURE,
                'top_p': config.top_p if config else 1.0,
                'configuration_validated': config is not None, 'max_retries': 0,
                'protocol': 'mai_gym_mobile_use_json_action_type', 'history_profile': 'windows_wise',
                'window_size': api.WINDOW_SIZE, 'overlap': api.OVERLAP,
                'history_format': 'native_user_screenshots_assistant_responses',
                'history_scope': 'current_task_only_retained_across_takeover', 'history_limit': None,
                'invalid_output_history': 'retain_observation_and_window_step_without_invalid_reply',
                'history_reset': 'public_task_start_only_no_control_return_prompt',
                'image_transport': 'original_png', 'image_resize': 'none', 'image_overlay': 'none',
                'coordinate_space': 'normalized_999', 'coordinate_mapping': 'min(int(float(c)/999*axis_size),axis_size-1)',
                'enable_thinking': 'checkpoint_template_default_true', 'preserve_thinking': False,
                'prompt_sha256': hashlib.sha256(api.system_prompt().encode()).hexdigest(),
                'prompt_template_sha256': api.PROMPT_SHA256, 'upstream_commit': api.UPSTREAM_COMMIT,
                'continuous_drag_supported': True, 'native_stop_policy': 'official_answer_precedence; independent_scoring',
                'ask_user_policy': 'stop_requires_user_input_no_fabricated_response',
                'requires_backend': 'Appium_append_text_drag_double_tap',
                'formal_readiness': 'registered_native_service_validated_input_drag_full_suite_pending',
                'sampling_profile': 'explicit_experiment_not_official_evaluation_default',
                'upstream_differences': ['zero_parse_and_sdk_retries', 'strict_single_call', '999_edge_clamp',
                    'public_Benchmark_app_list', 'host_append_no_implicit_Enter', 'host_drag_timing',
                    'wait_default_1s', 'ask_user_unavailable', 'explicit_generation_settings']}

    def validate_configuration(self):
        if self._configuration is None:
            self._configuration = api.validate_configuration()

    def validate(self):
        self.validate_configuration()

    def reset(self):
        self._history.clear()
        self._goal = None

    def on_task_start(self, context):
        self.reset()
        self._goal = context.goal

    def decide(self, observation, goal, history):
        self.validate_configuration()
        if not isinstance(history, list):
            raise ValueError('Public own-action history must be a list')
        if self._goal != goal:
            self.reset()
            self._goal = goal
        screenshot = Path(observation['screenshot'])
        size = observation['width'], observation['height']
        image = api.encode_screenshot(screenshot.read_bytes(), *size)
        raw = api.request_action(str(screenshot), self._goal, *size,
                                 configuration=self._configuration, history=deepcopy(self._history))
        turn = {'image': image, 'raw_response': None}
        self._history.append(turn)
        try:
            call, thought, canonical = parse_completion(raw)
            result = map_mai_gym_action(call, size)
        except (ValueError, TypeError, OverflowError, RecursionError):
            return None
        turn['raw_response'] = canonical
        if thought:
            result['thought'] = thought
        return result
