author: Mark Kromer
id: build-trusted-data-product-snowpark-python-coco
language: en
summary: Use Snowflake CoCo to write, test and deploy Snowpark Python that turns raw ad events into a trusted campaign performance table, without writing Python yourself.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart,snowflake-site:taxonomy/product/data-engineering,snowflake-site:taxonomy/product/ai,snowflake-site:taxonomy/snowflake-feature/transformation,snowflake-site:taxonomy/snowflake-feature/snowpark,snowflake-site:taxonomy/industry/advertising-media-and-entertainment
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfquickstarts/issues
fork repo link: https://github.com/Snowflake-Labs/snowpark-python-demos/tree/main/snowpark-python-data-products/part1-transform

# Build a Trusted Data Product with Snowflake CoCo and Snowpark Python
<!-- ------------------------ -->
## Overview

Every advertising team has a metric that starts more arguments than it settles: campaign performance. Media buyers, finance and leadership pull the same raw impressions, clicks and conversions and rarely land on the same answer. Duplicate orders, missing timestamps and time zone mismatches push each version in a different direction.

In this guide you build one campaign performance table with one definition of a conversion. You work the way a SQL-first analyst would: describe what you want to [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) in plain language, let it write and run the Snowpark Python, and check every result in SQL. You don't write any Python yourself.

The guide follows the same steps as Part 1 of the blog series *Building a Trusted Campaign Performance Data Product with Snowflake CoCo and Python*. All data is fictional.

> **Note:** CoCo uses large language models, so the code it writes for you will differ from the reference code in this guide. That's expected. The golden test and the SQL checks tell you whether your version is correct, whatever code it contains.

### Prerequisites

- Comfort writing SQL
- No Python experience is required

### What You'll Learn

- How to profile raw tables with CoCo before any logic exists
- How to define golden test cases before code, so AI-generated code has to match your definition of correct
- How to state business rules in plain English and have CoCo implement them with Snowpark DataFrames
- How to debug by pasting errors and test failures back to CoCo
- How to deploy the logic as a stored procedure that any SQL user can call

### What You'll Need

- A Snowflake account. A [free trial](https://signup.snowflake.com/) works.
- A role that can create a database or schema, tables, a stage and a procedure, and a warehouse to run them
- [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code), connected to your account
- Python 3.9 or later with `snowflake-snowpark-python`, only if you want to run the reference scripts yourself

### What You'll Build

- `ADS_DEV.MEASUREMENT.CAMPAIGN_PERFORMANCE_DAILY`: one row per report date, campaign and audience, with impressions, clicks, conversions, revenue and conversion rate
- `ADS_DEV.MEASUREMENT.BUILD_CAMPAIGN_PERFORMANCE`: a Python stored procedure that rebuilds the table and reports how many incomplete rows it dropped

<!-- ------------------------ -->
## Load the Sample Data

The sample data is three raw tables with the usual problems:

- `RAW_IMPRESSIONS`: 500,000 ad impressions over 21 days, logged in Pacific time with no time zone
- `RAW_CLICKS`: about 3% of impressions clicked
- `RAW_CONVERSIONS`: purchases stamped in three time zones. A partner feed re-reports one order in five, and some rows have no order id or no timestamp.

The script also adds a small test campaign, `C-GOLD`, and its hand-computed answers. You'll look at those in the next steps.

1. Open [`sql/01_sample_data.sql`](https://github.com/Snowflake-Labs/snowpark-python-demos/blob/main/snowpark-python-data-products/part1-transform/sql/01_sample_data.sql) and copy it into a Snowsight SQL worksheet.
2. If the `ADS_DEV` database doesn't exist, uncomment the `CREATE DATABASE` line at the top. To use a different database or schema, change `ADS_DEV.MEASUREMENT` everywhere in the script and in the prompts below.
3. Run the whole script.

The bulk rows use Snowflake's random functions, so your row counts will be close to the ones in this guide but not identical. The `C-GOLD` rows are written by hand and are the same on every run.

<!-- ------------------------ -->
## Profile the Raw Data

Before any logic exists, find out where the data is messy. Open CoCo and give it this prompt:

```
I own a measurement data product in the schema ADS_DEV.MEASUREMENT.
I have three raw tables: RAW_IMPRESSIONS, RAW_CLICKS and RAW_CONVERSIONS.
Look at their columns, data types and row counts, and tell me what you see.
Don't write any code yet.
```

Check that CoCo calls out at least these problems, because the business rules in a later step depend on them:

- `IMPRESSION_TS` is a `TIMESTAMP_NTZ`, so impressions carry no time zone
- `CONVERSION_TS` is a `TIMESTAMP_TZ` with several different offsets
- Some `ORDER_ID` values appear more than once, from both `web` and `partner_feed`
- Some conversion rows have a null `ORDER_ID` or a null `CONVERSION_TS`

If it misses one, ask about it directly, for example: "Are there duplicate ORDER_IDs?"

<!-- ------------------------ -->
## Define Correct Answers First

Write down what correct looks like before any code exists. Then the code has to match your definition, not the other way around.

The `C-GOLD` campaign you loaded has seven cases. Each one covers an edge case that usually causes disputes:

| Case | Scenario | Expected result |
|---|---|---|
| G1 | One order reported by web ($50.00) and by the partner feed ($51.50) | One conversion at the web price, $50 |
| G2 | Ad at 8pm Pacific on Nov 17, purchase ($80) at 2am UTC on Nov 25 | Counts: the ad is Nov 18 UTC, so the purchase is inside 7 days |
| G3 | Ads to audience A-GOLD-1 on Nov 20 and A-GOLD-2 on Nov 21, purchase ($30) on Nov 22 | Credited to the later ad, A-GOLD-2 |
| G4 | Ad on Nov 10, purchase ($99) on Nov 20 | Doesn't count: outside the 7-day window |
| G5 | Purchase ($40) with no order id | Dropped |
| G6 | Purchase ($25) with no timestamp | Dropped |
| G7 | Ad at 10am Pacific on Nov 23, purchase ($45) one hour later | Counts |

The script stored these answers at report grain in `GOLDEN_EXPECTED`. Look at them:

```sql
SELECT * FROM ADS_DEV.MEASUREMENT.GOLDEN_EXPECTED ORDER BY report_date, audience_id;
```

You should see five rows, each with a `WHY` column that explains the expected numbers.

> **Note:** In the blog, the analyst asks CoCo to insert these cases for her. Here the script loads them for you, so the answers are fixed before you start.

<!-- ------------------------ -->
## State the Business Rules

Now describe the measurement definition to CoCo the way you would explain it to a colleague. The last two rules are engineering constraints. They keep the work inside Snowflake's governance boundary: the data never leaves Snowflake, and the grants your team already has stay in place.

```
Build a Snowpark Python pipeline that writes ADS_DEV.MEASUREMENT.CAMPAIGN_PERFORMANCE_DAILY
with one row per report_date, campaign_id and audience_id.

Rules:
- A conversion is one ORDER_ID. If an order appears more than once, keep the 'web'
  record, then the earliest CONVERSION_TS, then the lowest CONVERSION_ID.
- Drop rows with no ORDER_ID or no CONVERSION_TS, and report how many were dropped.
- Credit each conversion to the latest impression for the same USER_ID at or before
  the purchase, and no more than 7 days earlier.
- Impressions are logged in America/Los_Angeles. Compare everything in UTC.
  report_date is the UTC date of the impression.
- Refunds are not netted. This table counts gross purchases.
- conversion_rate = conversions / impressions.
- Use Snowpark DataFrames throughout. Don't call to_pandas() or collect rows to
  the client.
- Replace the table on each run, but keep the access the team already has on it.
```

CoCo writes the Python, runs it and tells you what happened.

<!-- ------------------------ -->
## Fix the First Error

Real builds rarely run clean the first time. If the run fails, paste the error back to CoCo and ask what it changed. You don't need to know the Snowpark API to do this.

In the blog run, the first version failed in the time zone conversion:

```
The run failed with: invalid identifier 'UTC'. Fix it and tell me what you changed.
```

The cause was a time zone name passed as plain text, which Snowpark read as a column name. Your error may be different, or you may not get one. Either way, use the same pattern: paste the exact error and ask for an explanation along with the fix.

The failing first version is kept in the repository as [`first_attempt.py`](https://github.com/Snowflake-Labs/snowpark-python-demos/blob/main/snowpark-python-data-products/part1-transform/first_attempt.py) if you want to see it.

<!-- ------------------------ -->
## Run the Golden Test

Code that runs isn't the same as code that's right. Compare the `C-GOLD` rows in the output with the answers you wrote down. Run this in a worksheet:

```sql
SELECT COALESCE(e.report_date, a.report_date) AS report_date,
       COALESCE(e.audience_id, a.audience_id) AS audience_id,
       e.conversions AS expected_conv, a.conversions AS got_conv,
       e.revenue AS expected_rev, a.revenue AS got_rev,
       IFF(EQUAL_NULL(e.impressions, a.impressions) AND EQUAL_NULL(e.clicks, a.clicks)
           AND EQUAL_NULL(e.conversions, a.conversions) AND EQUAL_NULL(e.revenue, a.revenue),
           'ok', 'MISMATCH') AS status
FROM ADS_DEV.MEASUREMENT.GOLDEN_EXPECTED e
FULL OUTER JOIN (SELECT * FROM ADS_DEV.MEASUREMENT.CAMPAIGN_PERFORMANCE_DAILY
                 WHERE campaign_id = 'C-GOLD') a
  ON a.report_date = e.report_date AND a.audience_id = e.audience_id
ORDER BY 1, 2;
```

All five rows should say `ok`. If any row says `MISMATCH`, don't patch that one case. Ask CoCo to explain the failure and then audit every rule. Replace the case in the first line with the one that failed for you:

```
The C-GOLD test fails on G2. Explain why in plain English.
Then go through every rule in my build prompt, tell me which ones the code doesn't
implement, and fix all of them. Re-run the pipeline when you're done.
```

In the blog run, G2 failed because the code never converted impression times from Pacific time. An ad at 8pm on Nov 17 looked like it fell just outside the 7-day window. The audit also found rules the first version had skipped. Because each rule is its own step in the Python, the explanation pointed to one place to fix.

Re-run the golden test until every row says `ok`.

<!-- ------------------------ -->
## Deploy the Pipeline

With every test passing, deploy the logic so it runs inside Snowflake and any SQL user can call it:

```
Deploy this as a stored procedure BUILD_CAMPAIGN_PERFORMANCE in ADS_DEV.MEASUREMENT
that I can call from SQL. Tell me which role it executes as, and run it once.
```

CoCo registers the procedure and runs it. The output looks like this, with row counts that vary with your sample data:

```
Procedure created.
  execute as: OWNER
  runtime_version: 3.11
Wrote 533 rows. Dropped 62 conversion rows with no ORDER_ID and 29 with no CONVERSION_TS.
```

The dropped-row counts are part of the output on purpose. When finance asks why their number differs from a raw count, the answer is documented and repeatable.

From now on, anyone with access can rebuild the table from SQL:

```sql
CALL ADS_DEV.MEASUREMENT.BUILD_CAMPAIGN_PERFORMANCE();
```

> **Note:** To skip the CoCo steps, or to compare your result with the reference, run the version that passed in the blog. It's [`build_campaign_performance.py`](https://github.com/Snowflake-Labs/snowpark-python-demos/blob/main/snowpark-python-data-products/part1-transform/build_campaign_performance.py), deployed by [`deploy.py`](https://github.com/Snowflake-Labs/snowpark-python-demos/blob/main/snowpark-python-data-products/part1-transform/deploy.py). Run `pip install snowflake-snowpark-python`, then `python deploy.py`. The script uses the default connection in `~/.snowflake/connections.toml`.

<!-- ------------------------ -->
## Reconcile in SQL

The golden test covers seven hand-built cases. Two more checks cover the full data set. Copy [`sql/03_checks.sql`](https://github.com/Snowflake-Labs/snowpark-python-demos/blob/main/snowpark-python-data-products/part1-transform/sql/03_checks.sql) into a worksheet and run it.

- **Impression uniqueness.** Impression ids must be unique, or every join inflates the counts. Expect `0` duplicate impressions.
- **Independent reconciliation.** The same rules are written again in plain SQL and compared with the table at report grain. Expect `mismatched_rows = 0`, with the same conversion and revenue totals on both sides.

When both checks pass, you have two independent implementations, one Python and one SQL, that agree on the same definition of a conversion.

### Clean Up

To remove everything this guide created, drop the schema:

```sql
DROP SCHEMA IF EXISTS ADS_DEV.MEASUREMENT;
```

If you created the `ADS_DEV` database only for this guide, drop the database instead.

<!-- ------------------------ -->
## Conclusion and Resources

You built the transformation layer of a data product without writing Python. You described the data and the rules, CoCo wrote and ran the Snowpark Python, and you verified every step in SQL. The logic runs inside Snowflake under the access controls that already govern the source tables, and it deploys as one stored procedure that a Task can schedule.

The golden tests are what make the result trustworthy. You wrote them before any code existed, so the AI-generated code had to match your definition of correct.

### What You Learned

- Profiling raw data with CoCo before writing any logic
- Defining golden test cases first, so you can judge AI-generated code
- Stating business rules and governance constraints in plain English
- Debugging by pasting errors and test failures back, then auditing every rule
- Deploying Snowpark Python as a stored procedure and reconciling it against plain SQL

### Related Resources

- [Companion code and prompts for this guide](https://github.com/Snowflake-Labs/snowpark-python-demos/tree/main/snowpark-python-data-products/part1-transform)
- [Snowflake CoCo documentation](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code)
- [Snowpark Python developer guide](https://docs.snowflake.com/en/developer-guide/snowpark/python/index)
- [Writing stored procedures in Python](https://docs.snowflake.com/en/developer-guide/stored-procedure/python/procedure-python-overview)
