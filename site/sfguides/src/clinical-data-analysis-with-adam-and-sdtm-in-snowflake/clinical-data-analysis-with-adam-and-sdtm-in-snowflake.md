author: Charlie Hammond
id: clinical-data-analysis-with-adam-and-sdtm-in-snowflake
summary: Analyze clinical trial data in SDTM and ADaM formats in Snowflake, so pharmaceutical teams can explore standardized datasets for research and regulatory work.
categories: snowflake-site:taxonomy/solution-center/certification/certified-solution
environments: web
language: en
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
fork repo link: https://github.com/Snowflake-Labs/sfguide-getting-started-with-adam-and-sdtm-in-snowpark

# Clinical Data Analysis with ADaM and SDTM in Snowflake
<!-- ------------------------ -->
## Overview

Understanding clinical trial data is critical for pharmaceutical research and regulatory compliance, but analyzing standardized datasets across multiple formats can be challenging. In this solution, you will use Snowpark to efficiently process ADaM (Analysis Data Model) and SDTM (Study Data Tabulation Model) datasets directly within Snowflake. This solution template allows you to leverage Snowpark's Python capabilities to read clinical data in multiple formats to perform comprehensive analysis without moving data outside Snowflake's secure environment.

### Overview

This solution demonstrates how to build a complete clinical data processing workflow entirely within Snowflake. You'll process standardized clinical datasets, implementing data ingestion, transformation, and analysis stages.This solution showcases how to build an end-to-end clinical data workflow, including:

* Reading clinical data in multiple formats (SAS .sas7bdat, XPT, JSON)
* Processing ADaM datasets (ADSL, ADAE, ADVS, etc.) using Snowpark
* Creating standardized tables and views for clinical analysis
* Querying combined clinical attributes for insights

### Solution Architecture: Clinical Data Processing in Snowflake

The solution walks through how to:

1. Process Multiple Clinical Data Formats

* **SAS Format (.sas7bdat)**: Process binary SAS files from r4csr ADaM datasets
* **XPT Format (.xpt)**: Handle SAS Transport files from CDISC pilot projects
* **JSON Format (.json)**: Parse standardized JSON clinical data

2. Create Clinical Analytics

* Transform raw clinical data into Snowflake tables
* Build comprehensive views combining subject-level data with clinical events
* Enable efficient querying across multiple datasets

### About the Architecture

* **Data** **Ingestion**: Secure upload of clinical files to Snowflake stages
* **Format** **Processing**: Native handling of SAS, XPT, and JSON formats using Snowpark
* **Analytics** **Layer**: Views and tables optimized for clinical insights
* **Governance**: Built-in security and compliance for regulatory requirements

### Data Sources

* **r4csr** **ADaM** **datasets**: Standardized analysis datasets in SAS format
* **CDISC** **Pilot** **Project**: Official pilot submission package with XPT and JSON formats

### Use Cases

* **Regulatory** **Submissions**: Process clinical data for FDA/EMA submissions
* **Safety** **Analysis**: Analyze adverse events across multiple studies
* **Efficacy** **Analysis**: Combine demographics with clinical outcomes
* **Data** **Integration**: Merge multiple clinical datasets for comprehensive analysis

<!-- ------------------------ -->
## Code Example

### Run the setup script

Run this in a SQL worksheet to create the database, schema, warehouse and stage.

```sql
/*--
Using ADaM/SDTM Data in Snowpark - Setup Script
This script creates all necessary objects for the ADaM/SDTM Data in Snowpark solution
--*/

USE ROLE accountadmin;

-- assign Query Tag to Session. This helps with performance monitoring and troubleshooting
ALTER SESSION SET query_tag = '{"origin":"sf_sit-is","name":"using_adam/sdtm_data_in_snowpark","version":{"major":1,"minor":0},"attributes":{"is_quickstart":1,"source":"sql"}}';


-- Create custom role for ADaM/SDTM Data in Snowpark
CREATE OR REPLACE ROLE adam_sdtm_snowpark_role
    COMMENT = 'Role for ADaM/SDTM Data in Snowpark with Cortex and analytical capabilities';

-- Create warehouse for ADaM/SDTM Data in Snowpark
CREATE OR REPLACE WAREHOUSE adam_sdtm_snowpark_wh
    WAREHOUSE_SIZE = 'xsmall'
    WAREHOUSE_TYPE = 'standard'
    AUTO_SUSPEND = 60
    AUTO_RESUME = TRUE
    INITIALLY_SUSPENDED = TRUE
    COMMENT = 'Warehouse for ADaM/SDTM Data in Snowpark analytics';

-- Grant warehouse usage to custom role
GRANT USAGE ON WAREHOUSE adam_sdtm_snowpark_wh TO ROLE adam_sdtm_snowpark_role;
GRANT OPERATE ON WAREHOUSE adam_sdtm_snowpark_wh TO ROLE adam_sdtm_snowpark_role;

USE WAREHOUSE adam_sdtm_snowpark_wh;


-- Create database and schemas
CREATE DATABASE IF NOT EXISTS adam_sdtm_snowpark_db;
CREATE OR REPLACE SCHEMA adam_sdtm_snowpark_db.analytics;

-- Grant database and schema access to custom role
GRANT USAGE ON DATABASE adam_sdtm_snowpark_db TO ROLE adam_sdtm_snowpark_role;
GRANT USAGE ON SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT USAGE ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;

-- Grant create privileges on schemas
GRANT CREATE TABLE ON SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE VIEW ON SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE STAGE ON SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE FILE FORMAT ON SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE FUNCTION ON SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE CORTEX SEARCH SERVICE ON SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE TABLE ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE VIEW ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE STAGE ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE FILE FORMAT ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE FUNCTION ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE CORTEX SEARCH SERVICE ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT CREATE STREAMLIT ON SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;

-- Grant CORTEX_USER role for Cortex functions access
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE adam_sdtm_snowpark_role;

-- role hierarchy
GRANT ROLE adam_sdtm_snowpark_role TO ROLE sysadmin;

-- Create stage for ADaM/SDTM raw data files
CREATE OR REPLACE STAGE adam_sdtm_snowpark_db.analytics.ADAM_STAGE
    DIRECTORY = (ENABLE = TRUE)
    ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE')
    COMMENT = 'Stage for ADaM/SDTM raw data files';

-- Grant stage access to custom role
GRANT READ ON STAGE adam_sdtm_snowpark_db.analytics.ADAM_STAGE TO ROLE adam_sdtm_snowpark_role;
GRANT WRITE ON STAGE adam_sdtm_snowpark_db.analytics.ADAM_STAGE TO ROLE adam_sdtm_snowpark_role;

-- Grant SELECT privileges on all tables for Cortex Analyst semantic models
GRANT SELECT ON ALL TABLES IN SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT SELECT ON ALL TABLES IN SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT SELECT ON FUTURE TABLES IN SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT SELECT ON FUTURE TABLES IN SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;

-- Grant SELECT privileges on all views for Cortex Analyst semantic models
GRANT SELECT ON ALL VIEWS IN SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT SELECT ON ALL VIEWS IN SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
GRANT SELECT ON FUTURE VIEWS IN SCHEMA adam_sdtm_snowpark_db.public TO ROLE adam_sdtm_snowpark_role;
GRANT SELECT ON FUTURE VIEWS IN SCHEMA adam_sdtm_snowpark_db.analytics TO ROLE adam_sdtm_snowpark_role;
```

Then download the sample ADaM and SDTM files and upload them to the stage, as described in step 2 of the [repository README](https://github.com/Snowflake-Labs/sfguide-getting-started-with-adam-and-sdtm-in-snowpark#readme).

### Read SAS files

Import `notebooks/READ_SAS_FILES.ipynb` from the [repository](https://github.com/Snowflake-Labs/sfguide-getting-started-with-adam-and-sdtm-in-snowpark) into Snowflake Notebooks and run it.

### Reading ADaM Datasets from SAS files in a Snowflake Stage

#### Data Source

This notebook demonstrates reading SAS format (.sas7bdat) ADaM datasets from a Snowflake stage. 

**Data Source**: [r4csr ADaM datasets](https://github.com/elong0527/r4csr/tree/main/data-adam)
- Repository containing standardized ADaM datasets in SAS binary format
- Includes datasets like ADSL (Subject Level), ADAE (Adverse Events), ADVS (Vital Signs), and more
- Data should be downloaded from the above repository and uploaded to the Snowflake stage as described in the README

**Prerequisites**: 
- Data files uploaded to `@ADAM_SDTM_SNOWPARK_DB.ANALYTICS.ADAM_STAGE/sas_datasets/` following the setup instructions in the README

```python
import pandas as pd
import tempfile, os

# We can also use Snowpark for our analyses!
from snowflake.snowpark.context import get_active_session
session = get_active_session()

stage_path = '@adam_sdtm_snowpark_db.analytics.ADAM_STAGE/sas_datasets'

# Add a query tag to the session.This helps with performance monitoring and troubleshooting
session.query_tag = {"origin":"sf_sit-is", 
                     "name":"using_adam_sdtm_data_in_snowpark", 
                     "version":{"major":1, "minor":0},
                     "attributes":{"is_quickstart":1, "source":"notebook"}}
```

```python
def read_sas_from_stage(stage_file_path: str) -> pd.DataFrame:
    """
    Reads a SAS file from a stage and returns a Pandas DataFrame of it.
    """
    ## Get the file in a local temporary dir
    temp_dir = tempfile.TemporaryDirectory()
    session.file.get(
        stage_location = stage_file_path,
        target_directory = temp_dir.name
    )

    ## Read a SAS file using Pandas (and decode bytes)
    df = pd.read_sas(f'{temp_dir.name}/{os.path.basename(stage_file_path)}') \
           .map(lambda x: x.decode('utf-8') if isinstance(x, bytes) else x)

    ## Clean up after ourselves
    temp_dir.cleanup()

    return df
```

```python
adae_df = read_sas_from_stage(stage_file_path = f'{stage_path}/adae.sas7bdat')

adae_df

# adsl_df = read_sas_from_stage(stage_file_path = f'{stage_path}/adsl.sas7bdat')

# adsl_df
```

#### Create ADaM Datasets as Snowflake Tables

```python
adam_datasets = session.sql(f"LIST {stage_path};").collect()

for dataset in adam_datasets:
    dataset_name = dataset.name.replace('adam_stage/sas_datasets/', '')

    ## Read in Dataset
    df = read_sas_from_stage(stage_file_path = f'{stage_path}/{dataset_name}')
    ## Convert to Snowpark DataFrame
    snowpark_df = session.create_dataframe(df)

    ## Create Table
    table_name = f"adam_sdtm_snowpark_db.analytics.{dataset_name.replace('.sas7bdat', '').upper()}"
    print(f'Creating Table: {table_name}')
    snowpark_df.write.mode("overwrite").save_as_table(table_name)
```

#### Create View of the Data

```sql
USE ADAM_SDTM_SNOWPARK_DB.ANALYTICS;

CREATE OR REPLACE VIEW VW_FLAT_SUBJECT_ANALYSIS AS

WITH
-- ====================================================================
-- CTE 1: Aggregate Adverse Event (ADAE) Data
-- Summarize AEs for each subject: count of total AEs and serious AEs.
-- ====================================================================
ADAE_agg AS (
    SELECT
        STUDYID,
        USUBJID,
        COUNT(*) AS TOTAL_AE_COUNT,
        SUM(CASE WHEN AESER = 'Y' THEN 1 ELSE 0 END) AS SERIOUS_AE_COUNT
    FROM
        ADAE
    GROUP BY
        STUDYID, USUBJID
),

-- ====================================================================
-- CTE 2: Aggregate Vital Signs (ADVS) Data
-- Pivot to get baseline Systolic/Diastolic blood pressure on one row.
-- ABLFL = 'Y' is the standard ADaM flag for baseline records.
-- ====================================================================
ADVS_agg AS (
    SELECT
        STUDYID,
        USUBJID,
        MAX(CASE WHEN PARAMCD = 'SYSBP' THEN AVAL ELSE NULL END) AS BASELINE_SYSBP,
        MAX(CASE WHEN PARAMCD = 'DIABP' THEN AVAL ELSE NULL END) AS BASELINE_DIABP,
        MAX(CASE WHEN PARAMCD = 'PULSE' THEN AVAL ELSE NULL END) AS BASELINE_PULSE
    FROM
        ADVS
    WHERE
        ABLFL = 'Y' -- Filter for baseline records only
    GROUP BY
        STUDYID, USUBJID
),

-- ====================================================================
-- CTE 3: Aggregate Lab Chemistry (ADLBC) Data
-- Pivot to get baseline values for key lab parameters.
-- This pattern can be repeated for ADLBH (Hematology) as well.
-- ====================================================================
ADLBC_agg AS (
    SELECT
        STUDYID,
        USUBJID,
        MAX(CASE WHEN PARAMCD = 'ALT'  THEN AVAL ELSE NULL END) AS BASELINE_ALT,
        MAX(CASE WHEN PARAMCD = 'AST'  THEN AVAL ELSE NULL END) AS BASELINE_AST,
        MAX(CASE WHEN PARAMCD = 'BILI' THEN AVAL ELSE NULL END) AS BASELINE_BILI,
        MAX(CASE WHEN PARAMCD = 'CREAT'THEN AVAL ELSE NULL END) AS BASELINE_CREAT
    FROM
        ADLBC
    WHERE
        ABLFL = 'Y'
    GROUP BY
        STUDYID, USUBJID
),

-- ====================================================================
-- CTE 4: Aggregate ADAS-Cog Score (ADQSADAS) Data
-- Get baseline score and change from baseline at a key visit (e.g., Week 24)
-- ====================================================================
ADQSADAS_agg AS (
    SELECT
        STUDYID,
        USUBJID,
        MAX(CASE WHEN ABLFL = 'Y' THEN AVAL ELSE NULL END) AS BASELINE_ADAS_SCORE,
        MAX(CASE WHEN AVISIT = 'WEEK 24' THEN CHG ELSE NULL END) AS WEEK_24_ADAS_CHANGE
    FROM
        ADQSADAS
    WHERE
        PARAMCD = 'ADASTOT' -- Assuming 'ADASTOT' is the total score parameter
    GROUP BY
        STUDYID, USUBJID
),

-- ====================================================================
-- CTE 5: Get Time-to-Event (ADTTE) Data
-- Assuming one primary endpoint per subject (e.g., Progression-Free Survival)
-- If a subject has multiple event types, you may need to pivot here as well.
-- ====================================================================
ADTTE_primary AS (
    SELECT
        STUDYID,
        USUBJID,
        AVAL AS TIME_TO_EVENT_MONTHS,
        CNSR AS EVENT_CENSOR_FLAG -- 0=Event, 1=Censored
    FROM
        ADTTE
    WHERE
        PARAMCD = 'PFS' -- Primary analysis parameter for Progression-Free Survival
)

-- ====================================================================
-- FINAL SELECT: Join all aggregated data to the subject-level (ADSL) table
-- ====================================================================
SELECT
    -- Key subject-level data from ADSL
    adsl.STUDYID,
    adsl.USUBJID,
    adsl.ARM,
    adsl.AGE,
    adsl.SEX,
    adsl.RACE,
    adsl.SAFFL,  -- Safety Population Flag
    adsl.ITTFL,  -- Intent-to-Treat Population Flag
    
    -- Data from Adverse Events (ADAE_agg)
    COALESCE(ae.TOTAL_AE_COUNT, 0) AS TOTAL_AE_COUNT,
    COALESCE(ae.SERIOUS_AE_COUNT, 0) AS SERIOUS_AE_COUNT,
    
    -- Data from Vital Signs (ADVS_agg)
    vs.BASELINE_SYSBP,
    vs.BASELINE_DIABP,
    vs.BASELINE_PULSE,
    
    -- Data from Lab Chemistry (ADLBC_agg)
    lb.BASELINE_ALT,
    lb.BASELINE_AST,
    lb.BASELINE_BILI,
    lb.BASELINE_CREAT,
    
    -- Data from Questionnaire (ADQSADAS_agg)
    qs.BASELINE_ADAS_SCORE,
    qs.WEEK_24_ADAS_CHANGE,
    
    -- Data from Time-to-Event (ADTTE_primary)
    tte.TIME_TO_EVENT_MONTHS,
    tte.EVENT_CENSOR_FLAG

FROM
    ADSL adsl
    
LEFT JOIN ADAE_agg         ae  ON adsl.STUDYID = ae.STUDYID  AND adsl.USUBJID = ae.USUBJID
LEFT JOIN ADVS_agg         vs  ON adsl.STUDYID = vs.STUDYID  AND adsl.USUBJID = vs.USUBJID
LEFT JOIN ADLBC_agg        lb  ON adsl.STUDYID = lb.STUDYID  AND adsl.USUBJID = lb.USUBJID
LEFT JOIN ADQSADAS_agg     qs  ON adsl.STUDYID = qs.STUDYID  AND adsl.USUBJID = qs.USUBJID
LEFT JOIN ADTTE_primary    tte ON adsl.STUDYID = tte.STUDYID AND adsl.USUBJID = tte.USUBJID;
```

```sql
-- ====================================================================
-- Adverse Events by Subject, Treatment Arm, & Age with Blood Pressure
-- ====================================================================
USE ADAM_SDTM_SNOWPARK_DB.ANALYTICS;

SELECT 
    USUBJID,
    ARM,
    AGE,
    TOTAL_AE_COUNT,
    BASELINE_SYSBP
FROM 
    VW_FLAT_SUBJECT_ANALYSIS
WHERE
    SAFFL = 'Y';
```

```python
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

df = example_query.to_pandas()

colors = {
    'Placebo': 'blue',
    'Xanomeline High Dose': 'red',
    'Xanomeline Low Dose': 'orange'
}
color_list = [colors[group] for group in df['ARM']]


ax = df.plot.scatter('BASELINE_SYSBP',
                'TOTAL_AE_COUNT',
                     # c='AGE',
                c=color_list,
                grid=True)


legend_handles = [
    mpatches.Patch(color=colors['Placebo'], label='Placebo'),
    mpatches.Patch(color=colors['Xanomeline High Dose'], label='Xanomeline High Dose'),
    mpatches.Patch(color=colors['Xanomeline Low Dose'], label='Xanomeline Low Dose'),
]
ax.legend(handles=legend_handles,
          loc='upper left')

plt.show()
```

### Read XPT files

Import `notebooks/READ_XPT_FILES.ipynb` and run it.

### Reading ADaM Datasets from XPT/JSON files in a Snowflake Stage

#### Data Source

This notebook demonstrates reading ADaM datasets in XPT (SAS Transport) and JSON formats from a Snowflake stage.

**Data Source**: [CDISC Pilot Project](https://github.com/cdisc-org/sdtm-adam-pilot-project/tree/master/updated-pilot-submission-package/900172/m5/datasets/cdiscpilot01/analysis/adam/datasets)
- Official CDISC pilot submission package containing standardized clinical trial data
- Datasets available in both SAS Transport (XPT) and JSON formats
- Follows CDISC standards for clinical data interchange
- Data should be downloaded from the above repository and uploaded to the Snowflake stage as described in the README

**Prerequisites**: 
- XPT files uploaded to `@ADAM_SDTM_SNOWPARK_DB.ANALYTICS.ADAM_STAGE/xpt_datasets/`
- JSON files uploaded to `@ADAM_SDTM_SNOWPARK_DB.ANALYTICS.ADAM_STAGE/json_datasets/`
- Both should follow the setup instructions in the README

```python
import pandas as pd
import tempfile, os, json

# We can also use Snowpark for our analyses!
from snowflake.snowpark.context import get_active_session
session = get_active_session()

xpt_stage_path = '@ADAM_SDTM_SNOWPARK_DB.ANALYTICS.ADAM_STAGE/xpt_datasets'
json_stage_path = '@ADAM_SDTM_SNOWPARK_DB.ANALYTICS.ADAM_STAGE/json_datasets'

# Add a query tag to the session.This helps with performance monitoring and troubleshooting
session.query_tag = {"origin":"sf_sit-is", 
                     "name":"using_adam_sdtm_data_in_snowpark", 
                     "version":{"major":1, "minor":0},
                     "attributes":{"is_quickstart":1, "source":"notebook"}}
```

```python
def read_xpt_from_stage(stage_file_path: str) -> pd.DataFrame:
    """
    Reads a SAS file from a stage and returns a Pandas DataFrame of it.
    """
    ## Get the file in a local temporary dir
    temp_dir = tempfile.TemporaryDirectory()
    session.file.get(
        stage_location = stage_file_path,
        target_directory = temp_dir.name
    )

    ## Read a SAS file using Pandas (and decode bytes)
    df = pd.read_sas(f'{temp_dir.name}/{os.path.basename(stage_file_path)}') \
           .map(lambda x: x.decode('utf-8') if isinstance(x, bytes) else x)

    ## Clean up after ourselves
    temp_dir.cleanup()

    return df
```

```python
def read_json_from_stage(stage_file_path: str) -> pd.DataFrame:
    """
    Reads a SAS file from a stage and returns a Pandas DataFrame of it.
    """
    ## Get the file in a local temporary dir
    temp_dir = tempfile.TemporaryDirectory()
    session.file.get(
        stage_location = stage_file_path,
        target_directory = temp_dir.name
    )

    ## Parse unique JSON format for columns and rows
    data = []
    with open(f"{temp_dir.name}/{os.path.basename(stage_file_path)}") as json_data:
        entry = json.load(json_data)
        data.append(entry)
    col_names = [x['name'] for x in data[0]['columns']]
    df = pd.DataFrame(data[0]['rows'], columns=col_names)

    ## Clean up after ourselves
    temp_dir.cleanup()
    return df
```

```python
adae_xpt_df = read_xpt_from_stage(stage_file_path = f'{xpt_stage_path}/adae.xpt')

adae_xpt_df
```

```python
adae_json_df = read_json_from_stage(stage_file_path = f'{json_stage_path}/adae.json')

adae_json_df
```

<!-- ------------------------ -->
## Get Started

- [fork notebook](https://github.com/Snowflake-Labs/sfguide-getting-started-with-adam-and-sdtm-in-snowpark)
