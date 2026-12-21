author: Oz Oral
id: contact-driver-analytics
categories: snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/cortex-llm-functions, snowflake-site:taxonomy/industry/financial-services
language: en
summary: Find what drives repeat calls and escalations in a financial services contact center with Cortex AI functions and a Next.js app on Snowflake App Runtime, built from a Snowsight workspace on the Snowflake learning environment.
environments: web
status: Published
open in snowflake link: https://app.snowflake.com/templates/?template=contact_driver_analytics&utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=contact-driver-analytics&utm_cta=developer-guides-deeplink
sidebar: true
sidebar_json: snow-packs
fork_repo_link: https://github.com/sfc-gh-ooral/snow-packs/tree/main/packs/contact-driver-analytics

# Find What's Driving Repeat Calls and Escalations

## Overview

**Financial Services · Operations · Snow Packs**

A contact-center leader at Northwind Financial, a fictional firm, sees escalations creeping up but can't tell why. Call reasons, sentiment, and outcomes sit in different places. This example brings them together: a dashboard of weekly volume, sentiment, and escalations by line of business, product, segment, and call reason; a drill-down into individual calls with an AI summary; and an AI-drafted executive summary with recommendations. It helps a team spot which drivers to fix first.

You score, summarize, and label synthetic call transcripts with Cortex AI functions, then explore the results in a Next.js app that you deploy on Snowflake App Runtime from a Snowsight workspace.

This guide is part of Snow Packs, a collection of industry examples. It is adapted from the [Contact Driver Analytics pack](https://github.com/sfc-gh-ooral/snow-packs/tree/main/packs/contact-driver-analytics).

> **Disclaimer.** This is an illustrative example provided as is. It is not an official Snowflake product, is not part of the Snowflake Service, and is not supported by Snowflake Support; Snowflake has no obligation to support your use of it. It contains no customer data: Northwind Financial and every person in the transcripts are fictional, and all data is synthetic. Nothing here is legal, regulatory, compliance, or financial advice. AI output can be wrong; review it before acting on it. Running this example uses Snowflake credits that you pay for. Review and test before any production use.

### At A Glance

| | |
|---|---|
| **Where it runs** | The data runs entirely in the Snowflake learning environment: the `SNOWFLAKE_LEARNING_ROLE` role, the `SNOWFLAKE_LEARNING_WH` warehouse, and the `SNOWFLAKE_LEARNING_DB` database. You don't need `ACCOUNTADMIN`, and you don't create any roles, warehouses, or databases. |
| **Who can open the app** | Only you. It deploys to your personal database, and its queries run on `SNOWFLAKE_LEARNING_WH`. |
| **Time** | About 15 minutes: about a minute for `setup.sql`, and a few minutes for the first deploy to build. |
| **Cost** | Queries run on the X-Small learning warehouse. The app runs on App Runtime compute and stops after 15 idle minutes. Each **Generate Insights** click is one `AI_COMPLETE` call. `cleanup.sql` removes everything. |
| **Story in the data** | Fee Question calls grow from 8.9% to 26.5% of weekly calls over the quarter, and Complaint calls escalate 72.3% of the time in the past month. These numbers hold on this synthetic data set only. |

### Prerequisites

- A paid Snowflake account in a commercial region. [Snowflake App Runtime](https://docs.snowflake.com/en/developer-guide/snowflake-app-runtime/about-snowflake-app-runtime) isn't available on trial accounts or in government regions.
- App Runtime in Snowsight Workspaces enabled for your account. If your workspace shows no **Preview** or **Deploy** buttons for an app, it isn't enabled yet.
- The learning environment, which Snowflake provisions automatically unless an administrator opted out. See [Snowsight templates](https://docs.snowflake.com/en/user-guide/ui-snowsight/snowsight-templates).
- Access to the Cortex AI functions `AI_COMPLETE` (with `llama3.3-70b`) and `AI_CLASSIFY` in your region, or [cross-region inference](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference) enabled.

### What You'll Learn

- How to score sentiment with `AI_COMPLETE` structured output
- How to summarize text with `AI_COMPLETE` and label it with `AI_CLASSIFY`
- How to model weekly contact drivers with views
- How to deploy a Next.js app on Snowflake App Runtime from a Snowsight workspace

### What You'll Need

- Snowsight, with `SNOWFLAKE_LEARNING_ROLE` available
- About 15 minutes, including a few minutes for the first deploy to build

### What You'll Build

- A schema with 2,857 synthetic calls over 13 weeks, each joined to an AI sentiment score, summary, and driver label
- Two views of weekly call drivers and trends
- A Snowflake-branded Next.js app with trends, a contact-drivers table, a call drill-down, and AI-drafted insights

## Walkthrough

The app has a dashboard with three tabs: **Trend Analysis**, **Contact Drivers**, and **AI Insights**. Every card, chart point, bar, and row opens the matching calls, and the filters at the top narrow everything to a line of business and customer segment. These screenshots show the app in **Sample** mode, on the same synthetic data `setup.sql` creates; in your account the header switch shows **Live**.

### Trends

![Dashboard with KPI cards for the latest week (230 calls, average sentiment 0.65, 41 escalations, 15 minute average duration), a 13-week call volume line chart, and a bar chart of calls by line of business](assets/01-dashboard.jpg)

Latest-week calls, sentiment, escalations, and duration, plus 13-week call volume and the share of calls by line of business. The KPIs and trend come from `V_TREND_SUMMARY`, and the line-of-business split from `V_CALL_DRIVER_ANALYSIS`. Sentiment is a per-transcript score from -1 to 1, from `AI_COMPLETE` structured output.

### Contact Drivers

![Top Contact Drivers table for the last 4 weeks with line of business, product, segment, caller type, call count, AI sentiment, and resolution rate](assets/02-contact-drivers.jpg)

The last 4 weeks by line of business, product, segment, and caller type, with volume, AI sentiment, and resolution rate, read from `V_CALL_DRIVER_ANALYSIS`. Select a row to see its calls.

### Call Drill-Down

![Escalated calls dialog with a complaint call open, showing a negative sentiment score of -1.000, an AI driver label of Service complaint, an AI summary, and the full synthetic transcript](assets/03-call-detail.jpg)

Select any card, chart point, or row to list its calls, then open one for the transcript, sentiment, AI summary, and AI driver label from `CALL_TRANSCRIPTS`. The summary and sentiment come from `AI_COMPLETE`, and the driver label from `AI_CLASSIFY`, all computed once in `setup.sql`.

### AI Insights

![AI Insights tab with an executive summary, four key findings, and recommendations for the past month](assets/04-ai-insights.jpg)

An executive summary, four findings, and four recommendations from `AI_COMPLETE` (`llama3.3-70b`, structured output), built only from aggregated totals by line of business and call reason. In Sample mode the text is scripted from the same totals and labeled as a sample.

## How It Works

| Step | What happens | Snowflake features |
|---|---|---|
| **Generate** | `setup.sql` creates 2,857 synthetic calls over 13 weeks from 10 fictional transcripts. A seeded hash makes the numbers identical on every run. | SQL UDFs, `GENERATOR` |
| **Enrich** | Each transcript gets a sentiment score, a two-sentence summary, and a contact-driver label, stored in `TRANSCRIPT_AI` and joined into `CALL_TRANSCRIPTS`. | `AI_COMPLETE`, `AI_CLASSIFY` |
| **Aggregate** | Two views roll calls up by week and by line of business, product, segment, and caller type. | Views |
| **Explain** | On demand, the app totals the selected window and asks the model for a summary, findings, and recommendations in a fixed JSON shape. Request values are bind variables. | `AI_COMPLETE` with `response_format` |
| **Run** | The app deploys from a Snowsight workspace to your personal database, runs as `SNOWFLAKE_LEARNING_ROLE`, and queries on `SNOWFLAKE_LEARNING_WH`. | Snowflake App Runtime, learning environment |

## Open The Template

The app and its setup scripts come as a Snowsight template, so there's nothing to download or install.

1. Select **Open in Snowflake** at the top of this guide, or open the [Contact Driver Analytics template](https://app.snowflake.com/templates/?template=contact_driver_analytics&utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=contact-driver-analytics&utm_cta=developer-guides-deeplink) directly.
2. Sign in to your Snowflake account if prompted.

Snowsight creates a `Contact Driver Analytics` folder in your **Snowflake Learning Workspace**. To come back to it later, open [your Contact Driver Analytics project](https://app.snowflake.com/_deeplink/#/workspaces/ws/USER%24/PUBLIC/Snowflake%20Learning%20Workspace/Contact%20Driver%20Analytics/README.md?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=contact-driver-analytics&utm_cta=developer-guides-deeplink). The folder contains:

- `setup.sql`: creates the data, the Cortex enrichment, and the views the app reads
- `cleanup.sql`: removes the app and the data
- `app.yml`: where the app deploys, and how Snowflake installs, builds, and runs it
- `app/`, `components/`, `lib/`: the Next.js app

## Check The Environment

Open a new SQL file in the template's folder and confirm the learning environment exists:

```sql
SHOW DATABASES LIKE 'SNOWFLAKE_LEARNING_DB';
SHOW WAREHOUSES LIKE 'SNOWFLAKE_LEARNING_WH';
SHOW ROLES LIKE 'SNOWFLAKE_LEARNING_ROLE';
```

If these return no rows, your administrator opted out of the learning environment. An `ACCOUNTADMIN` can provision it with the SQL in [Snowsight templates](https://docs.snowflake.com/en/user-guide/ui-snowsight/snowsight-templates).

## Load The Data

Open `setup.sql` in the workspace and select **Run all**. It takes about a minute.

It starts by switching to the learning environment and creating one schema named after you, because every user of the learning environment shares one role and one database:

```sql
USE ROLE SNOWFLAKE_LEARNING_ROLE;
USE SECONDARY ROLES NONE;
USE WAREHOUSE SNOWFLAKE_LEARNING_WH;

SET pack_schema = 'SNOWFLAKE_LEARNING_DB.' || REGEXP_REPLACE(UPPER(CURRENT_USER()), '[^A-Z0-9_]', '_') || '_CONTACT_DRIVER_ANALYTICS';
CREATE SCHEMA IF NOT EXISTS IDENTIFIER($pack_schema) COMMENT = 'Contact Driver Analytics example (synthetic data)';
USE SCHEMA IDENTIFIER($pack_schema);
```

`USE SECONDARY ROLES NONE` makes sure everything runs with the learning role's privileges only, so what works for you also works for other learning-environment users. Objects in `SNOWFLAKE_LEARNING_DB` are owned by `SNOWFLAKE_LEARNING_ROLE`, which other users in your account can also use, so don't load anything you wouldn't share with them.

It then creates the synthetic data:

- `TRANSCRIPT_TEMPLATES`: 10 fictional call transcripts, one per call reason
- `SYN_XS`, `SYN_HASH`, `SYN_IDX`: SQL functions for a deterministic hash, so everyone gets the same calls
- `CALLS`: 2,857 synthetic calls from 2026-08-17 to 2026-11-15, each pointing at a template

## Enrich With Cortex

Every call reuses one of the 10 templates, so `setup.sql` scores each template once, which gives the same result as scoring every call at a fraction of the cost:

```sql
CREATE OR REPLACE TABLE TRANSCRIPT_AI COMMENT = 'Cortex AI outputs per transcript template' AS
SELECT
  TEMPLATE_ID,
  LEAST(GREATEST(AI_COMPLETE(
    model => 'llama3.3-70b',
    prompt => 'Rate the overall caller sentiment in this contact-center call, from -1.0 (very negative) to 1.0 (very positive). '
      || 'Weigh how the caller felt during the call, not only how it ended.\n\n' || TRANSCRIPT,
    model_parameters => {'temperature': 0},
    response_format => TYPE OBJECT(score FLOAT)
  ):score::FLOAT, -1), 1) AS SENTIMENT_SCORE,
  AI_COMPLETE(
    'llama3.3-70b',
    'Summarize this contact-center call for a supervisor in at most two sentences: what the caller needed and how the call ended. '
      || 'Do not include names, account numbers, or other personal details. Reply with the summary only.\n\n' || TRANSCRIPT,
    {'temperature': 0, 'max_tokens': 120}
  )::VARCHAR AS AI_SUMMARY,
  AI_CLASSIFY(
    TRANSCRIPT,
    ['Account servicing', 'Money movement', 'Fees and pricing', 'Digital access issue', 'Service complaint', 'Advice and planning'],
    {'task_description': 'Classify the main reason a customer called a financial services contact center'}
  ):labels[0]::VARCHAR AS AI_DRIVER
FROM TRANSCRIPT_TEMPLATES;
```

- `AI_COMPLETE` with `response_format` returns a typed object, so the sentiment score is always a number. `LEAST` and `GREATEST` clamp it to -1 to 1.
- The summary prompt tells the model to leave out names and account numbers.
- `AI_CLASSIFY` maps each transcript to one of six business drivers.

The enrichment is a snapshot. If the data changes, re-run `setup.sql`, or turn the enrichment into a dynamic table or a scheduled task.

## Check The Results

`setup.sql` then joins the AI outputs onto every call in `CALL_TRANSCRIPTS` and creates the two views the app reads:

- `V_CALL_DRIVER_ANALYSIS`: weekly totals by line of business, product, segment, and caller type
- `V_TREND_SUMMARY`: weekly calls, sentiment, escalations, escalation rate, and duration

It ends with two checks. You should see 2,857 calls over 13 weeks, and one row per call reason with its sentiment, AI driver, and AI summary. On this synthetic data, Fee Question is the largest driver, and Complaint calls escalate about 70% of the time, with Technical Support around 30%. These numbers hold on this synthetic data set only. AI labels and summaries can vary slightly between runs and regions.

## Deploy The App

With [your Contact Driver Analytics project](https://app.snowflake.com/_deeplink/#/workspaces/ws/USER%24/PUBLIC/Snowflake%20Learning%20Workspace/Contact%20Driver%20Analytics/README.md?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=contact-driver-analytics&utm_cta=developer-guides-deeplink) open in the workspace, select **Deploy**. Snowflake uploads the project, installs and builds it with the commands in `app.yml`, and starts the app at its own URL. The first deploy takes a few minutes.

`app.yml` deploys the app as `CONTACT_DRIVER_ANALYTICS` in your personal database, runs it as the learning role, and runs its queries on the learning warehouse:

```yaml
version: 2
runtime: node
name: CONTACT_DRIVER_ANALYTICS
database: USER$
schema: PUBLIC
query_warehouse: SNOWFLAKE_LEARNING_WH
execute_as_role: SNOWFLAKE_LEARNING_ROLE
auto_suspend_secs: 900
```

`execute_as_role` makes the app's queries run as `SNOWFLAKE_LEARNING_ROLE`, whatever role you have selected when you select **Deploy**. It's set when the app is first created; to change it later, run `cleanup.sql` and deploy again.

The app stops after 15 idle minutes and starts again on the next visit. Every copy of this project deploys as `CONTACT_DRIVER_ANALYTICS`, so deploying a second copy replaces the first. To keep both, change `name` in the second copy's `app.yml` first.

The app reads only the schema `setup.sql` created. `lib/snowflake.ts` connects to `SNOWFLAKE_LEARNING_DB` on `SNOWFLAKE_LEARNING_WH` and selects `<your user name>_CONTACT_DRIVER_ANALYTICS`. The deployed app runs under its own service identity, so it reads your user name from its personal database (`USER$<your user name>`) rather than from `CURRENT_USER()`. Every request value reaches SQL as a bind variable.

## Explore The App

When the deploy finishes, open the app from the **Deploy** menu. The header switch shows **Live** when the app reads your Snowflake data, or **Sample** for the built-in synthetic copy. The [Walkthrough](#walkthrough) describes each screen.

Each click on **Generate Insights** is one `AI_COMPLETE` call, so it uses Cortex credits.

## Clean Up

When you're done, open `cleanup.sql` and select **Run all**. It removes the app, its build packages, and your schema, and leaves the learning environment in place:

```sql
DROP APPLICATION SERVICE IF EXISTS USER$.PUBLIC.CONTACT_DRIVER_ANALYTICS;
DROP ARTIFACT REPOSITORY IF EXISTS USER$.PUBLIC.CONTACT_DRIVER_ANALYTICS_REPO;

USE ROLE SNOWFLAKE_LEARNING_ROLE;
USE SECONDARY ROLES NONE;
SET pack_schema = 'SNOWFLAKE_LEARNING_DB.' || REGEXP_REPLACE(UPPER(CURRENT_USER()), '[^A-Z0-9_]', '_') || '_CONTACT_DRIVER_ANALYTICS';
DROP SCHEMA IF EXISTS IDENTIFIER($pack_schema) CASCADE;
```

None of this can be undone, but you can run `setup.sql` and deploy again at any time.

## Conclusion And Resources

You enriched synthetic contact-center transcripts with Cortex AI functions and deployed a Next.js app on Snowflake App Runtime to explore the drivers behind call volume and escalations, with every query on the learning environment.

Known limitations of this example:

- Every call reuses one of 10 transcripts, so all calls of a given reason share a sentiment score, summary, and driver label.
- The data covers 2026-08-17 to 2026-11-15. Time windows count back from the latest call, not from today.
- AI insights see only aggregated totals, so they can't explain a driver beyond those numbers.
- The app runs with owner's rights and has no row-level security. Don't adapt it to real customer data without adding access controls.

To adapt it to your own data, try prompts like these in Cortex Code:

- "Explain this example's data model and map `CALL_TRANSCRIPTS` to my contact-center tables without changing any objects. Propose a least-privilege role and a validation plan first."
- "Replace the template-level enrichment with per-call `AI_COMPLETE` and `AI_CLASSIFY` on my transcript table, as an incremental dynamic table, and estimate the token cost for my daily call volume."

### What You Learned

- Scoring sentiment with `AI_COMPLETE` structured output
- Summarizing and labeling text with `AI_COMPLETE` and `AI_CLASSIFY`
- Modeling weekly contact drivers with views
- Deploying a Next.js app on Snowflake App Runtime from a Snowsight workspace

### Resources

- [Contact Driver Analytics template](https://app.snowflake.com/templates/?template=contact_driver_analytics&utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=contact-driver-analytics&utm_cta=developer-guides-deeplink)
- [Contact Driver Analytics pack](https://github.com/sfc-gh-ooral/snow-packs/tree/main/packs/contact-driver-analytics)
- [Snow Packs](https://sfc-gh-ooral.github.io/snow-packs/)
- [Snowflake App Runtime](https://docs.snowflake.com/en/developer-guide/snowflake-app-runtime/about-snowflake-app-runtime)
- [Develop Snowflake App Runtime apps in Snowsight Workspaces](https://docs.snowflake.com/en/developer-guide/snowflake-app-runtime/workspaces)
- [AI_COMPLETE](https://docs.snowflake.com/en/sql-reference/functions/ai_complete)
- [AI_CLASSIFY](https://docs.snowflake.com/en/sql-reference/functions/ai_classify)
- [Snowsight templates and the learning environment](https://docs.snowflake.com/en/user-guide/ui-snowsight/snowsight-templates)
