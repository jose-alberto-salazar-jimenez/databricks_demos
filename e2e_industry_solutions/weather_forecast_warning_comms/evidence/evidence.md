# Evidence

Measured results per stage, dev target. Phases 1-3 ran on the first pilot region (Peru,
Ecuador, Colombia, Panama, Costa Rica, 8,041 cells); from 1.5.0 the region is Central America
(5,233 cells, 192 towns). Identifiers of the deleted first workspace are omitted.

## 1. Unity Catalog and bundle (phase 1)

* Catalogs `weather_forecast_warnings_comms` (prod) and `..._dev`, schemas bronze/silver/gold.
* `bundle validate --strict` passes for dev and prod; `bundle deploy -t dev` creates the managed
  `bronze.landing` volume, the `daily_refresh` job, the pipeline, Lakebase and the app.

## 2. Lakeflow: ingestion and medallion pipeline (phase 2)

* Full grid (2026-11-27): 8,060 calls, 81 batches, 67.8 min + pipeline 1.5 min; silver 104,780 rows
  = 8,060 x 13 days, 0 duplicate keys; ENSO 921 rows (El Nino, ONI +2.46); GDACS 34 -> 32 deduplicated.
* Idempotent: re-runs skip landed batches; silver keeps the latest ingest.
* `valid_coords` warned on 9 of 50 test rows (box too narrow); widened, then 0 warned / 0 dropped.
* Lake cells reported highs near -10 C (the models' lake surface): lakes removed, 0 highs below 0 C.
* Run 579620707769004 (2026-11-29): 4/4 tasks first try, 8,041 calls, silver 104,533 = 8,041 x 13.
  Central America test (BLZ, SLV): 440 calls, 3.5 min, all tasks green.
* Full Central America run 499734199804330 (scheduled, run_date 2026-11-29 local): 4/4 tasks first
  try; 5,233 calls in 53 batches, 61.9 min + pipeline 3.2 min; 20 GDACS events, no outage; each
  forecast starts on 2026-11-28 (local yesterday), so run dates follow the local day.

## 3. GenAI: risk flags and advisories (phase 3)

Flags (days 1-3): rain >= 50 mm/day, apparent heat >= 41 C (35 C flagged 2,212 of 2,861 Colombian
cells), gusts >= 60 km/h. 743 of 8,041 cells flagged. 654 advisories (109 towns x 2 languages x
3 user types) from `system.ai.qwen3-next-80b-a3b-instruct`: 0 errors, fallback unused.

| Guardrail step | Advisories with other numbers |
| --- | --- |
| First prompt | 79 of 654 (times of day, e.g. "11 a.m.") |
| Prompt forbids times, durations, dates, phone numbers | 5 |
| `numbers_ok` column + `numbers_from_forecast` expectation | 653 pass; the app hides the 1 failure |

Review (Piura, 116 mm, all 6 texts): numbers match inputs 6/6, actions fit each audience, no ENSO
causal claim; 2 farmer texts wrongly tie wind to mudslides.

7-day version (1.5.0): 390/390 pass `numbers_ok` and mention days 4-7, 56-80 words. Puntarenas
(es, citizen): heat warning at 41 C for days 1-3, outlook "sin condiciones activas", heat actions.

Full run: 1,152 advisories (192 towns x 2 x 3), all `numbers_ok`, 0 model errors. Wind threshold
raised 60 -> 70 km/h (DECISIONS #14): Nicaraguan warned cells 106 -> 37, warned towns 9 -> 2.

## 4. Lakebase and app (phase 4)

Project `wfwc-dev` (endpoint 0.5-2 CU, scales to zero). Snapshot synced tables, both online:

| Postgres table | Key | Rows (7 countries) |
| --- | --- | --- |
| `gold.location_weather_summary_synced` | `cell_id` | 5,233 |
| `gold.advisories_synced` | `town_id, language, user_type` | 1,152 (192 towns, all `numbers_ok`) |

* Job tasks `sync_summary` / `sync_advisories` after `medallion`: run 579620707769004 moved both
  tables from run_date 2026-11-27 to 2026-11-29; the Postgres table id was unchanged, so grants survive.
* App service principal owns schema `app`; SELECT on both synced tables, no INSERT (granted by hand).
* App `wfwc-app-dev` RUNNING: language, mode, country map, town, persona; days 1-3 flag + counters,
  days 4-7 outlook, advisory (only `numbers_ok`), feedback; OAuth per connection, bound SQL parameters.
* Feedback sent from the UI landed in `app.citizen_feedback`: id 1, Limon (CRI), run_date
  2026-11-27, "As forecast", rating 5, es, citizen.

## 5. Genie agent and governance (phase 5)

Genie space over `gold.advisories`, `gold.location_weather_summary`, `silver.dim_town`
(config in `src/genie_space.yml`): text instructions, 2 joins, 4 filters, 3 example SQLs, 4 sample
questions, value indexing on towns and hazards.

* Benchmarks, agent mode: run 1 6/7 (outlook matched exactly, missing combined hazards); after a
  hazard filter and an example query, 7/7, outlook matched with LIKE.
* Full 7-country data, 70 km/h (2026-11-30): 4 benchmarks only had answers when an event occurred
  (e.g. El Salvador wind: 0 rows at 70 km/h); rewritten to one row per town or country (24 NIC
  towns, 21 PAN towns, 7 countries, keeping zero counts). Run: 7/7, none for review.
* Sample answers matched independent SQL: 4 towns with extreme heat warnings (Puntarenas 41.1 C,
  La Palma, Tocumen, Union Choco); 19 cells with a days 4-7 heavy rain outlook (1 CRI, 18 PAN).
* Tags: `domain = weather_warnings` on schemas, `license = CC-BY-4.0` on gold tables and `dim_town`.
  `pii` is governed (NAME, EMAIL, ...) and no UC column holds personal data (feedback is in Lakebase).
* Grant: the app service principal has USE SCHEMA + SELECT on gold only.

## Known limits

* Lakebase grants and the Genie space are not in the bundle; prod needs them recreated.
* The GDACS outage fallback is tested with a simulated HTTP 400 only.
* Job schedule edits in the UI are written back into `resources/daily_refresh.job.yml`; check the diff.
