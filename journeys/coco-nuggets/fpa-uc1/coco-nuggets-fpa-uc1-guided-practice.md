author: Diana Shaw
id: coco-nuggets-fpa-uc1-guided-practice
categories: snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/industry/financial-services
language: en
summary: Answer finance leadership's revenue questions in a daily flash with CoCo. Build a governed commercial flash app from one prompt and check it against the expected results.
environments: web
status: Published
sidebar: true
sidebar_json: coco-nuggets

# Answer finance leadership's revenue questions in a daily flash

<!-- ------------------------ -->
## Overview

This guided practice shows how Cortex Code (CoCo) in Snowsight turns one prompt into a governed daily commercial flash app for finance leadership. You work against read-only sample data, so nothing in your own account is changed.

Watch the walkthrough video on the [landing page](coco-nuggets-fpa-uc1.html) first. It plays from the start with sound.

### What You'll Learn
- How to ask CoCo for a Streamlit in Snowflake app that reports bookings, projected landing and closed revenue
- How to tell operational figures apart from figures tied to the general ledger
- How to continue a conversation with follow-up prompts

### What You'll Need
- Snowsight access with Cortex Code (CoCo)
- The CoCo Learning data share mounted in your account (see Set Up the Data Share)
- A role that can run the finance setup script once

### What You'll Build
- A daily commercial flash Streamlit in Snowflake app with four tiles: QTD bookings vs plan, projected quarter landing, closed revenue tied to the GL, and a period status badge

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
Build a daily commercial flash app in Streamlit in Snowflake for our finance
leadership. Fiscal year = calendar year; we're in Q3 2026 (as-of date from
LPRC_FINANCE_DB.REF.DEMO_CONTROL).

Four tiles, $M to one decimal, each showing its as-of date and status from
LPRC_FINANCE_DB.ANALYTICS.METRIC_STATUS:
1. QTD bookings vs quarter plan, % attainment (BOOKINGS_DAILY + QUARTER_PLAN) —
   operational, unaudited.
2. Projected quarter bookings landing, low/base/high, from PROJECTED_LANDING —
   show the method it used.
3. Recognised revenue tied to the GL through the last closed period only
   (REVENUE_FLASH_DAILY + GL_TIE_OUT) — label it "closed revenue ties to GL;
   in-flight bookings are not ledger."
4. OPEN / PRELIM / CLOSED badge for the current period.

Deploy as a Streamlit-in-Snowflake app I can share with finance leadership.

Put the app's files in their own workspace folder, daily-commercial-flash/, so
they don't overwrite the app from another use case.
```

<!-- ------------------------ -->
## What You Should See

From one short prompt, CoCo builds a governed daily flash app. A good result:

1. **QTD bookings vs plan:** $21.7M against a $21.0M Q3 plan (103.0%), labelled operational and unaudited.
2. **Landing with its method:** Low $20.7M / base $24.4M / high $28.0M from PROJECTED_LANDING, with the method shown.
3. **Revenue tied to the GL:** August closed revenue of $40.22M ties with $0.00 variance. September stays in flight.
4. **Period status in view:** BOOKINGS is OPEN, so nobody reads open figures as final.
5. **Northwind named:** the ~$4.2M non-renewal appears as a named churn driver in "What changed".
6. **FX separated:** the constant-currency toggle shows euro strength flatters EMEA by at least 3pp.

> aside negative
> If your figures differ, check the as-of date in LPRC_FINANCE_DB.REF.DEMO_CONTROL before you debug the prompt.

<!-- ------------------------ -->
## Refine the App

Continue the same CoCo conversation with these follow-up prompts.

Add a banner:

```
Add a Leprechaun Cloud banner at the top of the app with the title
"Daily Commercial Flash" and the as-of date from REF.DEMO_CONTROL.
```

Add a region filter:

```
Add a region dropdown (All, AMER, EMEA, APAC, LATAM) that filters the
attainment chart and the sub-region drill-down. Keep the four header tiles
at company total.
```

Add a date range:

```
Add a date-range slider to the QTD daily bookings chart, defaulting to the
current quarter.
```

<!-- ------------------------ -->
## Conclusion

You built a finance app from one prompt, checked its figures against the expected results, and extended it with follow-up prompts. Next, try [Turn month-end close into explained variances](../fpa-uc2/coco-nuggets-fpa-uc2-guided-practice.md).
