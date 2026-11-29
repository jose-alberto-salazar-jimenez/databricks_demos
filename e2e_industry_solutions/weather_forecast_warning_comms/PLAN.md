# Weather Forecast Warning Comms - PoC Plan

Proof of concept of what a civil protection agency would buy: weather forecasts, extreme events
and ENSO turned into location-specific, multilingual, preventive advisories, with citizen
feedback. Every FE Bar stage is built end to end at its smallest working size; the full product
is the roadmap (section 7). Public data only, no secrets, evidence readable as text.

Status: phases 1-3 built in dev (ingestion, medallion pipeline, risk flags + advisories); see CHANGELOG.md.

## 1. Customer problem (industry framing)

* Industry: Public sector - national meteorological / civil protection agencies.
* Customer persona: a civil protection agency (e.g. Costa Rica CNE, Guatemala CONRED,
  Panama SINAPROC) that must warn citizens and farmers before floods, landslides,
  heatwaves and droughts, and today sends generic, one-language bulletins.
* Pain: generic warnings are ignored; no feedback on whether forecasts matched what people
  experienced; ENSO-driven seasonal risk is not translated into local action.
* KPIs: warning lead time, % users served in their language/user type, citizen-reported
  forecast accuracy, feedback volume per event.
* User types: citizens, farmers, municipalities.

## 2. Pilot region

Central America: Guatemala, Belize, El Salvador, Honduras, Nicaragua, Costa Rica, Panama.
El Nino brings drought to the Pacific-side Dry Corridor (GT, SV, HN, NI) and rain to parts of
the Caribbean side; hurricanes and floods hit both coasts.
Languages: Spanish, English (extensible).

Coverage (decided): land grid + towns.
* Grid: 10 km, land only, lakes excluded: 5,233 cells (measured; DECISIONS.md #4 and #11).
* Towns: 192 GeoNames places (CC-BY): national/department/province capitals and towns >= 30,000,
  each mapped to its nearest grid cell.
* Budget: fits Open-Meteo's free tier at 1 call/point; limits and horizon in ARCHITECTURE.md
  section 8, backfills in DECISIONS.md #12.

## 3. PoC scope by FE Bar stage

| Stage | PoC deliverable | Status |
| --- | --- | --- |
| Lakeflow | `daily_refresh` job: landing notebook (Open-Meteo, NOAA ONI, GDACS, reference data) -> SDP pipeline bronze/silver/gold with expectations | Built, full grid |
| Unity Catalog | Dev/prod catalogs, table comments, lineage; add `domain`/`pii` tags and a gold-only grant for the app service principal | Built; tags and grant to add |
| GenAI | Rule-based risk flags in gold + `gold.advisories` from `ai_query` (2 languages x 3 user types) | Built |
| Lakebase | Synced tables from the gold summary and advisories; `citizen_feedback` table written by the app | Built |
| Genie Agent | Space over the gold tables for agency analysts, with instructions and sample questions | To build |
| App | One-page Dash app: pick a town, see 13 days, risk flags, ENSO and the advisory; send feedback | Built |

## 4. Risk flags and advisories (GenAI)

* Flags per cell in `gold.location_weather_summary`: warnings for days 1-3 and an outlook for days
  4-7 (less certain): heavy rain, heat, strong wind (rain >= 50 mm/day, apparent max >= 41 C, gusts >= 60 km/h; 35 C flagged most lowlands).
* Advisories for the 192 main towns (`silver.dim_town`), flagged or not, in ES/EN for citizens,
  farmers and municipalities; rebuilt once a day (DECISIONS #7). Flagged cells without a town: roadmap.
* Model: `databricks-qwen3-next-80b-a3b-instruct`, fallback `databricks-gpt-oss-20b` (DECISIONS #6).
* Guardrails: prompts get values from gold only; no invented numbers or causes (the smoke test
  attributed rain to La Nina). `numbers_ok` flags any other number; the app shows only passing rows.

## 5. App, Lakebase and Genie

* The app reads Lakebase only (synced tables) and writes feedback: location, date, observed
  condition, forecast rating 1-5, comment. Auth: app service principal, OAuth to Lakebase.
* Genie sample questions: "Which towns have heavy-rain flags in the next 3 days in Guatemala?",
  "Where does El Nino add drought risk?". Separate from the app.

## 6. Evidence plan

Pipeline and job run summaries (done), advisory samples (2 languages x 3 user types), Lakebase
feedback round trip, Genie Q&A samples, app walkthrough; one text file per phase in `evidence/`.

## 7. Out of scope for the PoC (roadmap)

| Item | Why deferred |
| --- | --- |
| Trained 72h risk model + serving endpoint | Needs labelled history: ERA5 backfill (commit 7a9aad3) and citizen feedback |
| Feedback sync to bronze, forecast skill metrics | Needs feedback volume; the PoC shows the write path |
| User profiles, map picker, SMS channels | UX scale-out; town search covers the demo |
| Prod deployment by a service principal | Demo runs in one workspace (DECISIONS #14) |

## 8. Phases

| # | Phase | Done when |
| --- | --- | --- |
| 1 | Foundation (done) | `bundle validate` passes |
| 2 | Ingestion + SDP medallion (done) | Gold populated for all 5 countries |
| 3 | Risk flags + advisories (done) | Advisories in ES/EN for 3 user types, sample reviewed |
| 4 | Lakebase + app | Feedback sent from the app lands in Lakebase for a chosen town |
| 5 | Genie + governance | Genie answers the sample questions; tags and grant applied |
| 6 | Evidence, deck, push | Scorer limits met (30 files, 9k chars/file, 90k total), no secrets |

## 9. Open items

* Size budget for phases 4-5: at most 6 new files and about 12k chars (scorer: 30 files, 90k).
* Confirm Open-Meteo free-tier terms (non-commercial) fit the demo use.

Decisions and trade-offs: DECISIONS.md. Architecture and data model: ARCHITECTURE.md.
