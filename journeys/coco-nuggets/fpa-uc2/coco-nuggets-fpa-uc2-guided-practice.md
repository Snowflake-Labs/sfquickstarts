sidebar: true
sidebar_json: coco-nuggets
author: TODO_AUTHOR
id: coco-nuggets-fpa-uc2-guided-practice
categories: TODO_TAXONOMY_CATEGORY
language: en
summary: Guided practice for: Turn month-end close into explained variances
environments: web
status: Published

# Guided practice: Turn month-end close into explained variances

## Set up the data share

1. Get the share from TODO_SHARE_LISTING_URL and mount it as database `COCO_LEARNING`.
2. Find the finance setup script and run it once as an admin role:

```sql
SELECT STAGE_PATH FROM COCO_LEARNING.PUBLISH.ASSETS_V WHERE ROLE = 'finance' AND PATH LIKE '%install.sql';
```

3. Optional: watch the walkthrough video (see the landing page).

## Run the prompt

1. In Snowsight, open **CoCo** and select Opus 4.8.
2. Copy the prompt below, paste it into CoCo and press Enter.
3. Compare what you get with **What you should see**.

```
Analyse our most recent CLOSED monthly close variance in Snowflake. Fiscal year =
calendar year.

1. Variance of actuals vs budget ORIGINAL_FY26 at account x cost_center, $ and %,
   labelled FAVOURABLE/UNFAVOURABLE by the correct sign convention.
2. Split each variance into operational (volume) and FX (translation) components
   that sum to total; a variance that is all FX did not overspend.
3. Rank the top 20 by absolute dollars and roll up to statement line.
4. Explain each top variance from LPRC_FINANCE_DB.ANALYTICS.VARIANCE_DRIVER_EVIDENCE
   (driver, explained amount, confidence, timing, owner action); drill into
   GL_JOURNAL_LINES / VENDOR_SPEND / HEADCOUNT_ROSTER to corroborate. Where the
   evidence is UNRESOLVED, say so and route to the cost-center owner — do not guess.
5. Flag favourable-but-concerning variances (e.g. unfilled reqs).
6. Draft commentary FOR ANALYST REVIEW for the top 5, addressed to each owner.

Build it as a Streamlit-in-Snowflake app.

Put the app's files in their own workspace folder, close-variance-analysis/, so they
don't overwrite the app from another use case.
```

## What you should see

From one short prompt, CoCo ranks the close variances and drafts commentary. A good result:

1. **Right period** Uses 2026-08, the most recent closed period (2026-09 is still OPEN).
2. **Variance by line** S&M is $11.12M against a $16.38M budget; Revenue $40.22M against $39.98M.
3. **FX split out** Only Revenue carries FX (+$0.13M); operational + FX equals total on all 378 rows.
4. **Saving flagged as risk** APAC S&M runs at least 8 heads below plan: a capacity risk, not a win.
5. **Evidence graded** 30 driver rows: 3 HIGH, 14 MEDIUM, 10 LOW and 3 UNRESOLVED routed to owners.
6. **Budget-only rows kept apart** 56 rows with budget but no actuals are listed separately.

## Refine it

```
Add a Leprechaun Cloud banner with the title "Monthly Close Variance" and
the period and its status (PRELIM or CLOSED) under it.
```

```
Add a statement_line dropdown that filters the waterfall and the top-20
table together.
```

```
Add two columns to the top-20 table: variance as % of budget, and the
cost-center owner from DIM_COST_CENTER.
```
