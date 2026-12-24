author: Colin Mattimore, Ashwin Proddutoor
id: ai-cost-dashboard
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/solution-center/certification/community-sourced, snowflake-site:taxonomy/product/ai
language: en
summary: Build a unified cost reporting dashboard for all Snowflake Cortex AI services with dynamic tiered pricing and a Cortex Analyst chatbot.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfquickstarts/issues
tags: Getting Started, Cortex, AI, Streamlit, Cost Management, Cortex Analyst

# Cortex AI Cost Dashboard
<!-- ------------------------ -->
## Overview
Duration: 2

A unified cost reporting dashboard for all Snowflake Cortex AI services, with dynamic tiered pricing based on account configuration and a Cortex Analyst chatbot.

This dashboard aggregates usage data from Cortex AI service views in `SNOWFLAKE.ACCOUNT_USAGE` into local tables for fast querying, computes dollar costs using a **service-tier and region-based pricing model**, then visualizes the data in a Streamlit app with an integrated Cortex Analyst chatbot.

### Prerequisites
- A Snowflake role with access to the required `SNOWFLAKE.ACCOUNT_USAGE` views and permission to create the demo objects and run tasks
- An existing warehouse that your role can use
- For manual setup, [Snowflake CLI](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) with a configured connection to upload the app files
- Streamlit in Snowflake (SiS) enabled

### What You'll Learn
- How to aggregate Cortex AI usage data across services
- How to model tiered, region-based pricing for Cortex services
- How to build a Streamlit-in-Snowflake dashboard with an integrated Cortex Analyst chatbot

### What You'll Build
- 15 Snowflake tables (1 unified summary + 1 user costs + 13 detail tables)
- 2 reference tables for tiered credit rates and per-model token rates
- 2 stored procedures with dynamic pricing logic
- 2 daily refresh tasks
- A Streamlit dashboard with a Cortex Analyst chatbot

<!-- ------------------------ -->
## Pricing Model
Duration: 3

### Service Tiers

Services are classified into two tiers:

| Tier | Services |
|------|----------|
| AI_SERVICES | Cortex Code CLI, Cortex Code Snowsight, Cortex Agent, Snowflake Intelligence |
| STANDARD | All other services (AISQL, Analyst, Search, Document Processing, etc.) |

### Credit Rates (CREDIT_BASE_RATES table) - Customize with your account pricing

| Service Tier | Region Type | Base Rate | Tier Discount | Effective Rate | Period |
|--------------|-------------|-----------|---------------|----------------|--------|
| AI_SERVICES | GLOBAL | $2.00 | `{{AI_TIER_DISCOUNT_PCT}}`% | varies | 2026-04-01 onwards |
| AI_SERVICES | REGIONAL | $2.20 | `{{AI_TIER_DISCOUNT_PCT}}`% | varies | 2026-04-01 onwards |
| TRADITIONAL | ANY | `{{CREDIT_RATE}}` | 0% | `{{CREDIT_RATE}}`/credit | 2026-04-01 onwards |
| TRADITIONAL | ANY | `{{HISTORICAL_CREDIT_RATE}}` | 0% | `{{HISTORICAL_CREDIT_RATE}}`/credit | 2025-01-01 to 2026-03-31 |

### Region Detection

At refresh time, the stored procedures run `SHOW PARAMETERS LIKE 'CORTEX_ENABLED_CROSS_REGION' IN ACCOUNT`. This applies to **AI_SERVICES tier only** — STANDARD services use a flat rate regardless of cross-region setting:

| Parameter Value | Region Type |
|-----------------|-------------|
| `ANY_REGION`, `AWS_GLOBAL`, `GCP_GLOBAL`, `AZURE_GLOBAL` | GLOBAL |
| Any other value | REGIONAL |

### Cost Formula

- **AI_SERVICES tier**: `COST_USD = CREDITS × BASE_RATE × (1 - TIER_DISCOUNT_PCT / 100)` (rate depends on GLOBAL/REGIONAL)
- **STANDARD tier**: `COST_USD = CREDITS × BASE_RATE` (flat rate, no region classification)
- **REST API**: `COST_USD = (INPUT_TOKENS × INPUT_RATE + OUTPUT_TOKENS × OUTPUT_RATE) / 1,000,000 × (1 - DISCOUNT_PCT/100)` from `REST_API_TOKEN_RATES` table (per Snowflake Credit Consumption Table 6(c))

<!-- ------------------------ -->
## Cortex AI Services Covered
Duration: 1

| Service | Description | Cost Basis |
|---------|-------------|------------|
| CORTEX_AISQL | AI SQL functions (COMPLETE, EXTRACT, SUMMARIZE, etc.) | Credits (STANDARD) |
| CORTEX_ANALYST | Text-to-SQL natural language queries | Credits (STANDARD) |
| CORTEX_DOCUMENT_PROCESSING | Document parsing and extraction | Credits (STANDARD) |
| CORTEX_FINE_TUNING | Model fine-tuning | Credits (STANDARD) |
| CORTEX_FUNCTIONS_QUERY | Per-query LLM function details | Credits (STANDARD) |
| CORTEX_PROVISIONED_THROUGHPUT | PTU consumption | Credits (STANDARD) |
| CORTEX_REST_API | REST API calls | $ per 1M tokens |
| CORTEX_SEARCH | Cortex Search daily usage | Credits (STANDARD) |
| CORTEX_SEARCH_SERVING | Search serving costs | Credits (STANDARD) |
| DOCUMENT_AI | Document AI extraction | Credits (STANDARD) |
| CORTEX_CODE_CLI | Cortex Code CLI usage | Credits (AI_SERVICES) |
| CORTEX_CODE_SNOWSIGHT | Cortex Code Snowsight usage | Credits (AI_SERVICES) |
| CORTEX_AGENT | Cortex Agent invocations | Credits (AI_SERVICES) |
| SNOWFLAKE_INTELLIGENCE | Snowflake Intelligence queries | Credits (AI_SERVICES) |

<!-- ------------------------ -->

## Setup option A (via Cortex Code skill): 
Duration: 15
1. Download the repo from the FORK REPO link above. Open the repo in Cortex Code CLI or Cortex Code Desktop and give the following prompt, "Use the skill to deploy the ai cost dashboard." Follow the prompts to input your account specific parameters. Deploy.


## Setup option B (manual): Run the SQL Setup Script
Duration: 10

Use a dedicated role with `CREATE DATABASE` and `EXECUTE TASK` on the account and `USAGE` on the warehouse.

Ask your administrator to check access to the `SNOWFLAKE.ACCOUNT_USAGE` views in `setup.sql`, including `QUERY_HISTORY` and `USERS` as well as the AI usage views. Use [Snowflake database roles](https://docs.snowflake.com/en/sql-reference/account-usage) to limit access to the views you need. `IMPORTED PRIVILEGES` on the `SNOWFLAKE` database also provides access but includes other sensitive views.

The initial 365-day load and both daily tasks use warehouse credits.

1. Download [`setup.sql`](https://github.com/Snowflake-Labs/sfquickstarts/blob/master/site/sfguides/src/ai-cost-dashboard/assets/setup.sql) from this guide's assets folder and open your copy in a text editor.
2. Replace the `CREATE DATABASE IF NOT EXISTS` and `CREATE SCHEMA IF NOT EXISTS` lines at the top with this block.
   ```sql
   USE WAREHOUSE {{WAREHOUSE}};
   CREATE DATABASE {{DATABASE}};
   CREATE SCHEMA {{DATABASE}}.{{SCHEMA}};
   USE SCHEMA {{DATABASE}}.{{SCHEMA}};
   SELECT CURRENT_ROLE(), CURRENT_WAREHOUSE(), CURRENT_DATABASE(), CURRENT_SCHEMA();
   ```
3. Replace every occurrence of these six placeholders, including the braces. All six are required.

   | Placeholder | Replace with | Example |
   |-------------|--------------|---------|
   | `{{DATABASE}}` | Name for a new database used only by this demo | `AI_COST_DEMO` |
   | `{{SCHEMA}}` | Name for a new schema, not `PUBLIC` | `AI_COSTS` |
   | `{{WAREHOUSE}}` | Name of your existing warehouse | `COMPUTE_WH` |
   | `{{CREDIT_RATE}}` | Your standard rate from 2026-04-01, in USD per credit | `2.88` |
   | `{{HISTORICAL_CREDIT_RATE}}` | Your standard rate from 2025-01-01 to 2026-03-31, in USD per credit | `3.01` |
   | `{{AI_TIER_DISCOUNT_PCT}}` | Your AI Services discount, as a percentage from 0 to 100 | `10` for 10%, `0` for none |

   The rates and discount are examples. Use the values from your contract. Enter numbers only, without `$`, `%` or quotes. For names, use letters, digits and underscores, and start with a letter.
4. Search the file for `{{`. There should be no matches.

### Run the script

> **Warning:** `setup.sql` uses `CREATE OR REPLACE` without database or schema names. In the wrong schema, it replaces any tables, procedures and tasks with the same names. Running it again also replaces the demo tables. To update data later, use the refresh procedures.

1. Open a new Snowflake worksheet, select your setup role and paste the edited script.
2. Run only the block you added, one statement at a time. Stop if any statement fails. If the database already exists, choose another name and replace it throughout the script.
3. Confirm that the last statement returns your role, warehouse, new database and new schema.
4. In the same worksheet, select from `CREATE OR REPLACE TABLE CORTEX_AI_UNIFIED_COSTS` to the end of the script. Run only the selection. **Run All** would repeat the database creation step.

### Verify the setup

Replace the placeholders in the remaining SQL examples with the same values, then run:

```sql
SELECT SERVICE_TIER, REGION_TYPE, BASE_RATE_PER_CREDIT, TIER_DISCOUNT_PCT,
       EFFECTIVE_START_DATE, EFFECTIVE_END_DATE
FROM {{DATABASE}}.{{SCHEMA}}.CREDIT_BASE_RATES;

SHOW TASKS IN SCHEMA {{DATABASE}}.{{SCHEMA}};
```

Expect four rows. The two `AI_SERVICES` rows show the global and regional rates with your discount. The two `TRADITIONAL` rows show your current and historical rates with zero discount.

Both daily tasks should show `started`. In Query History, confirm that `CALL REFRESH_CORTEX_AI_COSTS(365)` and `CALL REFRESH_USER_AI_COSTS(365)` both succeeded. If execution stops at either call, the script may not create the upload stage or the two tasks. Check the error in Query History before continuing.

An account with no recorded usage can have an empty dashboard.

<!-- ------------------------ -->
## Setup: Deploy the Streamlit App
Duration: 5

These steps continue the manual setup. `PUT` does not run in a Snowflake worksheet, so use Snowflake CLI.

1. Download [`streamlit_app.py`](https://github.com/Snowflake-Labs/sfquickstarts/blob/master/site/sfguides/src/ai-cost-dashboard/assets/streamlit_app.py) and [`cortex_ai_costs_model.yaml`](https://github.com/Snowflake-Labs/sfquickstarts/blob/master/site/sfguides/src/ai-cost-dashboard/assets/cortex_ai_costs_model.yaml). Keep both file names.
2. In `cortex_ai_costs_model.yaml`, replace every `{{DATABASE}}` and `{{SCHEMA}}` with the values you used in `setup.sql`. Search for `{{` and confirm there are no matches. `streamlit_app.py` needs no changes.
3. Save the following SQL as `deploy.sql`. Replace the placeholders and both file paths.

```sql
CREATE STAGE IF NOT EXISTS {{DATABASE}}.{{SCHEMA}}.STREAMLIT_STAGE;

PUT file:///path/to/streamlit_app.py @{{DATABASE}}.{{SCHEMA}}.STREAMLIT_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE;
PUT file:///path/to/cortex_ai_costs_model.yaml @{{DATABASE}}.{{SCHEMA}}.STREAMLIT_STAGE OVERWRITE=TRUE AUTO_COMPRESS=FALSE;

CREATE OR REPLACE STREAMLIT {{DATABASE}}.{{SCHEMA}}.CORTEX_AI_COST_DASHBOARD
  ROOT_LOCATION='@{{DATABASE}}.{{SCHEMA}}.STREAMLIT_STAGE'
  MAIN_FILE='/streamlit_app.py'
  QUERY_WAREHOUSE='{{WAREHOUSE}}'
  TITLE='Cortex AI Cost Dashboard';

LIST @{{DATABASE}}.{{SCHEMA}}.STREAMLIT_STAGE;
SHOW STREAMLITS LIKE 'CORTEX_AI_COST_DASHBOARD' IN SCHEMA {{DATABASE}}.{{SCHEMA}};
```

4. Run the file with your Snowflake CLI connection and setup role.

```bash
snow sql -f deploy.sql --connection <connection_name> --role <setup_role>
```

Check that both files appear on the stage and the app appears in the schema. Open `CORTEX_AI_COST_DASHBOARD` in Snowsight.

<!-- ------------------------ -->
## Using the Dashboard
Duration: 5

### Dashboard Features

- **KPI Metrics**: Total credits, total cost ($), tokens, requests, services used, active days, active users
- **Credit Distribution by Category**: Metric cards showing cost breakdown per service category
- **Month over Month Costs**: Bar chart with credit and dollar tooltips
- **Daily Credit Trend**: Area chart showing usage over time
- **Credits by Service**: Bar chart per service
- **Tokens by Model**: Pie chart showing top 10 models by token consumption

### Detailed Data Tabs

| Tab | Description |
|-----|-------------|
| Unified Summary | Aggregated costs by date, service, and model |
| By Service | Costs grouped by service category |
| By Model | Costs grouped by AI model |
| By User | Per-user cost breakdown with drill-down to individual queries |
| Cortex Agent | Costs by agent name (nulls shown as 'API CALL'), with daily detail |
| Snowflake Intelligence | Costs by SI name (nulls shown as 'API CALL'), with daily detail |
| Cortex Code | Credits by user for the last 30 days — Snowsight grid on top, CLI grid below |

### Cortex Analyst Chatbot

The dashboard includes an integrated Cortex Analyst chatbot at the bottom, powered by a semantic model (`cortex_ai_costs_model.yaml`). Ask natural language questions about your AI costs, e.g.:
- "What is the total cost in dollars over the last 30 days?"
- "Which service has the highest credit usage this month?"
- "Show me daily costs for Cortex Agent"

### Sidebar Controls

- **Time Range**: Filter by last 7/14/30/60/90/365 days or custom range
- **Service Categories**: Filter by specific service types
- **Refresh Data**: Click to call both stored procedures and pull latest data

<!-- ------------------------ -->
## Refreshing Data
Duration: 5

```sql
CALL {{DATABASE}}.{{SCHEMA}}.REFRESH_CORTEX_AI_COSTS(N); -- # of days
CALL {{DATABASE}}.{{SCHEMA}}.REFRESH_USER_AI_COSTS(N); -- # of days
```

### Scheduled Refresh

Two tasks run automatically at 6 AM UTC on `{{WAREHOUSE}}`. Each refreshes the last 7 days:

- `REFRESH_CORTEX_AI_COSTS_DAILY` updates the unified and detail tables.
- `REFRESH_USER_AI_COSTS_DAILY` updates the per-user costs.

<!-- ------------------------ -->
## Clean Up
Duration: 1

To stop the scheduled refreshes, suspend the two demo tasks. Use the role that created them, and replace the placeholders with the database and schema you deployed to.

```sql
ALTER TASK {{DATABASE}}.{{SCHEMA}}.REFRESH_CORTEX_AI_COSTS_DAILY SUSPEND;
ALTER TASK {{DATABASE}}.{{SCHEMA}}.REFRESH_USER_AI_COSTS_DAILY SUSPEND;

SHOW TASKS IN SCHEMA {{DATABASE}}.{{SCHEMA}};
```

Confirm that both tasks show state `suspended`. This keeps the dashboard and its data, which still use storage. Opening the dashboard or refreshing it manually still uses warehouse credits. To restart a schedule, run the same `ALTER TASK` statement with `RESUME`.

<!-- ------------------------ -->
## Conclusion And Resources
Duration: 1

You've built an end-to-end Cortex AI cost dashboard with tiered pricing and a Cortex Analyst chatbot.

### What You Learned
- Aggregating Cortex AI usage from `SNOWFLAKE.ACCOUNT_USAGE`
- Modeling tiered, region-based pricing for Cortex services
- Building a Streamlit-in-Snowflake dashboard with Cortex Analyst

### Related Resources
- [Cortex AI Documentation](https://docs.snowflake.com/en/guides-overview-ai-features)
- [Streamlit in Snowflake](https://docs.snowflake.com/en/developer-guide/streamlit/about-streamlit)
- [Cortex Analyst](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst)
