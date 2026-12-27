<!-- search: 2026-12-27 | normal | super-resolution, Sentinel-2, AI upscaling, SEN2SR, CARN, LDSR, ESRGAN, Satlas, hallucination, coral reef, benthic, seagrass | five open models run; none trained or tested on seabed; generative ones invent heads; own small net gains a little -->
# Imagery trial, method A: AI upscaling of one picture

Date: 2026-12-27. Task #1162, step 2 of 3. For the reviewer (#1165) and for the owner's choice between methods A, B and C. The test and its pass line: 2026-12-27-imagery-trial-test.md (#1161).

## 1. In plain words

**It helps a little, and not enough to pass. AI cannot make zoom 16 and deeper sharp from the pictures we hold: the small heads are not in them.**

- **Does it help?** The best one shows about 8 of 100 of the dark patches a sharp picture shows. Plain enlargement shows 4, today's composite 7 or 8. The pass line asked for 10 more, it got 5 more.
  What it does better than today's composite is keep clean: 64 false dark patches where today's has 175, and none made up from nothing.
- **Where?** Edges of grass, sand bars, and patches of 8 to 16 m (26 to 52 ft) on pale sand. **Not** heads under 8 m: 17 of 5,801 shown. Not on faint bottom: at one such site it shows less than plain enlargement.
- **What does it invent?** This one: nothing found so far. The well-known generative models paint reefs that are not there: from 224 made-up heads (LDSR) to 34,000 (ESRGAN) on 8 spots of 1.6 km. They must not be used here.
- **Recommendation:** do not build a Bahamas layer from method A alone. If B or C gives a sharper real picture, this network could be taught again on that one; it costs little.

Pictures side by side: `/data/runner/reports/gisnav-sr/A-*.jpg`. Display only: nothing here may feed depths, coral marks or routing.

## 2. What was tried, 8 open sites, 8,248 dark patches

Range in brackets = 90 %, sites drawn again. "Over bicubic" is over plain enlargement of today's Sentinel-2 picture, which itself has 85 invented. "Made up" = Sentinel-2 shows nothing there either.

| picture | shown | points over bicubic | invented over bicubic | made up | larger heads lost | detail r over bicubic |
|---|---|---|---|---|---|---|
| bicubic | 3.6 % | | | 0 | | |
| today's composite | 7.5 % | +4.0 [2.7, 5.3] | +90 | 1 | 2 % | +0.087 |
| **own network, entry `own-x1.5-keep`** | **8.4 %** | **+4.8 [2.9, 6.7]** | **-21** | **0** | **8 %** | **+0.080 [0.052, 0.145]** |
| own network, `own-x1.5` | 9.7 % | +6.1 [3.6, 8.7] | -69 | 0 | 12.5 % | +0.121 [0.084, 0.196] |
| own network, from Sentinel-2 alone | 3.9 % | +0.3 | -46 | 0 | 12.5 % | +0.026 |
| SEN2SR Lite, from Sentinel-2 | 5.6 % | +2.0 | +35 | 1 | 5 % | -0.006 |
| SEN2SR Lite, from the composite | 7.9 % | +4.3 | +94 | 2 | 2 % | +0.083 |
| CARN, from Sentinel-2 | 4.5 % | +0.9 | +69 | 0 | 4 % | +0.016 |
| CARN, from the composite | 8.0 % | +4.4 | +119 | 4 | 2 % | +0.091 |
| LDSR, one draw | 10.2 % | +6.6 | +387 | 224 | 8 % | -0.037 |
| LDSR, mean of 4 draws | 8.0 % | +4.4 | +168 | 60 | 9 % | -0.015 |
| LDSR, from the composite, one draw | 9.9 % | +6.3 | +168 | 54 | 3 % | +0.058 [0.011, 0.113] |
| ESRGAN, 1 date | 10.9 % | +7.3 | +28,470 | 27,840 | 28 % | -0.189 |
| ESRGAN, 8 dates (fed one picture 8 times) | 13.1 % | +9.5 | +34,382 | 34,138 | 18 % | -0.128 |
| ESRGAN, 1 date, from the composite | 13.1 % | +9.5 | +13,652 | 13,404 | 20 % | -0.131 |

**The entry holds 12 of the 14 rules and fails the two on heads found** (10 points over bicubic and over the composite). Over the composite it gains 0.8 points, range -0.2 to 1.5, so that gain is not
proven; that it is cleaner is. `own-x1.5` is 2.1 points over the composite [0.5, 3.5] but fails the lost-heads rule as well. ESRGAN's "finds" are luck: with that many painted spots some land on a real one.

By site, shown by the entry / by the composite: sandy-pt-bars 294 / 255 of 1758, sandy-pt-cut 104 / 74 of 1705, moores-grass 89 / 76 of 1204, hope-town-cays 82 / 68 of 856, gb-s-reef 42 / 37 of 860;
worse at andros-n-heads 50 / 64 of 899, gb-s-heads 20 / 26 of 486 and sandy-pt-plain 8 / 22 of 480. So it gains over grass and bars and loses on scattered heads and faint bottom.

## 3. Does an uncertainty mask remove the invented heads?

The mask puts the plain picture back wherever the model is unsure.

| LDSR, mean of 4 draws | points over bicubic | made-up heads |
|---|---|---|
| no mask | +4.4 | 60 |
| only where the 4 draws agree (gain over 1 spread) | +3.9 | 59 |
| only where they agree strongly (over 2) | +1.6 | 21 |
| only what Sentinel-2 also hints at | +3.1 | 5 |
| only what Sentinel-2 **and** the mosaic hint at | +2.7 | 3 |

**The model's own doubt is a poor guard: it repeats the same invention in every draw. Checking against real pictures works**, 60 made-up heads down to 3 (one draw alone has 224), but then little is left of the gain, and 31
invented over bicubic remain. The own network's doubt was no use either (7.3 % shown, 20 seams).
The entry uses another mask: round patches that both real pictures show and the network weakened are put back. That brings lost heads from 12.5 to 8 % and costs 1.3 points of the gain.

## 4. The own network

- Small (12 blocks, 96 wide, x4). Input: today's Sentinel-2 picture and the Allen Coral Atlas (Planet) mosaic. It only adds fine detail to plain enlargement; long waves are taken out, so the colours stay.
- Taught on 181 blocks, about 575 km2 where the dates agree: 108 from NOAA 2019 aerials, 73 from OrbView-3 2005. All lie at least 600 m outside the 12 trial areas (nearest pixel checked: 614 m). 29 blocks
  were kept back: error 16 % under bicubic there, 10.5 % with Sentinel-2 alone.
- Taught to be right on average, not to look sharp. So it blurs when in doubt and does not paint. Two networks, four turned positions each, averaged. Strength (1.5) and mask were chosen on the open sites.
- Delivered for all 12 areas in `sr-trial/deliver/A` at z16 pixels (2.1 m on the ground). Its real resolution is about 4 to 5 m; z17 pixels gave the same count plus a faint grid (5 seams), z16 has none.
- A bigger network (128 wide, 18 blocks) learnt nothing and was dropped.

## 5. Weak points

1. Settings were picked on the same 8 sites that are scored above, so expect somewhat less on the sealed ones. The teaching pictures come from the same two sensors as the answers, though from other ground.
2. Of the 35 larger heads `own-x1.5` lost at z17, about 26 are still there as a dark spot of another width; about 5 really faded. A real head fading is the fault to watch for.
3. In D4 the cloud leftovers and blocky patches of today's picture remain. Where today's picture has no data (1.7 % of D1, 0.7 % of D4) this has none either. On land there is slight ringing at hard edges.
4. CARN wants ten bands; six are not held and were filled from the near infrared, so it was not at its best. ESRGAN 8 dates got one picture eight times: also not its best, but inventing is what the
   published test shows too. The full SEN2SR (Mamba) was fetched and not run: it needs a compiled extra; its Lite version has the same lock on the coarse picture.
5. The code was first tried on SEN2SR's own land example: SEN2SR, CARN and LDSR behave there as published (SEN2SR 33.99 dB, bicubic 33.66), so the poor result over water is not a set-up fault.

## 6. What a full Bahamas layer would cost

- **Time:** about 8 s per z13 block, 7,210 blocks: **about 16 GPU hours** on the box, measured on the trial areas. Teaching: 12 minutes per network.
- **Pack size** (WebP as today's composite, scaled by that layer's 291 MB, range over the areas), each zoom alone: **z15 238 MB (216 to 262), z16 571 MB (518 to 611), z17 1,369 MB (1,220 to 1,577).**
  At z15 it would take the composite's place, so no growth; most of the gain is there already (entry 7.6 % at z15, 8.4 % at z16). z17 adds nothing.

## 7. Models and licences

| model | kind | published error (opensr-test, land: invented / left out / improved) | licence of code and weights | result from Sentinel-2 in the free pack |
|---|---|---|---|---|
| [SEN2SR](https://github.com/ESAOpenSR/SEN2SR), Remote Sensing of Environment 334, 115222 (2026) | faithful; coarse picture locked | paper not opened | CC0 | yes |
| [CARN x2, CESBIO](https://github.com/Evoland-Land-Monitoring-Evolution/sentinel2_superresolution), hal-04723225 | faithful | not found | Apache-2.0 | yes |
| [LDSR-S2](https://huggingface.co/simon-donike/RS-SR-LTDF), doi 10.1109/JSTARS.2025.3542220 | generative, gives samples | 0.105 / 0.693 / 0.202 | MIT | yes by licence, no by result |
| [Satlas ESRGAN](https://github.com/allenai/satlas-super-resolution), arXiv 2311.18082 | generative | 0.700 / 0.087 / 0.213 | Apache-2.0 | yes by licence, no by result |

The numbers are from the [opensr-test](https://github.com/ESAOpenSR/opensr-test) README. Every picture from Sentinel-2 needs the credit "Contains modified Copernicus Sentinel data".
**The entry uses the Planet mosaic, so it is CC BY-NC-SA 4.0: only in the separate non-commercial layer, as today's composite (decision 0034).** The version without the mosaic would be free, but gains next to nothing.
The teaching pictures (NOAA, OrbView-3) are public domain. Weights: about 1.4 GB, checksums in `work-A/weights/SHA256SUMS`; loaded as safetensors, ONNX or weights-only. Nothing refused a download.

## 8. How to repeat
Scripts `scripts/oneoff/imagery_trial_a_*_2026_12_27.py`, in order: `prep` (areas and teaching pairs), `published` (the five models), `tune` (own network), `mask`, `deliver` (z16), `size`; `quick` scores (same numbers as the
common scorer, checked), `look` draws the pictures. Data in `data/work/bahamas/sr-trial/work-A`; the two networks lie in `deliver/A` too.

## 9. Coverage

| Question | Topic pass | Place pass | Both | Repeat rounds | Stopped because |
|---|---|---|---|---|---|
| Open models for Sentinel-2 x2 to x4 | 5 usable | not done | not done | 1 | 3 kinds in hand, two per kind |
| Upscaling tested over reef or seabed | 1, water plants above the surface: "When sharper is not better" (title and abstract seen only) | 0 for the Bahamas | not done | 1 | not found with "super-resolution, coral, reef, benthic, Sentinel-2" on the web, 2026-12-27 |

## Not searched
Languages other than English; paywalled full texts; paid services. Seen and not tried: S2DR3 (closed), DiffFuSR, flow matching (arXiv 2605.00367, no weights found).

## For sources/
- huggingface.co (isp-uv-es, simon-donike, allenai) and github.com/ESAOpenSR: open weights for satellite super-resolution, downloads work without an account.
