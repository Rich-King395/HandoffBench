"""Verify and reuse an immutable snapshot for an explicitly compatible profile.

Promotion establishes a public environment contract, not engineering acceptance
of the newly admitted tasks. Task preparation, references and takeover replay
must still be validated independently against the new manifest.
"""
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from pathlib import Path

from resumebench.environments.baseline import (
    BaselineError, _name, load_baseline, profile_contract, write_baseline,
)
from resumebench.environments.journal import atomic_write_json
from resumebench.environments.manager import EnvironmentManager
from resumebench.environments.snapshot import SnapshotBackend, SnapshotError, snapshot_payloads


def promote_baseline(*, source, device, profile, baseline_id, output, adb_path,
                     appium_url, timeout=180, lock_fd=None):
    """Publish a compatible profile after a journaled full source restore.

    The caller holds the canonical device lock. No snapshot is saved or
    overwritten; the source manifest and payload binding remain unchanged.
    """
    source = Path(source).absolute()
    original = load_baseline(source, device=device)
    if (original.get("profile"), profile) not in {
            ("full_suite_v5", "full_suite_v6"),
            ("full_suite_v4", "full_suite_v5"), ("habit_weather_v7", "habit_weather_v8"),
            ("full_suite_v3", "full_suite_v4"), ("browser_podcast_v4", "browser_podcast_v5"),
            ("full_suite_v1", "full_suite_v2"), ("full_suite_v1", "full_suite_v3"),
            ("full_suite_v2", "full_suite_v3"), ("catalog_v14", "catalog_v15"), ("catalog_v13", "catalog_v14"),
            ("online_v1", "online_v2"), ("online_v2", "online_v3"),
            ("catalog_v4", "catalog_v5"), ("catalog_v5", "catalog_v6"), ("catalog_v6", "catalog_v7"), ("catalog_v7", "catalog_v8"), ("catalog_v8", "catalog_v9"), ("catalog_v9", "catalog_v10"), ("catalog_v10", "catalog_v11"), ("catalog_v11", "catalog_v12"), ("catalog_v12", "catalog_v13"), ("browser_podcast_v1", "browser_podcast_v2"),
            ("browser_podcast_v2", "browser_podcast_v3"), ("browser_podcast_v3", "browser_podcast_v4"),
            ("reading_translation_offline_v1", "reading_translation_offline_v2"),
            ("reading_translation_offline_v2", "reading_translation_offline_v3"),
            ("reading_translation_offline_v3", "reading_translation_offline_v4"),
            ("habit_weather_v1", "habit_weather_v2"),
            ("habit_weather_v2", "habit_weather_v3"), ("habit_weather_v3", "habit_weather_v4"), ("habit_weather_v4", "habit_weather_v5"), ("habit_weather_v5", "habit_weather_v6"), ("habit_weather_v6", "habit_weather_v7")}:
        raise BaselineError("Only full_suite_v5 to v6, full_suite_v4 to v5, habit_weather_v7 to v8, full_suite_v3 to v4, browser_podcast_v4 to v5, full_suite_v1 to v2/v3, full_suite_v2 to v3, catalog_v14 to v15, catalog_v13 to v14, online_v1 to v2, online_v2 to v3, catalog_v4 to v5, catalog_v5 to v6, catalog_v6 to v7, catalog_v7 to v8, catalog_v8 to v9, catalog_v9 to v10, catalog_v10 to v11, catalog_v11 to v12, catalog_v12 to v13, "
                            "browser_podcast_v1 to v2, browser_podcast_v2 to v3, browser_podcast_v3 to v4, reading_translation_offline_v1 to v2, reading_translation_offline_v2 to v3, reading_translation_offline_v3 to v4, habit_weather_v1 to v2, or habit_weather_v2 to v3, habit_weather_v3 to v4, habit_weather_v4 to v5, habit_weather_v5 to v6, habit_weather_v6 to v7 promotion is supported")
    _name(baseline_id, "baseline ID")
    if baseline_id == original["baseline_id"]:
        raise BaselineError("Promotion requires a new immutable baseline ID")
    contract = profile_contract(profile)
    comparable = deepcopy(contract)
    if profile == "full_suite_v6":
        comparable["verification"].pop("online_catalog_clock")
    if profile == "full_suite_v5":
        components = comparable["verification"]["components"]
        component = components.pop("habit_weather_v8")
        component.update(profile="habit_weather_v7", allowed_task_ids=original["verification"]["components"]["habit_weather_v7"]["allowed_task_ids"])
        components["habit_weather_v7"] = component
    if profile == "full_suite_v4":
        components = comparable['verification']['components']
        component = components.pop('browser_podcast_v5')
        component.update(profile='browser_podcast_v4', allowed_task_ids=original['verification']['components']['browser_podcast_v4']['allowed_task_ids'])
        components['browser_podcast_v4'] = component
    if profile in {"full_suite_v2", "full_suite_v3"}:
        # Only component identity and task admission change; public state must
        # still match the old full contract exactly before reusing its payloads.
        verification = comparable["verification"]
        source_component = original["verification"]["default_component"]
        component = verification["components"].pop(verification["default_component"])
        component.update(profile=source_component, allowed_task_ids=original["verification"]["components"][source_component]["allowed_task_ids"])
        verification["components"][source_component] = component
        verification["default_component"] = source_component
    if any(comparable[key] != original[key] for key in ("environment", "app_versions", "verification")):
        raise BaselineError("Promotion cannot change the public snapshot state contract")
    source_bytes = source.read_bytes()
    if load_baseline(source, device=device) != original:
        raise BaselineError("Source baseline manifest changed before promotion")
    output = Path(output).absolute()
    if output.exists() or output.is_symlink():
        raise BaselineError("Baseline manifest already exists; choose a new immutable version")
    evidence = output.parent / (output.stem + ".promotion")
    avd = Path(original["avd_dir"]).resolve()
    if output.resolve().is_relative_to(avd) or evidence.resolve().is_relative_to(avd):
        raise BaselineError("Promotion evidence and manifest must remain outside the AVD")
    backend = SnapshotBackend(original, adb_path=adb_path, appium_url=appium_url,
                              timeout=timeout, lock_fd=lock_fd)
    # Read the canonical journal before creating output or replacing emulator
    # state. An unfinished trial owned by another baseline remains protected.
    manager = EnvironmentManager(original, backend=backend)
    evidence.mkdir(parents=True, exist_ok=False)
    receipt = {
        "scope": "baseline_profile_promotion_not_task_acceptance", "passed": False,
        "model_calls": 0, "started_at": datetime.now(timezone.utc).isoformat(),
        "source_manifest": str(source),
        "source_manifest_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "source_baseline_id": original["baseline_id"], "source_profile": original["profile"],
        "target_profile": profile, "target_baseline_id": baseline_id,
        "snapshot_reused": original["snapshot_name"], "snapshot_saved": False,
        "new_task_ids": sorted(set(contract["allowed_task_ids"]) - set(original["allowed_task_ids"])),
        "task_acceptance_performed": False,
    }
    try:
        restored = manager.restore(evidence / "source-restore", reason="baseline_profile_promotion",
                                   verification_level="full")
        receipt["restore"] = restored
        if (restored.get("passed") is not True or restored.get("status") != "ok"
                or restored.get("verification_level") != "full"):
            raise SnapshotError("Source baseline full restoration failed; promotion was not published")
        if source.is_symlink() or source.read_bytes() != source_bytes:
            raise BaselineError("Source baseline manifest changed during promotion")
        if (backend.identity() != original["identity"]
                or snapshot_payloads(original["avd_dir"], original["snapshot_name"]) != original["snapshot_files"]):
            raise SnapshotError("Source snapshot identity or payload changed during promotion")
        target = {**original, **contract, "baseline_id": baseline_id,
                  "created_at": datetime.now(timezone.utc).isoformat(), "creation_evidence": str(evidence)}
        target = write_baseline(output, target)
        receipt.update(passed=True, baseline_manifest=str(output), manifest_sha256=target["manifest_sha256"])
        return target
    except Exception as exc:
        receipt["error"] = {"type": type(exc).__name__, "message": str(exc)}
        raise
    finally:
        receipt["finished_at"] = datetime.now(timezone.utc).isoformat()
        atomic_write_json(evidence / "result.json", receipt)
