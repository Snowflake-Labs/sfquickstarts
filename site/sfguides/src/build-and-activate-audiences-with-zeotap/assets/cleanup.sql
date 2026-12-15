-- =============================================================================
-- Zeotap Native App quickstart: clean up
--
-- Removes everything the guide created. Run as ACCOUNTADMIN.
-- If you chose another application name at install, replace
-- ZEOTAP_COMPOSABLE_CDP below with yours.
-- =============================================================================

USE ROLE ACCOUNTADMIN;

-- Stops the app's services and drops its compute pools, warehouses and the
-- schemas it created in ZEOTAP_QUICKSTART. Drop the app before the database:
-- the app owns schemas inside it.
DROP APPLICATION IF EXISTS ZEOTAP_COMPOSABLE_CDP CASCADE;

-- The proxy identity from setup Step 2.
DROP USER IF EXISTS ZEOTAP_PROXY_USER;
DROP ROLE IF EXISTS ZEOTAP_PROXY_ROLE;

-- The sample data.
DROP DATABASE IF EXISTS ZEOTAP_QUICKSTART;

-- The external access integrations Snowflake created when you clicked Allow
-- belong to your account, not the app. List them, then drop the ones you no
-- longer need:
SHOW EXTERNAL ACCESS INTEGRATIONS;
-- DROP EXTERNAL ACCESS INTEGRATION <name>;
