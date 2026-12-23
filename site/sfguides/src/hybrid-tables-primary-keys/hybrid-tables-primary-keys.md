author: David Lavigne
id: hybrid-tables-primary-keys
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/data-engineering, snowflake-site:taxonomy/snowflake-feature/hybrid-tables
language: en
summary: How to design and manage primary keys on Snowflake Hybrid Tables when your data lacks a clean natural key: AUTOINCREMENT, standalone sequences, NOORDER vs. ORDER, and native UUID/UUIDV7 primary keys.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues

<!--
keywords: hybrid table, primary key, surrogate key, sequence, AUTOINCREMENT, IDENTITY, NOORDER, ORDER, sequence gaps, CURRVAL, NEXTVAL, UUID, UUIDV7, UUID_STRING, stored procedure, parent-child insert, OLTP, Unistore
related_concepts: NOORDER_SEQUENCE_AS_DEFAULT, sequence semantics, 64-bit signed integer, cross-node coordination, atomic transaction, enforced foreign key, CHECK constraint, composite primary key, time-ordered UUID
prerequisite_guides: getting-started-with-hybrid-tables
skill_level: intermediate
estimated_time_minutes: 30
snowflake_features: hybrid_tables, sequences, autoincrement, uuid, stored_procedures
-->

# Designing Primary Keys for Hybrid Tables
<!-- ------------------------ -->
## Overview

> **Note on Production Workloads:** The SQL in this quickstart uses string literals for clarity. Production OLTP workloads should use bound variables (parameterized queries). See [Best practices for hybrid tables](https://docs.snowflake.com/en/user-guide/tables-hybrid-best-practices) and [Optimizing Writes to Hybrid Tables](https://www.snowflake.com/en/developers/guides/hybrid-tables-write-optimization/).

Every [Hybrid Table](https://docs.snowflake.com/en/user-guide/tables-hybrid) requires an enforced `PRIMARY KEY` constraint ([`CREATE HYBRID TABLE`](https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table)). Data in a Hybrid Table is ordered by its primary key, and the primary key cannot be added or modified after table creation.

When your source data already has a stable, unique natural key (or composite key such as `(tenant_id, order_id)`), use it — subject to Hybrid Table key rules (no `VARIANT`, `OBJECT`, `ARRAY`, `GEOGRAPHY`, `GEOMETRY`, `VECTOR`, or `TIMESTAMP_TZ` columns, and no `COLLATE` clause on indexed columns; see [Limitations and unsupported features for hybrid tables](https://docs.snowflake.com/en/user-guide/tables-hybrid-limitations)).

When your data does **not** have a clean natural key, you need a **surrogate primary key**. Snowflake gives you three main options on Hybrid Tables:

1. **Column-level `AUTOINCREMENT` / `IDENTITY`** — backed by an internal sequence (`NOORDER` by default)
2. **Standalone [`CREATE SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/create-sequence)** — explicit `seq.NEXTVAL` control for parent-child inserts without `CURRVAL`
3. **Native [`UUID`](https://docs.snowflake.com/en/sql-reference/data-types-uuid) primary keys** — auto-generated with `DEFAULT UUID_STRING()` (random v4) or `DEFAULT UUIDV7()` (time-ordered v7)

This quickstart walks through each pattern with runnable SQL, explains why sequence gaps are expected behavior (not a bug), benchmarks `ORDER` vs. `NOORDER` under concurrency, and ends with a decision matrix for choosing the right primary key strategy.

### What You Will Learn

- How `AUTOINCREMENT` / `IDENTITY` defaults to `NOORDER` on Hybrid Tables and how to inspect it with [`GET_DDL`](https://docs.snowflake.com/en/sql-reference/functions/get_ddl) and `INFORMATION_SCHEMA.COLUMNS`
- Why sequence gaps occur — even on `ORDER` sequences — demonstrated with rollbacks and [`CHECK` constraint](https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table) failures
- How to use standalone sequences ([`CREATE SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/create-sequence)) with a `LANGUAGE SQL` stored procedure to insert parent-child rows and return the generated primary key (since Snowflake does not support `CURRVAL`)
- How `NOORDER` compares to `ORDER` under concurrent point writes, and what `NOORDER` guarantees (and does not guarantee)
- How to use native [`UUID`](https://docs.snowflake.com/en/sql-reference/data-types-uuid) primary keys with `DEFAULT UUID_STRING()` and time-ordered `DEFAULT UUIDV7()` ([GA Oct 30, 2026](https://docs.snowflake.com/en/release-notes/2026/other/2026-10-30-uuid-hybrid-tables-ga))

### Prerequisites

- A Snowflake paid account in an AWS, Microsoft Azure, or Google Cloud commercial region (see [Limitations and unsupported features for hybrid tables](https://docs.snowflake.com/en/user-guide/tables-hybrid-limitations))
- A role with `CREATE DATABASE` and `CREATE WAREHOUSE` privileges (such as `SYSADMIN`)
- Optional for the concurrency benchmark script: [Snowflake CLI (`snow`)](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) and Python 3.9+
- Completion of [Getting Started with Hybrid Tables](https://www.snowflake.com/en/developers/guides/getting-started-with-hybrid-tables/) (recommended)

<!-- ------------------------ -->
## Choosing a Primary Key Strategy

Before running the hands-on exercises, use this comparison to choose the right primary key pattern for your Hybrid Table:

| Strategy | DDL Pattern | Choose When | Key Trade-Offs |
| --- | --- | --- | --- |
| **Natural / Composite Key** | `PRIMARY KEY (tenant_id, order_id)` | Your data already has a stable, immutable business key and point lookups filter by it | Cannot include `VARIANT`, `ARRAY`, `OBJECT`, `GEOGRAPHY`, `GEOMETRY`, `VECTOR`, `TIMESTAMP_TZ`, or `COLLATE` columns ([Limitations](https://docs.snowflake.com/en/user-guide/tables-hybrid-limitations)) |
| **`AUTOINCREMENT` (`NOORDER`)** | `id NUMBER AUTOINCREMENT PRIMARY KEY` | You want the simplest, compact (8-byte) surrogate key for a single table with high write concurrency | Non-contiguous, out-of-order opaque 64-bit signed integers; no `CURRVAL` ([Using Sequences](https://docs.snowflake.com/en/user-guide/querying-sequences)) |
| **Standalone Sequence (`NOORDER`)** | `CREATE SEQUENCE ... NOORDER` + `seq.NEXTVAL` | You insert into parent and child Hybrid Tables and need to capture/return the generated ID in a `LANGUAGE SQL` stored procedure | Requires explicit `NEXTVAL` management in DML or stored procedures ([`CREATE SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/create-sequence)) |
| **Native `UUID` v4 (Random)** | `id UUID DEFAULT UUID_STRING() PRIMARY KEY` | Multiple services or clients generate IDs independently, or you want non-guessable identifiers | 16-byte binary key; random distribution; not supported in Snowpark or non-SQL UDFs ([`UUID`](https://docs.snowflake.com/en/sql-reference/data-types-uuid), [`UUID_STRING`](https://docs.snowflake.com/en/sql-reference/functions/uuid_string)) |
| **Native `UUID` v7 (Time-Ordered)** | `id UUID DEFAULT UUIDV7() PRIMARY KEY` | You want globally unique IDs that also sort chronologically by creation time and embed a millisecond timestamp | 16-byte binary key; not strictly monotonic if >64 UUIDs are generated in a single microsecond; same Snowpark/non-SQL UDF limitations ([`UUIDV7`](https://docs.snowflake.com/en/sql-reference/functions/uuidv7)) |

- **Prefer `NOORDER` over `ORDER`** for `AUTOINCREMENT` and standalone sequences on Hybrid Tables — `ORDER` forces cross-node coordination under concurrent writes (see Step 4).
- **Prefer `UUIDV7()` over `UUID_STRING()` (v4)** when you want chronological ordering or timestamp extraction from a UUID primary key.
- **Use `VARCHAR(36) DEFAULT UUID_STRING() PRIMARY KEY`** only if your workload requires Snowpark or Python/Java UDF compatibility where the native `UUID` type is not yet supported.

<!-- ------------------------ -->
## Setup

Create a dedicated database and X-Small warehouse for this lab. Hybrid Tables cannot be created in transient databases or schemas ([`CREATE HYBRID TABLE`](https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table)).

```sql
CREATE OR REPLACE DATABASE HT_PK_QS_DB;
USE DATABASE HT_PK_QS_DB;
USE SCHEMA PUBLIC;

CREATE OR REPLACE WAREHOUSE HT_PK_QS_WH
    WAREHOUSE_SIZE = 'XSMALL'
    AUTO_SUSPEND = 300
    AUTO_RESUME = TRUE;

USE WAREHOUSE HT_PK_QS_WH;
```

<!-- ------------------------ -->
## Step 1: AUTOINCREMENT / IDENTITY and Default NOORDER

On Hybrid Tables, [`AUTOINCREMENT` and `IDENTITY`](https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table) are synonymous and backed by an internal Snowflake sequence. Since [behavior change bundle 2024_01 (BCR 1483)](https://docs.snowflake.com/en/release-notes/bcr-bundles/2024_01/bcr-1483), new sequences and `AUTOINCREMENT` columns default to `NOORDER` (controlled by the `NOORDER_SEQUENCE_AS_DEFAULT` parameter).

Create two Hybrid Tables — one using the default `AUTOINCREMENT` syntax and one explicitly requesting `ORDER` — and inspect their definitions with [`GET_DDL`](https://docs.snowflake.com/en/sql-reference/functions/get_ddl) and `INFORMATION_SCHEMA.COLUMNS`:

```sql
CREATE OR REPLACE HYBRID TABLE ht_default_auto (
    id NUMBER AUTOINCREMENT PRIMARY KEY,
    payload VARCHAR(100)
);

CREATE OR REPLACE HYBRID TABLE ht_order_auto (
    id NUMBER AUTOINCREMENT START 1 INCREMENT 1 ORDER PRIMARY KEY,
    payload VARCHAR(100)
);

SELECT GET_DDL('TABLE', 'HT_DEFAULT_AUTO') AS ddl_default;
SELECT GET_DDL('TABLE', 'HT_ORDER_AUTO') AS ddl_order;

SELECT table_name, column_name, data_type, is_identity,
       identity_start, identity_increment, identity_ordered
FROM INFORMATION_SCHEMA.COLUMNS
WHERE table_name IN ('HT_DEFAULT_AUTO', 'HT_ORDER_AUTO')
  AND column_name = 'ID'
ORDER BY table_name;
```

In `GET_DDL('TABLE', 'HT_DEFAULT_AUTO')`, Snowflake explicitly records the default:

```sql
create or replace HYBRID TABLE HT_DEFAULT_AUTO (
	ID NUMBER(38,0) NOT NULL autoincrement start 1 increment 1 noorder,
	PAYLOAD VARCHAR(100),
	primary key (ID)
);
```

And `INFORMATION_SCHEMA.COLUMNS` reports `IDENTITY_ORDERED = 'NO'` for `HT_DEFAULT_AUTO` and `'YES'` for `HT_ORDER_AUTO`.

<!-- ------------------------ -->
## Step 2: Why Sequence Gaps Are Expected

As documented in [Using Sequences](https://docs.snowflake.com/en/user-guide/querying-sequences), **Snowflake does not guarantee gap-free sequence numbers** — even when `ORDER` is specified. Common causes include:

- **Rolled-back transactions:** Once a sequence value is allocated to an `INSERT`, rolling back the transaction does not return the value to the sequence.
- **Constraint violations:** If a row fails an enforced `CHECK`, `UNIQUE`, `PRIMARY KEY`, or `FOREIGN KEY` constraint on a Hybrid Table, the allocated sequence value is still consumed.
- **Pre-calculation and concurrency:** Snowflake may pre-calculate or reserve ranges of values across sessions and nodes.

Run the following test on a Hybrid Table configured with `ORDER` to see gaps happen immediately:

```sql
CREATE OR REPLACE HYBRID TABLE ht_gap_demo (
    id NUMBER AUTOINCREMENT START 1 INCREMENT 1 ORDER PRIMARY KEY,
    email VARCHAR(100) UNIQUE,
    amount NUMBER CHECK (amount > 0)
);

-- Insert 1: succeeds (ID = 1)
INSERT INTO ht_gap_demo (email, amount) VALUES ('a@example.com', 10);

-- Insert 2: rolled-back transaction consumes ID = 2
BEGIN TRANSACTION;
INSERT INTO ht_gap_demo (email, amount) VALUES ('rolledback@example.com', 20);
ROLLBACK;

-- Insert 3: succeeds (ID = 3, leaving a gap at 2)
INSERT INTO ht_gap_demo (email, amount) VALUES ('b@example.com', 30);

-- Insert 4: CHECK constraint violation consumes ID = 4
EXECUTE IMMEDIATE $$
BEGIN
    INSERT INTO ht_gap_demo (email, amount) VALUES ('bad@example.com', -5);
EXCEPTION
    WHEN STATEMENT_ERROR THEN
        RETURN 'Expected CHECK constraint failure consumed a sequence value';
END;
$$;

-- Insert 5: succeeds (ID = 5, leaving gaps at 2 and 4)
INSERT INTO ht_gap_demo (email, amount) VALUES ('c@example.com', 40);

SELECT id, email, amount
FROM ht_gap_demo
ORDER BY id;
```

Expected result:

| ID | EMAIL | AMOUNT |
| --- | --- | --- |
| 1 | a@example.com | 10 |
| 3 | b@example.com | 30 |
| 5 | c@example.com | 40 |

> **Key Takeaway:** Never rely on a sequence or `AUTOINCREMENT` column for contiguous numbering (such as invoice numbers or audit sequence checks). If you need gap-free numbering for reporting or display, compute it at query time with `ROW_NUMBER() OVER (ORDER BY ...)` (see [`SEQ1` / `SEQ2` / `SEQ4` / `SEQ8`](https://docs.snowflake.com/en/sql-reference/functions/seq1)).

<!-- ------------------------ -->
## Step 3: Standalone Sequences and Parent-Child Inserts (No `CURRVAL`)

Snowflake does **not** support `CURRVAL` ([Using Sequences — `currval` Not Supported](https://docs.snowflake.com/en/user-guide/querying-sequences)). In OLTP applications that insert a parent row and one or more child rows — and need to return the generated parent ID to the caller — use standalone sequences ([`CREATE SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/create-sequence)) inside a `LANGUAGE SQL` stored procedure:

1. Fetch `order_id_seq.NEXTVAL` into a local variable (`:v_order_id`).
2. Inside an atomic `BEGIN TRANSACTION ... COMMIT` block, insert into the parent Hybrid Table (`orders`) and the child Hybrid Table (`order_items`, with an enforced `FOREIGN KEY`).
3. Return `:v_order_id` to the application.

```sql
CREATE OR REPLACE SEQUENCE order_id_seq START = 1 INCREMENT = 1 NOORDER;
CREATE OR REPLACE SEQUENCE item_id_seq  START = 1 INCREMENT = 1 NOORDER;

SHOW SEQUENCES IN SCHEMA HT_PK_QS_DB.PUBLIC;

CREATE OR REPLACE HYBRID TABLE orders (
    order_id NUMBER PRIMARY KEY,
    customer_name VARCHAR(100) NOT NULL,
    created_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE OR REPLACE HYBRID TABLE order_items (
    item_id NUMBER PRIMARY KEY,
    order_id NUMBER NOT NULL,
    sku VARCHAR(50) NOT NULL,
    qty NUMBER NOT NULL CHECK (qty > 0),
    CONSTRAINT fk_items_order FOREIGN KEY (order_id) REFERENCES orders(order_id)
);

CREATE OR REPLACE PROCEDURE create_order_with_item(
    p_customer_name VARCHAR,
    p_sku VARCHAR,
    p_qty NUMBER
)
RETURNS NUMBER
LANGUAGE SQL
AS
$$
DECLARE
    v_order_id NUMBER;
BEGIN
    SELECT order_id_seq.NEXTVAL INTO :v_order_id;

    BEGIN TRANSACTION;
    INSERT INTO orders (order_id, customer_name)
    VALUES (:v_order_id, :p_customer_name);

    INSERT INTO order_items (item_id, order_id, sku, qty)
    VALUES (item_id_seq.NEXTVAL, :v_order_id, :p_sku, :p_qty);
    COMMIT;

    RETURN :v_order_id;
END;
$$;

CALL create_order_with_item('Acme Corp', 'WIDGET-100', 5);
CALL create_order_with_item('Globex', 'GADGET-200', 2);

SELECT o.order_id, o.customer_name, i.item_id, i.sku, i.qty
FROM orders o
JOIN order_items i ON o.order_id = i.order_id
ORDER BY o.order_id;
```

You can inspect standalone sequence properties at any time with [`SHOW SEQUENCES`](https://docs.snowflake.com/en/sql-reference/sql/show-sequences) or [`DESCRIBE SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/desc-sequence), and modify properties such as `ORDER`/`NOORDER` or `INCREMENT` with [`ALTER SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/alter-sequence). (Reversing the sign of `INCREMENT` can produce duplicate values — see [Altering a Sequence](https://docs.snowflake.com/en/user-guide/querying-sequences).)

<!-- ------------------------ -->
## Step 4: Benchmark `ORDER` vs. `NOORDER` Under Concurrency

For single-session sequential inserts, `ORDER` and `NOORDER` look similar. Under concurrent point writes, however, `ORDER` forces coordination across nodes to maintain increasing values, whereas `NOORDER` lets nodes allocate independent ranges without cross-node coordination ([`CREATE HYBRID TABLE`](https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table), [`CREATE SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/create-sequence)).

### Create the Benchmark Tables and Worker Procedure

```sql
CREATE OR REPLACE HYBRID TABLE ht_bench_order (
    id NUMBER AUTOINCREMENT START 1 INCREMENT 1 ORDER PRIMARY KEY,
    worker_id NUMBER,
    seq_num NUMBER,
    inserted_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE OR REPLACE HYBRID TABLE ht_bench_noorder (
    id NUMBER AUTOINCREMENT START 1 INCREMENT 1 NOORDER PRIMARY KEY,
    worker_id NUMBER,
    seq_num NUMBER,
    inserted_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

CREATE OR REPLACE PROCEDURE run_bench_worker(
    p_mode VARCHAR,
    p_worker_id NUMBER,
    p_iters NUMBER
)
RETURNS NUMBER
LANGUAGE SQL
AS
$$
DECLARE
    i NUMBER DEFAULT 1;
    t_start TIMESTAMP_NTZ;
    t_end TIMESTAMP_NTZ;
BEGIN
    t_start := CURRENT_TIMESTAMP();
    WHILE (i <= :p_iters) DO
        IF (:p_mode = 'ORDER') THEN
            INSERT INTO ht_bench_order (worker_id, seq_num) VALUES (:p_worker_id, :i);
        ELSE
            INSERT INTO ht_bench_noorder (worker_id, seq_num) VALUES (:p_worker_id, :i);
        END IF;
        i := i + 1;
    END WHILE;
    t_end := CURRENT_TIMESTAMP();
    RETURN DATEDIFF('millisecond', :t_start, :t_end);
END;
$$;
```

### Run the Concurrent Benchmark

Save the following script as `benchmark_order_vs_noorder.py`:

```python
#!/usr/bin/env python3
"""Concurrent ORDER vs. NOORDER benchmark for Hybrid Table AUTOINCREMENT primary keys."""

import argparse
import json
import statistics
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor


def run_worker(connection: str, mode: str, worker_id: int, iters: int) -> int:
    sql = (
        "USE DATABASE HT_PK_QS_DB; "
        "USE SCHEMA PUBLIC; "
        "USE WAREHOUSE HT_PK_QS_WH; "
        f"CALL run_bench_worker('{mode}', {worker_id}, {iters});"
    )
    res = subprocess.run(
        ["snow", "sql", "-c", connection, "--format", "JSON", "-q", sql],
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    return int(list(data[-1][0].values())[0])


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark ORDER vs. NOORDER on Hybrid Tables")
    parser.add_argument("--connection", required=True, help="Snowflake CLI connection name")
    parser.add_argument("--workers", type=int, default=16, help="Concurrent workers (default: 16)")
    parser.add_argument("--iters", type=int, default=50, help="Inserts per worker (default: 50)")
    args = parser.parse_args()

    for mode in ("ORDER", "NOORDER"):
        table = "ht_bench_order" if mode == "ORDER" else "ht_bench_noorder"
        subprocess.run(
            [
                "snow", "sql", "-c", args.connection, "-q",
                f"USE DATABASE HT_PK_QS_DB; USE SCHEMA PUBLIC; TRUNCATE TABLE {table};",
            ],
            capture_output=True,
            text=True,
            check=True,
        )
        t0 = time.perf_counter()
        with ThreadPoolExecutor(max_workers=args.workers) as ex:
            proc_times = list(
                ex.map(lambda w: run_worker(args.connection, mode, w, args.iters), range(1, args.workers + 1))
            )
        wall_ms = (time.perf_counter() - t0) * 1000
        p95 = sorted(proc_times)[int(len(proc_times) * 0.95)]
        print(
            f"MODE={mode:7s} | wall={wall_ms:7.0f}ms | "
            f"median={statistics.median(proc_times):6.0f}ms | p95={p95:6d}ms | "
            f"avg_per_insert={statistics.mean(proc_times) / args.iters:6.2f}ms"
        )


if __name__ == "__main__":
    main()
```

From a terminal with [Snowflake CLI](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) configured, run it with 16 concurrent workers × 50 single-row inserts (800 inserts per table):

```bash
python3 benchmark_order_vs_noorder.py --connection <your_connection_name> --workers 16 --iters 50
```

### Observed Results (X-Small Warehouse, 16 Workers × 50 Inserts)

| Mode | Wall Time | Median Worker (50 inserts) | P95 Worker | Avg / Insert | Min ID | Max ID |
| --- | --- | --- | --- | --- | --- | --- |
| `ORDER` | 31.6 s | 13,022 ms | 23,884 ms | 307.85 ms | 1 | 804 |
| `NOORDER` | 11.6 s | 3,320 ms | 4,076 ms | 66.39 ms | 1 | 4,249 |

`NOORDER` was **4.6× faster per insert** (and **5.9× faster at P95**) on the same X-Small warehouse.

### What `NOORDER` Guarantees — and Does Not Guarantee

Per [Sequence Semantics](https://docs.snowflake.com/en/user-guide/querying-sequences) and [`CREATE SEQUENCE`](https://docs.snowflake.com/en/sql-reference/sql/create-sequence):

- **Guaranteed:** Values are globally unique (provided the sign of `INCREMENT` does not change), differences between any two values are multiples of `INCREMENT`, and values fit in a 64-bit two's complement signed integer (`-2^63` to `2^63 - 1`).
- **Not guaranteed:** Values are not guaranteed to be contiguous, monotonically increasing, or bounded to a specific sign/range. Treat `NOORDER` IDs as **opaque unique 64-bit signed integers** — do not sort by ID to infer creation time (use an explicit `TIMESTAMP_NTZ` column instead), and do not add `CHECK (id > 0)` constraints on `NOORDER` sequence columns.

<!-- ------------------------ -->
## Step 5: Native `UUID` and Time-Ordered `UUIDV7()` Primary Keys

If your application generates IDs across distributed services, merges data from multiple sources, or simply prefers non-sequential identifiers, Hybrid Tables support the native [`UUID` data type](https://docs.snowflake.com/en/sql-reference/data-types-uuid) (128-bit binary) as a `PRIMARY KEY`, `FOREIGN KEY`, or secondary index ([GA Oct 30, 2026](https://docs.snowflake.com/en/release-notes/2026/other/2026-10-30-uuid-hybrid-tables-ga)).

You can auto-populate a `UUID` primary key on every `INSERT` using a `DEFAULT` expression:

- **`DEFAULT UUID_STRING()`** ([`UUID_STRING`](https://docs.snowflake.com/en/sql-reference/functions/uuid_string)) — generates a random RFC 4122 version 4 UUID (no ordering)
- **`DEFAULT UUIDV7()`** ([`UUIDV7`](https://docs.snowflake.com/en/sql-reference/functions/uuidv7)) — generates a time-ordered RFC 9562 version 7 UUID with an embedded Unix epoch millisecond timestamp

```sql
-- Random UUID (v4) primary key
CREATE OR REPLACE HYBRID TABLE ht_uuid_v4 (
    id UUID DEFAULT UUID_STRING() PRIMARY KEY,
    payload VARCHAR(100)
);

INSERT INTO ht_uuid_v4 (payload) VALUES ('first'), ('second'), ('third');
SELECT id, payload FROM ht_uuid_v4;

-- Time-ordered UUID (v7) primary key
CREATE OR REPLACE HYBRID TABLE ht_uuid_v7 (
    id UUID DEFAULT UUIDV7() PRIMARY KEY,
    payload VARCHAR(100)
);

INSERT INTO ht_uuid_v7 (payload) VALUES ('first'), ('second'), ('third');

-- Extract the embedded creation timestamp (milliseconds) from UUIDv7
SELECT id,
       payload,
       TO_TIMESTAMP_NTZ(EXTRACT(EPOCH_MILLISECOND FROM id), 3) AS created_ntz
FROM ht_uuid_v7
ORDER BY id;
```

### `UUID` Data Type Limitations to Know

Per the [`UUID` data type reference](https://docs.snowflake.com/en/sql-reference/data-types-uuid):

- Not supported in stored procedures or UDFs written in languages other than SQL (such as Python or Java), or in Snowpark.
- Not supported with differential privacy or sensitive data classification.
- If your workload requires Python/Java UDFs or Snowpark compatibility, you can use `VARCHAR(36) DEFAULT UUID_STRING() PRIMARY KEY` instead (at the cost of storing 36 characters rather than 16-byte binary).

<!-- ------------------------ -->
## Cleanup

Remove all objects created during this quickstart:

```sql
DROP DATABASE IF EXISTS HT_PK_QS_DB;
DROP WAREHOUSE IF EXISTS HT_PK_QS_WH;
```

<!-- ------------------------ -->
## Conclusion and Resources

When a Hybrid Table lacks a clean natural key, `AUTOINCREMENT` (`NOORDER`), standalone sequences, and native `UUID` / `UUIDV7()` primary keys each solve a distinct set of OLTP requirements — without sacrificing write concurrency or expecting gap-free numbering.

### Documentation References

- [Hybrid tables overview](https://docs.snowflake.com/en/user-guide/tables-hybrid)
- [`CREATE HYBRID TABLE` reference](https://docs.snowflake.com/en/sql-reference/sql/create-hybrid-table)
- [Best practices for hybrid tables](https://docs.snowflake.com/en/user-guide/tables-hybrid-best-practices)
- [Limitations and unsupported features for hybrid tables](https://docs.snowflake.com/en/user-guide/tables-hybrid-limitations)
- [Using Sequences (Sequence Semantics, `CURRVAL`, `GETNEXTVAL`)](https://docs.snowflake.com/en/user-guide/querying-sequences)
- [`CREATE SEQUENCE` reference](https://docs.snowflake.com/en/sql-reference/sql/create-sequence)
- [`ALTER SEQUENCE` reference](https://docs.snowflake.com/en/sql-reference/sql/alter-sequence)
- [BCR 1483: New sequences and columns use `NOORDER` by default](https://docs.snowflake.com/en/release-notes/bcr-bundles/2024_01/bcr-1483)
- [`UUID` data type reference](https://docs.snowflake.com/en/sql-reference/data-types-uuid)
- [`UUID_STRING` function reference (v4 random / v5 named)](https://docs.snowflake.com/en/sql-reference/functions/uuid_string)
- [`UUIDV7` function reference (v7 time-ordered)](https://docs.snowflake.com/en/sql-reference/functions/uuidv7)
- [Oct 30, 2026: `UUID` data type in hybrid tables (GA)](https://docs.snowflake.com/en/release-notes/2026/other/2026-10-30-uuid-hybrid-tables-ga)

### Related Quickstarts

- [Getting Started with Hybrid Tables](https://www.snowflake.com/en/developers/guides/getting-started-with-hybrid-tables/)
- [Optimizing Writes to Hybrid Tables](https://www.snowflake.com/en/developers/guides/hybrid-tables-write-optimization/)
- [Data Management and Operations Patterns for Hybrid Tables](https://www.snowflake.com/en/developers/guides/hybrid-tables-operations-patterns/)
