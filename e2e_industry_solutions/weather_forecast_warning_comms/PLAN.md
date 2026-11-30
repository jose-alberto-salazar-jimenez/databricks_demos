# Weather Forecast Warning Comms - Plan

Forecasts, extreme events and ENSO turned into local, multilingual, preventive advisories with
citizen feedback: a proof of concept on Databricks with public data only.

## 1. Customer problem

* Who: national meteorological and civil protection agencies (e.g. CNE Costa Rica, CONRED
  Guatemala) that must warn people before floods, landslides, heat and drought.
* Pain: generic one-language bulletins are ignored; no feedback on forecast accuracy; ENSO risk
  is not made local.
* Users: citizens, farmers, municipalities. KPIs: warning lead time, share of users served in
  their language and persona, citizen-reported accuracy, feedback per event.

## 2. Pilot region

Guatemala, Belize, El Salvador, Honduras, Nicaragua, Costa Rica, Panama: El Nino dries the
Pacific-side Dry Corridor and wets parts of the Caribbean side. 5,233 land cells at 10 km,
192 towns (capitals and places of 30,000+), Spanish and English.

## 3. Scope by Databricks capability

| Capability | Deliverable |
| --- | --- |
| Lakeflow | `daily_refresh` job: landing notebook -> SDP bronze/silver/gold with expectations -> Lakebase sync |
| Unity Catalog | Catalog per environment, comments, lineage, `domain`/`license` tags, gold-only grant for the app |
| GenAI | Rule-based flags in gold + `ai_query` advisories (2 languages x 3 personas), numbers guardrail |
| Lakebase | Synced summary and advisories; `citizen_feedback` written by the app |
| Genie Agent | Analyst space over gold: instructions, joins, filters, benchmarks (`src/genie_space.yml`) |
| App | Phone-style Dash app: country map, days 1-3 flag and counters, days 4-7 outlook, advisory, feedback |

## 4. Warnings and advisories

* Per cell: days 1-3 warnings and a less certain days 4-7 outlook for rain >= 50 mm/day, apparent
  temperature >= 41 C and gusts >= 70 km/h (DECISIONS #14).
* Per town, language and persona, daily: an LLM advisory from gold values only; `numbers_ok`
  rejects any other number and the app shows only passing rows.

## 5. Roadmap

| Item | Why not in the PoC |
| --- | --- |
| Trained 72h risk model + serving | Needs labelled history (reanalysis backfill, feedback) |
| Feedback to bronze, forecast skill metrics | Needs feedback volume; the write path exists |
| User profiles, map tiles, SMS channels | UX scale-out |
| Prod in its own workspace, deployed by a service principal | The demo runs in one workspace |
| Decide: Genie space as a bundle resource (`bundle generate genie-space`, bind dev and prod) | Definition is ~10.5k chars of JSON with 21 catalog literals: over the 9k/file limit; check per-target catalog substitution |
| Decide: Lakebase table grants for the app in code (`src/governance.sql` section) | Bundles create roles (`postgres_roles`) but not table GRANTs; applied by hand per environment |

Results: evidence/evidence.md. Design: ARCHITECTURE.md, DECISIONS.md.
