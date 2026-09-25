"""Explicit parameter-instance entry for the Contacts favorite fixture."""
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
    instance = get_instance(selected.task_id)
    if instance is None:
        raise ValueError("Unregistered Contacts parameter instance")
    if instance["source_task_id"] in (2002, 2004):
        from scripts.contacts.prepare_contacts_operation import main as prepare
    else:
        from scripts.contacts.prepare_contacts_2009 import main as prepare, instance_contract
        instance_contract(instance)
    return prepare(remaining, instance=instance)


if __name__ == "__main__":
    raise SystemExit(main())
