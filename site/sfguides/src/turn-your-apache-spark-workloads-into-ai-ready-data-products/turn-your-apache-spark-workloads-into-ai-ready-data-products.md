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

In this quickstart you take a PySpark analytics pipeline for a fictional wealth management firm, Tasty Bytes Consulting, from a cloud Spark service to AI-ready data products on Snowflake. The pipeline is an orchestrator notebook and three Python jobs: `ingest` (schema enforcement, casting, and reject rows), `transform` (slowly changing dimensions and a functional pipeline), and `analyze` (aggregations, window functions, and date and SQL interoperability).

> NOTE:
> In a real migration, this pipeline would run on a cloud Spark service, such as Amazon EMR, Databricks, or Google Cloud Dataproc, and read its data from cloud object storage. To keep the lab self-contained, that source environment is simulated: the jobs run on local PySpark (`local[*]`) and read CSV files from a local `data` folder in place of cloud storage. Apart from where the data is read from, which becomes a Snowflake stage either way, the migration steps are the same.

You can work through it in three stages:

1. **Migrate with Snowflake CoCo.** The `spark-migration` agent in [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) assesses the workload and produces a readiness report. It then rewrites the code for [Snowpark Connect for Apache Spark™](https://docs.snowflake.com/en/developer-guide/snowpark-connect/snowpark-connect-overview), which runs your existing PySpark DataFrame code on the Snowflake engine, and optionally validates the result. It moves the file reads and writes to a Snowflake stage and tables, and leaves you one decision: which stage and schema to use.
2. **Run it as a pipeline.** The skill packages the three jobs as a [Code Bundle](https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles) that runs on a warehouse. You chain them into a task graph on the [Pipeline Builder](https://docs.snowflake.com/en/user-guide/pipeline-builder/pipeline-builder-overview) canvas and watch it run in Snowsight. The result has no cluster, and it retries from the failed stage and can run on a schedule. If you prefer a notebook, the migrated orchestrator notebook runs the same jobs in Snowflake too.
3. **Make the data AI-ready.** The pipeline writes its results as Snowflake tables. You protect them with masking and row access policies, and describe them in a semantic view. Then you ask questions in plain language with Cortex Analyst, and classify and summarize transactions with Cortex AI Functions in SQL. The same policies apply to every query.

```console
  Migrated code                               Snowflake
  ─────────────                               ──────────────────────────────────────────────
  tasty_bytes_code_bundle/ ─ deploy ─►  FINANCE_PIPELINE (Code Bundle)
    jobs/*.py, lab_entrypoint.py              │
                                              ▼
                                        T_INGEST_GRAPH (Pipeline Builder), watched in Snowsight
                                        T_INGEST ─► T_TRANSFORM ─► T_ANALYZE
                                          each: EXECUTE CODE BUNDLE FINANCE_PIPELINE
                                                ENTRYPOINT = 'lab_entrypoint.py' ARGUMENTS = ('<stage>')
                                              │ reads LAB_STAGE, runs on LAB_WH
                                              ▼
  notebooks/00_orchestrator (optional) ─►  TASTY_BYTES_* tables ──► policies, Cortex Analyst, AI Functions
```

By the end, the same PySpark logic that ran on a Spark cluster feeds governed tables that SQL users, analysts, and AI tools can use directly, with no change to the code.

> NOTE:
> This guide uses the default **Snowpark Connect** path of [the spark-migration agent](https://docs.snowflake.com/en/migrations/sma-docs/migrating-with-cortex-code/README), which keeps the PySpark API (`withColumn`, `groupBy`, `spark.sql`). The skill also has an opt-in Snowpark API path that rewrites code to `snowflake.snowpark` snake_case calls. That path is not covered here. The prompts, issue codes, and output in this guide come from a run of the skill in December 2026 and may differ in newer versions. The skill's own output from that run is in `lab-files/migrated_code/` for comparison.

> TIP:
> You can follow this quickstart with Snowflake CoCo itself. Point it at this guide and it can run most of the steps for you, pausing where the skill asks for your input.

### Prerequisites

- Basic familiarity with PySpark DataFrames and Jupyter notebooks
- A Snowflake account where you can create a database, schema, warehouse, stage, Code Bundle, and tasks
- [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) installed and connected to that account

### What You'll Learn

- How to assess and migrate a PySpark workload with the `spark-migration` skill in Snowflake CoCo
- How to package migrated jobs as a Code Bundle
- How to orchestrate them in Snowflake with a task graph built in Pipeline Builder
- How to add a semantic view over the pipeline's tables
- How to get value out of the data with Cortex Analyst and Cortex AI Functions

### What You'll Need

- A [Snowflake account](https://signup.snowflake.com/?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_cta=developer-guides) with access to Snowflake Notebooks in Workspaces
- The [lab files](https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets/lab-files.zip) for this guide, downloaded and unzipped
- The [Snowflake CLI](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) with a connection to that account, used by the skill to deploy the bundle

### What You'll Build

- A migrated PySpark pipeline running on Snowflake as a Code Bundle in a task graph
- Governed, AI-ready tables with a semantic view, queried with Cortex Analyst and Cortex AI Functions

<!-- ------------------------ -->
## Get the Lab Files

Download [`lab-files.zip`](https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets/lab-files.zip) and unzip it. Work from the `lab-files` folder it creates:

```bash
curl -LO https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets/lab-files.zip
unzip lab-files.zip
cd lab-files
```

The most-used files are also in the guide's [assets folder](https://github.com/Snowflake-Labs/sfquickstarts/tree/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets) for viewing in the browser: `setup.sql`, the two CSV files, `pipeline.yml`, the migrated orchestrator notebook (as `orchestrator-migrated.ipynb`), and `turn-your-apache-spark-workloads-into-ai-ready-data-products.ipynb`. Use the zip for the lab itself, because the skill and the jobs rely on its folder layout.


The folder contains everything the lab needs:

| Path | Purpose |
|------|---------|
| `data/accounts.csv` | 50 synthetic accounts |
| `data/transactions.csv` | 300 synthetic transactions from January 2023 to June 2024 |
| `setup.sql` | Creates the warehouse, database, schema, and stage |
| `source_code/` | The PySpark workload you will migrate: `notebooks/00_orchestrator.ipynb` and `jobs/ingest.py`, `jobs/transform.py`, and `jobs/analyze.py` |
| `migrated_code/` | The skill's output from the run this guide was written with, to compare with your own run or to skip ahead: `jobs/`, `notebooks/`, the readiness report in `Reports/`, and the packaged Code Bundle in `tasty_bytes_code_bundle/`. The bundle also holds `lab_entrypoint.py`, the one file this lab adds |
| `pipeline/` | The Pipeline Builder project you build in this guide, as a DCM project folder: `manifest.yml` and `sources/definitions/pipeline.yml` |
| `turn-your-apache-spark-workloads-into-ai-ready-data-products.ipynb` | One notebook that runs every Snowflake step of this guide with SQL: the bundle deploy, the Pipeline Builder project, the pipeline run, and the governance and AI steps, without Snowflake CoCo or the canvas |

Do not edit the files in `source_code/`. They are the "before" state and must stay pure PySpark so the skill has something to migrate.

<!-- ------------------------ -->
## Set Up Snowflake

You work in two places: a workspace in Snowsight, where you run SQL and notebooks, and Snowflake CoCo on your computer, where the migration runs next to the lab files.

### Workspace Setup

In the simulated source environment, the original jobs read CSV files from the local `lab-files/data` folder, which stands in for the cloud storage a Spark cluster would read. A Snowflake workload cannot read either one, so you first create a stage to hold the same files.

#### Create a Workspace

You run this lab's SQL and notebooks in [Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces), the editor in Snowsight.

1. In Snowsight, go to **Projects** > **Workspaces**.
2. Use **My Workspace**, or select **+ Add New** in the **Workspaces** menu to create a workspace for this lab.
3. Select **+ Add New** > **SQL File** to create a SQL file, and paste in the contents of `setup.sql` from your unzipped `lab-files` folder.

> TIP:
> If you keep the lab files in your own Git repository, you can connect it to a workspace instead, so every file opens directly in Snowflake. An administrator creates an API integration that allows the repository's URL (`CREATE API INTEGRATION ... API_PROVIDER = git_https_api`), and you then select **From Git repository** in the **Workspaces** menu. See [Integrate workspaces with a Git repository](https://docs.snowflake.com/en/user-guide/ui-snowsight/workspaces-git). You still need the files on your computer, because Snowflake CoCo runs the migration on local files.

#### Create the Objects

In the SQL file with `setup.sql`, select a role that can create a warehouse and a database, such as `ACCOUNTADMIN`, then run the whole file. It creates:

- `LAB_WH`, an X-Small warehouse
- `DEMO_DB.FINANCE`, a database and schema
- `DEMO_DB.FINANCE.LAB_STAGE`, an internal stage

#### Upload the Data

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

#### Set Up Notebook Compute (Optional)

You need this only if you run a notebook in Snowflake: the end-to-end notebook in the lab files, or the migrated orchestrator notebook. The main path of this guide, the Code Bundle and the task graph, runs on `LAB_WH` and does not use it.

[Notebooks in Workspaces](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces/notebooks-in-workspaces-compute-setup) run on a compute pool, through a notebook service that you create the first time you connect a notebook. Accounts include a default pool, `SYSTEM_COMPUTE_POOL_CPU`. Check that your role can see it:

```sql
SHOW COMPUTE POOLS;
```

If `SYSTEM_COMPUTE_POOL_CPU` is listed, there is nothing to create. If not, run one of these as `ACCOUNTADMIN`. The first gives your role access to the default pool; the second creates a small pool for the lab. Both are also at the end of `setup.sql`:

```sql
GRANT USAGE ON COMPUTE POOL SYSTEM_COMPUTE_POOL_CPU TO ROLE <your_role>;

-- or
CREATE COMPUTE POOL IF NOT EXISTS LAB_NOTEBOOK_POOL
    MIN_NODES = 1
    MAX_NODES = 1
    INSTANCE_FAMILY = CPU_X64_XS
    AUTO_SUSPEND_SECS = 600
    COMMENT = 'Notebook compute for the Spark migration quickstart';
GRANT USAGE ON COMPUTE POOL LAB_NOTEBOOK_POOL TO ROLE <your_role>;
```

When you open a notebook, select **Connect** in its toolbar and create a notebook service on that pool. Choose a short idle timeout, such as 60 minutes, so the service suspends soon after you finish; it bills while it runs. The notebook's SQL still runs on `LAB_WH`.

### Snowflake CoCo Setup

The migration runs in Snowflake CoCo, because the source code is on your computer, as it would be in a Git repository or on an engineer's machine in a real migration.

1. Install Snowflake CoCo Desktop or the Snowflake CoCo CLI. See [Snowflake CoCo](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code).
2. Connect it to the account you set up above. The skill deploys the Code Bundle through a [Snowflake CLI](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) connection, so check that one exists for this account with `snow connection list`.
3. Open the unzipped `lab-files` folder: in the desktop app, open it as your folder; with the CLI, start `cortex` from inside it.

The `spark-migration` skill comes with Snowflake CoCo, so there is nothing else to install. The optional validation step also needs PySpark and Java on your computer.

<!-- ------------------------ -->
## Execute the Migration

Everything in this section runs in Snowflake CoCo on your computer: you review the source, assess and migrate it, configure the run, and deploy the result to Snowflake as a Code Bundle. The rest of the guide happens in Snowsight.

### Review the Source Code

The original code stands in for a workload on a cloud Spark service. To simulate that environment, each job builds a local session with `SparkSession.builder...master("local[*]")` in its `__main__` block, reads CSV files from the local `data` folder, and writes its results to a local `output` folder, both in place of cloud storage. All three need to change for Snowflake, and you will see exactly how in the migration step. Each job runs one or two demonstrations, one function each:

| File | Functions | Patterns |
|------|-----------|----------|
| `notebooks/00_orchestrator.ipynb` | | Runs the three jobs in order as Python processes, then queries the data |
| `jobs/ingest.py` | `run_data_ingestion` | `StructType` schemas, casting, null handling, reject rows, temp views |
| `jobs/transform.py` | `run_scd_patterns`, `run_functional_pipeline` | SHA-256 change detection, Type I and Type II updates, `cache()`, `DataFrame.transform`, closures, dynamic `when` chains |
| `jobs/analyze.py` | `run_aggregations`, `run_date_utilities_sql` | `groupBy`, `pivot`, `rollup`, window functions, `lag` and `lead`, date functions, a Python UDF, `createOrReplaceTempView`, `spark.sql`, `SHOW VIEWS` |

Like a production pipeline, each stage writes its results and the next stage reads them, so the jobs run in order. The files land in `lab-files/output/`, a Parquet and CSV file layout like a data lake:

| Path | Written by | Format | Contents |
|------|------------|--------|----------|
| `clean/accounts/`, `clean/transactions/` | `ingest` | Parquet | Typed, cleaned accounts with a credit tier, and the transactions. `transform` and `analyze` read these instead of the raw CSV files |
| `rejects/` | `ingest` | CSV | Rows that failed schema enforcement, for review |
| `dim_accounts/` | `transform` | Parquet | The account dimension after the SCD merge, with hash and audit columns |
| `fact_transactions/` | `transform` | Parquet, partitioned by `year_month` | Transactions enriched with amount bands, labels, categories, and account details |
| `reports/monthly_spend_growth/` | `analyze` | CSV | Monthly top spend-growth accounts |
| `run_log/pipeline_runs/` | `00_orchestrator.ipynb` | CSV, appended | One row per stage per run: status, elapsed time, and run time |

To see the original output, run the orchestrator locally, or the jobs on their own in order with `python jobs/ingest.py`. It needs PySpark and Java.

### Assess the Workload

An assessment will give you an idea of how compatible your existing code already is with Snowflake, and build a plan for how to migrate it successfully. The skill stops after the assessment by default so you can review it first.

#### Start the Skill

Open Snowflake CoCo in a terminal or the desktop app and enter a plain request:

```
Migrate my PySpark workload to Snowflake
```

The `spark-migration` skill takes the Snowpark Connect path by default. If you already have saved settings it asks whether to reuse them; choose to create a new configuration.

#### Answer the Prompts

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

#### Read the Report

When the assessment finishes, the skill prints the paths of two files in a folder named `Conversion-SCOS-<timestamp>/Reports/` and a short summary:

- `MigrationReadinessReport_<timestamp>.html`, a four-tab report you open in a browser: **Overview**, **Additional Discovery**, **Detailed Compatibility**, and **Migration Plan**
- `AssessmentIR.json`, the same findings in a structured form

Open the HTML report. Each file is placed in one of three categories rather than given a score:

| Category | Meaning |
|----------|---------|
| **Ready** | Runs on Snowpark Connect with little or no change |
| **Light Refactor** | A small number of targeted edits |
| **Active Refactor** | Behavior differences that need a closer look |

The report also classifies the whole workload and lists complex patterns. For this workload, expect findings like these. Exact counts depend on the run:

| EWI code | What it flags |
|----------|---------------|
| `SPRKCNTPY3200` | File reads and writes through a path variable must go through a stage or table |
| `SPRKCNTPY3500` | The local `SparkSession.builder` session must become a Snowpark Connect session |
| `SPRKCNTPY6500` | Temp views are lazy, so a DataFrame queried more than once should be cached |
| `SPRKCNTPY6100` | `coalesce()` and `repartition()` have no effect, because Snowflake manages partitioning |
| `SPRKCNTPY1000` | Informational checks that need no change |

> NOTE:
> The report may count **RDD Operations** as a high-impact pattern and place all four files in **Active Refactor**. The code uses no RDDs. The scanner treats any `.sparkContext` access as RDD usage, and each file calls `spark.sparkContext.setLogLevel("WARN")` to quiet its logs. That call does need a change, because Snowpark Connect has no `SparkContext`, but the change is to remove it: log verbosity on a Snowflake warehouse isn't set from the client. The migration removes it, and nothing else about the jobs needs an RDD rewrite.

Use the **Migration Plan** tab to see how the skill proposes to stage the work.

### Run the Migration

Back in Snowflake CoCo, the skill asks whether to continue with the full migration from this assessment. Answer **yes**. It reuses the workspace it already built and resumes at the code rewrite phase, so nothing is re-scanned.

#### What Changed

When the migration finishes, the migrated code is in `Conversion-SCOS-<timestamp>/Output/`, in the same `notebooks/` and `jobs/` layout, with one new file: `jobs/scos_runtime.py`. Compare one against its original; every edit the skill makes is annotated with a `# SCOS:` comment that names its EWI code.

**Session setup** moves into the shared `scos_runtime.py`. Each job's `__main__` block calls `start_spark()` instead of building a local session, and the `setLogLevel` call is gone:

```diff
-    spark = SparkSession.builder.appName("ingest").master("local[*]").config("spark.sql.shuffle.partitions", "4").getOrCreate()
-    spark.sparkContext.setLogLevel("WARN")
+    spark = start_spark()
+    try:
+        run(spark)
+    finally:
+        spark.stop()
```

```python
# jobs/scos_runtime.py
def start_spark():
    output_table("pipeline_runs")
    connection = os.environ.get("TASTY_BYTES_CONNECTION")
    parameters = {"connection_name": connection} if connection else None
    return snowpark_connect.init_spark_session(connection_parameters=parameters)
```

**File reads and writes** become stage reads and table writes. The local `data` and `output` folders go away, and the skill asks for neither location. It reads them from two settings instead, `TASTY_BYTES_INPUT_STAGE` and `TASTY_BYTES_OUTPUT_SCHEMA`, and refuses to run without them rather than guess:

```diff
-    accounts_df = spark.read.option("header", "true").option("inferSchema", "true").csv(os.path.join(DATA_DIR, "accounts.csv"))
+    # SCOS: [SPRKCNTPY3200-Fixed] Read typed CSV inputs from the configured stage.
+    accounts_df = (spark.read.option("header", "true")
+                   .schema("account_id STRING, customer_name STRING, account_type STRING, "
+                           "opened_date STRING, status STRING, credit_limit STRING")
+                   .csv(input_path("accounts.csv")))
```

```diff
-    accounts_enriched.write.mode("overwrite").parquet(os.path.join(OUTPUT_DIR, "clean", "accounts"))
+    # SCOS: [SPRKCNTPY3200-Fixed] Persist the stage output as a Snowflake table.
+    accounts_enriched.write.mode("overwrite").saveAsTable(output_table("clean_accounts"))
```

Every output becomes a table named `<schema>.TASTY_BYTES_<NAME>`, and every downstream read reads that table:

| Source output | Snowflake table |
|---------------|-----------------|
| `clean/accounts/`, `clean/transactions/` (Parquet) | `TASTY_BYTES_CLEAN_ACCOUNTS`, `TASTY_BYTES_CLEAN_TRANSACTIONS` |
| `rejects/` (CSV) | `TASTY_BYTES_REJECTS` |
| `dim_accounts/` (Parquet) | `TASTY_BYTES_DIM_ACCOUNTS` |
| `fact_transactions/` (Parquet, partitioned by `year_month`) | `TASTY_BYTES_FACT_TRANSACTIONS`, with no partitioning; Snowflake manages it |
| `reports/monthly_spend_growth/` (CSV, `coalesce(1)`) | `TASTY_BYTES_MONTHLY_SPEND_GROWTH`; the `coalesce` is removed (`SPRKCNTPY6100`) |
| `run_log/pipeline_runs/` (CSV, appended) | `TASTY_BYTES_PIPELINE_RUNS`, appended |

**Temp views** are lazy on Snowpark Connect, so the skill caches each DataFrame before it is registered as a view that is queried more than once:

```diff
+    # SCOS: [SPRKCNTPY6500-Fixed] tempview_multiuse_cache_rewrite: temp views are lazy in SCOS; cache() the source DataFrame ...
+    accounts_enriched.cache()
     accounts_enriched.createOrReplaceTempView("stg_accounts")
```

**Rejected rows** stay on the rejects path. The ingest job deliberately sends a record with an invalid date and amount, so the skill turns off ANSI mode for that job only, which makes the bad casts return null instead of failing:

```python
def run(spark):
    # This lab intentionally sends invalid values to the rejects table.
    previous_ansi = spark.conf.get("spark.sql.ansi.enabled")
    spark.conf.set("spark.sql.ansi.enabled", "false")
    try:
        run_data_ingestion(spark)
    finally:
        spark.conf.set("spark.sql.ansi.enabled", previous_ansi)
```

**The orchestrator** no longer starts the jobs as separate local processes. It imports them and runs `ingest` → `transform` → `analyze` in one Snowpark Connect session, then appends the run to `TASTY_BYTES_PIPELINE_RUNS` and checks the output tables.

Notice what did not change: the `pyspark` imports, `withColumn`, `groupBy`, window functions, `pivot`, `sha2`, the UDF, and the SQL are all untouched. That is the point of Snowpark Connect.

#### Review the Issue Report

Open `Reports/Issues.csv`. Items ending in `-Fixed` were resolved by the skill. This workload has none left that need a code change from you.

### Validate the Migration (Optional)

This step is optional. When the migration finishes, the skill asks whether to validate the migrated workload end-to-end. Validation is the skill's own parity check: it runs each original entrypoint on local PySpark and its migrated twin on Snowpark Connect against generated test data, then compares the results. Doing it here, before anything is deployed, means any fixes it makes are already in the code you deploy.

> NOTE:
> Validation takes longer than the rest of this guide and uses Snowflake compute. It creates its own uniquely named test schemas and asks before tearing anything down. It also needs a local PySpark and Java installation to run the originals.

#### Accept the Offer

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

#### Read the Report

The skill groups the files into batches, validates each batch in its own git worktree, and merges the results into one validation report. For each entrypoint it reports whether the migrated output matched the original, and it lists any divergences or cases that need manual review.

Fixes to migrated code are committed to the migration's deliverable branch, separately from test-only plumbing, so `Output/` stays the code you deploy. When this guide was written, all three jobs passed validation; the orchestrator notebook is not part of it. When validation finishes, continue with the run configuration below.

### Configure the Run

The skill moved every file read and write to Snowflake, but it doesn't know which stage holds your data or which schema should hold the results. The migrated jobs read both from two settings and stop with an error if either is missing:

| Setting | Value for this lab |
|---------|--------------------|
| `TASTY_BYTES_INPUT_STAGE` | `@DEMO_DB.FINANCE.LAB_STAGE`, which holds `accounts.csv` and `transactions.csv` |
| `TASTY_BYTES_OUTPUT_SCHEMA` | `DEMO_DB.FINANCE`, where the jobs create the `TASTY_BYTES_*` tables |

Use a schema dedicated to the lab: the jobs overwrite their tables on every run.

You set these values where the code runs, so the migrated code itself stays as the skill wrote it:

- **In the Code Bundle**, the lab adds one file, `lab_entrypoint.py`. It sets the two values as defaults, then runs the stage named in its argument (`ingest`, `transform`, `analyze`, or `all`) with the skill's own `start_spark()` and `run()` functions. The tasks in the next sections call it.
- **In the orchestrator notebook**, a first cell sets the same two values. See [Run from the Notebook (Optional)](#run-from-the-notebook-optional).

Here is the launcher. Copy it from `lab-files/migrated_code/tasty_bytes_code_bundle/lab_entrypoint.py` in the next section:

```python
os.environ.setdefault("TASTY_BYTES_INPUT_STAGE", "@DEMO_DB.FINANCE.LAB_STAGE")
os.environ.setdefault("TASTY_BYTES_OUTPUT_SCHEMA", "DEMO_DB.FINANCE")

sys.path.insert(0, str(Path(__file__).resolve().parent / "jobs"))
import analyze, ingest, transform
from scos_runtime import start_spark

STAGES = {"ingest": (ingest,), "transform": (transform,), "analyze": (analyze,), "all": (ingest, transform, analyze)}

def main(argv):
    stage = argv[0] if argv else "all"
    spark = start_spark()
    try:
        for job in STAGES[stage]:
            job.run(spark)
    finally:
        spark.stop()
```

Because it uses `setdefault`, you can point the jobs at other objects by setting either variable before they run.

### Deploy the Pipeline Bundle

The jobs go into one [Code Bundle](https://docs.snowflake.com/en/developer-guide/code-bundles/code-bundles), a versioned object that runs code non-interactively on a warehouse and records every run. Each task in the pipeline runs one stage from it.

> NOTE:
> Code Bundles are in preview and must be enabled for your account. Check before you start: `SHOW CODE BUNDLES;` returns an empty result when the feature is enabled and a syntax error when it is not.

#### Package the Bundle

In Snowflake CoCo, ask:

```
Deploy the migrated project to Snowflake as a code bundle named FINANCE_PIPELINE in DEMO_DB.FINANCE, using stage CODE_STAGE and warehouse compute
```

The skill detects that `Output/` is a migrated Snowpark Connect project and takes its route for migrated projects: a `custom` bundle on a warehouse. It packages a `tasty_bytes_code_bundle/` folder next to `Output/`:

| File | Purpose |
|------|---------|
| `jobs/*.py` | The three migrated jobs and `scos_runtime.py`, copied unchanged |
| `run_bundle.py` | The skill's launcher: runs all three stages in one session |
| `code_bundle.yml` | Warehouse compute, Python 3.11, and Snowflake's shared PyPI repository |
| `requirements-bundle.txt` | `snowpark-connect`, which the bundle runtime does not provide on its own |

```yaml
bundle:
  type: custom
  compute_type: warehouse
  language: python
  compute_options:
    runtime_version: "3.11"
  artifact_repositories:
    - snowflake.snowpark.pypi_shared_repository
  properties:
    requirements_file: requirements-bundle.txt
```

#### Add the Lab Launcher and One Fix

Before you approve the upload, make two changes in your `tasty_bytes_code_bundle/` folder:

1. Copy `lab-files/migrated_code/tasty_bytes_code_bundle/lab_entrypoint.py` into it, next to `run_bundle.py`. It is the only file the lab adds to the skill's output.
2. In `jobs/ingest.py`, in the `null_summary` function, wrap the row count in `int()`:

   ```diff
   -        total = df.count()
   +        total = int(df.count())
   ```

   Inside a Code Bundle, `count()` returns a NumPy integer rather than a Python `int`. The null percentage computed from it is then a NumPy float, and `spark.createDataFrame` fails with `[CANNOT_INFER_TYPE_FOR_FIELD] Unable to infer the type of the field null_pct`. The skill's validation runs the client on your computer, where `count()` returns a Python `int`, so it does not catch this. Make the same change in `Output/jobs/ingest.py` if you plan to run the orchestrator notebook. The copies in `lab-files/migrated_code/` already have it.

#### Upload and Create

The skill asks before each change. Approve creating `@DEMO_DB.FINANCE.CODE_STAGE`, uploading the bundle folder, and `CREATE CODE BUNDLE`. Confirm the bundle exists:

```sql
SHOW CODE BUNDLES IN SCHEMA DEMO_DB.FINANCE;
```

To deploy without the skill, upload the folder's files to `@DEMO_DB.FINANCE.CODE_STAGE/finance_pipeline/` and run `CREATE OR REPLACE CODE BUNDLE DEMO_DB.FINANCE.FINANCE_PIPELINE FROM '@DEMO_DB.FINANCE.CODE_STAGE/finance_pipeline/';`. The end-to-end notebook does exactly that.

#### Run One Stage

Before building the graph, run the ingest stage on its own to confirm the bundle works:

```sql
USE WAREHOUSE LAB_WH;
USE SCHEMA DEMO_DB.FINANCE;

EXECUTE CODE BUNDLE DEMO_DB.FINANCE.FINANCE_PIPELINE
    ENTRYPOINT = 'lab_entrypoint.py'
    ARGUMENTS = ('ingest');
```

A successful run returns `NULL`; an error returns the job's traceback. What the job printed, its row counts, rejected row, and null profile, is in **Transformation** > **Code Bundles** > `FINANCE_PIPELINE` > **Run history**. The job creates `TASTY_BYTES_CLEAN_ACCOUNTS`, `TASTY_BYTES_CLEAN_TRANSACTIONS`, and `TASTY_BYTES_REJECTS`. To run all three stages in one call, use `ARGUMENTS = ('all')`.

<!-- ------------------------ -->
## Build the Pipeline

The original orchestrator ran the three jobs in a fixed order and stopped at the first failure. A [task graph](https://docs.snowflake.com/en/user-guide/task-graph-object) does the same thing natively: each task waits for the one before it, and a failure stops everything downstream. Instead of writing `CREATE TASK` statements, you build the graph visually in [Pipeline Builder](https://docs.snowflake.com/en/user-guide/pipeline-builder/pipeline-builder-overview), the canvas in Workspaces for orchestrating notebooks, Python files, SQL, and dbt projects.

Pipeline Builder saves the pipeline as a project folder with a `pipeline.yml` definition file, and deploys it as a [DCM project](https://docs.snowflake.com/en/user-guide/dcm-projects/dcm-projects-overview), so every change is shown to you before it reaches your account. Here its tasks run the `FINANCE_PIPELINE` bundle you deployed.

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
   | **Entrypoint** | `lab_entrypoint.py` |
   | **Arguments** | `ingest` |

   If the drawer has no field for arguments, add them in the YAML view described below.

3. On the **Specification** tab, give the task the same settings as the bundle's `code_bundle.yml`. Pipeline Builder can't read that file from a bundle created outside the project, so a task without its own specification shows **Missing specification for this task**:

   | Setting | Value |
   |---------|-------|
   | **Bundle type** | Custom |
   | **Compute type** | Warehouse |
   | **Language** | Python |
   | **Runtime version** | `3.11` |
   | **Artifact repository** | `snowflake.snowpark.pypi_shared_repository` |
   | **Requirements file** | `requirements-bundle.txt` |

   If the tab's fields differ, add the `specification` block from the YAML below instead. The task then runs the bundle with warehouse compute and `snowpark-connect` installed.

### Chain the Other Tasks

1. Hover over the `T_INGEST` card and select **+** on its outgoing connector. The new task uses the same bundle; check that its **Specification** tab has the same settings.
2. Name it `DEMO_DB.FINANCE.T_TRANSFORM`, with **Entrypoint** `lab_entrypoint.py` and **Arguments** `transform`.
3. Do the same from the `T_TRANSFORM` card for `DEMO_DB.FINANCE.T_ANALYZE`, with **Arguments** `analyze`.

When you connect the first two tasks, Pipeline Builder creates a task graph that holds them, with `T_INGEST` as its root. It doesn't ask first.

### Set the Graph Defaults

1. On the canvas toolbar, select **Objects**, select **Task graphs**, and then select the graph.
2. Set its **Name** to `DEMO_DB.FINANCE.T_INGEST_GRAPH`.
3. Leave **Schedule** at **None** and **Desired state** at **Suspended**. You will run the graph on demand.
4. Under **Task defaults**, set **Warehouse** to `LAB_WH`. All three tasks inherit it.

Turn on **YAML** in the drawer to see what you built. It matches `lab-files/pipeline/sources/definitions/pipeline.yml`:

```yaml
definitions:
  - resource: task_graph_object
    name: DEMO_DB.FINANCE.T_INGEST_GRAPH
    roots:
      - DEMO_DB.FINANCE.T_INGEST
    comment: Tasty Bytes Consulting pipeline - runs the migrated ingest, transform, and analyze stages in order
    task_defaults:
      warehouse: LAB_WH

  - resource: task
    name: DEMO_DB.FINANCE.T_INGEST
    definition:
      type: code_bundle
      name: DEMO_DB.FINANCE.FINANCE_PIPELINE
      entrypoint: lab_entrypoint.py
      arguments:
        - ingest
      specification:
        bundle:
          type: custom
          compute_type: warehouse
          language: python
          compute_options:
            runtime_version: '3.11'
          artifact_repositories:
            - snowflake.snowpark.pypi_shared_repository
          properties:
            requirements_file: requirements-bundle.txt

  - resource: task
    name: DEMO_DB.FINANCE.T_TRANSFORM
    predecessors:
      - DEMO_DB.FINANCE.T_INGEST
    definition:
      type: code_bundle
      name: DEMO_DB.FINANCE.FINANCE_PIPELINE
      entrypoint: lab_entrypoint.py
      arguments:
        - transform
      specification:
        bundle:
          type: custom
          compute_type: warehouse
          language: python
          compute_options:
            runtime_version: '3.11'
          artifact_repositories:
            - snowflake.snowpark.pypi_shared_repository
          properties:
            requirements_file: requirements-bundle.txt
```

`T_ANALYZE` follows the same pattern. To skip the canvas steps, paste the contents of the lab file into your project's `pipeline.yml`; the canvas redraws from the file. You can also ask Snowflake CoCo to build or change the pipeline with its `/pipeline-builder` skill.

Pipeline Builder is not required: the same graph can be created with SQL, which is what the end-to-end notebook does when DCM projects are unavailable. The canvas adds a visual editor, a plan you review before every deploy, and a deployment history:

```sql
CREATE OR REPLACE TASK DEMO_DB.FINANCE.T_INGEST
AS EXECUTE CODE BUNDLE DEMO_DB.FINANCE.FINANCE_PIPELINE ENTRYPOINT = 'lab_entrypoint.py' ARGUMENTS = ('ingest');

CREATE OR REPLACE TASK DEMO_DB.FINANCE.T_TRANSFORM AFTER DEMO_DB.FINANCE.T_INGEST
AS EXECUTE CODE BUNDLE DEMO_DB.FINANCE.FINANCE_PIPELINE ENTRYPOINT = 'lab_entrypoint.py' ARGUMENTS = ('transform');

CREATE OR REPLACE TASK DEMO_DB.FINANCE.T_ANALYZE AFTER DEMO_DB.FINANCE.T_TRANSFORM
AS EXECUTE CODE BUNDLE DEMO_DB.FINANCE.FINANCE_PIPELINE ENTRYPOINT = 'lab_entrypoint.py' ARGUMENTS = ('analyze');

CREATE OR REPLACE TASK GRAPH DEMO_DB.FINANCE.T_INGEST_GRAPH
    ROOTS = ( DEMO_DB.FINANCE.T_INGEST )
    TASK_DEFAULTS ( WAREHOUSE = LAB_WH );
ALTER TASK GRAPH DEMO_DB.FINANCE.T_INGEST_GRAPH COMMIT;
```

### Deploy the Pipeline

1. Select **Deploy** in the upper-right corner of the canvas. If you don't see it, collapse the workspace's bottom pane.
2. The first time, Pipeline Builder asks to create the DCM project object. Confirm.
3. In the **Review planned changes** dialog, check that the plan creates the three tasks and the `T_INGEST_GRAPH` task graph, and nothing else. The Code Bundle is not in the plan, because you created it outside the project.
4. Select **Deploy**.

When the deployment finishes, the **Deployed Project** button appears next to **Deploy**. Confirm the graph from SQL:

```sql
SHOW TASK GRAPHS IN SCHEMA DEMO_DB.FINANCE;
```

The pipeline is ready to run.

<!-- ------------------------ -->
## Run the Pipeline

Start the graph from your SQL file:

```sql
EXECUTE TASK GRAPH DEMO_DB.FINANCE.T_INGEST_GRAPH;
```

You can also start it in Snowsight: go to **Transformation** » **Tasks**, select the **Task Graphs** tab, and choose **Run** from the graph's **…** menu. Each task runs one stage from the bundle in its own Snowpark Connect session, so expect a few minutes in total.

### Watch It Run

Snowsight shows the graph and each run ([View tasks and task graphs in Snowsight](https://docs.snowflake.com/en/user-guide/ui-snowsight-tasks)):

1. Go to **Catalog** » **Database Explorer**, open `DEMO_DB` > `FINANCE` > **Tasks**, and select `T_INGEST`.
2. Select the **Graph** tab to see `T_INGEST` → `T_TRANSFORM` → `T_ANALYZE`. Select a task to see its warehouse, predecessors, and owner.
3. Select the **Run History** tab, then **Task Graph**, and open the current run. Each task shows its state, start time, and duration, and a failed task shows its error.

**Transformation** » **Tasks** > **Task Graphs** lists every graph with its recent runs and a duration trend. Account-level history there can lag behind the run; the task's own page in the Database Explorer is the most current. Run history is kept for 7 days, and viewing it at the account level needs the `SNOWFLAKE.USAGE_VIEWER` and `SNOWFLAKE.OBJECT_VIEWER` database roles.

You can also follow the run in SQL:

```sql
SELECT name, state, query_start_time, completed_time, error_message
FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY(
    SCHEDULED_TIME_RANGE_START => DATEADD('hour', -1, CURRENT_TIMESTAMP()),
    RESULT_LIMIT => 100))
WHERE database_name = 'DEMO_DB' AND schema_name = 'FINANCE'
ORDER BY scheduled_time DESC;
```

If a stage fails, the graph stops there, the same as the original orchestrator. Fix the job, redeploy the bundle, then rerun from the failed stage without repeating the ones that passed, with **Retry** on the run's page or in SQL. A retry works only while the graph itself is unchanged since that run:

```sql
EXECUTE TASK GRAPH DEMO_DB.FINANCE.T_INGEST_GRAPH RETRY LAST;
```

### Check the Results

Every bundle run is also recorded with what the job printed. In Snowsight, go to **Transformation** > **Code Bundles** > `FINANCE_PIPELINE` > **Run history**, and open a run. To get the original output to compare with, run the PySpark source pipeline locally (the source orchestrator, or `python jobs/ingest.py` and then the other jobs from `source_code/`), and compare its `output/` files with the tables. Check these in particular:

| Job | What to compare |
|-----|-----------------|
| `ingest` | Row counts after schema enforcement, the reject-row count, and the null profile; `TASTY_BYTES_CLEAN_ACCOUNTS` has 50 rows, `TASTY_BYTES_CLEAN_TRANSACTIONS` 300, and `TASTY_BYTES_REJECTS` 1 |
| `transform` | Counts of new, changed, and unchanged records from the SHA-256 comparison; `TASTY_BYTES_DIM_ACCOUNTS` has 6 rows and `TASTY_BYTES_FACT_TRANSACTIONS` 300 |
| `analyze` | The `groupBy` totals, pivot table, running totals, `rank` and `lag` columns, and the `monthly_growth` formatting; `TASTY_BYTES_MONTHLY_SPEND_GROWTH` has 42 rows |

A few behaviors can legitimately differ from open source Spark: `spark.sql.shuffle.partitions` has no effect, so output that depended on partition count or row order without an `orderBy` can differ, `SHOW VIEWS` returns Snowflake column names, and `current_timestamp()` returns a `TIMESTAMP_LTZ` value. The `days_since_txn` columns count from today, so they grow every day you run.

### Schedule It

To run the pipeline every night instead of on demand, open the graph's settings on the Pipeline Builder canvas (**Objects** > **Task graphs**). Set **Schedule** to **Cron** with `0 2 * * *` and your time zone, set **Desired state** to **Resumed**, and deploy again. The plan shows only the graph changing.

Set **Desired state** back to **Suspended** and deploy when you finish testing, because a resumed graph runs on its schedule and uses credits. Each run recreates the tables, which removes any policies attached to them; see [Govern the Data](#govern-the-data).

<!-- ------------------------ -->
## Run from the Notebook (Optional)

The migrated orchestrator notebook is the other way to run the pipeline in Snowflake. It runs the three jobs in one Snowpark Connect session inside the notebook, appends the run to `TASTY_BYTES_PIPELINE_RUNS`, and shows its output checks: row counts for every table, the rejected row, the account dimension, a sample of the fact table, the top spenders, and the spend-growth report. The task graph is better for scheduled, production runs; the notebook is useful when you want to watch the results interactively.

Both write the same tables, so use one or the other for a given run.

1. In your workspace, select **+ Add New** > **Upload Folder**, and upload your migrated `Output/` folder (or `lab-files/migrated_code/`). The notebook expects `jobs/` and `notebooks/` side by side.
2. Open `notebooks/00_orchestrator.ipynb`, select **Connect**, and create or choose a notebook service on the compute pool from [Set Up Notebook Compute (Optional)](#set-up-notebook-compute-optional).
3. Add a cell at the top that installs Snowpark Connect, which the notebook runtime doesn't include, and sets the two run settings:

   ```python
   %pip install -q snowpark-connect

   import os
   os.environ.setdefault("TASTY_BYTES_INPUT_STAGE", "@DEMO_DB.FINANCE.LAB_STAGE")
   os.environ.setdefault("TASTY_BYTES_OUTPUT_SCHEMA", "DEMO_DB.FINANCE")
   ```

   The copy in `lab-files/migrated_code/notebooks/` already has the configuration cell; add only the `%pip` line.

4. Select **Run all**.

If the notebook stops with `Set TASTY_BYTES_CODE_DIR to the migrated Output directory`, it can't find `jobs/` from its working folder. Set `os.environ["TASTY_BYTES_CODE_DIR"]` to the folder that holds `jobs/` and `notebooks/` in the same cell.

<!-- ------------------------ -->
## Check the Data Products

In the source environment the pipeline wrote Parquet and CSV files that someone had to find, load, and secure before anyone else could use them. On Snowflake the same run wrote tables, so its results are available to SQL users, governance policies, and AI tools without anyone rerunning the pipeline or copying files.

### Confirm the Tables

Run this in your SQL file:

```sql
SELECT 'TASTY_BYTES_CLEAN_ACCOUNTS' AS table_name, COUNT(*) AS row_count FROM DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_ACCOUNTS  -- 50
UNION ALL SELECT 'TASTY_BYTES_CLEAN_TRANSACTIONS', COUNT(*) FROM DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_TRANSACTIONS            -- 300
UNION ALL SELECT 'TASTY_BYTES_REJECTS', COUNT(*) FROM DEMO_DB.FINANCE.TASTY_BYTES_REJECTS                                  -- 1
UNION ALL SELECT 'TASTY_BYTES_DIM_ACCOUNTS', COUNT(*) FROM DEMO_DB.FINANCE.TASTY_BYTES_DIM_ACCOUNTS                        -- 6
UNION ALL SELECT 'TASTY_BYTES_FACT_TRANSACTIONS', COUNT(*) FROM DEMO_DB.FINANCE.TASTY_BYTES_FACT_TRANSACTIONS              -- 300
UNION ALL SELECT 'TASTY_BYTES_MONTHLY_SPEND_GROWTH', COUNT(*) FROM DEMO_DB.FINANCE.TASTY_BYTES_MONTHLY_SPEND_GROWTH;       -- 42
```

The rejected rows are a table too, so a data steward can review them with SQL. If you ran the notebook, `TASTY_BYTES_PIPELINE_RUNS` holds one row per stage per run; the task graph keeps its run history in Snowsight instead.

`TASTY_BYTES_CLEAN_ACCOUNTS` holds the cleaned accounts, not the raw file: ingestion lowercases `account_type` and `status` and adds `credit_tier`. The next sections govern the clean account and transaction tables and build a semantic view and AI queries on them. The other tables are ready for the same treatment; `TASTY_BYTES_FACT_TRANSACTIONS` already joins transactions with their labels, categories, and account details.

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

ALTER TABLE TASTY_BYTES_CLEAN_ACCOUNTS MODIFY COLUMN customer_name
    SET MASKING POLICY MASK_CUSTOMER_NAME;

CREATE OR REPLACE ROW ACCESS POLICY ACTIVE_ACCOUNTS_ONLY
    AS (status STRING) RETURNS BOOLEAN ->
    CURRENT_ROLE() <> 'LAB_ANALYST' OR UPPER(status) = 'ACTIVE';

ALTER TABLE TASTY_BYTES_CLEAN_ACCOUNTS ADD ROW ACCESS POLICY ACTIVE_ACCOUNTS_ONLY ON (status);
```

> NOTE:
> The jobs write their tables with `saveAsTable` in overwrite mode, which recreates each table on every run, and a recreated table loses the policies attached to it. When this guide was tested, rerunning the pipeline left `TASTY_BYTES_CLEAN_ACCOUNTS` with no policies, and `LAB_ANALYST` saw every account unmasked. Run the two `ALTER TABLE` statements again after each pipeline run. In production, make applying the policies part of the pipeline, for example as a final task in the graph.

### Compare the Two Roles

Run the same query as each role:

```sql
SELECT account_id, customer_name, status FROM DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_ACCOUNTS ORDER BY account_id LIMIT 5;

USE ROLE LAB_ANALYST;
SELECT account_id, customer_name, status FROM DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_ACCOUNTS ORDER BY account_id LIMIT 5;
SELECT COUNT(*) FROM DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_ACCOUNTS;
```

As `LAB_ANALYST`, names show `*** MASKED ***` and only active accounts are returned. The policy compares `UPPER(status)`, because ingestion stores the status in lowercase. Switch back to your original role when you finish. A notebook running under `LAB_ANALYST` that calls `spark.table("DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_ACCOUNTS")` gets the same masked, filtered rows, with no change to the PySpark code.

<!-- ------------------------ -->
## Ask Questions with AI

With the data in governed tables, business users can ask questions in plain language instead of waiting for someone to write a new notebook. A [semantic view](https://docs.snowflake.com/en/user-guide/views-semantic/overview) describes the tables, their relationship, and the metrics, and Cortex Analyst uses it to answer questions.

> NOTE:
> Cortex Analyst must be available in your account's region. See the [Cortex Analyst documentation](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst) for availability.

### Create a Semantic View

```sql
CREATE OR REPLACE SEMANTIC VIEW DEMO_DB.FINANCE.FINANCE_SEMANTIC_VIEW
TABLES (
  accounts     AS DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_ACCOUNTS PRIMARY KEY (account_id)
               WITH SYNONYMS = ('customers', 'accounts'),
  transactions AS DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_TRANSACTIONS PRIMARY KEY (transaction_id)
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
FROM DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_TRANSACTIONS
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
FROM DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_TRANSACTIONS t
JOIN DEMO_DB.FINANCE.TASTY_BYTES_CLEAN_ACCOUNTS a ON t.account_id = a.account_id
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
DROP COMPUTE POOL IF EXISTS LAB_NOTEBOOK_POOL;  -- only if you created it
```

Before you drop a compute pool, suspend or drop the notebook services on it: open a notebook, select **Connected**, then **Manage service**.

`DROP DATABASE` also removes the Code Bundle, the task graph, the Pipeline Builder DCM project object, the stages, the pipeline's tables, the policies, and the semantic view, because they live in `DEMO_DB.FINANCE`. If you ran the optional validation, drop the test schemas it created when it offers to tear them down. Delete the `Conversion-SCOS-<timestamp>` output folder, and the `finance_pipeline` and uploaded `Output` folders in your workspace, if you no longer need them.

<!-- ------------------------ -->
## Conclusion And Resources

Congratulations! You assessed a PySpark workload for Snowflake, migrated it to Snowpark Connect with Snowflake CoCo, pointed it at your stage and schema, and ran it as a Code Bundle in a task graph you can watch in Snowsight, with the migrated orchestrator notebook as an interactive alternative. Then you used what Snowflake adds after the migration: governed tables and natural-language questions over the same data.

### What You Built

- A migrated PySpark pipeline running as a Code Bundle in a Pipeline Builder task graph
- Governed tables with a semantic view, queried with Cortex Analyst and Cortex AI Functions

### What You Learned

- How to assess and migrate a PySpark workload with the `spark-migration` skill
- How to run migrated jobs as a Code Bundle and orchestrate them with a task graph
- How Snowflake governance, semantic views, and Cortex AI apply to the migrated data with no code change

### Next Steps for Production

This quickstart runs the pipeline on demand. To put a migrated workload into production:

- Schedule the task graph and run it as a dedicated service user.
- Keep governance across runs: apply the policies in a final task, because each run recreates the tables.
- Deploy the bundle and the pipeline through CI/CD, with a production target in `manifest.yml`.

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
- [View tasks and task graphs in Snowsight](https://docs.snowflake.com/en/user-guide/ui-snowsight-tasks)
- [Masking policies](https://docs.snowflake.com/en/user-guide/security-column-ddm-intro)
- [Semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/overview)
- [Cortex Analyst](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-analyst)
- [Cortex AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql)
- [Snowflake CoCo documentation](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code)
- [Lab files for this guide](https://github.com/Snowflake-Labs/sfquickstarts/tree/master/site/sfguides/src/turn-your-apache-spark-workloads-into-ai-ready-data-products/assets)
