author: David Lavigne
id: hybrid-tables-streams-cdc
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/data-engineering, snowflake-site:taxonomy/snowflake-feature/hybrid-tables
language: en
summary: Capture inserts, updates, and deletes from a Hybrid Table with Streams, then keep a standard table, an Apache Iceberg table, and a change log in sync using stored procedures and scheduled tasks.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues

<!--
keywords: hybrid table, streams, CDC, change data capture, Unistore, METADATA$ACTION, METADATA$ISUPDATE, DELETED_ROW_COLUMNS, SHOW_INITIAL_ROWS, scheduled task, Iceberg, change log, archive, prune, fan-out
related_concepts: stream offset, net delta, transactional consumption, current-state copy, delete-then-insert upsert, one stream per consumer, stream staleness, Snowflake storage for Iceberg tables
prerequisite_guides: getting-started-with-hybrid-tables, hybrid-tables-streaming-patterns
skill_level: intermediate
estimated_time_minutes: 45
snowflake_features: hybrid_tables, streams, tasks, stored_procedures, iceberg_tables
-->

# Change Data Capture on Hybrid Tables with Streams
<!-- ------------------------ -->
## Overview

> **Private Preview:** Streams on Hybrid Tables are in Private Preview. To try them, contact your account team.

> **Note on Bound Variables:** Every value that changes from one request to the next (order IDs, customer IDs, statuses, amounts) is passed through a session variable (`SET` and `$name`), so each statement keeps the same parameterized hash and reuses its cached plan. In application code, use your driver's prepared statements and bind parameters instead. See [Optimizing Writes to Hybrid Tables](https://www.snowflake.com/en/developers/guides/hybrid-tables-write-optimization/) and [Hybrid Tables Best Practices](https://docs.snowflake.com/en/user-guide/tables-hybrid-best-practices).

Hybrid Tables are built for low-latency transactional workloads. Downstream applications, analytics, and data sharing often need to know what *changed* in that data without rescanning the whole table. A **stream** on a Hybrid Table records every committed insert, update, and delete, and hands them to a consumer as a set of change records.

This quickstart builds one source Hybrid Table and three consumers, each fed by its own stream:

![Architecture: one Hybrid Table, three streams, three scheduled tasks, three targets](assets/hybrid-tables-streams-cdc-architecture.png)

### What You Will Learn

- How streams on Hybrid Tables represent inserts, updates, and deletes
- Why delete records carry only the primary key by default, and when to use `DELETED_ROW_COLUMNS = ALL`
- How a stream's offset advances, and why reading a stream never consumes it
- How to keep a current-state copy in a standard table and in an Apache Iceberg table with a transactional delete-then-insert
- How to keep a full change history, and use it to prune the Hybrid Table safely
- How to automate consumers with scheduled tasks
- Which stream features are not yet supported on Hybrid Tables

### Other Guides in This Series

- **[Streaming and Change Detection Patterns](https://www.snowflake.com/en/developers/guides/hybrid-tables-streaming-patterns/)** — Ingest buffers, watermark change detection, outbound notifications, and sharded buffers
- **[Analytics Patterns](https://www.snowflake.com/en/developers/guides/hybrid-tables-analytics-patterns/)** — Task snapshots, Dynamic Tables, and precomputed KPI serving
- **[Data Management and Operations](https://www.snowflake.com/en/developers/guides/hybrid-tables-operations-patterns/)** — Fan-in aggregation, hot/cold tiering, and monitoring

### Prerequisites

- A Snowflake account with Streams on Hybrid Tables enabled. Hybrid Tables are not supported in trial accounts
- For Step 5, an account on AWS or Microsoft Azure. [Snowflake storage for Apache Iceberg tables](https://docs.snowflake.com/en/user-guide/tables-iceberg-internal-storage) is available on AWS and Azure, and support on Google Cloud is in private preview
- The `ACCOUNTADMIN` role, or a role that can create roles, warehouses, and databases and grant `EXECUTE TASK`
- Familiarity with [Hybrid Tables](https://www.snowflake.com/en/developers/guides/getting-started-with-hybrid-tables/), [streams](https://docs.snowflake.com/en/user-guide/streams-intro), and Snowflake Scripting

<!-- ------------------------ -->
## Setup

Create a dedicated role, warehouse, and database. The role needs `EXECUTE TASK` for Step 7 and `CREATE DATABASE` for the database clone in Step 8.

```sql
USE ROLE ACCOUNTADMIN;

CREATE OR REPLACE ROLE HT_STREAMS_QS_ROLE;
GRANT ROLE HT_STREAMS_QS_ROLE TO ROLE ACCOUNTADMIN;
GRANT EXECUTE TASK ON ACCOUNT TO ROLE HT_STREAMS_QS_ROLE;
GRANT CREATE DATABASE ON ACCOUNT TO ROLE HT_STREAMS_QS_ROLE;

CREATE OR REPLACE WAREHOUSE HT_STREAMS_QS_WH
  WAREHOUSE_SIZE = XSMALL
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE
  INITIALLY_SUSPENDED = TRUE;
GRANT OWNERSHIP ON WAREHOUSE HT_STREAMS_QS_WH TO ROLE HT_STREAMS_QS_ROLE;

CREATE OR REPLACE DATABASE HT_STREAMS_QS_DB;
GRANT OWNERSHIP ON DATABASE HT_STREAMS_QS_DB TO ROLE HT_STREAMS_QS_ROLE;

USE ROLE HT_STREAMS_QS_ROLE;
USE WAREHOUSE HT_STREAMS_QS_WH;
CREATE OR REPLACE SCHEMA HT_STREAMS_QS_DB.CDC;
USE SCHEMA HT_STREAMS_QS_DB.CDC;
```

<!-- ------------------------ -->
## Step 1: Create the Source Hybrid Table

The source is an `ORDERS` Hybrid Table with a primary key and a secondary index on `CUSTOMER_ID`. `UPDATED_AT` is not required for streams, but it makes the change records easier to read.

```sql
CREATE OR REPLACE HYBRID TABLE ORDERS (
  ORDER_ID     NUMBER(38,0)  PRIMARY KEY,
  CUSTOMER_ID  NUMBER(38,0)  NOT NULL,
  STATUS       VARCHAR(20)   NOT NULL,
  AMOUNT       NUMBER(12,2)  NOT NULL,
  UPDATED_AT   TIMESTAMP_NTZ NOT NULL DEFAULT CURRENT_TIMESTAMP()::TIMESTAMP_NTZ,
  INDEX IDX_ORDERS_CUSTOMER (CUSTOMER_ID)
);

SET new_status = 'NEW';

INSERT INTO ORDERS (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT)
SELECT
  SEQ4() + 1,
  UNIFORM(1, 500, RANDOM()),
  $new_status,
  UNIFORM(10, 500, RANDOM())
FROM TABLE(GENERATOR(ROWCOUNT => 10000));

SELECT COUNT(*) AS ORDER_COUNT FROM ORDERS;
```

```text
ORDER_COUNT
10000
```

Change tracking is always on for Hybrid Tables, so there is nothing to enable before you create a stream. Running `ALTER TABLE ORDERS SET CHANGE_TRACKING = TRUE` returns error `391406: CHANGE_TRACKING cannot be set for a hybrid table`.

<!-- ------------------------ -->
## Step 2: Read Change Records

Create a stream with the standard `CREATE STREAM` syntax. A new stream starts empty: it returns only changes committed after it was created.

```sql
CREATE OR REPLACE STREAM ORDERS_EXPLORE ON TABLE ORDERS;

SHOW STREAMS LIKE 'ORDERS_EXPLORE';
SELECT "name", "source_type", "type", "mode", "stale", "stale_after"
FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()));
```

```text
name            source_type   type   mode     stale  stale_after
ORDERS_EXPLORE  Hybrid Table  DELTA  DEFAULT  false  <creation time + 14 days>
```

`source_type` is `Hybrid Table` and `mode` is `DEFAULT`, the standard delta stream. `stale_after` shows when the stream becomes stale if nothing consumes it. See Step 8.

Now make an update, a delete, and an insert:

```sql
SET new_status = 'NEW';
SET (shipped_status, shipped_from, shipped_to) = ('SHIPPED', 1, 3);
UPDATE ORDERS SET STATUS = $shipped_status, UPDATED_AT = CURRENT_TIMESTAMP()::TIMESTAMP_NTZ
WHERE ORDER_ID BETWEEN $shipped_from AND $shipped_to;

SET (deleted_from, deleted_to) = (4, 5);
DELETE FROM ORDERS WHERE ORDER_ID BETWEEN $deleted_from AND $deleted_to;

SET (new_order_id, new_customer_id, new_amount) = (10001, 42, 120.00);
INSERT INTO ORDERS (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT)
VALUES ($new_order_id, $new_customer_id, $new_status, $new_amount);

SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT,
       METADATA$ACTION, METADATA$ISUPDATE
FROM ORDERS_EXPLORE
ORDER BY ORDER_ID, METADATA$ACTION;
```

```text
ORDER_ID  CUSTOMER_ID  STATUS   AMOUNT  METADATA$ACTION  METADATA$ISUPDATE
1         NULL         NULL     NULL    DELETE           TRUE
1         <id>         SHIPPED  <amt>   INSERT           TRUE
2         NULL         NULL     NULL    DELETE           TRUE
2         <id>         SHIPPED  <amt>   INSERT           TRUE
3         NULL         NULL     NULL    DELETE           TRUE
3         <id>         SHIPPED  <amt>   INSERT           TRUE
4         NULL         NULL     NULL    DELETE           FALSE
5         NULL         NULL     NULL    DELETE           FALSE
10001     42           NEW      120.00  INSERT           FALSE
```

How to read the records:

| Change | Stream records |
|--------|----------------|
| Insert | One `INSERT` row, `METADATA$ISUPDATE = FALSE` |
| Update | A `DELETE` + `INSERT` pair, both with `METADATA$ISUPDATE = TRUE`. The `INSERT` row holds the new values |
| Delete | One `DELETE` row, `METADATA$ISUPDATE = FALSE` |

Every row also carries `METADATA$ROW_ID`. On a Hybrid Table, the ROW_ID is derived from the primary key: deleting a row and re-inserting the same key returns the same ROW_ID. A standard table returns a new one.

### Delete Records Carry Only the Primary Key

By default, `DELETE` records contain the **primary key** and `NULL` in every other column. That includes the `DELETE` half of an update. This is the default `DELETED_ROW_COLUMNS = PRIMARY_KEY` behavior, and it is all a consumer needs to remove or replace the matching row in a copy. For a composite primary key, the delete record carries every key column; match on all of them. Step 3 shows how to get full deleted rows when you need them.

### Streams Return the Net Change

A stream returns the *net* change between its offset and now, not every intermediate statement. A row inserted and then deleted inside the same window never appears:

```sql
SET (temp_order_id, temp_customer_id, temp_amount) = (10002, 43, 15.00);
INSERT INTO ORDERS (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT)
VALUES ($temp_order_id, $temp_customer_id, $new_status, $temp_amount);
DELETE FROM ORDERS WHERE ORDER_ID = $temp_order_id;

SELECT COUNT(*) AS ROWS_FOR_10002 FROM ORDERS_EXPLORE WHERE ORDER_ID = $temp_order_id;
```

```text
ROWS_FOR_10002
0
```

If you need every intermediate version, consume the stream often (Step 7) or write each version from the application itself.

### Reading a Stream Does Not Consume It

`SELECT` never advances a stream's offset. Run the same count twice and you get the same answer:

```sql
SELECT COUNT(*) AS PENDING_CHANGES FROM ORDERS_EXPLORE;
SELECT COUNT(*) AS PENDING_CHANGES FROM ORDERS_EXPLORE;
```

```text
PENDING_CHANGES
9
```

The offset advances only when a DML statement that reads the stream **commits**. Step 4 uses this.

<!-- ------------------------ -->
## Step 3: Full Deleted Rows

Some consumers, such as an audit log, need the full contents of a deleted row. Set `DELETED_ROW_COLUMNS = ALL` when you create the stream:

```sql
CREATE OR REPLACE STREAM ORDERS_EXPLORE_FULL ON TABLE ORDERS
  DELETED_ROW_COLUMNS = ALL;

SET deleted_order_id = 6;
DELETE FROM ORDERS WHERE ORDER_ID = $deleted_order_id;

SELECT 'PRIMARY_KEY' AS STREAM_MODE, ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT
FROM ORDERS_EXPLORE WHERE ORDER_ID = $deleted_order_id
UNION ALL
SELECT 'ALL', ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT
FROM ORDERS_EXPLORE_FULL WHERE ORDER_ID = $deleted_order_id;
```

```text
STREAM_MODE  ORDER_ID  CUSTOMER_ID  STATUS  AMOUNT
PRIMARY_KEY  6         NULL         NULL    NULL
ALL          6         <id>         NEW     <amt>
```

| Setting | Delete records contain | Use when |
|---------|-----------------------|----------|
| `PRIMARY_KEY` (default) | Primary key only | Maintaining a current-state copy: you only need to know *which* row to remove |
| `ALL` | Every column of the deleted row | Audit history, soft-delete archives, or any consumer that needs the old values |

`ALL` does more work to reconstruct deleted rows, so reading the stream is slower. Use it only on streams whose consumers need the old values.

These two streams were for exploring. Drop them:

```sql
DROP STREAM ORDERS_EXPLORE;
DROP STREAM ORDERS_EXPLORE_FULL;
```

<!-- ------------------------ -->
## Step 4: Standard Table Copy

The most common consumer keeps an analytical copy of the Hybrid Table in a standard table, so dashboards and heavy scans run on columnar storage instead of the row store.

### Bootstrap with SHOW_INITIAL_ROWS

A new stream normally starts empty. `SHOW_INITIAL_ROWS = TRUE` makes the stream's first read return every existing row as an `INSERT`, so the same procedure can do the initial load and then every incremental load.

```sql
CREATE OR REPLACE TABLE ORDERS_ANALYTICS (
  ORDER_ID     NUMBER(38,0),
  CUSTOMER_ID  NUMBER(38,0),
  STATUS       VARCHAR(20),
  AMOUNT       NUMBER(12,2),
  UPDATED_AT   TIMESTAMP_NTZ
);

CREATE OR REPLACE STREAM ORDERS_TO_ANALYTICS ON TABLE ORDERS
  SHOW_INITIAL_ROWS = TRUE;
```

### Apply Changes with a Transactional Delete-Then-Insert

The apply procedure runs two statements in **one transaction**:

1. Delete every row in the copy whose primary key has a `DELETE` record. That covers both deletes and the old half of updates.
2. Insert every `INSERT` record. That covers new rows and the new half of updates.

Both statements read the stream inside the same transaction, so they see the same set of changes. The offset advances once, at `COMMIT`. If anything fails, the transaction rolls back and the stream keeps its changes for the next run.

```sql
CREATE OR REPLACE PROCEDURE APPLY_ORDERS_TO_ANALYTICS()
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
DECLARE
  deleted_rows  INTEGER DEFAULT 0;
  inserted_rows INTEGER DEFAULT 0;
BEGIN
  BEGIN TRANSACTION;

  DELETE FROM ORDERS_ANALYTICS t
  USING (
    SELECT DISTINCT ORDER_ID
    FROM ORDERS_TO_ANALYTICS
    WHERE METADATA$ACTION = 'DELETE'
  ) d
  WHERE t.ORDER_ID = d.ORDER_ID;
  deleted_rows := SQLROWCOUNT;

  INSERT INTO ORDERS_ANALYTICS (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT)
  SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT
  FROM ORDERS_TO_ANALYTICS
  WHERE METADATA$ACTION = 'INSERT';
  inserted_rows := SQLROWCOUNT;

  COMMIT;
  RETURN 'deleted=' || deleted_rows || ', inserted=' || inserted_rows;
END;
$$;
```

> **Always list columns explicitly.** `SELECT *` from a stream also returns the `METADATA$` columns, and an `INSERT ... SELECT *` breaks as soon as the source table gains a column. Stream reads return the table's current schema. Update the target table and the consumer in the same change as the source.

The first call loads the existing rows:

```sql
CALL APPLY_ORDERS_TO_ANALYTICS();
```

```text
APPLY_ORDERS_TO_ANALYTICS
deleted=0, inserted=9998
```

Make more changes, then apply again:

```sql
SET (new_status, shipped_status) = ('NEW', 'SHIPPED');
SET (shipped_from, shipped_to) = (100, 199);
UPDATE ORDERS SET STATUS = $shipped_status, UPDATED_AT = CURRENT_TIMESTAMP()::TIMESTAMP_NTZ
WHERE ORDER_ID BETWEEN $shipped_from AND $shipped_to;

SET (deleted_from, deleted_to) = (200, 209);
DELETE FROM ORDERS WHERE ORDER_ID BETWEEN $deleted_from AND $deleted_to;

SET (order_id_1, customer_id_1, amount_1, order_id_2, customer_id_2, amount_2)
  = (20001, 7, 55.00, 20002, 8, 65.00);
INSERT INTO ORDERS (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT)
VALUES ($order_id_1, $customer_id_1, $new_status, $amount_1),
       ($order_id_2, $customer_id_2, $new_status, $amount_2);

CALL APPLY_ORDERS_TO_ANALYTICS();
```

```text
APPLY_ORDERS_TO_ANALYTICS
deleted=110, inserted=102
```

The 100 updates produced 100 deletes and 100 inserts. The 10 deletes and 2 inserts add the rest.

### Verify the Copy

```sql
SELECT
  (SELECT COUNT(*) FROM ORDERS) AS HYBRID_ROWS,
  (SELECT COUNT(*) FROM ORDERS_ANALYTICS) AS ANALYTICS_ROWS,
  (SELECT COUNT(*) FROM (
     SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT FROM ORDERS
     MINUS
     SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT FROM ORDERS_ANALYTICS)) AS MISSING_FROM_COPY,
  (SELECT COUNT(*) FROM (
     SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT FROM ORDERS_ANALYTICS
     MINUS
     SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT FROM ORDERS)) AS EXTRA_IN_COPY;
```

```text
HYBRID_ROWS  ANALYTICS_ROWS  MISSING_FROM_COPY  EXTRA_IN_COPY
9990         9990            0                  0
```

The copy matches the Hybrid Table exactly.

<!-- ------------------------ -->
## Step 5: Iceberg Table Copy

To make the same data readable by external engines such as Spark or Trino, keep a copy in an Iceberg table. This step uses **Snowflake storage** (`EXTERNAL_VOLUME = 'SNOWFLAKE_MANAGED'`), so you don't need to configure an external volume. To write to your own cloud storage instead, replace it with your external volume name and add a `BASE_LOCATION`. See [Storage for Apache Iceberg tables](https://docs.snowflake.com/en/user-guide/tables-iceberg-storage).

The Iceberg copy is a **separate consumer**, so it gets its **own stream**. Step 6 explains why.

```sql
CREATE OR REPLACE ICEBERG TABLE ORDERS_ICEBERG (
  ORDER_ID     NUMBER(38,0),
  CUSTOMER_ID  NUMBER(38,0),
  STATUS       STRING,
  AMOUNT       NUMBER(12,2),
  UPDATED_AT   TIMESTAMP_NTZ(6)
)
  CATALOG = 'SNOWFLAKE'
  EXTERNAL_VOLUME = 'SNOWFLAKE_MANAGED';

CREATE OR REPLACE STREAM ORDERS_TO_ICEBERG ON TABLE ORDERS
  SHOW_INITIAL_ROWS = TRUE;

CREATE OR REPLACE PROCEDURE APPLY_ORDERS_TO_ICEBERG()
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
DECLARE
  deleted_rows  INTEGER DEFAULT 0;
  inserted_rows INTEGER DEFAULT 0;
BEGIN
  BEGIN TRANSACTION;

  DELETE FROM ORDERS_ICEBERG t
  USING (
    SELECT DISTINCT ORDER_ID
    FROM ORDERS_TO_ICEBERG
    WHERE METADATA$ACTION = 'DELETE'
  ) d
  WHERE t.ORDER_ID = d.ORDER_ID;
  deleted_rows := SQLROWCOUNT;

  INSERT INTO ORDERS_ICEBERG (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT)
  SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT
  FROM ORDERS_TO_ICEBERG
  WHERE METADATA$ACTION = 'INSERT';
  inserted_rows := SQLROWCOUNT;

  COMMIT;
  RETURN 'deleted=' || deleted_rows || ', inserted=' || inserted_rows;
END;
$$;

CALL APPLY_ORDERS_TO_ICEBERG();
```

```text
APPLY_ORDERS_TO_ICEBERG
deleted=0, inserted=9990
```

Check both copies:

```sql
SELECT
  (SELECT COUNT(*) FROM ORDERS) AS HYBRID_ROWS,
  (SELECT COUNT(*) FROM ORDERS_ICEBERG) AS ICEBERG_ROWS,
  (SELECT COUNT(*) FROM ORDERS_TO_ANALYTICS) AS ANALYTICS_PENDING;
```

```text
HYBRID_ROWS  ICEBERG_ROWS  ANALYTICS_PENDING
9990         9990          0
```

Loading the Iceberg copy had no effect on the analytics stream, which still has nothing pending. Each stream has its own offset.

<!-- ------------------------ -->
## Step 6: Change Log

### Why Each Consumer Needs Its Own Stream

When a DML statement that reads a stream commits, the stream advances past **every** change in its window. That includes rows the statement's `WHERE` clause filtered out. If two consumers shared one stream, whichever ran first would advance it, and the second would never see those changes.

Give each independent consumer its own stream on the source table. Streams on the same table are independent and cheap to create. If you want one stream to feed many destinations, consume it into a single staging table and fan out from there.

### Build the Change Log

The third consumer keeps every version of every row, which current-state copies don't. This stream uses `DELETED_ROW_COLUMNS = ALL` so delete records keep their old values.

```sql
CREATE OR REPLACE TABLE ORDERS_CHANGE_LOG (
  ORDER_ID      NUMBER(38,0),
  CUSTOMER_ID   NUMBER(38,0),
  STATUS        VARCHAR(20),
  AMOUNT        NUMBER(12,2),
  UPDATED_AT    TIMESTAMP_NTZ,
  CHANGE_ACTION VARCHAR(10),
  IS_UPDATE     BOOLEAN,
  CAPTURED_AT   TIMESTAMP_NTZ
);

CREATE OR REPLACE STREAM ORDERS_TO_CHANGE_LOG ON TABLE ORDERS
  DELETED_ROW_COLUMNS = ALL;

CREATE OR REPLACE PROCEDURE APPEND_ORDERS_CHANGE_LOG()
RETURNS VARCHAR
LANGUAGE SQL
AS
$$
BEGIN
  INSERT INTO ORDERS_CHANGE_LOG
    (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT, CHANGE_ACTION, IS_UPDATE, CAPTURED_AT)
  SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT,
         METADATA$ACTION, METADATA$ISUPDATE, CURRENT_TIMESTAMP()::TIMESTAMP_NTZ
  FROM ORDERS_TO_CHANGE_LOG;
  RETURN 'appended=' || SQLROWCOUNT;
END;
$$;
```

A single `INSERT` reads and consumes the stream, so this consumer doesn't need an explicit transaction.

```sql
SET (delivered_status, delivered_from, delivered_to) = ('DELIVERED', 100, 104);
UPDATE ORDERS SET STATUS = $delivered_status, UPDATED_AT = CURRENT_TIMESTAMP()::TIMESTAMP_NTZ
WHERE ORDER_ID BETWEEN $delivered_from AND $delivered_to;

CALL APPEND_ORDERS_CHANGE_LOG();

SELECT ORDER_ID, STATUS, CHANGE_ACTION, IS_UPDATE
FROM ORDERS_CHANGE_LOG
ORDER BY ORDER_ID, CHANGE_ACTION;
```

```text
APPEND_ORDERS_CHANGE_LOG
appended=10

ORDER_ID  STATUS     CHANGE_ACTION  IS_UPDATE
100       SHIPPED    DELETE         TRUE
100       DELIVERED  INSERT         TRUE
101       SHIPPED    DELETE         TRUE
101       DELIVERED  INSERT         TRUE
...
```

Because this stream uses `DELETED_ROW_COLUMNS = ALL`, the `DELETE` half of each update keeps the old status (`SHIPPED`) next to the new one (`DELIVERED`).

<!-- ------------------------ -->
## Step 7: Scheduled Tasks

`SYSTEM$STREAM_HAS_DATA` isn't yet supported for Hybrid Table streams. Calling it returns:

```text
391411: This feature is not supported for hybrid tables: 'SYSTEM$STREAM_HAS_DATA for Hybrid Table streams'.
```

Implications for automation:

- **Don't add a `WHEN SYSTEM$STREAM_HAS_DATA(...)` clause.** If you do, the task will be created, but every run will fail with the error above.
- **Triggered tasks are not supported.** A triggered task has a `WHEN` clause and no `SCHEDULE`. `CREATE TASK` succeeds, and `ALTER TASK ... RESUME` fails. Use a scheduled task.
- **Use a scheduled task with no `WHEN` clause.** The procedures above do nothing when the stream is empty, so an empty run is harmless.

```sql
CREATE OR REPLACE TASK APPLY_ORDERS_TO_ANALYTICS_TASK
  WAREHOUSE = HT_STREAMS_QS_WH
  SCHEDULE = '1 MINUTE'
AS
  CALL APPLY_ORDERS_TO_ANALYTICS();

CREATE OR REPLACE TASK APPLY_ORDERS_TO_ICEBERG_TASK
  WAREHOUSE = HT_STREAMS_QS_WH
  SCHEDULE = '1 MINUTE'
AS
  CALL APPLY_ORDERS_TO_ICEBERG();

CREATE OR REPLACE TASK APPEND_ORDERS_CHANGE_LOG_TASK
  WAREHOUSE = HT_STREAMS_QS_WH
  SCHEDULE = '1 MINUTE'
AS
  CALL APPEND_ORDERS_CHANGE_LOG();

ALTER TASK APPLY_ORDERS_TO_ANALYTICS_TASK RESUME;
ALTER TASK APPLY_ORDERS_TO_ICEBERG_TASK RESUME;
ALTER TASK APPEND_ORDERS_CHANGE_LOG_TASK RESUME;
```

> **A note on automation cost:** without a `WHEN` clause, each task runs on every schedule tick even when nothing changed, and each run resumes the warehouse. Choose the longest schedule your freshness target allows, and share one small warehouse with a short `AUTO_SUSPEND` across consumers. Tasks can be scheduled as often as every 10 seconds.

Generate some changes, then run the tasks right away instead of waiting for the schedule:

```sql
SET new_status = 'NEW';
SET (cancelled_status, cancel_customer_id) = ('CANCELLED', 42);
UPDATE ORDERS SET STATUS = $cancelled_status, UPDATED_AT = CURRENT_TIMESTAMP()::TIMESTAMP_NTZ
WHERE CUSTOMER_ID = $cancel_customer_id;

SET first_new_order_id = 30000;
INSERT INTO ORDERS (ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT)
SELECT $first_new_order_id + SEQ4(), UNIFORM(1, 500, RANDOM()), $new_status, UNIFORM(10, 500, RANDOM())
FROM TABLE(GENERATOR(ROWCOUNT => 100));

EXECUTE TASK APPLY_ORDERS_TO_ANALYTICS_TASK;
EXECUTE TASK APPLY_ORDERS_TO_ICEBERG_TASK;
EXECUTE TASK APPEND_ORDERS_CHANGE_LOG_TASK;
```

Wait about 30 seconds, then check task history and compare the three tables:

```sql
SELECT NAME, STATE, ERROR_MESSAGE
FROM TABLE(INFORMATION_SCHEMA.TASK_HISTORY(
  SCHEDULED_TIME_RANGE_START => DATEADD('minute', -15, CURRENT_TIMESTAMP())))
WHERE STATE IN ('SUCCEEDED', 'FAILED')
ORDER BY COMPLETED_TIME DESC
LIMIT 6;

SELECT
  (SELECT COUNT(*) FROM ORDERS) AS HYBRID_ROWS,
  (SELECT COUNT(*) FROM ORDERS_ANALYTICS) AS ANALYTICS_ROWS,
  (SELECT COUNT(*) FROM ORDERS_ICEBERG) AS ICEBERG_ROWS,
  (SELECT COUNT(*) FROM ORDERS WHERE STATUS = $cancelled_status) AS HYBRID_CANCELLED,
  (SELECT COUNT(*) FROM ORDERS_ANALYTICS WHERE STATUS = $cancelled_status) AS ANALYTICS_CANCELLED,
  (SELECT COUNT(*) FROM ORDERS_ICEBERG WHERE STATUS = $cancelled_status) AS ICEBERG_CANCELLED;
```

```text
NAME                            STATE      ERROR_MESSAGE
APPLY_ORDERS_TO_ICEBERG_TASK    SUCCEEDED  NULL
APPLY_ORDERS_TO_ANALYTICS_TASK  SUCCEEDED  NULL
APPEND_ORDERS_CHANGE_LOG_TASK   SUCCEEDED  NULL

HYBRID_ROWS  ANALYTICS_ROWS  ICEBERG_ROWS  HYBRID_CANCELLED  ANALYTICS_CANCELLED  ICEBERG_CANCELLED
10090        10090           10090         <n>               <n>                  <n>
```

All three consumers are now in sync, in this case without waiting for the scheduled task.

Suspend the tasks before you continue. Step 8 calls the procedures directly, and a scheduled run in between would consume the changes first:

```sql
ALTER TASK APPLY_ORDERS_TO_ANALYTICS_TASK SUSPEND;
ALTER TASK APPLY_ORDERS_TO_ICEBERG_TASK SUSPEND;
ALTER TASK APPEND_ORDERS_CHANGE_LOG_TASK SUSPEND;
```

In production, leave the tasks resumed.

<!-- ------------------------ -->
## Step 8: Production Operations

### Watch for Staleness

A stream must be consumed before its retention period runs out, or it becomes **stale** and can't be read. After that it has to be recreated and re-bootstrapped. Check `stale_after` for each stream:

```sql
SHOW STREAMS IN SCHEMA HT_STREAMS_QS_DB.CDC;
SELECT "name", "stale", "stale_after"
FROM TABLE(RESULT_SCAN(LAST_QUERY_ID()))
ORDER BY "name";
```

```text
name                  stale  stale_after
ORDERS_TO_ANALYTICS   false  <last consumed + 14 days>
ORDERS_TO_CHANGE_LOG  false  <last consumed + 14 days>
ORDERS_TO_ICEBERG     false  <last consumed + 14 days>
```

Each successful consumption pushes `stale_after` forward. A suspended task or a consumer that keeps failing is the usual cause of a stale stream, so alert on task failures and on `stale_after` approaching. The retention window is controlled by `MAX_DATA_EXTENSION_TIME_IN_DAYS`. See [Data retention period and staleness](https://docs.snowflake.com/en/user-guide/streams-intro#data-retention-period-and-staleness).

### Archive, Then Prune the Hybrid Table

Hybrid Tables perform best when they hold *operational* data, not years of history. With a change log in place, you can delete finished rows from the Hybrid Table and still have their history:

```sql
SET delivered_status = 'DELIVERED';

SELECT COUNT(*) AS DELIVERED_IN_LOG
FROM ORDERS_CHANGE_LOG
WHERE CHANGE_ACTION = 'INSERT' AND STATUS = $delivered_status;

DELETE FROM ORDERS
WHERE STATUS = $delivered_status
  AND ORDER_ID IN (SELECT ORDER_ID FROM ORDERS_CHANGE_LOG
                   WHERE CHANGE_ACTION = 'INSERT' AND STATUS = $delivered_status);

CALL APPEND_ORDERS_CHANGE_LOG();

SET lookup_order_id = 100;
SELECT ORDER_ID, STATUS, CHANGE_ACTION, IS_UPDATE
FROM ORDERS_CHANGE_LOG
WHERE ORDER_ID = $lookup_order_id
ORDER BY CAPTURED_AT, CHANGE_ACTION;
```

```text
ORDER_ID  STATUS     CHANGE_ACTION  IS_UPDATE
100       SHIPPED    DELETE         TRUE
100       DELIVERED  INSERT         TRUE
100       DELIVERED  DELETE         FALSE
```

The change log now holds the row's full lifecycle, including the prune.

> **Pruning deletes are changes like any other.** The analytics and Iceberg streams also see the prune as `DELETE` records, and their current-state copies remove those rows. To keep pruned rows in a copy, have its apply procedure skip deletes for rows your prune rule targets, or point analytics at the change log instead of the current-state copy.

### Known Limitations

| Feature | Behavior on Hybrid Tables |
|---------|---------------------------|
| `ALTER TABLE ... SET CHANGE_TRACKING` | Error 391406. Change tracking is always on |
| `APPEND_ONLY = TRUE` / `INSERT_ONLY = TRUE` streams | Error 391411. Use a standard stream and filter on `METADATA$ACTION = 'INSERT'` |
| Stream on a view over a Hybrid Table | Error 391411 (`STREAMS_ON_VIEWS`). Create the stream on the table |
| DML targeting a Hybrid Table that reads a Hybrid Table stream | Error 392119. Stage changes in a standard table first |
| `SYSTEM$STREAM_HAS_DATA`, including in a task `WHEN` clause | Error 391411 at run time. Use scheduled tasks with no `WHEN` clause |
| Triggered tasks on a Hybrid Table stream | Error on `ALTER TASK ... RESUME`. Use a scheduled task |
| Cloning a database | The Hybrid Table and its rows are cloned. Streams are not cloned. See [Cloning and Streams](#cloning-and-streams) |
| Cloning a schema | Not supported for a schema that contains a Hybrid Table (392105). See [Cloning and Streams](#cloning-and-streams) |
| Time Travel queries on a Hybrid Table (`SELECT ... AT(...)`) | Only `AT(TIMESTAMP => ...)` is supported. `AT(OFFSET => ...)` fails with error 391489. `AT(STATEMENT => ...)` is not supported |
| Masking or row access policies on the source Hybrid Table | Not supported |
| Replication of Hybrid Table streams | Not supported |
| `CREATE STREAM ... AT(STREAM => ...)` | Not supported (391411) |
| `UNDROP TABLE` on a Hybrid Table | Not supported (391411). A dropped Hybrid Table and its streams are not recoverable |
| `CREATE OR REPLACE` on the Hybrid Table | Invalidates every stream on the table (091901). Recreate the streams |
| Time Travel on a Hybrid Table inside `BEGIN ... COMMIT` | Not supported. Stream reads inside a transaction are supported |

### Cloning and Streams

A stream is an offset into its source table's change history. A clone starts its own history at the moment it is created, so a stream on the clone has nothing to resume from. For that reason, cloning never copies streams on Hybrid Tables.

**Cloning a database** copies the Hybrid Table, its rows, the standard tables, and the tasks. The tasks arrive suspended and still reference the streams by name. Recreate each stream on the clone with the same name before you resume its task.

The cloned copies hold the rows as of the source stream's last consumed offset, while the cloned Hybrid Table holds the rows as of clone time. To make a current-state copy exact, truncate it and recreate its stream with `SHOW_INITIAL_ROWS = TRUE`. The first run then reloads every row:

```sql
CREATE DATABASE HT_STREAMS_QS_DB_CLONE CLONE HT_STREAMS_QS_DB;
USE SCHEMA HT_STREAMS_QS_DB_CLONE.CDC;

TRUNCATE TABLE ORDERS_ANALYTICS;
CREATE STREAM ORDERS_TO_ANALYTICS ON TABLE ORDERS
  SHOW_INITIAL_ROWS = TRUE;
```

Truncate before the first run. The apply procedure removes only rows that have `DELETE` records, so initial rows loaded into a populated copy duplicate it. For the change log, recreate its stream without `SHOW_INITIAL_ROWS`. The log keeps its history and records changes from clone time forward.

**Cloning a schema** that contains a Hybrid Table fails with error 392105. `IGNORE HYBRID TABLES` completes the clone without the Hybrid Table and its streams. Rebuild the Hybrid Table in the cloned schema, then recreate the streams:

```sql
CREATE SCHEMA HT_STREAMS_QS_DB.CDC_CLONE CLONE HT_STREAMS_QS_DB.CDC
  IGNORE HYBRID TABLES;
USE SCHEMA HT_STREAMS_QS_DB.CDC_CLONE;

TRUNCATE TABLE ORDERS_ANALYTICS;

CREATE HYBRID TABLE ORDERS (
  ORDER_ID     NUMBER(38,0)  PRIMARY KEY,
  CUSTOMER_ID  NUMBER(38,0)  NOT NULL,
  STATUS       VARCHAR(20)   NOT NULL,
  AMOUNT       NUMBER(12,2)  NOT NULL,
  UPDATED_AT   TIMESTAMP_NTZ NOT NULL DEFAULT CURRENT_TIMESTAMP()::TIMESTAMP_NTZ,
  INDEX IDX_ORDERS_CUSTOMER (CUSTOMER_ID)
) AS SELECT ORDER_ID, CUSTOMER_ID, STATUS, AMOUNT, UPDATED_AT
  FROM HT_STREAMS_QS_DB.CDC.ORDERS;

CREATE STREAM ORDERS_TO_ANALYTICS ON TABLE ORDERS
  SHOW_INITIAL_ROWS = TRUE;
```

Repeat the `CREATE STREAM` for each consumer, truncating each current-state copy first as described above, then resume the cloned tasks.

<!-- ------------------------ -->
## Streams Design Checklist

| Check | Recommendation |
|-------|----------------|
| One stream per consumer | Each independent destination gets its own stream; a consuming DML advances the whole window |
| Bootstrap | Create the stream with `SHOW_INITIAL_ROWS = TRUE` so one procedure does both the initial and incremental loads |
| Apply atomically | Delete then insert inside one explicit transaction; a rollback leaves changes in the stream |
| Deleted columns | `PRIMARY_KEY` (default) for current-state copies; `ALL` only where old values are needed |
| Destination | Standard or Iceberg table. For a Hybrid Table destination, stage in a standard table first |
| Explicit columns | Never `SELECT *` from a stream into a table |
| Bound variables | Bind every per-request value: session variables in worksheets, prepared statements in applications |
| Scheduling | Scheduled task, no `WHEN` clause; pick the longest interval your freshness target allows |
| Staleness | Alert on task failures and on `stale_after` approaching |
| Table size | Archive to a change log, then prune the Hybrid Table; account for prune deletes in current-state copies |

<!-- ------------------------ -->
## Get Started Faster with Cortex Code
Duration: 1

Use these prompts in [Cortex Code](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code) to apply this guide to your own workload:

> "Here is my Hybrid Table DDL: [paste DDL]. Create a stream, a standard-table copy, and a stored procedure that applies the stream with a transactional delete-then-insert, using explicit column lists."

> "I have three teams that need changes from the same Hybrid Table. Design one stream per consumer and the scheduled tasks to run them, and estimate warehouse usage for a [N]-minute schedule."

> "My Hybrid Table stream is close to its stale_after time. Find the task that consumes it, check its recent failures in TASK_HISTORY, and tell me how to recover."

<!-- ------------------------ -->
## Cleanup

```sql
USE ROLE HT_STREAMS_QS_ROLE;
ALTER TASK IF EXISTS HT_STREAMS_QS_DB.CDC.APPLY_ORDERS_TO_ANALYTICS_TASK SUSPEND;
ALTER TASK IF EXISTS HT_STREAMS_QS_DB.CDC.APPLY_ORDERS_TO_ICEBERG_TASK SUSPEND;
ALTER TASK IF EXISTS HT_STREAMS_QS_DB.CDC.APPEND_ORDERS_CHANGE_LOG_TASK SUSPEND;

USE ROLE ACCOUNTADMIN;
DROP DATABASE IF EXISTS HT_STREAMS_QS_DB_CLONE;
DROP DATABASE IF EXISTS HT_STREAMS_QS_DB;
DROP WAREHOUSE IF EXISTS HT_STREAMS_QS_WH;
DROP ROLE IF EXISTS HT_STREAMS_QS_ROLE;
```

<!-- ------------------------ -->
## Conclusion and Resources

### What You Learned

You can now:

- Read Hybrid Table changes from a stream and interpret `METADATA$ACTION` and `METADATA$ISUPDATE`
- Choose between primary-key-only and full deleted rows with `DELETED_ROW_COLUMNS`
- Keep standard-table and Iceberg copies in sync with a transactional delete-then-insert
- Keep a full change history and use it to prune the Hybrid Table safely
- Run each consumer on its own stream and a scheduled task

### When to Use Streams vs Watermark Change Detection

| Use Streams | Use a Timestamp Watermark |
|-------------|---------------------------|
| You need deletes as well as inserts and updates | Inserts and updates are enough |
| The table has no reliable `updated_at` column | The application always sets `updated_at` |
| You want exactly the committed changes since the last run | Approximate windows with some overlap are acceptable |
| Streams on Hybrid Tables are enabled on your account | You need a pattern that works on any account |

For the watermark approach, see [Change Detection Without Streams](https://www.snowflake.com/en/developers/guides/hybrid-tables-streaming-patterns/).

> **Need help with your Hybrid Table architecture?** Book a 30-minute session with our specialist team to discuss your use case, review your schema design, or troubleshoot performance: [Schedule a session](https://calendar.app.google/cGfVnKFe7xbeDqDo8)

### Related Resources

- [Introduction to Streams](https://docs.snowflake.com/en/user-guide/streams-intro)
- [Hybrid Tables](https://docs.snowflake.com/en/user-guide/tables-hybrid)
- [Hybrid Tables Best Practices](https://docs.snowflake.com/en/user-guide/tables-hybrid-best-practices)
- [Snowflake storage for Apache Iceberg tables](https://docs.snowflake.com/en/user-guide/tables-iceberg-internal-storage)
- [Introduction to Tasks](https://docs.snowflake.com/en/user-guide/tasks-intro)
- [Streaming and Change Detection Patterns for Hybrid Tables](https://www.snowflake.com/en/developers/guides/hybrid-tables-streaming-patterns/)

<!-- ------------------------ -->
## FAQ

**Q: Does Snowpipe Streaming work with Hybrid Tables?**

No. Streams capture changes *on* Hybrid Tables. Snowpipe Streaming *into* Hybrid Tables is not supported. To land streaming data in a Hybrid Table, see [HT as Ingest Buffer](https://www.snowflake.com/en/developers/guides/hybrid-tables-streaming-patterns/).

**Q: Do I need to enable change tracking on the Hybrid Table?**

No. Change tracking is always on for Hybrid Tables, and `ALTER TABLE ... SET CHANGE_TRACKING` returns an error.

**Q: Why are the non-key columns NULL on my delete records?**

That is the default, `DELETED_ROW_COLUMNS = PRIMARY_KEY`. Recreate the stream with `DELETED_ROW_COLUMNS = ALL` if the consumer needs the old values.

**Q: My consumer filters the stream with a WHERE clause. Why did the other changes disappear?**

A committed DML that reads a stream advances it past the whole window, not just the rows it selected. Give each consumer its own stream.

**Q: Does querying a stream in a dashboard or notebook consume it?**

No. Only a committed DML statement that reads the stream advances its offset. `SELECT` doesn't, and neither does a transaction that rolls back.

**Q: Can I use a triggered task instead of a schedule?**

No. Triggered tasks are not supported on Hybrid Table streams. A triggered task on a Hybrid Table stream can't be resumed, and a `WHEN SYSTEM$STREAM_HAS_DATA` clause makes every run fail. Use a scheduled task with no `WHEN` clause.

**Q: Can I write the changes straight into another Hybrid Table?**

Not in one statement. A DML that targets a Hybrid Table can't read a Hybrid Table stream. Consume into a standard table, then load the Hybrid Table from it.
