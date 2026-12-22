import json
import os
from decimal import Decimal

import snowflake.connector


REQUIRED_SETTINGS = [
    "SNOWFLAKE_ACCOUNT",
    "SNOWFLAKE_USER",
    "SNOWFLAKE_WAREHOUSE",
    "SNOWFLAKE_DATABASE",
    "SNOWFLAKE_SCHEMA",
]

missing = [name for name in REQUIRED_SETTINGS if not os.getenv(name)]
if missing:
    raise SystemExit(f"Missing environment variables: {', '.join(missing)}")

private_key_file = os.path.expanduser(
    os.getenv("SNOWFLAKE_PRIVATE_KEY_FILE", "~/.snowflake/rsa_key.p8")
)
if not os.path.exists(private_key_file):
    raise SystemExit(f"Private key not found: {private_key_file}")

connection = snowflake.connector.connect(
    account=os.environ["SNOWFLAKE_ACCOUNT"],
    user=os.environ["SNOWFLAKE_USER"],
    authenticator="SNOWFLAKE_JWT",
    private_key_file=private_key_file,
    role=os.getenv("SNOWFLAKE_ROLE", "SYSADMIN"),
    warehouse=os.environ["SNOWFLAKE_WAREHOUSE"],
    database=os.environ["SNOWFLAKE_DATABASE"],
    schema=os.environ["SNOWFLAKE_SCHEMA"],
    enable_server_session_keep_alive_auto_detection=False,
)

rows = [
    ("apple", 12, 0.50),
    ("banana", 20, 0.25),
    ("apple", 8, 0.50),
    ("banana", 10, 0.25),
]

try:
    cursor = connection.cursor()
    try:
        cursor.execute(
            """
            CREATE OR REPLACE TABLE FRUIT_SALES (
                FRUIT STRING,
                QUANTITY NUMBER,
                UNIT_PRICE NUMBER(10, 2)
            )
            """
        )
        cursor.executemany(
            "INSERT INTO FRUIT_SALES (FRUIT, QUANTITY, UNIT_PRICE) VALUES (%s, %s, %s)",
            rows,
        )
        cursor.execute(
            """
            SELECT
                FRUIT,
                SUM(QUANTITY) AS UNITS_SOLD,
                SUM(QUANTITY * UNIT_PRICE) AS REVENUE
            FROM FRUIT_SALES
            GROUP BY FRUIT
            ORDER BY FRUIT
            """
        )

        columns = [column[0].lower() for column in cursor.description]
        results = []
        for row in cursor.fetchall():
            record = {}
            for column, value in zip(columns, row):
                if isinstance(value, Decimal):
                    value = float(value)
                record[column] = value
            results.append(record)

        output = json.dumps(results, indent=2)
        print(output)
        with open("fruit_sales_summary.json", "w", encoding="utf-8") as output_file:
            output_file.write(output + "\n")
        print("Wrote fruit_sales_summary.json")
    finally:
        cursor.close()
finally:
    connection.close()
