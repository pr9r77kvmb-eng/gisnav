# 0038 Google, Esri and Bing imagery: never a source or a check for the packs; the OpenStreetMap route (adds to 0022)
Status: ACCEPTED (owner, 2026-12-02)
Date: 2026-12-02

## Owner ruling (2026-12-02)
Accepted as proposed.

## Context
Owner, 2026-12-02: may Google Maps be used to validate, not train, the high-risk features the Bahamas pack infers
(creek and channel entrances, paths through reefs, wrecks in shallow water)? And how do Esri's and Bing's terms apply?
Phase 1 ruled out Esri, Google and Bing imagery because their terms forbid bulk caching (handoff-phase1); that rule
did not cover looking at their imagery to check a feature. Terms read on 2026-12-02:
- Google Maps terms (last modified 2026-01-27) and Google Earth terms (2025-06-04), section 2.4: no use of Google
  Maps "to create or augment any other mapping-related dataset", including "a mapping or navigation dataset", "for
  use in a service that is a substitute for, or a substantially similar service to, Google Maps". Section 1 licenses
  viewing. Google gives OpenStreetMap no tracing permission.
- Esri Master Agreement, revised 2026-08-14, section 3.3 b: Data may not be used "for the purpose of compiling,
  enhancing, verifying, supplementing, adding to, or deleting from" any compilation that is "published, furnished,
  or in any manner provided to a third party". Section 3.2 c: no scraping, downloading or storing Data.
- Microsoft Services Agreement, effective 2026-09-30, section 14.f.i: Bing materials are "for your noncommercial,
  personal use only"; using them "to build your own products" only "to the extent specifically authorized". The Bing
  Maps End User Terms (2021-11-01) forbid derivative works without written approval, and copying or caching.
- OpenStreetMap permissions, as the OSM wiki quotes them (wiki pages Esri, edited 2025-02-13, and Bing_Maps, edited
  2026-07-21): Esri lets users "trace features and validate edits" for OSM, the traced data then falling under the
  OSM licence; Bing granted "the right to trace from their aerial imagery for the purpose of contributing content to
  OpenStreetMap" (2010). Not checked at the source: Esri's item page renders only with JavaScript, and Microsoft's
  terms page now redirects to Azure Maps. The wiki gives 2028-06-30 as the end of Bing Maps.

The packs are published (GitHub Releases, 0014). A feature moved, kept or deleted because of what one of these
services showed is a dataset "augmented" (Google), "verified" or "deleted from" (Esri), or a product built from Bing
material (Microsoft).

## Decision
1. Google, Esri and Bing imagery (and their maps, Street View and similar) are never a source of, or a check on,
   anything in a pack: no feature is added, moved, kept or deleted because one of them showed it, and nothing from
   them is stored in data/, packs/ or the repository (screenshots included). Every high-risk feature rests on a free
   source recorded with it.
2. Free checks for the inferred features: ICESat-2 depths (0032) across channels and reef passages; Sentinel-2 over
   several dates for bars and cuts that move; the composite and OrbView-3 imagery (0033, 0036); NOAA ENC where it
   exists (Cay Sal, Bimini); OpenStreetMap; the owner's own GPS tracks recorded with the viewer, the strongest check.
3. The OpenStreetMap route: real features may be mapped by hand in an OSM editor with Esri or Bing imagery as the
   background, under those permissions: wrecks (`seamark:type=wreck`), rocks (`seamark:type=rock`), reefs
   (`natural=reef`), channel entrances and fairways. Each edit must stand as a true OSM edit on its own. They reach the
   pack through the Geofabrik extract under ODbL, as the Bahamas land layers already do. Never Google; never a script.
4. Outside the packs, the owner looking at any of these services to plan a passage is ordinary use of them and not
   governed by this record.

## Alternatives considered
- Use Google by eye to validate: a grey reading of "substantially similar service"; the dataset is published, and the
  gain over the free checks in 2 is not measured. Not chosen.
- Use Esri or Bing by eye to validate: Esri forbids "verifying" a published compilation in so many words; Microsoft
  allows personal, noncommercial use only. Not allowed.
- Licence a commercial chart or imagery source (Explorer Charts, Navionics): paid; against the free-only rule.

## Consequences
- The Bahamas build reads hazards only from NOAA ENC (src/gisnav/marine: WRECKS, OBSTRN, UWTROC). OSM wrecks, rocks
  and reefs are not read today, so decision 3 helps only after a build task: an OSM hazards source in the marine
  group, ENC first where both exist, with its own source entry and attribution.
- OSM mapping is manual and slow; it suits a short list of high-risk places, not the whole bank.
- Bing's permission ends with Bing Maps (2028-06-30, per the wiki); Esri's has no stated end.

## Weak points; what would change this
- The OSM permissions are read from the OSM wiki, not from Esri's or Microsoft's own pages.
- This is a reading of the terms, not legal advice. A written permission from Google, Esri or Microsoft for this use
  would change decision 1 for that service.

## Clarified (owner, 2026-12-23)
"I use Google Maps to provide feedback on specific GISnav features not for background data, so no rules were broken, but
there is no need to have any Google Maps data on repo." So: the owner's feedback and sketch lines may come on a Google
Maps screenshot and are the owner's knowledge (South Bight, 2026-12-07; the lines stay). The screenshots themselves are not
kept in the repository; the four were removed on 2026-12-23.
