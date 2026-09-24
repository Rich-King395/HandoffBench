"""Prepare a registered Calendar delete instance using the restored device date."""
from pathlib import Path
import argparse
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, add_help=False)
    parser.add_argument('--task-id', type=int, required=True)
    selected, remaining = parser.parse_known_args(argv)
    from resumebench.core.instances import get_instance
    from scripts.calendar.instance_contract import validate_record
    from scripts.calendar.prepare_calendar_2010 import main as prepare
    instance = get_instance(selected.task_id)
    validate_record(instance)
    return prepare(remaining, instance=instance)


if __name__ == '__main__':
    raise SystemExit(main())
