author: Aniket Awati
id: build-and-activate-audiences-with-zeotap
language: en
summary: Install the Zeotap Native App, build a customer audience from your Snowflake tables, and sync it to Meta Custom Audiences, without copying customer data out of Snowflake to build it.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/solution-center/certification/partner-solution, snowflake-site:taxonomy/product/applications-and-collaboration
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
fork repo link: https://github.com/Snowflake-Labs/sfquickstarts/tree/master/site/sfguides/src/build-and-activate-audiences-with-zeotap/assets

# Build and Activate Audiences with the Zeotap Native App
<!-- ------------------------ -->
## Overview

The Zeotap Native App is a customer data platform that runs inside your Snowflake account on Snowpark Container Services. It reads your customer tables where they are, lets marketers build audiences on them without writing SQL, and syncs those audiences to advertising and marketing tools. Your customer data stays in Snowflake while the audience is built: the queries run on a warehouse in your account, and the only thing that leaves is the audience you choose to send, through a network rule you approve.

In this guide you load a small synthetic retail dataset, install the app, model the data, build an audience of high-value recent buyers, and sync it to a Meta Custom Audience.

### What You Will Learn

- How to install the Zeotap Native App and complete its setup in Snowsight
- How to give the app read access to one database, and nothing else
- How to model customers and orders, and relate them
- How to define a computed attribute such as lifetime value
- How to build an audience with the visual audience builder and check its size
- How to approve outbound access for one destination and sync an audience to it

### What You Will Build

- A Snowflake database, `ZEOTAP_QUICKSTART`, with 5,000 customers and 25,000 orders
- A Zeotap workspace connected to that database
- An audience, **High-value recent buyers**: opted-in customers who have spent at least 500 in total and ordered in the last 30 days
- A sync that keeps a Meta Custom Audience in step with that audience

### What You Will Need

- A Snowflake account in a region where Snowpark Container Services is available, and the `ACCOUNTADMIN` role
- Access to the **Zeotap Composable** listing on the Snowflake Marketplace (ask your Zeotap or Snowflake account team if it is not visible to you)
- For the last part only, a Meta Business account with an ad account you can create Custom Audiences in. Without one, you can complete every step up to **Connect Meta**, and see the audience's members in the app.

> NOTE: The app runs a small compute pool and an XSMALL warehouse in your account while it is installed. The **Clean Up** section at the end removes everything this guide creates.

<!-- ------------------------ -->
## Load Sample Data

Open a new SQL worksheet in Snowsight, select a warehouse, and run the script below as `ACCOUNTADMIN`. It creates `ZEOTAP_QUICKSTART.RETAIL` with two tables:

- `CUSTOMERS`: one row per customer, with an email address, a country and a marketing opt-in flag
- `ORDERS`: one row per order over the last 365 days, with an amount and a category

The data is generated in Snowflake, so there is nothing to download, and it is deterministic, so you will see the same numbers as this guide. Order dates are relative to the day you run the script.

```sql
USE ROLE ACCOUNTADMIN;

CREATE OR REPLACE DATABASE ZEOTAP_QUICKSTART;
CREATE OR REPLACE SCHEMA ZEOTAP_QUICKSTART.RETAIL;
USE SCHEMA ZEOTAP_QUICKSTART.RETAIL;

-- Every tenth customer is a big spender. One in five has not opted in to marketing.
CREATE OR REPLACE TABLE CUSTOMERS (
    CUSTOMER_ID       VARCHAR   NOT NULL PRIMARY KEY,
    EMAIL             VARCHAR   NOT NULL,
    FIRST_NAME        VARCHAR,
    LAST_NAME         VARCHAR,
    COUNTRY           VARCHAR,
    SIGNUP_DATE       DATE,
    MARKETING_OPT_IN  BOOLEAN
) AS
WITH n AS (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS i
    FROM TABLE(GENERATOR(ROWCOUNT => 5000))
),
named AS (
    SELECT
        i,
        ARRAY_CONSTRUCT('Ava', 'Ben', 'Chloe', 'Daniel', 'Emma', 'Felix',
                        'Grace', 'Hugo', 'Isla', 'Jonas', 'Lena', 'Mateo')[MOD(i * 7, 12)]::VARCHAR AS first_name,
        ARRAY_CONSTRUCT('Schmidt', 'Martin', 'Rossi', 'Garcia', 'Smith',
                        'Jansen', 'Dubois', 'Novak', 'Kowalski', 'Silva')[MOD(i * 3, 10)]::VARCHAR AS last_name
    FROM n
)
SELECT
    'C' || LPAD(i::VARCHAR, 5, '0')                                        AS CUSTOMER_ID,
    LOWER(first_name || '.' || last_name || i::VARCHAR) || '@example.com'  AS EMAIL,
    first_name                                                             AS FIRST_NAME,
    last_name                                                              AS LAST_NAME,
    ARRAY_CONSTRUCT('GB', 'DE', 'FR', 'ES', 'IT', 'NL', 'US')[MOD(i, 7)]::VARCHAR AS COUNTRY,
    DATEADD(day, -(90 + MOD(i * 37, 900)), CURRENT_DATE())                 AS SIGNUP_DATE,
    MOD(i, 5) <> 3                                                         AS MARKETING_OPT_IN
FROM named;

-- Big spenders' orders are worth four times as much.
CREATE OR REPLACE TABLE ORDERS (
    ORDER_ID     VARCHAR        NOT NULL PRIMARY KEY,
    CUSTOMER_ID  VARCHAR        NOT NULL,
    ORDER_TS     TIMESTAMP_NTZ  NOT NULL,
    CATEGORY     VARCHAR,
    AMOUNT       NUMBER(10, 2)  NOT NULL
) AS
WITH n AS (
    SELECT ROW_NUMBER() OVER (ORDER BY SEQ4()) AS i
    FROM TABLE(GENERATOR(ROWCOUNT => 25000))
),
o AS (
    SELECT
        i,
        1 + ABS(HASH(i, 'customer')) % 5000   AS customer_no,
        ABS(HASH(i, 'time')) % 525600         AS minutes_ago,   -- up to 365 days ago
        10 + ABS(HASH(i, 'amount')) % 111     AS base_amount    -- 10 to 120
    FROM n
)
SELECT
    'O' || LPAD(i::VARCHAR, 6, '0')                                         AS ORDER_ID,
    'C' || LPAD(customer_no::VARCHAR, 5, '0')                               AS CUSTOMER_ID,
    DATEADD(minute, -minutes_ago, CURRENT_TIMESTAMP())::TIMESTAMP_NTZ       AS ORDER_TS,
    ARRAY_CONSTRUCT('Shoes', 'Apparel', 'Accessories', 'Outdoor',
                    'Beauty', 'Home')[MOD(i, 6)]::VARCHAR                   AS CATEGORY,
    (base_amount * IFF(MOD(customer_no, 10) = 0, 4, 1))::NUMBER(10, 2)      AS AMOUNT
FROM o;

SELECT 'CUSTOMERS' AS table_name, COUNT(*) AS row_count FROM CUSTOMERS
UNION ALL
SELECT 'ORDERS', COUNT(*) FROM ORDERS;
```

The last query returns 5,000 customers and 25,000 orders. A commented copy of the script is in [`assets/setup.sql`](https://github.com/Snowflake-Labs/sfquickstarts/blob/master/site/sfguides/src/build-and-activate-audiences-with-zeotap/assets/setup.sql).

Keep the worksheet open. Later you will compare the audience the app builds with this query, which answers the same question in SQL:

```sql
SELECT COUNT(*) AS high_value_recent_buyers
FROM (
    SELECT c.CUSTOMER_ID
    FROM ZEOTAP_QUICKSTART.RETAIL.CUSTOMERS c
    JOIN ZEOTAP_QUICKSTART.RETAIL.ORDERS o ON o.CUSTOMER_ID = c.CUSTOMER_ID
    WHERE c.MARKETING_OPT_IN
    GROUP BY c.CUSTOMER_ID
    HAVING SUM(o.AMOUNT) >= 500
       AND COUNT_IF(o.ORDER_TS >= DATEADD(day, -30, CURRENT_TIMESTAMP())) >= 1
);
```

On the day you load the data it returns about 400 customers (414 when this guide was written). The number drifts slowly as the days pass, because "the last 30 days" moves and the order dates do not.

<!-- ------------------------ -->
## Install the App

1. In Snowsight, open **Marketplace** and search for **Zeotap Composable**.
2. Open the listing and click **Get**.
3. Keep the suggested application name, `ZEOTAP_COMPOSABLE_CDP`. This guide uses that name in its SQL; if you choose another, use yours wherever you see it.
4. Click **Get** to confirm. Snowflake creates the application in your account.

The app asks for a few account-level privileges, which you approve on first launch:

| Privilege | What the app uses it for |
|-----------|--------------------------|
| `CREATE COMPUTE POOL` | A compute pool for the app's services, and a second one for predictive models that stays suspended until you train one |
| `BIND SERVICE ENDPOINT` | The HTTPS endpoint the Zeotap web app reaches your install through |
| `CREATE WAREHOUSE` | `ZEOTAP_ADMIN_WH`, an XSMALL warehouse that runs the app's queries; you can resize it later |
| `CREATE EXTERNAL ACCESS INTEGRATION` | Only if you keep the app's data in your own Snowflake Postgres instance, which this guide does not |

The app creates and pays for its queries with its own warehouse, so you do not bind one of yours.

<!-- ------------------------ -->
## Complete the Setup App

Open the app: **Catalog → Apps → ZEOTAP_COMPOSABLE_CDP**, then **Open**. The setup app walks you through five steps, each with a status that turns to **Done**.

### Step 1: Allow the two connections

The app needs two outbound connections: one to the Zeotap web app, and one to send email such as workspace invitations. Click **Allow** on each. Snowflake opens its own dialog listing the exact hosts, then creates the integration for you. There is no SQL to run.

### Step 2: Create the proxy identity

The Zeotap web app reaches your install as a dedicated service user that signs in with a key pair. A Snowflake app cannot create users itself, so this is the one block of SQL setup asks you to run. The setup app shows it with your application name filled in. Copy it into a worksheet and run it as `ACCOUNTADMIN`:

```sql
CREATE USER IF NOT EXISTS ZEOTAP_PROXY_USER
    TYPE = SERVICE
    DEFAULT_ROLE = ZEOTAP_PROXY_ROLE
    COMMENT = 'Cloud-proxy service user for Zeotap Native App reverse-proxy';

CREATE ROLE IF NOT EXISTS ZEOTAP_PROXY_ROLE;
GRANT ROLE ZEOTAP_PROXY_ROLE TO USER ZEOTAP_PROXY_USER;
GRANT APPLICATION ROLE ZEOTAP_COMPOSABLE_CDP.APP_PROXY TO ROLE ZEOTAP_PROXY_ROLE;
REVOKE APPLICATION ROLE ZEOTAP_COMPOSABLE_CDP.APP_PUBLIC FROM ROLE ZEOTAP_PROXY_ROLE;

EXECUTE IMMEDIATE $$
DECLARE
    pubkey STRING;
BEGIN
    pubkey := (CALL ZEOTAP_COMPOSABLE_CDP.APP_DATA.GENERATE_PROXY_KEYPAIR(
        'ZEOTAP_PROXY_USER', 'ZEOTAP_PROXY_ROLE'));
    EXECUTE IMMEDIATE
        'ALTER USER ZEOTAP_PROXY_USER SET RSA_PUBLIC_KEY = ''' || :pubkey || '''';
    RETURN 'keypair registered';
END;
$$;
```

The service user cannot sign in interactively. Its role, through the app's `APP_PROXY` role, can reach the app's endpoint and nothing else: no table, procedure or warehouse in your account.

### Step 3: Choose where the app keeps its records

The app stores its own records, such as workspaces, audience definitions and run history, in Postgres. Click **Use bundled Postgres**: the database runs inside the app's own compute pool and needs nothing else. (On AWS and Azure you can choose your own Snowflake Postgres instance instead.)

This starts the app's services. The first start pulls the container images and takes a few minutes. Step 3 turns to **Done** when the services are ready.

### Step 4: Register with Zeotap

Click **Register with Zeotap**. The app makes a one-time handshake with the Zeotap web app and returns a claim link, usually within a few seconds.

### Step 5: Claim your install

Click **Claim now**, then sign in with your email or Google account. Zeotap creates a workspace bound to this install and opens it at `https://agentic.zeotap.com`.

From here on you work in the Zeotap web app. Everything you build runs inside your Snowflake account.

<!-- ------------------------ -->
## Connect Your Snowflake Data

The app can read only the databases you grant it. Give it the sample database.

1. In the Zeotap app, go to **Build → Warehouses** and click **New Warehouse**, then choose **Snowflake**.
2. Name the source `Quickstart retail`. Enter `ZEOTAP_QUICKSTART` as the database and `RETAIL` as the schema.
3. The form shows the grant script for that database and schema. Run it in your worksheet as `ACCOUNTADMIN`:

```sql
GRANT USAGE         ON DATABASE ZEOTAP_QUICKSTART TO APPLICATION ZEOTAP_COMPOSABLE_CDP;
GRANT CREATE SCHEMA ON DATABASE ZEOTAP_QUICKSTART TO APPLICATION ZEOTAP_COMPOSABLE_CDP;
GRANT USAGE  ON SCHEMA ZEOTAP_QUICKSTART.RETAIL                TO APPLICATION ZEOTAP_COMPOSABLE_CDP;
GRANT SELECT ON ALL TABLES IN SCHEMA ZEOTAP_QUICKSTART.RETAIL TO APPLICATION ZEOTAP_COMPOSABLE_CDP;
GRANT SELECT ON ALL VIEWS  IN SCHEMA ZEOTAP_QUICKSTART.RETAIL TO APPLICATION ZEOTAP_COMPOSABLE_CDP;
```

4. Click **Test connection**, then **Save**.

What these grants allow:

- The app can **read** the tables and views in `RETAIL`. It cannot change them.
- `CREATE SCHEMA` lets the app create its own schemas in the database, such as `CDP_PLANNER` and `CDP_AUDIT`, for the tables it needs to compute audiences and record sync runs. It writes only there. The connection test creates them.
- The app has no access to any other database in your account.

> NOTE: Snowflake does not allow future grants to applications. If you add tables to `RETAIL` later, run the `GRANT SELECT` statements again.

<!-- ------------------------ -->
## Model Customers and Orders

A model tells Zeotap what a table means: what one row is, and which column identifies it.

### Create the Customers model

1. Go to **Build → Models** and click **Create Model**.
2. Select the `Quickstart retail` source.
3. Choose **Table Selector**, then schema `RETAIL`, table `CUSTOMERS`, and every column.
4. Click **Preview** to see the first rows.
5. On **Finalize**, name the model `Customers` and set `CUSTOMER_ID` as the primary key.
6. Click **Save**.

### Create the Orders model

Repeat the steps for the `ORDERS` table: name it `Orders`, with `ORDER_ID` as the primary key.

![The Models page listing the Customers and Orders models](assets/models_list.png)

### Relate them

1. Go to **Build → Relationships** and click **Add Relationship**.
2. Choose **Customers** as the from model and **Orders** as the to model, with type **One to Many**.
3. Join `CUSTOMER_ID` on Customers to `CUSTOMER_ID` on Orders.
4. Click **Next**, name it `Customer places orders`, and save.

![The relationship's join keys: Customers to Orders, one to many, on CUSTOMER_ID](assets/relationship.png)

The relationship lets audiences and computed attributes reach a customer's orders.

<!-- ------------------------ -->
## Add a Computed Attribute

A computed attribute is a value Zeotap calculates for each customer from your tables. Create one for lifetime value:

1. Go to **Build → Computed Attributes** and click **Create Computed Attribute**.
2. Choose **Aggregation**, on the **Customers** model.
3. Set the source model to **Orders**, the function to **Sum** and the value column to `AMOUNT`.
4. Name it `Lifetime value` and click **Save**, then **Publish**.

![The Lifetime value computed attribute: the sum of AMOUNT over each customer's Orders](assets/computed_attribute.png)

Zeotap reaches each customer's orders through the relationship you just made, so there is no SQL to write. The attribute can also take filters, for example to count only orders in one category.

<!-- ------------------------ -->
## Build the Audience

1. Go to **Activate → Audiences** and click **New Audience**. Choose **From scratch** and the **Customers** model.
2. Add three condition blocks:
   - **A.** **Comp. attribute: Lifetime value**, **greater than or equal**, `500`.
   - **B.** **Relationship Customer places orders** where **any** record matches: **Related attribute** `ORDER_TS` **within** **last** `30` **days**.
   - **C.** **Profile attribute: MARKETING_OPT_IN**, **is true**.
3. Keep the blocks joined with **AND**.

![The audience builder with the three conditions and an estimate of 411 customers](assets/audience_builder.png)

Each block shows how many customers it matches on its own, and the count at the top shows how many match all three. It should be close to the SQL check you ran after loading the data, about 400. Those 411 were counted about half an hour after the data was loaded, against 414 straight after: as time passes, orders near the edge leave the 30-day window. A few minutes' difference between the two counts is that window moving, not a disagreement.

4. Open **Audience Details**, name the audience `High-value recent buyers`, and click **Save**.

Zeotap compiles the conditions to SQL and runs it on `ZEOTAP_ADMIN_WH` in your account. When the audience is evaluated again, customers who now qualify join and customers who no longer do leave. That is what a sync sends on.

> NOTE: The app keeps its working tables in the schemas it created in `ZEOTAP_QUICKSTART`. You can see them with `SHOW SCHEMAS IN DATABASE ZEOTAP_QUICKSTART;`. Don't edit them.

<!-- ------------------------ -->
## Connect Meta

A destination is the tool you send audiences to. Each destination's hosts need their own outbound access, which you approve once.

### Allow outbound access to Meta

1. In Snowsight, open **Catalog → Apps → ZEOTAP_COMPOSABLE_CDP**, then **Open**.
2. Under **Destination external access integrations**, find **Meta (Facebook Ads + CAPI)** and click **Allow**.
3. Snowflake's dialog lists the hosts, `graph.facebook.com` and `business.facebook.com`. Approve it.

The app can now reach those two hosts and no others. You can review or revoke this at any time under the app's **Configure** tab.

### Create a system user token

Meta recommends a system user token for integrations like this one: it is not tied to a person's Facebook account and can be set never to expire.

1. In [Meta Business Manager](https://business.facebook.com), open **Business Settings → Users → System Users** and add a system user with the **Admin** role.
2. Click **Add Assets**, choose your ad account, and grant **Full Control**.
3. Click **Generate New Token**, choose the `ads_management` permission, and copy the token.

### Add the connection

1. In the Zeotap app, go to **Build → Connections** and add a connection. Search for `Facebook`, choose **Facebook Ads (Meta)** and click **Next**.
2. Enter your **Ad Account ID**, the number without the `act_` prefix.
3. Set **Auth Method** to **System User Token (Recommended)** and paste the token into **Access Token**.
4. Under **Default configuration**, set **Audience Name** to `Zeotap quickstart - high-value recent buyers`. Zeotap creates a Custom Audience with that name in your ad account if there is none, and reuses it if there is.
5. Click **Test**, then **Next**. Name the connection `Meta Ads` and save it.

![The Facebook Ads (Meta) connection form with the ad account ID and the system user token method](assets/destination_meta_form.png)

<!-- ------------------------ -->
## Sync the Audience

1. Go to **Activate → Syncs** and create a sync.
2. **Select audience**: choose `High-value recent buyers`.
3. **Select destination**: choose `Meta Ads`.
4. **Map fields**: map `EMAIL` to Meta's `email`. Zeotap normalizes each address (lowercase, trimmed) and hashes it with SHA-256 before it leaves your account, as Meta requires; Meta never receives the plain address.
5. **Configure & save**: name the sync `High-value recent buyers to Meta`, choose the **Mirror** mode so people who leave the audience are removed from the Custom Audience too, and set the schedule to **Recurring**, every **1 Day**. Save it.

![The sync: High-value recent buyers to Meta Ads, Mirror mode, every day at 09:00](assets/sync_detail.png)

The sync runs on its schedule. Its **Runs** tab shows each run and how many members it sent. In Meta Ads Manager, the Custom Audience appears under **Audiences**.

> NOTE: The sample emails are at `example.com`, so Meta matches almost none of them, and the Custom Audience reports a very small or unavailable size. That is expected. With your own customer data, the same sync matches real Meta users.

<!-- ------------------------ -->
## Clean Up

To remove everything this guide created, run the following as `ACCOUNTADMIN`. The same script is in [`assets/cleanup.sql`](https://github.com/Snowflake-Labs/sfquickstarts/blob/master/site/sfguides/src/build-and-activate-audiences-with-zeotap/assets/cleanup.sql).

```sql
USE ROLE ACCOUNTADMIN;

-- Stops the app's services and drops its compute pools, warehouses and
-- the schemas it created in ZEOTAP_QUICKSTART.
DROP APPLICATION IF EXISTS ZEOTAP_COMPOSABLE_CDP CASCADE;

-- The proxy identity from setup Step 2.
DROP USER IF EXISTS ZEOTAP_PROXY_USER;
DROP ROLE IF EXISTS ZEOTAP_PROXY_ROLE;

-- The sample data.
DROP DATABASE IF EXISTS ZEOTAP_QUICKSTART;
```

The external access integrations Snowflake created when you clicked **Allow** belong to your account. List them with `SHOW EXTERNAL ACCESS INTEGRATIONS;` and drop the ones you no longer need with `DROP EXTERNAL ACCESS INTEGRATION <name>;`.

In Meta Ads Manager, delete the `Zeotap quickstart - high-value recent buyers` Custom Audience if you don't want to keep it.

<!-- ------------------------ -->
## Conclusion and Resources

You installed a customer data platform inside your Snowflake account, built an audience on your own tables without writing SQL, and kept a Meta Custom Audience in step with it. The audience was built where the data lives: the app read your tables with grants you could see, and the only thing that left your account was the hashed emails of one audience, sent to the hosts you approved.

### What You Learned

- How to install the Zeotap Native App and complete its setup
- How to grant the app read access to one database
- How to model and relate customers and orders
- How to define a computed attribute and build an audience on it
- How to approve outbound access for one destination and sync an audience to it

### Related Resources

- [Zeotap Native App documentation](https://composable-docs.zeotap.com/snowflake-native-app)
- [Audience builder](https://composable-docs.zeotap.com/segment/audiences/creating-an-audience)
- [Facebook Ads (Meta) destination](https://composable-docs.zeotap.com/destinations/advertising/facebook)
- [Snowflake Native Apps overview](https://docs.snowflake.com/en/developer-guide/native-apps/native-apps-about)
- [Snowpark Container Services](https://docs.snowflake.com/en/developer-guide/snowpark-container-services/overview)
