# Bahamas 0.1.30: channel lines out to deep water, the owner's crossing, mended pictures

Date: 2026-12-29. Task #1252. Readers: the owner (sections 1 and 3), the conductor (section 2).
Pictures at phone size: `/data/runner/reports/gisnav-0130/`. Work folder: `data/work/bahamas/release-0130`.

## 1. What is new
**Nassau, the Exumas, Eleuthera and Abaco are no longer closed off from deep water.** On 0.1.29 Nassau to Bimini, Andros Town, Chub Cay or Abaco ended in "search limit reached", both ways.

| Route, 3 and 5 ft, no red | There | Back |
|---|---|---|
| Nassau - Bimini, with a point at 26.0 N 78.6 W | 281 to 282 km | 282 km |
| Nassau - Andros Town, one leg | 73 km | 74 km |
| Nassau - Chub Cay, one leg | 81 km | 81 km |
| Nassau - Little Harbour (Abaco), one leg | 167 km | 158 km |
| Hatchet Bay (Eleuthera) - Little Harbour, with a point at Nassau harbour | 263 to 264 km | 254 to 255 km |
| Nassau - Highborne - George Town | 71 + 184 to 186 km | George Town - Highborne 184 to 187 km; **Highborne - Nassau not found, see below** |
| Your Bimini - Andros crossing | 34.7 km, on your line | 34.8 km, on your line |

- **Highborne to Nassau needs one point in between**, just off Nassau's east end (25.0758 N, 77.2895 W): then 71 km, no red, at 3 and 5 ft. In one leg the app says "search limit reached".
  The way there works in one leg. **0.1.29 fails in exactly the same way**, so this build did not cause it; it is not repaired either.
- **George Town - Highborne now runs partly outside**, through Exuma Sound. It crosses no more coral (before: 0.6 to 0.9 km in water where coral counts), and at 5 ft the 250 m of red are gone. At 3 ft it is 3 to 6 km longer.
- **Eleuthera - Abaco and Nassau - Bimini** work only with the point in between; in one leg the app says "search limit reached" (only Nassau to Bimini at 3 ft is found, 228 km over the bank).
- **Bimini - Andros Town** at 5 ft is as in 0.1.29: there with 0.5 km of red, back "too long for this device". At 3 ft it works both ways, 214 km.
- **Tap card:** all 17 new or longer lines say "bridged, inferred". Water without a depth of ours says "no depth is known here; this one is copied from the shallower end of the gap ... Not measured".
- **Your six South Bight lines are unchanged**, without a depth. Nassau east entrance, Egg Island and Harbour Island stay closed on their outer part.

**Satellite pictures.** Mended squares in this pack: **Mayaguana; Bimini (17RPJ); West End (17RPK) and the square north of it (17RPL); the bank at 77 W 22.4 N (18QTK).** The grey blocks there are gone.
Cay Sal stays as in 0.1.29 (its new picture missed a border rule). Details: [the picture note](2026-12-29-bahamas-picture-second-levelling.md).

**Download: a phone with 0.1.29 must fetch 590 MB**, nine files: the two big pictures 447 MB, the routing depths 139 MB, the rest 4 MB. Please use Wi-Fi.

## 2. Files and release commands (for the conductor)
| File in `/data/gisnav/packs/_dist/` | Bytes | sha256 |
|---|---|---|
| `bahamas-0.1.30/bahamas-0.1.30-1of1.tar` | 1,516,933,120 | `173553998fa27d6f84aa02c9a147d6747c05e8b610b55821cff89498ad181cd8` |
| `south-florida-0.1.31/south-florida-0.1.31-1of1.tar` (#1251, checked again here) | 1,210,234,880 | `823ee0c2e0a57a5d8b992f38c2a3fcadb4fc821e834820ce29c02f0e238ffd61` |
| `packs.json` (**names both; replaces the one in the South Florida note**) | 291,217 | `8f95c7b0ca7cea9600e7a2d1cedcc99fc69eac3d37b2cfc7684676cb0857e15f` |

Both tars must be online before the push. The last commit of this branch holds only `src/gisnav/viewer/packs.json`. The push also carries the new viewer (tap cards, preferred line).

```bash
cd /data/gisnav && sha256sum packs/_dist/bahamas-0.1.30/bahamas-0.1.30-1of1.tar packs/_dist/south-florida-0.1.31/south-florida-0.1.31-1of1.tar packs/_dist/packs.json      # as in the table
gh release upload data-2026.12 packs/_dist/bahamas-0.1.30/bahamas-0.1.30-1of1.tar --repo pr9r77kvmb-eng/gisnav
gh release upload data-2026.12 packs/_dist/south-florida-0.1.31/south-florida-0.1.31-1of1.tar --repo pr9r77kvmb-eng/gisnav
gh release upload data-2026.12 packs/_dist/packs.json --clobber --repo pr9r77kvmb-eng/gisnav
P=https://gisnav-packs.pr9r77kvmb.workers.dev/data-2026.12
U=$P/bahamas-0.1.30-1of1.tar; T=packs/_dist/bahamas-0.1.30/bahamas-0.1.30-1of1.tar
curl -s -D - -o /tmp/first -r 0-1023 $U                                   # 206 and access-control-allow-origin: *
curl -s -o /tmp/last -r 1516932096-1516933119 $U
cmp /tmp/first <(head -c 1024 $T) && cmp /tmp/last <(tail -c 1024 $T)
U=$P/south-florida-0.1.31-1of1.tar; T=packs/_dist/south-florida-0.1.31/south-florida-0.1.31-1of1.tar
curl -s -D - -o /tmp/first -r 0-1023 $U                                   # 206 and access-control-allow-origin: *
curl -s -o /tmp/last -r 1210233856-1210234879 $U
cmp /tmp/first <(head -c 1024 $T) && cmp /tmp/last <(tail -c 1024 $T)
cmp packs/_dist/packs.json src/gisnav/viewer/packs.json                   # the last commit is on main
# pre-push check of ~/setup/CLAUDE.md, then once:
git push https://github.com/pr9r77kvmb-eng/gisnav.git main
gh run list --repo pr9r77kvmb-eng/gisnav --limit 5                        # viewer-pages green
curl -s https://pr9r77kvmb-eng.github.io/gisnav/packs.json | grep -oE '"version": *"(0.1.30|0.1.31)"'      # both
```

If something goes wrong after the push: revert the last commit and push. Bahamas 0.1.29 and South Florida 0.1.30 stay in the release; the 0.1.29 tree is in
`data/work/bahamas/packs-prev/bahamas-0.1.29`, the pack list of before beside it. The licence text of the release page does not change.

## 3. What you should test on the phone
1. On Wi-Fi, Menu > Storage: update Bahamas to 0.1.30 (590 MB) and South Florida to 0.1.31 (0.6 MB).
2. Route, Water, 5 ft: Nassau harbour to Andros Town, then to Chub Cay. About 39 and 44 nm, amber dashes, no red.
3. Nassau, a point at 26.0 N 78.6 W, Bimini: about 152 nm, round the north of Great Isaac. How long does the phone search?
4. Highborne to Nassau with a point off Nassau's east end: about 38 nm.
5. Tap the short purple line south-west of Chub Cay (25.405 N, 77.943 W): "bridged, inferred ... Not measured".
6. Imagery on, zoomed out: Mayaguana, east of Bimini, West End. No straight colour edges there.

## 4. Checks on the built pack
| Check | Result |
|---|---|
| Bridges | Pass: `bridge_runs` 23, `bridge_cells` 8,694, `bridge_blocked` empty |
| The two Haulover passages | Pass: no code 8 left; 193 and 308 cells now code 11 |
| Raster against 0.1.29 | Pass: 7,127 cells without a depth now have one, 1,567 changed label, no depth changed. Byte-equal to the trial of #1247 |
| Which depth file the router got | `depth-channels.pmtiles`, from filled and merged depths; checked before and after |
| Connectors | Traced again in full from this raster (63 blocks, 72 min beside other jobs), no seam faults; byte-equal to the trace of #1247. Channel network traced from the same raster |
| `routing.prefer` in the manifest | Pass |
| `test_channel_line_extensions_pack.py` | **Ran, 9 passed** |
| `test_waterroute_owner_route_cases.py` | 16 passed |
| Bench against 0.1.29, 197 runs | 189 identical, 8 changed, listed below; no red in any |
| Every file equal to the manifest, in the folder and in the tar | Pass: 802 of 802; also read through the offsets of `packs.json` |
| Other picture files | Pass: all four byte-equal to 0.1.29 |
| All other files | Changed: channel layer, connectors, routing depths, two pictures, four icon files (they gained the private-land hatch of #1176, not used here). Style unchanged |
| Size | 1.52 GB, limit 2 |
| New viewer with 0.1.29; the viewer now online with 0.1.30 | Pass, no page error. The online one routes the new ways too; it was not tested on the "bridged" words, which come with this push |
| Full test suite, once, in four parts | 1,551 passed, 4 skipped, 2 expected failures, 1 failed: the known `test_all_water_bbox_skips_terrain` (a South Florida work file is missing) |

**The eight changed bench runs**

| Run | 0.1.29 | 0.1.30 |
|---|---|---|
| Chub Cay - Nassau, 6 ft | not found | 79.3 km |
| Random leg on the bank (rand24), 4 ft | 156.0 km | 156.2 km |
| Your crossing eastward, 3 ft; 4 ft | 33.6; 33.5 km | 34.7; 34.7 km |
| Your crossing westward, 3 ft; 4 ft | 33.5; 33.5 km | 34.8; 34.8 km |
| Andros Town - Bimini, 3 ft; 4 ft | 212.6; 213.5 km | 213.8; 214.8 km |

- The build note expected two changes because it compared with the crossing already in; the other six are the crossing (0069), as predicted there.
- Of the 86 other named runs, 0.1.29 found none. Now 64 are found, none with red. The other 22 still end in "search limit reached": Nassau - Bimini in one leg (all but Nassau to Bimini at 3 ft, from the west or east end),
  Hatchet Bay and Spanish Wells - Little Harbour, Governor's Harbour - Marsh Harbour, and the refused lines at Egg Island and Harbour Island.

**For the next build**
- **Name every picture layer in `GISNAV_OPTIONAL_LAYERS`, `imagery-cbers` too.** With the list of the 0.1.28 release the sharp Acklins pictures dropped out of my trial pack without a word. The list used: `data/work/bahamas/release-0130/tools/env.sh`.
- **Free disk was under the 150 GB guard** when this pack was written: it fell from 151 to 139 GB during the trace, through large new files of other projects under `/home/pg` (CFD, heat exchanger). I moved my work files instead of copying them and deleted my scratch pack.
  Kept on purpose: the 0.1.29 tree and the new tar, 3 GB.

RELEASE READY: YES
