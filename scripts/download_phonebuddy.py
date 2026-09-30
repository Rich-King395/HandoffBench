#!/usr/bin/env python3
"""Acquire or verify the pinned public PhoneBuddy checkpoint without running remote code."""
from __future__ import annotations

import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "PhoneBuddyAI/PhoneBuddy-4B"
REVISION = "33da1a86caa29ccd56f660c03e85c89d9c751b3d"
# Immutable repository files, independently verified against official HF metadata.
EXPECTED_FILES = {
    ".gitattributes": {
        "size": 1570,
        "sha256": "34448b82c17d60fec9b65b1f093c115ddbaadc04beb1b0140b6bfed2e012a930"
    },
    "README.md": {
        "size": 2295,
        "sha256": "cfe7d4d6f2f9d22c139c896e450c6dacc071f95468c327669796362a7c200aa7"
    },
    "chat_template.jinja": {
        "size": 7756,
        "sha256": "a4aee8afcf2e0711942cf848899be66016f8d14a889ff9ede07bca099c28f715"
    },
    "config.json": {
        "size": 2920,
        "sha256": "ed163f795665d66ecf97c730b0b67e8d006e23a8fd963d10d2f2a58ef0c57cf8"
    },
    "model-00001-of-00002.safetensors": {
        "size": 4973340248,
        "sha256": "a2bbf720a2975f595147727f458efacf7c19ea17e93a8ed3dbbb594e3739cb13"
    },
    "model-00002-of-00002.safetensors": {
        "size": 4105280120,
        "sha256": "9cb8a437b3d6eb65879b2fa4bcde976c8fcefecacad6aed546628975183b4889"
    },
    "model.safetensors.index.json": {
        "size": 63289,
        "sha256": "57f2cc14c54a9e7e3da1cc54ee8c0751ddb6e67cad6aa180e585c16503b4d326"
    },
    "processor_config.json": {
        "size": 1300,
        "sha256": "14932921ca485d458a04dafd8069fbb0a4505622a48208d19ed247115801385b"
    },
    "tokenizer.json": {
        "size": 19989325,
        "sha256": "06b9509352d2af50381ab2247e083b80d32d5c0aba91c272ca9ff729b6a0e523"
    },
    "tokenizer_config.json": {
        "size": 1168,
        "sha256": "c908cd42c5e6eac721445fb70841e45845a6a269c6ef2c595e97a578a9724671"
    }
}


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_directory(directory: Path) -> list[dict]:
    directory = directory.resolve(strict=True)
    verified = []
    for name, expected in EXPECTED_FILES.items():
        path = (directory / name).resolve(strict=True)
        if not path.is_relative_to(directory):
            raise ValueError(f"File escapes model directory: {name}")
        if path.stat().st_size != expected["size"] or digest_file(path) != expected["sha256"]:
            raise ValueError(f"Pinned model verification failed: {name}")
        verified.append({"path": name, **expected})
    return verified


SOURCE_REVISION = "d0c2d37dde812388d52d925e441773ebc28a2113"
SOURCE_SHA256 = "a42541a30569b6480e65a5894c30e4038dfa12cec9758265442dcefd365774de"
PROMPT_SHA256 = "001c9b1ed845ba3e170f1d388db8ab6687a04a5f651219fc2166bac80f11c2f8"
PROMPT_URL = f"https://raw.githubusercontent.com/PhoneBuddyAI/phonebuddy/{SOURCE_REVISION}/eval/run_android_world.py"
DEFAULT_PROMPT = ROOT / ".runtime/phonebuddy/phonebuddy_system_prompt.txt"


def extract_prompt(source: bytes) -> bytes:
    if hashlib.sha256(source).hexdigest() != SOURCE_SHA256:
        raise ValueError("Official PhoneBuddy runner SHA-256 mismatch")
    tree = ast.parse(source.decode("utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "QWEN3_5_SFT_EN_SYSTEM_PROMPT"
            for target in node.targets
        ):
            value = ast.literal_eval(node.value)
            if not isinstance(value, str):
                raise ValueError("Official prompt must be a string literal")
            data = value.encode("utf-8")
            if hashlib.sha256(data).hexdigest() != PROMPT_SHA256:
                raise ValueError("Official PhoneBuddy prompt SHA-256 mismatch")
            return data
    raise ValueError("Official runner has no expected prompt literal")


def acquire_prompt(destination: Path, source_file: Path | None = None) -> None:
    if source_file is not None:
        source = source_file.read_bytes()
    else:
        with urllib.request.urlopen(PROMPT_URL, timeout=60) as response:
            source = response.read(1024 * 1024 + 1)
        if len(source) > 1024 * 1024:
            raise ValueError("Unexpected upstream runner size")
    prompt = extract_prompt(source)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    temporary.write_bytes(prompt)
    temporary.replace(destination)
    provenance = {"source_url": PROMPT_URL, "source_revision": SOURCE_REVISION,
                  "source_sha256": SOURCE_SHA256, "prompt_sha256": PROMPT_SHA256,
                  "method": "AST literal extraction; source is never imported or executed",
                  "license_note": "Upstream prompt kept in excluded local runtime; not redistributed in source tree."}
    destination.with_suffix(".provenance.json").write_text(json.dumps(provenance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"prompt_ready": str(destination), "sha256": PROMPT_SHA256}))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".runtime/models/PhoneBuddy-4B")
    parser.add_argument("--verify-only", action="store_true",
                        help="Offline, read-only verification; also supports an existing checkpoint elsewhere")
    parser.add_argument("--source-directory", type=Path,
                        help="Verify and copy an existing snapshot, using reflinks where supported")
    parser.add_argument("--prompt-only", action="store_true", help="Fetch only the pinned official system prompt")
    parser.add_argument("--prompt-path", type=Path, default=DEFAULT_PROMPT)
    parser.add_argument("--prompt-source", type=Path, help="Reuse a local official runner; verify hash before AST extraction")
    args = parser.parse_args()
    if args.prompt_only:
        if args.verify_only or args.source_directory:
            parser.error("--prompt-only cannot be combined with model verification or copying")
        acquire_prompt(args.prompt_path, args.prompt_source)
        return
    if args.verify_only and args.source_directory:
        parser.error("Choose either --verify-only or --source-directory")
    directory = args.directory.resolve()
    if args.verify_only:
        files = verify_directory(directory)
        print(json.dumps({"verified": True, "repo_id": REPO_ID, "revision": REVISION,
                          "files": len(files), "directory": str(directory)}))
        return
    directory.mkdir(parents=True, exist_ok=True)
    if args.source_directory:
        source = args.source_directory.resolve(strict=True)
        if source == directory:
            parser.error("Source and destination must differ; use --verify-only to reuse in place")
        verify_directory(source)
        for name in EXPECTED_FILES:
            target = directory / name
            temporary = target.with_name(target.name + ".reuse.tmp")
            subprocess.run(["cp", "--reflink=auto", "--", str(source / name), str(temporary)], check=True)
            temporary.replace(target)
    else:
        os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
        os.environ.setdefault("HF_HUB_DISABLE_IMPLICIT_TOKEN", "1")
        os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
        from huggingface_hub import snapshot_download
        snapshot_download(REPO_ID, revision=REVISION, local_dir=directory, token=False,
                          allow_patterns=list(EXPECTED_FILES), max_workers=2)
    files = verify_directory(directory)
    manifest = {"repo_id": REPO_ID, "revision": REVISION, "verified": True,
                "verified_at": datetime.now(timezone.utc).isoformat(), "files": files,
                "total_bytes": sum(row["size"] for row in files),
                "license_note": "No license declared in the pinned model repository; weights are not redistributed."}
    path = directory / "resumebench-model-manifest.json"
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)
    print(json.dumps({"verified": True, "directory": str(directory), "revision": REVISION}))
    acquire_prompt(args.prompt_path, args.prompt_source)


if __name__ == "__main__":
    main()
