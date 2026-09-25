"""Explicit parameter-instance entry for Clock creation, editing and deletion."""
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument("--task-id", type=int, required=True)
    selected, remaining = parser.parse_known_args(argv)
    from resumebench.core.instances import get_instance
    from scripts.clock.prepare_clock_2008 import main as prepare, instance_contract
    instance = get_instance(selected.task_id)
    if instance is None:
        raise ValueError("Unregistered Clock parameter instance")
    if instance["source_task_id"] in (2001, 2005):
        from scripts.clock.create_edit_instances import main as prepare, instance_contract
    instance_contract(instance)
    return prepare(remaining, instance=instance)


if __name__ == "__main__":
    raise SystemExit(main())
