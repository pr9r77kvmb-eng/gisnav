# NOAA CO-OPS station metadata and tide predictions

Checked 2026-11-28.

- Endpoint: https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json?type=tidepredictions (details: stations/<id>.json)
- Format: JSON
- Licence: US Government, public domain
- Key/account: no
- Coverage: SF box: 229 tide-prediction stations (most subordinate); 5 stations in the default (no type) list. GY: none.
- Size: about 3,500 stations nationally, a few MB; filter client-side
- Filtering: type/state/id only; no bbox
- New edition: no versioning; re-fetch
- Status: verified-by-request

## Tide predictions (gisnav.tides, decision 0027 item 4)

Checked 2026-12-01.

- Endpoint: https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?product=predictions&interval=hilo&datum=MLLW&time_zone=gmt&units=metric&format=json&station=<id>&begin_date=YYYYMMDD&end_date=YYYYMMDD
- Request size: 1-2 years of hilo answer in 1-3 s; the gateway cuts at 10 s, so 5-year requests fail with 504 (9710441,
  TEC4623). gisnav requests one calendar year per station, each padded a day either side, and splits a refused year.
- Window dependence: hilo times differ by up to 3 min (heights by 1 mm) between a year and a month request for the same
  extreme (9710441, July 2029); 1- and 2-month requests agree exactly. The curve is flat there (1-minute values).
- Subordinate stations drop an extreme whose reference extreme lies outside the request window (TEC4629, 2029-01-01).
- Accuracy of cosine interpolation between extremes: max 0.015 m against 6-minute predictions at 9710441 over four
  months (27,600 values, 2026-12 to 2027-09).
- Cache: data/raw/noaa-coops/predictions/<station>/<begin>-<end>.json; 6-minute checks in check/.
- Status: verified-by-request
