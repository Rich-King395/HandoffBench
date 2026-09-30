#!/usr/bin/env python3
"""Local, single-GPU PhoneBuddy server with an OpenAI-compatible chat endpoint.

This service receives messages and one image. It has no Android, task-registry,
fixture, evaluator, or takeover access and never repairs or executes actions.
"""
from __future__ import annotations

import argparse
import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.metadata
import io
import json
import math
import os
from pathlib import Path
import threading
import time
import uuid


MAX_REQUEST_BYTES = 32 * 1024 * 1024


def prepare_messages(messages: object) -> list[dict]:
    """Accept exactly one inline screenshot; never fetch model-supplied URLs."""
    from PIL import Image

    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a nonempty list")
    converted, image_count = [], 0
    for message in messages:
        if not isinstance(message, dict) or message.get("role") not in ("system", "user", "assistant"):
            raise ValueError("Unsupported message role")
        content = message.get("content")
        if isinstance(content, str):
            converted.append({"role": message["role"], "content": content})
            continue
        if not isinstance(content, list):
            raise ValueError("Unsupported message content")
        parts = []
        for part in content:
            if not isinstance(part, dict):
                raise ValueError("Invalid content part")
            if part.get("type") == "text" and isinstance(part.get("text"), str):
                parts.append({"type": "text", "text": part["text"]})
            elif part.get("type") == "image_url":
                details = part.get("image_url")
                url = details.get("url") if isinstance(details, dict) else None
                if not isinstance(url, str) or "," not in url:
                    raise ValueError("Invalid image data URL")
                prefix, encoded = url.split(",", 1)
                if prefix not in ("data:image/png;base64", "data:image/jpeg;base64"):
                    raise ValueError("Only inline PNG/JPEG screenshots are supported")
                image = Image.open(io.BytesIO(base64.b64decode(encoded, validate=True)))
                image.load()
                if image.format not in ("PNG", "JPEG"):
                    raise ValueError("Unsupported image encoding")
                parts.append({"type": "image", "image": image.convert("RGB")})
                image_count += 1
            else:
                raise ValueError("Unsupported content part")
        converted.append({"role": message["role"], "content": parts})
    if image_count != 1:
        raise ValueError("Exactly one current screenshot is required")
    return converted


def generation_options(request: dict, max_output_tokens: int = 8192) -> tuple[dict, bool, bool]:
    """Translate only supported decoding settings; reject silent parameter changes."""
    allowed = {"model", "messages", "stream", "max_tokens", "max_completion_tokens", "temperature",
               "top_p", "top_k", "repetition_penalty", "chat_template_kwargs", "skip_special_tokens"}
    if set(request) - allowed:
        raise ValueError("Unsupported completion field")
    if request.get("stream", False) is not False:
        raise ValueError("Streaming is not supported")
    if "max_tokens" in request and "max_completion_tokens" in request:
        raise ValueError("Specify only one output token limit")
    tokens = request.get("max_completion_tokens", request.get("max_tokens", 8192))
    if isinstance(tokens, bool) or not isinstance(tokens, int) or not 1 <= tokens <= max_output_tokens:
        raise ValueError("Invalid output token limit")
    temperature, top_p = request.get("temperature", 0.0), request.get("top_p", 1.0)
    repetition = request.get("repetition_penalty", 1.0)
    for value in (temperature, top_p, repetition):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError("Generation numbers must be finite")
    if not 0 <= temperature <= 2 or not 0 < top_p <= 1 or repetition <= 0:
        raise ValueError("Invalid generation setting")
    top_k = request.get("top_k", -1)
    if isinstance(top_k, bool) or not isinstance(top_k, int) or top_k < -1:
        raise ValueError("Invalid top_k")
    template = request.get("chat_template_kwargs", {"enable_thinking": True})
    if not isinstance(template, dict) or set(template) - {"enable_thinking"}:
        raise ValueError("Unsupported chat template setting")
    thinking, skip = template.get("enable_thinking", True), request.get("skip_special_tokens", False)
    if not isinstance(thinking, bool) or not isinstance(skip, bool):
        raise ValueError("Template and decoding flags must be boolean")
    generation = {"max_new_tokens": tokens, "do_sample": temperature > 0,
                  "repetition_penalty": repetition, "use_cache": True}
    if temperature > 0:
        generation.update(temperature=temperature, top_p=top_p, top_k=max(0, top_k))
    return generation, thinking, skip


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-path", type=Path, required=True)
    parser.add_argument("--served-model-name", default="PhoneBuddy-4B")
    parser.add_argument("--port", type=int, default=8001)
    parser.add_argument("--max-input-tokens", type=int, default=32768)
    parser.add_argument("--max-output-tokens", type=int, default=8192)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or min(args.max_input_tokens, args.max_output_tokens) < 1:
        parser.error("Invalid server port or token limit")

    import torch
    from transformers import AutoProcessor, Qwen3_5ForConditionalGeneration
    from download_phonebuddy import REVISION, verify_directory

    # Also protect direct invocation, which may bypass the shell launcher.
    verify_directory(args.model_path)
    if not torch.cuda.is_available() or torch.cuda.device_count() != 1:
        raise RuntimeError("Expose exactly one CUDA GPU with CUDA_VISIBLE_DEVICES")
    torch.set_num_threads(int(os.environ.get("OMP_NUM_THREADS", "8")))
    torch.manual_seed(0)
    path = str(args.model_path.resolve(strict=True))
    started = time.monotonic()
    processor = AutoProcessor.from_pretrained(path, local_files_only=True, trust_remote_code=False)
    model = Qwen3_5ForConditionalGeneration.from_pretrained(
        path, local_files_only=True, trust_remote_code=False, dtype=torch.bfloat16,
        attn_implementation="sdpa", device_map={"": "cuda:0"},
    ).eval()
    metadata = {
        "status": "ready", "model": args.served_model_name, "model_revision": REVISION,
        "model_path": path, "architecture": type(model).__name__, "seed": 0,
        "dtype": "bfloat16", "attention": "sdpa", "device": torch.cuda.get_device_name(0),
        "max_input_tokens": args.max_input_tokens, "max_output_tokens": args.max_output_tokens,
        "processor_size": dict(processor.image_processor.size),
        "versions": {key: importlib.metadata.version(key) for key in ("torch", "transformers", "torchvision", "Pillow")},
        "load_seconds": round(time.monotonic() - started, 3), "pid": os.getpid(),
    }
    inference_lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def respond(self, status: int, body: dict) -> None:
            data = json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def error(self, status: int, message: str, kind: str = "invalid_request_error") -> None:
            self.respond(status, {"error": {"message": message, "type": kind, "param": None, "code": None}})

        def do_GET(self) -> None:
            if self.path == "/health":
                self.respond(200, {**metadata, "busy": inference_lock.locked()})
            elif self.path == "/v1/models":
                self.respond(200, {"object": "list", "data": [{"id": args.served_model_name, "object": "model",
                                                               "created": 0, "owned_by": "local"}]})
            else:
                self.error(404, "Unknown endpoint")

        def do_POST(self) -> None:
            if self.path != "/v1/chat/completions":
                self.error(404, "Unknown endpoint")
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= MAX_REQUEST_BYTES:
                    raise ValueError("Invalid request size")
                request = json.loads(self.rfile.read(size))
                if not isinstance(request, dict) or request.get("model") != args.served_model_name:
                    raise ValueError("Unknown model")
                generation, thinking, skip = generation_options(request, args.max_output_tokens)
                messages = prepare_messages(request.get("messages"))
            except (ValueError, KeyError, TypeError, OSError):
                # Do not echo request bodies, screenshots or authentication headers.
                self.error(400, "Invalid PhoneBuddy request; check server protocol and parameter bounds")
                return
            if not inference_lock.acquire(blocking=False):
                self.error(429, "PhoneBuddy server is busy; use a separate model server for parallel workers")
                return
            start = time.monotonic()
            try:
                inputs = processor.apply_chat_template(
                    messages, tokenize=True, add_generation_prompt=True,
                    enable_thinking=thinking, return_dict=True, return_tensors="pt",
                ).to(model.device)
                tokens = int(inputs["input_ids"].shape[1])
                if tokens > args.max_input_tokens:
                    self.error(400, "Input exceeds the configured token limit")
                    return
                with torch.inference_mode():
                    output = model.generate(**inputs, **generation)
                completion = output[0, tokens:]
                count = int(completion.shape[0])
                text = processor.decode(completion, skip_special_tokens=skip, clean_up_tokenization_spaces=False)
                self.respond(200, {
                    "id": "chatcmpl-" + uuid.uuid4().hex, "object": "chat.completion", "created": int(time.time()),
                    "model": args.served_model_name, "system_fingerprint": REVISION,
                    "choices": [{"index": 0, "message": {"role": "assistant", "content": text},
                                 "finish_reason": "length" if count >= generation["max_new_tokens"] else "stop"}],
                    "usage": {"prompt_tokens": tokens, "completion_tokens": count, "total_tokens": tokens + count},
                })
                print(json.dumps({"event": "prediction", "input_tokens": tokens, "output_tokens": count,
                                  "elapsed_seconds": round(time.monotonic() - start, 3)}), flush=True)
            except Exception as error:
                # Exception class is enough to diagnose runtime vs model failure without leaking input.
                print(json.dumps({"event": "inference_error", "type": type(error).__name__}), flush=True)
                self.error(500, "Local inference failed: " + type(error).__name__, "server_error")
            finally:
                inference_lock.release()

        def log_message(self, format: str, *values: object) -> None:
            # Endpoint/status only; BaseHTTPRequestHandler never receives request payloads here.
            print(json.dumps({"event": "http", "message": format % values}), flush=True)

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(json.dumps({"event": "ready", **metadata}), flush=True)
    try:
        server.serve_forever()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
