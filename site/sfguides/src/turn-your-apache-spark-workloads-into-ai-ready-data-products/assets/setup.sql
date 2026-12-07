-- Setup for the "Turn your Apache Spark Workloads into AI-Ready Data Products" quickstart.
-- Run in a Snowsight SQL worksheet with a role that can create databases and warehouses
-- (for example SYSADMIN).

CREATE WAREHOUSE IF NOT EXISTS LAB_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    COMMENT = 'Spark migration quickstart';

CREATE DATABASE IF NOT EXISTS DEMO_DB COMMENT = 'Spark migration quickstart';
CREATE SCHEMA IF NOT EXISTS DEMO_DB.FINANCE;

USE WAREHOUSE LAB_WH;
USE SCHEMA DEMO_DB.FINANCE;

-- Internal stage that replaces the local ../../data folder the PySpark notebooks read from.
CREATE STAGE IF NOT EXISTS LAB_STAGE
    ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
    COMMENT = 'accounts.csv and transactions.csv for the quickstart';

-- After uploading the two CSV files (Snowsight or `snow stage copy`), confirm they landed:
LIST @DEMO_DB.FINANCE.LAB_STAGE;

-- Cleanup (run when you finish the quickstart):
-- DROP DATABASE IF EXISTS DEMO_DB;
-- DROP WAREHOUSE IF EXISTS LAB_WH;
