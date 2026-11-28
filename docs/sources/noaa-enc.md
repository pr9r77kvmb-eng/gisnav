# NOAA ENC (S-57)

Checked 2026-11-28.

- Endpoint: https://charts.noaa.gov/ENCs/<CELL>.zip (per cell, e.g. US5FL4CR.zip, HTTP 200 via CloudFront); state package https://charts.noaa.gov/ENCs/FL_ENCs.zip; catalog https://charts.noaa.gov/ENCs/ENCProdCat.xml
- Format: S-57 ENC (.000 base + updates) in zip; catalog is XML
- Licence: US Government work, public domain; chart use here is planning only
- Key/account: no
- Size: FL_ENCs.zip 64,218,707 B (HEAD only, over the 50 MB cap). Per cell 10-530 KB. SF box: 176 active cells, about 14 MB zipped (sum of zipfile_size in the catalog, estimated). GY: none.
- Filtering: per-cell download; catalog has coverage polygons (cov/panel/vertex) per cell, so select cells by bbox intersection
- New edition: ENCProdCat.xml per cell: edtn (edition), updn (update no.), uadt (update application date), isdt (issue date), zipfile_datetime_iso8601. Catalog regenerated daily (Last-Modified 2026-11-28 06:32Z, 10.5 MB).
- Status: verified-by-request (catalog parsed; zips HEAD-checked; cells not unzipped)

SF box intersection (panel bbox test, status Active; names shown without the leading 'US'; first character = usage band):
- Band 1 (1): 1GLBCF
- Band 2 (2): 2ATLMB 2GOACD
- Band 3 (8): 3FL1BD 3FL1BE 3FL1BF 3FL1BG 3FL1CD 3FL1CE 3FL1CF 3FL1CG
- Band 4 (55): 4FL1EP 4FL1EQ 4FL1ER 4FL1ES 4FL1ET 4FL1EU 4FL1EV 4FL1EW 4FL1EX 4FL1FP 4FL1FQ 4FL1FR 4FL1FS 4FL1FT 4FL1FU 4FL1FV 4FL1FW 4FL1FX 4FL1FY 4FL1FZ 4FL1GS 4FL1GT 4FL1GU 4FL1GV 4FL1GW 4FL1GX 4FL1GY 4FL1GZ 4FL1HS 4FL1HT 4FL1HU 4FL1HV 4FL1HW 4FL1HX 4FL1HY 4FL1HZ 4FL1IS 4FL1IT 4FL1IU 4FL1IV 4FL1JS 4FL1JT 4FL1JU 4FL1JV 4FL1KR 4FL1KS 4FL1KT 4FL2AI 4FL2AJ 4FL2BI 4FL2BJ 4FL2CI 4FL2CJ 4PP2Z0 4PQ1V0
- Band 5 (110): 5FL3DS 5FL3ES 5FL3ET 5FL3HO 5FL3IO 5FL4CO 5FL4CP 5FL4CQ 5FL4CR 5FL4CS 5FL4DB 5FL4DC 5FL4DD 5FL4DE 5FL4DO 5FL4DP 5FL4DQ 5FL4DR 5FL4DS 5FL4DT 5FL4DU 5FL4EB 5FL4EC 5FL4ED 5FL4EE 5FL4EO 5FL4EP 5FL4EQ 5FL4ER 5FL4ES 5FL4ET 5FL4EU 5FL4EV 5FL4EW 5FL4EX 5FL4EY 5FL4EZ 5FL4FB 5FL4FC 5FL4FD 5FL4FE 5FL4FS 5FL4FT 5FL4FU 5FL4FV 5FL4FW 5FL4FX 5FL4FY 5FL4FZ 5FL4GU 5FL4GV 5FL4GW 5FL4GX 5FL4HW 5FL5AA 5FL5AB 5FL5AC 5FL5BA 5FL5BB 5FL5BC 5FL5BD 5FL5BE 5FL5CD 5FL5CE 5FL5CF 5FL5CH 5FL5DG 5FL5DH 5FL5DI 5FL5EI 5FL5EJ 5FL5FJ 5FL5FK 5FL5GK 5FL5GL 5FL5HL 5FL5IL 5FL5IM 5FL5IN 5FL5JM 5FL5JN 5FL5KL 5FL5KM 5FL5KN 5FL5LM 5FL5LN 5FL5MM 5FL5MN 5FL5MO 5FL5RO 5FL5SN 5FL5UO 5FL5UP 5FL5VP 5FL5WP 5MIABA 5MIABB 5MIABC 5MIABD 5MIACB 5MIACC 5MIACD 5MIADB 5MIADC 5MIADD 5MIAEC 5PEFBA 5PEFBB 5PEFCA 5PEFCB

No band 6 cell intersects. Editions: band 5 edtn 1-6, band 4 up to 13 (4FL1JT). Per-cell edtn/updn/uadt/isdt come from the same catalog; the marine pipeline should record them in the manifest. The bbox test includes cells that only touch the box (4PP2Z0, 4PQ1V0 are Cay Sal Bank, Bahamas); 1GLBCF and the band-2 cells extend far beyond it.
