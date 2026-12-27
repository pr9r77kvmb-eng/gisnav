# Bahamas 0.1.27: built, checked, and what to test

Date: 2026-12-27. Task #1153. Reader: the conductor (section 3), then the owner (sections 1, 2, 4). Work folder: `data/work/bahamas/release-0127`; the limits of the checks were written there before the pack existed (`PACK-CHECKS.md`).

## 1. New since 0.1.26
- **Depths:** the model now also learns from two outside depth sets. In 1-10 m of water 9 of 10 depths are within 0.60 m of the laser (0.84 m before). Bimini to Great Isaac, the water north of Little Bahama Bank and Cat Island are drawn for the first time.
- **1,415 small places held shallow** where the laser or another source contradicts our depths. The rim west of Cay Sal Bank is blank: our depths missed charted shoals there.
- **54,061 coral heads** marked in five areas, with 14 big ones south of 24.80 N by your order. Routes keep off them in shallow water, now with 1 ft more.
- **Yellow tint** on the north Exuma bank, where a US chart of 1882 marks heads our depths miss. Routes there show yellow dashes.
- **Tide** on the inner bank north-west of Andros: error 0.07 to 0.08 m, was 0.34 to 0.48 m.
- **155 lights, 27 beacons and buoys, 467 unverified rocks, deep contours.**
- **Whole trails, roads and tracks** light up when you search or tap them; the pack now carries their list.
- A short marine routing disclaimer in the route panel, and the TCarta sentence in the footer.

## 2. What you should test on the phone
1. Menu > Storage: update Bahamas to 0.1.27 (about 286 MB, only what changed). Then switch the phone to airplane mode.
2. Menu: switch on "Include inferred features". Go to 24.97 N 76.81 W: many orange dots, rings when you zoom in. Tap one: "Coral head, seen in a satellite picture ...".
3. Go to 24.440 N 76.948 W, the big head you know. It should carry a large ring.
4. Route, Water, 5 ft, Nassau to Highborne Cay: about 34 nm, yellow dashes near the end, the disclaimer in the panel.
5. Bimini: the lagoon behind North Bimini must be shallow or closed.
6. When the pack opens, the credits cover about half the screen. The first drag closes them. Does that bother you? (owner item)

### Your 1 ft at the coral heads
Before is the file and router of #1140. The files with the 14 heads but 0 ft extra give exactly the same routes, so all changes come from the feet.

| All cases found before are still found, none has more red | Before | **1 ft (built)** | 2 ft | 3 ft |
|---|---|---|---|---|
| Your 37 cases at 3, 4, 5 ft: found / red / length | 37 / 70.49 km / 2,164.7 km | **the same** | the same | the same |
| - marked heads crossed | 0 | **0** | 0 | 0 |
| 71 published and tracked lines: red / length | 113.48 / 2,629.8 km | **the same** | the same | the same |
| - heads crossed, least water over one | 15, 3.6 m | **15, 3.6 m** | 15, 3.6 m | 16, 3.6 m |
| 17 bank crossings: red / length | 12.02 / 1,095.64 km | **12.02 / 1,095.62 km** | 12.02 / 1,095.41 | 12.02 / 1,095.61 |
| - heads crossed, least water over one | 8, 5.3 m | **3, 5.3 m** | 7, 5.5 m | 2, 8.7 m |
| Four extra routes at 3 to 6 ft, 16 runs: length | 956.6 km | **957.1 km** | 957.3 km | 957.7 km |
| - heads crossed, least water over one | 67, 4.3 m | **50, 4.3 m** | 40, 4.3 m | 44, 4.3 m |

- 2 and 3 ft are for information only and are not built. More feet do not steadily mean fewer heads: the counts are small and jump, because a route that moves for one head can meet another in deeper water.
- **Nassau - Highborne at 5 ft: 1 ft changes almost nothing.** It crosses four heads instead of five, in 4.3, 5.5, 6.3 and 6.4 m of water, and is 3 m longer. All five lie on the line you drew yourself. On your own lines and in charted channels coral costs the router nothing (decision 0050, your order for the lagoon of east Andros), so neither 1 nor 3 ft moves the route there.
- The longest detour is 406 m, George Town to Salt Pond at 5 ft.
- **How it is built:** the bottom byte of the routing file had three free bits. They now hold the distance to the nearest marked head, so no other bottom is touched. The coarse first search, which only chooses the corridor, does not know heads from other coral.

## 3. Files and release commands (for the conductor)
| File in `/data/gisnav/packs/_dist/` | Bytes | sha256 |
|---|---|---|
| `bahamas-0.1.27/bahamas-0.1.27-1of1.tar` | 1,479,413,760 | `057760f6e5a5fb168060dc5d8348c1af86d95325294ca9da50aa447100589e1d` |
| `packs.json` | 291,033 | `99d38d3932e4269b3664f9cbbaa219f9c56e2df023e0b9c6bd08af21d7cacb93` |

The pack has 800 files, 1,478,436,004 bytes (0.1.26: 793 files, 1,546,055,584). It is smaller because the new depths are smoother and pack better; no layer is gone.

Order matters: the tar must be online before the last commit goes out, or phones are offered a file that is not there. That commit holds only `src/gisnav/viewer/packs.json`. pg-run puts it on the local main branch, which is harmless: phones see only what is pushed. Push all commits together, since the new pack needs the new viewer for the marks and the 1 ft.

```bash
cd /data/gisnav && sha256sum packs/_dist/bahamas-0.1.27/bahamas-0.1.27-1of1.tar packs/_dist/packs.json      # as in the table
gh release upload data-2026.12 packs/_dist/bahamas-0.1.27/bahamas-0.1.27-1of1.tar --repo pr9r77kvmb-eng/gisnav
gh release upload data-2026.12 packs/_dist/packs.json --clobber --repo pr9r77kvmb-eng/gisnav
U=https://gisnav-packs.pr9r77kvmb.workers.dev/data-2026.12/bahamas-0.1.27-1of1.tar; T=packs/_dist/bahamas-0.1.27/bahamas-0.1.27-1of1.tar
curl -s -D - -o /tmp/first -r 0-1023 $U                                   # 206 and access-control-allow-origin: *
curl -s -o /tmp/last -r 1479412736-1479413759 $U
cmp /tmp/first <(head -c 1024 $T) && cmp /tmp/last <(tail -c 1024 $T)
cmp packs/_dist/packs.json src/gisnav/viewer/packs.json                   # the last commit is on main
# pre-push check of ~/setup/CLAUDE.md, then:
git push https://github.com/pr9r77kvmb-eng/gisnav.git main
gh run list --repo pr9r77kvmb-eng/gisnav --limit 5                        # viewer-pages green
curl -s https://pr9r77kvmb-eng.github.io/gisnav/packs.json | grep -o '"version": *"0.1.27"'
```

The licence lines of the release page are in `docs/release-packs.md` (new ones: TCarta, Thomas, Geyman & Maloof, Pub. 110, MGCP, Franceschini). Add them to the release text. If something goes wrong after the push: revert the last commit and push; 0.1.26 is still in the release, and its tree is kept in `data/work/bahamas/packs-prev/bahamas-0.1.26`.

## 4. Checks on the built pack
| Check (limits fixed before the build) | Result |
|---|---|
| Every file present and equal to its manifest, in the folder and in the tar | Pass: 800 of 800, nothing extra |
| Depths equal the approved layer of #1120 | Pass: all 124,274 routing tiles and both drawn layers |
| Corrected places of #1111 and #1120 | Pass: none of the 1,415 places reads deeper than allowed; the 4 blanked places are blank |
| Blank tiles 17QPG, 17RPH, 17RPL | Pass: no satellite depth |
| Places the laser contradicts, for boats of 3 to 6 ft | Pass: none, of any size |
| Your 37 cases with the pack's own connectors | Pass: 37 found, 70.49 km red (0.1.26: 70.88), none more red |
| 71 lines, 17 crossings, 16 extra runs | Pass: all found as before the build. Against 0.1.26, 8 more routes are found, among them Cat Island and Bimini - Morgan's Bluff at 6 ft |
| Least water under the keel at a crossed marked head | Pass: 2.38 m (limit 2 m) |
| Marks, cards, legend, TCarta sentence, disclaimer on a phone-size screen | Pass: all shown, no page error |
| Size | Pass: 1.48 GB, limit 2 GiB |
| Full test suite | Pass by the rule set before (no failure but the named ones). On the final pack: 1,181 passed, 17 skipped, 1 failed, 1 expected failure (`test_least_shallow_route_takes_the_barred_channel`, marked so in the code). The failure is the known `test_all_water_bbox_skips_terrain`: a South Florida work file is missing. The hourly tide test passed on the first build and was not run twice (14 min). 13 route cases had been skipping silently since packs stopped carrying `features/marine.gpkg`; I pointed them at the working copy: 10 pass and 3 are expected failures, the same as on 0.1.26 |

A fresh checker who had not seen these results recounted everything with its own code and could not break the pack. It found all 54,061 marks one to one, the published soundings untouched, and the head distances right in 9.8 million cells. It checked the first build; the final one differs from it in one file, the coral layer, and there only in the header (below).

**One fault found and fixed:** the suite's first run failed on the coral layer, whose file header said zoom 3 while its tiles start at 10. I corrected the header, built and bundled again, and ran the file and depth checks, the viewer check and the suite again. All other 799 files and all coral tiles are identical, so the route and laser checks were not repeated.

**Channel lines from pictures:** the network that ships is 2,601 km, down from 3,195 km. The cause is the new depths alone: the box at Andros, traced again with the old depths, gave exactly the old 2,924 pieces. I did not check whether each lost piece was a real channel. The route cases show no loss.

Pictures: `/data/runner/reports/gisnav-0127/`, with `-0126` for the released pack.

## 5. Still open
- No test on a real iPhone yet; the pictures come from a phone-size browser.
- A marked head may be wrong: up to a quarter of the marks (decision 0064). Not every head is found.
- Coral costs the router nothing on your own lines and in charted channels (owner item).
- The credits cover half the screen at opening (owner item).
- Owner items 72, 74 and 75 are done but still listed as open: tasks may not edit the owner queue.
- **A trap for the next build from a fresh worktree:** new checkouts give the curated files a new date, and the routing step then silently takes the older depth file. I caught it by comparing the depths and rebuilt. A check in the code is still missing.

RELEASE READY: YES
