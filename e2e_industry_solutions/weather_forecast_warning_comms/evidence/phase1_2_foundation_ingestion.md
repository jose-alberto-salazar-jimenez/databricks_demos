# Evidence - Phases 1 and 2: Foundation, ingestion and medallion pipeline

Phase 1 and the first ingestion test ran 2026-11-11 in the original workspace (since deleted);
everything was rebuilt and re-run in the current workspace on 2026-11-27. Identifiers omitted.

## Phase 1: Foundation

Catalogs `weather_forecast_warnings_comms` (prod) and `..._dev` (dev), each with `bronze`, `silver`,
`gold`. `bundle validate --strict` passes for `dev` and `prod`; `bundle deploy -t dev` created the
managed `bronze.landing` volume (jobs and pipeline were added in phase 2).

## Phase 2: Sources and limits

All sources answered HTTP 200 from serverless (GDACS: 204 when no events). Open-Meteo free tier
(terms and pricing pages): <10,000 calls/day, 5,000/hour, 600/min, 300,000/month, non-commercial,
CC-BY 4.0; more than 10 variables or 14 days per location count as extra calls.
GeoNames populated places: CR 5,901 | PA 13,267 | CO 35,945 | EC 11,458 | PE 47,493.
Multi-country GDACS events repeat across country files, so silver deduplicates by event id.

## Full-grid run (`daily_refresh`, run_date 2026-11-27): SUCCESS

`ingest_sources` 67.8 min (8,060 points, 8,060 calls, 81 batches, 34 GDACS events), then the
`medallion` pipeline 1.5 min. Grid v1 then; v2 below.

| Dataset | Rows | Check |
| --- | --- | --- |
| bronze `open_meteo_forecast_raw` | 8,110 | 8,060 + 50 from an earlier test |
| silver `weather_forecast_daily` | 104,780 | 8,060 x 13 days; 0 duplicate keys |
| bronze / silver ENSO | 922 / 921 | ONI lines minus header |
| bronze / silver GDACS events | 34 / 32 | multi-country events deduplicated |
| gold `location_weather_summary` | 8,060 | every grid cell present |

Silver keeps the latest ingest per cell, run_date and request_mode, and a re-run of a
`run_date` skips landed batches, so loads are idempotent. ENSO: El Nino, ONI +2.46.

| Country | Cells | Today max temp (C) | Max daily precip next 11d (mm) | Max wind (km/h) |
| --- | --- | --- | --- | --- |
| COL | 2,861 | 8.5 - 39.1 | 117 | 45 |
| CRI | 520 | 12.0 - 35.6 | 131 | 47 |
| ECU | 632 | 6.5 - 34.3 | 136 | 23 |
| PAN | 752 | 11.3 - 35.6 | 84 | 31 |
| PER | 3,295 | -10.4 - 37.7 | 161 | 40 |

## Expectations

`valid_coords` warned on 9 of 50 test rows: the first box (lon >= -85) cut off Nicoya (Costa Rica
reaches -85.86); the grid also reaches -91.6 (Galapagos) and 12.2N (San Andres). The box is now
lat -19..13, lon -92.5..-66. All other expectations: 0 warned, 0 dropped.

## Lake cells (grid v2)

Peru's -10.4 C came from Lake Titicaca cells (lake level, highs -8.7 to -11.7 C on all 13 days;
about -10 C from best_match, GFS and ICON vs 16 C from ECMWF IFS: the models' lake surface).
Fix: Natural Earth 10m lakes removed. Rebuild 8,060 -> 8,041 cells (19 water cells, other ids
unchanged); gold had 0 highs below 0 C. Merging the bronze SQL kept table and flow names, so
nothing was reprocessed. (Region since moved to Central America: grid v3, CHANGELOG 1.5.0.)
