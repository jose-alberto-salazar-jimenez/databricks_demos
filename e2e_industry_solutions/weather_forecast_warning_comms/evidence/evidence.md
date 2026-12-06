# Evidence

Measured results, dev target unless noted. Phases 1-3 ran first on a South American pilot
(8,041 cells); from 1.5.0 the region is Central America (5,233 cells, 192 towns).

## 1. Bundle and pipeline

* `bundle validate --strict` passes for dev and prod; a deploy creates the volume, job, pipeline,
  Lakebase and app; the job's `setup_access` task applies grants and the Genie space.
* Run 499734199804330 (run_date 2026-11-29): 4/4 tasks first try; 5,233 calls in 53 batches,
  61.9 min + pipeline 3.2 min; silver = cells x 13 days, 0 duplicate keys; 20 GDACS events.
* Idempotent: re-runs skip landed batches; silver keeps the latest ingest. The coordinate check was
  widened after 9 of 50 test rows warned; lake cells (highs near -10 C) were removed.

## 2. Warnings and advisories

| Guardrail step (pilot, 654 advisories) | Advisories with other numbers |
| --- | --- |
| First prompt | 79 (times of day, e.g. "11 a.m.") |
| Prompt forbids times, durations, dates, phone numbers | 5 |
| `numbers_ok` column + `numbers_from_forecast` expectation | 1, hidden by the app: 0 published |

* Pilot review (Piura, 116 mm, 6 texts): numbers match 6/6, actions fit each audience, no ENSO claim.
* Full run: 1,152 advisories (192 towns x 2 x 3), all `numbers_ok`, 0 model errors, fallback unused.
* Wind 60 -> 70 km/h (DECISIONS #14): Nicaraguan warned cells 106 -> 37, warned towns 9 -> 2.

## 3. Lakebase, app, Genie and access

* Snapshot synced tables online (endpoint 0.5-2 CU, scales to zero): summary 5,233 rows, advisories
  1,152; the Postgres table ids survive refreshes, so grants do too.
* App: map, days 1-3 flag and counters, outlook, advisory (only `numbers_ok`); OAuth per connection,
  bound SQL parameters; feedback landed in `app.citizen_feedback` (Limon, "As forecast", 5).
* Genie: 7 benchmarks return one row per town or country whatever the weather; 7/7, none for review.
* `setup_access` from scratch (dev, 2026-12-06): with the app's UC and Lakebase grants revoked and the
  Genie space deleted, run 803103022121126 restored all grants and created the space; rerun
  1012977942037318 updated the same space (same ids); benchmarks 7/7 (eval 01f1f18ae37c127684a718b6f9a8020c).
* Prod cost (Dec 1-4, list price): $17.06/day = app 13.68, Lakebase 1.38, LLM 0.90, ingestion 0.63,
  pipeline 0.40, sync 0.07.

## Known limits

* The GDACS outage fallback is tested with a simulated HTTP 400 only.
* Job schedule edits in the UI are written back into `resources/daily_refresh.job.yml`; check the diff.
