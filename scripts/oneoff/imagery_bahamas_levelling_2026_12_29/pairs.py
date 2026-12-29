"""The pictures of this task: python pairs.py <tiles dir before> <tiles dir after> <out dir> <square> [...]      (shots.py of #1259 with the places of README.md)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_mayaguana_2026_12_28"))
import shots                                                               # noqa: E402

PLACES = {"17QNG": {"cay-sal": ((-79.92, 23.85), (9, 11, 13, 15)), "cay-sal-south": ((-79.94, 23.51), (11, 13))},
          "17RPJ": {"bimini": ((-78.92, 25.45), (9, 11, 13, 15)), "bimini-corner": ((-78.98, 25.36), (11, 13))},
          "18QTK": {"south-bank": ((-76.94, 22.42), (9, 11, 13, 15)), "south-bank-corner": ((-76.86, 22.55), (11, 13))}}

if __name__ == "__main__":
    shots.PLACES = {k: v for c in sys.argv[4:] for k, v in PLACES[c].items()}
    shots.main(*sys.argv[1:4])
