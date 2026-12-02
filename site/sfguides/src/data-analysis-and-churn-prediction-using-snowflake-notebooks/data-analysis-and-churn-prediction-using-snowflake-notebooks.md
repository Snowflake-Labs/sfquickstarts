author: Doris Lee, Joviane Bellegarde
id: data-analysis-and-churn-prediction-using-snowflake-notebooks
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/analytics, snowflake-site:taxonomy/snowflake-feature/transformation, snowflake-site:taxonomy/snowflake-feature/business-intelligence, snowflake-site:taxonomy/snowflake-feature/model-development
language: en
summary: Explore telecom subscriber data, engineer behavioral features, train a balanced Random Forest pipeline, and run governed SQL and Python churn predictions using Snowflake Notebooks in Workspaces and Snowflake Model Registry.
environments: web
status: Draft
feedback link: https://github.com/Snowflake-Labs/sfquickstarts/issues
fork repo link: https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks

# Data Analysis and Churn Prediction Using Snowflake Notebooks
<!-- ------------------------ -->
## Overview

![Data Analysis and Churn Prediction](assets/banner.png)

Acquiring a new telecom subscriber costs far more than retaining an existing one, yet early warning signs of cancellation are often buried across billing, plan renewal, usage, and customer-support tables. Exploratory data analysis turns raw telemetry into concrete behavioral hypotheses, and machine learning operationalizes those signals so retention teams can intervene before a subscriber cancels.

In this Quickstart, you step into the role of a telecom data scientist using **Snowflake Notebooks in Workspaces** to build an end-to-end churn prediction workflow without moving data out of Snowflake or installing third-party packages:
1. In **Part 1 (`0_start_here.ipynb`)**, you ingest raw Parquet subscriber telemetry from Amazon S3 into Snowflake, reference SQL query results directly as a lazy Snowpark DataFrame, standardize schema naming, profile data quality, and visualize key churn triggers with Altair.
2. In **Part 2 (`1_telco_churn_ml_feature_engineering.ipynb`)**, you engineer domain-specific churn ratios in Snowpark, train a leak-free `scikit-learn` pipeline (`StandardScaler` + class-balanced `RandomForestClassifier`), log the pipeline and evaluation metrics to **Snowflake Model Registry**, and score new subscriber cohorts in both Python and SQL.

### Prerequisites
- Familiarity with basic SQL and Python
- Familiarity with core machine learning classification concepts (train/test splits, precision, recall, and ROC AUC)

### What You Will Learn
- How to configure role, compute pool, warehouse, and Model Registry privileges for **Notebooks in Workspaces**
- How to ingest semi-structured Parquet files from an external S3 stage using `INFER_SCHEMA` and `COPY INTO`
- How to pass SQL cell results directly into Python as Snowpark DataFrames on Container Runtime (`v3.0`) and push aggregations down to a query warehouse
- How to visualize class imbalance and behavioral churn drivers inline using Altair
- How to train a leak-free, class-balanced `scikit-learn` `Pipeline` using pre-installed container runtime libraries
- How to register a model version in **Snowflake Model Registry** and invoke `PREDICT` and `PREDICT_PROBA` in both Python and SQL

### What You Will Need
- A [Snowflake account](https://signup.snowflake.com/?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_cta=developer-guides) with access to Snowsight, **Workspaces**, and a user granted `SECURITYADMIN` and `ACCOUNTADMIN` privileges to run the one-time environment setup script
- The companion GitHub repository: [sfguide-data-analysis-churn-prediction-in-snowflake-notebooks](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks)

### What You Will Build
- Curated analytics and feature tables (`CHURN_PROD.ANALYTICS.CUSTOMER_CHURN_BASE` and `CHURN_PROD.ANALYTICS.CUSTOMER_CHURN_FEATURES`) built from `3,333` telecom subscriber records
- Exploratory and model-evaluation Altair visualizations inside Snowflake Notebooks in Workspaces
- A governed model (`CHURN_PROD.ANALYTICS.TELCO_CHURN_MODEL`, version `V1`) registered in **Snowflake Model Registry** that scores new subscribers on a Snowflake warehouse via Python (`mv.run`) and SQL (`MODEL(...)!PREDICT(...)`)

<!-- ------------------------ -->
## Set Up Environment

Notebooks in Workspaces combine two compute resources:
- **A Notebook Service on a Compute Pool** (`SYSTEM_COMPUTE_POOL_CPU`), which runs the containerized Python kernel (`v3.0`, Python `3.12`) for Python, `scikit-learn`, and Altair execution.
- **A Query Warehouse** (`CHURN_DS_WH`), which executes SQL cells, Snowpark DataFrame pushdown transformations, and warehouse-backed Model Registry inference.

### Run the Setup Script
1. Sign in to [Snowsight](https://docs.snowflake.com/en/user-guide/ui-snowsight).
2. In the left navigation menu, select **Projects » Workspaces** (or open a SQL Worksheet), create a new SQL file, paste the setup script below (also available in [`scripts/setup.sql`](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks/blob/main/scripts/setup.sql)), and click **Run All**:

```sql
USE ROLE securityadmin;

-- Create role for the quickstart
CREATE OR REPLACE ROLE churn_data_scientist;

USE ROLE accountadmin;

-- Create database and schema
CREATE OR REPLACE DATABASE churn_prod;
CREATE OR REPLACE SCHEMA churn_prod.analytics;

-- Create query warehouse for SQL and Snowpark pushdown
CREATE OR REPLACE WAREHOUSE churn_ds_wh
    WAREHOUSE_SIZE = 'xsmall'
    WAREHOUSE_TYPE = 'standard'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE
    COMMENT = 'Query warehouse for Telco Churn Prediction quickstart';

USE WAREHOUSE churn_ds_wh;

-- Grant warehouse privileges
GRANT USAGE, OPERATE, MONITOR, MODIFY ON WAREHOUSE churn_ds_wh TO ROLE churn_data_scientist;

-- Grant compute pool usage so the role can start a Workspace Notebook service
GRANT USAGE ON COMPUTE POOL SYSTEM_COMPUTE_POOL_CPU TO ROLE churn_data_scientist;

-- Grant database, schema, stage, and Model Registry privileges
GRANT ALL ON DATABASE churn_prod TO ROLE churn_data_scientist;
GRANT ALL ON SCHEMA churn_prod.analytics TO ROLE churn_data_scientist;
GRANT CREATE STAGE ON SCHEMA churn_prod.analytics TO ROLE churn_data_scientist;
GRANT CREATE MODEL ON SCHEMA churn_prod.analytics TO ROLE churn_data_scientist;
GRANT ALL ON ALL STAGES IN SCHEMA churn_prod.analytics TO ROLE churn_data_scientist;
GRANT ALL ON ALL STAGES IN SCHEMA churn_prod.public TO ROLE churn_data_scientist;

-- Grant role to SYSADMIN (role hierarchy best practice) and the current user
GRANT ROLE churn_data_scientist TO ROLE sysadmin;
SET my_user_var = (SELECT '"' || CURRENT_USER() || '"');
GRANT ROLE churn_data_scientist TO USER identifier($my_user_var);

USE ROLE churn_data_scientist;
USE WAREHOUSE churn_ds_wh;
USE DATABASE churn_prod;
USE SCHEMA analytics;

SELECT 'Churn prediction environment setup is complete.' AS status;
```

Confirm that the final statement returns `Churn prediction environment setup is complete.` before moving to the next section.

<!-- ------------------------ -->
## Open Notebooks in Workspaces

This Quickstart uses two Workspace notebooks that run sequentially:
1. [`0_start_here.ipynb`](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks/blob/main/notebooks/0_start_here.ipynb) — Ingests the public S3 Parquet dataset, standardizes column names, profiles data quality, renders Altair EDA charts, and writes `CHURN_PROD.ANALYTICS.CUSTOMER_CHURN_BASE`.
2. [`1_telco_churn_ml_feature_engineering.ipynb`](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks/blob/main/notebooks/1_telco_churn_ml_feature_engineering.ipynb) — Engineers churn features, trains and evaluates a balanced Random Forest pipeline, logs `TELCO_CHURN_MODEL` (`V1`) to Snowflake Model Registry, and runs Python and SQL inference.

### Add the Notebooks to Your Workspace
1. Switch your active Snowsight role (bottom-left profile menu or top context selector) to **`CHURN_DATA_SCIENTIST`**.
2. Download [`0_start_here.ipynb`](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks/blob/main/notebooks/0_start_here.ipynb) and [`1_telco_churn_ml_feature_engineering.ipynb`](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks/blob/main/notebooks/1_telco_churn_ml_feature_engineering.ipynb) from the companion GitHub repository.
3. In Snowsight, navigate to **Projects » Workspaces** and open your default personal workspace (**My Workspace**).
4. In the **Files** pane on the left, create a folder (for example, `churn_quickstart`) and upload both `.ipynb` files into that folder.

> **Note:** If your account already has a GitHub `API INTEGRATION` configured, you can also clone `https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks` directly as a Git-backed Workspace via **+ » Git workspace**.

### Connect Your Notebook Service and Query Warehouse
1. Click **`0_start_here.ipynb`** in the Workspace **Files** pane to open Part 1.
2. In the top-right corner of the notebook editor, click **Connect** (or the compute selector) to open **Connect your notebook**:
   - **Service:** Choose **Create a service** (or select an existing CPU notebook service if you already have one running), name it `churn_service`, select **CPU**, choose compute pool **`SYSTEM_COMPUTE_POOL_CPU`**, and keep Container Runtime **`3.0`** (Python `3.12`).
   - **Query warehouse:** Select **`CHURN_DS_WH`**.
   - **Role:** Confirm **`CHURN_DATA_SCIENTIST`** is selected.
3. Click **Create and connect** (initial service startup typically takes 1–2 minutes; once active, both notebooks share the same warm service).

> **Zero extra package installs required:** Container Runtime `3.0` pre-installs `snowflake-snowpark-python`, `snowflake-ml-python`, `scikit-learn`, `altair`, `pandas`, and `numpy`, so you can run every cell immediately without an `environment.yml` file or `pip install` step.

<!-- ------------------------ -->
## Ingest and Explore Data

With `0_start_here.ipynb` connected to `churn_service` and `CHURN_DS_WH`, click **Run all** in the top-right toolbar (or execute cells top-to-bottom) to complete Part 1.

### Step 1: Set Session Context and Ingest Parquet from S3
Unlike legacy schema-bound notebooks, `.ipynb` files in Workspaces live in a file tree rather than inside a single schema. The opening SQL cell explicitly sets the execution context and uses `INFER_SCHEMA` + `COPY INTO ... MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE` to load `3,333` subscriber records from `s3://sfquickstarts/notebook_demos/churn/telco_churn.parquet` into `CHURN_PROD.ANALYTICS.TELCO_CHURN_RAW`:

```sql
USE ROLE CHURN_DATA_SCIENTIST;
USE WAREHOUSE CHURN_DS_WH;
USE DATABASE CHURN_PROD;
USE SCHEMA ANALYTICS;

CREATE OR REPLACE FILE FORMAT CHURN_PROD.ANALYTICS.PARQUET_FORMAT
    TYPE = PARQUET;

CREATE OR REPLACE STAGE CHURN_PROD.ANALYTICS.TELCO_EXTERNAL_STAGE
    URL = 's3://sfquickstarts/notebook_demos/churn/'
    FILE_FORMAT = CHURN_PROD.ANALYTICS.PARQUET_FORMAT;

CREATE OR REPLACE TABLE CHURN_PROD.ANALYTICS.TELCO_CHURN_RAW
    USING TEMPLATE (
        SELECT ARRAY_AGG(OBJECT_CONSTRUCT(*))
        FROM TABLE(
            INFER_SCHEMA(
                LOCATION => '@CHURN_PROD.ANALYTICS.TELCO_EXTERNAL_STAGE/telco_churn.parquet',
                FILE_FORMAT => 'CHURN_PROD.ANALYTICS.PARQUET_FORMAT'
            )
        )
    );

COPY INTO CHURN_PROD.ANALYTICS.TELCO_CHURN_RAW
    FROM @CHURN_PROD.ANALYTICS.TELCO_EXTERNAL_STAGE/telco_churn.parquet
    FILE_FORMAT = (FORMAT_NAME = 'CHURN_PROD.ANALYTICS.PARQUET_FORMAT')
    MATCH_BY_COLUMN_NAME = CASE_INSENSITIVE
    PURGE = FALSE;
```

### Step 2: Reference SQL Results as a Snowpark DataFrame and Normalize Columns
The second SQL cell queries `CHURN_PROD.ANALYTICS.TELCO_CHURN_RAW` with its cell result variable named `raw_subscribers`. On Notebook Container Runtime `>= 2.6`, SQL cell outputs bind automatically in Python as lazy `snowflake.snowpark.DataFrame` objects rather than pulling the full table into kernel memory.

Because Parquet schema inference preserves mixed-case source column names (`"AccountWeeks"`, `"CustServCalls"`, `"DataUsage"`), the next Python cell normalizes all 11 columns into clean uppercase `SNAKE_CASE` (`CHURN`, `ACCOUNT_WEEKS`, `CONTRACT_RENEWAL`, `DATA_PLAN`, `DATA_USAGE_GB`, `CUST_SERV_CALLS`, `DAY_MINS`, `DAY_CALLS`, `MONTHLY_CHARGE`, `OVERAGE_FEE`, `ROAM_MINS`) and runs pushdown null and summary profiling on `CHURN_DS_WH`.

### Step 3: Visualize Class Imbalance and Churn Drivers with Altair
After enabling `alt.renderers.enable("mimetype")` for Workspace notebook rendering, Snowpark aggregates the subscriber counts in the warehouse before handing compact summary frames to Altair.

First, the target distribution confirms a moderate class imbalance—**`85.5%` retained (`2,850` subscribers)** vs. **`14.5%` churned (`483` subscribers)**—which informs our class-weighted modeling strategy in Part 2:

![Subscriber Retention vs. Churn Distribution](assets/churn_distribution.png)

Next, cohort aggregations reveal two clear operational churn signals:
- **Unrenewed contracts:** Subscribers who did not renew their contract churn at ~`39%–43%`, compared to under `14%` among subscribers who renewed.
- **Customer support friction:** Churn stays near `10%–13%` for `0–3` customer service calls, then jumps sharply above **`45%+` at `4+` support calls**:

![Churn Rate by Contract Renewal and Customer Service Calls](assets/churn_drivers_eda.png)

Finally, `0_start_here.ipynb` materializes the standardized 11-column dataset to **`CHURN_PROD.ANALYTICS.CUSTOMER_CHURN_BASE`** (`3,333` rows) so Part 2 starts from a clean, typed table.

<!-- ------------------------ -->
## Engineer Features and Train

Open **`1_telco_churn_ml_feature_engineering.ipynb`** in the Workspace **Files** pane, attach it to your running **`churn_service`** and **`CHURN_DS_WH`** warehouse, and click **Run all**.

### Step 1: Engineer Behavioral Features in Snowpark
Building directly on the EDA findings from Part 1, Snowpark computes three domain features inside the warehouse and saves the 14-column modeling table to **`CHURN_PROD.ANALYTICS.CUSTOMER_CHURN_FEATURES`**:
- **`HIGH_SUPPORT_CALLS`:** Binary indicator (`1` when `CUST_SERV_CALLS >= 4`, else `0`) capturing the support-escalation threshold (`267` subscribers flagged).
- **`AVG_MINS_PER_CALL`:** `DAY_MINS / NULLIF(DAY_CALLS, 0)` (defaulting to `0.0` when `DAY_CALLS = 0`) to distinguish long-call daytime patterns from frequent short calls.
- **`OVERAGE_SHARE`:** `OVERAGE_FEE / NULLIF(MONTHLY_CHARGE, 0)` to measure bill-shock intensity relative to total monthly spend.

### Step 2: Train a Leak-Free Balanced Random Forest Pipeline
To avoid two common pitfalls—**data leakage** from resampling/scaling before splitting, and **inference skew** from manually scaling inputs at prediction time—the notebook splits first (`80%` train / `20%` holdout, stratified on `CHURN`) and wraps preprocessing + classification inside a single `scikit-learn` `Pipeline`:

```python
X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.20, stratify=y, random_state=42
)

churn_pipeline = Pipeline(
    steps=[
        ("scaler", StandardScaler()),
        (
            "classifier",
            RandomForestClassifier(
                n_estimators=200,
                max_depth=12,
                min_samples_leaf=2,
                class_weight="balanced",
                random_state=42,
                n_jobs=-1,
            ),
        ),
    ]
)

churn_pipeline.fit(X_train, y_train)
```

Using `class_weight="balanced"` adjusts tree split criteria for the `14.5%` churn class natively—requiring zero external oversampling packages while keeping holdout evaluation strictly isolated.

### Step 3: Evaluate Holdout Metrics and Feature Importances
On the `667`-subscriber stratified holdout set, the pipeline achieves:
- **Accuracy:** `0.8861` (`522` true negatives, `69` true positives, `48` false positives, `28` false negatives)
- **ROC AUC:** `0.8626`
- **Recall (Churn class):** `0.7113`
- **Precision (Churn class):** `0.5897`
- **F1 Score:** `0.6449`

Pairing the holdout confusion matrix with Random Forest Gini feature importances confirms that `DAY_MINS`, `MONTHLY_CHARGE`, `CONTRACT_RENEWAL`, `CUST_SERV_CALLS`, and the engineered `HIGH_SUPPORT_CALLS` flag drive the strongest splits:

![Holdout Confusion Matrix and Random Forest Feature Importance](assets/model_evaluation_feature_importance.png)

<!-- ------------------------ -->
## Register and Score Model

### Step 1: Log the Pipeline to Snowflake Model Registry
Next, `1_telco_churn_ml_feature_engineering.ipynb` logs the fitted `churn_pipeline` and its holdout metrics to **Snowflake Model Registry** as **`CHURN_PROD.ANALYTICS.TELCO_CHURN_MODEL`** (version **`V1`**) with `target_platforms=["WAREHOUSE"]`:

```python
from snowflake.ml.model import task
from snowflake.ml.registry import Registry

reg = Registry(session=session, database_name="CHURN_PROD", schema_name="ANALYTICS")

mv = reg.log_model(
    model=churn_pipeline,
    model_name="TELCO_CHURN_MODEL",
    version_name="V1",
    conda_dependencies=["scikit-learn"],
    target_platforms=["WAREHOUSE"],
    sample_input_data=X_train.head(25),
    metrics=eval_metrics,
    task=task.Task.TABULAR_BINARY_CLASSIFICATION,
    comment="Balanced StandardScaler + RandomForest pipeline for telecom subscriber churn prediction",
    options={"enable_explainability": False, "relax_version": True},
)
```

Because `StandardScaler` is encapsulated inside the registered `Pipeline`, downstream Python and SQL callers pass **raw, unscaled feature columns** and the model handles scaling automatically during inference.

### Step 2: Score New Subscribers in Python and SQL
The notebook writes three representative subscriber personas to `CHURN_PROD.ANALYTICS.SAMPLE_NEW_SUBSCRIBERS` and scores them both from Python (`mv.run(..., function_name="predict")` and `mv.run(..., function_name="predict_proba")`) and directly in SQL on `CHURN_DS_WH`:

```sql
SELECT
    SUBSCRIBER_PROFILE,
    CONTRACT_RENEWAL,
    CUST_SERV_CALLS,
    DAY_MINS,
    MONTHLY_CHARGE,
    MODEL(CHURN_PROD.ANALYTICS.TELCO_CHURN_MODEL, V1)!PREDICT(
        ACCOUNT_WEEKS, CONTRACT_RENEWAL, DATA_PLAN, DATA_USAGE_GB,
        CUST_SERV_CALLS, DAY_MINS, DAY_CALLS, MONTHLY_CHARGE,
        OVERAGE_FEE, ROAM_MINS, HIGH_SUPPORT_CALLS, AVG_MINS_PER_CALL, OVERAGE_SHARE
    ):output_feature_0::INT AS PREDICTED_CHURN,
    ROUND(
        MODEL(CHURN_PROD.ANALYTICS.TELCO_CHURN_MODEL, V1)!PREDICT_PROBA(
            ACCOUNT_WEEKS, CONTRACT_RENEWAL, DATA_PLAN, DATA_USAGE_GB,
            CUST_SERV_CALLS, DAY_MINS, DAY_CALLS, MONTHLY_CHARGE,
            OVERAGE_FEE, ROAM_MINS, HIGH_SUPPORT_CALLS, AVG_MINS_PER_CALL, OVERAGE_SHARE
        ):output_feature_1::FLOAT * 100,
        1
    ) AS CHURN_PROBABILITY_PCT
FROM CHURN_PROD.ANALYTICS.SAMPLE_NEW_SUBSCRIBERS
ORDER BY CHURN_PROBABILITY_PCT DESC;
```

Both Python and SQL return identical churn classifications and calibrated probabilities:

| Subscriber Profile | Contract Renewal | Support Calls | Day Mins | Monthly Charge ($) | Predicted Churn | Churn Probability (%) |
| --- | --- | --- | --- | --- | --- | --- |
| High Daytime Usage & Overage | `0` | `2` | `305.0` | `72.0` | `1` | `98.1` |
| Unrenewed + 5 Support Calls | `0` | `5` | `235.0` | `58.0` | `1` | `55.4` |
| Loyal Bundled Plan User | `1` | `1` | `175.0` | `76.5` | `0` | `11.8` |

<!-- ------------------------ -->
## Clean Up

To remove all compute, storage, and RBAC objects created during this Quickstart, open a SQL file in Workspaces (or a SQL Worksheet) and execute the statements below (also available in [`scripts/teardown.sql`](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks/blob/main/scripts/teardown.sql)):

```sql
USE ROLE accountadmin;

-- Drop the personal Workspace Notebook service if created during the quickstart
SET churn_service_fqn = (SELECT '"USER$' || CURRENT_USER() || '".PUBLIC.CHURN_SERVICE');
DROP SERVICE IF EXISTS identifier($churn_service_fqn);

-- Drop database and warehouse
DROP DATABASE IF EXISTS churn_prod;
DROP WAREHOUSE IF EXISTS churn_ds_wh;

USE ROLE securityadmin;
DROP ROLE IF EXISTS churn_data_scientist;
```

<!-- ------------------------ -->
## Conclusion and Resources

Congratulations! You have built, evaluated, registered, and scored an end-to-end subscriber churn prediction pipeline using **Snowflake Notebooks in Workspaces** and **Snowflake Model Registry**.

### What You Learned
- How to provision least-privilege role, warehouse, compute pool, and Model Registry grants for Notebooks in Workspaces
- How to ingest external Parquet telemetry into Snowflake and reference SQL cells directly as Snowpark DataFrames
- How to combine Snowpark pushdown aggregations with Altair visualizations to uncover churn drivers
- How to train a leak-free, class-balanced `scikit-learn` pipeline and log it to Snowflake Model Registry for governed Python and SQL inference

### Related Resources
- [Companion GitHub Repository: sfguide-data-analysis-churn-prediction-in-snowflake-notebooks](https://github.com/Snowflake-Labs/sfguide-data-analysis-churn-prediction-in-snowflake-notebooks)
- [Snowflake Notebooks in Workspaces Documentation](https://docs.snowflake.com/en/user-guide/ui-snowsight/notebooks-in-workspaces)
- [Snowflake Model Registry Documentation](https://docs.snowflake.com/en/developer-guide/snowflake-ml/model-registry/overview)
- [Snowpark Developer Guide for Python](https://docs.snowflake.com/en/developer-guide/snowpark/python/index)
