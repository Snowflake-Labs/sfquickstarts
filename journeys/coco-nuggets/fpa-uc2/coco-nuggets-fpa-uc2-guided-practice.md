author: Diana Shaw
id: coco-nuggets-fpa-uc2-guided-practice
categories: snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/industry/financial-services
language: en
summary: Turn month-end close into explained variances with CoCo. Rank FX-adjusted variances, grade the evidence behind each driver, and draft commentary for analyst review.
environments: web
status: Published
sidebar: true
sidebar_json: coco-nuggets

# Turn month-end close into explained variances

<!-- ------------------------ -->
## Overview

This guided practice shows how Cortex Code (CoCo) in Snowsight ranks month-end close variances, separates operational from FX effects, and drafts commentary for each owner. You work against read-only sample data, so nothing in your own account is changed.

Watch the walkthrough video on the [landing page](coco-nuggets-fpa-uc2.html) first. It plays from the start with sound.

### What You'll Learn
- How to ask CoCo for variances of actuals against budget, ranked by absolute dollars
- How to split each variance into operational and FX components that sum to the total
- How to grade driver evidence and route unresolved items to owners instead of guessing

### What You'll Need
- Snowsight access with Cortex Code (CoCo)
- The CoCo Learning data share mounted in your account (see Set Up the Data Share)
- A role that can run the finance setup script once

### What You'll Build
- A Streamlit in Snowflake app with a variance waterfall, a ranked top-20 table, graded driver evidence and draft commentary for analyst review

<!-- ------------------------ -->
## Set Up the Data Share

1. Get the CoCo Learning share listing from [share listing link to be added before publish] and mount it as database `COCO_LEARNING`.
2. Find the finance setup script and run it once as an admin role:

```sql
SELECT STAGE_PATH
FROM COCO_LEARNING.PUBLISH.ASSETS_V
WHERE ROLE = 'finance'
  AND PATH LIKE '%install.sql';
```

3. Optional: watch the walkthrough video on the landing page.

> aside positive
> The share is read-only. The prompt below creates its app in your own workspace folder and does not change the sample tables.

<!-- ------------------------ -->
## Run the Prompt

1. In Snowsight, open **CoCo** and select Opus 4.8.
2. Copy the prompt below, paste it into CoCo and press Enter.
3. Compare what you get with **What You Should See**.

```
Analyse our most recent CLOSED monthly close variance in Snowflake. Fiscal year
= calendar year.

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

Put the app's files in their own workspace folder, close-variance-analysis/, so
they don't overwrite the app from another use case.
```

<!-- ------------------------ -->
## What You Should See

From one short prompt, CoCo ranks the close variances and drafts commentary. A good result:

1. **Right period:** uses 2026-08, the most recent closed period (2026-09 is still OPEN).
2. **Variance by line:** S&M is $11.12M against a $16.38M budget; Revenue is $40.22M against $39.98M.
3. **FX split out:** only Revenue carries FX (+$0.13M); operational + FX equals total on all 378 rows.
4. **Saving flagged as risk:** APAC S&M runs at least 8 heads below plan, which is a capacity risk, not a win.
5. **Evidence graded:** 30 driver rows: 3 HIGH, 14 MEDIUM, 10 LOW, and 3 UNRESOLVED routed to owners.
6. **Budget-only rows kept apart:** 56 rows with budget but no actuals are listed separately.

> aside negative
> If the period shows PRELIM rather than CLOSED, the app is reading the wrong month. Ask CoCo to use the most recent CLOSED period.

<!-- ------------------------ -->
## Refine the App

Continue the same CoCo conversation with these follow-up prompts.

Add a banner:

```
Add a Leprechaun Cloud banner with the title "Monthly Close Variance" and
the period and its status (PRELIM or CLOSED) under it.
```

Add a statement-line filter:

```
Add a statement_line dropdown that filters the waterfall and the top-20
table together.
```

Add columns:

```
Add two columns to the top-20 table: variance as % of budget, and the
cost-center owner from DIM_COST_CENTER.
```

<!-- ------------------------ -->
## Conclusion

You ranked a month-end close, separated FX from operational effects, and checked the evidence behind each driver. Next, try [Run operating-plan scenarios in minutes, not a week](../fpa-uc3/coco-nuggets-fpa-uc3-guided-practice.md).
