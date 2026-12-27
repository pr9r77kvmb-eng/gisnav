# Imagery trial, method C part 2 (#1167): scripts as run

Trial code, kept so the numbers can be made again; not part of the pipeline. Why and results: `docs/research/2026-12-27-imagery-trial-C.md`.
Run each from the work folder `data/work/bahamas/sr-trial/work-C` (they read and write `pan/`, `tmp/`, `out/` there), conda env `gisnav`.

| step | scripts |
|---|---|
| read rows of INPE's strip files (old LZW and new deflate ones), at most 3 connections; more gives error 429 | `cb.py`, `fetch.py`, `t1.py` (sparse infrared overview) |
| find where the misfiled strip of 2020-11-19 really lies, then place it to a few metres | `place.py`, `strip.py` (whole strip, to the coast), `regnir.py`, `reg2.py`, `fitnir.py` (D1), `fitwest.py` (O4, O5) |
| put the fine detail on Sentinel-2 colour; mask cloud and shadow | `gb.py`, `fuse.py`, `make.py`, `areas.py <area>` |
| choose the setting on the two open sites it covers | `try1.py`, `sweep.py`, `sweep2.py` |
| southern scenes, random spots, other parts of the strip | `south.py`, `ack.py`, `heads.py`, `exu.py`, `rand.py`, `strip3.py` |
| coverage by region, map layer, pictures | `cover2.py <cloud limit>`, `covlayer.py`, `covmap.py`, `pics.py` |
