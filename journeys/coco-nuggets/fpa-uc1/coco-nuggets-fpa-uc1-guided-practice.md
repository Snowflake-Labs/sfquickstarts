sidebar: true
sidebar_json: coco-nuggets
author: TODO_AUTHOR
id: coco-nuggets-fpa-uc1-guided-practice
categories: TODO_TAXONOMY_CATEGORY
language: en
summary: Guided practice for: Answer finance leadership's revenue questions in a daily flash
environments: web
status: Published

# Guided practice: Answer finance leadership's revenue questions in a daily flash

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

Put the app's files in their own workspace folder, daily-commercial-flash/, so they
don't overwrite the app from another use case.
```

## What you should see

From one short prompt, CoCo builds a governed daily flash app. A good result:

1. **QTD bookings vs plan** $21.7M against a $21.0M Q3 plan (103.0%), labelled operational and unaudited.
2. **Landing with its method** Low $20.7M / base $24.4M / high $28.0M from PROJECTED_LANDING, method shown.
3. **Revenue tied to the GL** August closed revenue of $40.22M ties with $0.00 variance; September stays in flight.
4. **Period status in view** BOOKINGS is OPEN, so nobody reads open figures as final.
5. **Northwind named** The ~$4.2M non-renewal shows up as a named churn driver in “What changed”.
6. **FX separated** The constant-currency toggle shows euro strength flatters EMEA by at least 3pp.

## Refine it

```
Add a Leprechaun Cloud banner at the top of the app with the title
"Daily Commercial Flash" and the as-of date from REF.DEMO_CONTROL.
```

```
Add a region dropdown (All, AMER, EMEA, APAC, LATAM) that filters the
attainment chart and the sub-region drill-down. Keep the four header tiles
at company total.
```

```
Add a date-range slider to the QTD daily bookings chart, defaulting to the
current quarter.
```
