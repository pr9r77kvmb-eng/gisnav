<!-- search: 2026-12-27 | quick | multi-frame super-resolution, multi-temporal, stacking, drizzle, aliasing, band shift, Sentinel-2, shallow water, coral, benthic | published for land up to 2x (5 m); nothing found over shallow water; own stack finds 8.2 % of dark patches against 3.6 % plain and 7.5 % today, pass line missed -->
# Bahamas imagery trial, method B: many satellite passes of the same spot

Date: 2026-12-27. Task #1163, step 2 of 3. For the reviewer (#1165) and the owner. The test and its pass line: [the test note](2026-12-27-imagery-trial-test.md).

## 1. The verdict

**Stacking many free Sentinel-2 passes wins a little real detail and invents almost nothing, but it does not make the picture clearly sharper than the map has today.
It misses the pass line on the open sites.**

- **How much:** of 100 dark patches (coral heads, weed) that a sharp aerial picture shows, today's Sentinel-2 picture (a median of 4 to 9 passes, enlarged) shows 4, today's composite 7 to 8, the stack 8, and the stack mixed with
  today's composite 9. The pass line needed 17 to 18.
- **What size:** it helps with patches of 8 to 32 m (26 to 105 ft). Under 8 m it shows nothing: 7 of 5,801.
- **Where:** most over seagrass edges, bars and cays (Moore's Island, Sandy Point, Hope Town). Little on the reef south of Grand Bahama and on faint bottom.
- **Cost:** all of the Bahamas would take a download of about 215 GB (32 passes) and roughly 17 hours of this machine's processor. The map pack would not grow.
- **Why no more:** the passes are shifted against each other enough, but the free picture files have already been put on a fixed 10 m grid. That step removes the finer detail before we get it.

**Recommendation: do not run it for the whole country for its own sake.** Its real use is as a cleaner input: it reaches the detail of today's composite from Sentinel-2 alone, with a free licence
and fewer false patches. The reviewer should weigh it that way beside methods A and C.

## 2. Score on the open sites
The common scorer, unchanged; 8 sites, 8,248 dark patches. "Plain" is today's Sentinel-2 picture enlarged. Brackets: 90 % range when the sites are drawn again. The settings were chosen on these same sites, so expect slightly
less on the sealed ones, which this task did not open.

| | patches shown | points over plain | points over today's composite | invented | made up | real detail over plain (r) |
|---|---|---|---|---|---|---|
| plain Sentinel-2 (bicubic) | 3.6 % | | | 85 | 0 | |
| today's composite | 7.5 % | +4.0 [2.7, 5.3] | | 175 | 1 | +0.087 |
| `stack` | 8.2 % | +4.6 [3.1, 6.0] | +0.7 [-0.4, 1.7] | 42 | 4 | +0.075 [0.044, 0.111] |
| **`stack-mosaic` (entry)** | 9.2 % | +5.6 [3.8, 7.5] | +1.7 [0.7, 2.6] | 62 | 3 | +0.102 [0.072, 0.132] |
| `stack-full` (for the eye only) | 9.5 % | +5.9 [4.2, 7.5] | +1.9 [0.9, 2.9] | 637 | 164 | +0.063 |
| needed | | +10 | +10 | 93 at most | 4 at most | +0.05 |

`stack` and `stack-mosaic` keep every rule (invented, made up, lost, detail, colour, seams) except the one on finds: ten points more than plain and than today. `stack-full` also breaks the rules on invented
patches. So against today's map, only the mix is better beyond chance, and by under two points.

| dark patches shown | real | plain | today's composite | `stack` | `stack-mosaic` |
|---|---|---|---|---|---|
| 4 to 8 m wide | 5801 | 6 | 8 | 8 | 7 |
| 8 to 16 m | 1947 | 60 | 296 | 337 | 397 |
| 16 to 32 m | 500 | 229 | 318 | 331 | 357 |
| andros-n-heads | 899 | 19 | 64 | 45 | 62 |
| moores-grass | 1204 | 43 | 76 | 119 | 120 |
| sandy-pt-bars | 1758 | 125 | 255 | 264 | 308 |
| sandy-pt-cut | 1705 | 23 | 74 | 70 | 82 |
| sandy-pt-plain | 480 | 14 | 22 | 15 | 20 |
| gb-s-heads | 486 | 14 | 26 | 27 | 24 |
| gb-s-reef | 860 | 11 | 37 | 41 | 48 |
| hope-town-cays | 856 | 46 | 68 | 95 | 97 |

**By eye** (`/data/runner/reports/gisnav-sr/B-*.jpg`): at full contrast the heads off north Andros, roads, a runway and the reef line are clearly crisper than today and match the sharp picture.
It also draws dark rims beside bright shores and grain in deep or dim water. At the contrast that keeps the rules the picture looks calm, in places flatter than today's composite.

## 3. How many passes are worth it
Open sites, setting `stack`, passes picked at random, two draws each.

| passes | plain (median of 4 to 9) | 4 | 8 | 16 | 32 | 64 | all (73 to 151) |
|---|---|---|---|---|---|---|---|
| patches shown, % | 3.6 | 5.8 to 6.0 | 6.5 to 6.6 | 6.9 to 7.0 | 7.7 | 8.2 to 8.4 | 8.5 |
| real detail over plain (r) | | +0.04 to 0.05 | +0.065 | +0.065 to 0.077 | +0.078 | +0.087 | +0.085 |

Nearly half of the gain is there at 4 passes, no more than plain itself uses: that part is careful sharpening. The rest comes from more passes lowering the noise. 32 passes
bring about 80 % of it; after 64 there is hardly anything left to win. (This run drew the pictures at the sites, the table in section 2 scores the delivered files; that is
the difference between 8.5 and 8.2.)

## 4. Do the passes differ enough to carry extra detail?
**The shifts do; the files do not.**

- Measured shifts between passes: 1.1 to 2.7 m (one standard deviation), a tenth to a quarter of a pixel, partly fixed by the orbit.
- A simulation with the same shifts and noise recovers waves of 14 m almost fully (correlation about 0.95).
- The real stack falls from about 0.8 at 20 m waves to 0.5 at 15.5 m at the best site and to nothing below 13 m. A wave of 20 m is a patch of about 10 m.
- Using the shifts instead of ignoring them brings only +0.005 (0.262 against 0.257). So nearly the whole gain is less noise plus careful sharpening, not extra resolution.
- The likely cause: the files on offer are already resampled to the 10 m map grid. The raw grid (Level-1B) comes before that step, but needs an account. It was not tried.

## 5. Are the "invented" patches real ground?
Looked at for `stack-full`, which has the most (637 dark ones).

- Two stacks from separate years (2021 to 2023, 2024 to 2026) show the same ones, all but one of about 470; by chance it would be 53 to 70 %. So they are not noise or waves. Rims made by the sharpening would repeat too, though.
- Planet's mosaic, another satellite, shows 73 % of them; at random spots nearby it is 34 %, at proven real patches 93 %.
- Together: roughly two thirds are probably real ground that changed since 2005 or 2019, or that the answer sheet missed. The rest is unproven. The scorer's count was left as it stands.

## 6. How it was made
- **Passes:** Sentinel-2 L2A from the open AWS archive ([Earth Search](https://earth-search.aws.element84.com/v1)), 2021-01 to 2026-12, 63 to 151 per area. At least 85 % of the area clear by the scene class. Blue, green and red were used; near infrared was read to test glint removal.
- **Solve:** per 2.56 km window all passes are fitted at once to one 5 m picture, with each pass's own shift, contrast and noise, and the known blur of the instrument. Where the passes say nothing the
  result stays soft.
- **Water colour, haze, tide:** the slow part (waves over about 400 m) is taken off each pass first. **Glint, cloud, boats, moved sand:** pixels far off the median of the passes take the median.
  Subtracting glint with the near infrared made the result worse, so it was left out. Passes before 2021 show an older bottom and were left out too.
- **Colour:** waves over about 100 m are today's picture, so its colours stay, and so do its faults: cloud leftovers and straight block edges in D4, dark corners in D1 and D4.
- Scripts: `scripts/oneoff/imagery_trial_b_scenes_…`, `…_read_…`, `…_stack_2026_12_27.py`; test `tests/test_imagery_trial_stack.py`. No training, nothing tuned inside D1 to D6.

**A ready learned model was tried and dropped.** [Satlas super-resolution](https://github.com/allenai/satlas-super-resolution) (Allen Institute, made for stacks of 8 or 16 Sentinel-2 pictures) at three open sites
invented 1,500 to 4,800 dark patches per site, where plain enlargement invents 1 to 4. Its real detail was lower than plain at every site scored with 8 pictures (r 0.02, 0.14, 0.15 against 0.22, 0.33, 0.28).

## 7. What all of the Bahamas would cost
119,755 km², 46 satellite tiles.

| | 16 passes | 32 passes | 100 passes |
|---|---|---|---|
| download (estimated from file block sizes) | about 110 GB | about 215 GB | about 680 GB |
| processor, 4 processes | about 8 h | about 17 h | about 50 h |
| graphics card | about 1 h | about 2 h | about 5 h |

- The processor time at about 100 passes is scaled from a measured run (957 km² in 24 minutes); the other columns scale with the passes; the graphics card figures come from one small run.
- Pack: in place of today's composite layer (396 MB) about 320 MB for `stack` or `stack-mosaic`, about 480 MB for `stack-full`. Measured on two areas.
- Any of these is over the project's 20 GB and 100 GB download limits, so the owner would have to agree first.

## 8. Options
1. **Leave the map as it is** and use this result only for the comparison. No cost.
2. **Use the stack as the input of method A or beside method C** at a few harbours or banks: a cleaner start than one picture. Untested. *Recommended if A or C passes.*
3. **Run it for the country** to replace the Planet part of the composite with a picture that is free to share. Same detail, fewer false patches, 215 GB. Only worth it if that licence matters.

## 9. Published work and tools
Quick search on 2026-12-27: web, OpenAlex, arXiv, GitHub.

| find | what it settles | licence | read |
|---|---|---|---|
| [Nguyen et al. 2023, alias and band shift](https://arxiv.org/abs/2302.11494) | 2x (5 m) is the sensible limit for Sentinel-2; the detail comes from aliasing and band shifts | paper | opened |
| [L1BSR 2023](https://arxiv.org/abs/2304.06871) | 5 m from raw L1B data with detector overlap | code GPL-3.0 | opened |
| [Okabayashi 2024, BreizhSR](https://arxiv.org/abs/2404.16409) | 8 dates slightly better than one, on land | code GPL-3.0 | opened |
| [WorldStrat](https://github.com/worldstrat/worldstrat), [HighRes-net](https://github.com/ServiceNow/HighRes-net) | multi-picture models, trained on land | BSD-3-Clause; Apache-2.0 with an extra clause | licence only |
| [SEN4X 2025](https://arxiv.org/abs/2505.24799) | mixing dates tends to blur | no licence on the code | paper |
| [Satlas](https://github.com/allenai/satlas-super-resolution) | tried here, section 6 | code Apache-2.0; licence of the weights unclear | run |

- Not found with these words: multi-picture super-resolution over shallow water, coral or seagrass; classical drizzle or back-projection on many dates of Sentinel-2. Single-picture work over water exists.
- Out of reach: [Cotrim et al. 2025, multi-date and band shift](https://doi.org/10.1109/igarss55030.2025.11242973) (HAL hal-05734870, only the record came); [MuS2](https://www.nature.com/articles/s41597-023-02538-9) (check page);
  [Radoux et al., Sentinel-2 blur](https://core.ac.uk/download/215600428.pdf) (a web page came, not the file); ESA's data quality report (host did not answer). The blur used, a contrast of 0.26 at 20 m waves, lies inside ESA's stated 0.15 to 0.30.

## 10. Licences
| picture | licence | in the free public pack |
|---|---|---|
| `stack`, `stack-full` | Sentinel-2, free with "Contains modified Copernicus Sentinel data" | yes |
| `stack-mosaic` | Allen Coral Atlas, Planet: CC BY-NC-SA 4.0 | only as an own non-commercial layer, as today's composite (decision 0034) |
| Satlas output | weights unclear | no; not used in any delivered picture |

Checksums of the weights (sha256, from storage.googleapis.com/satlas-satellite-super-resolution): `esrgan_8S2.pth` 167d6b9d…672e07, `esrgan_16S2.pth` 49e03422…29a669; in full in the work folder's `satlas/SHA256SUMS`.

## 11. Limits
1. Settings and scores share the same 8 sites, all in the north. The sealed sites decide.
2. The truth is from 2005 or 2019, the passes from 2021 to 2026. What moved in between counts against the stack.
3. The task read about 40.7 GB, slightly over its limit of 40. At least 7 GB of it was of no use (second map grids, passes before 2021).
4. Display only. The picture must not feed depths, coral marks or routing.

## Search coverage
| Question | Topic pass | Place pass | Both | Repeat rounds | Stopped because |
|---|---|---|---|---|---|
| Multi-picture super-resolution for Sentinel-2, methods and tools | about 15 works | not done | not done | none | quick size: enough to choose the method |
| The same over shallow water | 0 multi-picture, 2 single-picture | not done | not done | none | quick size; not dry |

## Not searched
Languages other than English; ESA's internal toolboxes for the raw grid; paid databases; Landsat or commercial pictures as extra passes.
