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

-- Optional: compute for the notebooks.
-- Notebooks in Workspaces run on a compute pool, through a notebook service you create the first time you
-- connect a notebook. Accounts include a default pool, SYSTEM_COMPUTE_POOL_CPU. Check that your role can see it:
SHOW COMPUTE POOLS;
-- If SYSTEM_COMPUTE_POOL_CPU is listed and your role has USAGE on it, you need nothing else. Otherwise, either
-- grant your role access to it (run as ACCOUNTADMIN):
--   GRANT USAGE ON COMPUTE POOL SYSTEM_COMPUTE_POOL_CPU TO ROLE <your_role>;
-- or create a small pool for this lab (needs CREATE COMPUTE POOL on the account, which ACCOUNTADMIN has):
--   CREATE COMPUTE POOL IF NOT EXISTS LAB_NOTEBOOK_POOL
--       MIN_NODES = 1
--       MAX_NODES = 1
--       INSTANCE_FAMILY = CPU_X64_XS
--       AUTO_SUSPEND_SECS = 600
--       COMMENT = 'Notebook compute for the Spark migration quickstart';
--   GRANT USAGE ON COMPUTE POOL LAB_NOTEBOOK_POOL TO ROLE <your_role>;

-- Cleanup (run when you finish the quickstart):
-- DROP DATABASE IF EXISTS DEMO_DB;
-- DROP WAREHOUSE IF EXISTS LAB_WH;
-- DROP COMPUTE POOL IF EXISTS LAB_NOTEBOOK_POOL;  -- only if you created it
