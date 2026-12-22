author: Jay Miller
id: getting-started-with-snowflake-on-fly-sprites
language: en
summary: Create a persistent Fly.io Sprite, connect it to Snowflake with Python and key-pair authentication, build and query a demo table, and save your work with a checkpoint.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/solution-center/certification/partner-solution, snowflake-site:taxonomy/product/data-engineering, snowflake-site:taxonomy/snowflake-feature/connectors
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
open in snowflake: https://app.snowflake.com
tags: Fly.io, Sprites, Python, Key-Pair Authentication

# Getting Started with Snowflake on Fly.io Sprites
<!-- ------------------------ -->
## Overview

Duration: 2

Sprites are Linux computers for AI agents. Your Sprite keeps its filesystem between sessions, so you can install packages, create files, and run code, then return later to find everything as you left it.

In this guide, you will create a Sprite, install the Snowflake Connector for Python, and run a small data application. The application signs in to Snowflake with a key pair, creates a table, inserts sample rows, runs an aggregate query, and writes the results to a JSON file. You will then checkpoint the Sprite so its filesystem is saved.

### Prerequisites

- Basic familiarity with Python and SQL
- Access to the `ACCOUNTADMIN` role, or another role that can create warehouses, databases, and users and grant roles. A new trial account has it.

### What You'll Learn

- How to create and select a Fly.io Sprite
- How to install persistent Python dependencies in a Sprite
- How to create a Snowflake service user that signs in with a key pair
- How to create, load, and query a Snowflake table from Python
- How to verify persistence and create a checkpoint

### What You'll Need

- A [Fly.io](https://fly.io/) account
- A [Snowflake](https://signup.snowflake.com/) account
- A macOS or Linux terminal
- Your Snowflake account identifier

This guide uses [key-pair authentication](https://docs.snowflake.com/en/user-guide/key-pair-auth) with a dedicated service user. It works the same way whether you sign in to Snowsight with a password, SSO, or a Google account, and the script never handles a password.

### What You'll Build

- A persistent Fly.io Sprite named `snowflake-demo`
- A Snowflake service user named `SPRITES_DEMO`
- A Snowflake table named `SPRITES_DEMO.APP.FRUIT_SALES`
- A Python script that loads the table and writes `fruit_sales_summary.json`
- A Sprite checkpoint containing the Python packages, demo script, and query output

<!-- ------------------------ -->
## Create a Sprite

Duration: 3

Install the Sprites CLI on your local machine:

```bash
curl -fsSL https://sprites.dev/install.sh | sh
```

The installer places the CLI in `~/.local/bin`. If your shell cannot find `sprite`, add that directory to your `PATH` or restart your terminal.

Authenticate with your Fly.io account, then create and select a Sprite:

```bash
sprite login
sprite create --skip-console snowflake-demo
sprite use snowflake-demo
```

Confirm that you can run a command in the Sprite:

```bash
sprite exec -- python3 --version
```

Python is preinstalled in Sprites. Anything you install or create from this point forward is stored on the Sprite's persistent filesystem.

<!-- ------------------------ -->
## Set Up Python

Duration: 5

Open an interactive console in your Sprite:

```bash
sprite console
```

Create a project directory and a Python virtual environment:

```bash
mkdir -p /home/sprite/snowflake-demo
cd /home/sprite/snowflake-demo
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install "snowflake-connector-python>=5.4"
```

Generate a key pair for Snowflake. The private key stays on the Sprite; you will give Snowflake the public key in the next step.

```bash
mkdir -p ~/.snowflake
chmod 700 ~/.snowflake
openssl genrsa 2048 | openssl pkcs8 -topk8 -inform PEM -out ~/.snowflake/rsa_key.p8 -nocrypt
chmod 600 ~/.snowflake/rsa_key.p8
openssl rsa -in ~/.snowflake/rsa_key.p8 -pubout | grep -v "PUBLIC KEY" | tr -d '\n'; echo
```

The last command prints the public key as a single line that starts with `MIIB`. Copy it; you will paste it into Snowsight.

Create the demo script:

```bash
cat > snowflake_demo.py <<'PY'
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
PY
```

The script replaces only the `FRUIT_SALES` demo table on each run, so repeated runs produce the same results. Leave the console open for the next steps.

<!-- ------------------------ -->
## Prepare Snowflake

Duration: 4

Sign in to Snowsight and open a SQL worksheet. Paste the following statements and replace `<PUBLIC_KEY>` with the public key you copied from your Sprite. Run them with **Run All** (Cmd+Shift+Enter on macOS, Ctrl+Shift+Enter on Windows or Linux); the plain **Run** button only runs the statement under your cursor.

```sql
USE ROLE SYSADMIN;

CREATE WAREHOUSE IF NOT EXISTS SPRITES_WH
  WAREHOUSE_SIZE = 'XSMALL'
  AUTO_SUSPEND = 60
  AUTO_RESUME = TRUE;

CREATE DATABASE IF NOT EXISTS SPRITES_DEMO;

CREATE SCHEMA IF NOT EXISTS SPRITES_DEMO.APP;

USE ROLE ACCOUNTADMIN;

CREATE USER IF NOT EXISTS SPRITES_DEMO
  TYPE = SERVICE
  DEFAULT_ROLE = SYSADMIN
  RSA_PUBLIC_KEY = '<PUBLIC_KEY>';

GRANT ROLE SYSADMIN TO USER SPRITES_DEMO;
```

`SYSADMIN` creates and owns the warehouse, database, and schema. `ACCOUNTADMIN` creates `SPRITES_DEMO`, a service user that has no password and can only sign in with the key on your Sprite, and grants it `SYSADMIN`. If you substitute your own objects or role, the role the script uses needs `USAGE` on the warehouse, database, and schema, plus `CREATE TABLE` on the schema.

Find your Snowflake account identifier. In the Snowsight URL `https://app.snowflake.com/myorg/myaccount/`, the identifier is `myorg-myaccount`. You can also run `SELECT CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME();` in a worksheet.

<!-- ------------------------ -->
## Run the Query

Duration: 3

Back in your Sprite console, set the connection values:

```bash
export SNOWFLAKE_ACCOUNT='myorg-myaccount'
export SNOWFLAKE_USER='SPRITES_DEMO'
export SNOWFLAKE_ROLE='SYSADMIN'
export SNOWFLAKE_WAREHOUSE='SPRITES_WH'
export SNOWFLAKE_DATABASE='SPRITES_DEMO'
export SNOWFLAKE_SCHEMA='APP'
```

Replace the account identifier with your own. None of these values is a secret; the script reads the private key from `~/.snowflake/rsa_key.p8`. To use a key stored somewhere else, set `SNOWFLAKE_PRIVATE_KEY_FILE` to its path.

Run the script:

```bash
python snowflake_demo.py
```

You should see output similar to:

```json
[
  {
    "fruit": "apple",
    "units_sold": 20,
    "revenue": 10.0
  },
  {
    "fruit": "banana",
    "units_sold": 30,
    "revenue": 7.5
  }
]
Wrote fruit_sales_summary.json
```

The JSON summary is now stored at `/home/sprite/snowflake-demo/fruit_sales_summary.json`. Leave the console:

```bash
exit
```

If you open a new console session, activate the virtual environment and set the connection variables again before running the script.

<!-- ------------------------ -->
## Checkpoint and Verify

Duration: 2

From your local terminal, read the output file to confirm that it persisted after the console session ended:

```bash
sprite exec -- cat /home/sprite/snowflake-demo/fruit_sales_summary.json
```

Create a checkpoint of the Sprite's filesystem:

```bash
sprite checkpoint create --comment "Snowflake demo working"
sprite checkpoint list
```

The checkpoint includes the virtual environment, the Python script, the query output, and the private key in `~/.snowflake`. Treat checkpoints with the same care as the Sprite itself.

<!-- ------------------------ -->
## Clean Up

Duration: 1

If you no longer need the Sprite, destroy it from your local terminal:

```bash
sprite destroy -s snowflake-demo
```

If you created the demo user, warehouse, and database solely for this guide, you can remove them in Snowsight:

```sql
USE ROLE ACCOUNTADMIN;
DROP USER IF EXISTS SPRITES_DEMO;
DROP DATABASE IF EXISTS SPRITES_DEMO;
DROP WAREHOUSE IF EXISTS SPRITES_WH;
```

Do not run these statements if you used existing resources that you want to keep.

<!-- ------------------------ -->
## Conclusion & Resources

Duration: 1

You connected a persistent Fly.io Sprite to Snowflake with key-pair authentication, created and queried a table with Python, and saved the working state with a checkpoint. The same pattern can support data scripts, agent tools, and other workloads that benefit from a persistent computer.

Keep the private key out of source code, HTTP responses, and publicly accessible services. Sprite URLs are private by default. To revoke the Sprite's access, run `ALTER USER SPRITES_DEMO UNSET RSA_PUBLIC_KEY;` or drop the user.

### What You Learned

- How to create and use a Fly.io Sprite
- How to install Python packages that persist across sessions
- How to create a Snowflake service user with key-pair authentication
- How to connect to Snowflake with the Python connector and create, load, and query a table
- How to checkpoint and clean up a Sprite

### Related Resources

- [Fly.io Sprites Quickstart](https://docs.fly.io/sprites/quickstart)
- [Working with Sprites](https://docs.fly.io/sprites/working-with-sprites)
- [Sprites CLI Reference](https://docs.fly.io/sprites/cli/commands)
- [Snowflake Connector for Python](https://docs.snowflake.com/en/developer-guide/python-connector/python-connector)
- [Snowflake Key-Pair Authentication](https://docs.snowflake.com/en/user-guide/key-pair-auth)
- [Snowflake Guides Contribution Guide](https://github.com/Snowflake-Labs/sfquickstarts)
