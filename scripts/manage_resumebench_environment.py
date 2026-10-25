"""Create, inspect or recover a dedicated ResumeBench emulator baseline."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from resumebench.environments.baseline import BASELINE_PROFILES, load_baseline
from resumebench.environments.snapshot import SnapshotBackend, create_baseline
from resumebench.environments.promotion import promote_baseline


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    commands = result.add_subparsers(dest="command", required=True)
    for name in ("create", "status", "recover", "promote"):
        command = commands.add_parser(name)
        command.add_argument("--device", required=True)
        command.add_argument("--adb", default=str(ROOT / ".runtime/android-sdk/platform-tools/adb"))
        command.add_argument("--appium-url", default="http://127.0.0.1:4723")
        command.add_argument("--timeout", type=int, default=180)
        if name == "create":
            command.add_argument("--profile", choices=BASELINE_PROFILES, default="pilot_v1",
                                 help="Versioned public-state contract: catalog_v1=28, catalog_v2=34, catalog_v3=46, catalog_v4=54, catalog_v5=66, catalog_v6=74, catalog_v7=80, catalog_v8=84, catalog_v9=96, catalog_v10=100, catalog_v11=109, catalog_v12=121, catalog_v13=131, catalog_v14=133 task instances; online_v1=2054-2057, online_v2=2054-2061, online_v3=2054-2069; browser_podcast_v1=2082-2085, browser_podcast_v2=2082-2089, browser_podcast_v3=2082-2093, browser_podcast_v4=2082-2097; reading_translation_offline_v1=2098-2101, reading_translation_offline_v2=2098-2101+2106-2109, reading_translation_offline_v3=2098-2101+2106-2109+2114-2117, reading_translation_offline_v4=2098-2101+2106-2109+2114-2117+2130-2133; habit_weather_v1=2102-2105, habit_weather_v2=2102-2105+2110-2113, habit_weather_v3=2102-2105+2110-2113+2118-2121, habit_weather_v4=2102-2105+2110-2113+2118-2121+2134-2135; habit_weather_v5=habit_weather_v4+2161; habit_weather_v6=habit_weather_v5+2170-2172; habit_weather_v7=habit_weather_v6+2197-2200; habit_weather_v8=habit_weather_v7+2217-2223; full_suite_v6=200 active with current online catalog clock; full_suite_v5=224 historical identities (200 active); full_suite_v2=203 historical identities (179 active); full_suite_v1=201 historical identities across 18 apps with task-specific clock/network inputs")
            command.add_argument("--baseline-id", required=True)
            command.add_argument("--snapshot-name", required=True)
            command.add_argument("--avd-dir", type=Path, required=True)
            command.add_argument("--emulator", type=Path)
            command.add_argument("--output", type=Path, required=True)
        elif name == "promote":
            command.add_argument("--baseline", type=Path, required=True,
                                 help="Existing immutable compatible manifest to restore and fully verify")
            command.add_argument("--profile", choices=["full_suite_v6", "full_suite_v5", "habit_weather_v8", "full_suite_v4", "browser_podcast_v5", "full_suite_v3", "catalog_v15", "full_suite_v2", "catalog_v14", "online_v2", "online_v3", "catalog_v5", "catalog_v6", "catalog_v7", "catalog_v8", "catalog_v9", "catalog_v10", "catalog_v11", "catalog_v12", "catalog_v13", "browser_podcast_v2", "browser_podcast_v3", "browser_podcast_v4", "reading_translation_offline_v2", "reading_translation_offline_v3", "reading_translation_offline_v4", "habit_weather_v2", "habit_weather_v3", "habit_weather_v4", "habit_weather_v5", "habit_weather_v6", "habit_weather_v7"], required=True)
            command.add_argument("--baseline-id", required=True)
            command.add_argument("--output", type=Path, required=True)
        else:
            command.add_argument("--baseline", type=Path, required=True)
            if name == "recover":
                command.add_argument("--output-dir", type=Path)
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        from scripts.run_resumebench_batch import device_lock
        if args.command == "create":
            emulator = args.emulator or Path(args.adb).resolve().parent.parent / "emulator/emulator"
            with device_lock(args.device) as lock_fd:
                manifest = create_baseline(device=args.device, baseline_id=args.baseline_id,
                    snapshot_name=args.snapshot_name, output=args.output, avd_dir=args.avd_dir,
                    adb_path=args.adb, appium_url=args.appium_url, emulator_binary=emulator, timeout=args.timeout,
                    lock_fd=lock_fd, profile=args.profile)
            result = {"status": "ok", "baseline_id": manifest["baseline_id"], "baseline": str(args.output.resolve()),
                      "scope": "baseline_creation_not_agent_evaluation"}
        elif args.command == "promote":
            with device_lock(args.device) as lock_fd:
                manifest = promote_baseline(source=args.baseline, device=args.device, profile=args.profile,
                    baseline_id=args.baseline_id, output=args.output, adb_path=args.adb,
                    appium_url=args.appium_url, timeout=args.timeout, lock_fd=lock_fd)
            result = {"status": "ok", "baseline_id": manifest["baseline_id"], "baseline": str(args.output.resolve()),
                      "scope": "baseline_profile_promotion_not_task_acceptance"}
        else:
            from resumebench.environments.manager import EnvironmentManager
            manifest = load_baseline(args.baseline, device=args.device)
            if args.command == "status":
                backend = SnapshotBackend(manifest, adb_path=args.adb, appium_url=args.appium_url, timeout=args.timeout)
                manager = EnvironmentManager(manifest, backend=backend)
                result = {"status": "ok", "scope": "host_journal_read_only", "journal": str(manager.journal_path),
                          "environment": manager.state, "device_checked": False}
            else:
                name = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex[:8]
                output = args.output_dir or ROOT / "artifacts/resumebench-environment-recovery" / name
                with device_lock(args.device) as lock_fd:
                    backend = SnapshotBackend(manifest, adb_path=args.adb, appium_url=args.appium_url,
                                              timeout=args.timeout, lock_fd=lock_fd)
                    manager = EnvironmentManager(manifest, backend=backend)
                    result = manager.restore(output, reason="manual_recovery")
                print(json.dumps(result, ensure_ascii=False))
                return 0 if result.get("passed") is True else 2
        print(json.dumps(result, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(json.dumps({"status": "error", "error": {"type": type(exc).__name__, "message": str(exc)}}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
