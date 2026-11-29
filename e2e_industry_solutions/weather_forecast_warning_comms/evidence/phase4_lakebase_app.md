# Phase 4 evidence: Lakebase and citizen app

Dev target, 2026-11-28/29. Deployed with `bundle deploy -t dev` and `bundle run citizen_app -t dev`
(`resources/citizen_app.app.yml`). Values below were queried live on 2026-11-29.

## Lakebase

* Project `wfwc-dev`, branch `production`, endpoint `primary` (0.5-2 CU, scales to zero): ACTIVE.
* Snapshot synced tables, both `SYNCED_TABLE_ONLINE_NO_PENDING_UPDATE`:

| Postgres table | Unity Catalog source | Key | Rows |
| --- | --- | --- | --- |
| `gold.location_weather_summary_synced` | `gold.location_weather_summary` | `cell_id` | 1,707 |
| `gold.advisories_synced` | `gold.advisories` | `town_id, language, user_type` | 390 (65 towns, all `numbers_ok`) |

* Rows match gold for the countries landed so far (BLZ, CRI, PAN, SLV); the 7-country run is
  scheduled for 2026-11-29 18:30 Costa Rica time.
* Daily refresh: `sync_summary` and `sync_advisories` run after `medallion` (pipeline ids resolved
  at deploy). Run 579620707769004 moved both tables from run_date 2026-11-27 to 2026-11-29
  (8,041 and 654 rows, earlier grid). The Postgres table id did not change, so grants survive.
* App service principal: owns schema `app` (created by the app at startup); SELECT on both synced
  tables, no INSERT. Granted by hand: the sync reader role needs an ADMIN option we lack.

## App `wfwc-app-dev` (Dash)

* RUNNING at https://wfwc-app-dev-7474660386177988.aws.databricksapps.com.
* Filters: country -> town (filtered by country) -> language -> persona; country and town start empty.
* Shows warnings for days 1-3, outlook for days 4-7, a 13-day chart, ENSO, and the advisory (only
  `numbers_ok` rows; otherwise a "withheld" notice).
* Auth: service principal with a fresh OAuth token per connection; no secrets. SQL uses bound parameters.
* Callback test against Lakebase: countries Belize, Costa Rica, El Salvador, Panama; Puntarenas
  (es, citizen) shows "Active warnings, days 1-3: extreme heat | Outlook days 4-7: nothing notable"
  and 13 chart days.

## Feedback round trip (sent from the app UI by the owner)

| id | town | run_date | observed | rating | language | user type | created (UTC) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Limón | 2026-11-27 | As forecast | 5 | es | citizen | 2026-11-28 16:47 |

Stored in `app.citizen_feedback`, linked to cell `CRI_10km_9.99_-83.07`.

## Known limits

* Synced-table grants are manual, not in the bundle.
* `bundle validate` recommends one app per `.app.yml`; this file also holds the Lakebase resources.
* The GDACS fallback (`gdacs_unavailable` marker) is tested with a simulated HTTP 400 only.
