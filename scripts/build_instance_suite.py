"""Render explicit parameter instances into the existing six-file suite format.

This is an offline developer command. It neither registers the output in the
main suite nor admits tasks to an emulator baseline. Unknown/colliding output
names and invalid references fail before the caller can publish the suite.
"""
from copy import deepcopy
import argparse
import importlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import yaml
from resumebench.core.instances import (
    load_instances, INSTANCE_PATH, SUITE_BINDINGS_FILE, build_suite_bindings, validate_suite_bindings,
)
from resumebench.core.config import load_suite, _read
from resumebench.core.numbering import ensure_active_task_ids

FILES = {name: name + (".json" if name == "tasks" else ".yaml")
         for name in ("tasks", "scenarios", "flows", "locators", "checks", "recipes")}
BUILDERS = {2011: "maps", 2110: "loop", 2111: "loop", 2018: "gallery", 2022: "gallery",
            2028: "vlc", 2031: "wikipedia", 2032: "wikipedia", 2001: "clock", 2002: "contacts", 2003: "calendar",
            2004: "contacts", 2005: "clock", 2006: "calendar", 2012: "markor", 2008: "clock", 2009: "contacts", 2013: "markor", 2015: "filemanager",
            2016: "tasks", 2143: "filemanager", 2017: "tasks", 2023: "gallery", 157: "maps", 2010: "calendar",
            2025: "vlc", 2026: "wikipedia", 2055: "amazon", 2058: "amazon", 2059: "amazon",
            2057: "youtube", 2060: "youtube", 2061: "youtube",
            2082: "chrome", 2083: "chrome", 2084: "antennapod", 2085: "antennapod",
            2090: "chrome", 2091: "chrome", 2092: "antennapod", 2093: "antennapod",
            2098: "readera", 2099: "readera", 2100: "translate", 2101: "translate",
            2106: "readera", 2107: "readera", 2108: "translate", 2109: "translate",
            2102: "loop", 2103: "loop", 2104: "breezy", 2105: "breezy", 2113: "breezy"}


def _base(directory, records):
    result = {name: _read(directory / filename) for name, filename in FILES.items()}
    # An archived base must never copy retired identities into a fresh suite.
    # Refuse it before writing output; history remains readable in its archive.
    ensure_active_task_ids(row["id"] for row in result["tasks"]["tasks"])
    ensure_active_task_ids(records)
    ids = set(records)
    existing = {row["id"] for row in result["tasks"]["tasks"]} & ids
    if existing:
        # Rebuild only a previously bound parameter instance, never an unrelated
        # task that happens to occupy the proposed ID. Old parameter values are
        # permitted here so a deliberate edit can produce a new sealed suite.
        old_records = load_instances(directory / "instances.json")
        validate_suite_bindings(result, _read(directory / SUITE_BINDINGS_FILE), old_records, existing)
        for tid in existing:
            if any(old_records[tid][key] != records[tid][key]
                   for key in ("source_task_id", "template_id", "app")):
                raise ValueError(f"Cannot replace task {tid} with a different operation template")
    # Only previously bound identities may be removed. A new instance's rule
    # namespace can collide even if its task row does not yet exist.
    pattern = re.compile(r"(?:^|_)(?:" + "|".join(map(str, sorted(existing))) + r")(?:_|$)") if existing else None
    for name in ("tasks", "recipes"):
        field = "id" if name == "tasks" else "task_id"
        result[name][name] = [item for item in result[name][name] if item[field] not in existing]
    entries = result["scenarios"]["entries"]
    removed = {key for key, entry in entries.items() if entry["task_id"] in existing}
    result["scenarios"]["entries"] = {k: v for k, v in entries.items() if k not in removed}
    result["scenarios"]["scenarios"] = [row for row in result["scenarios"]["scenarios"] if row["entry_id"] not in removed]
    for name in ("flows", "locators", "checks"):
        result[name][name] = {k: v for k, v in result[name][name].items() if pattern is None or not pattern.search(k)}
    return result


def _merge(target, extra, label):
    collision = set(target) & set(extra)
    if collision:
        raise ValueError(f"Generated {label} collides with existing names: {sorted(collision)}")
    target.update(deepcopy(extra))


def render(base_dir, output_dir):
    output = Path(output_dir).resolve()
    if output == (ROOT / "resumebench/configs").resolve() or output == Path(base_dir).resolve():
        raise ValueError("Render to a new staging directory; publish only after review")
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        raise ValueError("Instance output must be a new or empty directory; preserve previous evidence")
    records = load_instances()
    if not records:
        raise ValueError("No parameter instances were declared")
    base = _base(Path(base_dir), records)
    result = deepcopy(base)
    seen_tasks = {row["id"] for row in base["tasks"]["tasks"]}
    seen_scenarios = {row["id"] for row in base["scenarios"]["scenarios"]}
    for source, app in BUILDERS.items():
        selected = [row for row in records.values() if row["source_task_id"] == source]
        fragment = importlib.import_module(f"scripts.{app}.instance_config").build(deepcopy(base), deepcopy(selected))
        if set(fragment) != set(FILES):
            raise ValueError(f"{app} builder returned an invalid fragment shape")
        if {row["id"] for row in fragment["tasks"]} != {row["task_id"] for row in selected}:
            raise ValueError(f"{app} builder does not cover exactly its declared instances")
        for row in fragment["tasks"]:
            if row["id"] in seen_tasks:
                raise ValueError("Generated task ID collision")
            seen_tasks.add(row["id"])
        for row in fragment["scenarios"]["scenarios"]:
            if row["id"] in seen_scenarios:
                raise ValueError("Generated scenario ID collision")
            seen_scenarios.add(row["id"])
        result["tasks"]["tasks"].extend(fragment["tasks"])
        result["recipes"]["recipes"].extend(fragment["recipes"])
        result["scenarios"]["scenarios"].extend(fragment["scenarios"]["scenarios"])
        _merge(result["scenarios"]["entries"], fragment["scenarios"]["entries"], "entries")
        for name in ("flows", "locators", "checks"):
            _merge(result[name][name], fragment[name], name)
    output.mkdir(parents=True, exist_ok=True)
    for name, filename in FILES.items():
        text = (json.dumps(result[name], ensure_ascii=False, indent=2) + "\n" if name == "tasks"
                else yaml.safe_dump(result[name], allow_unicode=True, sort_keys=False))
        (output / filename).write_text(text)
    (output / "instances.json").write_bytes(INSTANCE_PATH.read_bytes())
    (output / SUITE_BINDINGS_FILE).write_text(
        json.dumps(build_suite_bindings(result, records), ensure_ascii=False, indent=2) + "\n")
    suite = load_suite(output / "tasks.json", mode="takeover",
                      scenario_id=next(iter(records.values()))["scenario_id"], include_all_scenarios=True)
    return {"configuration": "valid", "scope": "offline_instance_render_not_device_acceptance",
            "output": str(output), "tasks": len(suite["tasks"]), "scenarios": len(suite["all_scenarios"])}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, default=ROOT / "resumebench/configs")
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    print(json.dumps(render(args.base_dir, args.output_dir)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
