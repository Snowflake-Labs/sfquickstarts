author: Vino Duraisamy, Jeremiah Hansen
id: build-state-aware-dbt-pipelines-on-iceberg
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/data-engineering, snowflake-site:taxonomy/product/ai
language: en
summary: Build a dbt Projects on Snowflake pipeline on Snowflake-managed Iceberg tables that rebuilds only what changed, then serve it through a dbt-built semantic view, a Cortex Agent and Cortex Code skills.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues


# Build State-Aware dbt Pipelines on Iceberg with Cortex Code
<!-- ------------------------ -->
## Overview

A dbt project that rebuilds everything on every run wastes compute and time. In this guide you run a dbt project entirely inside Snowflake and use the run history Snowflake keeps on the project object to rebuild only what a change touches: changed code, newly landed data, or a failed run.

The project analyzes one day of public GitHub events from GH Archive (3.76M events) to find the most popular open source repos. Its marts are Snowflake-managed Apache Iceberg tables, its semantic layer is built by dbt in the same DAG, and a Cortex Agent answers questions on top. You finish by making the workflow reproducible for Cortex Code with an `AGENTS.md` file and a project skill.

### What You'll Learn
- How to materialize dbt marts as Snowflake-managed Iceberg tables, including an incremental fact
- How to rebuild only changed code with `state:modified+` and `SYSTEM$DBT_GET_LAST_SUCCESSFUL_RUN_TARGET`
- How to process only newly landed data with `source_status:fresher+`
- How to rerun only what broke with `result:error+` and `result:fail` using `SYSTEM$DBT_GET_LAST_FAILED_RUN_TARGET`
- How to build a semantic view with dbt and put a Cortex Agent on top of it
- How to run Slim CI from GitHub Actions with key-pair auth and a scoped role
- How to capture project rules and workflows for Cortex Code with `AGENTS.md` and skills

### What You'll Build
A GitHub insights dbt project deployed from Git as a Snowflake dbt project object. It has six Iceberg marts, an hourly incremental fact table, a semantic view with verified queries, a Cortex Agent, an hourly task, and Slim CI and prod deploy workflows.

### Prerequisites
- Access to a [Snowflake account](https://signup.snowflake.com/?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_cta=developer-guides)
- A role that can create databases, roles, warehouses, API integrations and external access integrations (for example `ACCOUNTADMIN`)

### What You'll Need
- A GitHub account, so you can fork the project repo
- Familiarity with dbt models, sources, tests and selectors

<!-- ------------------------ -->
## Setup

### Fork the repo

Fork [vinodhini-sd/dbt-iceberg-state-aware-pipelines](https://github.com/vinodhini-sd/dbt-iceberg-state-aware-pipelines). The demo uses three branches:

- `main`: the baseline project
- `demo-step2-new-column`: adds `REPO_AGE_DAYS` to `dim_repos`
- `demo-step4-broken`: references a column that does not exist, so the build fails

> **Note:** On the fork page, clear **Copy the main branch only**. Otherwise your fork won't have the two demo branches.

### Project layout

```
models/
  sources.yml               landing.github_events (freshness), raw.repo_metadata
  staging/                  stg_github_events, stg_repo_metadata
  intermediate/             int_repo_activity_hourly, int_developer_activity
  marts/                    dim_repos, fct_repo_activity_hourly, mart_trending_repos,
                            mart_org_scoreboard, mart_repo_language_trends,
                            mart_ai_repo_leaderboard
  semantic/                 sv_github_activity
macros/snowflake_managed_iceberg.sql
setup/                      load_data.sql, repo_metadata.csv
ci/                         slim_ci.sql, deploy_prod.sql, agent.sql, service_user.sql
demo/                       00_reset.sql to 05_semantic_view.sql
.github/workflows/          slim-ci.yml, deploy-prod.yml
.snowflake/cortex/skills/   dbt-iceberg-model
AGENTS.md
```

The DAG has two branches, and each selector in this guide picks a different part of it:

- `landing.github_events → stg_github_events → int_* → fct_repo_activity_hourly, mart_trending_repos, mart_org_scoreboard, mart_repo_language_trends`
- `raw.repo_metadata → stg_repo_metadata → dim_repos → sv_github_activity → mart_ai_repo_leaderboard`

### Create Snowflake objects

The project references the database `GITHUB_INSIGHTS`, the role `DBT_ICEBERG_DEPLOYER_RL` and the warehouse `GITHUB_INSIGHTS_WH`. Every file in the repo already uses these names, so create them exactly as shown.

```sql
USE ROLE ACCOUNTADMIN;

CREATE ROLE IF NOT EXISTS DBT_ICEBERG_DEPLOYER_RL;
SET my_user = CURRENT_USER();
GRANT ROLE DBT_ICEBERG_DEPLOYER_RL TO USER IDENTIFIER($my_user);

CREATE WAREHOUSE IF NOT EXISTS GITHUB_INSIGHTS_WH WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60;
GRANT USAGE ON WAREHOUSE GITHUB_INSIGHTS_WH TO ROLE DBT_ICEBERG_DEPLOYER_RL;

CREATE DATABASE IF NOT EXISTS GITHUB_INSIGHTS;
GRANT OWNERSHIP ON DATABASE GITHUB_INSIGHTS TO ROLE DBT_ICEBERG_DEPLOYER_RL;
GRANT EXECUTE TASK ON ACCOUNT TO ROLE DBT_ICEBERG_DEPLOYER_RL;

USE ROLE DBT_ICEBERG_DEPLOYER_RL;
CREATE SCHEMA IF NOT EXISTS GITHUB_INSIGHTS.RAW;
CREATE SCHEMA IF NOT EXISTS GITHUB_INSIGHTS.WEBINAR_LANDING;
CREATE SCHEMA IF NOT EXISTS GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS;
CREATE SCHEMA IF NOT EXISTS GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS_CI;
CREATE SCHEMA IF NOT EXISTS GITHUB_INSIGHTS.GIT;
```

### Connect the Git repo

Point the API integration at your GitHub account, then create the Git repository object from your fork.

```sql
USE ROLE ACCOUNTADMIN;
CREATE OR REPLACE API INTEGRATION github_insights_git_api_integration
  API_PROVIDER = git_https_api
  API_ALLOWED_PREFIXES = ('https://github.com/<your-github-user>')
  ENABLED = TRUE;
GRANT USAGE ON INTEGRATION github_insights_git_api_integration TO ROLE DBT_ICEBERG_DEPLOYER_RL;

USE ROLE DBT_ICEBERG_DEPLOYER_RL;
CREATE OR REPLACE GIT REPOSITORY GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS
  API_INTEGRATION = github_insights_git_api_integration
  ORIGIN = 'https://github.com/<your-github-user>/dbt-iceberg-state-aware-pipelines.git';
```

### Allow dbt package downloads

`packages.yml` installs `Snowflake-Labs/dbt_semantic_view`, so the project needs an external access integration for dbt Hub and GitHub.

```sql
USE ROLE ACCOUNTADMIN;
CREATE OR REPLACE NETWORK RULE GITHUB_INSIGHTS.GIT.dbt_deps_network_rule
  MODE = EGRESS
  TYPE = HOST_PORT
  VALUE_LIST = ('hub.getdbt.com', 'codeload.github.com');

CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION DBT_ICEBERG_DEMO_DEPS_EAI
  ALLOWED_NETWORK_RULES = (GITHUB_INSIGHTS.GIT.dbt_deps_network_rule)
  ENABLED = TRUE;
GRANT USAGE ON INTEGRATION DBT_ICEBERG_DEMO_DEPS_EAI TO ROLE DBT_ICEBERG_DEPLOYER_RL;
```

### Load the GitHub events

The landing table holds the GH Archive events for 2026-04-01 UTC. `INGESTED_AT` drives source freshness. Hours 22:00 and 23:00 stay in `RAW.GITHUB_EVENTS` and are landed during the fresh-data step.

```sql
USE ROLE DBT_ICEBERG_DEPLOYER_RL;
CREATE OR REPLACE TABLE GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS (
  EVENT_ID STRING, EVENT_TYPE STRING, ACTOR_ID NUMBER, ACTOR_LOGIN STRING,
  REPO_ID NUMBER, REPO_NAME STRING, ORG_ID NUMBER, ORG_LOGIN STRING,
  CREATED_AT TIMESTAMP_NTZ, INGESTED_AT TIMESTAMP_NTZ, SOURCE_FILE STRING
);
```

Now run **setup/load_data.sql**. It loads two raw tables and fills the landing table:

- `RAW.GITHUB_EVENTS`: a Python stored procedure downloads the 24 hourly GH Archive files for 2026-04-01 into an internal stage, then loads them with one `COPY INTO`. GH Archive files never change, so you get the same counts as this guide.
- `RAW.REPO_METADATA`: 868 repos enriched from the GitHub REST API. The repo ships them as **setup/repo_metadata.csv**, read straight from the Git repository object, so you don't need a GitHub token.
- `WEBINAR_LANDING.GITHUB_EVENTS`: hours 00 to 21. `INGESTED_AT` keeps the event time, so the source starts out stale.

The procedure needs an external access integration for `data.gharchive.org`, which only ACCOUNTADMIN can create:

```sql
USE ROLE ACCOUNTADMIN;
CREATE OR REPLACE NETWORK RULE GITHUB_INSIGHTS.RAW.GHARCHIVE_NETWORK_RULE
  MODE = EGRESS
  TYPE = HOST_PORT
  VALUE_LIST = ('data.gharchive.org');

CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION GHARCHIVE_EAI
  ALLOWED_NETWORK_RULES = (GITHUB_INSIGHTS.RAW.GHARCHIVE_NETWORK_RULE)
  ENABLED = TRUE;
GRANT USAGE ON INTEGRATION GHARCHIVE_EAI TO ROLE DBT_ICEBERG_DEPLOYER_RL;
```

The rest runs as the deployer role. The procedure stages each file and loads them all in one pass:

```sql
USE ROLE DBT_ICEBERG_DEPLOYER_RL;
USE WAREHOUSE GITHUB_INSIGHTS_WH;

CREATE OR REPLACE TABLE GITHUB_INSIGHTS.RAW.GITHUB_EVENTS (
  EVENT_ID STRING, EVENT_TYPE STRING, ACTOR_ID NUMBER, ACTOR_LOGIN STRING,
  REPO_ID NUMBER, REPO_NAME STRING, ORG_ID NUMBER, ORG_LOGIN STRING,
  CREATED_AT TIMESTAMP_NTZ, INGESTED_AT TIMESTAMP_NTZ, SOURCE_FILE STRING
) COMMENT = 'GitHub public events from GH Archive';

CREATE OR REPLACE TABLE GITHUB_INSIGHTS.RAW.REPO_METADATA (
  REPO_ID NUMBER NOT NULL, REPO_NAME STRING, DESCRIPTION STRING, LANGUAGE STRING,
  TOPICS ARRAY, LICENSE STRING, STARGAZERS_COUNT NUMBER, FORKS_COUNT NUMBER,
  OPEN_ISSUES NUMBER, CREATED_AT TIMESTAMP_NTZ, UPDATED_AT TIMESTAMP_NTZ,
  OWNER_TYPE STRING, IS_FORK BOOLEAN, ENRICHED_AT TIMESTAMP_NTZ
) COMMENT = 'Repo metadata from the GitHub REST API, snapshot taken 2026-04-02';

CREATE OR REPLACE STAGE GITHUB_INSIGHTS.RAW.GHARCHIVE_STAGE
  COMMENT = 'GH Archive hourly .json.gz files';

CREATE OR REPLACE PROCEDURE GITHUB_INSIGHTS.RAW.LOAD_GHARCHIVE_DAY(DAY STRING)
  RETURNS STRING
  LANGUAGE PYTHON
  RUNTIME_VERSION = '3.11'
  PACKAGES = ('snowflake-snowpark-python', 'requests')
  HANDLER = 'run'
  EXTERNAL_ACCESS_INTEGRATIONS = (GHARCHIVE_EAI)
AS
$$
import os
import requests

def run(session, day):
    for hour in range(24):
        name = f"{day}-{hour}.json.gz"
        path = f"/tmp/{name}"
        with requests.get(f"https://data.gharchive.org/{name}", stream=True, timeout=300) as r:
            r.raise_for_status()
            with open(path, "wb") as f:
                for chunk in r.iter_content(chunk_size=8 * 1024 * 1024):
                    f.write(chunk)
        session.file.put(path, "@GITHUB_INSIGHTS.RAW.GHARCHIVE_STAGE",
                         auto_compress=False, overwrite=True)
        os.remove(path)

    session.sql("""
        COPY INTO GITHUB_INSIGHTS.RAW.GITHUB_EVENTS
        FROM (
          SELECT $1:id::STRING, $1:type::STRING, $1:actor.id::NUMBER, $1:actor.login::STRING,
                 $1:repo.id::NUMBER, $1:repo.name::STRING, $1:org.id::NUMBER, $1:org.login::STRING,
                 $1:created_at::TIMESTAMP_NTZ, CURRENT_TIMESTAMP()::TIMESTAMP_NTZ, METADATA$FILENAME
          FROM @GITHUB_INSIGHTS.RAW.GHARCHIVE_STAGE
        )
        FILE_FORMAT = (TYPE = JSON COMPRESSION = GZIP)
    """).collect()
    n = session.table("GITHUB_INSIGHTS.RAW.GITHUB_EVENTS").count()
    return f"Loaded {n} events for {day}"
$$;

-- Downloads ~1.3 GB from GH Archive
CALL GITHUB_INSIGHTS.RAW.LOAD_GHARCHIVE_DAY('2026-04-01');
```

Next, load the repo metadata snapshot from the Git repository object and land hours 00 to 21:

```sql
CREATE OR REPLACE FILE FORMAT GITHUB_INSIGHTS.RAW.CSV_HEADER
  TYPE = CSV
  SKIP_HEADER = 1
  FIELD_OPTIONALLY_ENCLOSED_BY = '"'
  EMPTY_FIELD_AS_NULL = FALSE;

INSERT INTO GITHUB_INSIGHTS.RAW.REPO_METADATA
SELECT $1::NUMBER, $2, $3, $4, PARSE_JSON($5)::ARRAY, $6, $7::NUMBER, $8::NUMBER, $9::NUMBER,
       $10::TIMESTAMP_NTZ, $11::TIMESTAMP_NTZ, $12, $13::BOOLEAN, $14::TIMESTAMP_NTZ
FROM @GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/main/setup/repo_metadata.csv
  (FILE_FORMAT => 'GITHUB_INSIGHTS.RAW.CSV_HEADER');

INSERT INTO GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS
SELECT EVENT_ID, EVENT_TYPE, ACTOR_ID, ACTOR_LOGIN, REPO_ID, REPO_NAME, ORG_ID, ORG_LOGIN,
       CREATED_AT, CREATED_AT AS INGESTED_AT, SOURCE_FILE
FROM GITHUB_INSIGHTS.RAW.GITHUB_EVENTS
WHERE CREATED_AT < '2026-04-01 22:00:00';

SELECT
  (SELECT COUNT(*) FROM GITHUB_INSIGHTS.RAW.GITHUB_EVENTS)            AS raw_events,
  (SELECT COUNT(*) FROM GITHUB_INSIGHTS.RAW.REPO_METADATA)            AS repos,
  (SELECT COUNT(*) FROM GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS) AS landed_events;
```

You should see about 3.76M raw events, 868 repos and about 3.45M landed events.

### Create the dbt project object

```sql
USE ROLE DBT_ICEBERG_DEPLOYER_RL;
ALTER GIT REPOSITORY GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS FETCH;

CREATE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  FROM '@GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/main'
  DBT_VERSION = '1.12.3'
  EXTERNAL_ACCESS_INTEGRATIONS = (DBT_ICEBERG_DEMO_DEPS_EAI);
```

Then run `demo/00_reset.sql`. It leaves landing data up to 21:59, deploys `main` and runs a full build. The last query should return `max_hour = 2026-04-01 21:00` and `hours = 22`.

```sql
-- 1. Remove the "fresh" hours that step 3 lands
DELETE FROM GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS
WHERE CREATED_AT >= '2026-04-01 22:00:00';

-- 2. Deploy main to the prod project (keeps run history, unlike CREATE OR REPLACE)
ALTER GIT REPOSITORY GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS FETCH;
ALTER DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  DEPLOY FROM '@GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/main';

-- 3. Rebuild everything from scratch so the incremental fact only holds hours 00-21
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'build --full-refresh';

-- 4. Check: expect max hour 21:00 and 22 hours
SELECT MAX(EVENT_HOUR) AS max_hour, COUNT(DISTINCT EVENT_HOUR) AS hours, COUNT(*) AS rows_
FROM GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.FCT_REPO_ACTIVITY_HOURLY;
```

> Each section below depends on the run history the previous one created. Run them in order, and rerun `00_reset.sql` to start over.

<!-- ------------------------ -->
## Build Iceberg Marts

### Configure the marts

One block in `dbt_project.yml` makes every mart a Snowflake-managed Iceberg table. Snowflake manages the storage, so there is no external volume, bucket, compaction or snapshot cleanup to run.

```yaml
flags:
  enable_iceberg_materializations: true

models:
  webinar_dbt_github_insights:
    +snowflake_warehouse: GITHUB_INSIGHTS_WH
    staging:
      +materialized: view
    intermediate:
      +materialized: view
    marts:
      # Snowflake-managed Iceberg: open format, storage managed by Snowflake
      +materialized: table
      +table_format: iceberg
      +external_volume: SNOWFLAKE_MANAGED
    semantic:
      +materialized: semantic_view
```

### Override the Iceberg CTAS

dbt-snowflake always emits `BASE_LOCATION`, and Snowflake-managed storage rejects it. `macros/snowflake_managed_iceberg.sql` overrides `snowflake__create_table_built_in_sql` and skips `BASE_LOCATION` only when the external volume is `SNOWFLAKE_MANAGED`:

```sql
create or replace iceberg table {{ relation }}
    {%- if contract_config.enforced %}
    {{ get_table_columns_and_constraints() }}
    {%- endif %}
    {{ optional('external_volume', catalog_relation.external_volume, "'") }}
    catalog = 'SNOWFLAKE'  -- required, and always SNOWFLAKE for built-in Iceberg tables
    {%- if (catalog_relation.external_volume or '') | upper != 'SNOWFLAKE_MANAGED' %}
    base_location = '{{ catalog_relation.base_location }}'
    {%- endif %}
```

Customer-managed external volumes behave as before. Remove the macro once the adapter handles this natively.

### Make the fact incremental

`fct_repo_activity_hourly` merges on its grain and reprocesses the last 2 hours on each run to catch late events:

```sql
{{
  config(
    materialized='incremental',
    table_format='iceberg',
    unique_key=['REPO_ID', 'EVENT_HOUR'],
    incremental_strategy='merge'
  )
}}

-- Incremental Iceberg fact. Each run reprocesses the last 2 hours to catch late events.
SELECT
    REPO_ID,
    REPO_NAME,
    OWNER_NAME,
    SHORT_REPO_NAME,
    EVENT_HOUR,
    TOTAL_EVENTS,
    STARS,
    FORKS,
    PULL_REQUESTS,
    ISSUE_EVENTS,
    PUSHES,
    COMMENTS,
    UNIQUE_CONTRIBUTORS
FROM {{ ref('int_repo_activity_hourly') }}
{% if is_incremental() %}
WHERE EVENT_HOUR >= (SELECT DATEADD('hour', -2, MAX(EVENT_HOUR)) FROM {{ this }})
{% endif %}
```

### Test sources and staging

Freshness on `INGESTED_AT` drives the fresh-data step later. Source tests catch bad files before they reach the marts.

```yaml
sources:
  # GitHub events land here hourly. Freshness drives source_status:fresher+.
  - name: landing
    database: GITHUB_INSIGHTS
    schema: WEBINAR_LANDING
    tables:
      - name: github_events
        description: "GitHub public events from GH Archive, appended as each hourly file lands"
        config:
          loaded_at_field: INGESTED_AT
          freshness:
            warn_after: {count: 1, period: hour}
        columns:
          - name: EVENT_ID
            description: "Unique event identifier. Raw can contain duplicate loads; deduped in stg_github_events."
            data_tests:
              - not_null
              - unique:
                  config:
                    severity: warn
          - name: EVENT_TYPE
            description: "WatchEvent, PushEvent, ForkEvent, etc."
            data_tests: [not_null]
          - name: CREATED_AT
            description: "Event timestamp"
            data_tests: [not_null]
```

`stg_github_events` also has a named `accepted_event_types` test on `EVENT_TYPE`, which lists the 16 GH Archive event types.

### Inspect the marts

Run `demo/01_iceberg_marts.sql`:

```sql
SHOW ICEBERG TABLES IN SCHEMA GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS;

SELECT "name", "external_volume_name", "catalog_name", "base_location"
FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()));

-- Popular open repos, straight from an Iceberg mart
SELECT TRENDING_RANK, REPO_NAME, TOTAL_STARS, TOTAL_FORKS, TOTAL_CONTRIBUTORS, ROUND(STAR_SHARE, 2) AS STAR_SHARE
FROM GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.MART_TRENDING_REPOS
ORDER BY TRENDING_RANK
LIMIT 10;
```

You should see six Iceberg tables with `external_volume_name = SNOWFLAKE_MANAGED` and `catalog_name = SNOWFLAKE`.

<!-- ------------------------ -->
## Rebuild Changed Code

Product wants repo age next to every repo. Branch `demo-step2-new-column` adds one line to `models/marts/dim_repos.sql`:

```sql
DATEDIFF('day', REPO_CREATED_AT, '2026-04-01'::DATE) AS REPO_AGE_DAYS
```

Run `demo/02_state_modified.sql`:

```sql
-- 1. Ship the code change (in real life: merge the PR, or edit in Workspaces)
ALTER GIT REPOSITORY GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS FETCH;
ALTER DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  DEPLOY FROM '@GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/demo-step2-new-column';

-- 2. Preview: which models does state:modified+ pick? (dim_repos + 3 downstream)
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'ls --select state:modified+ --state ./imports/state --resource-type model'
  IMPORTS = (SYSTEM$DBT_GET_LAST_SUCCESSFUL_RUN_TARGET('GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS') AS 'state')
  WRITEBACK = FALSE;

-- 3. Build only those: 10 of 44 nodes
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'build --select state:modified+ --state ./imports/state'
  IMPORTS = (SYSTEM$DBT_GET_LAST_SUCCESSFUL_RUN_TARGET('GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS') AS 'state');

-- 4. The new column is live in the Iceberg table
SELECT REPO_NAME, LANGUAGE, STARGAZERS_COUNT, REPO_AGE_DAYS
FROM GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.DIM_REPOS
ORDER BY STARGAZERS_COUNT DESC
LIMIT 10;
```

What happens:

- The preview selects 4 models: `dim_repos`, `mart_repo_language_trends`, `sv_github_activity` and `mart_ai_repo_leaderboard`. The events branch of the DAG doesn't move.
- The build runs 10 nodes, models plus their tests, instead of the full project.
- `SYSTEM$DBT_GET_LAST_SUCCESSFUL_RUN_TARGET` returns the manifest from the last good run. Snowflake keeps every run's artifacts on the project object, so you don't manage a bucket of manifests.
- Use `+state:modified+` to rebuild upstream models too.

> Always redeploy with `ALTER DBT PROJECT ... DEPLOY FROM`. `CREATE OR REPLACE DBT PROJECT` deletes the run history that the `state:`, `result:` and `source_status:` selectors need.

In a Workspace, the same thing is Run → Advanced options → **Defer to Production** with args `build --target ci --select state:modified+`. Use `--target ci`, because the `dev` target points at the prod schema.

<!-- ------------------------ -->
## Process Fresh Data

The ingestion job just dropped two more hours of events. Rebuild only what reads that source. Run `demo/03_fresh_data.sql` one statement at a time:

```sql
-- 1. Freshness snapshot BEFORE the load: landing.github_events is stale (WARN)
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'source freshness';
-- Remember that run: it is the "previous" state to compare against
SET prev_freshness_qid = LAST_QUERY_ID();

-- 2. New data lands: hours 22:00 and 23:00 (~308K events). INGESTED_AT is UTC.
INSERT INTO GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS
SELECT EVENT_ID, EVENT_TYPE, ACTOR_ID, ACTOR_LOGIN, REPO_ID, REPO_NAME, ORG_ID, ORG_LOGIN,
       CREATED_AT, SYSDATE() AS INGESTED_AT, SOURCE_FILE
FROM GITHUB_INSIGHTS.RAW.GITHUB_EVENTS
WHERE CREATED_AT >= '2026-04-01 22:00:00';

-- 3. Freshness AFTER the load: now PASS
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'source freshness';

-- 4. Build only what sits downstream of the fresher source.
--    repo_metadata did not change, so stg_repo_metadata and dim_repos are skipped.
--    IMPORTS needs a literal, so build the statement around the saved query ID.
EXECUTE IMMEDIATE $$
DECLARE
  stmt STRING;
  res RESULTSET;
BEGIN
  stmt := 'EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS ' ||
          'ARGS = ''build --select source_status:fresher+ --state ./imports/state/target'' ' ||
          'IMPORTS = (SYSTEM$LOCATE_DBT_ARTIFACTS(''' || $prev_freshness_qid || ''') AS ''state'')';
  res := (EXECUTE IMMEDIATE :stmt);
  RETURN TABLE(res);
END;
$$;

-- 5. The incremental Iceberg fact merged only the new hours (about 130K rows, not 1.8M)
SELECT EVENT_HOUR, COUNT(*) AS repo_hours, SUM(TOTAL_EVENTS) AS events
FROM GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.FCT_REPO_ACTIVITY_HOURLY
WHERE EVENT_HOUR >= '2026-04-01 20:00:00'
GROUP BY EVENT_HOUR
ORDER BY EVENT_HOUR;
```

What happens:

- Freshness goes from WARN to PASS after 308,272 events land.
- `source_status:fresher+` compares the two freshness snapshots and builds 36 of 45 nodes. `stg_repo_metadata` and `dim_repos` are skipped because their source didn't change.
- The incremental fact merges 130,427 rows for the new hours instead of rebuilding 1.86M.

You save twice: the selector skips the branches that didn't change, and the incremental model only merges new rows in the branch that did. In production, run steps 3 and 4 in a task after your loader.

<!-- ------------------------ -->
## Rerun Failed Nodes

Run `demo/04_retry_failed.sql`. It covers a code failure and a data failure.

### Bad code: result:error+

Branch `demo-step4-broken` adds `SUM(PUSH_SIZE)` to `int_developer_activity`, but staging has no such column.

```sql
-- 1. A bad change ships: int_developer_activity references PUSH_SIZE, which stg does not have
ALTER DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  DEPLOY FROM '@GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/demo-step4-broken';

-- 2. The hourly job fails: int_developer_activity errors, mart_org_scoreboard is skipped,
--    everything else succeeds. This statement returns an error on purpose.
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'build';

-- 3. Fix ships (back to the good code)
ALTER DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  DEPLOY FROM '@GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/demo-step2-new-column';

-- 4. Rerun only what failed and what it blocked: 7 of 45 nodes
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'build --select result:error+ --state ./imports/state'
  IMPORTS = (SYSTEM$DBT_GET_LAST_FAILED_RUN_TARGET('GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS', 'run,build') AS 'state');
```

`SYSTEM$DBT_GET_LAST_FAILED_RUN_TARGET` hands dbt the failed run's `run_results.json`. `result:error+` selects what errored plus what it blocked: the broken model, its tests and the skipped mart.

### Bad data: result:fail

A corrupt file lands with 50 events missing `EVENT_TYPE`.

```sql
-- 5. A corrupt file lands: 50 events with a NULL EVENT_TYPE
INSERT INTO GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS
SELECT 'bad-' || EVENT_ID, NULL, ACTOR_ID, ACTOR_LOGIN, REPO_ID, REPO_NAME, ORG_ID, ORG_LOGIN,
       CREATED_AT, SYSDATE(), '2026-04-01-23-corrupt.json.gz'
FROM GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS
WHERE CREATED_AT >= '2026-04-01 23:00:00' AND REPO_ID IS NOT NULL
LIMIT 50;

-- 6. Build fails at the source not_null test; 32 nodes downstream are skipped.
--    The repo metadata branch still builds. This statement returns an error on purpose.
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'build';

-- 7. Fix the data: quarantine the corrupt file
DELETE FROM GITHUB_INSIGHTS.WEBINAR_LANDING.GITHUB_EVENTS
WHERE SOURCE_FILE = '2026-04-01-23-corrupt.json.gz';

-- 8. Rerun the failed tests and everything they blocked: 36 of 45 nodes.
--    Tests have no children, so result:fail+ alone selects only the tests.
--    Adding result:skipped+ picks up the models the failure skipped.
EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  ARGS = 'build --select 1+result:fail+ result:skipped+ --state ./imports/state'
  IMPORTS = (SYSTEM$DBT_GET_LAST_FAILED_RUN_TARGET('GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS', 'run,build') AS 'state');
```

Unlike `dbt retry`, which replays the last command as-is, selectors let you decide what reruns after a fix.

> If the fix changes the test itself (for example its accepted values), dbt sees a new test and `result:fail` finds nothing. Use this pattern when the fix is to the data or to an upstream model.

<!-- ------------------------ -->
## Add Semantic Layer

### Build the semantic view with dbt

`models/semantic/sv_github_activity.sql` uses the `semantic_view` materialization from the [dbt_semantic_view](https://hub.getdbt.com/Snowflake-Labs/dbt_semantic_view/latest/) package. It is a regular node in the DAG, so `state:modified+` and `source_status:fresher+` rebuilt it in the earlier sections.

```sql
{{ config(materialized='semantic_view') }}

TABLES (
    activity AS {{ ref('fct_repo_activity_hourly') }}
        PRIMARY KEY (REPO_ID, EVENT_HOUR)
        WITH SYNONYMS = ('repo activity', 'github events')
        COMMENT = 'Hourly GitHub activity per repo (Iceberg fact)',
    repos AS {{ ref('dim_repos') }}
        PRIMARY KEY (REPO_ID)
        WITH SYNONYMS = ('repositories', 'projects')
        COMMENT = 'Repo metadata: language, topics, license. Only enriched repos are present.'
)

RELATIONSHIPS (
    activity_to_repos AS activity(REPO_ID) REFERENCES repos(REPO_ID)
)
```

The rest of the file defines dimensions with synonyms, 8 metrics (including `trending_score = stars*3 + forks*2 + PRs + issue events`), `AI_SQL_GENERATION` instructions and 3 verified queries.

### Query metrics by name

Run `demo/05_semantic_view.sql`:

```sql
SHOW SEMANTIC VIEWS IN SCHEMA GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS;

-- Query metrics by name: no joins, no GROUP BY, same definition everywhere
SELECT * FROM SEMANTIC_VIEW(
    GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.SV_GITHUB_ACTIVITY
    DIMENSIONS repos.language
    METRICS activity.total_stars, activity.trending_score, activity.active_repos
    WHERE repos.language <> 'Unknown'
) ORDER BY total_stars DESC LIMIT 10;

-- A dbt model built on top of the semantic view (models/marts/mart_ai_repo_leaderboard.sql)
SELECT * FROM GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.MART_AI_REPO_LEADERBOARD
ORDER BY TOTAL_STARS DESC LIMIT 10;
```

`mart_ai_repo_leaderboard` selects `FROM SEMANTIC_VIEW({{ ref('sv_github_activity') }} ...)`, so a downstream model reuses the governed metric definitions.

### Create the Cortex Agent

Run `ci/agent.sql` to create an agent that uses the semantic view as its Cortex Analyst tool. Recreate it whenever the semantic view changes.

```sql
CREATE OR REPLACE AGENT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS_AGENT
  COMMENT = 'Answers questions about GitHub activity from the dbt + Iceberg semantic view'
  PROFILE = '{"display_name": "GitHub Insights"}'
  FROM SPECIFICATION
  $$
  models:
    orchestration: auto

  instructions:
    response: "Be concise. Lead with the answer, then a short table. The data covers a single day (2026-04-01 UTC); say so when the question implies a longer time range. Language, topics and AI flag only exist for enriched repos; mention that when you filter on them."
    orchestration: "Use the GitHubActivity tool for every question about repos, stars, forks, PRs, pushes, languages, orgs or activity over time."
    sample_questions:
      - question: "Which AI repos gained the most stars?"
      - question: "Which programming languages got the most stars?"
      - question: "What was the busiest hour on GitHub?"

  tools:
    - tool_spec:
        type: "cortex_analyst_text_to_sql"
        name: "GitHubActivity"
        description: "Hourly GitHub activity per repo (stars, forks, PRs, pushes, events) joined to repo metadata (language, topics, license, AI flag). Built by dbt on Snowflake-managed Iceberg tables."
    - tool_spec:
        type: "data_to_chart"
        name: "data_to_chart"
        description: "Generates charts from query results"

  tool_resources:
    GitHubActivity:
      semantic_view: "GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.SV_GITHUB_ACTIVITY"
      execution_environment:
        type: "warehouse"
        warehouse: "GITHUB_INSIGHTS_WH"
  $$;
```

Open the agent in Snowflake Intelligence and ask *"Which AI repos gained the most stars?"* It answers from the matching verified query. The same metric definitions now serve SQL, dbt models and the agent.

<!-- ------------------------ -->
## Automate CI and Deploys

### Slim CI on pull requests

`.github/workflows/slim-ci.yml` runs on every PR that touches models, macros or project config. It deploys the PR branch as a separate CI project object and builds only `state:modified+` into the `_CI` schema, deferring unchanged upstream refs to prod.

```yaml
      - name: Validate branch name (it is interpolated into SQL)
        run: |
          [[ "$BRANCH" =~ ^[A-Za-z0-9._/-]+$ ]] || { echo "Unsupported branch name: $BRANCH"; exit 1; }
      - uses: actions/checkout@v4
      - uses: snowflakedb/snowflake-cli-action@v2.0
      - name: Fetch PR branch into Snowflake
        run: snow sql -x -q "ALTER GIT REPOSITORY GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS FETCH"
      - name: Deploy PR branch as CI project
        run: |
          snow sql -x -q "CREATE OR REPLACE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS_CI.WEBINAR_DBT_GITHUB_INSIGHTS_CI
            FROM '@GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/${BRANCH}'
            DBT_VERSION = '1.12.3'
            EXTERNAL_ACCESS_INTEGRATIONS = (DBT_ICEBERG_DEMO_DEPS_EAI)"
      - name: Build changed models only (state:modified+ with defer to prod)
        run: |
          snow sql -x -q "EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS_CI.WEBINAR_DBT_GITHUB_INSIGHTS_CI
            ARGS = 'build --target ci --state ./imports/state --defer --select state:modified+'
            IMPORTS = (SYSTEM\$DBT_GET_LAST_SUCCESSFUL_RUN_TARGET('GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS') AS 'state')"
```

The branch name is validated before it is used in SQL, which prevents SQL injection from crafted branch names.

### Configure key-pair auth

Both workflows authenticate as a service user with key-pair auth (`SNOWFLAKE_JWT`) and the scoped role `DBT_ICEBERG_DEPLOYER_RL`. Add these repository secrets in GitHub: `SNOWFLAKE_ACCOUNT`, `SNOWFLAKE_USER` and `SNOWFLAKE_PRIVATE_KEY_RAW`. Never commit credentials.

First generate a key pair on your machine. Keep **rsa_key.p8** out of the repo.

```bash
openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out rsa_key.p8 -nocrypt
openssl rsa -in rsa_key.p8 -pubout -out rsa_key.pub
```

Then run **ci/service_user.sql** as ACCOUNTADMIN. Paste the body of **rsa_key.pub**, without the `BEGIN` and `END` lines, into `RSA_PUBLIC_KEY`:

```sql
USE ROLE ACCOUNTADMIN;

CREATE USER IF NOT EXISTS SVC_DBT_ICEBERG_CI
  TYPE = SERVICE
  DEFAULT_ROLE = DBT_ICEBERG_DEPLOYER_RL
  DEFAULT_WAREHOUSE = GITHUB_INSIGHTS_WH
  COMMENT = 'GitHub Actions: Slim CI and prod deploys for the GitHub insights dbt project';

ALTER USER SVC_DBT_ICEBERG_CI SET RSA_PUBLIC_KEY = '<paste rsa_key.pub body here>';

GRANT ROLE DBT_ICEBERG_DEPLOYER_RL TO USER SVC_DBT_ICEBERG_CI;

DESC USER SVC_DBT_ICEBERG_CI;
```

`TYPE = SERVICE` means the user can't log in with a password. The deployer role already owns `GITHUB_INSIGHTS` and has the warehouse, both integrations and `EXECUTE TASK`, so the CI user needs only that role. In `DESC USER`, `RSA_PUBLIC_KEY_FP` should show a fingerprint.

Set the secrets: `SNOWFLAKE_ACCOUNT` is your account identifier (`<orgname>-<account_name>`), `SNOWFLAKE_USER` is `SVC_DBT_ICEBERG_CI`, and `SNOWFLAKE_PRIVATE_KEY_RAW` is the full contents of **rsa_key.p8**.

### Deploy to prod and schedule

`.github/workflows/deploy-prod.yml` runs `ci/deploy_prod.sql` on every push to `main`:

```sql
ALTER GIT REPOSITORY GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS FETCH;

ALTER DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS
  DEPLOY FROM '@GITHUB_INSIGHTS.GIT.WEBINAR_DBT_GITHUB_INSIGHTS/branches/main';

EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS ARGS = 'build';

-- Hourly incremental refresh of the Iceberg marts
CREATE OR REPLACE TASK GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.REFRESH_GITHUB_INSIGHTS
  WAREHOUSE = GITHUB_INSIGHTS_WH
  SCHEDULE = 'USING CRON 7 * * * * UTC'
  COMMENT = 'Hourly dbt build of the webinar_dbt_github_insights Iceberg marts'
AS
  EXECUTE DBT PROJECT GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS ARGS = 'build';
-- Tasks are created suspended. Resume to start the hourly schedule:
-- ALTER TASK GITHUB_INSIGHTS.WEBINAR_DBT_GITHUB_INSIGHTS.REFRESH_GITHUB_INSIGHTS RESUME;
```

<!-- ------------------------ -->
## Codify With Cortex Code

### AGENTS.md: the house rules

`AGENTS.md` at the repo root holds the project conventions. Cortex Code in Snowsight reads it automatically for every conversation in the workspace, and Cortex Code CLI reads it from the repo. It covers:

- Layers and prefixes: `stg_`, `int_`, `mart_`/`fct_`/`dim_`
- Read schemas with `DESCRIBE` before writing SQL, and never guess column names
- Tests on every model, Iceberg marts, and Iceberg-safe types (`TIMESTAMP_NTZ(6)`, no `VARIANT` or `ARRAY`)
- A **Running in Snowflake** section: `DEPLOY FROM` instead of `CREATE OR REPLACE`, and which selector to use for changed code, new data and failures

### A skill: the recipe for one task

`.snowflake/cortex/skills/dbt-iceberg-model/SKILL.md` is a project skill for adding a mart. Cortex Code in Snowsight loads skills from this path in a workspace. The same file lives in `.cortex/skills/` for Cortex Code CLI.

```markdown
---
name: dbt-iceberg-model
description: Add or change a mart in the webinar_dbt_github_insights dbt project as a Snowflake-managed Iceberg table, with tests, deployed and built in Snowflake. Use when asked to add a mart, fact, or dimension, or to convert a model to Iceberg, in this repo.
---
```

Its steps: read before writing, write the mart without repeating inherited Iceberg config, aggregate each input to the target grain before joining (no fan-out), add grain tests, then deploy and build in Snowflake with Slim CI.

To try it, type `/` in Cortex Code, pick `dbt-iceberg-model` and ask: *"What would you need to add a mart for top orgs by stars?"* It answers from the skill without changing anything.

### Share it with your team

- In Cortex Code in Snowsight, type `Share skill dbt-iceberg-model`, then pick the role and whether the skill is discoverable. You get a `snow://skill_catalog/...` link that teammates paste into Cortex Code to install the skill, or they can find it with `/find-skill`.
- In **AI & ML → Skills and plugins**, the skill appears as a Cortex Extension. Admins can certify it, change access and see install and usage counts.
- Plugins bundle several skills and are shared from Cortex Code CLI or Desktop with `/share-skill-and-plugin`.

### Reset the demo

Run `demo/00_reset.sql` to remove the landed hours, redeploy `main` and rebuild.

<!-- ------------------------ -->
## Conclusion And Resources

Congratulations! You've successfully built a dbt project on Snowflake-managed Iceberg tables that rebuilds only what changed code, fresh data or a failed run touches. You also served it through a dbt-built semantic view and a Cortex Agent, and captured the workflow for Cortex Code with AGENTS.md and a skill.

### What You Learned
- Snowflake-managed Iceberg marts with dbt, including the `BASE_LOCATION` override and an incremental merge fact
- State-aware builds with `state:modified+`, `source_status:fresher+`, `result:error+` and `result:fail`, using run history kept on the dbt project object
- Why `ALTER DBT PROJECT ... DEPLOY FROM` keeps that history and `CREATE OR REPLACE` does not
- Semantic views as dbt nodes, consumed by SQL, downstream models and a Cortex Agent
- Slim CI with defer to prod from GitHub Actions
- AGENTS.md, skills and the skill catalog for repeatable Cortex Code work

### Related Resources

Documentation:
- [dbt Projects on Snowflake](https://docs.snowflake.com/en/user-guide/data-engineering/dbt-projects-on-snowflake)
- [Apache Iceberg tables](https://docs.snowflake.com/en/user-guide/tables-iceberg)
- [CREATE ICEBERG TABLE (Snowflake as the Iceberg catalog)](https://docs.snowflake.com/en/sql-reference/sql/create-iceberg-table-snowflake)
- [Semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/overview)
- [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents)
- [Cortex Code](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code)

Additional Reading:
- [dbt Metadata, Part 1: The Essentials](https://jeremiahhansen.medium.com/dbt-metadata-part-1-the-essentials-37eadf3ffab5)
- [dbt Metadata and Snowflake dbt Projects, Part 2](https://jeremiahhansen.medium.com/dbt-metadata-and-snowflake-dbt-projects-part-2-03f3f2d3024d)
- [dbt Metadata and State-Aware Operations, Part 3](https://jeremiahhansen.medium.com/dbt-metadata-and-state-aware-operations-part-3-a8240f6fcd4d)
- [Getting Started with dbt Projects on Snowflake](https://www.snowflake.com/en/developers/guides/dbt-projects-on-snowflake/)
- [Project repo](https://github.com/vinodhini-sd/dbt-iceberg-state-aware-pipelines)
