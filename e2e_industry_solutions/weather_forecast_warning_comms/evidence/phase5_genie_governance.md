# Phase 5 evidence: Genie and governance

Dev catalog, 2026-11-29; data for BLZ, CRI, PAN, SLV (full 7-country run scheduled).

## Genie space "Weather warnings - Central America (dev)"

Created with the Genie API on Serverless Starter Warehouse: `gold.advisories`,
`gold.location_weather_summary`, `silver.dim_town`; prompt and debug columns hidden; instructions
(country codes, thresholds, days 1-3 warnings vs days 4-7 outlook, cell_id join, `numbers_ok` only,
no ENSO causal claims); 2 example SQLs; 4 sample questions. Each answer matched independent SQL:

| Question | Genie answer |
| --- | --- |
| Towns with an active warning, next 3 days | 4, all extreme heat: Puntarenas (41.1 C), La Palma, Tocumen, Unión Chocó |
| Cells per country by warning type (rain / heat / wind) | CRI 21 / 8 / 26, PAN 1 / 69 / 2, SLV 0 / 0 / 10, BLZ 0 |
| Where the days 4-7 outlook flags heavy rain | 19 cells (1 CRI, 18 PAN) |
| Approved Spanish farmer advisory, Puntarenas | 1 row, filtered on `numbers_ok` |

Issue: Genie's prose rewrote quoted values to 1 decimal ("41 °C" -> "41.0 °C"); tables are exact.

## Governance (`src/governance.sql`)

* Tags: `domain = weather_warnings` on bronze/silver/gold; `license = CC-BY-4.0` on both gold tables
  and `dim_town` (Open-Meteo, GeoNames attribution).
* `pii` is a governed tag (NAME, EMAIL, ...); no UC column holds personal data (feedback is in
  Lakebase), so nothing is tagged.
* App service principal: USE SCHEMA + SELECT on gold; no grants on bronze or silver.
