#!/usr/bin/env python3
"""Download the pinned public UI-Voyager snapshot and verify every repository file."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
REPO_ID = "MarsXL/UI-Voyager"
REVISION = "c262b85f18f1c669b19bca544e0ee2eb71225ff3"
WEIGHT_SHA256 = {
    "model-00001-of-00002.safetensors": "2014e842b9be5dfa14f64a76f127b72d824b4e5c3eac602706dda9f40932919c",
    "model-00002-of-00002.safetensors": "13babe8fb060dfbfb1e9a6f5ef34fd32a4503553a97e13390987cac87853e297",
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, default=ROOT / ".runtime/models/UI-Voyager")
    parser.add_argument("--verify-only", action="store_true", help="Verify the existing manifest without network")
    parser.add_argument("--source-directory", type=Path,
                        help="Verify an existing snapshot against official metadata and copy its files locally")
    args = parser.parse_args()
    if args.verify_only and args.source_directory:
        parser.error("Choose either --verify-only or --source-directory")
    directory = args.directory.resolve()
    manifest_path = directory / "resumebench-model-manifest.json"
    if args.verify_only:
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("repo_id") != REPO_ID or manifest.get("revision") != REVISION:
            raise ValueError("Unexpected model identity in manifest")
        for entry in manifest["files"]:
            name = entry["path"]
            path = (directory / name).resolve()
            if not path.is_relative_to(directory):
                raise ValueError("Unsafe path in model manifest")
            size, sha256, _ = digest_file(path)
            if size != entry["size"] or sha256 != entry["sha256"]:
                raise ValueError(f"Model verification failed: {name}")
            if name in WEIGHT_SHA256 and sha256 != WEIGHT_SHA256[name]:
                raise ValueError(f"Unexpected weight: {name}")
        if not set(WEIGHT_SHA256).issubset({e["path"] for e in manifest["files"]}):
            raise ValueError("Manifest is missing expected weight shards")
        print(json.dumps({"verified": True, "revision": REVISION, "files": len(manifest["files"])}, indent=2))
        return

    # Public model: do not use stored credentials or execute model repository code.
    os.environ.setdefault("HF_HUB_DISABLE_XET", "1")
    os.environ.setdefault("HF_HUB_DOWNLOAD_TIMEOUT", "120")
    from huggingface_hub import HfApi, snapshot_download

    info = HfApi(token=False).model_info(REPO_ID, revision=REVISION, files_metadata=True)
    if info.sha != REVISION:
        raise ValueError("Official repository returned an unexpected revision")
    directory.mkdir(parents=True, exist_ok=True)
    if args.source_directory:
        source = args.source_directory.resolve()
        if source == directory:
            raise ValueError("Source and destination directories must differ")
        for entry in sorted(info.siblings, key=lambda item: item.rfilename):
            source_path = (source / entry.rfilename).resolve()
            if not source_path.is_relative_to(source):
                raise ValueError("Unsafe source path")
            size, sha256, git_sha1 = digest_file(source_path)
            if size != entry.size or (entry.lfs and sha256 != entry.lfs.sha256) or (not entry.lfs and git_sha1 != entry.blob_id):
                raise ValueError(f"Existing source failed official verification: {entry.rfilename}")
            if entry.rfilename in WEIGHT_SHA256 and sha256 != WEIGHT_SHA256[entry.rfilename]:
                raise ValueError(f"Existing source failed pinned weight verification: {entry.rfilename}")
            destination = directory / entry.rfilename
            destination.parent.mkdir(parents=True, exist_ok=True)
            temporary = destination.with_name(destination.name + ".reuse.tmp")
            subprocess.run(["cp", "--reflink=auto", "--", str(source_path), str(temporary)], check=True)
            temporary.replace(destination)
            print(f"Copied verified existing file: {entry.rfilename}", flush=True)
    else:
        snapshot_download(REPO_ID, revision=REVISION, local_dir=directory, token=False, max_workers=4)
    files = []
    for entry in sorted(info.siblings, key=lambda item: item.rfilename):
        path = (directory / entry.rfilename).resolve()
        if not path.is_relative_to(directory):
            raise ValueError("Unsafe repository file path")
        size, sha256, git_sha1 = digest_file(path)
        if size != entry.size:
            raise ValueError(f"Unexpected size: {entry.rfilename}")
        expected_lfs_sha256 = entry.lfs.sha256 if entry.lfs else None
        if expected_lfs_sha256 and sha256 != expected_lfs_sha256:
            raise ValueError(f"Official SHA-256 mismatch: {entry.rfilename}")
        if not entry.lfs and git_sha1 != entry.blob_id:
            raise ValueError(f"Official Git blob mismatch: {entry.rfilename}")
        if entry.rfilename in WEIGHT_SHA256 and sha256 != WEIGHT_SHA256[entry.rfilename]:
            raise ValueError(f"Pinned weight mismatch: {entry.rfilename}")
        files.append({"path": entry.rfilename, "size": size, "sha256": sha256,
                      "official_lfs_sha256": expected_lfs_sha256,
                      "official_git_blob_sha1": entry.blob_id})
        print(f"Verified {entry.rfilename}: {size} bytes", flush=True)
    manifest = {"repo_id": REPO_ID, "revision": REVISION,
                "verified_at": datetime.now(timezone.utc).isoformat(), "verified": True,
                "acquisition": {"method": "verified_local_copy" if args.source_directory else "official_snapshot_download",
                                "source_directory": str(args.source_directory.resolve()) if args.source_directory else None},
                "files": files, "total_bytes": sum(entry["size"] for entry in files)}
    temporary = manifest_path.with_suffix(".json.tmp")
    temporary.write_text(json.dumps(manifest, indent=2) + "\n")
    temporary.replace(manifest_path)
    print(f"Model ready: {directory}", flush=True)


if __name__ == "__main__":
    main()
