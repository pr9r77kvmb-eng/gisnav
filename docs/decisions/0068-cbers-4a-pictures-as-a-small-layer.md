# 0068 Real CBERS-4A pictures as a small layer of their own
Status: PROPOSED (the owner ordered the build, 2026-12-27, answer quoted below; how it is built is ours)
Date: 2026-12-27

## Context
Zoomed in, most of the Bahamas banks are blurry: the picture there is Sentinel-2 at 10 m with some Planet detail. The imagery trial (#1161 to #1168) found that no computing
method brings the small coral heads out, and that a free real picture does, on about 3 % of the banks: CBERS-4A of INPE, Brazil, 2 m, black-and-white.
Item 81 asked: "Shall I build the CBERS-4A picture layer for Acklins, the Grand Bahama shallows and the Exuma bank, and show it to you on the phone before any release?" The owner, 2026-12-27: **"Accept all recs"**.

## Decision
1. A layer of its own, `imagery-cbers`, zoom 16 only, over the composite and under OrbView-3 and NOAA. One small file: phones keep all other files.
2. Colour and brightness are Sentinel-2's. Only detail of about 4 to 16 m comes from CBERS-4A, scaled to Sentinel-2's contrast.
3. Drawn only where the picture's 20 to 60 m pattern agrees with Sentinel-2, outside its clouds and their shadows, with edges that fade over 50 m.
4. Where two dates are clear (part of Acklins), only detail that both show.
5. Water with one date only is built if two readers, each alone, find at most 2 false heads in 40 spots drawn beforehand. An area that fails is not built and not repaired.
6. **A picture only.** It feeds no depth, no coral mark (0064) and no route; `tests/test_cbers.py` guards that.
7. Credit: INPE/CBERS, CC BY 4.0, with the note that the picture was changed, and Copernicus. The free pack stays free of new terms.
8. The rest of the Bahamas stays as it is: no AI layer, no stacking.

## Alternatives considered
- Put the detail into `imagery-composite`: no extra layer, but the whole 298 MB file changes for every phone, and it is non-commercial (Planet).
- Zoom 17 as well: about three times the size, and the 2 m picture carries no detail under about 8 m over water.
- Average the two dates instead of keeping what both show: less grain, but a whitecap of one day stays in at half strength.
- Correct areas by hand after the spot check: the check would no longer say anything about them.

## Consequences
- **Only Acklins is built** (297 km2; 1 to 2 false of 40 for each of four readers). Grand Bahama (9 and 10 false, whitecaps) and the Exuma bank (3 and 4, wave
  ripple) failed point 5 and are left out. Numbers and sizes: docs/research/2026-12-27-imagery-cbers-build.md.
- Most of Acklins rests on one day. Nothing confirms its finest detail there but the spot check.
- A later clear CBERS-4A pass can be added by one line in `SCENES`, one download and one fit.
