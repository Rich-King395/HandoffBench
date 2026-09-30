#!/usr/bin/env python3
"""Pinned, offline Holo-3.1-4B inference on loopback; no device/action execution.

The 180-second deadline is cooperative: it is checked between generation steps.
A running CUDA kernel or initial prefill cannot be interrupted safely here.
"""
from __future__ import annotations

import argparse
import base64
import binascii
import gc
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.metadata
import io
import json
import logging
import math
import os
from pathlib import Path
import re
import threading
import time
import uuid
import warnings


# Default layout: MobileAgent/ResumeBench/D-GARA/scripts/serve_holo.py.
# Weights, the dedicated venv, caches, and logs live outside the checkout.
DEFAULT_DEPLOYMENT_ROOT = Path(__file__).resolve().parents[3] / "local-models" / "holo3.1-4b"
REVISION = "8c88265a5a159bfd1492db9243733dd2e6e04a6e"
REPO_ID = "Hcompany/Holo-3.1-4B"
MODEL_NAME = "Holo-3.1-4B"
MAX_CONTEXT_TOKENS = 16384
MAX_OUTPUT_TOKENS = 2048
DEFAULT_OUTPUT_TOKENS = 2048
MAX_IMAGES = 3
MAX_IMAGE_PIXELS = 1048576
MIN_IMAGE_PIXELS = 65536
MAX_SOURCE_PIXELS = 16 * 1024 * 1024
MAX_REQUEST_BYTES = 16 * 1024 * 1024
MAX_IMAGE_BYTES = 12 * 1024 * 1024
MAX_SECONDS = 180.0
# SHA256 pins from the verified snapshot at REVISION. A rewritten manifest
# cannot silently bless modified weights, tokenizer data, or the native template.
PINNED_FILES = {
    'README.md': (2921, '059de62841a8ca6c8d2c32f1210ecf58cd8efc8755c2795000d8d87afe49ad5e'),
    'chat_template.jinja': (7756, 'a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715'),
    'config.json': (2785, '33102ec9e0846357803b65cd3b579de494ed55ae3c29bc7aec14c4b563dff7d1'),
    'generation_config.json': (213, 'a219dff6ed1d52d8a88fe50026de36ebcbcb913cbac0e70fdfaecf380949d7f1'),
    'merges.txt': (3353259, 'a9d356d7bdf1ef4949e3e748e95b8e10ad9d4e2e838eddc38a0a7b6b94d1db8d'),
    'model-00001-of-00002.safetensors': (6459246344, 'f7f12ccce5c518a4039dbcd132077e9822639d580843c9cfa0610bf8812485bc'),
    'model-00002-of-00002.safetensors': (3890831224, '0490ba7c9b4f6b16b9de8cc2fe50e44657af031c27fec49cb0b87571c0a7cab4'),
    'model.safetensors.index.json': (66258, '7b03a0145171130242e6068c91aa2aea4af17f8324d861a907392b3fbfe4e1e7'),
    'preprocessor_config.json': (390, '27225450ac9c6529872ee1924fcb0962ff5634834f817040f444118116f4e516'),
    'tokenizer.json': (12807982, '5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42'),
    'tokenizer_config.json': (16710, '316230d6a809701f4db5ea8f8fc862bc3a6f3229c937c174e674ff3ca0a64ac8'),
    'video_preprocessor_config.json': (385, '7768af27c1fafa9cc9011c1dc20067e03f8915e03b63504550e11d5066986d13'),
    'vocab.json': (6722759, 'ce99b4cb2983d118806ce0a8b777a35b093e2000a503ebde25853284c9dfa003'),
}
LOGGER = logging.getLogger("holo")


def event(kind: str, **fields: object) -> None:
    LOGGER.info(json.dumps({"event": kind, **fields}, ensure_ascii=False))


def verify_manifest(deployment_root: Path) -> dict:
    """Verify every pinned file before loading any processor or model code."""
    deployment_root = Path(deployment_root).expanduser().resolve(strict=True)
    model_dir = deployment_root / "model"
    manifest_path = deployment_root / "model-manifest.json"
    if (model_dir.is_symlink() or not model_dir.is_dir()
            or manifest_path.is_symlink() or not manifest_path.is_file()):
        raise ValueError("Deployment requires a regular model directory and model-manifest.json")
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("Manifest must be an object")
    recorded_path = data.get("model_dir")
    if (data.get("repo_id") != REPO_ID or data.get("revision") != REVISION
            or not isinstance(recorded_path, str) or not Path(recorded_path).is_absolute()
            or Path(recorded_path).resolve() != model_dir):
        raise ValueError("Manifest repository, revision, or model directory mismatch")
    files = data.get("files")
    if not isinstance(files, list) or len(files) != len(PINNED_FILES):
        raise ValueError("Manifest is incomplete")
    if any(not isinstance(row, dict) or not isinstance(row.get("path"), str) for row in files):
        raise ValueError("Invalid manifest file entry")
    if {row["path"] for row in files} != set(PINNED_FILES):
        raise ValueError("Manifest file list differs from the pinned snapshot")
    total = 0
    for row in files:
        name, size, digest = row["path"], row.get("size"), row.get("sha256")
        if (isinstance(size, bool) or not isinstance(size, int) or size <= 0
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)):
            raise ValueError("Invalid manifest file metadata")
        if (size, digest) != PINNED_FILES[name]:
            raise ValueError("Manifest differs from pinned file metadata: " + name)
        path = model_dir / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            raise ValueError("Model file missing or size mismatch: " + name)
        actual = hashlib.sha256()
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(8 * 1024 * 1024), b""):
                actual.update(chunk)
        if actual.hexdigest() != digest:
            raise ValueError("Model SHA256 mismatch: " + name)
        total += size
    if total != data.get("total_bytes"):
        raise ValueError("Manifest total_bytes mismatch")
    config = json.loads((model_dir / "config.json").read_text(encoding="utf-8"))
    if config.get("architectures") != ["Qwen3_5ForConditionalGeneration"]:
        raise ValueError("Unexpected model architecture")
    index = json.loads((model_dir / "model.safetensors.index.json").read_text(encoding="utf-8"))
    if set(index.get("weight_map", {}).values()) != {
        "model-00001-of-00002.safetensors", "model-00002-of-00002.safetensors"
    }:
        raise ValueError("Incomplete or unexpected safetensors shard index")
    return {"path": str(manifest_path), "model_path": str(model_dir),
            "repo_id": REPO_ID, "revision": REVISION,
            "sha256": hashlib.sha256(manifest_path.read_bytes()).hexdigest(),
            "file_count": len(files), "total_bytes": total,
            "hashes_checked_this_start": True, "verified_at": data.get("verified_at")}


def only_keys(value: dict, allowed: set[str], label: str) -> None:
    if set(value) - allowed:
        raise ValueError("Unsupported " + label + " field")


def generation_options(request: dict) -> tuple[dict, dict, bool]:
    only_keys(request, {"model", "messages", "stream", "max_tokens", "max_completion_tokens",
                        "temperature", "top_p", "top_k", "repetition_penalty", "tools",
                        "chat_template_kwargs", "skip_special_tokens"}, "completion")
    if request.get("stream", False) is not False:
        raise ValueError("Streaming is not supported")
    if "max_tokens" in request and "max_completion_tokens" in request:
        raise ValueError("Specify only one output token limit")
    tokens = request.get("max_completion_tokens", request.get("max_tokens", DEFAULT_OUTPUT_TOKENS))
    if isinstance(tokens, bool) or not isinstance(tokens, int) or not 1 <= tokens <= MAX_OUTPUT_TOKENS:
        raise ValueError("Output token limit must be between 1 and 2048")
    temperature = request.get("temperature", 0.0)
    top_p = request.get("top_p", 1.0)
    repetition = request.get("repetition_penalty", 1.0)
    for number in (temperature, top_p, repetition):
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError("Generation numbers must be finite")
    if not 0 <= temperature <= 2 or not 0 < top_p <= 1 or not 0 < repetition <= 10:
        raise ValueError("Generation setting out of bounds")
    top_k = request.get("top_k", 0)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or not 0 <= top_k <= 1000:
        raise ValueError("top_k must be between 0 and 1000")
    template = request.get("chat_template_kwargs", {})
    if not isinstance(template, dict):
        raise ValueError("chat_template_kwargs must be an object")
    only_keys(template, {"enable_thinking"}, "chat template")
    thinking, skip = template.get("enable_thinking", True), request.get("skip_special_tokens", False)
    if not isinstance(thinking, bool) or not isinstance(skip, bool):
        raise ValueError("Template and decoding flags must be boolean")
    generation = {"max_new_tokens": tokens, "do_sample": temperature > 0,
                  "repetition_penalty": repetition, "use_cache": True}
    if temperature > 0:
        generation.update(temperature=temperature, top_p=top_p, top_k=top_k)
    template_kwargs = {"enable_thinking": thinking}
    if "tools" in request:
        tool_list = request["tools"]
        if not isinstance(tool_list, list) or len(tool_list) > 64:
            raise ValueError("tools must be a list of at most 64 functions")
        for tool in tool_list:
            if not isinstance(tool, dict) or tool.get("type") != "function":
                raise ValueError("Only function tools are supported")
            only_keys(tool, {"type", "function"}, "tool")
            function = tool.get("function")
            if not isinstance(function, dict):
                raise ValueError("Tool function must be an object")
            only_keys(function, {"name", "description", "parameters", "strict"}, "function")
            if not valid_name(function.get("name")):
                raise ValueError("Invalid function name")
            if "description" in function and not isinstance(function["description"], str):
                raise ValueError("Function description must be text")
            if "parameters" in function and not isinstance(function["parameters"], dict):
                raise ValueError("Function parameters must be a JSON schema object")
            if "strict" in function and not isinstance(function["strict"], bool):
                raise ValueError("Function strict must be boolean")
        template_kwargs["tools"] = tool_list
    return generation, template_kwargs, skip


def valid_name(value: object) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}", value))


def decode_image(url: object):
    from PIL import Image, UnidentifiedImageError

    if not isinstance(url, str) or "," not in url:
        raise ValueError("Image must be an inline PNG/JPEG data URL")
    prefix, encoded = url.split(",", 1)
    expected_format = {"data:image/png;base64": "PNG", "data:image/jpeg;base64": "JPEG"}.get(prefix)
    if expected_format is None or len(encoded) > ((MAX_IMAGE_BYTES + 2) // 3) * 4:
        raise ValueError("Only inline PNG/JPEG images up to 12 MiB are supported")
    try:
        payload = base64.b64decode(encoded, validate=True)
        if len(payload) > MAX_IMAGE_BYTES:
            raise ValueError("Image exceeds 12 MiB")
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(payload)) as source:
                width, height = source.size
                if source.format != expected_format or width * height > MAX_SOURCE_PIXELS:
                    raise ValueError("Image encoding mismatch or source exceeds 16 megapixels")
                source.load()
                image = source.convert("RGB")
        return image, {"width": width, "height": height, "source_pixels": width * height,
                       "processor_max_pixels": MAX_IMAGE_PIXELS,
                       "processor_min_pixels": MIN_IMAGE_PIXELS}
    except (binascii.Error, OSError, UnidentifiedImageError, Image.DecompressionBombError,
            Image.DecompressionBombWarning) as error:
        raise ValueError("Invalid PNG/JPEG image data") from error


def prepare_messages(messages: object) -> tuple[list[dict], list[dict]]:
    if not isinstance(messages, list) or not 1 <= len(messages) <= 256:
        raise ValueError("messages must contain between 1 and 256 messages")
    converted, image_info = [], []
    has_user = False
    for index, message in enumerate(messages):
        if not isinstance(message, dict):
            raise ValueError("Each message must be an object")
        only_keys(message, {"role", "content", "tool_calls", "tool_call_id", "name", "reasoning_content"}, "message")
        role = message.get("role")
        if role not in ("system", "user", "assistant", "tool"):
            raise ValueError("Unsupported message role")
        if role == "system" and index != 0:
            raise ValueError("System message must be first")
        has_user = has_user or role == "user"
        content = message.get("content")
        if content is None and role == "assistant" and message.get("tool_calls"):
            content = ""
        if isinstance(content, list):
            parts = []
            for part in content:
                if not isinstance(part, dict):
                    raise ValueError("Content parts must be objects")
                if part.get("type") == "text":
                    only_keys(part, {"type", "text"}, "text content")
                    if not isinstance(part.get("text"), str):
                        raise ValueError("Text content must be a string")
                    parts.append({"type": "text", "text": part["text"]})
                elif part.get("type") == "image_url":
                    only_keys(part, {"type", "image_url"}, "image content")
                    detail = part.get("image_url")
                    if role != "user" or not isinstance(detail, dict):
                        raise ValueError("Inline images require a user message and an image_url object")
                    if len(image_info) >= MAX_IMAGES:
                        raise ValueError("At most 3 inline images across the entire conversation are supported")
                    only_keys(detail, {"url", "detail"}, "image URL")
                    if detail.get("detail", "auto") != "auto":
                        raise ValueError("Only image detail=auto is supported; the pixel budget is fixed")
                    image, info = decode_image(detail.get("url"))
                    image_info.append(info)
                    parts.append({"type": "image", "image": image})
                else:
                    raise ValueError("Only text and inline image_url content parts are supported")
            content = parts
        elif not isinstance(content, str):
            raise ValueError("Message content must be text or a list of content parts")
        normalized = {"role": role, "content": content}
        for key in ("name", "tool_call_id", "reasoning_content"):
            if key in message:
                if not isinstance(message[key], str):
                    raise ValueError(key + " must be a string")
                if key == "reasoning_content" and role != "assistant":
                    raise ValueError("reasoning_content is valid only for assistant messages")
                if key == "tool_call_id" and role != "tool":
                    raise ValueError("tool_call_id is valid only for tool messages")
                normalized[key] = message[key]
        if "tool_calls" in message:
            calls = message["tool_calls"]
            if role != "assistant" or not isinstance(calls, list) or not 1 <= len(calls) <= 64:
                raise ValueError("tool_calls requires a nonempty assistant function-call list")
            normalized["tool_calls"] = []
            for call in calls:
                if not isinstance(call, dict) or call.get("type") != "function":
                    raise ValueError("Only function tool_calls are supported")
                only_keys(call, {"id", "type", "function"}, "tool call")
                function = call.get("function")
                if not isinstance(function, dict):
                    raise ValueError("Invalid tool call function")
                only_keys(function, {"name", "arguments"}, "tool call function")
                if not valid_name(function.get("name")):
                    raise ValueError("Invalid tool call function name")
                arguments = function.get("arguments", {})
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except ValueError as error:
                        raise ValueError("Tool call arguments must encode a JSON object") from error
                if not isinstance(arguments, dict):
                    raise ValueError("Tool call arguments must be an object")
                normalized["tool_calls"].append({"type": "function", "id": call.get("id"),
                                                "function": {"name": function["name"], "arguments": arguments}})
        converted.append(normalized)
    if not has_user:
        raise ValueError("At least one user query is required by the native template")
    return converted, image_info


class Engine:
    def __init__(self, args: argparse.Namespace, manifest: dict):
        import torch
        from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration, StoppingCriteria

        self.torch = torch
        self.args = args
        self.lock = threading.Lock()
        if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
            raise RuntimeError("Expose exactly one GPU with CUDA_VISIBLE_DEVICES (default: GPU 0)")
        torch.cuda.set_per_process_memory_fraction(args.gpu_memory_fraction, device=0)
        torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "4")))
        torch.manual_seed(0)
        started = time.monotonic()
        path = manifest["model_path"]
        self.processor = AutoProcessor.from_pretrained(path, local_files_only=True, trust_remote_code=False)
        self.processor.image_processor.size = {"longest_edge": MAX_IMAGE_PIXELS, "shortest_edge": MIN_IMAGE_PIXELS}
        self.model = Qwen3_5ForConditionalGeneration.from_pretrained(
            path, local_files_only=True, trust_remote_code=False, dtype=torch.bfloat16,
            attn_implementation="sdpa", device_map={"": "cuda:0"},
        ).eval()

        class Deadline(StoppingCriteria):
            def __init__(self, deadline):
                self.deadline = deadline
                self.expired = False

            def __call__(self, input_ids, scores, **kwargs):
                self.expired = time.monotonic() >= self.deadline
                return self.expired

        self.deadline_class = Deadline
        self.metadata = {
            "status": "ready", "model": args.served_model_name, "repo_id": REPO_ID,
            "revision": REVISION, "model_path": path, "architecture": type(self.model).__name__,
            "deployment_root": str(args.deployment_root), "runtime_root": str(args.runtime_root),
            "host": "127.0.0.1", "port": args.port, "runtime_script": str(Path(__file__).resolve()),
            "dtype": str(self.model.dtype), "attention": "sdpa", "pid": os.getpid(),
            "device": torch.cuda.get_device_name(0), "cuda_visible_devices": os.environ.get("CUDA_VISIBLE_DEVICES"),
            "cuda_runtime": torch.version.cuda, "initial_seed": 0, "omp_threads": torch.get_num_threads(),
            "versions": {name: importlib.metadata.version(name) for name in ("torch", "transformers", "Pillow", "accelerate")},
            "limits": {"context_tokens": MAX_CONTEXT_TOKENS, "output_tokens": MAX_OUTPUT_TOKENS,
                       "default_output_tokens": DEFAULT_OUTPUT_TOKENS, "images_per_request": MAX_IMAGES,
                       "image_max_pixels": MAX_IMAGE_PIXELS, "image_min_pixels": MIN_IMAGE_PIXELS,
                       "source_max_pixels": MAX_SOURCE_PIXELS, "request_bytes": MAX_REQUEST_BYTES,
                       "generation_seconds": MAX_SECONDS, "deadline_enforcement": "cooperative_per_step",
                       "gpu_memory_fraction": args.gpu_memory_fraction, "concurrent_inference": 1},
            "defaults": {"temperature": 0.0, "enable_thinking": True, "skip_special_tokens": False},
            "processor_size": dict(self.processor.image_processor.size), "manifest": manifest,
            "load_seconds": round(time.monotonic() - started, 3),
        }

    def health(self) -> dict:
        torch = self.torch
        free, total = torch.cuda.mem_get_info(0)
        return {**self.metadata, "busy": self.lock.locked(), "resources": {
            "gpu_total_bytes": total, "gpu_free_bytes": free,
            "gpu_allocated_bytes": torch.cuda.memory_allocated(0),
            "gpu_reserved_bytes": torch.cuda.memory_reserved(0),
            "gpu_allocator_limit_bytes": int(total * self.args.gpu_memory_fraction),
            "cache_dir": str(self.args.runtime_root / "cache/huggingface"),
            "log_dir": str(self.args.runtime_root / "logs"),
        }}

    def infer(self, request: dict) -> dict:
        from transformers import StoppingCriteriaList

        torch = self.torch
        started = time.monotonic()
        deadline = self.deadline_class(started + MAX_SECONDS)
        inputs = output = completion = messages = None
        try:
            generation, template, skip = generation_options(request)
            messages, image_info = prepare_messages(request.get("messages"))
            inputs = self.processor.apply_chat_template(
                messages, tokenize=True, add_generation_prompt=True,
                return_dict=True, return_tensors="pt", **template,
            )
            prompt_tokens = int(inputs["input_ids"].shape[1])
            if prompt_tokens + generation["max_new_tokens"] > MAX_CONTEXT_TOKENS:
                raise ValueError(f"Prompt tokens plus requested output exceed the {MAX_CONTEXT_TOKENS}-token context budget")
            remaining = deadline.deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Request exceeded the cooperative generation deadline during preprocessing")
            inputs = inputs.to(self.model.device)
            with torch.inference_mode():
                output = self.model.generate(
                    **inputs, **generation, max_time=remaining,
                    stopping_criteria=StoppingCriteriaList([deadline]),
                )
            if deadline.expired or time.monotonic() >= deadline.deadline:
                raise TimeoutError("Generation reached the cooperative 180-second deadline")
            completion = output[0, prompt_tokens:]
            count = int(completion.shape[0])
            content = self.processor.decode(completion, skip_special_tokens=skip, clean_up_tokenization_spaces=False)
            eos = self.model.generation_config.eos_token_id
            eos_ids = eos if isinstance(eos, (list, tuple)) else [eos]
            ended_with_eos = bool(count and int(completion[-1].item()) in eos_ids)
            finish = "stop" if ended_with_eos or count < generation["max_new_tokens"] else "length"
            event("prediction", prompt_tokens=prompt_tokens, completion_tokens=count,
                  elapsed_seconds=round(time.monotonic() - started, 3), images=image_info,
                  image_grid_thw=inputs["image_grid_thw"].tolist() if "image_grid_thw" in inputs else [],
                  enable_thinking=template["enable_thinking"], tools_count=len(template.get("tools", [])))
            return {
                "id": "chatcmpl-" + uuid.uuid4().hex, "object": "chat.completion", "created": int(time.time()),
                "model": self.args.served_model_name, "system_fingerprint": REVISION,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": finish}],
                "usage": {"prompt_tokens": prompt_tokens, "completion_tokens": count, "total_tokens": prompt_tokens + count},
            }
        finally:
            # Drop request images and CUDA tensors before releasing the single-request lock.
            inputs = output = completion = messages = None


class Handler(BaseHTTPRequestHandler):
    server_version = "HoloLocal/1.0"

    def setup(self) -> None:
        super().setup()
        self.connection.settimeout(30)

    def respond(self, status: int, body: dict) -> None:
        data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if status == 429:
            self.send_header("Retry-After", "1")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def error(self, status: int, message: str, kind: str = "invalid_request_error") -> None:
        self.respond(status, {"error": {"message": message, "type": kind, "param": None, "code": status}})

    def do_GET(self) -> None:
        engine = self.server.engine
        if self.path == "/health":
            self.respond(200, engine.health())
        elif self.path == "/v1/models":
            self.respond(200, {"object": "list", "data": [{"id": engine.args.served_model_name,
                "object": "model", "created": 0, "owned_by": "local"}]})
        else:
            self.error(404, "Unknown endpoint")

    def do_POST(self) -> None:
        if self.path != "/v1/chat/completions":
            self.error(404, "Unknown endpoint")
            return
        engine = self.server.engine
        if not engine.lock.acquire(blocking=False):
            self.error(429, "Holo server is busy; only one inference request is allowed", "rate_limit_error")
            return
        oom = False
        try:
            if self.headers.get("Transfer-Encoding"):
                raise ValueError("Chunked request bodies are not supported")
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= MAX_REQUEST_BYTES:
                raise ValueError("Request body must be between 1 byte and 16 MiB")
            if self.headers.get_content_type() != "application/json":
                raise ValueError("Content-Type must be application/json")
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("Incomplete request body")
            request = json.loads(raw)
            if not isinstance(request, dict) or request.get("model") != engine.args.served_model_name:
                raise ValueError("Unknown or missing model")
            result = engine.infer(request)
            self.respond(200, result)
        except (ValueError, UnicodeError) as error:
            self.error(400, str(error))
        except TimeoutError:
            event("inference_timeout", limit_seconds=MAX_SECONDS)
            self.error(504, "Request exceeded the cooperative generation or body-read deadline", "timeout_error")
        except engine.torch.cuda.OutOfMemoryError:
            oom = True
            event("inference_error", type="OutOfMemoryError")
            self.error(503, "GPU memory allocation failed; reduce prompt/image/output size", "resource_error")
        except Exception as error:
            event("inference_error", type=type(error).__name__)
            self.error(500, "Local inference failed: " + type(error).__name__, "server_error")
        finally:
            try:
                if oom:
                    # The exception handler has ended, releasing traceback-held tensors.
                    gc.collect()
                    engine.torch.cuda.empty_cache()
            finally:
                engine.lock.release()

    def log_message(self, format: str, *values: object) -> None:
        # Never log message bodies, image payloads, tools, or authorization headers.
        event("http", message=format % values)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--deployment-root", type=Path,
                        default=Path(os.environ.get("HOLO_DEPLOYMENT_ROOT", DEFAULT_DEPLOYMENT_ROOT)),
                        help="Independent directory containing model/, venv/, and model-manifest.json")
    parser.add_argument("--port", type=int, choices=[8003, 8004], default=8003)
    parser.add_argument("--runtime-root", type=Path,
                        help="Per-service cache/log directory; defaults to deployment root on port 8003")
    parser.add_argument("--served-model-name", default=MODEL_NAME)
    parser.add_argument("--gpu-memory-fraction", type=float, default=0.40)
    parser.add_argument("--verify-hashes", action="store_true", help="Compatibility flag; all hashes are always checked")
    parser.add_argument("--verify-only", action="store_true", help="Verify all hashes without importing Torch or using the GPU")
    args = parser.parse_args(argv)
    if not 0 < args.gpu_memory_fraction <= 0.40:
        parser.error("GPU fraction must be in (0, 0.40]")
    args.deployment_root = args.deployment_root.expanduser().resolve()
    args.runtime_root = (args.runtime_root or args.deployment_root).expanduser().resolve()
    if args.port == 8004 and args.runtime_root == args.deployment_root:
        parser.error("Port 8004 requires a separate --runtime-root to isolate caches and logs")
    return args


def configure_environment(runtime_root: Path) -> None:
    """Keep direct Python invocation as isolated and offline as the launcher."""
    os.environ.setdefault("CUDA_VISIBLE_DEVICES", "0")
    for name in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
        os.environ[name] = "4"
    cache = runtime_root / "cache"
    for name, suffix in {"HF_HOME": "huggingface", "HF_HUB_CACHE": "huggingface/hub",
                         "XDG_CACHE_HOME": "", "TORCH_HOME": "torch",
                         "TORCHINDUCTOR_CACHE_DIR": "torchinductor", "TRITON_CACHE_DIR": "triton",
                         "CUDA_CACHE_PATH": "cuda"}.items():
        location = cache / suffix
        location.mkdir(parents=True, exist_ok=True)
        os.environ[name] = str(location)
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ["TOKENIZERS_PARALLELISM"] = "false"


def main() -> None:
    args = parse_args()
    # Reject mismatched deployments before writing runtime files or importing CUDA.
    manifest = verify_manifest(args.deployment_root)
    configure_environment(args.runtime_root)
    logs = args.runtime_root / "logs"
    logs.mkdir(exist_ok=True)
    logging.basicConfig(level=logging.INFO, format="%(message)s", handlers=[
        logging.StreamHandler(), logging.FileHandler(logs / "server.jsonl", encoding="utf-8")])
    event("manifest_verified", **manifest)
    if args.verify_only:
        return
    # Bind before allocating the model. An occupied port is an error, never a kill request.
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.daemon_threads = True
    try:
        server.engine = Engine(args, manifest)
        event("ready", **server.engine.health())
        server.serve_forever()
    except KeyboardInterrupt:
        event("shutdown")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
