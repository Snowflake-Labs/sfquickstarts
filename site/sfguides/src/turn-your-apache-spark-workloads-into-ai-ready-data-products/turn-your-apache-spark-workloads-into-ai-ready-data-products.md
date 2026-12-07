author: Brandon Carver
id: turn-your-apache-spark-workloads-into-ai-ready-data-products
language: en
summary: Migrate a PySpark pipeline to Snowflake with the Snowflake CoCo spark-migration skill, run it as a Code Bundle orchestrated with Pipeline Builder, and turn its output into governed, AI-ready data products with a semantic view, Cortex Analyst, and Cortex AI Functions.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/data-engineering, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/migrations, snowflake-site:taxonomy/snowflake-feature/snowpark, snowflake-site:taxonomy/industry/financial-services
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
fork repo link: https://github.com/Snowflake-Labs/sfquickstarts/tree/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products

# Turn your Apache Spark Workloads into AI-Ready Data Products
<!-- ------------------------ -->
## Overview

Your Spark code works, but it runs on a cluster you provision, tune, and pay for whether or not a job is running. Its output lands in files and print statements that analysts and AI tools can't use without another pipeline. Moving it to Snowflake looks like a rewrite. It does not have to be.

In this quickstart you take a PySpark analytics pipeline for a fictional wealth management firm, Tasty Bytes Consulting, from a laptop to AI-ready data products on Snowflake. The pipeline is an orchestrator notebook and three Python jobs: `ingest` (schema enforcement, casting, and reject rows), `transform` (slowly changing dimensions and a functional pipeline), and `analyze` (aggregations, window functions, and date and SQL interoperability). You work through it in three stages:

1. **Migrate with Snowflake CoCo.** The `spark-migration` skill in [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) assesses the workload and produces a readiness report. It then rewrites the code for [Snowpark Connect for Apache Spark™](https://docs.snowflake.com/en/developer-guide/snowpark-connect/snowpark-connect-overview), which runs your existing PySpark DataFrame code on the Snowflake engine, and optionally validates the result. You make the one decision it leaves to you: where the data lives.
2. **Run it as a pipeline.** The skill deploys the three jobs as a [Code Bundle](https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles) on a warehouse. You chain them into a task graph on the [Pipeline Builder](https://docs.snowflake.com/en/user-guide/pipeline-builder/pipeline-builder-overview) canvas, and the orchestrator becomes a Snowflake Notebook that starts the graph and reports every stage from its run history. The result has no cluster, and it retries from the failed stage and can run on a schedule.
3. **Make the data AI-ready.** You publish the cleaned data as Snowflake tables, protect them with masking and row access policies, and describe them in a semantic view. Then you ask questions in plain language with Cortex Analyst, and classify and summarize transactions with Cortex AI Functions in SQL. The same policies apply to every query.

```console
  Migrated code                          Snowflake
  ─────────────                          ──────────────────────────────────────────
  00_orchestrator  ── deploy-notebook ─►  NB_00_ORCHESTRATOR (Snowflake Notebook)
                                               │ EXECUTE TASK GRAPH, then reads run history
                                               ▼
  jobs/*.py  ── deploy-code-bundle ──►  T_INGEST_GRAPH (Pipeline Builder)
                                         T_INGEST ─► T_TRANSFORM ─► T_ANALYZE
                                           each: EXECUTE CODE BUNDLE FINANCE_PIPELINE
                                                 ENTRYPOINT = 'jobs/<job>.py'
                                               │ reads LAB_STAGE, runs on LAB_WH
                                               ▼
                                  governed tables ──► Cortex Analyst, AI Functions
```

By the end, the same PySpark logic that ran on a laptop feeds governed tables that SQL users, analysts, and AI tools can use directly, with no change to the code.

> NOTE:
> This guide uses the default **Snowpark Connect** path of the skill, which keeps the PySpark API (`withColumn`, `groupBy`, `spark.sql`). The skill also has an opt-in Snowpark API path that rewrites code to `snowflake.snowpark` snake_case calls. That path is not covered here. The prompts, issue codes, and output in this guide come from a run of the skill in November 2026 and may differ slightly in newer versions.

> TIP:
> You can follow this quickstart with Snowflake CoCo itself. Point it at this guide and it can run most of the steps for you, pausing where the skill asks for your input.

### Prerequisites

- Basic familiarity with PySpark DataFrames and Jupyter notebooks
- A Snowflake account where you can create a database, schema, warehouse, stage, Code Bundle, and tasks
- [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) installed and connected to that account

### What You'll Learn

- How to run a readiness assessment on a PySpark workload before committing to a migration
- How to read the assessment report and the EWI (Error, Warning, Issue) codes the skill uses
- What changes the skill makes to PySpark code for Snowpark Connect, and why
- How to move local file reads to a Snowflake stage
- How to deploy migrated PySpark jobs as a Code Bundle with the skill
- How to build and deploy a task graph visually with Pipeline Builder, and turn the orchestrator into a notebook that runs and reports on it
- How to check each run's output in the Code Bundle run history, and optionally validate parity
- How to publish results as tables, govern them with masking and row access policies, and query them with Cortex Analyst
- How to classify and summarize the migrated data with Cortex AI Functions in SQL

### What You'll Need

- A [Snowflake account](https://signup.snowflake.com/?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_cta=developer-guides) with access to Snowflake Notebooks in Workspaces
- The [lab files](https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets/lab-files.zip) for this guide, downloaded and unzipped
- The [Snowflake CLI](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) with a connection to that account, used by the skill to deploy the bundle and the orchestrator

### What You'll Build

- A readiness assessment report for a PySpark workload of one notebook and three jobs
- A migrated copy of the workload that runs on Snowpark Connect
- A Code Bundle, deployed by the skill, that holds the three migrated jobs, and a Pipeline Builder task graph that runs them in order
- An orchestrator notebook that starts the pipeline and reports each stage's status and timing
- Governed `ACCOUNTS` and `TRANSACTIONS` tables and a semantic view you can query in plain language
- AI-generated budget categories and spending summaries built with Cortex AI Functions

<!-- ------------------------ -->
## Get the Lab Files

Download [`lab-files.zip`](https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets/lab-files.zip) and unzip it. Work from the `lab-files` folder it creates:

```bash
curl -LO https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets/lab-files.zip
unzip lab-files.zip
cd lab-files
```

The most-used files are also in the guide's [assets folder](https://github.com/Snowflake-Labs/sfquickstarts/tree/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets) for viewing in the browser: `setup.sql`, the two CSV files, `pipeline.yml`, the orchestrator notebook (as `orchestrator-snowflake.ipynb`), and `turn-your-apache-spark-workloads-into-ai-ready-data-products.ipynb`. Use the zip for the lab itself, because the skill and the jobs rely on its folder layout.

The folder contains everything the lab needs:

| Path | Purpose |
|------|---------|
| `data/accounts.csv` | 50 synthetic accounts |
| `data/transactions.csv` | 300 synthetic transactions from January 2023 to June 2024 |
| `setup.sql` | Creates the warehouse, database, schema, and stage |
| `source_code/` | The PySpark workload you will migrate: `notebooks/00_orchestrator.ipynb` and `jobs/ingest.py`, `jobs/transform.py`, and `jobs/analyze.py` |
| `migrated_code/` | Migrated code to compare with your own run or to skip ahead, with `DATA_DIR` on the stage, plus the `code_bundle.yml` and `requirements-bundle.txt` the skill generates for it |
| `pipeline/` | The Pipeline Builder project you build in this guide, as a DCM project folder: `manifest.yml` and `sources/definitions/pipeline.yml` |
| `00_orchestrator_snowflake.ipynb` | The Snowflake version of the orchestrator |
| `turn-your-apache-spark-workloads-into-ai-ready-data-products.ipynb` | One notebook that runs every Snowflake step of this guide, including the bundle deploy and the Pipeline Builder project (deployed with SQL), without Snowflake CoCo or the canvas |

Do not edit the files in `source_code/`. They are the "before" state and must stay pure PySpark so the skill has something to migrate.

<!-- ------------------------ -->
## Set Up Snowflake

The original jobs run on a laptop and read CSV files from the local `lab-files/data` folder. A Snowflake workload cannot see your laptop's file system, so you first create a stage to hold the same files.

### Create the Objects

Open a SQL worksheet in Snowsight, paste in the contents of `setup.sql`, and run it. It creates:

- `LAB_WH`, an X-Small warehouse
- `DEMO_DB.FINANCE`, a database and schema
- `DEMO_DB.FINANCE.LAB_STAGE`, an internal stage

### Upload the Data

Upload `accounts.csv` and `transactions.csv` to `LAB_STAGE` using either method.

**Snowsight:** go to **Catalog** > **Database Explorer**, open `DEMO_DB` > `FINANCE` > **Stages** > `LAB_STAGE`, click **+ Files**, and select both CSV files.

**Snowflake CLI:** from the `lab-files` folder, run:

```bash
snow stage copy data/accounts.csv @DEMO_DB.FINANCE.LAB_STAGE --overwrite
snow stage copy data/transactions.csv @DEMO_DB.FINANCE.LAB_STAGE --overwrite
```

Confirm both files are present:

```sql
LIST @DEMO_DB.FINANCE.LAB_STAGE;
```

You should see `accounts.csv` and `transactions.csv`.

<!-- ------------------------ -->
## Review the Source Code

The original code was written to run on a laptop. Each job builds a local session with `SparkSession.builder...master("local[*]")` in its `__main__` block and reads CSV files from the local `data` folder. Both need to change for Snowflake, and you will see exactly how in the migration step. Each job runs one or two demonstrations, one function each:

| File | Functions | Patterns |
|------|-----------|----------|
| `notebooks/00_orchestrator.ipynb` | | Runs the three jobs in order as Python processes, then queries the data |
| `jobs/ingest.py` | `run_data_ingestion` | `StructType` schemas, casting, null handling, reject rows, temp views |
| `jobs/transform.py` | `run_scd_patterns`, `run_functional_pipeline` | SHA-256 change detection, Type I and Type II updates, `cache()`, `DataFrame.transform`, closures, dynamic `when` chains |
| `jobs/analyze.py` | `run_aggregations`, `run_date_utilities_sql` | `groupBy`, `pivot`, `rollup`, window functions, `lag` and `lead`, date functions, a Python UDF, `createOrReplaceTempView`, `spark.sql`, `SHOW VIEWS` |

To see the original output, run the orchestrator locally, or any job on its own with `python jobs/ingest.py`. It needs PySpark and Java.

<!-- ------------------------ -->
## Assess the Workload

An assessment tells you how much work a migration will be before you commit to it. The skill stops after the assessment by default so you can review it first.

### Start the Skill

Open Snowflake CoCo in a terminal or the desktop app and enter a plain request:

```
Migrate my PySpark workload to Snowflake
```

The `spark-migration` skill takes the Snowpark Connect path by default. If you already have saved settings it asks whether to reuse them; choose to create a new configuration.

### Answer the Prompts

The skill asks for five project fields in one message. Use values like these:

| Field | Value for this lab |
|-------|--------------------|
| Project name | `finance-pipeline-lab` |
| Source code path | Full path to `lab-files/source_code` |
| Output folder | An empty folder, for example `~/spark-migration-output` |
| Customer email | Your email address |
| Customer company | Your company name |

It then shows a summary of its settings. Choose **Use these settings**. Leave **Stop After Assessment** at its default of `yes`, then confirm when it asks to proceed.

> NOTE:
> While the skill runs it starts a local progress dashboard and prints a `localhost` link. Open it to watch phases complete, or ignore it. You can ask for the link again at any time with "show me progress".

### Read the Report

When the assessment finishes, the skill prints the paths of two files in a folder named `Conversion-SCOS-<timestamp>/Reports/` and a short summary:

- `MigrationReadinessReport_<timestamp>.html`, a four-tab report you open in a browser: **Overview**, **Additional Discovery**, **Detailed Compatibility**, and **Migration Plan**
- `AssessmentIR.json`, the same findings in a structured form

Open the HTML report. Each file is placed in one of three categories rather than given a score:

| Category | Meaning |
|----------|---------|
| **Ready** | Runs on Snowpark Connect with little or no change |
| **Light Refactor** | A small number of targeted edits |
| **Active Refactor** | Behavior differences that need a closer look |

For this workload, expect most files to be **Ready**. When the same code was assessed as six notebooks, the overall verdict was Light Refactor, and the two Light Refactor files were the ones that became `ingest` (for its `describe()` statistics) and part of `analyze` (for its date and SQL formatting). Exact counts depend on the run, but the issues you should see include:

| EWI code | What it flags |
|----------|---------------|
| `SPRKCNTPY3200` | File reads from a path variable must go through a stage or table |
| `SPRKCNTPY4002` | `sparkContext.setLogLevel()` has no Snowpark Connect equivalent |
| `SPRKCNTPY6500` | Temp views are lazy, so a DataFrame queried more than once should be cached |
| `SPRKCNTPY5400` | Behavior differences, such as `describe()` statistics and `CONCAT` on a rounded double dropping a trailing `.0` |
| `SPRKCNTPY1000` | Informational checks that need no change, such as a `concat` whose inputs are already strings |

Use the **Migration Plan** tab to see how the skill proposes to stage the work.

<!-- ------------------------ -->
## Run the Migration

Back in Snowflake CoCo, the skill asks whether to continue with the full migration from this assessment. Answer **yes**. It reuses the workspace it already built and resumes at the code rewrite phase, so nothing is re-scanned.

### What Changed

When the migration finishes, the migrated code is in `Conversion-SCOS-<timestamp>/Output/`, in the same `notebooks/` and `jobs/` layout. Compare one against its original; every edit the skill makes is annotated with a `# SCOS:` comment that names its EWI code.

**Session initialization** in each job's `__main__` block is replaced, and settings that Snowflake manages are handled:

```diff
-    spark = SparkSession.builder.appName("ingest").master("local[*]").config("spark.sql.shuffle.partitions", "4").getOrCreate()
-    spark.sparkContext.setLogLevel("WARN")
+    from snowflake import snowpark_connect
+    spark = snowpark_connect.init_spark_session()
+    spark.conf.set("spark.sql.shuffle.partitions", "4")
+    # SCOS: [SPRKCNTPY4002-Fixed] ... commented out sparkContext.setLogLevel() ...
+    # spark.sparkContext.setLogLevel("WARN")
```

**Temp views** are lazy on Snowpark Connect, so the skill caches each DataFrame before it is registered as a view that is queried more than once:

```diff
+# SCOS: [SPRKCNTPY6500-Fixed] tempview_multiuse_cache_rewrite: temp views are lazy in SCOS; cache() the source DataFrame ...
+accounts_enriched.cache()
 accounts_enriched.createOrReplaceTempView("stg_accounts")
```

**Summary statistics** from `describe()` are computed differently on Snowpark Connect, so the skill replaces the call with explicit aggregates:

```diff
-accounts_enriched.select("credit_limit").describe().show()
+# SCOS: [SPRKCNTPY5400-Fixed] describe() replaced with explicit aggregates (double cast) ...
+from pyspark.sql import functions as _F
+_cl = _F.col("credit_limit").cast("double")
+accounts_enriched.agg(_F.count("credit_limit").alias("count"), _F.mean(_cl).alias("mean"), ...).show()
```

**Implicit type coercion** that behaves differently is made explicit:

```diff
-        CONCAT(ROUND(mom_pct_change, 1), '%') AS monthly_growth,
+        CONCAT(CAST(CAST(ROUND(mom_pct_change, 1) AS DECIMAL(38,1)) AS STRING), '%') AS monthly_growth,
```

Notice what did not change: the `pyspark` imports, `withColumn`, `groupBy`, window functions, `pivot`, and `sha2` are all untouched. That is the point of Snowpark Connect.

Each migrated file also gets a header that summarizes its changes:

```python
"""
SCOS Migration Output
=====================
Source File: jobs/ingest.py

Changes Overview:
- [SPRKCNTPY4002-Fixed] ... commented out sparkContext.setLogLevel() ...
- [SPRKCNTPY3200-IO] ... file I/O - read from a path variable; on Snowpark Connect this must go
  through a Snowflake stage/table ...
- [SPRKCNTPY5400-Fixed] describe() replaced with explicit aggregates ...
- [SPRKCNTPY6500-Fixed] ... temp views are lazy in Snowpark Connect; cache() ...

Known Limitations:
- None - all issues resolved
"""
```

### Review the Issue Report

Open `Reports/Issues.csv`. Items ending in `-Fixed` were resolved by the skill. Anything else, such as `SPRKCNTPY3200-IO`, needs a decision from you. That is the next step.

<!-- ------------------------ -->
## Validate the Migration (Optional)

This step is optional. When the migration finishes, the skill asks whether to validate the migrated workload end-to-end. Validation is the skill's own parity check: it runs each original entrypoint on local PySpark and its migrated twin on Snowpark Connect against generated test data, then compares the results. Doing it here, before anything is deployed, means any fixes it makes are already in the code you deploy.

> NOTE:
> Validation takes longer than the rest of this guide and uses Snowflake compute. It creates its own uniquely named test schemas and asks before tearing anything down. It also needs a local PySpark and Java installation to run the originals.

### Accept the Offer

When the skill asks:

```console
Migration complete! Would you like to validate the migrated workload
by running it end-to-end with synthetic data?
```

answer **yes** to validate, or **no** to skip ahead. The skill already knows the conversion folder and the original source, so it starts without more input. If you skip it now, you can start it later from Snowflake CoCo:

```
Validate my Snowpark Connect migration in Conversion-SCOS-<timestamp> against the original source in lab-files/source_code
```

When you start it this way, point the original source at the folder whose layout mirrors the migrated `Output/` folder. A wrong original-source path is the most common reason validation stops early.

### Read the Report

The skill groups the files into batches, validates each batch in its own git worktree, and merges the results into one validation report. For each entrypoint it reports whether the migrated output matched the original, and it lists any divergences or cases that need manual review.

Fixes to migrated code are committed to the migration's deliverable branch, separately from test-only plumbing, so `Output/` stays the code you deploy. A summary is written to `Feedback/validate_feedback.md`. When validation finishes, continue with the stage-path change below.

<!-- ------------------------ -->
## Point Reads at the Stage

The skill marks every `spark.read...csv(...)` call with `SPRKCNTPY3200-IO` but leaves the path alone. Only you know where the data should live, and here it is the stage you created.

### Update the Data Path

Near the top of each job in `jobs/`, find the `DATA_DIR` line and replace it with the stage location:

```python
DATA_DIR = "@DEMO_DB.FINANCE.LAB_STAGE"
```

The reads can stay as they are. `os.path.join(DATA_DIR, "accounts.csv")` produces `@DEMO_DB.FINANCE.LAB_STAGE/accounts.csv`, and the Spark reader accepts stage paths. The `header` and `inferSchema` options keep working.

You can ask Snowflake CoCo to do this for you:

```
In the migrated jobs ingest.py, transform.py, and analyze.py and in notebooks/00_orchestrator.ipynb, change DATA_DIR to "@DEMO_DB.FINANCE.LAB_STAGE" and remove the SPRKCNTPY3200-IO comments above the CSV reads.
```

### Plan the Orchestration

`00_orchestrator.ipynb` launches the three jobs as local Python processes with `subprocess`. The skill migrates its Spark session like the jobs, but launching local processes does not apply inside Snowflake. In the next sections you deploy the jobs as a Code Bundle, replace that mechanism with a task graph built in Pipeline Builder, and deploy a Snowflake version of the orchestrator that drives it. Make the `DATA_DIR` change in `00_orchestrator.ipynb` too, so its data overview reads from the stage.

<!-- ------------------------ -->
## Deploy the Pipeline Bundle

The pipeline has two layers: three jobs that do the work, and an orchestrator notebook that runs them in order. This guide deploys each layer to the Snowflake feature built for it. The jobs go into one [Code Bundle](https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles), a versioned object that runs code non-interactively on a warehouse and records every run. The orchestrator becomes a Snowflake Notebook that starts the pipeline and reports on it.

> NOTE:
> Code Bundles are in preview and must be enabled for your account. Check before you start: `SHOW CODE BUNDLES;` returns an empty result when the feature is enabled and a syntax error when it is not.

### Start the Deploy

In Snowflake CoCo, ask:

```
Deploy the migrated project to Snowflake as a code bundle
```

The skill detects that `Output/` is a migrated Snowpark Connect project and takes its migrated-project route, which creates a named bundle. Use values like these when it asks:

| Setting | Value for this lab |
|---------|--------------------|
| Project dir | `Conversion-SCOS-<timestamp>/Output` |
| Database / schema | `DEMO_DB` / `FINANCE` |
| Stage | `CODE_STAGE` |
| Bundle name | `FINANCE_PIPELINE` |
| Compute | Warehouse (the default) |
| Connection | Your Snowflake CLI connection name |

### Approve Each Step

The skill pauses before each change:

1. **Fix-before-deploy checklist.** It lists the migration markers that remain. You resolved the `SPRKCNTPY3200-IO` items when you pointed `DATA_DIR` at the stage, so choose **Deploy**.
2. **Namespace check.** `DEMO_DB.FINANCE` already exists from `setup.sql`.
3. **Entrypoint.** The skill finds three job entrypoints, each with its own `__main__` block and no command-line arguments, so no launcher is needed. When it asks which file to use, choose `jobs/ingest.py` for its validation run. The entrypoint is not fixed in the bundle; each task names its own.
4. **Spec.** It writes `code_bundle.yml` for warehouse compute and a curated `requirements-bundle.txt` that adds `snowpark-connect`, which the bundle runtime does not provide on its own:

   ```yaml
   bundle:
     type: custom
     compute_type: warehouse
     language: python
     compute_options:
       runtime_version: "3.10"
     properties:
       requirements_file: requirements-bundle.txt
   ```

   Before you approve the upload, open `Output/requirements-bundle.txt` and add a line that pins PySpark, so the file reads:

   ```text
   snowpark-connect
   pyspark==3.5.4
   ```

   When this guide was tested, the jobs failed in the bundle without this pin. The copy in `lab-files/migrated_code/` already has it.

5. **Upload.** Approve creating `@DEMO_DB.FINANCE.CODE_STAGE` and uploading the project, including `code_bundle.yml`. The orchestrator notebook is uploaded too, but the bundle only runs the entrypoint you name.
6. **Create.** Approve `CREATE CODE BUNDLE`. The skill confirms the object with `DESCRIBE CODE BUNDLE`.

Confirm the bundle exists:

```sql
SHOW CODE BUNDLES IN SCHEMA DEMO_DB.FINANCE;
```

### Run One Job

Before building the graph, run one job on its own to confirm the bundle works. The session needs a current warehouse, database, and schema, because the Snowpark Connect server the bundle starts inherits them:

```sql
USE WAREHOUSE LAB_WH;
USE SCHEMA DEMO_DB.FINANCE;

EXECUTE CODE BUNDLE DEMO_DB.FINANCE.FINANCE_PIPELINE
    ENTRYPOINT = 'jobs/ingest.py';
```

You can also ask the skill to do it: "Run the deployed bundle with entrypoint jobs/ingest.py". The output shows the row counts, reject rows, and null profile from the ingest job.

<!-- ------------------------ -->
## Build the Pipeline

The original orchestrator ran the three jobs in a fixed order and stopped at the first failure. A [task graph](https://docs.snowflake.com/en/user-guide/task-graph-object) does the same thing natively: each task waits for the one before it, and a failure stops everything downstream. Instead of writing `CREATE TASK` statements, you build the graph visually in [Pipeline Builder](https://docs.snowflake.com/en/user-guide/pipeline-builder/pipeline-builder-overview), the canvas in Workspaces for orchestrating notebooks, Python files, SQL, and dbt projects.

Pipeline Builder saves the pipeline as a project folder with a `pipeline.yml` definition file, and deploys it as a [DCM project](https://docs.snowflake.com/en/user-guide/dcm-projects/dcm-projects-overview), so every change is shown to you before it reaches your account. Here its tasks run the `FINANCE_PIPELINE` bundle the skill already deployed.

> NOTE:
> Pipeline Builder and task graph objects are in preview. The role that deploys the pipeline needs `CREATE DCM PROJECT` and `CREATE TASK` on the `DEMO_DB.FINANCE` schema, `EXECUTE TASK` on the account, and `USAGE` on `LAB_WH` and the bundle. `ACCOUNTADMIN` has all of them.

### Create the Pipeline

1. In Snowsight, open a workspace.
2. On the workspace's **Home** tab, select **Pipeline Builder**.
3. In the **Create Pipeline Builder** dialog, enter `finance_pipeline` for the **Name**, select `DEMO_DB.FINANCE` for the **Database and schema**, and then select **Create**.

Pipeline Builder creates a project folder with a `manifest.yml` file, a `pipeline.yml` definition file, and a `sources/` folder, and opens an empty canvas.

### Add the First Task

1. On the canvas toolbar, select **Create**, and then select **Notebook / Python**.
2. In the task's settings drawer, on the **General** tab, set:

   | Setting | Value |
   |---------|-------|
   | **Name** | `DEMO_DB.FINANCE.T_INGEST` |
   | **Bundle** | `DEMO_DB.FINANCE.FINANCE_PIPELINE` |
   | **Entrypoint** | `jobs/ingest.py` |

3. On the **Specification** tab, leave **Bundle type** at **None**. The task then uses the `code_bundle.yml` the skill wrote into the bundle: warehouse compute with `snowpark-connect` installed.

### Chain the Other Tasks

1. Hover over the `T_INGEST` card and select **+** on its outgoing connector. The new task uses the same bundle and specification.
2. Name it `DEMO_DB.FINANCE.T_TRANSFORM` and set its **Entrypoint** to `jobs/transform.py`.
3. Do the same from the `T_TRANSFORM` card for `DEMO_DB.FINANCE.T_ANALYZE`, with **Entrypoint** `jobs/analyze.py`.

When you connect the first two tasks, Pipeline Builder creates a task graph that holds them, with `T_INGEST` as its root. It doesn't ask first.

### Set the Graph Defaults

1. On the canvas toolbar, select **Objects**, select **Task graphs**, and then select the graph.
2. Set its **Name** to `DEMO_DB.FINANCE.T_INGEST_GRAPH`.
3. Leave **Schedule** at **None** and **Desired state** at **Suspended**. You will run the graph on demand from the orchestrator.
4. Under **Task defaults**, set **Warehouse** to `LAB_WH`. All three tasks inherit it.

Turn on **YAML** in the drawer to see what you built. It matches `lab-files/pipeline/sources/definitions/pipeline.yml`:

```yaml
definitions:
  - resource: task_graph_object
    name: DEMO_DB.FINANCE.T_INGEST_GRAPH
    roots:
      - DEMO_DB.FINANCE.T_INGEST
    comment: Tasty Bytes Consulting pipeline - runs the migrated ingest, transform, and analyze jobs in order
    task_defaults:
      warehouse: LAB_WH

  - resource: task
    name: DEMO_DB.FINANCE.T_INGEST
    definition:
      type: code_bundle
      name: DEMO_DB.FINANCE.FINANCE_PIPELINE
      entrypoint: jobs/ingest.py

  - resource: task
    name: DEMO_DB.FINANCE.T_TRANSFORM
    predecessors:
      - DEMO_DB.FINANCE.T_INGEST
    definition:
      type: code_bundle
      name: DEMO_DB.FINANCE.FINANCE_PIPELINE
      entrypoint: jobs/transform.py
```

`T_ANALYZE` follows the same pattern. To skip the canvas steps, paste the contents of the lab file into your project's `pipeline.yml`; the canvas redraws from the file. You can also ask Snowflake CoCo to build or change the pipeline with its `/pipeline-builder` skill.

### Deploy the Pipeline

1. Select **Deploy** in the upper-right corner of the canvas. If you don't see it, collapse the workspace's bottom pane.
2. The first time, Pipeline Builder asks to create the DCM project object. Confirm.
3. In the **Review planned changes** dialog, check that the plan creates the three tasks and the `T_INGEST_GRAPH` task graph, and nothing else. The Code Bundle is not in the plan, because the skill already created it outside the project.
4. Select **Deploy**.

When the deployment finishes, the **Deployed Project** button appears next to **Deploy**. Confirm the graph from SQL:

```sql
SHOW TASK GRAPHS IN SCHEMA DEMO_DB.FINANCE;
```

You can already run the whole pipeline from SQL with `EXECUTE TASK GRAPH DEMO_DB.FINANCE.T_INGEST_GRAPH;`, or from the graph's page in Snowsight. The next section gives that job back to the orchestrator.

<!-- ------------------------ -->
## Deploy the Orchestrator

The migrated `00_orchestrator.ipynb` still launches each job as a local Python process, which does not apply on Snowflake. A notebook cell also cannot run `EXECUTE CODE BUNDLE` directly. So the orchestrator's job changes from running the jobs to running the task graph.

`lab-files/00_orchestrator_snowflake.ipynb` is that version. It keeps the migrated orchestrator's sections and its migrated Spark code, and replaces only the parts that launched local processes:

| Original section | Snowflake version |
|------------------|-------------------|
| Pre-flight checks for local CSV files and job scripts | Checks the stage data, the Code Bundle, the task graph, and its three tasks |
| Execution engine: `subprocess` runs each job | `EXECUTE TASK GRAPH`, then polls the graph's task history until every stage finishes or one fails |
| Execution summary from process return codes | The same Spark summary table, built from task history, plus the bundle's run history |
| Data asset overview and cross-stage queries | Unchanged migrated code, reading from the stage |

### Deploy with the Skill

Copy `00_orchestrator_snowflake.ipynb` into the `notebooks/` folder of your migrated `Output/`, then deploy it with the skill's notebook flow. In Snowflake CoCo, ask:

```
Deploy notebooks/00_orchestrator_snowflake.ipynb from my migrated output to Snowflake as a notebook named NB_00_ORCHESTRATOR
```

Use the same settings as the rest of the lab: database `DEMO_DB`, schema `FINANCE`, stage `NOTEBOOK_STAGE`, warehouse `LAB_WH`. Approve the fix-before-deploy checklist, the upload, and `CREATE NOTEBOOK` as the skill asks.

The orchestrator also uses Snowpark Connect for its data overview, so its runtime needs `snowpark-connect`. Ask the skill to run it once, which applies an `environment.yml` that declares the package:

```
Run the deployed notebook NB_00_ORCHESTRATOR on Snowflake and report the result
```

<!-- ------------------------ -->
## Run the Pipeline

Open `NB_00_ORCHESTRATOR` from the Snowsight link the skill printed, and choose **Run all**.

### Follow the Run

The notebook works through the same sections as the original:

1. **Pre-flight checks** print `[OK]` for both CSV files, the bundle, the task graph, and each task. If anything shows `MISSING`, deploy the pipeline from Pipeline Builder and rerun the cell.
2. **Run the pipeline** starts `T_INGEST_GRAPH` and prints progress every 20 seconds, then one line per stage with its state.
3. **Execution summary** shows the stage, task, job, status, and elapsed time for each stage, followed by the bundle's recent runs.
4. **Data asset overview** and the **cross-stage query** run the migrated Spark code against the stage: 50 accounts, 300 transactions, the top 10 spenders, and the monthly trend.

If a stage fails, the graph stops there, the same as the original orchestrator. Fix the job, redeploy the bundle, then rerun from the failed stage without repeating the ones that passed. A retry works only while the graph itself is unchanged since that run:

```sql
EXECUTE TASK GRAPH DEMO_DB.FINANCE.T_INGEST_GRAPH RETRY LAST;
```

### Check the Results

Every bundle run is recorded. In Snowsight, go to **Transformation** > **Code Bundles** > `FINANCE_PIPELINE` > **Run history**, and open a run to see what the job printed. You can also ask the skill to show the bundle's run history, or open the graph from **Deployed Project** in Pipeline Builder and select its **Overview** tab for the graph's runs. To get the original output to compare with, run the PySpark source jobs on your laptop (`python jobs/ingest.py` from `source_code/`). Check these in particular:

| Job | What to compare |
|-----|-----------------|
| `ingest` | Row counts after schema enforcement, the reject-row count, and the null profile |
| `transform` | Counts of new, changed, and unchanged records from the SHA-256 comparison |
| `analyze` | The `groupBy` totals, pivot table, running totals, `rank` and `lag` columns, and the `monthly_growth` formatting |

A few behaviors can legitimately differ from open source Spark: `spark.sql.shuffle.partitions` has no effect, so output that depended on partition count or row order without an `orderBy` can differ, `SHOW VIEWS` returns Snowflake column names, and `current_timestamp()` returns a `TIMESTAMP_LTZ` value. The `days_since_txn` columns count from today, so they grow every day you run.

### Schedule It

To run the pipeline every night instead of on demand, open the graph's settings on the Pipeline Builder canvas (**Objects** > **Task graphs**). Set **Schedule** to **Cron** with `0 2 * * *` and your time zone, set **Desired state** to **Resumed**, and deploy again. The plan shows only the graph changing.

Set **Desired state** back to **Suspended** and deploy when you finish testing, because a resumed graph runs on its schedule and uses credits.

<!-- ------------------------ -->
## Publish Curated Tables

The jobs print their results, which is how they behaved on the laptop. On Snowflake, writing the cleaned data to tables makes it available to SQL users, governance policies, and AI tools without anyone rerunning the jobs.

### Add a Write Step

The Spark writer API works on Snowpark Connect, and `saveAsTable` creates a Snowflake table. Ask Snowflake CoCo to add a final step to the `run_data_ingestion` function in the migrated `jobs/ingest.py`:

```
Add a final step to run_data_ingestion in the migrated jobs/ingest.py that writes accounts_df and transactions_df to DEMO_DB.FINANCE.ACCOUNTS and DEMO_DB.FINANCE.TRANSACTIONS with saveAsTable in overwrite mode
```

The step looks like this:

```python
    accounts_df.write.mode("overwrite").saveAsTable("DEMO_DB.FINANCE.ACCOUNTS")
    transactions_df.write.mode("overwrite").saveAsTable("DEMO_DB.FINANCE.TRANSACTIONS")
```

### Redeploy and Run

The bundle holds a copy of the project, so ask Snowflake CoCo to redeploy it. Tasks reference the bundle by name, so the graph picks up the new version on its next run:

```
Redeploy the migrated project to the FINANCE_PIPELINE code bundle
```

Then rerun the pipeline from `NB_00_ORCHESTRATOR`, or run just the ingest job:

```sql
EXECUTE CODE BUNDLE DEMO_DB.FINANCE.FINANCE_PIPELINE
    ENTRYPOINT = 'jobs/ingest.py';
```

Then confirm the tables:

```sql
SELECT COUNT(*) FROM DEMO_DB.FINANCE.ACCOUNTS;      -- 50
SELECT COUNT(*) FROM DEMO_DB.FINANCE.TRANSACTIONS;  -- 300
```

<!-- ------------------------ -->
## Govern the Data

On a Spark cluster, hiding a column from some users usually means a separate copy of the data or a policy in another service. In Snowflake, policies attach to the table. Snowpark Connect compiles PySpark to Snowflake SQL, so the same policies apply whether someone reads the table from SQL, from a notebook, or from an AI tool.

> NOTE:
> Masking and row access policies require Enterprise Edition. Creating a role and granting it to yourself requires a role with those privileges, such as `ACCOUNTADMIN` or `SECURITYADMIN`.

### Create an Analyst Role

```sql
CREATE ROLE IF NOT EXISTS LAB_ANALYST;
GRANT ROLE LAB_ANALYST TO USER <your_user_name>;
GRANT USAGE ON WAREHOUSE LAB_WH TO ROLE LAB_ANALYST;
GRANT USAGE ON DATABASE DEMO_DB TO ROLE LAB_ANALYST;
GRANT USAGE ON SCHEMA DEMO_DB.FINANCE TO ROLE LAB_ANALYST;
GRANT SELECT ON ALL TABLES IN SCHEMA DEMO_DB.FINANCE TO ROLE LAB_ANALYST;
```

Replace `<your_user_name>` with your Snowflake user name.

### Apply the Policies

Mask customer names for analysts, and show analysts active accounts only:

```sql
USE SCHEMA DEMO_DB.FINANCE;

CREATE OR REPLACE MASKING POLICY MASK_CUSTOMER_NAME
    AS (val STRING) RETURNS STRING ->
    CASE WHEN CURRENT_ROLE() = 'LAB_ANALYST' THEN '*** MASKED ***' ELSE val END;

ALTER TABLE ACCOUNTS MODIFY COLUMN customer_name
    SET MASKING POLICY MASK_CUSTOMER_NAME;

CREATE OR REPLACE ROW ACCESS POLICY ACTIVE_ACCOUNTS_ONLY
    AS (status STRING) RETURNS BOOLEAN ->
    CURRENT_ROLE() <> 'LAB_ANALYST' OR status = 'ACTIVE';

ALTER TABLE ACCOUNTS ADD ROW ACCESS POLICY ACTIVE_ACCOUNTS_ONLY ON (status);
```

### Compare the Two Roles

Run the same query as each role:

```sql
SELECT account_id, customer_name, status FROM DEMO_DB.FINANCE.ACCOUNTS ORDER BY account_id LIMIT 5;

USE ROLE LAB_ANALYST;
SELECT account_id, customer_name, status FROM DEMO_DB.FINANCE.ACCOUNTS ORDER BY account_id LIMIT 5;
SELECT COUNT(*) FROM DEMO_DB.FINANCE.ACCOUNTS;
```

As `LAB_ANALYST`, names show `*** MASKED ***` and only `ACTIVE` accounts are returned. Switch back to your original role when you finish. A notebook running under `LAB_ANALYST` that calls `spark.table("DEMO_DB.FINANCE.ACCOUNTS")` gets the same masked, filtered rows, with no change to the PySpark code.

<!-- ------------------------ -->
## Ask Questions with AI

With the data in governed tables, business users can ask questions in plain language instead of waiting for someone to write a new notebook. A [semantic view](https://docs.snowflake.com/en/user-guide/views-semantic) describes the tables, their relationship, and the metrics, and Cortex Analyst uses it to answer questions.

> NOTE:
> Cortex Analyst must be available in your account's region. See the [Cortex Analyst documentation](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst) for availability.

### Create a Semantic View

```sql
CREATE OR REPLACE SEMANTIC VIEW DEMO_DB.FINANCE.FINANCE_SEMANTIC_VIEW
TABLES (
  accounts     AS DEMO_DB.FINANCE.ACCOUNTS PRIMARY KEY (account_id)
               WITH SYNONYMS = ('customers', 'accounts'),
  transactions AS DEMO_DB.FINANCE.TRANSACTIONS PRIMARY KEY (transaction_id)
               WITH SYNONYMS = ('transactions', 'spending')
)
RELATIONSHIPS (
  transactions(account_id) REFERENCES accounts
)
FACTS (
  transactions.amount AS amount
)
DIMENSIONS (
  accounts.account_type          AS account_type,
  accounts.status                AS status,
  accounts.customer_name         AS customer_name,
  transactions.transaction_type  AS transaction_type,
  transactions.merchant_category AS merchant_category WITH SYNONYMS = ('category'),
  transactions.transaction_date  AS transaction_date
)
METRICS (
  transactions.total_amount      AS SUM(transactions.amount) WITH SYNONYMS = ('total spend'),
  transactions.transaction_count AS COUNT(transactions.transaction_id),
  accounts.account_count         AS COUNT(accounts.account_id)
);

GRANT SELECT ON SEMANTIC VIEW DEMO_DB.FINANCE.FINANCE_SEMANTIC_VIEW TO ROLE LAB_ANALYST;
```

### Ask Cortex Analyst

In Snowsight, go to **AI & ML** > **Cortex Analyst**, select `FINANCE_SEMANTIC_VIEW`, and ask:

- "What is total spend by merchant category in 2024?"
- "Which account type has the most transactions?"
- "Show monthly spend for checking accounts"

Then switch your role to `LAB_ANALYST` and ask "Show the top 5 customers by total spend." The masking and row access policies still apply, so customer names come back masked.

<!-- ------------------------ -->
## Enrich with AI Functions

Cortex Analyst answers questions you ask. [Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql) work the other way: you call them in SQL to read, classify, and summarize text in your tables, next to the data and under the same governance. The lab data has a free-text `description` on every transaction, which the original Spark pipeline never used.

> NOTE:
> AI Functions require the `SNOWFLAKE.CORTEX_USER` database role (granted to `PUBLIC` by default) and a region where the model is available. They are billed per token, so the examples limit how many rows they process. If `llama3.1-70b` is not available in your region, substitute another [supported model](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql#availability).

### Classify Transactions

`AI_CLASSIFY` sorts text into categories you define. Put each transaction into a budgeting category and compare it with the existing merchant category:

```sql
SELECT transaction_id,
       description,
       merchant_category,
       AI_CLASSIFY(description, ['essential', 'discretionary', 'financial'])['labels'][0]::STRING
           AS budget_category
FROM DEMO_DB.FINANCE.TRANSACTIONS
ORDER BY transaction_id
LIMIT 20;
```

### Summarize by Segment

`AI_AGG` reads many rows and answers an instruction about them as a group, so you can summarize spending per account type in one query:

```sql
SELECT a.account_type,
       COUNT(*) AS transactions,
       AI_AGG(
           t.merchant_category || ': ' || t.description || ' ($' || t.amount || ')',
           'In two sentences for a wealth advisor, summarize the spending patterns of these customers.'
       ) AS spending_summary
FROM DEMO_DB.FINANCE.TRANSACTIONS t
JOIN DEMO_DB.FINANCE.ACCOUNTS a ON t.account_id = a.account_id
GROUP BY a.account_type
ORDER BY a.account_type;
```

### Explain a Metric

`AI_COMPLETE` turns a result into prose. Here it writes a short summary of the semantic view's spend by category, the kind of note that would otherwise be written by hand for a monthly report:

```sql
WITH spend AS (
    SELECT * FROM SEMANTIC_VIEW(
        DEMO_DB.FINANCE.FINANCE_SEMANTIC_VIEW
        DIMENSIONS transactions.merchant_category
        METRICS transactions.total_amount
    )
)
SELECT AI_COMPLETE(
           'llama3.1-70b',
           'Write a three-sentence summary for a wealth management client report of this spend by category: '
           || LISTAGG(merchant_category || ' $' || ROUND(total_amount, 2), ', ')
       ) AS report_summary
FROM spend;
```

The masking and row access policies still apply. Run the `AI_AGG` query as `LAB_ANALYST` and it only sees active accounts, so the summaries reflect what that role is allowed to read.

<!-- ------------------------ -->
## Clean Up

When you are finished, remove the objects created for this guide:

```sql
ALTER TASK GRAPH DEMO_DB.FINANCE.T_INGEST_GRAPH SUSPEND;
DROP DATABASE IF EXISTS DEMO_DB;
DROP WAREHOUSE IF EXISTS LAB_WH;
DROP ROLE IF EXISTS LAB_ANALYST;
```

`DROP DATABASE` also removes the Code Bundle, the task graph, the Pipeline Builder DCM project object, the orchestrator notebook, the stages, the published tables, the policies, and the semantic view, because they live in `DEMO_DB.FINANCE`. If you ran the optional validation, drop the test schemas it created when it offers to tear them down. Delete the `Conversion-SCOS-<timestamp>` output folder and the `finance_pipeline` folder in your workspace if you no longer need them.

<!-- ------------------------ -->
## Conclusion And Resources

Congratulations! You assessed a PySpark workload for Snowflake, migrated it to Snowpark Connect with Snowflake CoCo, resolved the data access change the skill could not decide for you, and deployed it as two layers: a Code Bundle run by a task graph, and an orchestrator notebook that runs and reports on it. Then you used what Snowflake adds after the migration: governed tables and natural-language questions over the same data.

### What You Built

- A readiness assessment of a PySpark workload of one notebook and three jobs
- A migrated copy of that workload running on Snowpark Connect
- A stage-based data path that replaces the local file system
- A Code Bundle of the three jobs, deployed by the skill, chained in a Pipeline Builder task graph that stops at the first failure
- An orchestrator notebook, deployed by the skill, that replaces local processes with the task graph
- Published tables protected by a masking policy and a row access policy
- A semantic view that Cortex Analyst uses to answer questions
- Transaction classifications and segment summaries from `AI_CLASSIFY`, `AI_AGG`, and `AI_COMPLETE`

### What You Learned

- How to use the `spark-migration` skill to produce a category-based readiness report before migrating
- How to read EWI codes and tell resolved items (`-Fixed`) from items that need your input
- Which PySpark constructs change on Snowpark Connect and which stay exactly the same
- How to replace local file paths with a Snowflake stage
- How to run migrated jobs from a Code Bundle on a warehouse, and orchestrate them with a task graph built on the Pipeline Builder canvas
- How to keep an orchestrator's role while changing its mechanism from local processes to Snowflake tasks
- How to check parity with the skill's optional validation flow
- How Snowflake policies apply to Spark code running on Snowpark Connect, with no code change
- How a semantic view lets Cortex Analyst answer questions over migrated data
- How Cortex AI Functions classify and summarize text in SQL, under the same policies as the tables

### Next Steps for Production

This quickstart runs the pipeline on demand. To put a migrated workload into production:

- Schedule the task graph, and run it as a dedicated service user with **Execute as user** in its task defaults, so policies resolve against that user.
- Add a production target to the pipeline's `manifest.yml`, so the same `pipeline.yml` deploys to development and production.
- Create the bundle from a Git-integrated stage with CI/CD, so each merge deploys a new bundle version.
- Run the optional validation against representative data before cutover, if you skipped it here.
- Write the outputs of `transform` and `analyze` to tables as well, and add them to the semantic view.
- Add [data metric functions](https://docs.snowflake.com/en/user-guide/data-quality-working) to the published tables to monitor quality.
- For jobs that take command-line arguments and hand data to each other through files, see the companion EMR guide.

### Related Resources

- [Snowpark Connect for Apache Spark overview](https://docs.snowflake.com/en/developer-guide/snowpark-connect/snowpark-connect-overview)
- [File I/O with Snowpark Connect for Spark](https://docs.snowflake.com/en/developer-guide/snowpark-connect/snowpark-connect-file-io)
- [Snowpark Migration Accelerator: Migrating to Snowpark Connect walkthrough](https://docs.snowflake.com/en/migrations/sma-docs/use-cases/migrating-to-snowpark-connect-walkthrough)
- [Notebooks in Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-overview)
- [Schedule Notebooks in Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-schedule)
- [Snowflake Code Bundles](https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles)
- [EXECUTE CODE BUNDLE](https://docs.snowflake.com/en/sql-reference/sql/execute-code-bundle)
- [Pipeline Builder](https://docs.snowflake.com/en/user-guide/pipeline-builder/pipeline-builder-overview)
- [Declare Task Graph as an object](https://docs.snowflake.com/en/user-guide/task-graph-object)
- [EXECUTE TASK GRAPH](https://docs.snowflake.com/en/sql-reference/sql/execute-task-graph)
- [Masking policies](https://docs.snowflake.com/en/user-guide/security-column-ddm-intro)
- [Semantic views](https://docs.snowflake.com/en/user-guide/views-semantic)
- [Cortex Analyst](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst)
- [Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql)
- [Snowflake CoCo documentation](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code)
- [Lab files for this guide](https://github.com/Snowflake-Labs/sfquickstarts/tree/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets)
