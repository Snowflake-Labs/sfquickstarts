sidebar: true
sidebar_json: coco-nuggets
author: TODO_AUTHOR
id: coco-nuggets-fpa-uc3-guided-practice
categories: TODO_TAXONOMY_CATEGORY
language: en
summary: Guided practice for: Run operating-plan scenarios in minutes, not a week
environments: web
status: Published

# Guided practice: Run operating-plan scenarios in minutes, not a week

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
Build a driver-based operating-plan scenario prototype in Streamlit in Snowflake,
3-year horizon, base year 2026. Fiscal year = calendar year.

- Baseline REVENUE from Snowflake ML FORECAST over REVENUE_HISTORY. Expenses come
  ONLY from LPRC_FINANCE_DB.PLAN.LRP_DRIVER_LOGIC (PER_HEAD, RATE_OF_REVENUE, RATE_OF,
  RAMPED, FIXED/STEP) — not from ML and not from growth rates. A headcount add
  moves salaries, benefits, T&E and software; it does NOT add revenue.
- Let me adjust ARR growth, headcount adds, expense assumptions and FX plan rates;
  save named scenarios with provenance; compare to baseline by statement line.
- Sensitivity: rank drivers by 3-year cumulative operating-income impact using a
  PUBLISHED shock schedule (e.g. 100 bps on rates, +10 HC per department); show a
  tornado chart and state the shocks.
- Constrain year 1 to our current forecast and show the residual.

Seed Base, Optimistic, and Conservative (Enterprise gross churn 4%->8%); the
Conservative churn shock should rank at or near the top of the sensitivity.

Put the app's files in their own workspace folder, operating-plan-scenarios/, so they
don't overwrite the app from another use case.
```

## What you should see

From one short prompt, CoCo builds a driver-based scenario prototype. A good result:

1. **Churn shock in place** Conservative Enterprise churn is 8% against 4% in the baseline, every plan year.
2. **Driver logic mapped** 61 driver rows across PER_HEAD, RATE_OF_SALARY, RAMPED, STEP and RATE_OF_REVENUE.
3. **Headcount stays in expense** 0 headcount drivers target a revenue account.
4. **Cost to serve caught** AI Assist growth carries a RATE_OF_REVENUE hosting-cost drag.
5. **Baseline anchored** Year-1 baseline sits next to FY2025 actual revenue of $407.0M.
6. **Scenarios ready** 12 seeded scenarios, with BASELINE as the baseline.

## Refine it

```
Add a Leprechaun Cloud banner with the title "Operating Plan Scenarios"
and the base year.
```

```
Add two scenario dropdowns so I can compare any two saved scenarios side
by side by statement line.
```

```
Add a slider for Enterprise gross churn (2% to 12%) that recalculates the
3-year operating income live.
```
