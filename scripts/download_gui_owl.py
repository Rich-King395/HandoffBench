#!/usr/bin/env python3
"""Download and verify pinned public GUI-Owl 1.5 2B, 4B, or 8B Instruct snapshots."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "mPLUG/GUI-Owl-1.5-4B-Instruct"
REVISION = "3f061c2c562cc860c42bf32542a70e07a7ff4840"
# Official Hugging Face model_info(files_metadata=True), pinned 2026-09-26.
# Each tuple is (bytes, Git blob SHA-1, LFS SHA-256 or None).
PINNED_FILES = {
    ".gitattributes": (1519, "a6344aac8c09253b3b630fb776ae94478aa0275b", None),
    "README.md": (3540, "930a550a060ed634b96b3c1395269bfbb17b9126", None),
    "chat_template.json": (5499, "1081bacf1af7c7c6de4a585ce02cd0fd34e382da", None),
    "config.json": (1499, "1e4f82d18909133a7a84a118b7ff756061cf74e6", None),
    "generation_config.json": (214, "3c8523257004002e8fbab1f5fb822802ba1bf46e", None),
    "merges.txt": (1671839, "20024bfe7c83998e9aeaf98a0cd6a2ce6306c2f0", None),
    "model-00001-of-00002.safetensors": (4967229296, "9f31c834633050946cd4cf13f17fcb4e23bca780", "03c36699f9437d781a6d4d418afe69ce2e198947c234819b41a10e8c29cf7ea4"),
    "model-00002-of-00002.safetensors": (3908490048, "780fdfe91777ec238cc4a03476c987c5dc4899e6", "31e6c27c212658b5faea4a72442047a5ce8d4fbd409b775fa18752fb5a20ea09"),
    "model.safetensors.index.json": (64742, "3b52de97496e2f4501dfa92a87642f60db3e22a1", None),
    "preprocessor_config.json": (390, "2ea84a437d448ff71b08df68fdd949d5cc4ebb64", None),
    "tokenizer.json": (7032403, "c6cc1014128b19d1fc46b1d30a23e3b1d35db421", None),
    "tokenizer_config.json": (10868, "d3d3763207692c78780f4bf42d4dadf49a5c8012", None),
    "video_preprocessor_config.json": (386, "d8dc2a4c15c7a2c9d00d411d0dfe46557b74fead", None),
    "vocab.json": (2776833, "4783fe10ac3adce15ac8f358ef5462739852c569", None),
}
MANIFEST_NAME = "resumebench-model-manifest.json"
VARIANTS = ("2b", "4b", "8b")


def snapshot(variant="4b"):
    """Read maintained pins, never identities or hashes supplied by a model manifest."""
    if variant == "4b":
        # Keep the original constants and default verifier API for existing callers.
        return REPO_ID, REVISION, PINNED_FILES
    if variant not in VARIANTS:
        raise ValueError(f"Unknown GUI-Owl variant: {variant}")
    pins = json.loads(Path(__file__).with_name("gui_owl_snapshots.json").read_text())[variant]
    return pins["repo_id"], pins["revision"], {
        name: tuple(values) for name, values in pins["files"].items()
    }


def digest_file(path):
    size = path.stat().st_size
    sha256 = hashlib.sha256()
    git_sha1 = hashlib.sha1(f"blob {size}\0".encode())
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            sha256.update(chunk)
            git_sha1.update(chunk)
    return size, sha256.hexdigest(), git_sha1.hexdigest()


def verify_files(directory, variant="4b"):
    directory = directory.resolve()
    files = []
    _, _, pinned_files = snapshot(variant)
    for name, (expected_size, expected_blob, expected_lfs) in sorted(pinned_files.items()):
        path = (directory / name).resolve()
        if not path.is_relative_to(directory):
            raise ValueError(f"Unsafe model path: {name}")
        size, sha256, git_sha1 = digest_file(path)
        if size != expected_size:
            raise ValueError(f"Pinned size mismatch: {name}")
        if expected_lfs and sha256 != expected_lfs:
            raise ValueError(f"Pinned SHA-256 mismatch: {name}")
        if not expected_lfs and git_sha1 != expected_blob:
            raise ValueError(f"Pinned Git blob mismatch: {name}")
        files.append({"path": name, "size": size, "sha256": sha256,
                      "official_lfs_sha256": expected_lfs,
                      "official_git_blob_sha1": expected_blob})
        print(f"Verified {name}: {size} bytes", flush=True)
    return files


def verify_manifest(directory, variant="4b"):
    repo_id, revision, _ = snapshot(variant)
    manifest = json.loads((directory / MANIFEST_NAME).read_text())
    if manifest.get("repo_id") != repo_id or manifest.get("revision") != revision:
        raise ValueError("Unexpected model identity in manifest")
    files = verify_files(directory, variant)
    if manifest.get("verified") is not True or manifest.get("files") != files:
        raise ValueError("Manifest does not match all pinned repository files")
    if manifest.get("total_bytes") != sum(entry["size"] for entry in files):
        raise ValueError("Manifest total size mismatch")
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    runtime = Path(os.environ.get("GUI_OWL_RUNTIME_DIR", ROOT / ".runtime"))
    parser.add_argument("--variant", type=str.lower, choices=VARIANTS,
                        default=os.environ.get("GUI_OWL_VARIANT", "4b").lower())
    parser.add_argument("--directory", type=Path, default=os.environ.get("GUI_OWL_MODEL_DIR"))
    parser.add_argument("--verify-only", action="store_true", help="Check every pinned file and the manifest offline")
    parser.add_argument("--max-workers", type=int, choices=(1, 2), default=2)
    args = parser.parse_args()
    if args.variant not in VARIANTS:
        parser.error("GUI_OWL_VARIANT must be one of 2b, 4b, 8b")
    repo_id, revision, pinned_files = snapshot(args.variant)
    directory = (args.directory or runtime / "models" / repo_id.split("/")[-1]).resolve()
    if args.verify_only:
        manifest = verify_manifest(directory, args.variant)
        print(json.dumps({"verified": True, "repo_id": repo_id, "revision": revision,
                          "files": len(manifest["files"])}, indent=2))
        return

    # This is a public snapshot. Never consult stored credentials or model code.
    sys.dont_write_bytecode = True
    os.environ["HF_HUB_DISABLE_IMPLICIT_TOKEN"] = "1"
    os.environ["HF_HUB_DISABLE_XET"] = "1"
    os.environ["HF_HOME"] = str(runtime / "gui-owl-cache/huggingface")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
    from huggingface_hub import HfApi, snapshot_download

    info = HfApi(token=False).model_info(repo_id, revision=revision, files_metadata=True)
    official_files = {
        item.rfilename: (item.size, item.blob_id, item.lfs.sha256 if item.lfs else None)
        for item in info.siblings
    }
    if info.sha != revision or official_files != pinned_files:
        raise ValueError("Official repository metadata does not match the pinned snapshot")
    directory.mkdir(parents=True, exist_ok=True)
    snapshot_download(repo_id, revision=revision, local_dir=directory,
                      token=False, max_workers=args.max_workers)
    files = verify_files(directory, args.variant)
    manifest = {"repo_id": repo_id, "revision": revision,
                "source_url": f"https://huggingface.co/{repo_id}/tree/{revision}",
                "verified_at": datetime.now(timezone.utc).isoformat(), "verified": True,
                "acquisition": {"method": "official_snapshot_download", "max_workers": args.max_workers,
                                "implicit_credentials": False},
                "files": files, "total_bytes": sum(entry["size"] for entry in files)}
    manifest_path = directory / MANIFEST_NAME
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n")
    temporary.replace(manifest_path)
    print(f"Model ready: {directory}", flush=True)


if __name__ == "__main__":
    main()
