"""Prepare Gallery task 2145: move one owned image into the recycle bin."""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from scripts.gallery.prepare import main as prepare_main

def main(argv=None):
    return prepare_main(2145, argv)

if __name__ == "__main__":
    raise SystemExit(main())
