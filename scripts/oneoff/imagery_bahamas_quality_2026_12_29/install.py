"""Put the finished pictures of #1259, #1261 and #1265 in their places, right before `build --region bahamas --layers assemble`:

    python scripts/oneoff/imagery_bahamas_quality_2026_12_29/install.py          # --back puts the old files back, --check only checks

INSTEAD of the install.py of #1259, not after it: same steps, same checks (ready files against SHA256SUMS, files to be replaced against 0.1.29), more squares.
Takes data/work/bahamas/picture3-1265/ready/, keeps everything it replaces in data/work/bahamas/picture3-1265/before-install/."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "imagery_mayaguana_2026_12_28"))
import install as I                                                        # noqa: E402

I.READY, I.KEEP = I.WORK / "picture3-1265" / "ready", I.WORK / "picture3-1265" / "before-install"
I.MADE, I.SQUARES = "2026-12-29", ("17RPJ", "17RPK", "17RPL", "18QTK")
I.WHERE = "Mayaguana and the squares 17RPJ (Bimini), 17RPK, 17RPL (north-west Grand Bahama), 18QTK (bank at 77 W 22.4 N)"
I.HOW += "; whole tiles of the four squares (not Mayaguana) stored once at WebP q95, tiles that also hold unchanged pixels lossless"

if __name__ == "__main__":
    a = (I.READY, I.READY / "drawn.sqlite", I.READY / "medians")
    if "--back" in sys.argv:
        I.back(*a)
        (I.KEEP / "store-rows.sqlite").unlink()                          # its rows are back in the store; so the command can be run again
        I.KEEP.rmdir()
    else:
        I.check()
        if "--check" not in sys.argv:
            I.main(*a)
