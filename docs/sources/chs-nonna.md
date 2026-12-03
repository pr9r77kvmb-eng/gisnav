# Canadian Hydrographic Service NONNA-10 / NONNA-100 bathymetry

Checked 2026-12-03 (Phase 5, decision 0040) from the open.canada.ca record and the CHS NONNA licence PDF. Nothing was
downloaded. NOT USED: held for the owner (licence conflicts below).

- Record: https://open.canada.ca/data/dataset/d3881c4c-650d-4070-bf9b-1e00aabf0a1d (record lists the Open Government
  Licence - Canada; a separate CHS NONNA Licence also governs use).
- Licence PDF: https://api-proxy.edh-cde.dfo-mpo.gc.ca/catalogue/records/d3881c4c-650d-4070-bf9b-1e00aabf0a1d/attachments/CHS_NONNA_LICENCE-LICENCE_NONNA_DU_SHC.pdf
  - Clause 7: a derived product must carry a prominent notice that it does not meet the Navigation Safety Regulations,
    2020 (a navigation disclaimer, against decision 0013).
  - Clause 2: the data may not be sold, licensed, leased, assigned or given to a third party (against public release
    assets, decision 0014).
- Access: portal https://data.chs-shc.ca/ (login page; whether an account is needed is unverified); WCS/WMS/WMTS at
  https://nonna-geoserver.data.chs-shc.ca/geoserver/ (GetCoverage untested).
- Format: 32-bit GeoTIFF, XYZ, CSAR, BAG. NONNA-10 cells 0.1 deg lat x 0.1-0.4 deg lon; NONNA-100 1 deg x 1-4 deg.
  Depths to chart datum (Canadian chart datum, not MLLW).
- Size for the Canadian waters in the salish-cascades box: not found (estimate under 100 MB for NONNA-100, a few
  hundred MB for NONNA-10; unverified).
- CHS S-57 ENCs are sold through the CHS Digital Data Portal: out under the free-only rule.
- Status: D.
