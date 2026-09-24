"""Temporary host-only baseline manifests for batch planning tests."""
from copy import deepcopy
import json

from resumebench.environments import baseline


def baseline_file(directory, device="emulator-5998", *, profile=None):
    value = {"schema_version": 1, "backend": "android_emulator_snapshot", "baseline_id": "offline-pilot-v1",
             "device_serial": device, "avd_name": "OfflinePilot", "snapshot_name": "offline_snapshot",
             "allowed_task_ids": list(baseline.PILOT_TASK_IDS), "avd_dir": str(directory / "OfflinePilot.avd"),
             "emulator_binary": str(directory / "emulator"), "created_at": "2026-09-20T00:00:00+00:00",
             "dedicated_for_resumebench": True,
             "identity": {"avd_name": "OfflinePilot", "avd_config_sha256": "1" * 64,
                          "image_sysdir": "offline-image", "android_fingerprint": "offline-fingerprint", "emulator_version": "offline-version"},
             "environment": deepcopy(baseline.ENVIRONMENT), "app_versions": deepcopy(baseline.APP_VERSIONS),
             "verification": deepcopy(baseline.VERIFICATION),
             "snapshot_files": [{"path": "ram.img", "size": 1, "sha256": "2" * 64}],
             "integrity_scope": baseline.INTEGRITY_SCOPE, "creation_evidence": str(directory / "creation.json")}
    if profile is not None:
        value.update(baseline.profile_contract(profile))
    value["manifest_sha256"] = baseline.manifest_digest(value)
    path = directory / "baseline.json"
    path.write_text(json.dumps(value))
    return path
