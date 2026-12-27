# Bahamas 0.1.28: inferred depths from map zoom 6

Date: 2026-12-27. Task #1160. Readers: the conductor (section 2), the owner (sections 1 and 3).
Work folder: `data/work/bahamas/release-0128`. Pictures, before beside after: `/data/runner/reports/gisnav-0128/`.

## 1. What is new
The orange satellite figures now come in with the chart's black ones. Until 0.1.27 they started at zoom 10.

| Figures drawn on a phone screen (393 x 852), same with Imagery on and off | z6 | z7 | z8 | z9 | z10 |
|---|---|---|---|---|---|
| West of Andros: chart | 55 | 175 | 291 | 126 | 37 |
| West of Andros: inferred, before | 0 | 0 | 0 | 0 | 19 |
| West of Andros: inferred, now | 57 | 50 | 72 | 69 | 19 |
| Nassau: inferred, before / now | 0 / 75 | 0 / 105 | 0 / 115 | 0 / 47 | 18 / 18 |
| Exuma: inferred, before / now | 0 / 65 | 0 / 80 | 0 / 147 | 0 / 70 | 14 / 14 |

- Neighbouring orange figures are about 30 px apart at z6 to z8 and 40 px at z9, close to the chart's own spacing.
- Each figure is the shoalest satellite depth of the small area it stands for. So many read 0 near beaches and cays.
- No chart figure disappeared, and from z10 on the map is unchanged. Same orange, same switch, same pop-up.
- **No 6 and 12 ft lines from z9.** The depth files have no lines at z10, only from z11. Lines at z9 would vanish at z10 and come back at z11; adding them at z10 would make z10 busier and cost a new download of 135 MB.
- Chart figures are also drawn below z6 (about 20, all west of Andros). There the whole country fits the screen, so I left the orange ones out.
- Zoomed out, a tap reads the depth at one point, and one screen point covers about 500 m at z7. The pop-up can then read a few feet deeper than the figure (seen: 30 on the map, 34 in the pop-up).

**Download:** a phone with 0.1.27 fetches two files, 0.23 MB: `tiles/depth-sdb-overview.pmtiles` (new, 113,057 bytes) and `styles/day.json` (121,837 bytes). The 103 MB and 32 MB depth files stay.

## 2. Files and release commands (for the conductor)
| File in `/data/gisnav/packs/_dist/` | Bytes | sha256 |
|---|---|---|
| `bahamas-0.1.28/bahamas-0.1.28-1of1.tar` | 1,479,526,400 | `d900250ef873f71d26347d90c951476ec36848889c5743d574fdf22b6b2da36d` |
| `packs.json` | 291,082 | `4f717e27e6b7b11504c337928ac9a52f475827b15fc2d6b63682094d183b14f8` |

The tar must be online before the last commit is pushed; that commit holds only `src/gisnav/viewer/packs.json`. No viewer code changed: the app now online works with 0.1.28, and 0.1.27 keeps working. The push also carries the commits already waiting on main (credits button, #1159, and the fading credit line).

```bash
cd /data/gisnav && sha256sum packs/_dist/bahamas-0.1.28/bahamas-0.1.28-1of1.tar packs/_dist/packs.json      # as in the table
gh release upload data-2026.12 packs/_dist/bahamas-0.1.28/bahamas-0.1.28-1of1.tar --repo pr9r77kvmb-eng/gisnav
gh release upload data-2026.12 packs/_dist/packs.json --clobber --repo pr9r77kvmb-eng/gisnav
U=https://gisnav-packs.pr9r77kvmb.workers.dev/data-2026.12/bahamas-0.1.28-1of1.tar; T=packs/_dist/bahamas-0.1.28/bahamas-0.1.28-1of1.tar
curl -s -D - -o /tmp/first -r 0-1023 $U                                   # 206 and access-control-allow-origin: *
curl -s -o /tmp/last -r 1479525376-1479526399 $U
cmp /tmp/first <(head -c 1024 $T) && cmp /tmp/last <(tail -c 1024 $T)
cmp packs/_dist/packs.json src/gisnav/viewer/packs.json                   # the last commit is on main
# pre-push check of ~/setup/CLAUDE.md, then:
git push https://github.com/pr9r77kvmb-eng/gisnav.git main
gh run list --repo pr9r77kvmb-eng/gisnav --limit 5                        # viewer-pages green
curl -s https://pr9r77kvmb-eng.github.io/gisnav/packs.json | grep -o '"version": *"0.1.28"'
```

If something goes wrong after the push: revert the last commit and push; 0.1.27 is still in the release, and its tree is in `data/work/bahamas/packs-prev/bahamas-0.1.27`. The licence text of the release page does not change.

## 3. What you should test on the phone
1. Menu > Storage: update Bahamas to 0.1.28. It fetches only 0.23 MB.
2. Switch on "Include inferred features" and Imagery. Zoom out until Andros and Nassau both fit: orange figures east and south of Andros, black ones west of it.
3. Zoom in slowly on the Exumas. The figures should stay readable and get closer together on the ground, with a small thinning at zoom 10.
4. Is it calm enough, and dense enough?

## 4. Checks on the built pack
| Check | Result |
|---|---|
| Every file equal to its manifest, in the folder and in the tar | Pass: 801 of 801, nothing extra |
| Routing files byte-equal to 0.1.27 | Pass: all 6, so route results cannot change |
| All other files | Pass: only the two files above differ from 0.1.27 |
| Overview figure never deeper than the z10 figures of its cell | Pass, at z6, z7 and z8 |
| Against the drawn depth bands (5,673 figures) | Pass: agrees as well as the z10 figures of 0.1.27 do |
| Nearest charted sounding | Pass: 242 m or more, the 250 m rule on 17 m pixels |
| Chart figures and all z10 layers, 24 views, before against after | Pass: identical counts, no page error |
| New tests on the old code and the old pack | Fail there, as they should |
| Full test suite, once, in four parts | 1,202 passed, 4 skipped, 4 expected failures, 2 failed. One is the known `test_all_water_bbox_skips_terrain` (a South Florida work file is missing). The other was a style test that imitates packs from before 2026-12-07 and did not expect the new layer; I corrected the test and its file passes (13 of 13) |

RELEASE READY: YES
