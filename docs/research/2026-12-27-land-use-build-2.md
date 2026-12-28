<!-- search: 2026-12-27 | normal | closures of land to people for wildlife, Greater Yellowstone: Yellowstone and Grand Teton own data, BLM Pinedale Cody Lander, Wyoming and Montana wildlife areas, forest orders; written rules per land manager | 65 closures with an outline and dates, 114 sources; Shoshone, Pinedale feedground outlines and the state lists of this winter not dry -->
# Whose land, may I enter, what is closed for wildlife today: build 2 of 3 (Greater Yellowstone 0.1.15)

Date: 2026-12-28. Task #1176. Reader: the owner; section 2 is for the conductor, who releases it. Decision: [0066](../decisions/0066-whose-land-and-what-is-closed-for-wildlife-today.md) (PROPOSED).

## 1. In plain words

**Tap any land in Greater Yellowstone and a card says whose it is, whether you may enter and camp, and what is closed for wildlife today.** Every line has its source and date. The phone works out "today" itself, without a network.

- **No public owner on record:** a fine hatch, and "Not recorded as public land. Treat as private: ask the owner before you enter."
- **BLM land:** one line says that a grazing lease does not let its holder shut you out, and that the neighbour's own land needs the neighbour's permission.
- **Forests, parks, state land, wildlife areas, the reservation:** entry, camping, days, fires, food and bears, dogs, horses, and whom to call.
- **Violet = closed to everyone today**, light violet = a limit such as "stay on the trail". Areas appear only on the days they are closed: 28 in mid-January, 2 in mid-October. A trail inside one says so on its own card.
- **Forest winter ranges** have no outline, as you decided: the card gives the dates and the phone number. The conservation district's zones are used nowhere.

**Found and repaired on the way:** build 1 had cut four roads out of the route network (Eagle Creek, Curtis Canyon, East Fork, Sunlight). They are back; nothing of that was released.

**What the card cannot tell you**
- **Fires:** never "yes". The map cannot know the order of the day, so it says ask.
- **Rules that end on 31 December 2026:** food storage in Shoshone and Custer Gallatin forests, Wind River Reservation, Wyoming state parks. **From 1 January the card says "ended, ask whether it was renewed"** until someone reads the new ones.
- **State wildlife areas:** the list for this winter was not out; the dates come from the areas' pages and last winter's lists.
- **Exact borders:** the record of public land is not a survey. Near an edge, ask the owner or the office; a fence is not always the border.

**Please test on the phone**
1. Menu > Storage: update Greater Yellowstone to 0.1.15 (56 MB).
2. North of Daniel, zoom 12: hatched ranches beside plain BLM land and state squares. Tap one of each. **Can you still read the map under the hatch?** I built the lighter of two strengths; both are in the first picture.
3. North of Moose: the Snake River bottom is violet. Tap it: "No entry today, on foot or on skis either. Opens 2 Apr."
4. Tap forest land east of Jackson: "Ask first: parts of this district are closed to everyone until 1 May", with the phone number below.
5. Menu: "Private land, wildlife closures" switches all of it off.

Pictures at iPhone size: `/data/runner/reports/gisnav-landuse/build-2/`; start with `1-the-hatch-light-and-strong.png`, `2-land-cards.png`, `3-closures.png`.

## 2. Files and release commands (for the conductor)
| File in `/data/gisnav/packs/_dist/` | Bytes | sha256 |
|---|---|---|
| `greater-yellowstone-0.1.15/greater-yellowstone-0.1.15-1of1.tar` | 1,036,544,000 | `0eae5d6033b05925db6456ce5ece39029d8954d232d012bfc0a054ee0221df0b` |
| `packs.json` | 291,127 | `ab898c483c1678bcc27191267d928b07a07ef10dbda80c493f119df7574bbc1f` |

The tar must be online before the last commit is pushed; that commit holds only `src/gisnav/viewer/packs.json`. In it only Greater Yellowstone changes against main; Bahamas stays at 0.1.29, which is live. **The viewer code changes too**, so the push must carry the whole branch, not the last commit alone.

```bash
cd /data/gisnav && sha256sum packs/_dist/greater-yellowstone-0.1.15/greater-yellowstone-0.1.15-1of1.tar packs/_dist/packs.json      # as in the table
gh release upload data-2026.12 packs/_dist/greater-yellowstone-0.1.15/greater-yellowstone-0.1.15-1of1.tar --repo pr9r77kvmb-eng/gisnav
gh release upload data-2026.12 packs/_dist/packs.json --clobber --repo pr9r77kvmb-eng/gisnav
U=https://gisnav-packs.pr9r77kvmb.workers.dev/data-2026.12/greater-yellowstone-0.1.15-1of1.tar; T=packs/_dist/greater-yellowstone-0.1.15/greater-yellowstone-0.1.15-1of1.tar
curl -s -D - -o /tmp/first -r 0-1023 $U                                   # 206 and access-control-allow-origin: *
curl -s -o /tmp/last -r 1036542976-1036543999 $U
cmp /tmp/first <(head -c 1024 $T) && cmp /tmp/last <(tail -c 1024 $T)
cmp packs/_dist/packs.json src/gisnav/viewer/packs.json                   # the last commit is on main
# pre-push check of ~/setup/CLAUDE.md, then:
git push https://github.com/pr9r77kvmb-eng/gisnav.git main
gh run list --repo pr9r77kvmb-eng/gisnav --limit 5                        # viewer-pages green
curl -s https://pr9r77kvmb-eng.github.io/gisnav/packs.json | grep -o '"version": *"0.1.15"'
```

- **Release page text:** add "Bureau of Indian Affairs" to the public-domain line, as in [release-packs.md](../release-packs.md).
- **If something goes wrong after the push:** revert the last commit and push. 0.1.14 is still in the release; its tree is in `data/work/greater-yellowstone/packs-prev/greater-yellowstone-0.1.14`, the pack list of before in `packs-prev/packs-dist-before-gy-0.1.15.json`. The new viewer works with 0.1.14.
- **If another pack is released first:** `cmp` above fails. Then put the new Greater Yellowstone entry into the pack list of that day.

## 3. Checks on the built pack
| Check | Result |
|---|---|
| Every file equal to its manifest, in the folder and in the tar | Pass: 785 of 785, nothing extra |
| Size against 0.1.14 | 1,035.6 MB against 1,031.0 MB. A phone fetches 8 files, 56 MB |
| Earlier layers of the land tiles against build 1c | Pass: none of the 374,543 drawn pieces missing; new are only land, closures and district lines |
| Search | Same index as build 1c. Against 0.1.14 it holds the roads as well (decision 0062) |
| Routes, 300 random pairs against 0.1.14 | Pass: 242 have a route in both; 237 the same, 4 within 1 %, 1 longer by 159 m, none lost |
| Places of the discovery note, section 2, tapped again | All answer; "white" land and the reservation, silent before, have a card |
| Every place has an owner or the hatch | Pass: 2,403 areas cover 46,815 of 46,822 km² |
| New viewer with the six packs as published | Pass: no page error; the switch and the new layers stay hidden in the other five |
| Full test suite, in parts | 1,401 passed, 1 failed: the known `test_all_water_bbox_skips_terrain` (a South Florida work file is missing; nothing to do with this pack). Three failures on the way: a missing night version of the hatch and ids that did not begin with their source (both mine, repaired), and `test_tiny_bbox_end_to_end_under_five_minutes` (the tool `osmium` was not on my path; passes with it). The full run came before the last corrections of texts and ids; after them the fast set and every test that reads this pack ran again |

## 4. Reading the rules against their orders
Fresh readers (opus) who had not seen my notes compared every row with its order or statute; I corrected every row they faulted before the final build.

| Reading | Rows | Right | Too permissive or incomplete | Wrong | Not in the source |
|---|---|---|---|---|---|
| A: forests, BLM | 154 | 121 | 23 | 9 | 1 |
| B: parks, states, reservation, closures | 193 | 163 | 21 | 7 | 2 |
| C: the rows changed after A and B | 137 | 118 | 15 | 4 | 0 |

- The heaviest errors: the Highway 14-16-20 camping ban west of Cody was not spelled out; a winter closure on foot was claimed for the Blackrock district, where there is none; the bear order was shown for Soda Springs, which it does not cover.
- The corrections after reading C (about 20 rows) were written from its replacement texts and checked by me and by the tests, **not by a fourth reader**.
- Rule for doubt: the stricter source counts and both are named; a park's written rule beats its map data.
- `tests/test_landrules.py` fails on a row without a link or an end date, on a distance for roadside parking, and on a gap in the coverage.

## 5. The search on closures
| Question | Topic pass (topics put to the web search) | Place pass (services and lists read) | Both: closure records kept (119) | Stopped because |
|---|---|---|---|---|
| Yellowstone, Grand Teton | 2; Yellowstone not done, its written rules were read in full | 3: both parks' written rules, the Park Service's data service (1,469 entries), the park's data store | 59 | Dry |
| BLM | 8 | 6: four map servers, all Wyoming limit maps, Federal Register | 17 | Dry for Cody, Lander, Montana, Idaho. Pinedale: no outlines of the feedgrounds found |
| State wildlife areas, Elk Refuge | 4 | 4: pages of all areas in the map, closure lists of 2025 and 2026, Montana's chart, the refuge | 24 | This winter's list is not out yet |
| Forests | 5 | 4: archived order lists of the four forests | 19 | Dry for Bridger-Teton and Caribou-Targhee, but their lists of autumn 2026 could not be seen. Shoshone: one order open |

Searched on 27 December 2026; wordings and queries: `data/work/greater-yellowstone/landuse-build2/closures/search.md`. Three outlines are drawn from an office's own map or text, because no data exists: Bald Ridge, East Fork, North Mormon Row.

**Out of reach** (www.fs.usda.gov refuses automated clients; you could open these):
- [Jardine Road fire ban](https://www.fs.usda.gov/r01/custergallatin/alerts/jardine-road-area-campfire-restrictions): stretch and end date
- [Shoshone pack goat order](https://www.fs.usda.gov/r02/shoshone/alerts/pack-goat-restrictions)
- Current order lists of [Bridger-Teton](https://www.fs.usda.gov/r04/bridger-teton/alerts) and [Caribou-Targhee](https://www.fs.usda.gov/r04/caribou-targhee/alerts)
- BLM plans of [Butte](https://eplanning.blm.gov/public_projects/lup/69645/91135/109913/rod.pdf) and [Lander](https://eplanning.blm.gov/public_projects/lup/18602/49179/53514/ROD_8-8-14.pdf)

## Not searched
County and town land around Jackson, land trusts, the rules of single campgrounds, hunting seasons, the reservation beyond its own fishing regulations, and the PDF maps inside the Yellowstone compendium.

## 6. For build 3 (the other USA packs)
Rules: `src/gisnav/config/landrules.yaml`; code: `src/gisnav/land/landrules.py`, `src/gisnav/viewer/landrules.js`; schema: `docs/land-schema.md`, "Land rules". A pack takes part once its region is in the file's `regions` list. Check scripts: `scripts/oneoff/landuse_b2_*`.

RELEASE READY: YES
