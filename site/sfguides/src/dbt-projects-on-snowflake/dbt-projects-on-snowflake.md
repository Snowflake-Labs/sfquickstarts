author: Charlie Hammond, Vino Duraisamy, Uche Nkadi
id: dbt-projects-on-snowflake
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/data-engineering, snowflake-site:taxonomy/snowflake-feature/transformation, snowflake-site:taxonomy/snowflake-feature/apache-iceberg
language: en
summary: Build, test, deploy, orchestrate, govern, and monitor standard dbt projects on Snowflake with env.yml, dbt 2.0, column-level lineage, Slim CI, and Tasks.
environments: web
status: Published 
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
fork repo link: https://github.com/Snowflake-Labs/getting-started-with-dbt-on-snowflake
open in snowflake link: https://app.snowflake.com/templates?template=getting_started_with_dbt_projects&utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink

# Exploring dbt Projects on Snowflake
<!-- ------------------------ -->
## Overview 

Same dbt. One platform. Less to manage.

dbt is the standard open source framework for defining, testing, and deploying SQL transformations. With dbt Projects on Snowflake, you run standard dbt (dbt Core v1 and dbt 2.0, formerly Fusion) inside Snowflake. There is no rewrite and no extra license, and the same repository runs locally or Snowflake-managed. You develop, test, deploy, schedule, govern, and monitor the whole pipeline in one place, on open storage.

In this lab, you will work through that full lifecycle with the Tasty Bytes sample project. Here's how the pieces fit together:

- **Develop:** Workspaces, the Snowflake CLI, or Cortex Code Desktop
- **Runtime:** standard dbt, dbt Core 1.9.4 to 1.12.3 and dbt 2.0
- **Deploy:** dbt project objects, Slim CI with `snow dbt deploy`, and defer to production
- **Orchestrate:** Snowflake Tasks and task graphs, or your existing orchestrator through the Snowflake CLI
- **Observe:** run history, query telemetry with OpenTelemetry traces, and build artifacts
- **Engine:** Snowflake virtual warehouses
- **Storage:** Snowflake tables and Apache Iceberg tables in your object storage
- **Govern:** Horizon Catalog for column-level lineage, semantic views, and access control

You pay only for warehouse compute. There are no per-seat, per-model, or per-run fees.

### Prerequisites
- Familiarity with dbt concepts

### What You'll Learn
- How to use Workspaces, Snowflake's file-based IDE that integrates with dbt
- How to configure dev and prod environments with a version-controlled `env.yml`
- (Optional) How to try the same project on dbt 2.0
- How to explore column-level lineage in the dbt DAG
- How to materialize a model as an Apache Iceberg table
- How to deploy, schedule, and monitor a dbt project with Tasks and OpenTelemetry traces
- How to validate only changed models in CI with Slim CI and defer
- How to publish a semantic view from your dbt project

### What You'll Need
- A Snowflake account. Some steps are marked optional because they need an external access integration, which trial accounts don't support.
- (Optional) A GitHub repository and the Snowflake CLI, for the Slim CI step

### What You'll Build
- A dbt project running in your Snowflake account, with environments, lineage, orchestration, monitoring, and CI

<!-- ------------------------ -->
## Setup: Role & Grants

Workspaces is a developer environment where you can edit, test, and deploy your dbt projects, all within Snowflake. Navigate to <a href="https://app.snowflake.com/_deeplink/#/workspaces?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink" class="_deeplink">Projects > Workspaces</a> to get started.

We'll set up the lab in three parts: connect Snowflake to the example repository, create the Tasty Bytes source data, and create a dedicated role for the rest of the lab.

### Create an API integration for GitHub

Snowflake needs an API integration to create a workspace from a GitHub repository. In your personal workspace, create a new SQL file, then run the following command:

```sql
USE ROLE accountadmin;

CREATE OR REPLACE API INTEGRATION tb_dbt_git_api_integration
  API_PROVIDER = git_https_api
  API_ALLOWED_PREFIXES = ('https://github.com/Snowflake-Labs')
  ENABLED = TRUE;
```

> **Note:** Only users with ACCOUNTADMIN privileges can create API integrations. If you don't have ACCOUNTADMIN, ask your Snowflake admin to run this statement and the role setup below.

### Create a workspace from GitHub

Let's now clone the example dbt project we will use in the rest of this lab. Copy the repository URL:

```
https://github.com/Snowflake-Labs/getting-started-with-dbt-on-snowflake.git
```

1. Select the **+** button next to Workspaces and Databases, and then select **Git workspace**.
2. In the popup, enter the following fields:
    1. Repository URL: paste the URL you copied above
    2. Workspace name: `tasty_bytes`
    3. API Integration: `TB_DBT_GIT_API_INTEGRATION`
    4. Select **Public Repository**. Private repos can be authenticated with personal access tokens, and GitHub users can authenticate with [OAuth](https://docs.snowflake.com/en/developer-guide/git/git-setting-up#configure-for-authenticating-with-oauth).
3. Click **Create**.

![create-dbt-project](assets/create-workspace-git.png)
![create-dbt-project 2](assets/create-workspace-git-2.png)

### Run the setup script

The repository includes a setup script, **tasty_bytes_dbt_demo/setup/tasty_bytes_setup.sql**, that creates the warehouse, database, schemas, and Tasty Bytes source data for this lab. It also sets the warehouse as your default warehouse, which the dev environment needs later.

1. In your new workspace, open **tasty_bytes_dbt_demo/setup/tasty_bytes_setup.sql**.
2. Comment out STEP 4 (the GitHub secret and API integration). You already created the API integration, and this lab uses a public repository, so you don't need a secret.
3. Run all of the uncommented commands.
4. Sign out of Snowsight and sign back in so your session picks up the new default warehouse. Refreshing the browser is not enough.

### Create the lab role

Next, let's create a dedicated role and grant it everything the rest of the lab needs. Using a role other than ACCOUNTADMIN shows how dbt Projects fit into your existing RBAC model. If you don't have ACCOUNTADMIN access in your Snowflake account, send the SQL block below to your Snowflake admin. They can review and run it to provision the role on your behalf.

```sql
-- Run as ACCOUNTADMIN
USE ROLE ACCOUNTADMIN;

-- 1. Create the role for this Quickstart
CREATE ROLE IF NOT EXISTS TB_DBT_ROLE;

-- 2. Grant the role to the user who will run the Quickstart
-- Run this first to find your username:
SELECT CURRENT_USER();
-- Paste the result inside the double quotes:
GRANT ROLE TB_DBT_ROLE TO USER "<your_username>";

-- 3. Warehouse privileges
GRANT USAGE ON WAREHOUSE tasty_bytes_dbt_wh TO ROLE TB_DBT_ROLE;

-- 4. Database & schema privileges
GRANT USAGE ON DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;
-- Lets dbt create each developer's own DEV_<USERNAME> schema
GRANT CREATE SCHEMA ON DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;
GRANT USAGE ON ALL SCHEMAS IN DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;
GRANT CREATE TABLE, CREATE VIEW, CREATE DBT PROJECT, CREATE TASK, CREATE SECRET,
  CREATE SEMANTIC VIEW, CREATE ICEBERG TABLE
  ON ALL SCHEMAS IN DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;
GRANT SELECT ON ALL TABLES IN DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;
GRANT SELECT ON ALL VIEWS IN DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;

-- 5. Integration privileges
GRANT USAGE ON INTEGRATION tb_dbt_git_api_integration TO ROLE TB_DBT_ROLE;
-- Granted later, after the optional dbt deps step creates DBT_ACCESS_INTEGRATION:
-- GRANT USAGE ON INTEGRATION dbt_access_integration TO ROLE TB_DBT_ROLE;

-- 6. Future grants
GRANT SELECT ON FUTURE TABLES IN DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;
GRANT SELECT ON FUTURE VIEWS IN DATABASE tasty_bytes_dbt_db TO ROLE TB_DBT_ROLE;

-- 7. Stage privileges
-- -- N/A for this guide

-- 8. Guide-specific grants
GRANT EXECUTE TASK ON ACCOUNT TO ROLE TB_DBT_ROLE;
GRANT CREATE ALERT ON SCHEMA tasty_bytes_dbt_db.public TO ROLE TB_DBT_ROLE;
-- The alert in the orchestration step is serverless, so its owner needs these
GRANT EXECUTE ALERT ON ACCOUNT TO ROLE TB_DBT_ROLE;
GRANT EXECUTE MANAGED ALERT ON ACCOUNT TO ROLE TB_DBT_ROLE;

-- 9. Switch into the role for the rest of the Quickstart
USE ROLE TB_DBT_ROLE;
```

> **Note:** Keep the double quotes around your username. Usernames can contain lowercase letters or special characters, and Snowflake only matches those exactly when the name is quoted. Copying the `CURRENT_USER()` result inside the quotes always works.

> **Note:** If you don't have ACCOUNTADMIN access, send the SQL block above to your Snowflake admin to run on your behalf. Once the role is granted, run `USE ROLE TB_DBT_ROLE;` and continue with the Quickstart.

The Iceberg, external access integration, Slim CI, and Cortex Analyst steps add a few more grants, which we call out where they apply.

<!-- ------------------------ -->
## Develop in Workspaces

### Example Project 

We will work with Tasty Bytes data in this lab. The raw data includes sales data, truck metadata, and customer information. This will all be transformed with dbt and saved as tables in Snowflake. 

![data-linege](assets/data-lineage.png)

### Add a new model

We will start by adding a new model to show how you can create one using Workspaces. Create a SQL file called **sales_data_by_truck.sql** in **tasty_bytes_dbt_demo/models/marts**. Copy the following code. 

```sql
with order_details as (
    select 
        od.order_id,
        od.menu_item_id,
        od.quantity,
        od.price,
        oh.truck_id,
        oh.order_ts,
        m.menu_type,
        m.truck_brand_name,
        m.item_category
    from {{ ref('raw_pos_order_detail') }} od
    inner join {{ ref('raw_pos_order_header') }} oh on od.order_id = oh.order_id
    inner join {{ ref('raw_pos_menu') }} m on od.menu_item_id = m.menu_item_id
)

select
    truck_brand_name,
    menu_type,
    item_category,
    date_trunc('month', order_ts) as sales_month,
    sum(quantity) as total_items_sold,
    sum(price) as total_revenue,
    count(distinct order_id) as total_orders
from order_details
where truck_brand_name is not null
group by 1, 2, 3, 4
order by 1, 2, 3, 4
```

![new-model](assets/new-model.png)

### Configure environments with env.yml

Hard-coded values in a profile file make it difficult to share a project between developers and between dev and prod. Instead, dbt Projects on Snowflake reads an `env.yml` file from the project root. It is a single, Git-versioned file that defines your environments, and Snowflake resolves it before dbt starts. Values can be plain text or SQL, such as `CURRENT_USER()`, so each developer gets their own schema without editing the project.

Create a new file called **env.yml** in **tasty_bytes_dbt_demo** (next to **dbt_project.yml**) and paste the following:

```yaml
env_config:
  default_environment: dev
  environments:
    - name: dev
      env:
        DBT_CURRENT_ROLE: "{{ select CURRENT_ROLE() }}"
        DBT_CURRENT_WH: "{{ select CURRENT_WAREHOUSE() }}"
        DBT_CURRENT_SCHEMA: "{{ select 'dev_' || CURRENT_USER() }}"
      # Uncomment to inject a Git token for private packages. See the optional dbt deps step.
      # secrets:
      #   - snowflake_secret: tasty_bytes_dbt_db.integrations.tb_dbt_git_secret
      #     env_var_name: DBT_ENV_SECRET_GIT_TOKEN
    - name: prod
      env:
        DBT_CURRENT_ROLE: "{{ select CURRENT_ROLE() }}"
        DBT_CURRENT_WH: "{{ select CURRENT_WAREHOUSE() }}"
        DBT_CURRENT_SCHEMA: prod
```

Here's what the file does:

- Defines two environments, **dev** and **prod**, and makes **dev** the default
- Resolves the role and warehouse from the session that runs the project, so the same file works for every user
- Builds a per-developer schema in dev with `CURRENT_USER()`, and a shared **prod** schema in prod
- Shows where a Snowflake Secret can be exposed as a masked `DBT_ENV_SECRET_` variable, so tokens stay under one RBAC model instead of living in the repo

> **Note:** Environment variable names must start with `DBT_` and be uppercase. Secrets must be `GENERIC_STRING` secrets, values are masked in logs, and the role that runs the project needs `READ` on each secret.

### Configure dbt_projects_profiles.yml

Each dbt project folder in your Snowflake workspace must contain a `dbt_projects_profiles.yml` or `profiles.yml` file that specifies a target warehouse, database, schema, and role in Snowflake for the project. The type must be set to snowflake. 

dbt requires an account and user, but these can be left empty because the dbt project runs in Snowflake under the current account and user context.

This project uses [`dbt_projects_profiles.yml`](https://docs.snowflake.com/en/user-guide/data-engineering/dbt-projects-on-snowflake-best-practices#label-dbt-projects-profiles-file). It works the same way as `profiles.yml` but is specifically for dbt Projects on Snowflake. Standard dbt doesn't recognize `dbt_projects_profiles.yml`. The local dbt CLI reads only `profiles.yml`, so adding `dbt_projects_profiles.yml` never disrupts anyone's existing local dbt workflow, including a personal `~/.dbt/profiles.yml`. If both files are present, Snowflake uses `dbt_projects_profiles.yml`.

When you run dbt commands, your workspace reads `dbt_projects_profiles.yml` if it's present. Otherwise, it reads `profiles.yml`. When you have at least one valid target specified in the file, the selections for the targets defined in that project and the dbt commands available to run are available in the workspace menu bar.

Now let's replace the hard-coded values with the variables from **env.yml**. Open **tasty_bytes_dbt_demo/dbt_projects_profiles.yml** and replace its contents:

```yaml
tasty_bytes:
  target: dev
  outputs:
    dev:
      type: snowflake
      account: 'not needed'
      user: 'not needed'
      role: "{{ env_var('DBT_CURRENT_ROLE') }}"
      warehouse: "{{ env_var('DBT_CURRENT_WH') }}"
      database: tasty_bytes_dbt_db
      schema: "{{ env_var('DBT_CURRENT_SCHEMA') }}"
      threads: 8
    prod:
      type: snowflake
      account: 'not needed'
      user: 'not needed'
      role: "{{ env_var('DBT_CURRENT_ROLE') }}"
      warehouse: "{{ env_var('DBT_CURRENT_WH') }}"
      database: tasty_bytes_dbt_db
      schema: prod
      threads: 8
```

> **Note:** In Workspaces, when the profile's `role` and `warehouse` come from **env.yml**, they must be the bare `{{ select CURRENT_ROLE() }}` and `{{ select CURRENT_WAREHOUSE() }}` expressions, as shown above.

> **Note:** If the profile shows `Could not evaluate environment variable DBT_CURRENT_WH: Query returned no value`, your user has no default warehouse, so `CURRENT_WAREHOUSE()` returns nothing. Run the statement below, then sign out of Snowsight and sign back in. Refreshing the browser keeps your old session and may not pick up the change.
>
> ```sql
> ALTER USER SET DEFAULT_WAREHOUSE = tasty_bytes_dbt_wh;
> ```

![profiles](assets/profiles.png)

### Compile the project

We will now run `dbt compile`. From the command list, select **Compile**, and then select the execute button. To set additional flags or an external access integration before you run a command, select the down arrow next to the execute button.

![dbt-compile](assets/dbt-compile.png)

Select **Advanced** in that window to see more options for the run:

- **Version:** Choose which dbt version runs the command. This lab uses `dbt 1.12.3` throughout.
- **Override Environment Variables:** Replace individual environment variables for this run only.
- **Defer to Production:** Resolve models you haven't built in development to their existing production versions, so you can run part of your project without rebuilding everything upstream.

![dbt-compile-advanced](assets/dbt-compile-advanced.png)

#### View Compiled SQL

Once you have compiled the project, you can view the compiled SQL by clicking the **View Compiled SQL** button from an individual model. This shows the true tables and views the model will reference. 

#### View the DAG

You can also view the DAG to see how models interact with one another. In the panel below the editor, select the **DAG** tab to open the DAG.

![view-dag](assets/view-dag.png)

### Run the project

Let's now run the project to pull data through our pipeline. From the dbt toolbar, select **run** from the dropdown, and click the play button. Because the default environment is **dev**, the models build in your own schema, `DEV_<YOUR_USERNAME>`. Once this completes, we have data in our marts tables!

### Optional - Try dbt 2.0

> **Note:** This step is optional. The rest of this lab runs on dbt Core 1.12.3, so you can skip it and come back when your team is ready to evaluate dbt 2.0.

dbt 2.0, formerly Fusion, is included with your Snowflake account at no additional license cost, and nothing forces you to upgrade. Moving a project from dbt Core to dbt 2.0 is a migration: some project files need updates, and not every package is compatible yet. This step shows what that looks like on a small project. For a full migration, see [Choosing a dbt version](https://docs.snowflake.com/en/user-guide/data-engineering/dbt-projects-on-snowflake-best-practices).

dbt 2.0 validates YAML more strictly than dbt Core and rejects older syntax that dbt Core only warns about. Before switching, update **tasty_bytes_dbt_demo/models/staging/__sources.yml** in two places:

- Move the arguments of each `relationships` test (four in this project) under an `arguments` key
- Move `loaded_at_field` on the `ORDER_HEADER` source under a `config` key

```yml
# Before
        - relationships:
            to: source('tb_101', 'ORDER_HEADER')
            field: ORDER_ID

# After
        - relationships:
            arguments:
              to: source('tb_101', 'ORDER_HEADER')
              field: ORDER_ID
```

```yml
# Before
  - name: ORDER_HEADER
    loaded_at_field: ORDER_TS

# After
  - name: ORDER_HEADER
    config:
      loaded_at_field: ORDER_TS
```

The new syntax also works on dbt Core 1.12.3, so the rest of the lab keeps working after this change. Older dbt Core versions such as 1.9.4 reject the `arguments` key.

Now run the project on dbt 2.0:

1. Select the down arrow next to the execute button, then select **Advanced**.
2. Under **Version**, choose dbt 2.0.0.
3. Select **run** and execute.

The same models run on dbt 2.0. When you're done, set **Version** back to `1.12.3` for the rest of the lab.

> **Note:** Your account may also list earlier `2.0.0-preview` builds. Use the **Version** menu in your workspace, or `SELECT SYSTEM$SUPPORTED_DBT_VERSIONS();`, to see the exact builds available.

### Optional - dbt deps

> **Note:** dbt deps requires an external access integration, which is not supported in Snowflake trial accounts. For how dbt dependencies work on Snowflake, see [Understand dependencies for dbt Projects on Snowflake](https://docs.snowflake.com/en/user-guide/data-engineering/dbt-projects-on-snowflake-dependencies).

First we need to create the External Access Integration to download the dbt_utils package we will use for testing. Run the following in a new SQL file in your workspace. 

```sql
USE ROLE accountadmin;

CREATE OR REPLACE NETWORK RULE tasty_bytes_dbt_db.public.dbt_network_rule
  MODE = EGRESS
  TYPE = HOST_PORT
  VALUE_LIST = ('hub.getdbt.com', 'codeload.github.com');

CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION dbt_access_integration
  ALLOWED_NETWORK_RULES = (tasty_bytes_dbt_db.public.dbt_network_rule)
  ENABLED = true;

GRANT USAGE ON INTEGRATION dbt_access_integration TO ROLE TB_DBT_ROLE;
USE ROLE TB_DBT_ROLE;
```

Next, return to your dbt project and uncomment **packages.yml**. This will pull in two packages, `dbt_utils` and `dbt_semantic_view`.

```yml
packages:
  - package: dbt-labs/dbt_utils
    version: 1.3.0 
  - package: Snowflake-Labs/dbt_semantic_view
    version: 1.0.3
```

Now we'll run `dbt deps` to pull in the dbt_utils package. The dbt_utils package contains several useful tests that we have built into the project. 

From the dbt toolbar, you get dropdowns for the project, target, and command. Clicking the play button will run the relevant command. You can also click the down arrow to override the arguments. 

1. From the toolbar, select **dev** and **deps**. 
2. Click the dropdown arrow, and under **External Access Integration**, select `DBT_ACCESS_INTEGRATION`, the [external access integration](https://docs.snowflake.com/en/sql-reference/sql/create-external-access-integration) you created above. 
3. Click **Execute**.

![dbt-deps](assets/dbt-deps.png)

#### Optional - Install private Git packages with a Snowflake Secret

The packages above are public, so they don't need credentials. If your team also imports a private Git package, such as shared macros or another team's dbt project, `dbt deps` needs a Git access token. Instead of putting the token in the repo, store it in a Snowflake Secret and expose it through **env.yml**.

1. **Create a read-only token in your Git provider.** For GitHub, create a [fine-grained personal access token](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens) scoped to the private repository with the **Contents: Read-only** permission.

2. **Store the token in a Snowflake Secret.** Secrets used in **env.yml** must be `GENERIC_STRING` secrets, and the role that runs dbt needs `READ` on the secret:

```sql
CREATE OR REPLACE SECRET tasty_bytes_dbt_db.integrations.tb_dbt_git_secret
  TYPE = GENERIC_STRING
  SECRET_STRING = '<your_read_only_git_token>';

GRANT READ ON SECRET tasty_bytes_dbt_db.integrations.tb_dbt_git_secret TO ROLE TB_DBT_ROLE;
```

3. **Let the external access integration reach your Git host and use the secret.** Run this as ACCOUNTADMIN:

```sql
ALTER NETWORK RULE tasty_bytes_dbt_db.public.dbt_network_rule
  SET VALUE_LIST = ('hub.getdbt.com', 'codeload.github.com', 'github.com');

ALTER EXTERNAL ACCESS INTEGRATION dbt_access_integration
  SET ALLOWED_AUTHENTICATION_SECRETS = all;
```

Setting `ALLOWED_AUTHENTICATION_SECRETS = all` doesn't grant access to any secret. A run can only use secrets its role has `READ` on, and only send them to hosts in the network rule.

4. **Inject the secret in env.yml.** Uncomment the `secrets` block in the **dev** environment. Snowflake injects the token as the masked variable `DBT_ENV_SECRET_GIT_TOKEN`, so it shows as `****` in logs.

5. **Reference the token in packages.yml.** Add your private package, pinned to a full commit ID:

```yml
  - git: "https://{{ env_var('DBT_ENV_SECRET_GIT_TOKEN') }}@github.com/<your-org>/<your-private-repo>.git"
    revision: <full_commit_sha>
```

Run `dbt deps` again with `DBT_ACCESS_INTEGRATION` selected. When an environment has a `secrets` block, every command run in that environment needs the external access integration, so comment the block out again if you don't use private packages. For more detail, see [Use SQL environment variables and private Git packages](https://docs.snowflake.com/en/user-guide/data-engineering/dbt-projects-on-snowflake-environment-variables).

### Optional - dbt test

> **Note:** This step requires dbt deps (above).

Let's now open **tasty_bytes_dbt_demo/models/staging/__sources.yml** to view data tests we have created. There are several common tests included, including ones from dbt_utils. Under the `ORDER_AMOUNT` column, find the commented-out test labeled `# Realistic order amount range`. It defines a maximum allowed value for order_amount. This is to flag abnormally large orders. Uncomment this code to run the test. 

Finally, let's run dbt tests to confirm the data meets our requirements. From the toolbar, select **test**, and click the play button. 

Oh no! There's an error with one of our tests. It looks like there is a test that doesn't quite look right. Let's update `max_value` in that test in **tasty_bytes_dbt_demo/models/staging/__sources.yml** to be 10000 instead of 10. That should fix it. 

```yml
        - dbt_utils.accepted_range:  # Realistic order amount range
            min_value: 0
            max_value: 10000
            inclusive: true
```

<!-- ------------------------ -->
## Understand with Column-Level Lineage

Now that the project has built once, let's see how data flows through it. Horizon Catalog provides column-level lineage for every dbt model, on both dbt Core v1 and dbt 2.0, with no upgrade or extra setup.

1. In your workspace, open the **DAG** tab below the editor.
2. Expand the `orders` model to see its columns.
3. Select the `order_total` column.
4. Follow the highlighted path upstream to `raw_pos_order_header`, and downstream to any model that uses it.

Column-level lineage answers questions that table-level lineage can't, such as which source column feeds a metric, and which downstream models are affected if you change it. You can also see lineage from **Query History** and the object details page for your tables.

![column-level-lineage](assets/column-level-lineage.png)

<!-- ------------------------ -->
## Optional - Build on Apache Iceberg

dbt models can be materialized as [Apache Iceberg tables](https://docs.snowflake.com/en/user-guide/tables-iceberg), which store Parquet data and Iceberg metadata in object storage. Other Iceberg-compatible engines can read the same data through the Horizon Iceberg REST catalog, without copying it. Horizon Catalog's open catalog foundation is Apache Polaris.

Standard dbt + Apache Iceberg + Apache Ossie (incubating) = an interoperable stack.

### Materialize a mart as an Iceberg table

Let's materialize the `sales_data_by_truck` mart as an Iceberg table, with the Parquet data and Iceberg metadata stored in your own object storage. This step stays on dbt Core 1.12.3, like the rest of the lab.

On dbt Core, Iceberg tables need an [external volume](https://docs.snowflake.com/en/user-guide/tables-iceberg-configure-external-volume) that points to a bucket in your cloud storage (Amazon S3, Google Cloud Storage, or Azure). Ask your Snowflake admin to create one, or follow the linked guide, then grant the lab role access to it:

```sql
-- Run as ACCOUNTADMIN, or as the role that owns the external volume
GRANT USAGE ON EXTERNAL VOLUME <your_external_volume> TO ROLE TB_DBT_ROLE;
```

Add this config to the top of **sales_data_by_truck.sql**, replacing `<your_external_volume>` with your external volume name:

```sql
{{ config(materialized='table', table_format='iceberg', external_volume='<your_external_volume>') }}
```

Iceberg tables store timestamps with microsecond precision, but `date_trunc` returns nanosecond precision (`TIMESTAMP_NTZ(9)`). Cast the `sales_month` column in the same file:

```sql
    date_trunc('month', order_ts)::timestamp_ntz(6) as sales_month,
```

Run the model:

1. From the toolbar, select **run**.
2. Select the down arrow, set the arguments to `run --select sales_data_by_truck`, and execute.

Verify that the table is an Iceberg table:

```sql
SHOW ICEBERG TABLES LIKE 'SALES_DATA_BY_TRUCK' IN DATABASE tasty_bytes_dbt_db;
```

You should see one row for the model in your dev schema, with your external volume in the `external_volume_name` column.

### Read it from another engine

Because the table is registered in Horizon Catalog, any Iceberg REST client can read it. The following PyIceberg example connects to the Horizon Iceberg REST catalog. Replace the placeholders with your account URL and a [programmatic access token](https://docs.snowflake.com/en/user-guide/programmatic-access-tokens) for a user with access to the table.

```python
from pyiceberg.catalog import load_catalog

catalog = load_catalog(
    "horizon",
    **{
        "type": "rest",
        "uri": "https://<account_identifier>.snowflakecomputing.com/polaris/api/catalog",
        "warehouse": "TASTY_BYTES_DBT_DB",
        "token": "<your_programmatic_access_token>",
    },
)

table = catalog.load_table(("DEV_<YOUR_USERNAME>", "SALES_DATA_BY_TRUCK"))
print(table.scan().to_arrow().to_pandas().head())
```

Here's what the code does:

- Connects a REST catalog client to Horizon Catalog, using your database as the catalog warehouse
- Loads the Iceberg table that dbt created
- Reads the data directly from object storage, without a copy

> **Important:** Store the token in a secret manager or environment variable. Never commit it to Git.

<!-- ------------------------ -->
## Optional - Publish a Semantic View

> **Note:** This step requires dbt deps (above).

The [dbt_semantic_view package](https://docs.snowflake.com/en/user-guide/views-semantic/best-practices-dev#integration-with-dbt-projects) allows you to build [semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/overview) from dbt models! Semantic views are schema objects that define business metrics, dimensions, and relationships once, and run in Snowflake's engine. Cortex Analyst and Snowflake Intelligence read the same semantic views as your BI tools, so you get one definition for BI and AI. Semantic views are also portable through [Apache Ossie](https://www.snowflake.com/en/engineering-blog/dbt-semantic-view-package/) (Open Semantic Interchange).

To get started, save the following code in a new model saved to **models/semantic_views/order_analytics.sql** in your project. Then run `dbt run` to build the view. 

```sql
{{ config(materialized='semantic_view') }}

TABLES(
  order_header AS {{ ref('raw_pos_order_header') }} PRIMARY KEY (order_id),
  order_detail AS {{ ref('raw_pos_order_detail') }} PRIMARY KEY (order_detail_id),
  menu AS {{ ref('raw_pos_menu') }} PRIMARY KEY (menu_item_id),
  truck AS {{ ref('raw_pos_truck') }} PRIMARY KEY (truck_id),
  location AS {{ ref('raw_pos_location') }} PRIMARY KEY (location_id)
)
RELATIONSHIPS (
  OrderToDetail AS order_detail(order_id) REFERENCES order_header(order_id),
  DetailToMenu AS order_detail(menu_item_id) REFERENCES menu(menu_item_id),
  OrderToTruck AS order_header(truck_id) REFERENCES truck(truck_id),
  OrderToLocation AS order_header(location_id) REFERENCES location(location_id)
)
FACTS (
  order_detail.quantity AS quantity,
  order_detail.price AS price,
  order_header.order_amount AS order_amount,
  order_header.order_total AS order_total
)
DIMENSIONS (
  order_header.order_ts AS order_ts,
  order_header.order_channel AS order_channel,
  menu.menu_item_name AS menu_item_name,
  menu.item_category AS item_category,
  menu.truck_brand_name AS truck_brand_name,
  truck.primary_city AS primary_city,
  truck.country AS country,
  truck.ev_flag AS ev_flag,
  location.city AS city,
  location.region AS region
)
METRICS (
  order_detail.total_revenue AS SUM(order_detail.price),
  order_detail.total_quantity AS SUM(order_detail.quantity),
  order_header.avg_order_value AS AVG(order_header.order_total),
  order_header.max_order_total AS MAX(order_header.order_total)
)
COMMENT = 'Semantic view for order analytics'
```

### Ask a question with Cortex Analyst

Once the semantic view is built, you can query it from SQL or ask questions in natural language. Grant your role access to Cortex Analyst if needed, then run a metric query to confirm the view works. Replace `DEV_<YOUR_USERNAME>` with your dev schema.

```sql
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE TB_DBT_ROLE; -- run as ACCOUNTADMIN if not already granted

SELECT * FROM SEMANTIC_VIEW(
  tasty_bytes_dbt_db.DEV_<YOUR_USERNAME>.order_analytics
  DIMENSIONS truck_brand_name
  METRICS total_revenue
)
ORDER BY total_revenue DESC;
```

To ask in natural language, open <a href="https://app.snowflake.com/_deeplink/#/cortex/analyst?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink" class="_deeplink">AI & ML > Cortex Analyst</a>, select the `order_analytics` semantic view, and ask a question such as "Which truck brand has the highest total revenue?"

<!-- ------------------------ -->
## Deploy dbt Project

Now that we have updated and validated our dbt project, let's deploy it so we can build automation. Deploying a dbt project creates a Snowflake object and allows us to create tasks based on the object. 

1. On the right side of the workspace editor, select **Connect > Deploy dbt project**
2. Ensure your role is `TB_DBT_ROLE`
3. Under **Select location**, select database `tasty_bytes_dbt_db` and schema `public`
4. Under **Select or create dbt project**, select **Create dbt project**
5. Under **Enter Name**, enter `tasty_bytes`
6. Under **Version**, choose dbt `1.12.3`, the same version you've used in your workspace throughout this lab.
7. (Optional) Set a **Default Target** and a **Default Environment**. Set the default environment to `prod` so scheduled runs use the production settings in **env.yml**.
8. (Optional) Under **External Access Integration**, select `DBT_ACCESS_INTEGRATION`, the integration you created earlier. This is only needed if your project runs `dbt deps`

![deploy-dbt](assets/deploy-dbt.png)

9. Scroll down and leave **Auto Compile** and **Default Writeback** set to true (their defaults)

![deploy-dbt-2](assets/deploy-dbt-2.png)

10. Select **Deploy**. After you deploy, the **Connect** menu shows the name of your dbt project object, with options to redeploy, disconnect, or view the project.

> **Important:** To use Slim CI later, the production object needs at least one successful `run`, `build`, or `compile` execution in the last 14 days. Run the project once with the `prod` target after you deploy. In the project details page, select **Execute**, choose **run**, and set the profile to `prod`.

### View git

Workspaces are fully git backed. To view changes and commit, click **Changes** from the file selector. In this case, we have pulled from a public repository, so we will skip committing. 

![git-changes](assets/git-changes.png)

### Find your dbt project

Every dbt project object in your account is listed under <a href="https://app.snowflake.com/_deeplink/#/compute/history/dbt?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink" class="_deeplink">Transformation > dbt Projects</a>. The **All Projects** tab is an inventory of each project with its location, dbt version, and owner. Filter by Location `TASTY_BYTES_DBT_DB` to find the `TASTY_BYTES` project you just deployed.

![dbt-projects](assets/dbt-projects.png)

### View project details

Navigate to <a href="https://app.snowflake.com/_deeplink/#/data/databases/TASTY_BYTES_DBT_DB/schemas/PUBLIC?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink" class="_deeplink">Catalog > Database Explorer > TASTY_BYTES_DBT_DB > PUBLIC</a> > **dbt Projects** > **TASTY_BYTES** to view the project details. You can also select **View project** from the **Connect** menu in your workspace. From the **Run History** tab, you can view all runs associated with the project. To run the project once without a schedule, select **Execute**, choose an operation and profile, and then select **Run**.

![project-details](assets/dbt_project_details.png)

To browse what's in the deployed project, click the **View Overview** dropdown and select **Models**. The pane lists every model with its folder path, such as `/models/marts` and `/models/staging`. Use the same dropdown to view Tests, Snapshots, Seeds, Sources, and Macros.

![project-models](assets/dbt-project-models.png)

<!-- ------------------------ -->
## Optional - Ship with Slim CI

> **Note:** This step is optional. It uses the Snowflake CLI, and the GitHub Actions part needs your own GitHub repository.

As your project grows, you don't want every pull request to rebuild every model. Slim CI validates only the changed slice of the DAG. Snowflake keeps the state from your last production run, so there is no separate artifact store to manage. Unchanged upstream models resolve to their production versions with `--defer`, which means less warehouse use as your project grows.

The pattern has three parts:

- Deploy the pull request branch as a separate dbt project object, with auto compile turned off
- Import the state from the last successful production run with `IMPORTS`
- Run `build` with `--select state:modified+ --defer --state ./imports/state`

### Grant CI access to production state

The role that runs CI needs the `MONITOR` privilege on the production dbt project object. Run this as an administrator:

```sql
GRANT MONITOR ON DBT PROJECT tasty_bytes_dbt_db.public.tasty_bytes TO ROLE TB_DBT_ROLE;
```

### Try it from the CLI

Let's run Slim CI from the Snowflake CLI. First deploy the project as a CI object, without auto compile, on the same dbt version as production. Replace `<connection>` with your Snowflake CLI connection name.

```bash
snow dbt deploy tasty_bytes_ci \
  --source ./tasty_bytes_dbt_demo \
  --database tasty_bytes_dbt_db \
  --schema public \
  --no-auto-compile \
  --dbt-version 1.12.3 \
  -c <connection>
```

Make a small change to one model, such as adding a column alias to **sales_data_by_truck.sql**, and redeploy the CI object with the same command. Then run only what changed:

```bash
snow dbt execute \
  --import "SYSTEM\$DBT_GET_LAST_SUCCESSFUL_RUN_TARGET('tasty_bytes_dbt_db.public.tasty_bytes') AS 'state'" \
  -c <connection> --database tasty_bytes_dbt_db --schema public \
  tasty_bytes_ci \
  build --target dev --state ./imports/state --defer --select state:modified+
```

Here's what the command does:

- Imports the artifacts of the most recent successful `run`, `build`, or `compile` of the `tasty_bytes` object and mounts them at `./imports/state`
- Compares your branch against that state with `--state` and selects the changed models and everything downstream with `state:modified+`
- Resolves unchanged upstream models to their production versions with `--defer`, so they aren't rebuilt

You should see only `sales_data_by_truck` and its downstream models in the output.

> **Important:** `IMPORTS` only mounts the files. dbt uses them only when `--state` points at the mounted path, and `--defer` needs `--state` too.

> **Note:** The dbt artifacts come from the object's most recent successful run, whatever target or environment it used. Run only production builds on the production object so Slim CI always compares against production.

### Automate it with GitHub Actions

Let's run the same commands on every pull request. Save the following workflow as **.github/workflows/dbt-slim-ci.yml** in your repository. It authenticates to Snowflake with OpenID Connect (OIDC), so there is no password to store. The **ci_cd_setup.sql** script in the setup folder of the example repository creates a GitHub service user for this.

```yaml
name: dbt Slim CI
on:
  pull_request:

permissions:
  id-token: write
  contents: read

env:
  SNOWFLAKE_ACCOUNT: ${{ vars.SNOWFLAKE_ACCOUNT }}
  SNOWFLAKE_USER: ${{ vars.SNOWFLAKE_USER }}
  SNOWFLAKE_AUTHENTICATOR: WORKLOAD_IDENTITY

jobs:
  slim-ci:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Install Snowflake CLI
        run: pip install "snowflake-cli>=3.28.0"

      - name: Deploy the PR as a CI object
        run: |
          snow dbt deploy tasty_bytes_ci \
            --source ./tasty_bytes_dbt_demo \
            --database tasty_bytes_dbt_db \
            --schema public \
            --no-auto-compile \
            --dbt-version 1.12.3

      - name: Build only changed models
        run: |
          snow dbt execute \
            --import "SYSTEM\$DBT_GET_LAST_SUCCESSFUL_RUN_TARGET('tasty_bytes_dbt_db.public.tasty_bytes') AS 'state'" \
            --database tasty_bytes_dbt_db --schema public \
            tasty_bytes_ci \
            build --target dev --state ./imports/state --defer --select state:modified+
```

Here's what the workflow does:

- Installs the Snowflake CLI on the runner. dbt doesn't run on the runner. The run happens in Snowflake.
- Deploys the pull request as the `tasty_bytes_ci` object without auto compile, which keeps the object lightweight
- Runs a Slim CI build that validates only the changed slice of the DAG

On merge to your main branch, add a second job that runs `snow dbt deploy tasty_bytes` against the production object. Redeploy without `--force`, because `--force` removes run history, and Slim CI relies on that history to find the last production run.

<!-- ------------------------ -->
## Orchestrate with Tasks

Now that the project is deployed, you can schedule it with tasks, either from the project details page or with SQL.

### Create Scheduled dbt Tasks

Let's create tasks to regularly run and test our dbt project.

1. Navigate to the **Project Details** tab
2. Open the **Schedules** dropdown and click **+ Create new**
3. Under **Task name**, enter `tasty_bytes_hourly_run`
4. Keep **Role** set to `TB_DBT_ROLE` and select warehouse `TASTY_BYTES_DBT_WH`
5. Keep **Trigger** set to **Schedule**, and set **Frequency** to **Hourly**
6. Set **Operation** to **Run** and keep **Profile** set to **Project default**
7. Click **Create**

You can also schedule from your workspace: select the calendar icon next to the dbt project menu to see existing schedules, and then select **+ Create new**.

![create-schedule](assets/dbt-create-schedule.png)

![create-task](assets/create-schedule.png)

> **Note:** Teams that already use Airflow or Dagster can keep them. Those tools can execute dbt project objects through the Snowflake CLI with `snow dbt execute`.

### Complex Tasks and Alerts

We can create more complex task structure with the script below. It creates a task DAG and alerts us when there is a test failure.

The alert sends email through a notification integration. Only ACCOUNTADMIN can create one, so run this first as ACCOUNTADMIN, or send it to your admin. Replace `<YOUR EMAIL HERE>` with your email address, and verify that address first: click on the user icon in the bottom left of the screen > profile > enter your email > click the link in your email.

```sql
USE ROLE ACCOUNTADMIN;

CREATE NOTIFICATION INTEGRATION IF NOT EXISTS demo_email_notifications_dbt
  TYPE = EMAIL
  ENABLED = TRUE
  ALLOWED_RECIPIENTS = ('<YOUR EMAIL HERE>');

GRANT USAGE ON INTEGRATION demo_email_notifications_dbt TO ROLE TB_DBT_ROLE;
```

Next, copy the script below <a href="https://app.snowflake.com/_deeplink/#/workspaces?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink" class="_deeplink">into a new SQL file</a> and run the commands one by one. The tasks build the production target, so scheduled runs keep the production state that Slim CI compares against.

> **Note:** This script assumes you have added dbt tests.

```sql
USE WAREHOUSE tasty_bytes_dbt_wh;
USE ROLE TB_DBT_ROLE;

CREATE OR REPLACE TASK tasty_bytes_dbt_db.public.dbt_run_task
	WAREHOUSE=TASTY_BYTES_DBT_WH
	SCHEDULE='60 MINUTES'
	AS EXECUTE DBT PROJECT "TASTY_BYTES_DBT_DB"."PUBLIC"."TASTY_BYTES" args='run --target prod';


CREATE OR REPLACE TASK tasty_bytes_dbt_db.public.dbt_test_task
	WAREHOUSE=TASTY_BYTES_DBT_WH
	AFTER tasty_bytes_dbt_db.public.dbt_run_task
	AS EXECUTE DBT PROJECT "TASTY_BYTES_DBT_DB"."PUBLIC"."TASTY_BYTES" args='test --target prod';

-- Run the tasks once
ALTER TASK tasty_bytes_dbt_db.public.dbt_test_task RESUME;
EXECUTE TASK tasty_bytes_dbt_db.public.dbt_run_task;

-- Optionally create alerts from the task
-- NOTE: you must validate your email and replace it at the bottom of the alert
create or replace alert tasty_bytes_dbt_db.public.dbt_alert
--- no warehouse selected to run serverless
schedule='60 MINUTES'          
if (exists (
    SELECT 
        NAME,
        SCHEMA_NAME
    FROM 
        TABLE(INFORMATION_SCHEMA.TASK_HISTORY(
            SCHEDULED_TIME_RANGE_START => (greatest(timeadd('DAY', -7, current_timestamp),  SNOWFLAKE.ALERT.LAST_SUCCESSFUL_SCHEDULED_TIME())),
            SCHEDULED_TIME_RANGE_END => SNOWFLAKE.ALERT.SCHEDULED_TIME(),
            ERROR_ONLY => True)) 
    WHERE database_name = 'TASTY_BYTES_DBT_DB'
        )
    ) 
THEN          
    BEGIN
        LET TASK_NAMES string := (
            SELECT
                LISTAGG(DISTINCT(SCHEMA_NAME||'.'||NAME),', ') as FAILED_TASKS
            FROM 
                TABLE(RESULT_SCAN(SNOWFLAKE.ALERT.GET_CONDITION_QUERY_UUID()))); -- results of the condition query above
        CALL SYSTEM$SEND_SNOWFLAKE_NOTIFICATION(
            SNOWFLAKE.NOTIFICATION.TEXT_HTML(
                'Tasks '||:TASK_NAMES ||' failed since '||(greatest(timeadd('DAY', -7, current_timestamp), SNOWFLAKE.ALERT.LAST_SUCCESSFUL_SCHEDULED_TIME())
                    )
                ),
            SNOWFLAKE.NOTIFICATION.EMAIL_INTEGRATION_CONFIG(
                'DEMO_EMAIL_NOTIFICATIONS_DBT',                       -- email integration
                'Snowflake DEMO Pipeline Alert',                      -- email header
                array_construct('<YOUR EMAIL HERE>')      -- validated user email addresses
                )      
        );
    END;
;

-- Execute once
EXECUTE ALERT tasty_bytes_dbt_db.public.dbt_alert;
```

<!-- ------------------------ -->
## Monitor dbt Projects

Everything you need to debug a run is in one place: the DAG, logs, and OpenTelemetry traces for every execution, plus programmatic access to build artifacts.

### Run history across projects

To see how runs are going across your projects, go to <a href="https://app.snowflake.com/_deeplink/#/compute/history/dbt?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink" class="_deeplink">Transformation > dbt Projects</a> and select the **Run History** tab. It summarizes runs across your projects, showing each project's last command, last run status, when it last ran, and how many previous runs succeeded or failed. Filter by Database `TASTY_BYTES_DBT_DB` to focus on this lab.

![dbt-projects-run-history](assets/dbt-projects-run-history.png)

### Run history for a project

To see every run of a single project, open `TASTY_BYTES` in Catalog and select the **Run History** tab. It charts runs over time by status and lists each run's command, status, start time, dbt version, and writeback setting. Use the **Command** and **Run status** filters to narrow the list. You can also view the status of running tasks in <a href="https://app.snowflake.com/_deeplink/#/compute/history/tasks?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_content=dbt-projects-on-snowflake&utm_cta=developer-guides-deeplink" class="_deeplink">Transformation > Task History</a>.

![run-history](assets/run-history.png)

### Query History

Each dbt run is a single `EXECUTE DBT PROJECT` query, so you can inspect any individual run in Query History. From the project's **Run History** tab, select a run to open its query details.

The **Query details** tab shows the SQL text that ran, followed by a dbt Run table listing every model with its start time, duration, and status. Sort by **Duration** to find the slowest models. The **Details** pane on the right shows the run's warehouse, duration, and the task that triggered it, in this case `tasty_bytes_hourly_run`.

![query-history-1](assets/query-history-1.png)

Scroll down to see the dbt Output, the full dbt log for the run. Select **Download Build Artifacts** to get the run's artifacts, such as `manifest.json`, for local debugging.

![query-history-2](assets/query-history-2.png)

### Query Telemetry

dbt projects in Snowflake integrate with [Tracing and Logging](https://docs.snowflake.com/en/developer-guide/logging-tracing/logging-tracing-overview), allowing you to easily monitor and debug dbt projects. Tracing follows the OpenTelemetry standard and allows you to keep logs within a single platform. 

To view the trace for a run, select the **Query telemetry** tab on the same query. Each span shows how long it took, from the task graph and task that triggered the run, down to each dbt model and the individual SQL statements it ran. Expand a model to see where its time went, and use the **Span Type** filter or the legend to focus on a specific type. The **Event Table** at the top shows your account's active event table.

![query-telemetry](assets/query-telemetry.png)

### Cost Monitoring

Snowflake makes it easy to monitor usage across your account. To view consumption, go to **Admin > Cost Management > Consumption** tab. Depending on your setup, you can create a dedicated warehouse to run dbt jobs to allow easy monitoring. Filter by Service Type **Warehouse** and select `TASTY_BYTES_DBT_WH` to see the credits your dbt runs used and the queries behind them. 

Additionally, you are able to build [resource monitors](https://docs.snowflake.com/en/user-guide/resource-monitors) and alerts based on warehouse consumption. 

![cost-management](assets/cost-management.png)

<!-- ------------------------ -->
## Build with Cortex Code

You can also develop and run dbt projects with an AI assistant. Cortex Code Desktop includes a dbt-projects-on-snowflake skill that knows how to scaffold `env.yml`, deploy a project, set up Slim CI, and schedule runs. Cortex Code Desktop also offers a Snowflake-managed dbt mode, available in preview, that runs your project on Snowflake Workspaces infrastructure with no local dbt or Python install, no extra license, and no per-user fee.

Try asking Cortex Code:

```text
Deploy my dbt project to tasty_bytes_dbt_db.public as tasty_bytes, then schedule a run every hour with a test step after it.
```

<!-- ------------------------ -->
## Clean Up

When you are finished, remove the objects you created. Suspend the tasks first so they stop consuming credits.

```sql
USE ROLE accountadmin;

ALTER TASK IF EXISTS tasty_bytes_dbt_db.public.dbt_test_task SUSPEND;
ALTER TASK IF EXISTS tasty_bytes_dbt_db.public.dbt_run_task SUSPEND;
DROP TASK IF EXISTS tasty_bytes_dbt_db.public.dbt_test_task;
DROP TASK IF EXISTS tasty_bytes_dbt_db.public.dbt_run_task;
DROP TASK IF EXISTS tasty_bytes_dbt_db.public.tasty_bytes_hourly_run;
DROP ALERT IF EXISTS tasty_bytes_dbt_db.public.dbt_alert;

DROP DBT PROJECT IF EXISTS tasty_bytes_dbt_db.public.tasty_bytes_ci;
DROP DBT PROJECT IF EXISTS tasty_bytes_dbt_db.public.tasty_bytes;

DROP DATABASE IF EXISTS tasty_bytes_dbt_db;
DROP WAREHOUSE IF EXISTS tasty_bytes_dbt_wh;
DROP INTEGRATION IF EXISTS dbt_access_integration;
DROP INTEGRATION IF EXISTS tb_dbt_git_api_integration;
DROP INTEGRATION IF EXISTS demo_email_notifications_dbt;

-- Drop the role created for this Quickstart
DROP ROLE IF EXISTS TB_DBT_ROLE;
```

<!-- ------------------------ -->
## Conclusion And Resources

Congratulations! You've completed the "Exploring dbt Projects on Snowflake" lab. You ran standard dbt on Snowflake with no rewrite, configured environments in one version-controlled file, explored column-level lineage, built on open Iceberg storage, validated changes with Slim CI, and scheduled and monitored your project, all in one platform.

If you want to learn more about dbt Projects on Snowflake, check out the [official documentation](https://docs.snowflake.com/user-guide/data-engineering/dbt-projects-on-snowflake).

### What You Learned
- How to use Workspaces, Snowflake's file-based IDE that integrates with dbt
- How to configure dev and prod environments, per-developer schemas, and Snowflake Secrets with `env.yml`
- (Optional) How to try the same project on dbt 2.0
- How to follow a column upstream and downstream with column-level lineage
- How to materialize a dbt model as an Apache Iceberg table and read it from another engine
- How to publish a semantic view from your dbt project
- How to deploy a dbt project and schedule it with Tasks
- How to validate only changed models with Slim CI and defer
- How to monitor runs with run history, query history, and OpenTelemetry traces

### Related Resources
- [dbt Projects on Snowflake Documentation](https://docs.snowflake.com/user-guide/data-engineering/dbt-projects-on-snowflake)
- [dbt Projects on Snowflake Best Practices](https://docs.snowflake.com/en/user-guide/data-engineering/dbt-projects-on-snowflake-best-practices)
- [CI/CD for dbt Projects on Snowflake](https://docs.snowflake.com/en/user-guide/tutorials/dbt-projects-on-snowflake-ci-cd-tutorial)
- [GitHub Repository: getting-started-with-dbt-on-snowflake](https://github.com/Snowflake-Labs/getting-started-with-dbt-on-snowflake)
- [dbt Documentation](https://docs.getdbt.com/)
- [Semantic View Blog](https://www.snowflake.com/en/engineering-blog/dbt-semantic-view-package/)
