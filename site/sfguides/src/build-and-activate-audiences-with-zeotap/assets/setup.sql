-- =============================================================================
-- Zeotap Native App quickstart: sample data
--
-- Creates ZEOTAP_QUICKSTART.RETAIL with two tables of synthetic retail data:
--   CUSTOMERS  5,000 rows, one per customer
--   ORDERS    25,000 rows, one per order over the last 365 days
--
-- Everything is generated in Snowflake (no files to download) and is
-- deterministic, so every reader gets the same rows and the same audience
-- size. Order dates are relative to the day you run this script.
--
-- Run as ACCOUNTADMIN (or any role that can create a database), on any
-- warehouse. It finishes in a few seconds on an XSMALL warehouse.
-- =============================================================================

USE ROLE ACCOUNTADMIN;

CREATE OR REPLACE DATABASE ZEOTAP_QUICKSTART;
CREATE OR REPLACE SCHEMA ZEOTAP_QUICKSTART.RETAIL;
USE SCHEMA ZEOTAP_QUICKSTART.RETAIL;

-- -----------------------------------------------------------------------------
-- CUSTOMERS: who your customers are.
-- Every tenth customer (customer number ending in 0) is a big spender, which
-- gives the audience in this guide something to find. One in five customers
-- (customer number ending in 3 or 8) has not opted in to marketing.
-- -----------------------------------------------------------------------------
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

-- -----------------------------------------------------------------------------
-- ORDERS: what they bought, and when.
-- Big spenders' orders are worth four times as much.
-- -----------------------------------------------------------------------------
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
        -- HASH is deterministic, so these look random but are the same for everyone.
        1 + ABS(HASH(i, 'customer')) % 5000   AS customer_no,
        ABS(HASH(i, 'time')) % 525600         AS minutes_ago,   -- 525,600 minutes = 365 days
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

-- -----------------------------------------------------------------------------
-- Check what you loaded.
-- -----------------------------------------------------------------------------
SELECT 'CUSTOMERS' AS table_name, COUNT(*) AS row_count FROM CUSTOMERS
UNION ALL
SELECT 'ORDERS', COUNT(*) FROM ORDERS;
