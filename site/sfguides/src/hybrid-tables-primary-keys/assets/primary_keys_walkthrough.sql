-- End-to-end SQL walkthrough for: Designing Primary Keys for Hybrid Tables
-- Prerequisite: run assets/setup.sql first.

USE DATABASE HT_PK_QS_DB;
USE SCHEMA PUBLIC;
USE WAREHOUSE HT_PK_QS_WH;

-- =============================================================================
-- 1. Verify Default AUTOINCREMENT Behavior (NOORDER) on Hybrid Tables
-- =============================================================================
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

-- =============================================================================
-- 2. Why Sequence Gaps Happen (Even with ORDER)
-- =============================================================================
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

-- =============================================================================
-- 3. Standalone Sequences + Parent/Child Hybrid Tables (No CURRVAL)
-- =============================================================================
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

-- =============================================================================
-- 4. Setup for ORDER vs. NOORDER Concurrency Benchmark
-- =============================================================================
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

-- Quick single-session smoke test of the benchmark procedure
CALL run_bench_worker('ORDER', 0, 5);
CALL run_bench_worker('NOORDER', 0, 5);

SELECT 'ORDER' AS mode, COUNT(*) AS rows_loaded, MIN(id) AS min_id, MAX(id) AS max_id
FROM ht_bench_order
UNION ALL
SELECT 'NOORDER' AS mode, COUNT(*), MIN(id), MAX(id)
FROM ht_bench_noorder;

-- =============================================================================
-- 5. Native UUID and Time-Ordered UUIDV7() Primary Keys
-- =============================================================================
CREATE OR REPLACE HYBRID TABLE ht_uuid_v4 (
    id UUID DEFAULT UUID_STRING() PRIMARY KEY,
    payload VARCHAR(100)
);

INSERT INTO ht_uuid_v4 (payload) VALUES ('first'), ('second'), ('third');
SELECT id, payload FROM ht_uuid_v4;

CREATE OR REPLACE HYBRID TABLE ht_uuid_v7 (
    id UUID DEFAULT UUIDV7() PRIMARY KEY,
    payload VARCHAR(100)
);

INSERT INTO ht_uuid_v7 (payload) VALUES ('first'), ('second'), ('third');

SELECT id,
       payload,
       TO_TIMESTAMP_NTZ(EXTRACT(EPOCH_MILLISECOND FROM id), 3) AS created_ntz
FROM ht_uuid_v7
ORDER BY id;
