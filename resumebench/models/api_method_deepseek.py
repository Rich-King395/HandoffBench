"""DeepSeek screenshot requests with explicit, lazy local configuration.

Importing this module does not read .env, import an SDK, or contact a service.
Only the public screenshot, task goal and bounded Agent history enter requests.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
import math
import os
from pathlib import Path
from urllib.parse import urlsplit


ENV_FILE = Path(__file__).resolve().parents[2] / ".env"
DEFAULT_MODEL = "deepseek-flash"
DEFAULT_BASE_URL = "https://api.deepseek.com"
DEFAULT_TIMEOUT_SECONDS = 120.0
ENABLE_THINKING = False


@dataclass(frozen=True)
class DeepSeekConfiguration:
    api_key: str = field(repr=False)
    model: str = DEFAULT_MODEL
    base_url: str = DEFAULT_BASE_URL
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


def _openai_class():
    try:
        from openai import OpenAI
    except ImportError:
        raise ValueError("DeepSeek requires the openai package; install requirements.txt") from None
    return OpenAI


def validate_configuration() -> DeepSeekConfiguration:
    """Load and validate credentials locally, without making an API request."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        raise ValueError("DeepSeek requires python-dotenv; install requirements.txt") from None
    load_dotenv(ENV_FILE, override=False)
    api_key = os.environ.get("DEEPSEEK_API_KEY", "").strip()
    if not api_key:
        raise ValueError("DeepSeek API key is not configured. Set DEEPSEEK_API_KEY in .env or the environment.")
    model = os.environ.get("DEEPSEEK_MODEL", DEFAULT_MODEL).strip()
    if not model or any(char.isspace() for char in model):
        raise ValueError("DEEPSEEK_MODEL must be a nonempty model identifier without whitespace")
    if model == "deepseek-v4-pro":
        raise ValueError("DEEPSEEK_MODEL must support images; deepseek-v4-pro is text-only")
    base_url = os.environ.get("DEEPSEEK_BASE_URL", DEFAULT_BASE_URL).strip().rstrip("/")
    try:
        parsed = urlsplit(base_url)
        valid_url = (parsed.scheme in {"http", "https"} and parsed.hostname
                     and parsed.username is None and parsed.password is None
                     and not parsed.query and not parsed.fragment
                     and not any(char.isspace() for char in base_url))
        parsed.port  # Reject malformed port numbers before any request.
    except ValueError:
        valid_url = False
    if not valid_url:
        raise ValueError("DEEPSEEK_BASE_URL must be an HTTP(S) URL without credentials, query or fragment")
    try:
        timeout = float(os.environ.get("DEEPSEEK_TIMEOUT_SECONDS", str(DEFAULT_TIMEOUT_SECONDS)))
    except ValueError:
        timeout = float("nan")
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("DEEPSEEK_TIMEOUT_SECONDS must be a finite positive number")
    _openai_class()  # Fail before device setup if the optional SDK is missing.
    return DeepSeekConfiguration(api_key=api_key, model=model, base_url=base_url, timeout_seconds=timeout)


def _prompt(task_goal, screen_width, screen_height, history, *, allow_long_press=False, allow_drag=False):
    # The runner already bounds history; repeat the bound and allowlist here
    # so an extended observation/history record cannot leak evaluator metadata.
    public_history = [
        {key: item[key] for key in ("action", "target", "input_text") if key in item}
        for item in (history or [])[-5:] if isinstance(item, dict)
    ]
    prompt = f"""你是一个安卓任务规划与定位AI。
任务目标：{task_goal}
请依据当前截图和你自己的历史操作，决定下一步动作。
历史操作：{json.dumps(public_history, ensure_ascii=False)}
只输出一个有效 JSON 对象，包含：
- "thought": 字符串，简短判断理由；
- "action": 'tap', 'text', 'swipe', 'back', 'done', 'wait', 'home' 之一；
- "target": 字符串，目标控件描述；
- "coords": tap 或 text 为 [x,y]，swipe 为 [x_start,y_start,x_end,y_end]；
- "input_text": text 动作需要输入的字符串。
坐标协议：使用这张输入图片的绝对整数像素坐标，0 <= x < {screen_width}，0 <= y < {screen_height}。
原点在左上角，x 向右，y 向下，图片中心为 [{screen_width // 2},{screen_height // 2}]。
当前图片宽 {screen_width} 像素、高 {screen_height} 像素，coords 是该图片像素坐标，不是归一化坐标。
back、home、wait、done 的 coords 必须为 []。
仅当目标已完成时返回 done。不能根据历史操作假定当前页面状态。
格式示例：{{"thought":"需要打开设置","action":"tap","target":"设置","coords":[{250 * screen_width // 1000},{400 * screen_height // 1000}]}}
完成示例：{{"thought":"目标已经完成","action":"done","target":"任务完成","coords":[]}}
不要输出 Markdown、代码围栏或 JSON 以外的内容。"""
    if allow_long_press:
        prompt = prompt.replace("'tap', 'text', 'swipe'", "'tap', 'text', 'long_press', 'swipe'")
        prompt += (
            "\nlong_press 表示在目标控件上长按，coords 为目标中心点 [x,y]，使用上述同一坐标协议。"
            "long_press 和 swipe 可提供整数 duration_ms（1–60000毫秒）；"
            "不提供时，long_press 默认1000毫秒，swipe 默认500毫秒。\n"
        )
    if allow_drag:
        prompt = prompt.replace("'swipe', 'back'", "'swipe', 'drag', 'back'")
        prompt += (
            "\ndrag 表示持续按住源控件并拖到目标位置后松开，与滑动列表的 swipe 不同。"
            "coords 为 [x_start,y_start,x_end,y_end]，遵守上述同一像素坐标协议。"
            "可提供整数 duration_ms（移动时长1–60000毫秒，默认600）和 hold_ms"
            "（移动前按住0–60000毫秒，默认600；即时拖动柄可用0）。这是一次动作。\n"
        )
    return prompt


def request_action(image_path, task_goal, screen_width, screen_height, *,
                   configuration: DeepSeekConfiguration, history=None, allow_long_press=False, allow_drag=False) -> str | None:
    """Make exactly one nonstreaming request; never retry or switch providers."""
    png_data = base64.b64encode(Path(image_path).read_bytes()).decode("ascii")
    messages = [{"role": "user", "content": [
        {"type": "text", "text": _prompt(task_goal, screen_width, screen_height, history,
                                        allow_long_press=allow_long_press, allow_drag=allow_drag)},
        {"type": "image_url", "image_url": {
            "url": "data:image/png;base64," + png_data, "detail": "high"}},
    ]}]
    OpenAI = _openai_class()
    try:
        with OpenAI(api_key=configuration.api_key, base_url=configuration.base_url,
                    timeout=configuration.timeout_seconds, max_retries=0) as client:
            response = client.chat.completions.create(
                model=configuration.model, messages=messages,
                stream=False, max_tokens=2048,
                response_format={"type": "json_object"},
                extra_body={"thinking": {"type": "disabled"}},
            )
    except Exception as error:
        # SDK error bodies, URLs and response headers can contain credentials
        # or request data. Log only a type and numeric status, never their text.
        status = getattr(error, "status_code", None)
        suffix = f", HTTP {status}" if type(status) is int and 100 <= status <= 599 else ""
        raise RuntimeError(f"DeepSeek request failed ({type(error).__name__}{suffix})") from None
    try:
        content = response.choices[0].message.content
    except (AttributeError, IndexError, TypeError):
        raise RuntimeError("DeepSeek response is missing its completion message") from None
    if content is not None and not isinstance(content, str):
        raise RuntimeError("DeepSeek completion content is not text")
    displayed_content = content if content is not None else "[空回复]"
    print(f"--- DeepSeek 完整模型回复 ---\n{displayed_content}\n--------------------------",
          flush=True)
    return content
