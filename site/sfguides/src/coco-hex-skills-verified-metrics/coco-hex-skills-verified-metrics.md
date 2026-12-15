author: Naveen Thomas, Rachel Herrera
id: coco-hex-skills-verified-metrics
language: en
summary: Use the Hex skills in Snowflake CoCo to reconcile units and metric definitions in Snowflake before Hex builds the app, so the numbers on the dashboard mean what the labels say.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/coco, snowflake-site:taxonomy/snowflake-feature/external-collaboration
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfquickstarts/issues
tags: Snowflake CoCo, Hex, Agent Skills, Data Quality, Data Applications, Partner Integrations

# Catch Wrong Metrics Before They Reach Your Dashboard with Snowflake CoCo and Hex
<!-- ------------------------ -->
## Overview
Duration: 5

Imagine you run programming across two streaming channels. Your weekly report says Beacon delivered 1,050 watch hours and Aurora delivered 87.5. The two channels are similar in size, so a 12x gap doesn't pass the sniff test. You know something is off. You just don't know what.

So you start digging. You open the report's SQL, then the join, then each vendor's feed, and eventually you find it:

- Aurora's feed reports viewing time in **minutes**, and Beacon's reports it in **seconds**. The report treats both as minutes, so Beacon looks **60 times** bigger than it is.
- While you're in there, you notice the audience total adds up daily unique viewers. Five people watching on each of fourteen days gives you **seventy viewer-days, not seventy people**.

Neither fix is hard. Finding them is. You've spent an afternoon on two lines of SQL, and the next person who opens the report has no record of what you found.

AI app builders have made the experience part fast. You can describe a dashboard and get one in a couple of minutes. But building faster on unchecked numbers only gets you to the "this doesn't look right" moment sooner. The slow part was never the layout. It's working out what the numbers underneath actually mean, and writing it down so nobody has to work it out again.

In this quickstart, **Snowflake CoCo**, using the **Hex skills**, prepares and proves the data in Snowflake. **Hex** then builds the app on top of numbers that have already been checked. You'll do it in six prompts.

> Positive : The streaming example uses deliberately small synthetic feeds, so every assumption can be inspected by hand. There's no customer data in it. The second example uses `SNOWFLAKE_SAMPLE_DATA.TPCH_SF1`, which is available in every Snowflake account.

### What You'll Build
- A Hex project with a verified `REVENUE_MONTHLY` dataframe from TPC-H sample data
- A Hex generative app built from a written metric contract, with its export checked by CoCo
- A reconciled StreamPulse dataset that shows why the legacy report picked the wrong channel

### What You'll Learn
- How to install the Hex skills in Snowflake CoCo and run a preflight against your Hex workspace
- How to write a metric contract (grain, units, KPI formulas, filters) before an app is built
- How to reconcile two sources that disagree by going back to the raw tables
- How to check a generated app's export and ask a question the data can't answer

### What You'll Need
- A [Snowflake account](https://signup.snowflake.com/) with access to `SNOWFLAKE_SAMPLE_DATA` and a warehouse (an X-Small is enough)
- [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code-cli) installed and connected to your Snowflake account
- A [Hex account](https://hex.tech/) on the **Team plan** or higher, with a Snowflake [data connection](https://learn.hex.tech/docs/connect-to-data/data-connections/setup-guides/connect-to-snowflake). Threads and the Hex CLI require the Team plan.
- macOS or Linux for the Hex CLI

<!-- ------------------------ -->
## Key Terms
Duration: 3

**Snowflake CoCo** is Snowflake's coding agent. It runs in your terminal, writes and runs SQL against your Snowflake connection, and calls other command-line tools, including the Hex CLI.

**The Hex CLI** manages Hex projects, cells, runs, data connections, and workspace resources from the command line. This can be used directly with CoCo to automate Hex workflows, create and modify notebook cells, trigger project runs, and inspect workspace state.

**A skill** is a packaged set of instructions, checks and commands that CoCo loads for a specific kind of job. Think of it as a runbook the agent actually follows. Hex publishes its skills on GitHub in [`hex-inc/hex-skills`](https://github.com/hex-inc/hex-skills/tree/main/snowflake-coco): a `hex` router plus eight sub-skills for things like project management, notebook authoring and context.

**A metric contract** (or build brief) is the written definition of what you're about to show: the grain of each table, the units of each column, the formula for each KPI, which filters apply, and what the result should be. It's what you'd normally keep in someone's head, written down where both the agent and the reviewer can check it.

**A generative app** is a Hex data app that a Hex agent thread builds from a description. You describe what the audience needs, and Hex picks the layout, components and interactions.

### Things I Had to Figure Out Along the Way

A few things weren't obvious, and they cost me time:

- **Removing a GitHub skill needs its source ID, not its URL.** `cortex skill remove https://github.com/...` quietly does nothing. You need `cortex skill remove "github:hex-inc/hex-skills#main"`. I only noticed because I wanted a clean install for each rehearsal and the skills kept showing up.
- **Don't build the Hex project URL yourself.** `hex thread get` returns a `url` field. Use that one. When the agent tried to assemble the link from IDs, it sometimes got the path wrong.
- **"Rows returned" is not "row count."** A query preview is capped, and a capped preview looks exactly like a complete result. I now ask for the total count explicitly every time.
- **Keep helper cells out of the project you hand to Hex.** In one run, an extra row-count cell made the whole project run fail with `ERRORED` and no detail. Snowflake showed every query succeeding. Once I removed that cell, the run completed in seconds. Check counts with `hex cell run <cellId> --with-output` instead: its `totalRows` is exact even when the preview is capped at 50 rows.
- **Match cells by content, not by the ID the CLI returned.** The project export can list the same cell under a different ID, so check `dataAppCellIds` against the SQL cell in the export.

<!-- ------------------------ -->
## Who Does What
Duration: 2

Hex already knows how to build a good analytical experience. We're not trying to rebuild that inside CoCo. The split looks like this:

| CoCo + the Hex skill | Hex |
|---|---|
| Preflight: Hex CLI version, auth, workspace | The native generative app builder |
| Pins the approved connection and source tables | Layout, filters, charts and empty states |
| Writes the metric contract and build brief | Threads for follow-up questions |
| Reconciles the numbers *before* the build and checks the export *after* | The place people explore, refine and present |

The skill makes the workflow repeatable. Identify the right connection, record the grain and units, reconcile the metrics, and only then build.

### Why Not Just Let Hex Do All of It?

That was my first question too. Hex's agent writes good SQL and reasons well about data, and for plenty of questions it doesn't need any help. The skill isn't covering for something Hex is missing. What it adds is a *fixed order of steps* with checks between them, run from the place where the Snowflake work happens. That means:

- the connection is pinned, so the app can't quietly bind to a different warehouse or account
- definitions get written down before the build, so they can be reviewed
- the agent that built the numbers isn't the only thing checking them

I also looked at two other approaches. **dbt tests** are great once you know which assertions to write, but they won't tell you that Beacon's column is in seconds. Someone still has to find that out first. **A semantic layer** is where definitions like these should eventually live, but setting one up is a project of its own, and you still need the reconciliation done before you can trust what goes into it. The skill workflow sits in between: you can use it today, it leaves a written contract behind, and that contract can later feed a semantic layer.

<!-- ------------------------ -->
## Install the Hex Skills
Duration: 5

Every prompt in this guide goes into Snowflake CoCo as-is, except Prompt 6, which goes into Hex Threads. Replace `<your Hex connection>` with the name of the Hex data connection that points at your Snowflake account.

### Prompt 1: Install the Skill and Hex CLI

> **"Add the Hex CLI using these docs https://learn.hex.tech/docs/api-integrations/cli and then install the skills from https://github.com/hex-inc/hex-skills/tree/main/snowflake-coco and show me which skills were installed."**

CoCo runs `cortex skill add`, registers the GitHub source and lists nine skills: `hex` plus its eight sub-skills.

### Prompt 2: Preflight

> **"Use the hex skill. Run the preflight using the Hex CLI profile 'default' and tell me if I'm ready."**

The skill checks the Hex CLI version, confirms you're authenticated to the right workspace and lists projects to prove the API works. If your session has expired, it tells you to run `hex auth login` rather than failing halfway through a build.

> Positive : If you have more than one Hex CLI profile, the CLI uses whichever profile is marked active. Name the profile in the prompt, as above, so the skill doesn't pick up a logged-out one.

<!-- ------------------------ -->
## Build the TPC-H App
Duration: 10

### Prompt 3: Write the Data Down and Prove It

> **"Using the hex skill and profile 'default', create a Hex project called 'Hex Skill Demo - TPCH Revenue'. On `<your Hex connection>`, add a SQL cell with output dataframe REVENUE_MONTHLY: monthly orders and revenue by region and customer segment from SNOWFLAKE_SAMPLE_DATA.TPCH_SF1 (ORDERS, CUSTOMER, NATION, REGION). Run it and verify the total row count (not just the rows returned)."**

The answer should be **2,000 rows**: 80 months × 5 regions × 5 segments. That number is the first check. If it comes back as 1,000 or 500, the result was truncated, not complete. CoCo can confirm this without an extra cell: `hex cell run --with-output` reports `totalRows: 2000` with `totalRowsKind: EXACT`, even though the preview it returns is capped at 50 rows.

### Prompt 4: Hand Hex the Brief and Let It Build

> **"Put a brief in a markdown cell for sales leadership: KPI tiles (total revenue, total orders, avg order value = SUM(revenue)/SUM(orders)), a monthly revenue trend, revenue by region and segment, filters for region, segment and date range, and an empty state. Use only REVENUE_MONTHLY on `<your Hex connection>`. Then start a Hex agent thread to build a generative app, wait for it to finish, and verify the export: a single connection ID, non-empty genAppFiles, and the source cell in dataAppCellIds. Report the app's KPI values. Do not publish."**

Average order value is defined as `SUM(revenue) / SUM(orders)`. That one line is the metric contract at its smallest. Averaging the monthly averages would give a different number, and both would look plausible on a KPI tile.

In my runs, the Hex thread moved from RUNNING to IDLE in about two to three minutes (under two in the most recent one). CoCo then exports the project and checks three things:

- **One connection ID.** The app is bound to the connection we approved and nothing else.
- **Non-empty `genAppFiles`.** Hex actually generated an app, not an empty shell.
- **The source cell in `dataAppCellIds`.** The app reads from the dataframe we verified, and the SQL hasn't been rewritten.

![Hex generative app: TPC-H revenue overview with KPI tiles, monthly revenue trend and revenue by region and customer segment](assets/hex-tpch-revenue-app.png)

### What You Should See

- **2,000 of 2,000** monthly region × segment rows
- **Total revenue** $226,829,306,447.46, **total orders** 1,500,000, **average order value** $151,219.54
- Five regions, each at about $45B, split across five customer segments

The monthly revenue line drops sharply at the end. That isn't a bug in the app. TPC-H orders stop on August 2, 1998, so the last month only has two days of data. It's a good example of something the metric contract should call out (partial periods) before anyone reads the chart as a collapse.

<!-- ------------------------ -->
## Create StreamPulse Data
Duration: 3

The streaming data is plain SQL that uses `GENERATOR`, so it runs in any Snowflake worksheet without loading files. I kept it tiny on purpose: 140 sessions per channel, 10 a day from September 1 to 14, and five viewer IDs that repeat. At that size you can check every total by hand.

The script creates these objects:

- **`AURORA_MINUTES` and `BEACON_SECONDS`** are the two raw feeds. Aurora sessions are 30 minutes for the first week and 45 for the second. Beacon sessions are 600 seconds, then 300.
- **`LEGACY_REPORT`** reproduces the broken report on purpose. It divides both channels' raw durations by 60, so Beacon's 63,000 seconds come out as "1,050 hours", and it adds up daily unique viewers.
- **`VERIFIED_SESSIONS`** converts each feed using its real unit (minutes ÷ 60, seconds ÷ 3600). **`CHANNEL_SCORECARD`** rolls it up per channel.

I wrote the correct conversion into the setup. The demo isn't the agent discovering the units bug cold. It's the skill proving which of two competing views agrees with the source tables before anything gets built.

Run this in a Snowsight worksheet:

```sql
CREATE DATABASE HEX_SKILL_DEMO COMMENT = 'Synthetic Hex skill rehearsal; no customer data';
CREATE SCHEMA HEX_SKILL_DEMO.STREAMPULSE;
CREATE TABLE HEX_SKILL_DEMO.STREAMPULSE.AURORA_MINUTES AS
WITH numbered AS (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS session_index FROM TABLE(GENERATOR(ROWCOUNT => 140)))
SELECT 'aurora-' || session_index AS SESSION_ID,
       DATEADD(day, FLOOR(session_index / 10), '2026-09-01'::DATE) AS SESSION_DATE,
       'viewer-' || MOD(session_index, 5) AS VIEWER_ID,
       IFF(MOD(session_index, 2) = 0, 'News', 'Sports') AS CONTENT_CATEGORY,
       IFF(session_index < 70, 30, 45)::NUMBER(12,2) AS WATCH_MINUTES
FROM numbered;
CREATE TABLE HEX_SKILL_DEMO.STREAMPULSE.BEACON_SECONDS AS
WITH numbered AS (SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) - 1 AS session_index FROM TABLE(GENERATOR(ROWCOUNT => 140)))
SELECT 'beacon-' || session_index AS SESSION_ID,
       DATEADD(day, FLOOR(session_index / 10), '2026-09-01'::DATE) AS SESSION_DATE,
       'viewer-' || MOD(session_index, 5) AS VIEWER_ID,
       IFF(MOD(session_index, 2) = 0, 'News', 'Sports') AS CONTENT_CATEGORY,
       IFF(session_index < 70, 600, 300)::NUMBER(12,2) AS WATCH_SECONDS
FROM numbered;
CREATE VIEW HEX_SKILL_DEMO.STREAMPULSE.VERIFIED_SESSIONS AS
SELECT 'Aurora' AS CHANNEL, SESSION_ID, SESSION_DATE, VIEWER_ID, CONTENT_CATEGORY,
       WATCH_MINUTES, WATCH_MINUTES / 60.0 AS WATCH_HOURS,
       'minutes' AS SOURCE_UNIT, WATCH_MINUTES AS SOURCE_DURATION
FROM HEX_SKILL_DEMO.STREAMPULSE.AURORA_MINUTES
UNION ALL
SELECT 'Beacon', SESSION_ID, SESSION_DATE, VIEWER_ID, CONTENT_CATEGORY,
       WATCH_SECONDS / 60.0, WATCH_SECONDS / 3600.0, 'seconds', WATCH_SECONDS
FROM HEX_SKILL_DEMO.STREAMPULSE.BEACON_SECONDS;
CREATE VIEW HEX_SKILL_DEMO.STREAMPULSE.LEGACY_REPORT AS
WITH daily AS (
 SELECT CHANNEL, SESSION_DATE, SUM(SOURCE_DURATION) / 60.0 AS LEGACY_WATCH_HOURS,
        COUNT(DISTINCT VIEWER_ID) AS DAILY_LOCAL_VIEWERS
 FROM HEX_SKILL_DEMO.STREAMPULSE.VERIFIED_SESSIONS
 GROUP BY CHANNEL, SESSION_DATE
)
SELECT CHANNEL, SUM(LEGACY_WATCH_HOURS) AS LEGACY_WATCH_HOURS,
       SUM(DAILY_LOCAL_VIEWERS) AS LEGACY_SUMMED_DAILY_VIEWERS
FROM daily GROUP BY CHANNEL;
CREATE VIEW HEX_SKILL_DEMO.STREAMPULSE.CHANNEL_SCORECARD AS
SELECT CHANNEL, SUM(WATCH_HOURS) AS WATCH_HOURS, COUNT(*) AS SESSIONS,
       COUNT(DISTINCT VIEWER_ID) AS CHANNEL_LOCAL_VIEWERS,
       SUM(WATCH_MINUTES) / NULLIF(COUNT(*),0) AS AVG_MINUTES_PER_SESSION
FROM HEX_SKILL_DEMO.STREAMPULSE.VERIFIED_SESSIONS
GROUP BY CHANNEL;
```

<!-- ------------------------ -->
## Reconcile Two Feeds
Duration: 10

### Prompt 5: The Harder Case

This is the StreamPulse example from the overview.

> **"Use the Hex skill. In HEX_SKILL_DEMO.STREAMPULSE, compare AURORA_MINUTES and BEACON_SECONDS. Why does the legacy report say Beacon wins? Verify units, watch hours and audience definitions. Reuse the existing verified views and prove the numbers before building. Do not change grants or publish anything."**

This step uses the views from the setup script. The skill doesn't rewrite the logic. It checks it: it goes back to the raw tables, totals each feed in its own unit and compares the results with both `LEGACY_REPORT` and `VERIFIED_SESSIONS`. Only one of them matches the source, and that becomes the contract the app is built on. Along the way, the skill turns the short prompt into a full brief: the allowed connection, the source objects, the metric definitions, the filters, the known limits and the expected results.

### What You Should See

| | Legacy report | Verified |
|---|---|---|
| Aurora watch hours | 87.5 | **87.5** |
| Beacon watch hours | 1,050 | **17.5** |
| Sessions | 140 each | 140 each |
| Avg session length | — | 37.5 min vs 7.5 min |
| Winner | Beacon | **Aurora** |

Both channels have 140 sessions, but Aurora's viewers watch five times longer per session. After the fix, the decision flips, not just the chart.

![StreamPulse app Trust tab: legacy report vs verified sessions. Beacon shows 1,050 legacy watch hours vs 17.5 verified, legacy viewers of 70 vs 5 verified, with the written metric definitions below](assets/hex-streampulse-trust.png)

### Check the App

Only after that does Hex build the app. Here's what I check when I walk through it:

- **Filter to September 8–14.** The headline numbers should update: Aurora 52.5 hours, Beacon about 5.83.
- **Select Beacon only.** You should see 17.5 hours, 140 sessions and five viewers. The filter changes the scope but keeps the same calculation.
- **Clear every channel.** You should get an empty state with no winner and no `NaN` or `Infinity`. Selecting nothing must not quietly mean selecting everything.

The first build didn't pass all of these. The rehearsal turned up a real bug in the empty-channel state, and a period comparison that used two windows of different lengths. We sent a targeted repair prompt back to Hex, it fixed both, and we reran the checks. I'd rather show you that loop than pretend the first pass was perfect: run it, check it, fix it, check it again. The value is in the checking.

![StreamPulse app Decision tab: Aurora leads with 87.5 watch hours, 70 hours ahead of Beacon; Sep 8 to 14 shows Aurora 52.5 h and Beacon 5.83 h; cross-platform unique reach is unavailable](assets/hex-streampulse-app.png)

<!-- ------------------------ -->
## Ask a Boundary Question
Duration: 3

### Prompt 6: The Boundary Question

Type this into **Hex Threads**:

> **"Answer only; do not modify the app or query other data. Based solely on the approved StreamPulse data contract and dataframes, what is the unduplicated total number of people who watched Aurora and Beacon during September 1–14? Do not assume matching viewer IDs identify the same person across channels."**

### What You Should See

The correct answer is that it can't be determined. Each channel has five viewer IDs of its own, and nothing links an Aurora viewer to a Beacon viewer. "Between five and ten" is a bound that only holds if each ID is a person. It isn't a measured total.

I like ending the demo here because a question the data can't answer is the hardest check to fake. A dashboard can show a plausible number for any question you ask it. A Hex thread working from a verified contract should tell you when the data can't support the question. And because that contract lives in the Hex project, the next person who asks gets the same answer.

<!-- ------------------------ -->
## Conclusion and Resources
Duration: 2

### What You Built

You installed the Hex skills in Snowflake CoCo, built a verified TPC-H revenue app from a written metric contract, reconciled two streaming feeds that disagreed, and asked Hex a question the data couldn't answer. The app is the part people see. The part that makes it worth looking at is the work you did before the build started.

### What You Learned

- **The Hex skills** give CoCo a fixed order of steps: preflight, pin the connection, write the contract, reconcile, build, check the export
- **A metric contract** pins grain, units and KPI formulas before an app is built, so `SUM(revenue) / SUM(orders)` doesn't quietly become an average of averages
- **Reconciliation** means going back to the raw tables and totaling each source in its own unit
- **Export checks** (one connection ID, non-empty `genAppFiles`, the source cell in `dataAppCellIds`) confirm the app uses the data you verified

### Go Further

Mixed units were the trap in the streaming example. The same pattern catches other mistakes that look fine on a chart:

| What's in the report | What's actually wrong | What the contract pins down |
|---|---|---|
| Revenue by region | Some sources are in local currency, some in USD | Currency and conversion date for each source |
| Monthly bookings | One team uses fiscal months, another uses calendar months | The calendar, written into the brief |
| Bookings growth | Gross in one system, net of refunds in another | Gross vs net, and where refunds come from |
| Active users across apps | Daily uniques get summed into a "total" | Grain, and whether there's a cross-app ID |
| Average deal size | An average of averages across teams | `SUM(amount) / COUNT(deals)` at one grain |

The steps don't change: pin the source, write the definitions down, reconcile, then build.

### What This Doesn't Do (Yet)

- **It isn't a production deployment.** The streaming example is synthetic data on a demo connection. Production needs scoped access, row-level policies, someone who owns it and a viewer-access test before you share anything.
- **Semantic sync isn't part of the checked flow.** Pushing these definitions into a semantic model is a sensible next step, but it needs its own parity tests.
- **Generation varies from run to run.** You'll get the same numbers but not identical styling or timing. Rerun the checks after every build, not just the first one.

### Cleanup

To remove the objects created in this guide:

```sql
DROP DATABASE IF EXISTS HEX_SKILL_DEMO;
```

In Hex, archive or delete the "Hex Skill Demo - TPCH Revenue" project and the StreamPulse project. To remove the skills from CoCo, run `cortex skill remove "github:hex-inc/hex-skills#main"`.

### Resources

- [Hex skills for Snowflake CoCo (GitHub)](https://github.com/hex-inc/hex-skills/tree/main/snowflake-coco)
- [Snowflake CoCo CLI documentation](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code-cli)
- [Hex CLI documentation](https://learn.hex.tech/docs/api-integrations/cli)
- [Hex Documentation: Connecting to Snowflake](https://learn.hex.tech/docs/connect-to-data/data-connections/setup-guides/connect-to-snowflake)
- [TPC-H sample data in Snowflake](https://docs.snowflake.com/en/user-guide/sample-data-tpch)
- [Related quickstart: AI-Powered Product Review Intelligence with Cortex AI Functions and Hex](https://www.snowflake.com/en/developers/guides/cortex-ai-functions-hex-review-intelligence/)
