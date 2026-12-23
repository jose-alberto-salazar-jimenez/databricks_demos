# Unity Catalog Fine-Grained Governance: Demo Script (30 min)

**Audience:** platform, data governance and security teams. \
**Session:** Unity Catalog (UC) fine-grained controls: [governed tags](https://docs.databricks.com/aws/en/admin/governed-tags/manage-governed-tags/), [Data Classification](https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-classification/), [ABAC](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/index/), [RLS / CLM](https://docs.databricks.com/aws/en/data-governance/unity-catalog/filters-and-masks/index/), PII handling for sensitive data. \
**Companion notebook:** [`notebooks/01_uc_governance_demo_setup`](../notebooks/01_uc_governance_demo_setup.py) rebuilds everything shown here (data, tags, UDFs, policies, views). All data is synthetic.

Every step below shows the **UI path** and the **SQL equivalent**, so the audience can choose either. The UI policy editor also has a **Show code** button that generates the SQL. \
**Doc links** point to the official Databricks documentation (AWS paths). For Azure or GCP, replace `/aws/` with `/azure/` or `/gcp/` in the URL. A full list is in [References](#references) at the end.

**Naming:** this script uses the notebook defaults: catalog `uc_governance_demo`, governed tag prefix `demo_`, group prefix `demo_`. If you change the widgets, adjust the names below accordingly.

---

## Demo environment at a glance

**Catalog:** `uc_governance_demo`, with schemas `sales`, `finance`, `hr`, `governance`.  \
**Governed tag prefix:** `demo_` ([governed tags](https://docs.databricks.com/aws/en/admin/governed-tags/manage-governed-tags/) are account-wide; the prefix avoids clashing with existing tags. In a clean account the prefix can be dropped).

**Personas (account groups)**

| Group | Regions | PII | Financial / compensation columns |
| --- | --- | --- | --- |
| `demo_platform_admins` | All | Clear | Clear |
| `demo_sales_amer` | AMER only | Masked | Clear on Sales tables, masked on Finance / HR |
| `demo_finance_emea` | EMEA only | Clear | Clear |
| `demo_data_eng` | All | Masked | Masked |
| Anyone else | None | Masked | Masked |

**HR manager-to-team scenario:** `hr.performance_reviews` is filtered by team via the mapping table `governance.team_managers`. Team `T01` is mapped to the presenter (the `demo_manager_email` widget, default: the user running the notebook).

---

## Before the demo (checklist)

* [ ] Create the 4 **[account groups](https://docs.databricks.com/aws/en/admin/users-groups/groups/)** (Account Console > User management > Groups). The policies use [`is_account_group_member()`](https://docs.databricks.com/aws/en/sql/language-manual/functions/is_account_group_member/), so workspace-local groups do not work.
* [ ] Run the companion notebook top to bottom on serverless, while in `demo_platform_admins`.
* [ ] **At least 24 hours before:** enable [Data Classification](https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-classification/) on the catalog (Catalog Explorer > `uc_governance_demo` > Details > Data Classification > Enable) so results are ready to show.
* [ ] Open browser tabs: Catalog Explorer on the catalog, Govern > Governed tags, the catalog **Policies** tab, the companion notebook (persona check cell, Step 11), a SQL editor.
* [ ] Test switching personas: Settings > Identity and access > Groups > group > add / remove yourself. Changes can take about a minute.
* [ ] Optional: have a second browser profile logged in as a test user in `demo_sales_amer` for a true side-by-side.

---

## Timeline

| Time | Section | Main surface |
| --- | --- | --- |
| 0:00 - 0:03 | 1. Framing and persona matrix | Slide / this doc |
| 0:03 - 0:07 | 2. UC access control recap | Catalog Explorer, SQL |
| 0:07 - 0:11 | 3. Data Classification | Catalog Explorer |
| 0:11 - 0:15 | 4. Governed tags | Govern page, SQL |
| 0:15 - 0:24 | 5. ABAC policies (row filters + column masks) live | Policies tab, notebook |
| 0:24 - 0:27 | 6. HR: team-scoped access, de-identified views, classic RLS / CLM | Notebook, SQL |
| 0:27 - 0:30 | 7. Monitoring, audit, and next steps | SQL, wrap-up |

---

## 1. Framing (0:00 - 0:03)

**Talk track**
* "A common question is: how do we restrict managers to performance data for their own teams only? The short answer is ABAC with governed tags. Today we build the building blocks and apply them to an HR example."
* "Two layers: **[privileges](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/permissions-concepts/)** decide whether you can reach a table. **[ABAC policies](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/index/)** decide which rows (*row filtering*) and which values (*column masking*) you see, driven by **tags** instead of per-table code."
* Show the persona matrix above. "Same tables, same dashboards, four different views of the data."

---

## 2. UC access control recap (0:03 - 0:07)

Docs: [Permissions model concepts](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/permissions-concepts/) · [Privileges reference](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference/) · [Workspace-catalog binding](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/workspace-catalog-binding/)

**UI**
1. Catalog > `uc_governance_demo` > **Permissions** tab. Show the grants on the catalog and on schema `hr`.
2. Point out the hierarchy: metastore > catalog > schema > table / view / function / volume. Privileges [inherit downward](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/permissions-concepts/).
3. Point out that `governance` (mapping table, UDFs) is only granted to platform admins.

**SQL**
```sql
GRANT USE CATALOG ON CATALOG uc_governance_demo TO `demo_sales_amer`;
GRANT USE SCHEMA, SELECT ON SCHEMA uc_governance_demo.sales TO `demo_sales_amer`;
GRANT ALL PRIVILEGES ON CATALOG uc_governance_demo TO `demo_platform_admins`;

SHOW GRANTS ON SCHEMA uc_governance_demo.hr;
```

**Key points**
* Grant to **groups**, never to individual users. Ownership of production objects goes to a group or service principal.
* [`BROWSE`](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference/) lets people discover data exists (and [request access](https://docs.databricks.com/aws/en/data-governance/unity-catalog/manage-privileges/access-requests/)) without reading it.
* [Workspace-catalog binding](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/workspace-catalog-binding/) can keep a prod catalog invisible from dev / UAT workspaces.
* Design choice to call out: in this demo Sales can query Finance and HR tables but sees masked values. A stricter alternative is to grant Sales only the `sales` schema.

---

## 3. Data Classification (0:07 - 0:11)

Docs: [Data Classification](https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-classification/) · [Governance Hub](https://docs.databricks.com/aws/en/admin/governance-hub/index/) · [INFORMATION_SCHEMA.COLUMN_TAGS](https://docs.databricks.com/aws/en/sql/language-manual/information-schema/column_tags/)

**UI**
1. Catalog > `uc_governance_demo` > **Details** tab > **Data Classification**. Show it is enabled (requires owner or `MANAGE` on the catalog; runs on serverless).
2. Open the classification **results** page: detected classes such as email address, name, phone number, US SSN, street address, bank number.
3. Show that you review detections first, then turn on **automatic tagging**, which applies `class.*` system governed tags (for example `class.email_address`, `class.us_ssn`) to the columns.
4. Mention the [Governance Hub](https://docs.databricks.com/aws/en/admin/governance-hub/index/) coverage views ([Data](https://docs.databricks.com/aws/en/admin/governance-hub/data/) and [Tags](https://docs.databricks.com/aws/en/admin/governance-hub/tags/) pages, Beta) for account / metastore admins.

**SQL (inspect results)**
```sql
SELECT schema_name, table_name, column_name, tag_name
FROM uc_governance_demo.information_schema.column_tags
WHERE tag_name LIKE 'class.%'
ORDER BY schema_name, table_name, column_name;
```

**Talk track**
* "Classification answers *where is my sensitive data*. It is incremental, so new tables in your bronze / silver / gold schemas get scanned automatically."
* "Because the output is governed tags, a policy written against `class.us_ssn` protects a brand-new table without anyone tagging it manually."
* "For HR, we pair system classes with our own business tags (compensation, performance, team) that no classifier can infer."

---

## 4. Governed tags (0:11 - 0:15)

Docs: [Create and manage governed tags](https://docs.databricks.com/aws/en/admin/governed-tags/manage-governed-tags/) · [Governed tag permissions](https://docs.databricks.com/aws/en/admin/governed-tags/manage-permissions/) · [SET TAG](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-set-tag/)

**UI: create a governed tag**
1. Catalog > **Govern** (top right) > Governed tags > **View all** > **Create governed tag**.
2. Key `demo_pii`, description, allowed values: name, email, phone, national_id, address, bank_account, free_text.
3. Open the tag's **Permissions**: [`ASSIGN`](https://docs.databricks.com/aws/en/admin/governed-tags/manage-permissions/) controls who may apply it. Assigning also needs `APPLY TAG` on the object.

**UI: assign tags**
1. Catalog > `hr` schema > Overview > Tags > add `demo_data_domain = hr` (inherited by every table in the schema during policy evaluation).
2. `hr.employees` > Columns > `national_id` > add tag `demo_pii = national_id`. Try typing a value not in the list to show it is rejected.

**SQL**
```sql
-- Create (DBSQL or DBR 18.1+)
CREATE GOVERNED TAG demo_pii
  DESCRIPTION 'Personally identifiable information type'
  VALUES ('name','email','phone','national_id','address','bank_account','free_text');

CREATE GOVERNED TAG demo_geo_region DESCRIPTION 'Column holding the region';  -- key-only

SHOW GOVERNED TAGS LIKE 'demo*';

-- Assign
ALTER SCHEMA uc_governance_demo.hr SET TAGS ('demo_data_domain' = 'hr');
ALTER TABLE uc_governance_demo.hr.performance_reviews
  SET TAGS ('demo_sensitivity' = 'restricted', 'demo_access_scope' = 'team');
SET TAG ON COLUMN uc_governance_demo.hr.employees.national_id demo_pii = national_id;
SET TAG ON COLUMN uc_governance_demo.hr.performance_reviews.team_id demo_team_scope;

-- Discover
SELECT schema_name, table_name, column_name, tag_name, tag_value
FROM uc_governance_demo.information_schema.column_tags
WHERE tag_name LIKE 'demo_%';
```

**Tag model used in the demo**

| Tag | Level | Values | Role |
| --- | --- | --- | --- |
| `demo_data_domain` | Schema | sales, finance, hr | Which mask applies |
| `demo_sensitivity` | Table | public, internal, confidential, restricted | Classification / discovery |
| `demo_access_scope` | Table | region, team | Which row filter applies |
| `demo_pii` | Column | name, email, phone, national_id, address, bank_account, free_text | PII mask |
| `demo_business_sensitive` | Column | financial, compensation, performance | Financial mask |
| `demo_geo_region` | Column | key-only | Row filter input |
| `demo_team_scope` | Column | key-only | Team filter input |

**Key point:** governed tags are the contract between data owners (who tag) and the governance team (who write policies). Free-form tags can't be used safely for access control because anyone can type any value.

---

## 5. ABAC policies live (0:15 - 0:24)

Docs: [ABAC overview](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/index/) · [Core concepts](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/core-concepts/) · [Create and manage policies](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/policies/) · [CREATE POLICY](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-policy/) · [Policy evaluation](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/policy-evaluation/) · [ABAC tutorial](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/tutorial/)

### 5a. The UDFs (1 min)
UDFs hold the logic; policies hold the targeting (who, which tables, which columns).

```sql
CREATE OR REPLACE FUNCTION uc_governance_demo.governance.rls_region(region STRING)
RETURNS BOOLEAN
RETURN is_account_group_member('demo_platform_admins')
    OR is_account_group_member('demo_data_eng')
    OR (is_account_group_member('demo_sales_amer') AND region = 'AMER')
    OR (is_account_group_member('demo_finance_emea') AND region = 'EMEA');

CREATE OR REPLACE FUNCTION uc_governance_demo.governance.mask_pii(value STRING)
RETURNS STRING
RETURN CASE
  WHEN value IS NULL THEN NULL
  WHEN value LIKE '%@%' THEN concat(left(value, 1), '***@', substring_index(value, '@', -1))
  WHEN length(value) <= 4 THEN '****'
  ELSE concat(repeat('*', length(value) - 4), right(value, 4))
END;

CREATE OR REPLACE FUNCTION uc_governance_demo.governance.mask_amount(value DECIMAL(18,2))
RETURNS DECIMAL(18,2)
RETURN CAST(NULL AS DECIMAL(18,2));
```

### 5b. Create a row filter policy in the UI (3 min)
Catalog > `uc_governance_demo` > **Policies** tab > **New policy**
1. Name `region_row_filter`, description.
2. Policy type: **Row filter**.
3. Applied to: `All account users`. Except for: `demo_platform_admins`, `demo_data_eng`. Scope: catalog, all schemas.
4. Condition: custom expression `has_tag_value('demo_access_scope', 'region')`.
5. Row filter function: `governance.rls_region`. Expand **Test function**, enter `EMEA`, run.
6. Map function parameters: Columns matching tag `demo_geo_region`.
7. Click **Show code** to show the generated SQL, then **Create policy**.

**SQL equivalent**
```sql
CREATE OR REPLACE POLICY region_row_filter
ON CATALOG uc_governance_demo
COMMENT 'Region-scoped rows'
ROW FILTER uc_governance_demo.governance.rls_region
TO `account users`
EXCEPT `demo_platform_admins`, `demo_data_eng`
FOR TABLES
WHEN has_tag_value('demo_access_scope', 'region')
MATCH COLUMNS has_tag('demo_geo_region') AS region_col
USING COLUMNS (region_col);
```

### 5c. Column mask policies (2 min, show SQL, policies already exist from the notebook)
```sql
-- PII: masked for everyone except admins and Finance EMEA
CREATE OR REPLACE POLICY pii_mask
ON CATALOG uc_governance_demo
COLUMN MASK uc_governance_demo.governance.mask_pii
TO `account users`
EXCEPT `demo_platform_admins`, `demo_finance_emea`
FOR TABLES
MATCH COLUMNS has_tag('demo_pii') AS pii_col
ON COLUMN pii_col;

-- Financials outside the Sales domain: masked for Sales AMER and Data Eng
CREATE OR REPLACE POLICY financials_mask_non_sales
ON CATALOG uc_governance_demo
COLUMN MASK uc_governance_demo.governance.mask_amount
TO `account users`
EXCEPT `demo_platform_admins`, `demo_finance_emea`
FOR TABLES
WHEN NOT has_tag_value('demo_data_domain', 'sales')
MATCH COLUMNS has_tag('demo_business_sensitive') AS amount_col
ON COLUMN amount_col;

-- Financials inside the Sales domain: Sales AMER is also exempt
CREATE OR REPLACE POLICY financials_mask_sales
ON CATALOG uc_governance_demo
COLUMN MASK uc_governance_demo.governance.mask_amount
TO `account users`
EXCEPT `demo_platform_admins`, `demo_finance_emea`, `demo_sales_amer`
FOR TABLES
WHEN has_tag_value('demo_data_domain', 'sales')
MATCH COLUMNS has_tag('demo_business_sensitive') AS amount_col
ON COLUMN amount_col;
```

**Talk track**
* "Five policies at catalog level cover every table, current and future. A new silver table tagged `demo_pii` is protected the moment it is tagged, with no code change."
* "Policies are written **default-deny**: they target all account users and exempt only the trusted groups."
* "Conditions are disjoint on purpose: a user can't receive two row filters on the same table, or two masks on the same column." See [policy evaluation](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/policy-evaluation/).

### 5d. Persona switch (3 min): the moment that sells it
Notebook Step 11 (persona check cell), or run in the SQL editor:
```sql
SELECT region, count(*) FROM uc_governance_demo.sales.orders GROUP BY region;
SELECT customer_name, contact_email, region FROM uc_governance_demo.sales.customers LIMIT 5;
SELECT full_name, national_id, region, base_salary FROM uc_governance_demo.hr.employees LIMIT 5;
```

| Step | Membership | What to point out |
| --- | --- | --- |
| 1 | `demo_platform_admins` | 3 regions, everything clear |
| 2 | `demo_sales_amer` only | Only AMER; names / emails masked; order amounts visible; salary NULL |
| 3 | `demo_finance_emea` only | Only EMEA; everything clear |
| 4 | `demo_data_eng` only | All regions; PII masked and amounts NULL, enough to build and debug pipelines |

Switch: Settings > Identity and access > Groups > group > Members > add / remove yourself. Return to admins at the end.

---

## 6. HR focus (0:24 - 0:27)

### 6a. Manager-to-team access
```sql
-- Mapping table (in production, synced from the HR system)
SELECT * FROM uc_governance_demo.governance.team_managers;

CREATE OR REPLACE FUNCTION uc_governance_demo.governance.rls_team(p_team_id STRING, p_region STRING)
RETURNS BOOLEAN
RETURN is_account_group_member('demo_platform_admins')
    OR is_account_group_member('demo_data_eng')
    OR (is_account_group_member('demo_finance_emea') AND p_region = 'EMEA')
    OR EXISTS (SELECT 1 FROM uc_governance_demo.governance.team_managers m
               WHERE m.team_id = p_team_id AND lower(m.manager_email) = lower(current_user()));

CREATE OR REPLACE POLICY team_row_filter
ON CATALOG uc_governance_demo
ROW FILTER uc_governance_demo.governance.rls_team
TO `account users`
EXCEPT `demo_platform_admins`, `demo_data_eng`
FOR TABLES
WHEN has_tag_value('demo_access_scope', 'team')
MATCH COLUMNS has_tag('demo_team_scope') AS team_col, has_tag('demo_geo_region') AS region_col
USING COLUMNS (team_col, region_col);
```
Demo: remove yourself from all groups, then query `hr.performance_reviews`. You see only team `T01` (50 rows), with comments masked and bonus NULL.

**Talk track**
* "Managers don't need a group per team. One mapping table plus one policy, and the same pattern works for every HR dashboard tagged `access_scope = team`."
* "It works through AI/BI dashboards and Databricks Apps as long as the query runs as the viewer (dashboards published with [individual data permissions](https://docs.databricks.com/aws/en/dashboards/share/share/), apps using [on-behalf-of-user authorization](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth/)). If they run as the owner or a service principal, everyone sees the owner's view."
* Option to explore: **[identity attributes](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/identity-attributes/)** (Beta), for example [`user_identity_attribute_values`](https://docs.databricks.com/aws/en/sql/language-manual/functions/user_identity_attribute_values/)`(session_user(), 'department')`, if manager or org attributes can be synced from the IdP. Needs serverless or DBR 19+.

### 6b. PII handling: de-identified views
```sql
CREATE OR REPLACE VIEW uc_governance_demo.hr.v_performance_deidentified AS
SELECT sha2(concat('demo-salt-2026', r.employee_id), 256) AS employee_key,
       r.team_id, r.region, e.department, e.job_level, year(e.hire_date) AS hire_year,
       r.review_period, r.rating, r.goals_met_pct
FROM uc_governance_demo.hr.performance_reviews r
JOIN uc_governance_demo.hr.employees e USING (employee_id);

CREATE OR REPLACE VIEW uc_governance_demo.hr.v_team_performance_summary AS
SELECT team_id, region, review_period, count(*) AS reviews, round(avg(rating), 2) AS avg_rating
FROM uc_governance_demo.hr.performance_reviews
GROUP BY team_id, region, review_period
HAVING count(*) >= 5;   -- small-cell suppression
```
* Salted hash keeps joins possible without exposing the employee id. In production keep the salt out of the view text (secret or restricted table).
* Base-table policies still apply through the view. For views that embed the access logic themselves, see [dynamic views](https://docs.databricks.com/aws/en/views/dynamic/).

### 6c. Classic table-level RLS / CLM (contrast, 1 min)
Docs: [Manually apply row filters and column masks](https://docs.databricks.com/aws/en/data-governance/unity-catalog/filters-and-masks/manually-apply/) · [When to use ABAC vs table-level filters and masks](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/abac-vs-rls-cm/)
```sql
ALTER TABLE uc_governance_demo.sales.region_targets SET ROW FILTER uc_governance_demo.governance.rls_region ON (region);
ALTER TABLE uc_governance_demo.sales.region_targets ALTER COLUMN owner_email
  SET MASK uc_governance_demo.governance.mask_email_unless_privileged;
```
UI: table > Overview > Row filter / column mask. "Works, but it is one table at a time and the group logic lives in the UDF. ABAC scales the same idea through tags." Both can co-exist on a table, but only one distinct row filter (and one distinct mask per column) may resolve for a user; different functions make the query fail.

---

## 7. Monitoring, audit, next steps (0:27 - 0:30)

Docs: [Audit log system table](https://docs.databricks.com/aws/en/admin/system-tables/audit-logs/) · [Audit log reference (Unity Catalog events)](https://docs.databricks.com/aws/en/admin/account-settings/audit-logs/) · [ABAC requirements and limitations](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/requirements/)

```sql
SHOW EFFECTIVE POLICIES ON TABLE uc_governance_demo.hr.performance_reviews;
DESCRIBE POLICY pii_mask ON CATALOG uc_governance_demo;
SELECT * FROM uc_governance_demo.information_schema.abac_policy_definitions;

-- Who changed policies or tags
SELECT event_time, user_identity.email, action_name, request_params
FROM system.access.audit
WHERE service_name = 'unityCatalog'
  AND event_date >= current_date() - INTERVAL 7 DAYS
  AND (lower(action_name) LIKE '%policy%' OR lower(action_name) LIKE '%tag%')
ORDER BY event_time DESC;
```
UI: table > **Policies** tab shows effective policies; Govern page / [Governance Hub](https://docs.databricks.com/aws/en/admin/governance-hub/index/) for coverage.

**Operational notes to mention**
* Compute: serverless, or standard / dedicated compute on DBR 16.4+. Older runtimes can't read ABAC-secured tables. See [ABAC requirements](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/requirements/).
* ABAC **fails closed**: if a policy can't be enforced, the query errors instead of returning raw data.
* Pipelines / MV refreshes run as the pipeline owner: put ETL service principals in `EXCEPT` so bronze > silver > gold isn't written masked.
* Dropping a governed tag that a policy uses breaks queries in that scope. Drop policies first.
* Delta Sharing: ABAC-secured tables can only be shared if the share owner is exempt from the policy, and the provider's policies don't govern the recipient's access (recipients apply their own). See [OpenSharing and ABAC](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/opensharing/).

**Next steps (agree before closing)**
1. List the tables / dashboards in scope and the source of truth for any access mapping (for example manager-to-team).
2. Confirm how dashboards and Apps authenticate (viewer vs owner / service principal).
3. Agree the governed tag taxonomy (keys, values, owners, who gets `ASSIGN`).
4. Implement the tags and policies in a dev workspace on real tables, validate per persona, then promote to UAT / prod.

---

## Appendix: troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `PRINCIPAL_DOES_NOT_EXIST` on GRANT | One of the 4 account groups has not been created yet |
| Everyone sees no rows | User is not in an account group (workspace-local groups don't match `is_account_group_member`) or membership hasn't propagated |
| `UC_ABAC_MULTIPLE_ROW_FILTERS` | Two row-filter policies match the same table for one user; make `WHEN` conditions disjoint |
| `UC_ABAC_UNKNOWN_TAG_POLICY` | A governed tag used by a policy was deleted |
| Tag value rejected | Value is not in the governed tag's allowed list |
| Error on an older cluster | Runtime below 16.4; use serverless or upgrade |

---

## References

Official Databricks documentation (AWS paths; replace `/aws/` with `/azure/` or `/gcp/` for other clouds).

**Unity Catalog access control**
* [Unity Catalog setup guide](https://docs.databricks.com/aws/en/data-governance/unity-catalog/setup-uc/)
* [Permissions model concepts (securables, inheritance, ownership)](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/permissions-concepts/)
* [Privileges reference (incl. BROWSE)](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/privileges-reference/)
* [Access requests](https://docs.databricks.com/aws/en/data-governance/unity-catalog/manage-privileges/access-requests/)
* [Workspace-catalog binding](https://docs.databricks.com/aws/en/data-governance/unity-catalog/access-control/workspace-catalog-binding/)
* [Groups (account groups)](https://docs.databricks.com/aws/en/admin/users-groups/groups/)
* [is_account_group_member function](https://docs.databricks.com/aws/en/sql/language-manual/functions/is_account_group_member/)

**Classification and tags**
* [Data Classification](https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-classification/)
* [Create and manage governed tags](https://docs.databricks.com/aws/en/admin/governed-tags/manage-governed-tags/)
* [Manage permissions on governed tags](https://docs.databricks.com/aws/en/admin/governed-tags/manage-permissions/)
* [SET TAG](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-set-tag/)
* [INFORMATION_SCHEMA.COLUMN_TAGS](https://docs.databricks.com/aws/en/sql/language-manual/information-schema/column_tags/)
* [Governance Hub](https://docs.databricks.com/aws/en/admin/governance-hub/index/) ([Data](https://docs.databricks.com/aws/en/admin/governance-hub/data/), [Tags](https://docs.databricks.com/aws/en/admin/governance-hub/tags/))

**ABAC**
* [Attribute-based access control in Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/index/)
* [Core concepts](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/core-concepts/)
* [Create and manage row filter and column mask policies](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/policies/)
* [CREATE POLICY](https://docs.databricks.com/aws/en/sql/language-manual/sql-ref-syntax-ddl-create-policy/)
* [Policy evaluation and runtime behavior](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/policy-evaluation/)
* [Requirements, quotas, and limitations](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/requirements/)
* [ABAC tutorial](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/tutorial/)
* [Identity attributes (Beta)](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/identity-attributes/)
* [user_identity_attribute_values function](https://docs.databricks.com/aws/en/sql/language-manual/functions/user_identity_attribute_values/)
* [When to use ABAC vs table-level row filters and column masks](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/abac-vs-rls-cm/)
* [OpenSharing and ABAC](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/opensharing/)

**Row filters, masks, views**
* [Row filters and column masks](https://docs.databricks.com/aws/en/data-governance/unity-catalog/filters-and-masks/index/)
* [Manually apply row filters and column masks](https://docs.databricks.com/aws/en/data-governance/unity-catalog/filters-and-masks/manually-apply/)
* [Dynamic views](https://docs.databricks.com/aws/en/views/dynamic/)

**Consumption and audit**
* [Share a dashboard (shared vs individual data permissions)](https://docs.databricks.com/aws/en/dashboards/share/share/)
* [Databricks Apps authorization (on-behalf-of-user)](https://docs.databricks.com/aws/en/dev-tools/databricks-apps/auth/)
* [Audit log system table](https://docs.databricks.com/aws/en/admin/system-tables/audit-logs/)
* [Audit log reference](https://docs.databricks.com/aws/en/admin/account-settings/audit-logs/)
