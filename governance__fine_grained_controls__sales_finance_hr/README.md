# Governance (Demo | Example): Fine-Grained Access Controls for Sales, Finance and HR Data

**Unity Catalog fine-grained controls - governed tags + ABAC row filters and column masks + classic RLS / CLM**

> **Features as of: 2026-Dec-23.** Built on Databricks with the product features, names and syntax available on this date: Unity Catalog governed tags, Data Classification, ABAC row filter and column mask policies (`CREATE POLICY`, serverless or DBR 16.4+), identity attributes (Beta), classic table-level row filters and column masks, `system.access.audit`. Later releases may change syntax, UI or product names.

A self-contained, 30-minute demo of Unity Catalog fine-grained access control: tag the data once with governed tags, then let
attribute-based access control (ABAC) policies filter rows and mask columns on every current and future table that carries the tags.
It includes an HR scenario where managers see only their own team's performance data.

> All data is synthetic: fictional company and employee names, `@example.com` emails, no personal data.

## The story in one paragraph

Sales, Finance and HR data live in one catalog. Instead of writing a row filter and a mask for every table, we classify columns with
governed tags (`pii`, `business_sensitive`, `geo_region`, `team_scope`) and write a handful of ABAC policies: regional personas see only
their region, PII is partially masked, financial and compensation measures are hidden (except for admins and Finance EMEA; Sales AMER
also sees sales figures), and managers see only their own team's performance reviews.
A classic table-level filter and mask on one table shows the "before", de-identified views show how analysts get safe data, and the audit
log shows who changed policies and tags.

## Repository layout

| Path | What it does |
| --- | --- |
| `docs/demo_script.md` | Presenter script: timeline, talk track, UI paths and SQL for each step, troubleshooting, doc links |
| `notebooks/01_uc_governance_demo_setup.py` | Builds the whole environment end to end: catalog, schemas, synthetic data, governed tags, tag assignments, UDFs, grants, ABAC policies, classic RLS / CLM, views, persona checks, audit queries, cleanup |

## Objects (defaults)

| Object | Default | Notes |
| --- | --- | --- |
| Catalog | `uc_governance_demo` | Schemas `sales`, `finance`, `hr`, `governance` |
| Tables | `sales.customers` (200), `sales.orders` (2,000), `sales.region_targets` (6), `finance.invoices` (2,000), `finance.cost_center_budget` (120), `hr.employees` (300), `hr.performance_reviews` (600), `governance.team_managers` (12) | Row counts checked on 2026-Dec-23 |
| Governed tags | `demo_data_domain`, `demo_sensitivity`, `demo_access_scope`, `demo_pii`, `demo_business_sensitive`, `demo_geo_region`, `demo_team_scope` | Account-wide; prefix set by the `tag_prefix` widget |
| Account groups | `demo_platform_admins`, `demo_sales_amer`, `demo_finance_emea`, `demo_data_eng` | Prefix set by the `group_prefix` widget |

## Prerequisites

* Unity Catalog-enabled workspace; serverless compute (or DBR 16.4+).
* `CREATE CATALOG` on the metastore, and permission to create / assign governed tags at the account level.
* The four **account** groups above, created in the Account Console before running the notebook. Add yourself to `demo_platform_admins`.

## Deploy (fresh workspace)

1. Clone this repo into a Git folder.
2. Create the four account groups.
3. Open `notebooks/01_uc_governance_demo_setup`, review the widgets (catalog name, managed location, tag prefix, group prefix, demo manager email), and run all cells.
4. Optional: enable Data Classification on the catalog at least 24 hours before presenting.
5. Follow `docs/demo_script.md`. Switch personas by adding / removing yourself from the groups and re-running the Step 11 persona check.
6. When finished, set `CONFIRM_CLEANUP = True` in the last cell to drop the policies, catalog and governed tags.

## Validation results (2026-Dec-23)

* Passed: catalog and schemas, synthetic data (row counts above), 7 governed tags, 27 column tag assignments, masking UDFs (e.g. `e***@example.com`, `*******6789`), classic row filter and column mask on `sales.region_targets`, de-identified views.
* Not yet validated: grants, ABAC policies, persona checks and audit queries (Steps 4, 8, 11, 12). They need the four account groups; without them the grants fail with `PRINCIPAL_DOES_NOT_EXIST`.

## Notes

* Governed tags are account-wide; keep a tag prefix if your account already has keys such as `pii` or `sensitivity`.
* Doc links use AWS paths; swap `/aws/` for `/azure/` or `/gcp/`.
* This is sample code for demonstration purposes, not a production governance design. Review policies, groups and grants before reusing them.
