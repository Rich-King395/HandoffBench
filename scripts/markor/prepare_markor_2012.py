"""Prepare Markor task 2012: create the trip note in its owned directory."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.markor.prepare import main as prepare_main


def main(argv=None):
    return prepare_main(2012, argv)


if __name__ == "__main__":
    raise SystemExit(main())
