---
author: Akhil Ramasagaram
id: productionize-graph-ml-ml-jobs
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/platform, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/model-development
language: en
summary: Take a Kumo.Engine graph model to production on Snowflake with ML Jobs. Log the experiment, register the version, retrain on a schedule, and score a batch.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
---

# Productionize Graph ML Models in Snowflake with ML Jobs

## Overview

NVIDIA Kumo.Engine trains a graph neural network directly on relational tables. You don't build a feature table first. [Getting Started with NVIDIA Kumo Graph Neural Networks in Snowflake](https://www.snowflake.com/en/developers/guides/getting-started-with-nvidia-kumo-graph-neural-networks-in-snowflake/) shows that model in a notebook. This guide takes the same model to production. The fit, the retrain, and the daily batch score each run as a Snowflake ML Job on a GPU compute pool. Every run is logged to Experiment Tracking and versioned in the Model Registry.

If you already run training as Databricks Jobs with MLflow, the parts map closely. An ML Job is the job, Experiment Tracking is the run history, and the Model Registry default version is the champion you score. The difference is that the graph snapshot is rebuilt from the Snowflake tables on every run, so there is no feature pipeline to maintain.

### What You'll Learn

- How the four ML Job submit styles differ, and which one to use for a fit, a retrain, and a score
- How a Kumo.Engine fit logs an experiment run and registers a model version without moving the default
- How a daily score rebuilds the graph snapshot from fresh rows and reuses the trained weights
- How to call `mv.run_batch` on a registered Kumo model with the right `snapshot` and `prediction_time` params
- Three ways to promote a new version to production

### What You'll Build

- A training job that fits a 90-day order-count model on TPC-H and registers it
- A scheduled retrain that adds the next version next to the current one
- A batch inference job that writes predictions to a stage

### What You'll Need

- A Snowflake account with `SNOWFLAKE_SAMPLE_DATA` available (TPC-H `TPCH_SF1`)
- A GPU compute pool that can place one Container Runtime job, such as `SYSTEM_COMPUTE_POOL_GPU`
- A role that can create a database, views, a stage, experiments, and models, and use the warehouse and pool
- Python 3.12 locally with `snowflake-ml-python` 2.12.0 or later to submit jobs
- `kumo-engine[snowflake]==1.2.0` installed in the job from `SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY`. No external access integration is needed

The earlier Kumo notebook guide reads `SNOWFLAKE_SAMPLE_DATA` directly. This one creates its own objects, so it stands on its own.

## Setup

Run this once, as a role that can create a database. The job and the local submits both use these names.

```sql
CREATE DATABASE IF NOT EXISTS KUMO_DB;
CREATE SCHEMA IF NOT EXISTS KUMO_DB.ENABLEMENT;
CREATE WAREHOUSE IF NOT EXISTS KUMO_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;
CREATE STAGE IF NOT EXISTS KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS
  DIRECTORY = (ENABLE = TRUE);

USE DATABASE KUMO_DB;
USE SCHEMA ENABLEMENT;
USE WAREHOUSE KUMO_WH;

CREATE OR REPLACE VIEW KUMO_DB.ENABLEMENT.CUSTOMER AS
  SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.CUSTOMER;

CREATE OR REPLACE VIEW KUMO_DB.ENABLEMENT.ORDERS AS
  SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.ORDERS;

CREATE OR REPLACE VIEW KUMO_DB.ENABLEMENT.PART AS
  SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.PART;

-- TPC-H LINEITEM has no primary key. (L_ORDERKEY, L_LINENUMBER) is unique.
-- Kumo.Engine wants one column, so the view builds it.
CREATE OR REPLACE VIEW KUMO_DB.ENABLEMENT.LINEITEM AS
  SELECT
    L_ORDERKEY::VARCHAR || '-' || L_LINENUMBER::VARCHAR AS LINEITEM_ID,
    *
  FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.LINEITEM;
```

`KUMO_WH` only runs the SQL. The GPU pool does the fit and the score.

## Architecture

![Architecture](kumo-ml-jobs-architecture.svg)

The snapshot is rebuilt from the tables every time. That is the new data. The model does not keep a live graph.

## ML Jobs in one minute

A job runs your Python on a Container Runtime image, on a compute pool. The warehouse only answers the SQL. The pool trains and scores. Install `kumo-engine[snowflake]==1.2.0` from `SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY`.

Four ways to hand the code over, all from that overview:

- `submit_file` uploads one script. Use it the first time, while you are still editing. The first submit below registers the first version and leaves it as the default.
- `submit_directory` uploads a folder. Use it when the fit imports a local module.
- `submit_from_stage` runs a script that is already on a stage. Use it for the retrain and the batch, and for anything a task runs.
- `@remote` wraps one function and runs it as a job. A daily score is one function, and so is a fit. Use `@remote` when you want either defined next to the notebook. The score function rebuilds the snapshot, then calls `Trainer.predict`. The fit function rebuilds the snapshot, then calls `Trainer.fit`. The snapshot is the daily work. The model weights are not.

`MLJobDefinition.register` turns one of those into a named job a task can run on a cadence.

## What one fit produces

A fit submitted this way writes two things a reader can use. The experiment holds the metrics for this fit, so the next fit lands beside it and you can compare them. The registry holds the version, and with `version` left unset the new one does not become the default. You score the default. Look at the test metric on the run before you decide this version is good enough to show a customer. A successful registration is not the same thing as a strong model.

The script, saved as `tpch_batch_fit.py`:

```python
import os

import kumo.engine as kumo
from kumo.engine.integrations.snowflake import SnowflakeTracking
from kumoapi.plugin import ModelRegistryLocation

connector = kumo.SnowflakeConnector.from_spcs_env(
    warehouse=os.environ.get("KUMO_WAREHOUSE", "KUMO_WH"),
    database="KUMO_DB",
    schema_name="ENABLEMENT",
)

graph = kumo.Graph(
    tables={
        "CUSTOMER": kumo.Table.from_source_table(connector["CUSTOMER"], primary_key="C_CUSTKEY"),
        "ORDERS": kumo.Table.from_source_table(
            connector["ORDERS"], primary_key="O_ORDERKEY", time_column="O_ORDERDATE"),
        "LINEITEM": kumo.Table.from_source_table(connector["LINEITEM"], primary_key="LINEITEM_ID"),
        "PART": kumo.Table.from_source_table(connector["PART"], primary_key="P_PARTKEY"),
    },
    edges=[
        kumo.Edge(src_table="ORDERS", fkey="O_CUSTKEY", dst_table="CUSTOMER"),
        kumo.Edge(src_table="LINEITEM", fkey="L_ORDERKEY", dst_table="ORDERS"),
        kumo.Edge(src_table="LINEITEM", fkey="L_PARTKEY", dst_table="PART"),
    ],
)

query = kumo.PredictiveQuery(
    graph,
    "PREDICT COUNT(ORDERS.*, 0, 90, days) FOR EACH CUSTOMER.C_CUSTKEY "
    "WHERE COUNT(ORDERS.*, -365, 0, days) > 0",
)

settings = kumo.MLOps(
    artifact_root=(connector, "@KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS"),
    tracking=SnowflakeTracking(
        connector, experiment_name="TPCH_ORDERS_90D",
        database="KUMO_DB", schema_name="ENABLEMENT"),
    registry=ModelRegistryLocation(model_name="TPCH_ORDERS_90D"),
    on_error="raise",
)

kumo.configure(scratch_dir="/tmp/kumoai-local")
snapshot = graph.snapshot()
with kumo.mlops(settings):
    trainer = kumo.Trainer(query.suggest_model_plan(snapshot))
    trainer.fit(query.generate_training_table(snapshot), snapshot=snapshot)
```

Leave `version` unset. The registry assigns the next one and does not move the default.

The submits below need a Snowpark session. From a laptop, build one from the connection you already use for SnowSQL. In a Snowflake notebook, `get_active_session()` returns the one that is already open.

```python
from snowflake.snowpark import Session

session = Session.builder.configs({"connection_name": "my_connection"}).create()
session.use_warehouse("KUMO_WH")
session.use_database("KUMO_DB")
session.use_schema("ENABLEMENT")
```

The first submit:

```python
from snowflake.ml.jobs import submit_file

submit_file(
    "tpch_batch_fit.py",
    compute_pool="SYSTEM_COMPUTE_POOL_GPU",
    stage_name="KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS",
    pip_requirements=["kumo-engine[snowflake]==1.2.0"],
    artifact_repositories=["SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY"],
    session=session,
)
```

Use a GPU pool sized for one Container Runtime job, such as `SYSTEM_COMPUTE_POOL_GPU`.

## Retrain

Put `tpch_batch_fit.py` on the stage and submit it again. Keep the experiment name and `model_name`. The next fit is a second run. The registry mints `V2` and leaves `V1` as the default, so you can compare them before anything in production changes.

```python
from snowflake.ml.jobs import MLJobDefinition, submit_from_stage

session.sql(
    "PUT file://tpch_batch_fit.py @KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS/jobs/ AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
).collect()

submit_from_stage(
    "@KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS/jobs/",
    "SYSTEM_COMPUTE_POOL_GPU",
    entrypoint="tpch_batch_fit.py",
    stage_name="KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS",
    pip_requirements=["kumo-engine[snowflake]==1.2.0"],
    artifact_repositories=["SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY"],
    session=session,
)
```

To run that on a cadence, register the staged script as a job definition and call it from a task. `create_or_replace=True` replaces a definition of the same name.

```python
definition = MLJobDefinition.register(
    source="@KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS/jobs/",
    entrypoint="tpch_batch_fit.py",
    compute_pool="SYSTEM_COMPUTE_POOL_GPU",
    stage_name="KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS",
    database_name="KUMO_DB",
    schema_name="ENABLEMENT",
    job_name="TPCH_ORDERS_RETRAIN",
    pip_requirements=["kumo-engine[snowflake]==1.2.0"],
    artifact_repositories=["SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY"],
    create_or_replace=True,
    session=session,
)
```

`MLJobDefinition.to_sql()` returns the statement a task should run. It calls `SYSTEM$EXECUTE_ML_JOB` with the definition id, the pool, and the spec the register step just wrote. Do not hand-write an `EXECUTE JOB SERVICE` spec. Print `to_sql()`, then paste that statement into the task.

```python
print(definition.to_sql())
```

```sql
CREATE OR REPLACE TASK KUMO_DB.ENABLEMENT.TPCH_ORDERS_RETRAIN_WEEKLY
  WAREHOUSE = KUMO_WH
  SCHEDULE = 'USING CRON 0 4 * * 1 America/Los_Angeles'
AS
  CALL SYSTEM$EXECUTE_ML_JOB(
    'KUMO_DB.ENABLEMENT.TPCH_ORDERS_RETRAIN',
    'SYSTEM_COMPUTE_POOL_GPU',
    '<spec options JSON from definition.to_sql()>',
    '<job options JSON from definition.to_sql()>'
  );

ALTER TASK KUMO_DB.ENABLEMENT.TPCH_ORDERS_RETRAIN_WEEKLY RESUME;
```

A new task is suspended until you resume it. The cron is Monday 4am Pacific. Use the JSON from `to_sql()` for the two string arguments. Those objects include the stage path register just uploaded, so copying them from an older run points the task at a payload that is no longer there.

## Batch prediction

Score the default version on the compute pool. A logged Kumo model runs in Snowpark Container Services, not on a warehouse. The call is [Snowflake ML batch inference](https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/batch-inference-jobs). NVIDIA documents the same path for a registered Engine model in [Score in Batch](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/operate-models/score). Their production setup, including when they prefer an ML Job that calls `Trainer.predict` instead, is [Deploy Production Jobs on Snowflake](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/deploy-a-model/production-on-snowflake).

The snapshot is what changes every day, not the model. Train once. Each morning the job reads the tables again, including yesterday, and calls `graph.snapshot()`. `snapshot()` reuses an index only when every table's `data_version` is unchanged, so a new day of rows is a new snapshot. The weights stay. You pass the new snapshot and today's anchor into the score.

`GraphSnapshot.export` copies that index to a connector path and returns the location. The returned string is `<path>/<graph key>/<first 16 of the data version>`. `kumo_snapshot.json` is in that directory. The generation folder underneath it is the index, not the path you pass to `run_batch`.

```python
from kumo.engine.trainer.output_config import SnapshotOutputConfig

location = snapshot.export(SnapshotOutputConfig(
    connector=connector,
    path="@KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS/snapshots",
))
```

Use `location` as the `snapshot` param below. It looks like `@KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS/snapshots/<graph>/<snapshot>`.

The registered `predict` takes one input column, `ENTITY`. The rest are signature params, passed through `InputSpec`:

| Param | When |
| --- | --- |
| `snapshot` | Stage URI of the snapshot to score. Without it, the version uses the snapshot stored at fit. |
| `prediction_time` | Naive UTC timestamp for a query with a time window. A `TIMESTAMP` column on the input is the other way. |
| `binary_classification_threshold` | Binary and multilabel only. Omit it for a count or regression. |
| `num_classes_to_return` | Multilabel, multiclass, ranking, and link prediction only. A count query rejects it. |

`X` is the entity keys. `function_name` is an argument of `run_batch`, not a field of a job spec. Scores land under `<stage_location>/<job_name>/` as Parquet, with `_SUCCESS` when the child job finishes. The caller job can report done before that child does, so look for the file.

```python
from snowflake.ml.model.batch_inference import InputSpec, OutputSpec
from snowflake.ml.registry import Registry

reg = Registry(session=session, database_name="KUMO_DB", schema_name="ENABLEMENT")
mv = reg.get_model("TPCH_ORDERS_90D").default
population = session.sql(
    "SELECT C_CUSTKEY::VARCHAR AS ENTITY FROM KUMO_DB.ENABLEMENT.CUSTOMER LIMIT 20"
)

mv.run_batch(
    X=population,
    compute_pool="SYSTEM_COMPUTE_POOL_GPU",
    output_spec=OutputSpec(
        stage_location="@KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS/score_out/",
    ),
    input_spec=InputSpec(params={
        "snapshot": location,
        "prediction_time": "1998-05-04T00:00:00",
    }),
    function_name="PREDICT",
)
```

This form scored the TPC-H count model: entity keys only, `snapshot` and `prediction_time` as params, `function_name="PREDICT"`. The child inference job wrote one Parquet of `ENTITY` and `TARGET_PRED`, plus `_SUCCESS`. `function_name` was passed, not left to a default. On TPC-H a labeled check anchors at 1998-05-04. Orders end on 1998-08-02, so an anchor on the last day has an empty 90-day window. Copy the staged scores into a table you own if a monitor should see them. A `run_batch` score does not write a Kumo prediction run, so Kumo's own drift compare cannot see it until you do that copy. NVIDIA's page makes the same point, and says to use `Trainer.predict` inside `kumo.mlops` when you want that record.

## Moving the default

Three ways to put a new version in front of traffic. Compare the new run's test metric with the current default and move the default only when it wins:

```sql
ALTER MODEL KUMO_DB.ENABLEMENT.TPCH_ORDERS_90D SET DEFAULT_VERSION = V2;
```

Have the scheduled job set the default itself when a weekly retrain should replace production with no review. Or create a service for each version, put both behind a gateway, send a slice of traffic to the new one, and move the rest across once you trust it.

## Clean Up

A resumed task keeps submitting a GPU job every Monday. Suspend it before you drop anything else.

```sql
ALTER TASK IF EXISTS KUMO_DB.ENABLEMENT.TPCH_ORDERS_RETRAIN_WEEKLY SUSPEND;
DROP TASK IF EXISTS KUMO_DB.ENABLEMENT.TPCH_ORDERS_RETRAIN_WEEKLY;
DROP MODEL IF EXISTS KUMO_DB.ENABLEMENT.TPCH_ORDERS_90D;
DROP EXPERIMENT IF EXISTS KUMO_DB.ENABLEMENT.TPCH_ORDERS_90D;
DROP STAGE IF EXISTS KUMO_DB.ENABLEMENT.KUMO_ARTIFACTS;
DROP DATABASE IF EXISTS KUMO_DB;
DROP WAREHOUSE IF EXISTS KUMO_WH;
```

Dropping the stage removes the fit script, the exported snapshots, and the score files. Dropping the database removes the views and the registered job definition.

## Conclusion And Resources

You trained a graph model with an ML Job, logged its experiment, and registered a version. Then you retrained it on a schedule without touching production, and scored a batch from a snapshot rebuilt from the latest rows. The model stays fixed between retrains. The snapshot carries each day's new data.

### What You Learned

- Which ML Job submit fits each stage of the lifecycle
- How Experiment Tracking and the Model Registry separate comparing versions from serving one
- Why the daily job rebuilds the snapshot while the weights stay the same
- How to pass `snapshot` and `prediction_time` to `run_batch`

### Resources

- [Snowflake ML Jobs](https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview)
- [Snowflake ML batch inference](https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/batch-inference-jobs)
- [NVIDIA Kumo.Engine: Score in Batch](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/operate-models/score)
- [NVIDIA Kumo.Engine: Deploy Production Jobs on Snowflake](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/deploy-a-model/production-on-snowflake)
- [Getting Started with NVIDIA Kumo Graph Neural Networks in Snowflake](https://www.snowflake.com/en/developers/guides/getting-started-with-nvidia-kumo-graph-neural-networks-in-snowflake/)
