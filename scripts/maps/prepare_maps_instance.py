"""Prepare an explicitly registered driving-route instance using its own UI contract."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument('--task-id', type=int, required=True)
    selected, remaining = parser.parse_known_args(argv)
    from resumebench.core.instances import get_instance
    from scripts.maps.instance_config import preparation_contract
    from scripts.maps.prepare_maps_157 import main as prepare
    instance = get_instance(selected.task_id)
    preparation_contract(instance)
    return prepare(remaining, instance=instance)


if __name__ == '__main__':
    raise SystemExit(main())
