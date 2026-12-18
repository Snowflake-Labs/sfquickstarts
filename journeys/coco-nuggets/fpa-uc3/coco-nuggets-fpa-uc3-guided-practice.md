author: Diana Shaw
id: coco-nuggets-fpa-uc3-guided-practice
categories: snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/industry/financial-services
language: en
summary: Run operating-plan scenarios in minutes with CoCo. Build a driver-based plan with saved scenarios and a ranked sensitivity analysis you can defend.
environments: web
status: Published
sidebar: true
sidebar_json: coco-nuggets

# Run operating-plan scenarios in minutes, not a week

<!-- ------------------------ -->
## Overview

This guided practice shows how Cortex Code (CoCo) in Snowsight builds a driver-based operating-plan prototype with saved scenarios and a sensitivity ranking. You work against read-only sample data, so nothing in your own account is changed.

Watch the walkthrough video on the [landing page](coco-nuggets-fpa-uc3.html) first. It plays from the start with sound.

### What You'll Learn
- How to keep expenses driven by the plan logic, not by machine-learning forecasts or growth rates
- How to save and compare named scenarios with provenance
- How to rank drivers by their three-year operating-income impact using a published shock schedule

### What You'll Need
- Snowsight access with Cortex Code (CoCo)
- The CoCo Learning data share mounted in your account (see Set Up the Data Share)
- A role that can run the finance setup script once

### What You'll Build
- A Streamlit in Snowflake scenario app with a three-year baseline, seeded Base, Optimistic and Conservative scenarios, and a tornado chart of driver sensitivity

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
Build a driver-based operating-plan scenario prototype in Streamlit in Snowflake,
3-year horizon, base year 2026. Fiscal year = calendar year.

- Baseline REVENUE from Snowflake ML FORECAST over REVENUE_HISTORY. Expenses come
  ONLY from LPRC_FINANCE_DB.PLAN.LRP_DRIVER_LOGIC (PER_HEAD, RATE_OF_REVENUE,
  RATE_OF_SALARY, RAMPED, FIXED/STEP) — not from ML and not from growth rates. A
  headcount add moves salaries, benefits, T&E and software; it does NOT add revenue.
- Let me adjust ARR growth, headcount adds, expense assumptions and FX plan rates;
  save named scenarios with provenance; compare to baseline by statement line.
- Sensitivity: rank drivers by 3-year cumulative operating-income impact using a
  PUBLISHED shock schedule (e.g. 100 bps on rates, +10 HC per department); show a
  tornado chart and state the shocks.
- Constrain year 1 to our current forecast and show the residual.

Seed Base, Optimistic, and Conservative (Enterprise gross churn 4%->8%); the
Conservative churn shock should rank at or near the top of the sensitivity.

Put the app's files in their own workspace folder, operating-plan-scenarios/, so
they don't overwrite the app from another use case.
```

<!-- ------------------------ -->
## What You Should See

From one short prompt, CoCo builds a driver-based scenario prototype. A good result:

1. **Churn shock in place:** Conservative Enterprise churn is 8% against 4% in the baseline, every plan year.
2. **Driver logic mapped:** 61 driver rows across PER_HEAD, RATE_OF_SALARY, RAMPED, STEP and RATE_OF_REVENUE.
3. **Headcount stays in expense:** 0 headcount drivers target a revenue account.
4. **Cost to serve caught:** AI Assist growth carries a RATE_OF_REVENUE hosting-cost drag.
5. **Baseline anchored:** the year-1 baseline sits next to FY2025 actual revenue of $407.0M.
6. **Scenarios ready:** 12 seeded scenarios, with BASELINE as the baseline.

> aside negative
> If headcount changes move revenue, the app is not following the driver logic. Ask CoCo to correct it before you rely on the sensitivity ranking.

<!-- ------------------------ -->
## Refine the App

Continue the same CoCo conversation with these follow-up prompts.

Add a banner:

```
Add a Leprechaun Cloud banner with the title "Operating Plan Scenarios"
and the base year.
```

Compare scenarios:

```
Add two scenario dropdowns so I can compare any two saved scenarios side
by side by statement line.
```

Add a churn slider:

```
Add a slider for Enterprise gross churn (2% to 12%) that recalculates the
3-year operating income live.
```

<!-- ------------------------ -->
## Conclusion

You built a driver-based plan, saved and compared scenarios, and ranked the drivers that move operating income most. Next, go back to [Answer finance leadership's revenue questions in a daily flash](../fpa-uc1/coco-nuggets-fpa-uc1-guided-practice.md) or [Turn month-end close into explained variances](../fpa-uc2/coco-nuggets-fpa-uc2-guided-practice.md).
