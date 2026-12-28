<!-- search: 2026-12-27 | INPE catalogue for scene dates and rows of 6 scenes, nothing else searched | CBERS-4A layer, imagery-cbers, Acklins, Grand Bahama whitecaps, Exuma wave ripple, spot check, Mayaguana seam, Bahamas 0.1.29 | only Acklins passed and is in the pack -->
# Sharper satellite pictures: built for Acklins, left out for Grand Bahama and the Exuma bank

Date: 2026-12-27. Task #1178. Readers: the owner (section 1), the conductor (section 2). Decision record: 0068 (PROPOSED).

## 1. For the owner
**Acklins is in the new pack, 0.1.29. The other two areas are not:** waves and whitecaps would have looked like coral heads there. Nothing is released; you see it first.

| Area | Picture taken | False heads in 40 random spots (limit 2) | Result |
|---|---|---|---|
| Acklins bight | 7 and 12 March 2025 | 1, 2, 1 and 2 (four readers) | **built, 297 km²** |
| Exuma bank | 5 November 2025 | 3 and 4 (two readers), wave ripple | left out, a near miss |
| Grand Bahama shallows | 18 November 2020 | 9 and 10 (two readers), whitecaps | left out |

- **It is less than hoped.** We expected about 3 % of the banks; this is a quarter of one percent. Even at Acklins it covers 15 % of the water: elsewhere the bottom is
  even, or the picture does not agree with Sentinel-2.
- **Where it helps:** over reefs and scattered heads. South-west of Salina Point a brown blur becomes single heads. Over plain sand and weed you see little or no change.
- **What can fool you:** 1 to 2 spots in 40 still show wave marks, mostly small pale specks. Off the west coast of Crooked Island the sand has a faint wave grain.
- It is a picture only. Depths, coral marks and routes are byte for byte those of 0.1.28.
- **Download for a phone with 0.1.28: 10 MB.**

**See it on the phone before any release** (phone on the home Wi-Fi). Ask the conductor to start the server (section 2), then open one of these, tap Menu and switch on Imagery:

| Look at | Link |
|---|---|
| The best place: single heads 2 nm south-west of Salina Point | http://192.168.1.169:8443/?pack=bahamas#map=16.5/22.17978/-74.26483 |
| Heads and ledges, west coast of Crooked Island south of Landrail Point | http://192.168.1.169:8443/?pack=bahamas#map=16/22.75339/-74.30328 |
| Channel by North Cay, north of Fish Cay (both days agree here) | http://192.168.1.169:8443/?pack=bahamas#map=16/22.52017/-74.28131 |
| Faint wave grain north of Goat Cay: does it bother you? | http://192.168.1.169:8443/?pack=bahamas#map=16.5/22.71286/-74.2923 |

The sharp layer shows from zoom 15. Pictures, without beside with: `/data/runner/reports/gisnav-cbers/`; start with `acklins-e-z16.5-pair.jpg`. `exuma-left-out.jpg` shows why Exuma is out.

**Mayaguana is not mended.** It is not a small change (section 5). I propose to do it with the next rebuild of the satellite picture.

## 2. For the conductor
**Show it.** On the box, after the merge; stop it with Ctrl-C when the owner has looked. Tested from the box itself in Safari's and Chrome's engines at that address, not from a phone.
```bash
cd /data/gisnav && PYTHONPATH=src /home/pg/miniforge3/envs/gisnav/bin/python -m gisnav serve --no-tls      # http://192.168.1.169:8443/
```
The address is the box's present Wi-Fi address; the server prints it. Over Tailscale the server refuses the phone (its range is not in `ALLOWED_NETS`, src/gisnav/serve.py); one line would allow it. I did not change that.

| File in `/data/gisnav/packs/_dist/` | Bytes | sha256 |
|---|---|---|
| `bahamas-0.1.29/bahamas-0.1.29-1of1.tar` | 1,489,448,960 | `880b81d1da77b2e7e508a43fd894be5c6bed31f95eeecc3da7c3727420c9345d` |
| `packs.json` | 291,126 | `ee09f3c30eb1346bf038bc4ffa2c8e063a1f0fe8122c3ac6b58da470789d19aa` |
| in the pack, new: `tiles/imagery-cbers.pmtiles` | 9,924,399 | `7beb9b23892441c1c974c0fabd1fd934e5cc695a5817f6de8518d342a089a82f` |
| in the pack, changed: `styles/day.json` | 122,593 | `73b4caa080c8e82d7dd6408a221690cb89f4cdf9db3a150cbcf1b11fbe97d15b` |

**Release only after the owner has seen it.** The viewer entry is the one commit on branch `release/bahamas-0.1.29` (only `src/gisnav/viewer/packs.json`), not merged. No viewer code changed
here, but the push also carries what waits on main (the roads work of #1175).

```bash
cd /data/gisnav && sha256sum packs/_dist/bahamas-0.1.29/bahamas-0.1.29-1of1.tar packs/_dist/packs.json      # as in the table
gh release upload data-2026.12 packs/_dist/bahamas-0.1.29/bahamas-0.1.29-1of1.tar --repo pr9r77kvmb-eng/gisnav
gh release upload data-2026.12 packs/_dist/packs.json --clobber --repo pr9r77kvmb-eng/gisnav
U=https://gisnav-packs.pr9r77kvmb.workers.dev/data-2026.12/bahamas-0.1.29-1of1.tar; T=packs/_dist/bahamas-0.1.29/bahamas-0.1.29-1of1.tar
curl -s -D - -o /tmp/first -r 0-1023 $U                                   # 206 and access-control-allow-origin: *
curl -s -o /tmp/last -r 1489447936-1489448959 $U
cmp /tmp/first <(head -c 1024 $T) && cmp /tmp/last <(tail -c 1024 $T)
git cherry-pick release/bahamas-0.1.29 && cmp packs/_dist/packs.json src/gisnav/viewer/packs.json
# pre-push check of ~/setup/CLAUDE.md, then:
git push https://github.com/pr9r77kvmb-eng/gisnav.git main
curl -s https://pr9r77kvmb-eng.github.io/gisnav/packs.json | grep -o '"version": *"0.1.29"'
```
- If another pack is released first, run `release-index` again instead of using this `packs.json`.
- Add the CBERS line of docs/release-packs.md to the licence text of the release page.
- Back: revert the viewer commit and push. 0.1.28 stays in the release; its tree is in `data/work/bahamas/packs-prev/bahamas-0.1.28`.

## 3. How it was built
1. **Pictures:** six scenes of INPE's CBERS-4A, only the rows needed, 8.5 GB (limit 15), CC BY 4.0, no account. Addresses are in the `source.json` beside each scene, checksums in
   `scripts/oneoff/imagery_cbers_2026_12_27/raw-sha256.txt`. Nothing stayed out of reach.
2. **Dates corrected:** the order spoke of 8 and 13 March and 19 November. That is when INPE received the data. The scenes' own files give 7 and 12 March 2025 and 18 November 2020, about 16:00 UTC.
3. **Place:** each scene moved onto Sentinel-2. Error on windows the fit had not seen: Acklins 0.6 m, Exuma 0.9 m, Grand Bahama 1.5 and 1.6 m. In the Grand Bahama scenes the 2 m band also lies 50 m
   off the infrared band; each got its own place.
4. **Check by another route:** 52 places in the finished Acklins file against the Planet detail of today's map, which the fit did not use: 0.5 m off in the middle, 2.1 m at worst.
5. **Two dates:** 148 km² are clear on both days, 29 km² of that is drawn; there only what both show is kept.
6. **Is one day enough?** Of the dark patches one day shows and Sentinel-2 does not, the other day shows 97 % (451 of 467) and 94 % (391 of 418) too. By chance it would be 24 and 25 %. So at Acklins the
   new detail is bottom, not waves. This holds for the 31.5 km² where both days could be compared.

| km² | Water in the picture's box | Under a picture | Clear | Agrees with Sentinel-2, drawn |
|---|---|---|---|---|
| Acklins | 1,940 | 1,729 | 1,516 | **297** |
| Grand Bahama | 7,233 | 5,954 | 3,485 | 212, left out |
| Exuma bank | 6,065 | 4,996 | 4,049 | 843, left out |

A straight strip of 300 m by 23 km at Acklins has no infrared picture (a gap in INPE's file). Clouds cannot be checked there, so it stays as it was.

## 4. The spot check
Rules, seeds and every change with its time: `scripts/oneoff/imagery_cbers_2026_12_27/README.md`; all readings in `reads/` beside it.
- 40 spots of 200 m per area, drawn by seed (20261227 + 0, 1, 2) and committed before anyone looked. Readers judged alone, without the key.
- Reader A: Acklins 1 false and 2 unsure, Grand Bahama 9 and 5. Reader B: Acklins 2 and 2, Grand Bahama 10 and 1.
- **My first controls did not work.** They were to be places with cloud or waves, but the program had already filtered most of the trouble out; A noticed 4 of 10 and B 3. So, before Exuma was drawn, I
  replaced the readers and used nine spots that A and B had both called false.
- Reader C: Acklins 1 false and 1 unsure, **Exuma 3** and 1. Reader D: Acklins 2 and 2, **Exuma 4** and 0. Both caught all nine controls.
- Exuma missed by one or two spots. The rule said beforehand that a near miss fails and that nothing is repaired and drawn again.

## 5. Mayaguana: described, not mended
- **The straight seam** at 72.961° W is where two Sentinel-2 squares meet. Deep water is 15 grey levels on the west side and 34 on the east.
- **Cloud leftovers:** in 30 % of the deep water west of the seam and 18 % east of it.
- **The empty corner** lies outside the mapped water; of the 311 km² of water only 0.23 km² has no picture.
- **Why not now:** the passes we hold cover only about 8 by 5 km there. New passes would change the two big picture files, and every phone would fetch 419 MB again. (`mayaguana.py`)

## 6. Checks on the built pack
| Check | Result |
|---|---|
| Every file equal to its manifest, in the folder and in the tar | Pass, 802 of 802 |
| Against 0.1.28 | Pass: only the new layer and the style differ. The style also names one more land class (#1175), which the Bahamas do not have |
| Routing files | Pass: all 6 byte-equal |
| Size | 1.49 GB, was 1.48; limit 2 GB |
| Never feeds depths, coral marks or routing | Pass: `tests/test_cbers.py`, 11 tests, on the code and on the built pack |
| Imagery switch, order of the layers, credit to INPE and Copernicus | Pass, looked at |
| Five places at phone size, with and without | Three drawn at random: no change, slight, slight. Two with most detail: large gain (e), gain with wave grain (d). No page error |
| Full test suite, in three parts | 1,337 passed, 4 skipped, 4 expected failures, 1 failed: the known `test_all_water_bbox_skips_terrain` (a South Florida work file is missing) |
