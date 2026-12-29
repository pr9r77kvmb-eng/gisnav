# South Florida 0.1.31: satellite depths of Florida Bay

Date: 2026-12-28. Task #1251. Readers: the conductor (section 2), the owner (sections 1 and 3). Decision [0052](../decisions/0052-south-florida-satellite-derived-depths.md),
owner 2026-12-28: "Accept all." Why only here: [the check report](2026-12-28-sf-satellite-depths-check.md).
Pictures at iPhone size, before and after: `/data/runner/reports/gisnav-sf-0131/`; look at `z12-chart-after.png` and `tap-figure-chart.png` first.

## 1. What is new
**With "Include inferred features" on, Florida Bay shows estimated depths in orange between the chart's figures: 267 km², only in the 48 squares
of 5 km that an airborne laser checked and agreed with.** All other water is as before, and routes do not use the estimates.

- **A phone with 0.1.30 fetches 0.6 MB** (three files).
- **The tap card gives the chart's depth first**, then for example: "Satellite estimate about 5 ft. Inferred: satellite-derived (Sentinel-2;
  typical error 0.2 m (9 in)), held inside the chart band 3-6 ft. Reads thin banks too deep: water under 1 m (3 ft) by about 0.35 m (14 in).
  Routes do not use it."
- **Against the laser, as drawn:** half the water is within 0.17 m (7 in), nine tenths within 0.46 m (18 in). Water truly under 1 m reads 0.23 m
  too deep in the pack, 0.35 m before the chart's limits hold it; the card gives the larger figure.
- **5 km² more is drawn as drying**, where the picture shows land or bare bank and the chart shows water. The laser agrees: half of it lies within 0.02 m of low water.

| On the phone | Chart view | Imagery on |
|---|---|---|
| zoom 8 | six orange figures, all 0 | the same |
| zoom 9 | nothing | nothing |
| zoom 10 | about three figures | the same |
| zoom 11 | orange bands, no figures yet | faint orange on water under 3 ft |
| zoom 12 and closer | bands and 14 to 19 figures per screen | the figures |

- **Zoomed out you see little, and that is this bay.** The same code as in the Bahamas runs, but the chart's figures stand 500 m apart here and leave
  only small patches. A zoomed-out figure is the shallowest place of its patch, so it reads 0.
- **Mended after looking at the pictures, in this pack only:** the bands start at zoom 11 (at 10 they were a pattern of empty dots), and the
  figures may stand closer together (with the Bahamas' spacing none appeared before zoom 13).

## 2. Files and release commands (for the conductor)
| File in `/data/gisnav/packs/_dist/` | Bytes | sha256 |
|---|---|---|
| `south-florida-0.1.31/south-florida-0.1.31-1of1.tar` | 1,210,234,880 | `823ee0c2e0a57a5d8b992f38c2a3fcadb4fc821e834820ce29c02f0e238ffd61` |
| `packs.json` | 291,217 | `258cf9fb15bb774c4e06f21b64507b3c751e7638b12addb8d6bf48d8483ec9c4` |

- The tar must be online before the last commit is pushed; that commit holds only `src/gisnav/viewer/packs.json`.
- **The viewer code changes too** (tap card), so the push carries the whole branch.
- **Bahamas 0.1.30 comes next and writes `packs.json` again.** Released together: use the sizes and sums of that note for `packs.json`, and upload it once, after both tars.

```bash
cd /data/gisnav && sha256sum packs/_dist/south-florida-0.1.31/south-florida-0.1.31-1of1.tar packs/_dist/packs.json      # as in the table
gh release upload data-2026.12 packs/_dist/south-florida-0.1.31/south-florida-0.1.31-1of1.tar --repo pr9r77kvmb-eng/gisnav
gh release upload data-2026.12 packs/_dist/packs.json --clobber --repo pr9r77kvmb-eng/gisnav
U=https://gisnav-packs.pr9r77kvmb.workers.dev/data-2026.12/south-florida-0.1.31-1of1.tar; T=packs/_dist/south-florida-0.1.31/south-florida-0.1.31-1of1.tar
curl -s -D - -o /tmp/first -r 0-1023 $U                                   # 206 and access-control-allow-origin: *
curl -s -o /tmp/last -r 1210233856-1210234879 $U
cmp /tmp/first <(head -c 1024 $T) && cmp /tmp/last <(tail -c 1024 $T)
cmp packs/_dist/packs.json src/gisnav/viewer/packs.json                   # the last commit is on main
# pre-push check of ~/setup/CLAUDE.md, then:
git push https://github.com/pr9r77kvmb-eng/gisnav.git main
gh run list --repo pr9r77kvmb-eng/gisnav --limit 5                        # viewer-pages green
curl -s https://pr9r77kvmb-eng.github.io/gisnav/packs.json | grep -o '"version": *"0.1.31"'
```

If something goes wrong after the push: revert the last commit and push. 0.1.30 stays in the release; its tree is in
`data/work/south-florida/packs-prev/south-florida-0.1.30`, the pack list of before beside it. The licence text of the release page already names these depths.

## 3. What you should test on the phone
1. Menu > Storage: update South Florida to 0.1.31. It fetches 0.6 MB.
2. Switch on "Include inferred features" and go to Bob Keys and Park Key, north of Islamorada, at a scale bar of 1 mile. Orange figures stand between the black ones.
3. Tap an orange figure: chart first, then the estimate and its warning.
4. Switch Imagery on: the orange figures stay.
5. Is the orange pattern at a scale bar of 2 miles (zoom 11) calm enough for you?

## 4. Checks
| Check | Result |
|---|---|
| Every data file equal to its manifest, in the folder and in the tar | Pass: 791 of 791; the tar holds these and the manifest, nothing else |
| Routing files byte-equal to 0.1.30 | Pass: all 3 (depth, trails, tides), and the manifest's routing block |
| Which depth file the router got | `depth-channels.pmtiles`, made from the chart's `depth.pmtiles`, as in 0.1.30; no satellite cell in it |
| All other files | Pass: only `styles/day.json` changed; `tiles/depth-sdb.pmtiles` and `tiles/depth-sdb-overview.pmtiles` are new |
| Nothing drawn outside the squares, at every zoom | Pass. Biscayne, the Keys' ocean side, the Gulf side, Ten Thousand Islands and the unchecked inner bay: nothing |
| Area drawn | 267 km² on the 20 m grid; 264 km² as polygons in the tiles, after smoothing |
| By another route: figures read back from the pack's tiles against the laser | 700 figures: middle error 0.22 m, nine tenths within 0.57 m, none over 1 m too deep |
| Nearest charted sounding to an orange figure | 245 m (the 250 m rule on 17 m pixels) |
| New tests on the old code, on 0.1.30 and on whole tiles | Fail there, as they should |
| New viewer with 0.1.30, and the viewer of before with 0.1.31 | Pass: no page error. An app not yet updated draws the new depths too, but its card gives only the chart's depth |
| Per-commit test suite, on the installed pack | 1,457 passed, 2 failed at first. One was a test stub my change did not allow for: corrected, passes. The other is the known timing test Miami - Florida Bay (3.4 s against 3 s with the box fully loaded): passes when run alone; routing files and router are unchanged |

- **How a square got in:** flown (at least 0.25 km² of laser) and no worse than the near-miss lines of the check report. 55 were flown, 7 failed. Two squares
  are nearly all bank, too shallow for the 1-10 m test, so all their depths were compared: 0.05 and 0.33 m off. They hold 10 of the 267 km².
- **Twelve build files lie in the pack folder but not in the manifest or the tar** (Biscayne imagery trials, feature tables). It was the same in 0.1.30.

RELEASE READY: YES
