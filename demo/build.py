"""Build the public single-file UI only from deterministic, invented records."""
from pathlib import Path
import sys

from generate import write_sample

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "repaired"))
from build_html import build
from data_paths import DEMO


if __name__ == "__main__":
    write_sample(DEMO)
    build(DEMO, HERE / "etf-lens.html")
