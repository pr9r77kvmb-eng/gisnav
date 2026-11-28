# Recreation.gov RIDB

Checked 2026-11-28.

- Endpoint: Keyless bulk export https://ridb.recreation.gov/downloads/RIDBFullExport_V1_CSV.zip (HTTP 200, 251,874,919 B, modified 2026-11-27). The REST API https://ridb.recreation.gov/api/v1 needs a key (not requested).
- Format: zip of CSVs, national
- Licence: US Government open data; check ridb.recreation.gov terms
- Key/account: bulk: no. API: yes (free key; owner would have to sign up; not done)
- Size: 252 MB (HEAD only, over the 50 MB cap); contents and columns not inspected
- Filtering: none; filter by lat/lon after download
- New edition: Last-Modified header
- Status: partial: URL verified by HEAD; contents unverified
