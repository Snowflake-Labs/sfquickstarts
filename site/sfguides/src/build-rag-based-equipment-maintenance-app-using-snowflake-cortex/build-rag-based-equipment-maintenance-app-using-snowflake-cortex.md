id: build-rag-based-equipment-maintenance-app-using-snowflake-cortex
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/solution-center/certification/community-sourced, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/build, snowflake-site:taxonomy/snowflake-feature/cortex-llm-functions, snowflake-site:taxonomy/snowflake-feature/cortex-search, snowflake-site:taxonomy/snowflake-feature/snowflake-intelligence, snowflake-site:taxonomy/industry/manufacturing
language: en
summary: Build an equipment maintenance agent with RAG, Cortex Search and Snowflake Cortex for intelligent troubleshooting and manuals search.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
author: Ryan Ellis, Tim Long


# Build a RAG-Based Equipment Maintenance Agent Using Snowflake Cortex
<!-- ------------------------ -->
## Overview


By completing this guide, you will be able to go from downloaded maintenance manuals to an AI agent that can help your organization optimize the downtime experienced on your manufacturing equipment.

Here is a summary of what you will be able to learn in each step by following this quickstart:

- **Setup Environment**: Use stages and tables to ingest and organize raw data from repair manuals into Snowflake
- **Data Engineering**: Use Snowflake's native AI functions to parse the PDF manuals with AI_PARSE_DOCUMENT, split them into chunks with SPLIT_TEXT_RECURSIVE_CHARACTER, and index them with a Cortex Search Service. No Python UDFs, PDF libraries, or embedding code required.
- **LLM Generated Repair Logs**: Load simulated repair logs into a table and index them with a second Cortex Search Service
- **Create the Agent**: Create a Cortex Agent that searches both the repair manuals and the repair logs, and test it from SQL
- **Chat in Snowflake CoWork**: Make the agent available to your technicians in Snowflake CoWork and ask it a repair question

**[AI Functions](https://docs.snowflake.com/en/user-guide/snowflake-cortex/aisql)**: SQL functions that use large language models (LLMs) to parse documents, and to understand, query, translate, summarize, and generate free-form text.

**[Cortex Search](https://www.snowflake.com/en/blog/cortex-search-ai-hybrid-search/)**: A fully managed hybrid (vector and keyword) search engine over your text data, built for Retrieval Augmented Generation (RAG) and enterprise search.

**Cortex Agents and Snowflake CoWork**: A Cortex Agent plans how to answer a question, uses tools such as Cortex Search to find the data it needs, and writes the response. [Snowflake CoWork](https://docs.snowflake.com/en/user-guide/snowflake-cortex/snowflake-cowork/deploy-agents) (formerly Snowflake Intelligence) is the chat interface at [ai.snowflake.com](https://ai.snowflake.com) where your users talk to those agents.

![Snowflake AI platform](assets/cortex.png)

### What You'll Build

In this quickstart, you will build a document-based RAG pipeline using Snowflake Cortex AI functions to parse repair manuals and split them into searchable chunks. You will then create a Cortex Search Service over the processed documents and build a Cortex Agent that technicians can access through Snowflake CoWork to ask questions and receive repair instructions grounded in the manuals.

### What You'll Learn

- How to parse PDF's on a stage into Markdown with AI_PARSE_DOCUMENT
- How to chunk text for retrieval with SPLIT_TEXT_RECURSIVE_CHARACTER
- How to create a Cortex Search Service and test it with SEARCH_PREVIEW
- How to create a Cortex Agent that searches the repair manuals and repair logs
- How to chat with the agent in Snowflake CoWork

### Prerequisites

- A Snowflake account, if you do not have a Snowflake account, you can register for a [free trial account](https://signup.snowflake.com/?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_cta=developer-guides).
- A Snowflake account login with ACCOUNTADMIN role. If you have this role in your environment, you may choose to use it. If not, you will need to 1) Register for a free trial, 2) Use a different role that has the ability to create database, schema, tables, stages and Cortex Search Services OR 3) Use an existing database and schema in which you are able to create the mentioned objects.
- Snowflake Enterprise Edition or higher, in a region that supports [Adaptive Warehouses](https://docs.snowflake.com/en/user-guide/warehouses-adaptive), to use the adaptive warehouse in this guide. On Standard Edition, or in a region without Adaptive Warehouses, use the standard warehouse shown in the Setup Environment section instead.

### What You'll Need

- Access to [Git](https://git-scm.com/book/en/v2/Getting-Started-Installing-Git) for source code (optional)
- The four OTTO repair manuals, from the GitHub repository or the download links in the Get Started section

### Vocabulary

- **LLM**: Large Language Model
- **RAG**: Retrieval-Augmented Generation
- **Chunk**: A short section of a document, sized so it can be searched and passed to an LLM as context
- **Cortex Search Service**: A Snowflake object that indexes a text column for low-latency hybrid (vector and keyword) search
- **Cortex Agents** are intelligent applications that combine instructions, reasoning and data-access tools to answer questions and complete tasks. An agent can determine which tools to use, retrieve relevant information from sources such as Cortex Search, synthesize the results and provide a grounded response.
- **Snowflake CoWork** is the conversational interface where users interact with Cortex Agents using natural-language questions. In this quickstart, technicians use CoWork to ask about equipment problems and receive troubleshooting and repair guidance based on the maintenance manuals and historical repair logs.

> 
> IMPORTANT: Before proceeding, make sure you have the correct access to CORTEX as described [here](https://docs.snowflake.com/user-guide/snowflake-cortex/llm-functions#required-privileges). If the agent's models are not available in your region, enable [cross-region inference](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference) so your account can use models from other regions.

<!-- ------------------------ -->
## Setup Environment


### Create Tables, Load Data and Setup Stages

Log into [Snowsight](https://docs.snowflake.com/en/user-guide/ui-snowsight.html#) using your credentials to create tables, setup Snowflake internal stages, and load repair manuals.

> 
> IMPORTANT:
>
> - If you use different names for objects created in this section, be sure to update scripts and code in the following sections accordingly.
>
> - For each SQL script block below, select all the statements in the block and execute them top to bottom.

Run the following SQL commands to create the [warehouse](https://docs.snowflake.com/en/sql-reference/sql/create-warehouse.html), [database](https://docs.snowflake.com/en/sql-reference/sql/create-database.html) and [schema](https://docs.snowflake.com/en/sql-reference/sql/create-schema.html).

```sql
USE ROLE ACCOUNTADMIN;

CREATE OR REPLACE ADAPTIVE WAREHOUSE AD_WH
    WITH MAX_QUERY_PERFORMANCE_LEVEL = MEDIUM
         QUERY_THROUGHPUT_MULTIPLIER = 2;

-- Standard Edition, or a region without Adaptive Warehouses? Use a standard warehouse instead:
-- CREATE OR REPLACE WAREHOUSE AD_WH WAREHOUSE_SIZE = MEDIUM AUTO_SUSPEND = 300;

CREATE OR REPLACE DATABASE LLM;

CREATE OR REPLACE SCHEMA RAG;

USE LLM.RAG;
```

Create the internal stage for loading repair manuals into. AI_PARSE_DOCUMENT reads files from a stage, and the directory table lets us list the files we upload.

```sql
CREATE OR REPLACE STAGE REPAIR_MANUALS
    DIRECTORY = (ENABLE = TRUE)
    ENCRYPTION = (TYPE = 'SNOWFLAKE_SSE');
```

Your snowflake environment is now ready to start loading files, creating tables, and turning your input data into a searchable knowledge base.

<!-- ------------------------ -->
## Get Started


This section covers cloning of the GitHub repository and downloading the needed repair manuals.

### Clone GitHub Repository (Optional)

If you have GIT installed and want to clone the repo.
The very first step is to clone the [GitHub repository](https://github.com/Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex). This repository contains all the code and files you will need to successfully complete this QuickStart Guide.

Using HTTPS:

```shell
git clone https://github.com/Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex.git
```

OR, using SSH:

```shell
git clone git@github.com:Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex.git
```

If you do not have GIT installed you can download the four repair manuals needed below

[Otto 1500][1500]

[1500]: https://github.com/Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex/blob/main/Ai%20Maintenance/Repair%20Manuals/OPERATION%20AND%20MAINTENANCE%20MANUAL%20OTTO%201500%20V2.pdf

[Otto 600][600]

[600]: https://github.com/Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex/blob/main/Ai%20Maintenance/Repair%20Manuals/OTTO-600-workflows-data-sheet.pdf

[Otto 100][100]

[100]: https://github.com/Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex/blob/main/Ai%20Maintenance/Repair%20Manuals/OPERATION%20AND%20MAINTENANCEMANUALOTTO%20100%20V2.4.pdf

[Lifter][lifter]

[lifter]: https://github.com/Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex/blob/main/Ai%20Maintenance/Repair%20Manuals/OTTO%20Lifter%20MkIV%20-%20OMM-000108%20Operation%20and%20maintenance%20manual.pdf

At this point you should have four repair manuals and the needed data structures to begin data engineering work on the solution.

In the following section you will use Snowflake's native AI functions and Cortex Search to parse, chunk and index the PDF's you just downloaded.

1) Upload PDF's to the internal stage created in step 2.
2) Parse the PDF's into Markdown, one row per page, with AI_PARSE_DOCUMENT.
3) Split each page into chunks with SPLIT_TEXT_RECURSIVE_CHARACTER.
4) Create a Cortex Search Service over the repair manual chunks.
5) Load the repair logs and create a second Cortex Search Service over them.
6) Create a Cortex Agent that uses both search services, and chat with it in Snowflake CoWork.

### Upload Repair Manuals to Snowflake

1) From your snowsight UI, click **Data -> Databases**. Then click LLM and then RAG.

![Schema](assets/schema.png)
2) Click on Stages and then Repair Manuals. You will see a screen to add files to your stage

![Stage](assets/stage.png)
3) Click the blue + Files button in the top right and browse to where you downloaded the repair manuals. Once uploaded it should look like this.

![StageFinal](assets/stagefinal.png)

4) Refresh the stage's directory table so it sees the uploaded files, and confirm all four manuals are listed.

```sql
USE LLM.RAG;

USE WAREHOUSE AD_WH;

ALTER STAGE REPAIR_MANUALS REFRESH;

SELECT relative_path, size FROM DIRECTORY(@REPAIR_MANUALS);
```

<!-- ------------------------ -->
## Data Engineering


Now we will turn the PDF's we just uploaded into a searchable knowledge base, entirely in SQL. Three native functions replace what used to take a Python UDF, a PDF library, hand-written chunking logic, and an embedding table:

1) **AI_PARSE_DOCUMENT** reads each PDF from the stage and returns every page as Markdown, keeping headings and tables intact.
2) **SPLIT_TEXT_RECURSIVE_CHARACTER** splits each page into overlapping chunks.
3) **Cortex Search** embeds the chunks and serves hybrid (vector and keyword) search over them.

> 
> IMPORTANT: Run the SQL in this and the following sections in the same Snowsight worksheet. The `$prompt`, `$manuals_request` and `$logs_request` session variables only exist in the worksheet session where you set them.

### Parse the Repair Manuals with AI_PARSE_DOCUMENT

We use `LAYOUT` mode so tables and headings come through as Markdown, and `page_split` so every page comes back separately. That lets us cite the page an answer came from.

```sql
----------------------------------------------------------------------
-- Parse each PDF into Markdown, one row per page
----------------------------------------------------------------------
CREATE OR REPLACE TABLE repair_manuals_parsed AS
SELECT
    relative_path AS file_name,
    AI_PARSE_DOCUMENT(
        TO_FILE('@REPAIR_MANUALS', relative_path),
        {'mode': 'LAYOUT', 'page_split': TRUE}
    ) AS parsed
FROM DIRECTORY(@REPAIR_MANUALS)
WHERE relative_path ILIKE '%.pdf';

CREATE OR REPLACE TABLE repair_manuals_pages AS
SELECT
    file_name,
    p.value:index::INT + 1 AS page_number,
    p.value:content::STRING AS page_content
FROM repair_manuals_parsed,
    LATERAL FLATTEN(input => parsed:pages) p;

--Validate
SELECT file_name, COUNT(*) AS pages FROM repair_manuals_pages GROUP BY file_name;
```

AI_PARSE_DOCUMENT returns a JSON object with a `pages` array, and `LATERAL FLATTEN` turns that array into one row per page. The page `index` starts at 0, so we add 1 to match the page numbers printed in the manuals. Parsing all four manuals takes a couple of minutes.

### Chunk the Repair Manuals with SPLIT_TEXT_RECURSIVE_CHARACTER

Next we split each page into chunks of up to 1500 characters, with 250 characters of overlap so a step that spans two chunks is not lost. The `'markdown'` format prefers to split at Markdown headings and block boundaries before falling back to paragraphs and lines. For these manuals, every chunk stays under the 512 token window of the default Cortex Search embedding model.

```sql
----------------------------------------------------------------------
-- Chunk each page into ~1500 character chunks with 250 characters of overlap
----------------------------------------------------------------------
CREATE OR REPLACE TABLE repair_manuals_chunks AS
SELECT
    file_name,
    page_number,
    c.index + 1 AS chunk_number,
    c.value::STRING AS chunk_text,
    CONCAT('Repair manual [', file_name, '], page ', page_number, ': ', c.value::STRING) AS search_text
FROM repair_manuals_pages,
    LATERAL FLATTEN(input => SNOWFLAKE.CORTEX.SPLIT_TEXT_RECURSIVE_CHARACTER(page_content, 'markdown', 1500, 250)) c
WHERE LENGTH(page_content) > 0;

--Validate
SELECT * FROM repair_manuals_chunks LIMIT 10;
```

The `search_text` column prefixes every chunk with the manual it came from. A question like "OTTO 1500 is not driving straight" can then match pages of the OTTO 1500 manual even when the page itself never mentions the model name.

### Create a Cortex Search Service

Now lets create our first Cortex Search Service. It embeds the `search_text` column, builds the search index, and checks for changes to `repair_manuals_chunks` on the `TARGET_LAG` schedule. The columns in the `AS` query are the ones we can return with each result.

```sql
----------------------------------------------------------------------
-- Create a Cortex Search Service over the manual chunks
-- (it embeds the text, builds a hybrid vector + keyword index, and refreshes on TARGET_LAG)
----------------------------------------------------------------------
CREATE OR REPLACE CORTEX SEARCH SERVICE repair_manuals_search
    ON search_text
    ATTRIBUTES file_name
    WAREHOUSE = AD_WH
    TARGET_LAG = '1 hour'
    AS (
        SELECT search_text, chunk_text, file_name, page_number, chunk_number
        FROM repair_manuals_chunks
    );
```

Lets test the search service with [SEARCH_PREVIEW](https://docs.snowflake.com/en/sql-reference/functions/search_preview-snowflake-cortex), a SQL function intended for testing a search service. SEARCH_PREVIEW only accepts a constant request, so we build the JSON request once and store it in a session variable.

```sql
----------------------------------------------------------------------
-- Test retrieval: which manual pages best match the question?
----------------------------------------------------------------------
SET prompt = 'OTTO 1500 agv is not driving straight.  How do I troubleshoot and resolve this issue?';

-- SEARCH_PREVIEW needs a constant request, so build the JSON request once into a session variable
SET manuals_request = (SELECT OBJECT_CONSTRUCT('query', $prompt, 'columns', ['file_name', 'page_number', 'chunk_text'], 'limit', 5)::STRING);

SELECT
    r.value:file_name::STRING AS file_name,
    r.value:page_number::INT AS page_number,
    r.value:chunk_text::STRING AS chunk_text
FROM TABLE(FLATTEN(PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
    'LLM.RAG.REPAIR_MANUALS_SEARCH',
    $manuals_request
))['results'])) r;
```

You should see the five most relevant pages of the OTTO 1500 manual, such as the troubleshooting table and the pendant drive test. It should look like this

![Validate](assets/validate.png)

The search service returns the pages of the manuals that best match the question. In a moment we will give a Cortex Agent access to this service, so it can find these pages on its own.

<!-- ------------------------ -->
## LLM Generated Repair logs

Since we do not have genuine repair logs for our little robot, we used Snowflake Cortex to create them. We will store them in a native Snowflake table, and index them with a second Cortex Search Service.

### Create Table for Repair Logs

Run the following SQl commands to create a table for the repair logs.

```sql
----------------------------------------------------------------------
-- Create a table to represent equipment repair logs
----------------------------------------------------------------------  
CREATE OR REPLACE TABLE repair_logs (
    date_reported datetime, 
    equipment_model string,
    equipment_id string,
    problem_reported string,
    resolution_notes string
);
```

With the table created, we now have a place to store our AI generated repair logs.  Run the below SQL command to load the AI generated repair logs.

```sql
----------------------------------------------------------------------
-- Load (simulated) repair logs.
----------------------------------------------------------------------  
INSERT INTO repair_logs (date_reported, equipment_model, equipment_id, problem_reported, resolution_notes) VALUES
('2026-03-23 08:42:48', 'Otto Forklift', 'AGV-010', 'Vision System Calibration Error', 'Recalibrated the vision system and replaced damaged image sensors. Tested object recognition accuracy.'),
('2026-09-30 04:42:47', 'Otto 100', 'AGV-011', 'Wireless Receiver Malfunction', 'Replaced faulty wireless receiver and updated communication protocols. Ensured robust signal reception.'),
('2026-09-27 05:01:16', 'Otto Forklift', 'AGV-006', 'Inadequate Lifting Force', 'Adjusted the hydraulic pressure settings and replaced weak hydraulic pistons. Tested lifting capacity with maximum load.'),
('2026-02-16 09:42:31', 'Otto 1500', 'AGV-001', 'Hydraulic System Overpressure', 'Adjusted hydraulic system and replaced faulty pressure valves. Ensured safe and stable operation.'),
('2026-10-29 23:44:57', 'Otto 600', 'AGV-003', 'Erratic Forklift Movement', 'Repaired damaged forklift steering components and recalibrated steering controls. Ensured smooth and accurate movement.'),
('2026-11-21 18:35:09', 'Otto 600', 'AGV-002', 'Motor Torque Fluctuations', 'Replaced worn motor brushes and serviced motor components. Calibrated motor for consistent torque output.'),
('2026-07-04 14:22:33', 'Otto Forklift', 'AGV-005', 'Control Software Hangs', 'Diagnosed software hanging issue, optimized system resources, and applied software updates. Conducted stress tests for reliability.'),
('2026-11-13 21:16:49', 'Otto 1500', 'AGV-004', 'Path Deviation in Navigation', 'Updated navigation algorithms and recalibrated wheel encoders. Performed path accuracy tests in different layouts.'),
('2026-08-10 10:55:43', 'Otto 100', 'AGV-012', 'Steering Response Delay', 'Diagnosed and fixed the delay in steering response. Calibrated the steering system for immediate and accurate response.'),
('2026-05-15 16:11:28', 'Otto Forklift', 'AGV-009', 'Unresponsive Touch Panel', 'Replaced the touch panel and updated the interface software. Tested for user interaction and responsiveness.'),
('2026-08-31 02:54:20', 'Otto 100', 'AGV-003', 'Charging System Inefficiency', 'Upgraded the charging system components and optimized charging algorithms for faster and more efficient charging.'),
('2026-10-05 20:24:19', 'Otto Forklift', 'AGV-008', 'Payload Sensor Inaccuracy', 'Calibrated payload sensors and replaced defective units. Ensured accurate load measurement and handling.'),
('2026-02-19 22:29:24', 'Otto 1500', 'AGV-009', 'Cooling Fan Malfunction', 'Replaced malfunctioning cooling fans and cleaned air vents. Tested under load to ensure effective heat dissipation.'),
('2026-05-29 15:09:15', 'Otto 100', 'AGV-011', 'Drive Motor Overheating', 'Serviced drive motors and replaced worn components. Improved motor cooling and monitored temperature during operation.'),
('2026-04-30 01:03:03', 'Otto 600', 'AGV-002', 'Laser Scanner Inaccuracy', 'Calibrated laser scanners and updated scanning software. Ensured precise environmental mapping and obstacle detection.'),
('2026-03-14 13:15:52', 'Otto Forklift', 'AGV-006', 'Conveyor Belt Misalignment', 'Realigned the conveyor belt and adjusted tension settings. Conducted operational tests for smooth and consistent movement.'),
('2026-11-14 08:11:58', 'Otto 1500', 'AGV-012', 'Forklift Sensor Misalignment', 'Realigned forklift sensors and calibrated for precise object positioning and handling.'),
('2026-11-24 22:35:13', 'Otto 600', 'AGV-008', 'Erratic Forklift Movement', 'Repaired damaged forklift steering components and recalibrated steering controls. Ensured smooth and accurate movement.'),
('2026-09-20 08:08:16', 'Otto 100', 'AGV-007', 'Hydraulic System Overpressure', 'Adjusted hydraulic system pressure settings and replaced faulty pressure valves. Ensured safe and stable operation.'),
('2026-10-20 00:37:29', 'Otto 600', 'AGV-003', 'Forklift Sensor Misalignment', 'Performed alignment on forklift sensors and calibrated for precise object positioning and handling.'),
('2026-08-20 12:49:44', 'Otto 1500', 'AGV-008', 'Control Software Hangs', 'Diagnosed software hanging issue, optimized system resources, and applied software updates. Conducted stress tests for reliability.'),
('2026-07-08 03:37:26', 'Otto 1500', 'AGV-002', 'Wireless Receiver Malfunction', 'Replaced faulty wireless receiver and updated communication protocols. Ensured robust signal reception.'),
('2026-10-12 09:05:07', 'Otto 1500', 'AGV-001', 'Laser Scanner Inaccuracy', 'Calibrated laser scanners and updated scanning software. Ensured precise environmental mapping and obstacle detection.'),
('2026-03-12 19:28:34', 'Otto 1500', 'AGV-008', 'Hydraulic System Overpressure', 'Adjusted hydraulic system pressure settings and replaced faulty pressure valves. Ensured safe and stable operation.'),
('2026-01-19 23:10:03', 'Otto 600', 'AGV-006', 'Inconsistent Conveyor Speed', 'Repaired gearbox in conveyor attachment and adjusted speed control settings. Verified consistent conveyor operation.'),
('2026-06-29 20:02:38', 'Otto 600', 'AGV-002', 'Battery Overheating', 'Replaced faulty battery cells and improved battery ventilation system. Monitored temperature during charging and operation.'),
('2026-05-09 23:19:03', 'Otto 600', 'AGV-011', 'Inconsistent Conveyor Speed', 'Repaired gearbox in conveyor attachment and adjusted speed control settings. Verified consistent conveyor operation.'),
('2026-06-09 17:56:51', 'Otto Forklift', 'AGV-002', 'Motor Torque Fluctuations', 'Replaced worn motor brushes and serviced motor components. Calibrated motor for consistent torque output.'),
('2026-03-02 09:21:22', 'Otto 1500', 'AGV-004', 'Payload Sensor Inaccuracy', 'Calibrated payload sensors and replaced defective units. Ensured accurate load measurement and handling.'),
('2026-07-16 00:00:54', 'Otto 1500', 'AGV-003', 'Drive Motor Overheating', 'Serviced drive motors and replaced worn components. Improved motor cooling and monitored temperature during operation.'),
('2026-02-28 12:48:29', 'Otto 600', 'AGV-001', 'Inadequate Lifting Force', 'Adjusted the hydraulic pressure settings and replaced weak hydraulic pistons. Tested lifting capacity with maximum load.'),
('2026-10-10 23:04:35', 'Otto Forklift', 'AGV-010', 'Unresponsive Touch Panel', 'Replaced the touch panel and updated the interface software. Tested for user interaction and responsiveness.'),
('2026-08-01 13:37:16', 'Otto 600', 'AGV-004', 'Cooling Fan Malfunction', 'Replaced malfunctioning cooling fans and cleaned air vents. Tested under load to ensure effective heat dissipation.'),
('2026-05-10 17:48:27', 'Otto Forklift', 'AGV-005', 'Battery Overheating', 'Replaced faulty battery cells and improved battery ventilation system. Monitored temperature during charging and operation.'),
('2026-02-05 12:37:50', 'Otto Forklift', 'AGV-010', 'Charging System Inefficiency', 'Upgraded the charging system components and optimized charging algorithms for faster and more efficient charging.'),
('2026-08-24 15:29:05', 'Otto 600', 'AGV-012', 'Inconsistent Conveyor Speed', 'Repaired gearbox in conveyor attachment and adjusted speed control settings. Verified consistent conveyor operation.'),
('2026-03-28 02:59:06', 'Otto Forklift', 'AGV-011', 'Inadequate Lifting Force', 'Adjusted the hydraulic pressure settings and replaced weak hydraulic pistons. Tested lifting capacity with maximum load.'),
('2026-08-07 20:55:21', 'Otto 600', 'AGV-007', 'Cooling Fan Malfunction', 'Replaced malfunctioning cooling fans and cleaned air vents. Tested under load to ensure effective heat dissipation.'),
('2026-05-24 15:45:35', 'Otto 600', 'AGV-008', 'Charging System Inefficiency', 'Upgraded the charging system components and optimized charging algorithms for faster and more efficient charging.'),
('2026-08-06 21:27:28', 'Otto Forklift', 'AGV-008', 'Path Deviation in Navigation', 'Updated navigation algorithms and recalibrated wheel encoders. Performed path accuracy tests in different layouts.'),
('2026-02-18 15:41:59', 'Otto 1500', 'AGV-002', 'Battery Overheating', 'Replaced faulty battery cells and improved battery ventilation system. Monitored temperature during charging and operation.'),
('2026-08-11 11:55:51', 'Otto Forklift', 'AGV-003', 'Charging System Inefficiency', 'Upgraded the charging system components and optimized charging algorithms for faster and more efficient charging.'),
('2026-11-11 14:43:55', 'Otto 100', 'AGV-001', 'Charging System Inefficiency', 'Upgraded the charging system components and optimized charging algorithms for faster and more efficient charging.'),
('2026-02-17 09:23:34', 'Otto 600', 'AGV-001', 'Control Software Hangs', 'Diagnosed software hanging issue, optimized system resources, and applied software updates. Conducted stress tests for reliability.'),
('2026-03-13 18:19:47', 'Otto 100', 'AGV-011', 'Path Deviation in Navigation', 'Updated navigation algorithms and recalibrated wheel encoders. Performed path accuracy tests in different layouts.'),
('2026-12-02 02:13:06', 'Otto 1500', 'AGV-001', 'Drive Motor Overheating', 'Serviced drive motors and replaced worn components. Improved motor cooling and monitored temperature during operation.');

--Validate
SELECT * FROM repair_logs;
```

### Create a Cortex Search Service for the Repair Logs

The search service formats each log into a short problem and resolution summary, which is helpful context for the LLM. Because the service refreshes on its `TARGET_LAG`, new logs that your technicians insert into `repair_logs` are picked up automatically. The `equipment_model` attribute can also be used to filter results to a single model.

```sql
----------------------------------------------------------------------
-- Create a Cortex Search Service over the repair logs.
-- New logs inserted into repair_logs are picked up automatically within TARGET_LAG.
----------------------------------------------------------------------
CREATE OR REPLACE CORTEX SEARCH SERVICE repair_logs_search
    ON combined_text
    ATTRIBUTES equipment_model
    WAREHOUSE = AD_WH
    TARGET_LAG = '1 hour'
    AS (
        SELECT
            CONCAT(
                'The following Problem was Reported for a ', equipment_model,
                ' AGV.\n\nProblem:\n', problem_reported,
                '\n\nResolution:\n', resolution_notes
            ) AS combined_text,
            date_reported,
            equipment_model,
            equipment_id,
            problem_reported,
            resolution_notes
        FROM repair_logs
    );
```

Lets validate the work done so far. We search the repair logs for the same question. [SEARCH_PREVIEW](https://docs.snowflake.com/en/sql-reference/functions/search_preview-snowflake-cortex) needs a constant request, so we build it into a session variable again.

```sql
----------------------------------------------------------------------
-- Test the repair logs: which past repairs best match the question?
----------------------------------------------------------------------
SET logs_request = (SELECT OBJECT_CONSTRUCT('query', $prompt, 'columns', ['equipment_model', 'problem_reported', 'resolution_notes'], 'limit', 10)::STRING);

SELECT
    r.value:equipment_model::STRING AS equipment_model,
    r.value:problem_reported::STRING AS problem_reported,
    r.value:resolution_notes::STRING AS resolution_notes
FROM TABLE(FLATTEN(PARSE_JSON(SNOWFLAKE.CORTEX.SEARCH_PREVIEW(
    'LLM.RAG.REPAIR_LOGS_SEARCH',
    $logs_request
))['results'])) r;
```

If you have made it this far you should see something similar to this. The top match is the OTTO 1500 "Path Deviation in Navigation" log, which was fixed by recalibrating the wheel encoders.

![RepairValidate](assets/repairvalidate.png)

<!-- ------------------------ -->
## Create the Agent

Up to this point we have searched the repair manuals and the repair logs separately. A Cortex Agent combines them for us. It plans how to answer each question, searches the repair manuals and the repair logs, and writes one answer that uses both the manufacturer's procedures and what has actually worked for your technicians. This replaces the code we would otherwise write to retrieve from each source and stitch the results into a prompt.

The agent has two tools, one for each Cortex Search Service we created, and instructions that tell it to search both and cite the manual page. Run the below SQL to create it.

```sql
USE LLM.RAG;

CREATE OR REPLACE AGENT LLM.RAG.repair_assistant
    COMMENT = 'AI-guided equipment repair assistant for OTTO AMRs'
    PROFILE = '{"display_name": "AI-Guided Equipment Repair"}'
    FROM SPECIFICATION
    $$
    models:
      orchestration: auto

    orchestration:
      budget:
        seconds: 60
        tokens: 32000

    instructions:
      response: "You are helping an equipment maintenance technician. Give concise, numbered troubleshooting steps. Cite the repair manual file name and page number for every step that comes from a manual, and mention the equipment model for steps that come from past repair logs. If the sources do not cover the question, say so instead of guessing."
      orchestration: "For every troubleshooting question, search BOTH the repair manuals and the repair logs, then combine the results into one plan. Use the repair manuals for the manufacturer's procedures and the repair logs for fixes that have worked before."
      sample_questions:
        - question: "OTTO 1500 agv is not driving straight. How do I troubleshoot and resolve this issue?"
        - question: "The OTTO 600 has erratic forklift movement. What has fixed this before?"
        - question: "How do I run the drive test with the pendant on the OTTO 1500?"

    tools:
      - tool_spec:
          type: "cortex_search"
          name: "RepairManuals"
          description: "Searches the OTTO repair and maintenance manuals (OTTO 100, OTTO 600, OTTO 1500 and OTTO Lifter). Use it for manufacturer procedures, troubleshooting tables and specifications."
      - tool_spec:
          type: "cortex_search"
          name: "RepairLogs"
          description: "Searches past repair logs written by maintenance technicians: the reported problem and the resolution that worked. Use it to find fixes that have worked before on similar problems."

    tool_resources:
      RepairManuals:
        search_service: "LLM.RAG.REPAIR_MANUALS_SEARCH"
        max_results: "5"
        title_column: "file_name"
      RepairLogs:
        search_service: "LLM.RAG.REPAIR_LOGS_SEARCH"
        max_results: "10"
        title_column: "problem_reported"
    $$;
```

A few things to notice in the agent specification:

- **tools** gives the agent two `cortex_search` tools. The tool descriptions are what the agent reads to decide which tool to call, so say what each source contains.
- **tool_resources** connects each tool to its Cortex Search Service. `title_column` tells the agent which column to use as the source name when it cites a result.
- **instructions** controls the answer. We ask for numbered steps, manual file names and pages, and an honest "the sources do not cover this" when they don't.
- **sample_questions** are shown to users as suggested prompts.

Lets test the agent from SQL before we put it in front of technicians. [DATA_AGENT_RUN](https://docs.snowflake.com/en/sql-reference/functions/data_agent_run-snowflake-cortex) sends a question to the agent and returns its response as JSON.

```sql
SELECT SNOWFLAKE.CORTEX.DATA_AGENT_RUN(
    'LLM.RAG.REPAIR_ASSISTANT',
    '{"messages":[{"role":"user","content":[{"type":"text","text":"OTTO 1500 agv is not driving straight. How do I troubleshoot and resolve this issue?"}]}],"stream":false}'
) AS response;
```

The JSON `content` array shows the agent's work: a `tool_use` entry for each search it ran (`RepairManuals` and `RepairLogs`), the results, and the final `text` answer. The answer starts with the manual's pendant drive test and then brings in the wheel encoder recalibration from the repair logs.

![AgentValidate](assets/agentvalidate.png)

<!-- ------------------------ -->
## Chat in Snowflake CoWork

[Snowflake CoWork](https://docs.snowflake.com/en/user-guide/snowflake-cortex/snowflake-cowork/deploy-agents) is the chat interface for Cortex Agents. It gives your maintenance crew a ready made app, with conversation history, citations and charts, without any application code. Imagine it open on a tablet as they go from robot to robot.

1) Give your technicians access. They need USAGE on the agent, and on the database, schema and both search services the agent uses. Set `cowork_role` to the role they use in CoWork. `PUBLIC` lets everyone in your account use the agent.

```sql
USE ROLE ACCOUNTADMIN;

-- Role your technicians use in Snowflake CoWork. PUBLIC lets everyone in the account use it;
-- change it to a narrower role to restrict access.
SET cowork_role = 'PUBLIC';

GRANT USAGE ON DATABASE LLM TO ROLE IDENTIFIER($cowork_role);
GRANT USAGE ON SCHEMA LLM.RAG TO ROLE IDENTIFIER($cowork_role);
GRANT USAGE ON CORTEX SEARCH SERVICE LLM.RAG.REPAIR_MANUALS_SEARCH TO ROLE IDENTIFIER($cowork_role);
GRANT USAGE ON CORTEX SEARCH SERVICE LLM.RAG.REPAIR_LOGS_SEARCH TO ROLE IDENTIFIER($cowork_role);
GRANT USAGE ON AGENT LLM.RAG.REPAIR_ASSISTANT TO ROLE IDENTIFIER($cowork_role);
```

2) Check whether your account has a Snowflake CoWork object. An administrator can create this object to choose which agents appear in CoWork. Once it exists, CoWork lists only the agents that have been added to it. Without it, CoWork lists every agent your users have access to.

```sql
SHOW SNOWFLAKE INTELLIGENCES;
```

- **If it returns no rows**, skip to the next step. Your technicians already see the agent, because of the grants above. Do not create the object for this quickstart: once it exists, every other agent in the account disappears from CoWork until it is added too.
- **If it returns a row**, add the agent to the object and let `cowork_role` use it. Replace `SNOWFLAKE_INTELLIGENCE_OBJECT_DEFAULT` with the value in the `name` column if it is different.

```sql
ALTER SNOWFLAKE INTELLIGENCE SNOWFLAKE_INTELLIGENCE_OBJECT_DEFAULT ADD AGENT LLM.RAG.REPAIR_ASSISTANT;
GRANT USAGE ON SNOWFLAKE INTELLIGENCE SNOWFLAKE_INTELLIGENCE_OBJECT_DEFAULT TO ROLE IDENTIFIER($cowork_role);
```

3) Make sure each user has a default role and default warehouse. CoWork starts every session with them, and the default role needs the access granted above.

4) Open [Snowflake CoWork](https://ai.snowflake.com), sign in, and select **AI-Guided Equipment Repair**. You can also open it in Snowsight from **AI > Agent Studio**.

5) Click one of the sample questions, or ask your own. For example, try *OTTO 1500 agv is not driving straight. How do I troubleshoot and resolve this issue?*

![CoWorkFinal](assets/coworkfinal.png)

You can now ask any question you like in regards to fixing the OTTO AMRs. The answer cites the manual and page for each step, and tells you which steps came from past repair logs. Insert new repair logs into `repair_logs` and the search service picks them up within its target lag.

<!-- ------------------------ -->
## Cleanup

> 
> IMPORTANT:
>
> - If you have created other solutions in your LLM database, do not DROP it.  You will lose those solutions.
> - If other workloads use the AD_WH warehouse, do not DROP it.
>

If you added the agent to a Snowflake CoWork object in step 2 of the previous section, remove it from the object first. Skip this statement if `SHOW SNOWFLAKE INTELLIGENCES` returned no rows.

```sql
USE ROLE ACCOUNTADMIN;

ALTER SNOWFLAKE INTELLIGENCE SNOWFLAKE_INTELLIGENCE_OBJECT_DEFAULT DROP AGENT LLM.RAG.REPAIR_ASSISTANT;
```

Then run the below SQL commands to completely remove this agent.

```sql
USE ROLE ACCOUNTADMIN;

DROP DATABASE LLM;
DROP WAREHOUSE AD_WH;
```

This drops all the created database objects including the internal stage, tables, Cortex Search Services and the agent, as well as the warehouse.

<!-- ------------------------ -->
## Conclusion And Resources

You have built an AI-guided equipment maintenance agent. It starts with your repair manuals, which you parsed with AI_PARSE_DOCUMENT and split into searchable chunks. It also uses your repair logs, so the agent can draw on both the manufacturer's procedures and the fixes your own technicians have used before. Both sources sit behind Cortex Search services, and a Cortex Agent in Snowflake CoWork decides which to search and combines the results into one answer with manual page citations.

You can use the same approach for any piece of equipment. If you have repair manuals for a drill press, a lithography machine or a robotic arm, upload them to the stage, run the same parse, chunk and search steps, and point an agent at the result. A technician can then ask a question in plain language and get step-by-step guidance, instead of searching through hundreds of pages of documentation. That can reduce the time equipment sits idle during a failure.

You can also improve the agent's answers by adding your own repair logs. Each new log you insert into the repair_logs table is picked up by the search service within its target lag, so the agent learns from every repair your team completes.


### What You Learned

- How to parse PDF's into Markdown with AI_PARSE_DOCUMENT, and chunk them with SPLIT_TEXT_RECURSIVE_CHARACTER
- How to create Cortex Search Services, and test them with SEARCH_PREVIEW
- How to create a Cortex Agent that combines Cortex Search Services, and chat with it in Snowflake CoWork

### Related Resources

- [Fork Repo on GitHub](https://github.com/Snowflake-Labs/sfguide-build-rag-based-equipment-maintenance-app-using-snowflake-cortex)
- [AI_PARSE_DOCUMENT](https://docs.snowflake.com/en/sql-reference/functions/ai_parse_document)
- [SPLIT_TEXT_RECURSIVE_CHARACTER](https://docs.snowflake.com/en/sql-reference/functions/split_text_recursive_character-snowflake-cortex)
- [Cortex Search](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/cortex-search-overview)
- [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents)
- [Snowflake CoWork](https://docs.snowflake.com/en/user-guide/snowflake-cortex/snowflake-cowork/deploy-agents)

Resources from the original Streamlit version of this guide:

- [Download Reference Architecture](/content/dam/snowflake-site/developers/2024/04/Build-a-RAG-based-Equipment-Maintenance-using-Snowflake-Cortex.pdf)
- [Read the Blog](https://medium.com/snowflake/reduce-your-equipment-downtime-with-snowflake-cortex-and-streamlit-a-rag-based-approach-071ff4f3347e)
- [Watch the Demo](https://youtu.be/RLCJrM8v76o?list=TLGGDooT-1mt5mUyNDA5MjAyNQ)
  

We would love your feedback on this QuickStart Guide! Please submit your feedback using this [Feedback Form](https://forms.gle/FZsHyujZoffrQRjG8).
