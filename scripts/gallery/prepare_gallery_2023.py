"""Prepare Gallery task 2023: rename one owned image without editing it."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.gallery.prepare import main as prepare_main


def main(argv=None):
    return prepare_main(2023, argv)


if __name__ == "__main__":
    raise SystemExit(main())
