---
author: Akhil Ramasagaram
id: productionize-graph-ml-ml-jobs
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/platform, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/model-development
language: en
summary: Take the Kumo.Engine reorder model from the getting-started guide into production. Retrain it with an ML Job and score new customers from a fresh graph snapshot.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
---

# Productionize Graph ML Models in Snowflake with ML Jobs

## Overview

[Getting Started with NVIDIA Kumo Graph Neural Networks in Snowflake](https://www.snowflake.com/en/developers/guides/getting-started-with-nvidia-kumo-graph-neural-networks-in-snowflake/) trains a graph model in a notebook and writes a prediction table. This guide starts from that model. It is already registered. An ML Job retrains it, and a second job scores new customers from a snapshot rebuilt on the latest rows.

The four tables, the graph, and the 30-day reorder query are the same ones as the getting-started guide.

### What You'll Learn

- How a registered Kumo model becomes the starting point, instead of a notebook fit
- Which of the four ML Job submits fits a retrain, and which call scores a registered model
- How a new fit lands as the next version and leaves the default where it is
- How a daily score rebuilds the graph snapshot from the latest table rows and scores new customers

### What You'll Build

- A stage that holds the retrain script and the exported snapshots
- A retrain job that registers the next version of `REORDER_30D`
- A batch score of that default version, written to a stage

### What You'll Need

- The four tables from the getting-started guide, loaded in a database and schema you can write to. Below they are `NVIDIA.STARTERGUIDES`: `Customer`, `SalesOrderHeader`, `SalesOrderDetail`, and `Product`.
- A registered model of the 30-day reorder query, `NVIDIA.STARTERGUIDES.REORDER_30D`, with `V1` as the default. The [model](#the-model-you-start-from) section shows the fit that produced it.
- A GPU compute pool that can place one Container Runtime job, such as `NVIDIA_KUMO_POOL` (`GPU_NV_S`)
- `NVIDIA_ROLE` and `NVIDIA_WH`, the role and the warehouse the getting-started guide creates, with access to the pool and to creating a stage, an experiment, and a model in that schema
- Python 3.12 locally with `snowflake-ml-python` 2.12.0 or later, to submit jobs
- `kumo-engine[snowflake]==1.2.0`, installed in the job from `SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY`. No external access integration is needed.

## The model you start from

The getting-started guide trains the model and writes a prediction table. It does not register it. Run the same fit here first, so `REORDER_30D` V1 exists before you retrain. The script is the one in [Retrain](#retrain), saved as `reorder_fit.py`, with `RunMode.FAST` left in. Submit it the same way:

```python
from snowflake.ml.jobs import submit_file

submit_file(
    "reorder_fit.py",
    compute_pool="NVIDIA_KUMO_POOL",
    stage_name="NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS",
    pip_requirements=["kumo-engine[snowflake]==1.2.0"],
    artifact_repositories=["SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY"],
    session=session,
)
```

The query is the same one:

```text
PREDICT COUNT(SalesOrderHeader.*, 0, 30, days) > 0
FOR EACH Customer.CustomerID
WHERE COUNT(SalesOrderHeader.*, -30, 0, days) > 0
```

The fit used `RunMode.FAST` and wrote version `V1`, which is the default. Confirm it:

```sql
SHOW MODELS LIKE 'REORDER_30D' IN SCHEMA NVIDIA.STARTERGUIDES;
```

You score `V1`. A later fit adds `V2` beside it and does not move the default.

## Set Up the Stage

The submits below need a Snowpark session. From a laptop, build one from a connection. In a Snowflake notebook, `get_active_session()` returns the one that is already open.

```python
from snowflake.snowpark import Session

session = Session.builder.configs({"connection_name": "my_connection"}).create()
session.use_role("NVIDIA_ROLE")
session.use_warehouse("NVIDIA_WH")
session.use_database("NVIDIA")
session.use_schema("STARTERGUIDES")

session.sql("CREATE STAGE IF NOT EXISTS NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS").collect()
session.sql(
    "CREATE STAGE IF NOT EXISTS NVIDIA.STARTERGUIDES.KUMO_SCORE "
    "ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')"
).collect()
```

`NVIDIA_WH` only runs the SQL. The GPU pool does the fit and the score. `KUMO_SCORE` has to be server-side encrypted. The scorer refuses a client-side encrypted stage, which is what a plain `CREATE STAGE` makes. Jobs and the weekly task can keep using `KUMO_ARTIFACTS`. The snapshot you score and the Parquet you write go on `KUMO_SCORE`.

## ML Jobs in one minute

A job runs your Python on a Container Runtime image, on a compute pool. The warehouse only answers the SQL. Four ways to hand the code over:

- `submit_file` uploads one script from your machine. Use it the first time, while you are still editing the retrain.
- `submit_directory` uploads a folder. Use it when the fit imports a local module.
- `submit_from_stage` runs a script that is already on a stage. Use it once the script stops changing, and for anything a task runs.
- `@remote` wraps one function and runs it as a job. A daily score that rebuilds the snapshot and calls `Trainer.predict` is one function. So is a fit.

`MLJobDefinition.register` turns one of those into a named job a task can run on a cadence. A registered version is scored with `mv.run_batch`, not with another submit of the training script.

## Retrain

Save this as `reorder_retrain.py`. It is the getting-started fit, plus the registry. Leave `version` unset. The registry assigns the next one and does not move the default, so `V1` stays what you score until you promote.

```python
import kumo.engine as kumo
from kumo.engine.integrations.snowflake import SnowflakeTracking
from kumoapi.graph import Edge
from kumoapi.model_plan import RunMode
from kumoapi.plugin import ModelRegistryLocation
from kumoapi.typing import Stype

kumo.configure(scratch_dir="/tmp/kumo")
connector = kumo.SnowflakeConnector.from_spcs_env(
    warehouse="NVIDIA_WH", database="NVIDIA", schema_name="STARTERGUIDES",
)

def columns_except(table, *empty):
    return [c.name for c in connector[table].columns if c.name not in empty]

customer = kumo.Table.from_source_table(connector["Customer"], primary_key="CustomerID")
orders = kumo.Table.from_source_table(
    connector["SalesOrderHeader"], columns_except("SalesOrderHeader", "Comment"),
    primary_key="SalesOrderID", time_column="OrderDate",
).with_column("CustomerID", stype=Stype.ID)
order_lines = kumo.Table.from_source_table(
    connector["SalesOrderDetail"], primary_key="SalesOrderDetailID", time_column="ModifiedDate",
).with_column("SalesOrderID", stype=Stype.ID).with_column("ProductID", stype=Stype.ID)
product = kumo.Table.from_source_table(
    connector["Product"], columns_except("Product", "DiscontinuedDate"),
    primary_key="ProductID", time_column="SellStartDate",
)

graph = kumo.Graph(
    tables=[customer, orders, order_lines, product],
    edges=[
        Edge(src_table="SalesOrderHeader", fkey="CustomerID", dst_table="Customer"),
        Edge(src_table="SalesOrderDetail", fkey="SalesOrderID", dst_table="SalesOrderHeader"),
        Edge(src_table="SalesOrderDetail", fkey="ProductID", dst_table="Product"),
    ],
)
pquery = kumo.PredictiveQuery(graph=graph, query="""
PREDICT COUNT(SalesOrderHeader.*, 0, 30, days) > 0
FOR EACH Customer.CustomerID
WHERE COUNT(SalesOrderHeader.*, -30, 0, days) > 0
""")
snapshot = graph.snapshot()

settings = kumo.MLOps(
    artifact_root=(connector, "@NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS"),
    tracking=SnowflakeTracking(
        connector, experiment_name="REORDER_30D",
        database="NVIDIA", schema_name="STARTERGUIDES"),
    registry=ModelRegistryLocation(model_name="REORDER_30D"),
    on_error="raise",
)
with kumo.mlops(settings):
    plan = pquery.suggest_model_plan(snapshot, run_mode=RunMode.FAST)
    trainer = kumo.Trainer(plan)
    trainer.fit(pquery.generate_training_table(snapshot), snapshot=snapshot)
```

`graph.snapshot()` is what picks up new rows. It reuses the previous index only when every table's data version is unchanged. A new day of orders is a new snapshot. The weights are what the fit learns.

Submit it once while you are still editing:

```python
from snowflake.ml.jobs import submit_file

submit_file(
    "reorder_retrain.py",
    compute_pool="NVIDIA_KUMO_POOL",
    stage_name="NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS",
    pip_requirements=["kumo-engine[snowflake]==1.2.0"],
    artifact_repositories=["SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY"],
    session=session,
)
```

Put the script on the stage and register it so a task can run the same file next week. `overwrite=True` replaces a definition of the same name.

```python
from snowflake.ml.jobs import MLJobDefinition

session.sql(
    "PUT file://reorder_retrain.py @NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS/jobs/ "
    "AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
).collect()

definition = MLJobDefinition.register(
    source="@NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS/jobs/",
    entrypoint="reorder_retrain.py",
    compute_pool="NVIDIA_KUMO_POOL",
    stage_name="NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS",
    name="NVIDIA.STARTERGUIDES.REORDER_RETRAIN",
    pip_requirements=["kumo-engine[snowflake]==1.2.0"],
    artifact_repositories=["SNOWFLAKE.SNOWPARK.PYPI_SHARED_REPOSITORY"],
    overwrite=True,
    session=session,
)
```

`definition.to_sql()` returns the statement the task should run. It is a `CALL SYSTEM$EXECUTE_ML_JOB`, with the definition id, the pool, and the spec the register step just wrote. That statement is not documented on its own. Print it and paste that statement into the task. Do not hand-write an `EXECUTE JOB SERVICE` spec.

```python
print(definition.to_sql())
```

```sql
CREATE OR REPLACE TASK NVIDIA.STARTERGUIDES.REORDER_RETRAIN_WEEKLY
  WAREHOUSE = NVIDIA_WH
  SCHEDULE = 'USING CRON 0 4 * * 1 America/Los_Angeles'
AS
  CALL SYSTEM$EXECUTE_ML_JOB(
    'NVIDIA.STARTERGUIDES.REORDER_RETRAIN',
    'NVIDIA_KUMO_POOL',
    '<spec options JSON from definition.to_sql()>',
    '<job options JSON from definition.to_sql()>'
  );

ALTER TASK NVIDIA.STARTERGUIDES.REORDER_RETRAIN_WEEKLY RESUME;
```

A new task is suspended until you resume it. The cron is Monday 4am Pacific. Use the JSON from `to_sql()` for the two string arguments, because those objects name the stage path the register step just uploaded.

## Batch prediction

Score the default version on the GPU pool. A logged Kumo model runs in Snowpark Container Services, not on a warehouse. The call is [Snowflake ML batch inference](https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/batch-inference-jobs). NVIDIA documents the same path for a registered Engine model in [Score in Batch](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/operate-models/score). Their production setup is [Deploy Production Jobs on Snowflake](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/deploy-a-model/production-on-snowflake).

The snapshot is what changes every day, not the model. Train once. The export cannot run in the local session, because `graph` and `connector` only exist inside the job. Save this as `export_snapshot.py` and submit it the same way as the retrain. It reads the four tables again, calls `graph.snapshot()`, and copies the index to the score stage.

```python
from kumo.engine.trainer.output_config import SnapshotOutputConfig

snapshot = graph.snapshot()
location = snapshot.export(SnapshotOutputConfig(
    connector=connector,
    path="@NVIDIA.STARTERGUIDES.KUMO_SCORE/snapshots",
))
print(location)
```

`graph.snapshot()` reuses the previous index only when every table's data version is unchanged. A new day of orders is a new snapshot. `GraphSnapshot.export` returns the directory, and `kumo_snapshot.json` is in that directory. Pass the printed location to the score, not the generation folder underneath it.

The registered `predict` takes one input column, `ENTITY`. Everything else is a signature param, passed through `InputSpec`.

| Param | When |
| --- | --- |
| `snapshot` | Stage directory of the snapshot to score. Without it, the version uses the snapshot stored at fit. |
| `prediction_time` | The anchor, as a timestamp string. `2025-06-30T00:00:00` is the day after the last order in the sample data, the same date the getting-started guide predicts from. |
| `binary_classification_threshold` | The cutoff for this yes-or-no reorder. Omit it for a count or a regression. |
| `num_classes_to_return` | Multilabel, multiclass, ranking, and link prediction only. This query rejects it. |

`X` is the customer keys, including customers who were not in the training window. `function_name` is an argument of `run_batch`. Scores land under `<stage_location>/<job_name>/` as Parquet, with `_SUCCESS` when the child job finishes. The caller can report done before that child does, so look for the file.

```python
from snowflake.ml.model.batch_inference import InputSpec, OutputSpec
from snowflake.ml.registry import Registry

reg = Registry(session=session, database_name="NVIDIA", schema_name="STARTERGUIDES")
mv = reg.get_model("REORDER_30D").default
population = session.sql(
    'SELECT "CustomerID"::VARCHAR AS ENTITY FROM NVIDIA.STARTERGUIDES."Customer" LIMIT 20'
)

mv.run_batch(
    X=population,
    compute_pool="NVIDIA_KUMO_POOL",
    output_spec=OutputSpec(
        stage_location="@NVIDIA.STARTERGUIDES.KUMO_SCORE/score_out/",
    ),
    input_spec=InputSpec(params={
        "snapshot": location,
        "prediction_time": "2025-06-30T00:00:00",
        "binary_classification_threshold": 0.5,
    }),
    function_name="PREDICT",
)
```

The child writes one Parquet of `ENTITY`, `TARGET_PRED`, `False_PROB`, and `True_PROB`, plus `_SUCCESS`. Copy those rows into a table you own if a monitor should see them. A `run_batch` score does not write a Kumo prediction run, so Kumo's own drift compare cannot see it until you do that copy. Use `Trainer.predict` inside `kumo.mlops` when you want that record.

## Moving the default

Three ways to put a new version in front of traffic. Compare the new run's test metric with the current default and move the default only when it wins:

```sql
ALTER MODEL NVIDIA.STARTERGUIDES.REORDER_30D SET DEFAULT_VERSION = V2;
```

Have the scheduled job set the default itself when a weekly retrain should replace production with no review. Or create a service for each version, put both behind a gateway, send a slice of traffic to the new one, and move the rest across once you trust it.

## Clean Up

A resumed task keeps submitting a GPU job every Monday. Suspend it before you drop anything else.

```sql
ALTER TASK IF EXISTS NVIDIA.STARTERGUIDES.REORDER_RETRAIN_WEEKLY SUSPEND;
DROP TASK IF EXISTS NVIDIA.STARTERGUIDES.REORDER_RETRAIN_WEEKLY;
DROP EXPERIMENT IF EXISTS NVIDIA.STARTERGUIDES.REORDER_30D;
DROP MODEL IF EXISTS NVIDIA.STARTERGUIDES.REORDER_30D;
DROP STAGE IF EXISTS NVIDIA.STARTERGUIDES.KUMO_ARTIFACTS;
DROP STAGE IF EXISTS NVIDIA.STARTERGUIDES.KUMO_SCORE;
ALTER COMPUTE POOL NVIDIA_KUMO_POOL SUSPEND;
```

The getting-started guide reads the same four tables, so leave `Customer`, `SalesOrderHeader`, `SalesOrderDetail`, and `Product` in place. The registered job definition is not a schema object. `definition.delete()` removes its staged files, and dropping `KUMO_ARTIFACTS` already does that.

## Conclusion And Resources

You started from a registered reorder model, retrained it with an ML Job, and left the default version where it was. Then you rebuilt the graph snapshot from the latest rows and scored new customers with `run_batch`. The model stays fixed between retrains. The snapshot carries each day's new orders.

### What You Learned

- A production guide starts from a registered model, not from a notebook fit
- A retrain is an ML Job that logs the next version and does not move the default
- A daily score rebuilds the snapshot, then calls `run_batch` on the default version
- New customers are new rows in `ENTITY`. They do not require a new model.

### Resources

- [Getting Started with NVIDIA Kumo Graph Neural Networks in Snowflake](https://www.snowflake.com/en/developers/guides/getting-started-with-nvidia-kumo-graph-neural-networks-in-snowflake/)
- [Snowflake ML Jobs](https://docs.snowflake.com/en/developer-guide/snowflake-ml/ml-jobs/overview)
- [Snowflake ML batch inference](https://docs.snowflake.com/en/developer-guide/snowflake-ml/inference/batch-inference-jobs)
- [NVIDIA Kumo.Engine: Score in Batch](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/operate-models/score)
- [NVIDIA Kumo.Engine: Deploy Production Jobs on Snowflake](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/deploy-a-model/production-on-snowflake)
