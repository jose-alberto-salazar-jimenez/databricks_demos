# Databricks notebook source
# /// script
# [tool.databricks.environment]
# environment_version = "6"
# ///
# MAGIC %md
# MAGIC # Unity Catalog Fine-Grained Governance Demo (Setup Notebook)
# MAGIC
# MAGIC Recreates the full demo environment end to end: a catalog with domain schemas, synthetic Sales / Finance / HR data, governed tags, tag assignments, masking and row-filter UDFs, ABAC policies, a classic table-level row filter and column mask, and de-identified HR views. Run top to bottom on **serverless** (or standard compute DBR 16.4+). All data is synthetic.
# MAGIC
# MAGIC **Personas (account groups, default prefix `demo_`)**
# MAGIC
# MAGIC | Group | Regions visible | PII (names, emails, IDs, bank accounts, free text) | Financial / compensation columns |
# MAGIC | --- | --- | --- | --- |
# MAGIC | `demo_platform_admins` | All | Clear | Clear |
# MAGIC | `demo_sales_amer` | AMER only | Masked | Clear on Sales tables, masked on Finance / HR tables |
# MAGIC | `demo_finance_emea` | EMEA only | Clear | Clear |
# MAGIC | `demo_data_eng` | All | Masked | Masked |
# MAGIC
# MAGIC Anyone else (for example a plain account user) sees **no rows** in region-scoped tables and masked values everywhere: the policies are written default-deny.
# MAGIC
# MAGIC **HR manager-to-team scenario:** `hr.performance_reviews` is filtered by team. A user listed in `governance.team_managers` only sees reviews for their own team(s).

# COMMAND ----------

# DBTITLE 1,Prerequisites
# MAGIC %md
# MAGIC ## 0. Prerequisites
# MAGIC
# MAGIC * **Compute:** serverless notebook compute (recommended), or standard / dedicated compute on DBR 16.4+ (ABAC-secured tables can't be read from older runtimes).
# MAGIC * **Privileges for the person running this notebook:**
# MAGIC   * `CREATE CATALOG` on the metastore (or an existing catalog you own).
# MAGIC   * Permission to create governed tags at the account level (account admin, or `CREATE` / `MANAGE` on governed tags) and `ASSIGN` on them.
# MAGIC   * Ownership / `MANAGE` on the catalog to create ABAC policies (automatic when you create the catalog).
# MAGIC * **Account groups:** create the 4 groups below in the **Account Console > User management > Groups** (or *Settings > Identity and access > Groups* in an identity-federated workspace). They must be **account** groups, because the policies use `is_account_group_member()`. The names use the `group_prefix` widget (default `demo_`):
# MAGIC   * `demo_platform_admins`, `demo_sales_amer`, `demo_finance_emea`, `demo_data_eng`
# MAGIC * **Tag prefix:** governed tags are account-wide. If your account already has tags called `pii`, `sensitivity`, etc. with different allowed values, keep the default prefix `demo_`. In a clean account you can set the prefix to empty.
# MAGIC * **Data Classification** (UI only): after Step 3, open the catalog in Catalog Explorer > *Details* > *Data Classification* > **Enable**. Scans can take up to 24 hours, so do this at least a day before the demo.

# COMMAND ----------

# DBTITLE 1,Demo configuration
import re

dbutils.widgets.text("catalog", "uc_governance_demo", "1. Catalog name")
dbutils.widgets.text("managed_location", "", "2. Managed location (optional)")
dbutils.widgets.text("tag_prefix", "demo_", "3. Governed tag prefix")
dbutils.widgets.text("group_prefix", "demo_", "4. Persona group prefix")
dbutils.widgets.text("demo_manager_email", "", "5. Demo manager email (default: you)")

CATALOG = dbutils.widgets.get("catalog").strip()
LOCATION = dbutils.widgets.get("managed_location").strip()
TAG_PREFIX = dbutils.widgets.get("tag_prefix").strip()
GROUP_PREFIX = dbutils.widgets.get("group_prefix").strip()
ME = spark.sql("SELECT current_user()").first()[0]
DEMO_MANAGER = dbutils.widgets.get("demo_manager_email").strip() or ME

# Input validation: these values are interpolated into SQL identifiers / literals
assert re.fullmatch(r"[a-z0-9_]+", CATALOG), "catalog: lowercase letters, digits, underscore only"
assert re.fullmatch(r"[a-z0-9_]*", TAG_PREFIX), "tag_prefix: lowercase letters, digits, underscore only"
assert re.fullmatch(r"[a-z0-9_]*", GROUP_PREFIX), "group_prefix: lowercase letters, digits, underscore only"
assert re.fullmatch(r"[^'\\\s]+@[^'\\\s]+", DEMO_MANAGER), "demo_manager_email looks invalid"
if LOCATION:
    assert re.fullmatch(r"(abfss|s3|gs)://[^'\s]+", LOCATION), "managed_location must be a cloud URI"

# Personas (account groups)
G_ADMIN = f"{GROUP_PREFIX}platform_admins"
G_SALES = f"{GROUP_PREFIX}sales_amer"
G_FIN   = f"{GROUP_PREFIX}finance_emea"
G_DE    = f"{GROUP_PREFIX}data_eng"
ALL_GROUPS = [G_ADMIN, G_SALES, G_FIN, G_DE]

# Governed tag keys (prefixed to avoid collisions with existing account-level tags)
TAG = {k: f"{TAG_PREFIX}{k}" for k in
       ["data_domain", "sensitivity", "access_scope", "pii", "business_sensitive", "geo_region", "team_scope"]}

GOV = f"{CATALOG}.governance"

def run(stmt: str, show: bool = False):
    """Print the SQL (so the audience sees it) and execute it."""
    print(stmt.strip() + ";\n")
    df = spark.sql(stmt)
    if show:
        display(df)
    return df

print(f"Catalog: {CATALOG}\nRun by: {ME}\nDemo manager (owns team T01): {DEMO_MANAGER}")
print("Groups:", ALL_GROUPS)
print("Tags:", TAG)

# COMMAND ----------

# DBTITLE 1,Step 1 header
# MAGIC %md
# MAGIC ## 1. Check personas (account groups)
# MAGIC Shows which of the 4 groups are assigned to this workspace and which ones **you** currently belong to. During the demo you switch personas by adding / removing yourself from these groups (keep yourself in the platform admins group while running the setup).

# COMMAND ----------

# DBTITLE 1,Check groups and current memberships
from databricks.sdk import WorkspaceClient
w = WorkspaceClient()

# Note: the workspace API only lists groups assigned to this workspace. An account group that is not
# assigned here still works for UC grants and is_account_group_member(), so "not assigned" is not an error.
# A group that does not exist at all makes the GRANT cell in Step 4 fail with PRINCIPAL_DOES_NOT_EXIST.
for g in ALL_GROUPS:
    found = list(w.groups.list(filter=f'displayName eq "{g}"', attributes="id,displayName"))
    print(f"{'assigned to workspace    ' if found else 'not assigned to workspace'}  {g}")

membership_sql = "SELECT current_user() AS me, " + ", ".join(
    f"is_account_group_member('{g}') AS `{g}`" for g in ALL_GROUPS)
display(spark.sql(membership_sql))

# COMMAND ----------

# DBTITLE 1,Step 2 header
# MAGIC %md
# MAGIC ## 2. Catalog and domain schemas
# MAGIC One demo catalog with a schema per data domain plus a `governance` schema that holds the policy UDFs and the manager-to-team mapping. (A real layout often uses domain catalogs with bronze / silver / gold schemas; the policies attach at catalog level so the pattern is the same.)

# COMMAND ----------

# DBTITLE 1,Create catalog and schemas
loc = f" MANAGED LOCATION '{LOCATION}'" if LOCATION else ""
run(f"CREATE CATALOG IF NOT EXISTS {CATALOG}{loc} COMMENT 'Unity Catalog fine-grained governance demo'")

schemas = {
    "sales":      "Sales domain - customers and orders",
    "finance":    "Finance domain - invoices and budgets",
    "hr":         "HR domain - employees and performance reviews",
    "governance": "Policy UDFs and access-mapping tables (restricted)",
}
for s, c in schemas.items():
    run(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{s} COMMENT '{c}'")

# COMMAND ----------

# DBTITLE 1,Step 3 header
# MAGIC %md
# MAGIC ## 3. Synthetic data
# MAGIC Deterministic synthetic data (same rows every run, reference date 2026-12-15), 3 regions (AMER, EMEA, APAC) and 12 countries. All names, companies, IDs and accounts are fictional; emails use `example.com`.
# MAGIC
# MAGIC | Table | Rows | Notes |
# MAGIC | --- | --- | --- |
# MAGIC | `sales.customers` | 200 | B2B accounts with company name, contact email, local phone (PII), country, industry, segment (Enterprise / Mid-Market / SMB) |
# MAGIC | `sales.orders` | 2,000 | Price list x quantity, discount by segment, net amount, margin by product line, quarter-end seasonality, account-owner reps |
# MAGIC | `sales.region_targets` | 6 | FY2025 / FY2026 targets derived from 2025 bookings. Used for the classic (non-ABAC) row filter + mask demo |
# MAGIC | `finance.invoices` | 2,000 | One per order: net amount, local tax / VAT, payment terms and due date, status from due date, bank account (PII, IBAN-style in EMEA) |
# MAGIC | `finance.cost_center_budget` | 120 | Budget vs actual by region, cost center and quarter (FY26-Q4 quarter-to-date) |
# MAGIC | `hr.employees` | 300 | 12 teams (3 regions x 4 departments). National ID (US SSN / UK NI / India PAN format), home address, level pyramid, salary bands |
# MAGIC | `hr.performance_reviews` | 600 | Bell-shaped ratings, goals met, bonus from salary x level target x rating, rating-consistent manager comments |
# MAGIC | `governance.team_managers` | 12 | Manager-to-team mapping (team T01 is managed by the demo manager) |

# COMMAND ----------

# DBTITLE 1,Create Sales tables
REG = "array('AMER','EMEA','APAC')"
AS_OF = "DATE'2026-12-15'"  # fixed "today" for the synthetic data, so every run produces the same rows

# Country reference shared by Sales and Finance: region, phone prefix, sales tax / VAT rate, company legal suffix
COUNTRIES = """SELECT * FROM VALUES
  ('AMER', 0, 'United States',        'US', '+1',   0.07, 'Inc.'),
  ('AMER', 1, 'Canada',               'CA', '+1',   0.05, 'Corp.'),
  ('AMER', 2, 'Brazil',               'BR', '+55',  0.17, 'Ltda.'),
  ('AMER', 3, 'Mexico',               'MX', '+52',  0.16, 'S.A. de C.V.'),
  ('EMEA', 0, 'United Kingdom',       'GB', '+44',  0.20, 'Ltd'),
  ('EMEA', 1, 'Germany',              'DE', '+49',  0.19, 'GmbH'),
  ('EMEA', 2, 'France',               'FR', '+33',  0.20, 'SAS'),
  ('EMEA', 3, 'United Arab Emirates', 'AE', '+971', 0.05, 'LLC'),
  ('APAC', 0, 'India',                'IN', '+91',  0.18, 'Pvt Ltd'),
  ('APAC', 1, 'Japan',                'JP', '+81',  0.10, 'K.K.'),
  ('APAC', 2, 'Singapore',            'SG', '+65',  0.09, 'Pte Ltd'),
  ('APAC', 3, 'Australia',            'AU', '+61',  0.10, 'Pty Ltd')
AS t(region, country_idx, country, iso, phone_prefix, tax_rate, legal_suffix)"""

# Customers: fictional B2B accounts. Region mix 45% AMER / 35% EMEA / 20% APAC, segment mix 15% Enterprise / 35% Mid-Market / 50% SMB
run(f"""
CREATE OR REPLACE TABLE {CATALOG}.sales.customers
COMMENT 'Customer master (synthetic): fictional B2B accounts in 12 countries' AS
WITH b AS (
  SELECT id,
    CASE WHEN pmod(hash(id, 'reg'), 100) < 45 THEN 'AMER' WHEN pmod(hash(id, 'reg'), 100) < 80 THEN 'EMEA' ELSE 'APAC' END AS region,
    CASE WHEN pmod(hash(id, 'cty'), 10) < 5 THEN 0 WHEN pmod(hash(id, 'cty'), 10) < 7 THEN 1
         WHEN pmod(hash(id, 'cty'), 10) < 9 THEN 2 ELSE 3 END AS country_idx,
    element_at(array('Northwind','Bluepeak','Silverline','Brightwater','Ironbridge','Redwood','Clearpath','Summit','Harborview','Evergreen',
                     'Lumen','Atlas','Crescent','Pinecrest','Keystone','Meridian','Oakridge','Starling','Cobalt','Riverside'),
               CAST(pmod(id - 1, 20) AS INT) + 1) AS brand,
    element_at(array('Logistics','Retail','Health','Manufacturing','Financial','Energy','Foods','Telecom','Insurance','Software'),
               CAST(floor((id - 1) / 20) AS INT) + 1) AS industry
  FROM range(1, 201) AS t(id))
SELECT format_string('C%05d', b.id) AS customer_id,
  concat(b.brand, ' ', b.industry, ' ', c.legal_suffix) AS customer_name,
  concat(lower(element_at(array('James','Olivia','Lucas','Emma','Arjun','Mei','Hiroshi','Sophie','Carlos','Fatima','Noah','Ana'), CAST(pmod(hash(b.id, 'cf'), 12) AS INT) + 1)), '.',
         lower(element_at(array('Walker','Bennett','Moreau','Schmidt','Iyer','Nakamura','Lim','Oliveira','Hughes','Haddad','Fischer','Reyes'), CAST(pmod(hash(b.id, 'cl'), 12) AS INT) + 1)),
         '@', lower(b.brand), '-', lower(b.industry), '.example.com') AS contact_email,
  concat(c.phone_prefix, ' ', format_string('%03d %03d %04d', pmod(hash(b.id, 'p1'), 900) + 100, pmod(hash(b.id, 'p2'), 900) + 100, pmod(hash(b.id, 'p3'), 10000))) AS contact_phone,
  b.region,
  c.country,
  CASE WHEN pmod(hash(b.id, 'seg'), 100) < 15 THEN 'Enterprise' WHEN pmod(hash(b.id, 'seg'), 100) < 50 THEN 'Mid-Market' ELSE 'SMB' END AS segment,
  date_add(DATE'2019-01-01', CAST(pmod(hash(b.id, 'cd'), 2190) AS INT)) AS created_date,
  b.industry
FROM b JOIN ({COUNTRIES}) c ON c.region = b.region AND c.country_idx = b.country_idx""")

# Orders: price list x quantity, discount by segment, net amount after discount, margin by product line,
# a few large accounts place most orders, ~30% of deals close in the last two weeks of a quarter
run(f"""
CREATE OR REPLACE TABLE {CATALOG}.sales.orders
COMMENT 'Sales orders (synthetic): net amount after discount, quarter-end seasonality, account-owner reps' AS
WITH o AS (
  SELECT id,
    CAST(floor(pow(pmod(hash(id, 'cu'), 10000) / 10000.0, 1.5) * 200) AS INT) + 1 AS cust_n,
    date_add(DATE'2025-01-01', CAST(pmod(hash(id, 'od'), 700) AS INT)) AS d0
  FROM range(1, 2001) AS t(id)),
p AS (SELECT * FROM VALUES
  (0, 'Platform Subscription', 24000, 82), (1, 'Analytics Add-on',      9000, 78), (2, 'AI Services',     15000, 70),
  (3, 'Professional Services',  1800, 35), (4, 'Training',              1200, 55), (5, 'Premium Support',  6000, 65)
  AS t(p_idx, product_line, unit_price, base_margin)),
x AS (
  SELECT o.id, o.d0, c.customer_id, c.region, c.segment, p.product_line, p.unit_price, p.base_margin,
    date_sub(add_months(trunc(o.d0, 'QUARTER'), 3), CAST(pmod(hash(o.id, 'qd'), 14) AS INT) + 1) AS quarter_end_date,
    pmod(hash(o.id, 'qe'), 100) < 30 AS quarter_end_deal,
    CASE c.segment WHEN 'Enterprise' THEN 5 + pmod(hash(o.id, 'q'), 46)
                   WHEN 'Mid-Market' THEN 2 + pmod(hash(o.id, 'q'), 14)
                   ELSE 1 + pmod(hash(o.id, 'q'), 5) END AS qty,
    CASE c.segment WHEN 'Enterprise' THEN 10 + pmod(hash(o.id, 'd'), 21)
                   WHEN 'Mid-Market' THEN 5 + pmod(hash(o.id, 'd'), 16)
                   ELSE pmod(hash(o.id, 'd'), 11) END AS disc,
    CAST(pmod(hash(c.customer_id, 'rep'), 6) AS INT) + 1 AS rep_idx
  FROM o
  JOIN {CATALOG}.sales.customers c ON c.customer_id = format_string('C%05d', o.cust_n)
  JOIN p ON p.p_idx = pmod(hash(o.id, 'pl'), 6))
SELECT format_string('O%06d', id) AS order_id,
  customer_id,
  region,
  CASE WHEN quarter_end_deal AND quarter_end_date <= {AS_OF} THEN quarter_end_date ELSE d0 END AS order_date,
  product_line,
  CAST(qty AS INT) AS quantity,
  CAST(unit_price * qty * (100 - disc) / 100.0 AS DECIMAL(18,2)) AS order_amount,
  CAST(disc AS DECIMAL(18,2)) AS discount_pct,
  CAST(base_margin - disc / 2.0 + (pmod(hash(id, 'm'), 61) - 30) / 10.0 AS DECIMAL(18,2)) AS gross_margin_pct,
  concat(element_at(CASE region
    WHEN 'AMER' THEN array('emily.carter','michael.nguyen','jessica.ramirez','david.thompson','ashley.brooks','daniel.ortiz')
    WHEN 'EMEA' THEN array('oliver.wright','hannah.becker','lea.dubois','marco.bianchi','amira.haddad','jack.collins')
    ELSE array('rohan.mehta','yuki.sato','li.wei','chloe.tan','arjun.nair','sarah.mitchell') END, rep_idx), '@example.com') AS sales_rep_email
FROM x""")

# Small table used later to contrast classic table-level RLS / CLM with ABAC (intentionally NOT tagged).
# Targets are derived from 2025 bookings: FY2025 = bookings + 5%, FY2026 = bookings + 18% (growth plan).
run(f"""
CREATE OR REPLACE TABLE {CATALOG}.sales.region_targets
COMMENT 'Annual sales targets per region - secured with a classic table-level row filter and column mask' AS
WITH a AS (SELECT region, sum(order_amount) AS bookings_2025
           FROM {CATALOG}.sales.orders WHERE year(order_date) = 2025 GROUP BY region)
SELECT a.region, f.fiscal_year,
  CAST(round(a.bookings_2025 * f.uplift, -5) AS DECIMAL(18,2)) AS target_amount,
  concat('vp.', lower(a.region), '@example.com') AS owner_email
FROM a CROSS JOIN (SELECT * FROM VALUES (2025, 1.05), (2026, 1.18) AS t(fiscal_year, uplift)) f""")

# COMMAND ----------

# DBTITLE 1,Create Finance tables
# Invoices: one per order, invoice amount = order net amount, local sales tax / VAT, payment terms by segment.
# Status is derived from the due date: not yet due -> OPEN (some paid early), recently past due -> some OVERDUE (SMB most often), older -> PAID.
# Bank accounts: IBAN-style for EMEA, routing / account number elsewhere (one account per customer).
run(f"""
CREATE OR REPLACE TABLE {CATALOG}.finance.invoices
COMMENT 'Customer invoices (synthetic): one per order, local tax / VAT, payment terms by segment' AS
WITH x AS (
  SELECT o.order_id, o.customer_id, o.region, o.order_amount, c.segment, k.iso, k.tax_rate, k.country_idx,
    least(date_add(o.order_date, CAST(pmod(hash(o.order_id, 'id'), 8) AS INT)), {AS_OF}) AS invoice_date,
    CASE c.segment WHEN 'Enterprise' THEN 60 WHEN 'Mid-Market' THEN 45 ELSE 30 END AS terms_days
  FROM {CATALOG}.sales.orders o
  JOIN {CATALOG}.sales.customers c ON c.customer_id = o.customer_id
  JOIN ({COUNTRIES}) k ON k.country = c.country)
SELECT concat('INV', substr(order_id, 2)) AS invoice_id,
  order_id,
  customer_id,
  region,
  invoice_date,
  CAST(order_amount AS DECIMAL(18,2)) AS invoice_amount,
  CAST(order_amount * tax_rate AS DECIMAL(18,2)) AS tax_amount,
  CASE
    WHEN date_add(invoice_date, terms_days) > {AS_OF}
      THEN IF(pmod(hash(order_id, 'pe'), 100) < 25, 'PAID', 'OPEN')
    WHEN date_add(invoice_date, terms_days) >= date_sub({AS_OF}, 120)
     AND pmod(hash(order_id, 'ov'), 100) < CASE segment WHEN 'SMB' THEN 15 WHEN 'Mid-Market' THEN 8 ELSE 4 END
      THEN 'OVERDUE'
    ELSE 'PAID' END AS payment_status,
  CASE WHEN region = 'EMEA'
    THEN concat(iso, format_string('%02d', pmod(hash(customer_id, 'ck'), 90) + 10), ' ',
                element_at(array('NWBK','DEUT','BNPA','EBIL'), country_idx + 1), ' ',
                format_string('%04d %04d %04d %02d', pmod(hash(customer_id, 'a1'), 10000), pmod(hash(customer_id, 'a2'), 10000),
                              pmod(hash(customer_id, 'a3'), 10000), pmod(hash(customer_id, 'a4'), 100)))
    ELSE format_string('%09d / %010d', pmod(hash(customer_id, 'rt'), 900000000) + 100000000,
                       CAST(pmod(hash(customer_id, 'ac'), 1000000000) AS BIGINT) * 10 + pmod(hash(customer_id, 'ad'), 10)) END AS customer_bank_account,
  date_add(invoice_date, terms_days) AS due_date,
  concat('NET ', terms_days) AS payment_terms
FROM x""")

# Budget vs actual: cost-center run rate scaled by region size, +12% budget growth in FY26 and a small quarterly ramp.
# Actuals land at 92-105% of budget, Marketing overspends in Q4, and FY26-Q4 is quarter-to-date (as of AS_OF).
run(f"""
CREATE OR REPLACE TABLE {CATALOG}.finance.cost_center_budget
COMMENT 'Budget vs actual by region / cost center / quarter (synthetic, FY = calendar year, FY26-Q4 quarter-to-date)' AS
SELECT r.region, c.cost_center, p.fiscal_quarter,
  CAST(round(c.base * r.scale * p.growth, -3) AS DECIMAL(18,2)) AS budget_amount,
  CAST(round(c.base * r.scale * p.growth *
    CASE WHEN p.fiscal_quarter = 'FY26-Q4' THEN 0.80
         ELSE 0.92 + pmod(hash(r.region, c.cost_center, p.fiscal_quarter), 14) / 100.0
              + IF(c.cost_center = 'CC-300 Marketing' AND p.q = 4, 0.08, 0) END, -2) AS DECIMAL(18,2)) AS actual_amount
FROM (SELECT * FROM VALUES ('AMER', 1.00), ('EMEA', 0.75), ('APAC', 0.45) AS t(region, scale)) r
CROSS JOIN (SELECT * FROM VALUES ('CC-100 Sales', 900000), ('CC-200 Delivery', 700000), ('CC-300 Marketing', 400000),
                                 ('CC-400 G&A', 300000), ('CC-500 R&D', 1200000) AS t(cost_center, base)) c
CROSS JOIN (SELECT concat('FY', y, '-Q', q) AS fiscal_quarter, q, pow(1.12, y - 25) * (1 + 0.02 * (q - 1)) AS growth
            FROM (SELECT * FROM VALUES (25), (26) AS a(y)) CROSS JOIN (SELECT * FROM VALUES (1), (2), (3), (4) AS b(q))) p""")

# COMMAND ----------

# DBTITLE 1,Create HR tables and manager mapping
# 12 teams = 3 regions x 4 departments, 25 employees each
DEPTS = "array('Sales','Engineering','Customer Success','Finance & HR')"

# Manager-to-team mapping: the source of truth for team-scoped access (in production, sync this from the HR system)
run(f"""
CREATE OR REPLACE TABLE {GOV}.team_managers
COMMENT 'Manager-to-team mapping used by the team-scoped row filter. Restricted to platform admins.' AS
SELECT format_string('T%02d', id) AS team_id,
  concat(element_at({REG}, CAST(id % 3 AS INT) + 1), ' - ', element_at({DEPTS}, CAST(id % 4 AS INT) + 1)) AS team_name,
  element_at({REG}, CAST(id % 3 AS INT) + 1) AS region,
  CASE WHEN id = 1 THEN '{DEMO_MANAGER}'
       ELSE concat(element_at(array('', 'grace.kim', 'thomas.wagner', 'nisha.rao', 'robert.hayes', 'claire.martin', 'kenta.mori',
                                    'laura.jensen', 'pierre.lambert', 'deepa.krishnan', 'samuel.adeyemi', 'isabel.moreno'), CAST(id AS INT)),
                   '@example.com') END AS manager_email
FROM range(1, 13) AS t(id)""")

# Employees: region-appropriate names, addresses and national ID formats (US SSN / UK NI number / India PAN),
# level pyramid (L1 25%, L2 30%, L3 25%, L4 15%, L5 5%), tenure that grows with level,
# salary = level band x region factor x department factor, +/- 8%
run(f"""
CREATE OR REPLACE TABLE {CATALOG}.hr.employees
COMMENT 'Employee master (synthetic)' AS
WITH b AS (
  SELECT id, pmod(id, 12) + 1 AS team_n, pmod(hash(id, 'lv'), 100) AS lv_p,
    CAST(pmod(hash(id, 'f'), 12) AS INT) + 1 AS f_i, CAST(pmod(hash(id, 'l'), 12) AS INT) + 1 AS l_i,
    CAST(pmod(hash(id, 'ci'), 4) AS INT) + 1 AS city_i
  FROM range(1, 301) AS t(id)),
e AS (
  SELECT *,
    element_at({REG}, CAST(team_n % 3 AS INT) + 1) AS region,
    element_at({DEPTS}, CAST(team_n % 4 AS INT) + 1) AS department,
    CASE WHEN lv_p < 25 THEN 1 WHEN lv_p < 55 THEN 2 WHEN lv_p < 80 THEN 3 WHEN lv_p < 95 THEN 4 ELSE 5 END AS lvl
  FROM b),
n AS (
  SELECT *,
    element_at(CASE region
      WHEN 'AMER' THEN array('James','Maria','Michael','Jennifer','Carlos','Ashley','David','Sofia','Kevin','Emily','Luis','Rachel')
      WHEN 'EMEA' THEN array('Oliver','Emma','Lukas','Sophie','Pierre','Hannah','Marco','Amira','Jack','Lea','Omar','Charlotte')
      ELSE array('Aarav','Priya','Kenji','Yuki','Wei','Mei','Rohan','Ananya','Hiroshi','Chloe','Arjun','Sakura') END, f_i) AS first_name,
    element_at(CASE region
      WHEN 'AMER' THEN array('Smith','Johnson','Garcia','Brown','Martinez','Davis','Lopez','Wilson','Anderson','Taylor','Hernandez','Moore')
      WHEN 'EMEA' THEN array('Muller','Schmidt','Dubois','Rossi','Wright','Becker','Bernard','Haddad','Collins','Fischer','Martin','Evans')
      ELSE array('Sharma','Patel','Tanaka','Sato','Chen','Wang','Iyer','Nair','Suzuki','Tan','Reddy','Watanabe') END, l_i) AS last_name
  FROM e)
SELECT format_string('E%05d', id) AS employee_id,
  concat(first_name, ' ', last_name) AS full_name,
  concat(lower(substr(first_name, 1, 1)), lower(last_name), id, '@example.com') AS work_email,
  CASE region
    WHEN 'AMER' THEN format_string('%03d-%02d-%04d', pmod(hash(id, 's1'), 565) + 100, pmod(hash(id, 's2'), 89) + 10, pmod(hash(id, 's3'), 9000) + 1000)
    WHEN 'EMEA' THEN concat(element_at(array('AB','CE','JK','LM','PR','TW'), CAST(pmod(hash(id, 'n1'), 6) AS INT) + 1),
                            format_string('%06d', pmod(hash(id, 'n2'), 1000000)),
                            element_at(array('A','B','C','D'), CAST(pmod(hash(id, 'n3'), 4) AS INT) + 1))
    ELSE concat(element_at(array('AAK','BCP','DFH','GKM','JLR','MNT'), CAST(pmod(hash(id, 'p1'), 6) AS INT) + 1), 'P',
                upper(substr(last_name, 1, 1)), format_string('%04d', pmod(hash(id, 'p2'), 10000)),
                element_at(array('A','F','K','Z'), CAST(pmod(hash(id, 'p3'), 4) AS INT) + 1))
  END AS national_id,
  concat(pmod(hash(id, 'h'), 980) + 10, ' ',
    element_at(CASE region
      WHEN 'AMER' THEN array('Congress Avenue', 'Wacker Drive', 'King Street West', 'Madison Avenue')
      WHEN 'EMEA' THEN array('Old Street', 'Torstrasse', 'Rue de Rivoli', 'Sheikh Zayed Road')
      ELSE array('MG Road', 'Orchard Road', 'George Street', 'Marunouchi') END, city_i), ', ',
    element_at(CASE region
      WHEN 'AMER' THEN array('Austin, TX 78701', 'Chicago, IL 60606', 'Toronto, ON M5V 2T6', 'New York, NY 10022')
      WHEN 'EMEA' THEN array('London EC1V 9LT', 'Berlin 10119', 'Paris 75001', 'Dubai')
      ELSE array('Bengaluru 560001', 'Singapore 238823', 'Sydney NSW 2000', 'Tokyo 100-0005') END, city_i)) AS home_address,
  region,
  format_string('T%02d', team_n) AS team_id,
  department,
  concat('L', lvl) AS job_level,
  date_sub(DATE'2024-12-31', CAST(pmod(hash(id, 'hd'), 365 * (lvl + 1)) AS INT) + 30) AS hire_date,
  CAST(round(element_at(array(65000, 85000, 110000, 140000, 185000), lvl)
             * CASE region WHEN 'AMER' THEN 1.00 WHEN 'EMEA' THEN 0.85 ELSE 0.55 END
             * CASE department WHEN 'Engineering' THEN 1.10 WHEN 'Sales' THEN 1.00 WHEN 'Customer Success' THEN 0.90 ELSE 0.95 END
             * (0.92 + pmod(hash(id, 'sal'), 17) / 100.0) / 500) * 500 AS DECIMAL(18,2)) AS base_salary
FROM n""")

# Reviews: bell-shaped ratings (1: 5%, 2: 15%, 3: 50%, 4: 22%, 5: 8%), goals met and comments consistent with the rating,
# semi-annual bonus = salary x target % by level / 2 x rating multiplier (0 / 0.5 / 1 / 1.25 / 1.5)
run(f"""
CREATE OR REPLACE TABLE {CATALOG}.hr.performance_reviews
COMMENT 'Semi-annual performance reviews (synthetic) - source for HR talent dashboards' AS
WITH b AS (
  SELECT e.employee_id, e.team_id, e.region, e.job_level, e.base_salary, p.review_period,
    pmod(hash(e.employee_id, p.review_period, 'r'), 100) AS rp
  FROM {CATALOG}.hr.employees e
  CROSS JOIN (SELECT explode(array('2025-H1','2025-H2')) AS review_period) p),
r AS (
  SELECT *, CASE WHEN rp < 5 THEN 1 WHEN rp < 20 THEN 2 WHEN rp < 70 THEN 3 WHEN rp < 92 THEN 4 ELSE 5 END AS rating FROM b)
SELECT concat(employee_id, '-', review_period) AS review_id,
  employee_id,
  team_id,
  region,
  review_period,
  CAST(rating AS INT) AS rating,
  CAST(element_at(array(45, 65, 85, 95, 105), rating) + pmod(hash(employee_id, review_period, 'g'), 21) AS DECIMAL(18,2)) AS goals_met_pct,
  CAST(round(base_salary * element_at(array(0.05, 0.075, 0.10, 0.15, 0.20), CAST(substr(job_level, 2) AS INT)) / 2
             * element_at(array(0.0, 0.5, 1.0, 1.25, 1.5), rating), -1) AS DECIMAL(18,2)) AS bonus_amount,
  element_at(element_at(array(
      array('Performance improvement plan agreed with HR.',
            'Missed most goals this period; PIP started, follow-up review in 90 days.'),
      array('Partially met goals; needs to improve stakeholder communication.',
            'Extended medical leave affected this period; goals adjusted with HR.'),
      array('Meets expectations. Solid, reliable delivery.',
            'Meets expectations. Discussed personal circumstances affecting Q3 output.'),
      array('Exceeded goals on key accounts; ready for a larger scope.',
            'Strong technical leadership; mentors junior team members.'),
      array('Promotion candidate for next cycle.',
            'Top performer and retention risk; recommend a compensation review.')),
    rating), CAST(pmod(hash(employee_id, review_period, 'c'), 2) AS INT) + 1) AS manager_comments
FROM r""")

display(spark.sql(f"""
SELECT 'sales.customers' t, count(*) n FROM {CATALOG}.sales.customers UNION ALL
SELECT 'sales.orders', count(*) FROM {CATALOG}.sales.orders UNION ALL
SELECT 'sales.region_targets', count(*) FROM {CATALOG}.sales.region_targets UNION ALL
SELECT 'finance.invoices', count(*) FROM {CATALOG}.finance.invoices UNION ALL
SELECT 'finance.cost_center_budget', count(*) FROM {CATALOG}.finance.cost_center_budget UNION ALL
SELECT 'hr.employees', count(*) FROM {CATALOG}.hr.employees UNION ALL
SELECT 'hr.performance_reviews', count(*) FROM {CATALOG}.hr.performance_reviews UNION ALL
SELECT 'governance.team_managers', count(*) FROM {GOV}.team_managers"""))

# COMMAND ----------

# DBTITLE 1,Step 4 header
# MAGIC %md
# MAGIC ## 4. Classic privileges (UC recap)
# MAGIC Privileges decide **whether** a group can reach an object; ABAC policies (Step 8) decide **which rows and values** it sees.
# MAGIC * Everyone gets `USE CATALOG`, plus `USE SCHEMA` + `SELECT` on the three domain schemas.
# MAGIC * Only platform admins can read the `governance` schema (mapping table, UDF source). Policy UDFs run with the definer's rights, so end users do not need access to the mapping table or `EXECUTE` on the UDFs.
# MAGIC * Alternative for a stricter model: grant the Sales AMER group only the `sales` schema, so non-sales data is hidden instead of masked.

# COMMAND ----------

# DBTITLE 1,Grant privileges to personas
run(f"GRANT ALL PRIVILEGES ON CATALOG {CATALOG} TO `{G_ADMIN}`")
for g in [G_SALES, G_FIN, G_DE]:
    run(f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{g}`")
    for s in ["sales", "finance", "hr"]:
        run(f"GRANT USE SCHEMA, SELECT ON SCHEMA {CATALOG}.{s} TO `{g}`")

run(f"SHOW GRANTS ON SCHEMA {CATALOG}.hr", show=True)

# COMMAND ----------

# DBTITLE 1,Step 5 header
# MAGIC %md
# MAGIC ## 5. Governed tags (account level)
# MAGIC Governed tags restrict **which values** are allowed and **who can assign** them, so they are safe to drive access policies. Keys below are shown without the prefix from the widget.
# MAGIC
# MAGIC | Tag key | Applied to | Allowed values | Used by |
# MAGIC | --- | --- | --- | --- |
# MAGIC | `data_domain` | Schema (inherited by tables) | sales, finance, hr | Mask policies (`WHEN`) |
# MAGIC | `sensitivity` | Table | public, internal, confidential, restricted | Classification / discovery |
# MAGIC | `access_scope` | Table | region, team | Picks which row filter applies (`WHEN`) |
# MAGIC | `pii` | Column | name, email, phone, national_id, address, bank_account, free_text | PII mask (`MATCH COLUMNS`) |
# MAGIC | `business_sensitive` | Column | financial, compensation, performance | Financial mask (`MATCH COLUMNS`) |
# MAGIC | `geo_region` | Column | key-only | Region row filter input |
# MAGIC | `team_scope` | Column | key-only | Team row filter input |
# MAGIC
# MAGIC SQL equivalent (DBSQL / DBR 18.1+): `CREATE GOVERNED TAG <key> DESCRIPTION '...' VALUES ('v1','v2');`

# COMMAND ----------

# DBTITLE 1,Create governed tags
TAG_DEFS = {
    "data_domain":        ("Business data domain that owns the asset", ["sales", "finance", "hr"]),
    "sensitivity":        ("Table-level data sensitivity classification", ["public", "internal", "confidential", "restricted"]),
    "access_scope":       ("Row-level access model for the table", ["region", "team"]),
    "pii":                ("Personally identifiable information type", ["name", "email", "phone", "national_id", "address", "bank_account", "free_text"]),
    "business_sensitive": ("Business-sensitive numeric measure", ["financial", "compensation", "performance"]),
    "geo_region":         ("Column holding the sales / org region (AMER, EMEA, APAC)", []),
    "team_scope":         ("Column holding the org team id", []),
}

existing = {r["Tag Key"]: (r["Values"] or []) for r in spark.sql("SHOW GOVERNED TAGS").collect()}

for logical, (desc, values) in TAG_DEFS.items():
    key = TAG[logical]
    if key in existing:
        missing = sorted(set(values) - set(existing[key]))
        if missing:
            raise ValueError(f"Governed tag '{key}' already exists without values {missing}. "
                             f"Use a different tag_prefix or add the values in Catalog > Govern > Governed tags.")
        print(f"-- governed tag {key} already exists, reusing it\n")
        continue
    vals = ", ".join(f"'{v}'" for v in values)
    run(f"CREATE GOVERNED TAG {key} DESCRIPTION '{desc}'" + (f" VALUES ({vals})" if values else ""))

display(spark.sql("SHOW GOVERNED TAGS").where(f"`Tag Key` IN ({', '.join(repr(v) for v in TAG.values())})"))

# COMMAND ----------

# DBTITLE 1,Step 6 header
# MAGIC %md
# MAGIC ## 6. Assign tags (classification)
# MAGIC Schema tags are inherited by every table in the schema during policy evaluation, so `data_domain` is set once per schema. `ALTER ... SET TAGS` is idempotent (safe to re-run); the newer `SET TAG ON COLUMN <table>.<col> <key> = <value>` syntax does the same for one tag.
# MAGIC
# MAGIC The classic `region_targets` table and the `governance` schema are intentionally left without access tags.

# COMMAND ----------

# DBTITLE 1,Assign governed tags to schemas, tables, columns
T = TAG  # short alias

# Schema-level: domain (inherited by all tables in the schema)
for s in ["sales", "finance", "hr"]:
    run(f"ALTER SCHEMA {CATALOG}.{s} SET TAGS ('{T['data_domain']}' = '{s}')")

# Table-level: sensitivity + access model
table_tags = {
    "sales.customers":            ("confidential", "region"),
    "sales.orders":               ("internal",     "region"),
    "finance.invoices":           ("confidential", "region"),
    "finance.cost_center_budget": ("confidential", "region"),
    "hr.employees":               ("restricted",   "region"),
    "hr.performance_reviews":     ("restricted",   "team"),
}
for tbl, (sens, scope) in table_tags.items():
    run(f"ALTER TABLE {CATALOG}.{tbl} SET TAGS ('{T['sensitivity']}' = '{sens}', '{T['access_scope']}' = '{scope}')")

# Column-level: valued tags
column_tags = {
    "sales.customers":            {"customer_name": ("pii", "name"), "contact_email": ("pii", "email"), "contact_phone": ("pii", "phone")},
    "sales.orders":               {"sales_rep_email": ("pii", "email"),
                                   "order_amount": ("business_sensitive", "financial"), "discount_pct": ("business_sensitive", "financial"),
                                   "gross_margin_pct": ("business_sensitive", "financial")},
    "finance.invoices":           {"customer_bank_account": ("pii", "bank_account"),
                                   "invoice_amount": ("business_sensitive", "financial"), "tax_amount": ("business_sensitive", "financial")},
    "finance.cost_center_budget": {"budget_amount": ("business_sensitive", "financial"), "actual_amount": ("business_sensitive", "financial")},
    "hr.employees":               {"full_name": ("pii", "name"), "work_email": ("pii", "email"), "national_id": ("pii", "national_id"),
                                   "home_address": ("pii", "address"), "base_salary": ("business_sensitive", "compensation")},
    "hr.performance_reviews":     {"manager_comments": ("pii", "free_text"),
                                   "bonus_amount": ("business_sensitive", "compensation"), "goals_met_pct": ("business_sensitive", "performance")},
}
for tbl, cols in column_tags.items():
    for col, (k, v) in cols.items():
        run(f"ALTER TABLE {CATALOG}.{tbl} ALTER COLUMN {col} SET TAGS ('{T[k]}' = '{v}')")

# Column-level: key-only tags that identify the row-filter input columns
for tbl in table_tags:
    run(f"ALTER TABLE {CATALOG}.{tbl} ALTER COLUMN region SET TAGS ('{T['geo_region']}')")
run(f"ALTER TABLE {CATALOG}.hr.performance_reviews ALTER COLUMN team_id SET TAGS ('{T['team_scope']}')")

display(spark.sql(f"""
SELECT schema_name, table_name, column_name, tag_name, tag_value
FROM {CATALOG}.information_schema.column_tags
WHERE tag_name IN ({', '.join(repr(v) for v in TAG.values())})
ORDER BY schema_name, table_name, column_name"""))

# COMMAND ----------

# DBTITLE 1,Step 7 header
# MAGIC %md
# MAGIC ## 7. Policy UDFs
# MAGIC UDFs hold the **logic** (what a filtered row / masked value looks like); policies hold the **targeting** (who, which tables, which columns).
# MAGIC
# MAGIC | UDF | Type | Logic |
# MAGIC | --- | --- | --- |
# MAGIC | `rls_region(region)` | Row filter | Admins and data eng: all rows. Sales AMER: `AMER`. Finance EMEA: `EMEA`. Anyone else: nothing |
# MAGIC | `rls_team(team_id, region)` | Row filter | Admins and data eng: all. Finance EMEA: `EMEA`. A manager in `team_managers`: own team(s) only |
# MAGIC | `mask_pii(value)` | Column mask | Emails keep first letter + domain, everything else keeps the last 4 characters |
# MAGIC | `mask_amount(value)` | Column mask | Returns `NULL` |
# MAGIC | `mask_email_unless_privileged(value)` | Column mask (classic) | Same as `mask_pii`, but the group check is inside the UDF (needed for table-level masks, which have no `TO` / `EXCEPT`) |

# COMMAND ----------

# DBTITLE 1,Create row filter and column mask UDFs
run(f"""
CREATE OR REPLACE FUNCTION {GOV}.rls_region(region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: region visibility per persona'
RETURN is_account_group_member('{G_ADMIN}')
    OR is_account_group_member('{G_DE}')
    OR (is_account_group_member('{G_SALES}') AND region = 'AMER')
    OR (is_account_group_member('{G_FIN}')   AND region = 'EMEA')""")

run(f"""
CREATE OR REPLACE FUNCTION {GOV}.rls_team(p_team_id STRING, p_region STRING)
RETURNS BOOLEAN
COMMENT 'Row filter: managers see only their own teams (mapping table), finance EMEA sees EMEA'
RETURN is_account_group_member('{G_ADMIN}')
    OR is_account_group_member('{G_DE}')
    OR (is_account_group_member('{G_FIN}') AND p_region = 'EMEA')
    OR EXISTS (SELECT 1 FROM {GOV}.team_managers m
               WHERE m.team_id = p_team_id
                 AND lower(m.manager_email) = lower(current_user()))""")

run(f"""
CREATE OR REPLACE FUNCTION {GOV}.mask_pii(value STRING)
RETURNS STRING
COMMENT 'Column mask: partial redaction for PII strings'
RETURN CASE
  WHEN value IS NULL THEN NULL
  WHEN value LIKE '%@%' THEN concat(left(value, 1), '***@', substring_index(value, '@', -1))
  WHEN length(value) <= 4 THEN '****'
  ELSE concat(repeat('*', length(value) - 4), right(value, 4))
END""")

run(f"""
CREATE OR REPLACE FUNCTION {GOV}.mask_amount(value DECIMAL(18,2))
RETURNS DECIMAL(18,2)
COMMENT 'Column mask: hide sensitive financial / compensation measures'
RETURN CAST(NULL AS DECIMAL(18,2))""")

run(f"""
CREATE OR REPLACE FUNCTION {GOV}.mask_email_unless_privileged(value STRING)
RETURNS STRING
COMMENT 'Classic table-level mask: group logic lives inside the UDF'
RETURN CASE
  WHEN is_account_group_member('{G_ADMIN}') OR is_account_group_member('{G_FIN}') THEN value
  ELSE {GOV}.mask_pii(value)
END""")

# Quick unit test of the mask logic (independent of who runs it)
display(spark.sql(f"""
SELECT v AS original, {GOV}.mask_pii(v) AS masked
FROM VALUES ('ywang1@example.com'), ('603-55-8117'), ('Yuki Wang'), ('DE36 DEUT 1851 6386 3628 36') AS t(v)"""))

# COMMAND ----------

# DBTITLE 1,Step 8 header
# MAGIC %md
# MAGIC ## 8. ABAC policies (attached once at catalog level)
# MAGIC Every policy targets `account users` and **exempts** the groups that should see clear data, so any new user or group is protected by default.
# MAGIC
# MAGIC | Policy | Type | Applies to tables where | Columns | Exempt (`EXCEPT`) |
# MAGIC | --- | --- | --- | --- | --- |
# MAGIC | `region_row_filter` | Row filter | `access_scope = region` | `geo_region` column | admins, data eng |
# MAGIC | `team_row_filter` | Row filter | `access_scope = team` | `team_scope` + `geo_region` columns | admins, data eng |
# MAGIC | `pii_mask` | Column mask | any | every column with a `pii` tag | admins, finance EMEA |
# MAGIC | `financials_mask_non_sales` | Column mask | `data_domain != sales` | every `business_sensitive` column | admins, finance EMEA |
# MAGIC | `financials_mask_sales` | Column mask | `data_domain = sales` | every `business_sensitive` column | admins, finance EMEA, sales AMER |
# MAGIC
# MAGIC The two row filters use disjoint `WHEN` conditions so a table never receives two row filters for the same user, and the two financial masks are disjoint for the same reason.
# MAGIC
# MAGIC UI equivalent: Catalog Explorer > catalog > **Policies** tab > **New policy** (the form has a *Show code* button that produces this SQL).

# COMMAND ----------

# DBTITLE 1,Create ABAC row filter policies
run(f"""
CREATE OR REPLACE POLICY region_row_filter
ON CATALOG {CATALOG}
COMMENT 'Region-scoped rows: Sales AMER -> AMER, Finance EMEA -> EMEA, others -> none'
ROW FILTER {GOV}.rls_region
TO `account users`
EXCEPT `{G_ADMIN}`, `{G_DE}`
FOR TABLES
WHEN has_tag_value('{T['access_scope']}', 'region')
MATCH COLUMNS has_tag('{T['geo_region']}') AS region_col
USING COLUMNS (region_col)""")

run(f"""
CREATE OR REPLACE POLICY team_row_filter
ON CATALOG {CATALOG}
COMMENT 'Team-scoped rows for HR performance data: managers see only their own team(s)'
ROW FILTER {GOV}.rls_team
TO `account users`
EXCEPT `{G_ADMIN}`, `{G_DE}`
FOR TABLES
WHEN has_tag_value('{T['access_scope']}', 'team')
MATCH COLUMNS has_tag('{T['team_scope']}') AS team_col, has_tag('{T['geo_region']}') AS region_col
USING COLUMNS (team_col, region_col)""")

# COMMAND ----------

# DBTITLE 1,Create ABAC column mask policies
run(f"""
CREATE OR REPLACE POLICY pii_mask
ON CATALOG {CATALOG}
COMMENT 'Mask every PII-tagged column except for admins and Finance EMEA'
COLUMN MASK {GOV}.mask_pii
TO `account users`
EXCEPT `{G_ADMIN}`, `{G_FIN}`
FOR TABLES
MATCH COLUMNS has_tag('{T['pii']}') AS pii_col
ON COLUMN pii_col""")

run(f"""
CREATE OR REPLACE POLICY financials_mask_non_sales
ON CATALOG {CATALOG}
COMMENT 'Mask financial / compensation measures outside the Sales domain'
COLUMN MASK {GOV}.mask_amount
TO `account users`
EXCEPT `{G_ADMIN}`, `{G_FIN}`
FOR TABLES
WHEN NOT has_tag_value('{T['data_domain']}', 'sales')
MATCH COLUMNS has_tag('{T['business_sensitive']}') AS amount_col
ON COLUMN amount_col""")

run(f"""
CREATE OR REPLACE POLICY financials_mask_sales
ON CATALOG {CATALOG}
COMMENT 'Mask Sales financial measures for everyone except admins, Finance EMEA and Sales AMER'
COLUMN MASK {GOV}.mask_amount
TO `account users`
EXCEPT `{G_ADMIN}`, `{G_FIN}`, `{G_SALES}`
FOR TABLES
WHEN has_tag_value('{T['data_domain']}', 'sales')
MATCH COLUMNS has_tag('{T['business_sensitive']}') AS amount_col
ON COLUMN amount_col""")

run(f"SHOW POLICIES ON CATALOG {CATALOG}", show=True)

# COMMAND ----------

# DBTITLE 1,Step 9 header
# MAGIC %md
# MAGIC ## 9. Classic table-level RLS / CLM (for comparison)
# MAGIC The pre-ABAC way: attach a filter and a mask directly to **one** table. It works, but must be repeated table by table and the group logic lives inside the UDF. ABAC policies instead follow the tags to every current and future table in scope.
# MAGIC
# MAGIC Note: table-level filters / masks and ABAC policies can co-exist on a table, but only one distinct row filter per table (and one distinct mask per column) may resolve for a given user; if they use different functions, the query fails. `region_targets` has no access tags so no ABAC policy reaches it. See [When to use ABAC vs table-level row filters and column masks](https://docs.databricks.com/aws/en/data-governance/unity-catalog/abac/abac-vs-rls-cm/).

# COMMAND ----------

# DBTITLE 1,Apply manual row filter and column mask
run(f"ALTER TABLE {CATALOG}.sales.region_targets SET ROW FILTER {GOV}.rls_region ON (region)")
run(f"ALTER TABLE {CATALOG}.sales.region_targets ALTER COLUMN owner_email SET MASK {GOV}.mask_email_unless_privileged")

display(spark.sql(f"SELECT * FROM {CATALOG}.information_schema.row_filters WHERE table_schema = 'sales'"))
display(spark.sql(f"SELECT * FROM {CATALOG}.information_schema.column_masks WHERE table_schema = 'sales'"))

# COMMAND ----------

# DBTITLE 1,Step 10 header
# MAGIC %md
# MAGIC ## 10. De-identified HR views
# MAGIC Two patterns for sharing HR data for analytics without exposing individuals:
# MAGIC * `v_performance_deidentified`: row-level, direct identifiers removed and the employee id replaced by a salted SHA-256 key (stable for joins, not reversible without the salt). In production keep the salt in a secret / restricted table, not in the view text.
# MAGIC * `v_team_performance_summary`: aggregated, with a minimum group size of 5 (small-cell suppression).
# MAGIC
# MAGIC Policies on the base tables still apply when users query through the views.

# COMMAND ----------

# DBTITLE 1,Create de-identified views
run(f"""
CREATE OR REPLACE VIEW {CATALOG}.hr.v_performance_deidentified
COMMENT 'De-identified performance reviews: no direct identifiers, salted hash key'
AS SELECT
  sha2(concat('demo-salt-2026', r.employee_id), 256) AS employee_key,
  r.team_id, r.region, e.department, e.job_level,
  year(e.hire_date) AS hire_year,
  r.review_period, r.rating, r.goals_met_pct
FROM {CATALOG}.hr.performance_reviews r
JOIN {CATALOG}.hr.employees e ON r.employee_id = e.employee_id""")

run(f"""
CREATE OR REPLACE VIEW {CATALOG}.hr.v_team_performance_summary
COMMENT 'Aggregated team performance; groups with fewer than 5 reviews are suppressed'
AS SELECT team_id, region, review_period,
  count(*) AS reviews,
  round(avg(rating), 2) AS avg_rating,
  round(avg(goals_met_pct), 1) AS avg_goals_met_pct
FROM {CATALOG}.hr.performance_reviews
GROUP BY team_id, region, review_period
HAVING count(*) >= 5""")

# COMMAND ----------

# DBTITLE 1,Step 11 header
# MAGIC %md
# MAGIC ## 11. Persona check (run this during the demo)
# MAGIC Re-run after changing your group membership. Expected results:
# MAGIC
# MAGIC | You are in | Region rows | `customer_name` / `full_name` | `order_amount` | `invoice_amount` / `base_salary` | `performance_reviews` |
# MAGIC | --- | --- | --- | --- | --- | --- |
# MAGIC | `demo_platform_admins` | AMER + EMEA + APAC | clear | clear | clear | all 600 |
# MAGIC | `demo_sales_amer` | AMER only | masked | clear | NULL | none (unless you manage a team) |
# MAGIC | `demo_finance_emea` | EMEA only | clear | clear | clear | EMEA only (200) |
# MAGIC | `demo_data_eng` | AMER + EMEA + APAC | masked | NULL | NULL | all 600, comments masked |
# MAGIC | no group (manager of T01) | none | masked | NULL | NULL | team T01 only (50) |
# MAGIC
# MAGIC Group membership changes can take a minute to be reflected.

# COMMAND ----------

# DBTITLE 1,Persona check queries
display(spark.sql(membership_sql))

display(spark.sql(f"""
SELECT 'sales.orders' AS tbl, region, count(*) AS rows FROM {CATALOG}.sales.orders GROUP BY region
UNION ALL SELECT 'finance.invoices', region, count(*) FROM {CATALOG}.finance.invoices GROUP BY region
UNION ALL SELECT 'hr.employees', region, count(*) FROM {CATALOG}.hr.employees GROUP BY region
UNION ALL SELECT 'hr.performance_reviews', region, count(*) FROM {CATALOG}.hr.performance_reviews GROUP BY region
UNION ALL SELECT 'sales.region_targets (classic RLS)', region, count(*) FROM {CATALOG}.sales.region_targets GROUP BY region
ORDER BY tbl, region"""))

display(spark.sql(f"""
SELECT c.customer_name, c.contact_email, c.region, o.order_id, o.order_amount, o.gross_margin_pct, o.sales_rep_email
FROM {CATALOG}.sales.orders o JOIN {CATALOG}.sales.customers c USING (customer_id)
ORDER BY o.order_id LIMIT 10"""))

display(spark.sql(f"""
SELECT employee_id, full_name, work_email, national_id, home_address, region, team_id, base_salary
FROM {CATALOG}.hr.employees ORDER BY employee_id LIMIT 10"""))

display(spark.sql(f"""
SELECT review_id, team_id, region, rating, goals_met_pct, bonus_amount, manager_comments
FROM {CATALOG}.hr.performance_reviews ORDER BY review_id LIMIT 10"""))

# COMMAND ----------

# DBTITLE 1,Step 12 header
# MAGIC %md
# MAGIC ## 12. Governance metadata and audit
# MAGIC Everything configured above is queryable, which makes it easy to build a governance coverage dashboard or a CI check.

# COMMAND ----------

# DBTITLE 1,Inspect policies, tags, classification and audit
# Which policies apply to a table (direct + inherited from the catalog)
run(f"SHOW EFFECTIVE POLICIES ON TABLE {CATALOG}.hr.performance_reviews", show=True)
run(f"DESCRIBE POLICY pii_mask ON CATALOG {CATALOG}", show=True)

# All ABAC policy definitions in the catalog
display(spark.sql(f"SELECT * FROM {CATALOG}.information_schema.abac_policy_definitions"))

# Tags auto-applied by Data Classification (class.* system tags) - empty until the scan has run
display(spark.sql(f"""
SELECT schema_name, table_name, column_name, tag_name
FROM {CATALOG}.information_schema.column_tags
WHERE tag_name LIKE 'class.%'
ORDER BY schema_name, table_name, column_name"""))

# Coverage check: PII-tagged columns per table
display(spark.sql(f"""
SELECT schema_name, table_name, count(*) AS pii_columns, collect_list(column_name) AS columns
FROM {CATALOG}.information_schema.column_tags
WHERE tag_name = '{T['pii']}'
GROUP BY schema_name, table_name ORDER BY schema_name, table_name"""))

# Audit trail of governance changes on this catalog (requires access to system.access.audit; data lands with some delay)
try:
    display(spark.sql(f"""
    SELECT event_time, user_identity.email AS actor, action_name, request_params
    FROM system.access.audit
    WHERE service_name = 'unityCatalog'
      AND event_date >= current_date() - INTERVAL 7 DAYS
      AND (lower(action_name) LIKE '%policy%' OR lower(action_name) LIKE '%tag%')
      AND to_json(request_params) LIKE '%{CATALOG}%'
    ORDER BY event_time DESC LIMIT 50"""))
except Exception as e:
    print("system.access.audit not accessible:", str(e)[:200])

# COMMAND ----------

# DBTITLE 1,Cleanup header
# MAGIC %md
# MAGIC ## 13. Cleanup (optional)
# MAGIC Set `CONFIRM_CLEANUP = True` to remove everything. Policies are dropped first, then the catalog, then the governed tags (dropping a governed tag that a policy still references breaks every query in that policy's scope). Account groups are not touched.

# COMMAND ----------

# DBTITLE 1,Cleanup demo assets
CONFIRM_CLEANUP = False

if CONFIRM_CLEANUP:
    for p in ["region_row_filter", "team_row_filter", "pii_mask", "financials_mask_non_sales", "financials_mask_sales"]:
        try:
            run(f"DROP POLICY {p} ON CATALOG {CATALOG}")
        except Exception as e:
            print(f"skip {p}: {str(e)[:120]}")
    run(f"DROP CATALOG IF EXISTS {CATALOG} CASCADE")
    for key in TAG.values():
        try:
            run(f"DROP GOVERNED TAG {key}")
        except Exception as e:
            print(f"skip {key}: {str(e)[:120]}")
else:
    print("Cleanup skipped. Set CONFIRM_CLEANUP = True to drop the demo policies, catalog and governed tags.")
