# Weather Forecast Warning Comms - PoC Plan

Proof of concept of what a civil protection agency would buy: weather forecasts, extreme events
and ENSO turned into location-specific, multilingual, preventive advisories, with citizen
feedback. Every FE Bar stage is built end to end at its smallest working size; the full product
is the roadmap (section 7). Public data only, no secrets, evidence readable as text.

Status: phases 1-5 built in dev (all six FE Bar stages); results in evidence/evidence.md.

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
* Budget: 1 call/point within Open-Meteo's free tier (ARCHITECTURE.md section 6).

## 3. PoC scope by FE Bar stage

| Stage | PoC deliverable | Status |
| --- | --- | --- |
| Lakeflow | `daily_refresh` job: landing notebook (Open-Meteo, NOAA ONI, GDACS, reference data) -> SDP pipeline bronze/silver/gold with expectations | Built, full grid |
| Unity Catalog | Dev/prod catalogs, table comments, lineage; `domain`/`license` tags and a gold-only grant for the app service principal | Built |
| GenAI | Rule-based risk flags in gold + `gold.advisories` from `ai_query` (2 languages x 3 user types) | Built |
| Lakebase | Synced tables from the gold summary and advisories; `citizen_feedback` table written by the app | Built |
| Genie Agent | Space over the gold tables for agency analysts, with instructions and sample questions | Built |
| App | One-page Dash app: pick a town, see 13 days, risk flags, ENSO and the advisory; send feedback | Built |

## 4. Risk flags and advisories (GenAI)

* Flags per cell in `gold.location_weather_summary`: warnings for days 1-3 and an outlook for days
  4-7 (less certain): heavy rain, heat, strong wind (rain >= 50 mm/day, apparent max >= 41 C, gusts >= 60 km/h; 35 C flagged most lowlands).
* Advisories for the 192 main towns (`silver.dim_town`), flagged or not, in ES/EN for citizens,
  farmers and municipalities; rebuilt once a day (DECISIONS #7). Flagged cells without a town: roadmap.
* Model: `system.ai.qwen3-next-80b-a3b-instruct`, fallback `system.ai.gpt-oss-20b` (DECISIONS #6).
* Guardrails: values from gold only; no invented numbers or causes. `numbers_ok` flags any other
  number; the app shows only passing rows.

## 5. App, Lakebase and Genie

* The app reads Lakebase only and writes feedback (town, date, observed condition, rating 1-5,
  comment) as its service principal with OAuth.
* Genie (analysts, separate from the app): config and benchmarks in `src/genie_space.yml`.

## 6. Evidence

One file, `evidence/evidence.md`: run summaries, advisory review, Lakebase round trip, Genie benchmarks.

## 7. Out of scope for the PoC (roadmap)

| Item | Why deferred |
| --- | --- |
| Trained 72h risk model + serving endpoint | Needs labelled history: ERA5 backfill (commit 7a9aad3) and citizen feedback |
| Feedback sync to bronze, forecast skill metrics | Needs feedback volume; the PoC shows the write path |
| User profiles, map tiles and picker, SMS | UX scale-out; country map + town search cover the demo |
| Prod deployment by a service principal | Demo runs in one workspace (DECISIONS #14) |

## 8. Phases

Done: 1 foundation, 2 ingestion + medallion, 3 flags + advisories, 4 Lakebase + app (feedback
round trip), 5 Genie + governance. Open: 6 evidence, deck, push within the scorer limits.

## 9. Open items

* Confirm Open-Meteo free-tier terms (non-commercial) fit the demo use.

Decisions and trade-offs: DECISIONS.md. Architecture and data model: ARCHITECTURE.md.
