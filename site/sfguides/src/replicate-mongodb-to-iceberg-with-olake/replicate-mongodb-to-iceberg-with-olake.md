author: Shubham Baldava
id: replicate-mongodb-to-iceberg-with-olake
language: en
summary: Replicate MongoDB into Snowflake-managed Apache Iceberg tables with OLake Go, then query and govern them in Snowflake
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/solution-center/certification/partner-solution, snowflake-site:taxonomy/product/data-engineering, snowflake-site:taxonomy/snowflake-feature/apache-iceberg
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
fork repo link: https://github.com/datazip-inc/olake-go
tags: Apache Iceberg, CDC, MongoDB, OLake Go

# Replicate MongoDB to Iceberg with OLake Go and Query It in Snowflake
<!-- ------------------------ -->
## Overview

Duration: 5

### What You'll Build

A change data capture (CDC) pipeline from MongoDB into Snowflake, where the collections land as Snowflake-managed Apache Iceberg tables. OLake Go, an open source (Apache 2.0) ingestion tool, reads the MongoDB change stream, writes Iceberg files, and commits them to Snowflake's Horizon catalog through the Iceberg REST API. The tables appear in Snowsight as soon as a sync commits. There is no staging bucket, no external volume, no `CREATE ICEBERG TABLE` and no refresh step. DuckDB and Spark can read the same tables through the same catalog endpoint.

### What You'll Learn

- How to prepare a Snowflake account for Iceberg writes through the Horizon catalog: a database set to the Snowflake catalog, a role, a service user, a network policy and a programmatic access token (PAT)
- How to run OLake Go with Docker and connect a MongoDB change stream as the source
- How the first full copy and the later change-only syncs land as Iceberg data and delete files
- How to query the tables in Snowsight, and what the `_op_type` column tells you
- How to give an analyst role read access, and how that access holds across later syncs

### What You'll Need

- A Snowflake account where you can run the one-time setup as `ACCOUNTADMIN`, on AWS or Google Cloud (DuckDB attaches REST catalogs backed by S3 and GCS only; Azure works for Snowflake and Spark)
- MongoDB 5 or later running as a replica set (a single node is fine; MongoDB Atlas is already a replica set)
- Docker on a machine that can reach MongoDB and the Snowflake endpoint
- About 30 minutes

### How It Works

OLake Go runs as a small set of containers: a UI, a worker and a workflow service. A job pairs a source with a destination. The first sync records the current change-stream position, copies each collection in parallel chunks and writes Parquet data files. Every later sync resumes the change stream from the saved position and replays only the inserts, updates and deletes since then. Each sync ends with one commit to Horizon: OLake Go asks Horizon for short-lived storage credentials, uploads the data and delete files, then posts the new snapshot to the catalog.

OLake Go picks the Iceberg delete format from the engines you say will read the tables. For Snowflake, DuckDB and Spark together it picks positional deletes (Iceberg format version 2), which all three read.

### Prerequisites

- `ACCOUNTADMIN` in Snowflake
- Admin access to the MongoDB replica set, to create a user
- Familiarity with SQL and Docker

<!-- ------------------------ -->
## Set Up Snowflake

Duration: 10

Run the following once in a Snowsight worksheet as `ACCOUNTADMIN`. It creates the database the Iceberg tables land in, a role OLake Go writes as, a service user that holds the token, and the network policy the token needs.

### Step 1: Database, Role and Service User

```sql
-- Set Up Snowflake: Step 1
-- Execute in: Snowsight
USE ROLE ACCOUNTADMIN;

-- A small warehouse for your own queries, and the database OLake Go writes into.
CREATE WAREHOUSE IF NOT EXISTS OLAKE_WH WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;
CREATE DATABASE IF NOT EXISTS OLAKE_DEMO;
ALTER DATABASE OLAKE_DEMO SET CATALOG = 'SNOWFLAKE';
ALTER DATABASE OLAKE_DEMO SET EXTERNAL_VOLUME = 'SNOWFLAKE_MANAGED';

-- The role OLake Go uses. It creates one schema per job; tables are created inside it.
CREATE ROLE IF NOT EXISTS OLAKE_ROLE;
GRANT USAGE, CREATE SCHEMA ON DATABASE OLAKE_DEMO TO ROLE OLAKE_ROLE;
GRANT USAGE ON WAREHOUSE OLAKE_WH TO ROLE OLAKE_ROLE;
GRANT ROLE OLAKE_ROLE TO ROLE SYSADMIN;

-- A service user for OLake Go. It holds the programmatic access token.
CREATE USER IF NOT EXISTS OLAKE_SVC TYPE = SERVICE DEFAULT_ROLE = OLAKE_ROLE;
GRANT ROLE OLAKE_ROLE TO USER OLAKE_SVC;
```

`CATALOG = 'SNOWFLAKE'` and `EXTERNAL_VOLUME = 'SNOWFLAKE_MANAGED'` on the database make every table OLake Go creates a Snowflake-managed Iceberg table on Snowflake's own storage. To keep the files in your own bucket instead, create an external volume and name it here.

### Step 2: Network Policy, Account Details and Token

Snowflake issues a programmatic access token to a service user only when a network policy covers that user. The policy below lets the token be used only from the IP address OLake Go connects from. On a laptop that is your public IP (`curl -s https://checkip.amazonaws.com` prints it); on a server it is the server's egress IP or NAT gateway.

```sql
-- Set Up Snowflake: Step 2
-- Execute in: Snowsight
USE ROLE ACCOUNTADMIN;
USE SCHEMA OLAKE_DEMO.PUBLIC;
CREATE NETWORK RULE IF NOT EXISTS olake_ip
  MODE = INGRESS TYPE = IPV4 VALUE_LIST = ('<OLake Go egress IP>/32');
CREATE NETWORK POLICY IF NOT EXISTS olake_network_policy
  ALLOWED_NETWORK_RULE_LIST = ('OLAKE_DEMO.PUBLIC.olake_ip');
ALTER USER OLAKE_SVC SET NETWORK_POLICY = olake_network_policy;

-- The account identifier and region OLake Go asks for.
SELECT CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME() AS account_identifier,
       CURRENT_REGION() AS region;

-- The token. Snowflake shows the secret once; copy it straight into OLake Go.
ALTER USER OLAKE_SVC ADD PROGRAMMATIC ACCESS TOKEN OLAKE_PAT
  ROLE_RESTRICTION = 'OLAKE_ROLE' DAYS_TO_EXPIRY = 30;
```

Keep the `account_identifier` and `region` values from the `SELECT`; the destination step uses both.

> **Important:** Without a network policy on the user, the last statement fails with `Network Policy is required when creating a programmatic access token for user OLAKE_SVC`. The policy applies to every use of the token, so DuckDB or Spark in the optional step must also connect from an address in `olake_ip`; add their IPs to `VALUE_LIST` if they run elsewhere. `ROLE_RESTRICTION` pins the token to `OLAKE_ROLE`, so a leaked token cannot act as `ACCOUNTADMIN`. Tokens expire after `DAYS_TO_EXPIRY` (15 by default, 365 at most); an expired token fails with `Programmatic access token is expired.`, and a new one is added with the same statement and a new name.

### Step 3: Check the Token

This is the same exchange OLake Go makes on every sync. A good token returns a JSON object with an `access_token`.

```bash
curl -s -X POST "https://<account_identifier>.snowflakecomputing.com/polaris/api/catalog/v1/oauth/tokens" \
  -H 'Content-Type: application/x-www-form-urlencoded' \
  --data-urlencode grant_type=client_credentials \
  --data-urlencode scope=session:role:OLAKE_ROLE \
  --data-urlencode client_secret=<your PAT>
```

<!-- ------------------------ -->
## Run OLake Go

Duration: 5

Start OLake UI with the command from the [OLake Go quickstart](https://olake.io/docs/getting-started/quickstart/):

```bash
curl -sSL https://raw.githubusercontent.com/datazip-inc/olake-ui/master/docker-compose-v1.yml | docker compose -f - up -d
```

When the containers are up, open `http://localhost:8000` and sign in with the default user `admin` and password `password`. Change the password before you expose the UI to anyone else.

Docker Compose suits this guide. For production, OLake Go also runs on Kubernetes with the [OLake Go Helm chart](https://olake.io/docs/install/kubernetes/), and the UI steps below are the same there. With either deployment, the source, destination, job and streams can also be kept as files in Git with [OLake Go GitOps](https://olake.io/docs/install/gitops/) instead of being created in the UI.

Two things to know before you create anything:

- A database running on the same machine as the containers is reached as `host.docker.internal`, not `localhost`.
- Keep the OLake Go version on the source at the latest release. This guide was run on OLake UI v0.8.2 with OLake Go v1.1.0.

<!-- ------------------------ -->
## Prepare MongoDB

Duration: 5

OLake Go reads MongoDB changes through change streams, which MongoDB builds on the replica set oplog.

| Setting | Value | Why it matters |
|---|---|---|
| Replica set | Any name, even a single node | Change streams exist only in replica set mode. Atlas clusters are already replica sets. |
| Oplog retention | Longer than your longest pause between syncs | OLake Go resumes from a change-stream position saved after each sync. OLake Go warns below 7 days. |
| User | `read` on the database plus `clusterMonitor` | The first sync reads the collections; the change stream needs oplog access. |

### Create the OLake Go User

```javascript
// Prepare MongoDB: user
// Execute in: mongosh, connected to the primary
use admin
db.createUser({
  user: "olake", pwd: "<password>",
  roles: [{ role: "read", db: "shop" }, { role: "clusterMonitor", db: "admin" }]
})
rs.status().members.map(m => m.stateStr)   // expect one PRIMARY
```

On MongoDB Atlas, create the user under Database Access with the same two roles and allow OLake Go's IP under Network Access. The [MongoDB setup guide](https://olake.io/docs/connectors/mongodb/cdc_setup) has the Atlas screens.

### Create the Sample Data

The rest of this guide uses these two collections. Run the script as is to follow along with the same numbers, or point OLake Go at collections of your own.

```javascript
// Prepare MongoDB: sample data (8 customers, 40 orders)
// Execute in: mongosh
use shop
db.customers.insertMany([
  { _id: 1, name: "Aarav Mehta",  email: "aarav@example.com", city: "Mumbai",    tier: "gold" },
  { _id: 2, name: "Priya Sharma", email: "priya@example.com", city: "Bengaluru", tier: "silver" },
  { _id: 3, name: "Liam Carter",  email: "liam@example.com",  city: "Austin",    tier: "bronze" },
  { _id: 4, name: "Sofia Rossi",  email: "sofia@example.com", city: "Milan",     tier: "gold" },
  { _id: 5, name: "Kenji Tanaka", email: "kenji@example.com", city: "Tokyo",     tier: "silver" },
  { _id: 6, name: "Emma Schulz",  email: "emma@example.com",  city: "Berlin",    tier: "bronze" },
  { _id: 7, name: "Noah Kim",     email: "noah@example.com",  city: "Seoul",     tier: "gold" },
  { _id: 8, name: "Zara Ali",     email: "zara@example.com",  city: "Dubai",     tier: "silver" }
])
const products = ["Laptop", "Headphones", "Monitor", "Keyboard", "Mouse", "Webcam"]
const statuses = ["placed", "shipped", "delivered"]
db.orders.insertMany(Array.from({ length: 40 }, (_, i) => ({
  _id: i + 1, customer_id: 1 + ((i + 1) % 8), product: products[(i + 1) % 6],
  amount: 20 + (((i + 1) * 7919) % 120000) / 100, status: statuses[(i + 1) % 3],
  created_at: new Date()
})))
db.customers.countDocuments()   // 8
db.orders.countDocuments()      // 40
```

<!-- ------------------------ -->
## Connect MongoDB in OLake Go

Duration: 3

1. In OLake UI, open **Sources** and click **Create Source**. Pick **MongoDB** as the connector, name the source (this guide uses `mongodb_shop`) and keep the **OLake Go Version** on the latest release.
2. Under **Change data capture (CDC)**, leave **Enable CDC** on. MongoDB needs no other CDC field.
3. Under **Connection details**, fill in:

| Field | Value |
|---|---|
| Hosts | `host.docker.internal:27017` for a local replica set, or each member as `host:port` |
| Database Name | `shop` |
| Auth DB | `admin` |
| Username / Password | The `olake` user from Prepare MongoDB |
| Replica Set | The replica set name, for example `rs0` |

For Atlas, enter the single SRV host under **Hosts** and turn **Use SRV** on.

![Create Source: MongoDB connection details](assets/01-mongodb-source-form.jpg)


4. Click **Create**. OLake Go tests the connection, then checks the CDC prerequisites. A fresh replica set passes the required check and shows one warning, `oplog_retention`, with the current oplog window and the recommended 7 days. Click **Continue anyway** for this guide; in production, size the oplog first.

![Source test: connection and CDC check pass; oplog_retention warns on a fresh replica set](assets/02-mongodb-source-checks.jpg)


<!-- ------------------------ -->
## Create the Horizon Destination

Duration: 3

1. Open **Destinations** and click **Create Destination**.
2. Pick **Apache Iceberg** as the connector, **Horizon** as the **Catalog Type** and **Programmatic Access Token (PAT)** as the **Authentication Type**.
3. Fill in the fields as OLake UI labels them:

| Field | Value |
|---|---|
| Horizon Iceberg REST Catalog URI | `https://<account_identifier>.snowflakecomputing.com/polaris/api/catalog`, with the `account_identifier` from Set Up Snowflake, Step 2 |
| Snowflake Database | `OLAKE_DEMO` |
| Programmatic Access Token | The PAT from Set Up Snowflake, Step 2 |
| Session Role Scope | `session:role:OLAKE_ROLE` |
| Cloud Storage Region | The `region` from Set Up Snowflake, Step 2 (`SELECT CURRENT_REGION();`), for example `AWS_AP_SOUTH_1` |

Enter `horizon` as **Catalog Name** and leave **Enable Arrow Writes** off.

![Horizon destination fields as OLake UI labels them](assets/03-horizon-destination-form-masked.png)


OLake Go also authenticates to Horizon with key-pair authentication or External OAuth instead of a PAT; see the [Horizon catalog setup in the OLake Go docs](https://olake.io/docs/writers/iceberg/catalog/rest/?rest-catalog=horizon).

4. Click **Create**. OLake Go exchanges the token at the Horizon endpoint and saves the destination.

<!-- ------------------------ -->
## Create the Job and Run the First Sync

Duration: 5

1. Open **Jobs** and click **Create Job**. Name it `mongodb_to_snowflake` and pick a **Frequency**. The frequency is how often the change stream is drained, not how often a full copy runs.
2. Select the `mongodb_shop` source and, under **Apache Iceberg**, the Horizon destination.
3. Under **Advanced Settings**, set **Target Query Engines** to Snowflake, plus DuckDB and Apache Spark if they will read the tables too. OLake Go picks an Iceberg delete format all of them can read.
4. Click **Next**. OLake Go tests the source and the destination, discovers the collections and opens the **Streams** page.
5. Tick `customers` and `orders`. Leave the sync mode on **Full Refresh + CDC**, the ingestion mode on **Upsert** and the **Upsert Type** as OLake Go set it (**Positional Deletes**, Iceberg format version V2, for these three engines).
6. Turn **Normalization** on for both collections. Click **Bulk Configure**, tick **Sync all**, click **Configure Streams**, switch **Normalization** on, then **Review Changes** and **Apply Changes**. Normalization is off by default for MongoDB; without it, each document lands as JSON text in a single `data` column instead of one column per top-level field.
7. Click **Create Job** and confirm, then open the job's menu and choose **Sync Now**.

![Job configuration with Snowflake, DuckDB and Apache Spark as target query engines](assets/04-job-config-engines.jpg)

![Streams page: Positional Deletes resolved; Normalization starts off for MongoDB](assets/05-normalization-off-default.png)

![Bulk Configure: Normalization on for both collections](assets/06-bulk-configure-normalization-on.jpg)


The destination schema is named after the job and the source database: job `mongodb_to_snowflake` on database `shop` writes to schema `mongodb_to_snowflake_shop`. The **Iceberg DB** field at the top of the Streams page changes it before the first sync.

Based on the run behind this guide, the first sync copied 8 customers and 40 orders (48 records) in 36 seconds, including the container start-up.

<!-- ------------------------ -->
## Query the Tables in Snowsight

Duration: 3

There is no registration step. The schema and tables OLake Go committed through Horizon are already Snowflake-managed Iceberg tables in `OLAKE_DEMO`. OLake Go creates them with lowercase names, so Snowflake needs the double quotes.

```sql
-- Query the Tables in Snowsight
-- Execute in: Snowsight
USE ROLE ACCOUNTADMIN;
USE WAREHOUSE OLAKE_WH;

SHOW ICEBERG TABLES IN SCHEMA OLAKE_DEMO."mongodb_to_snowflake_shop";

SELECT "_id", "name", "email", "city", "tier", "_op_type"
FROM OLAKE_DEMO."mongodb_to_snowflake_shop"."customers"
ORDER BY "_id";
```

`SHOW ICEBERG TABLES` reports `catalog_name = SNOWFLAKE`, `iceberg_table_type = MANAGED` and `external_volume_name = SNOWFLAKE_MANAGED`. Snowflake treats them as its own managed Iceberg tables, not as external tables that need a refresh.

![SHOW ICEBERG TABLES in Snowsight: both tables are Snowflake-managed, on Snowflake storage](assets/09-show-iceberg-tables.png)


OLake Go adds its own columns to every table: `_olake_id` (a hash of the document key), `_op_type`, `_olake_timestamp`, `_cdc_timestamp` and, for MongoDB, `_cdc_resume_token`. `_op_type` is `r` for a row from the first sync, `c` for an insert, `u` for an update and `d` for a delete.

With Normalization on, each top-level document field is a column. In this run `_id` and `customer_id` arrived as `NUMBER`, `amount` as `FLOAT`, `created_at` as `TIMESTAMP_LTZ` and strings as `VARCHAR`. Nested objects and arrays arrive as `VARCHAR` holding JSON; parse them with `PARSE_JSON()`.

<!-- ------------------------ -->
## Change Documents and Sync Again

Duration: 3

Make a few changes in MongoDB, including a delete, then run **Sync Now** again.

```javascript
// Change Documents and Sync Again
// Execute in: mongosh
use shop
db.customers.insertOne({ _id: 9, name: "Maya Patel", email: "maya@example.com", city: "Pune", tier: "silver" })
db.orders.insertMany([
  { _id: 41, customer_id: 9, product: "Laptop", amount: 1299.00, status: "placed", created_at: new Date() },
  { _id: 42, customer_id: 9, product: "Mouse",  amount: 25.50,   status: "placed", created_at: new Date() }
])
db.customers.updateOne({ _id: 3 }, { $set: { tier: "gold" } })
db.customers.updateOne({ _id: 8 }, { $set: { city: "Abu Dhabi" } })
db.orders.updateOne({ _id: 1 }, { $set: { status: "delivered" } })
db.customers.deleteOne({ _id: 6 })
```

That is 7 changes: 3 inserts, 3 updates and 1 delete. The second sync read 7 change events and finished in 26 seconds. For `customers` it wrote one data file with 4 rows (the insert, the new versions of the 2 updated documents and a row for the delete) and one positional delete file that retires 3 old rows. OLake Go's commit report in the sync log shows it: `addedDataFiles=1`, `addedRecords=4`, `addedPositionalDeleteFiles=1`, `addedPositionalDeletes=3`.

Snowflake shows the result with no refresh:

```sql
-- Change Documents and Sync Again: verify
-- Execute in: Snowsight
SELECT "_id", "name", "city", "tier", "_op_type"
FROM OLAKE_DEMO."mongodb_to_snowflake_shop"."customers"
ORDER BY "_id";
```

Liam Carter is `gold` and Zara Ali moved to Abu Dhabi, both with `_op_type = 'u'`, and Maya Patel arrives with `'c'`. Emma Schulz (`_id` 6) is still a row, with `_op_type = 'd'` and her other fields empty: OLake Go keeps deleted documents as delete markers instead of dropping the row. Add `WHERE "_op_type" <> 'd'` to read only live documents.

![Snowsight after the change syncs: u, c and the d marker for the deleted document (taken after the third sync, so Lucas Silva and Priya Sharma's update also show)](assets/07-customers-with-delete.jpg)


When a new field appears in the documents, OLake Go adds the column to the Iceberg table on the next sync and Snowflake shows it. Widening type changes are applied; narrowing or incompatible changes fail the sync rather than corrupt the table.

<!-- ------------------------ -->
## Give an Analyst Read Access

Duration: 3

The tables are Snowflake objects, so read access works through roles like any other table. This step grants a reader role, gives it to your own user so you can switch to it, and then shows that the access holds after OLake Go commits more data.

```sql
-- Give an Analyst Read Access
-- Execute in: Snowsight
USE ROLE ACCOUNTADMIN;
CREATE ROLE IF NOT EXISTS DATA_ANALYST;
GRANT USAGE ON WAREHOUSE OLAKE_WH TO ROLE DATA_ANALYST;
GRANT USAGE ON DATABASE OLAKE_DEMO TO ROLE DATA_ANALYST;
GRANT USAGE ON SCHEMA OLAKE_DEMO."mongodb_to_snowflake_shop" TO ROLE DATA_ANALYST;
GRANT SELECT ON ALL ICEBERG TABLES IN SCHEMA OLAKE_DEMO."mongodb_to_snowflake_shop" TO ROLE DATA_ANALYST;

-- A role must be granted to your user before USE ROLE works.
SET me = CURRENT_USER();
GRANT ROLE DATA_ANALYST TO USER IDENTIFIER($me);
```

Now make two more changes in MongoDB and run **Sync Now** a third time:

```javascript
// Third sync
// Execute in: mongosh
use shop
db.customers.insertOne({ _id: 10, name: "Lucas Silva", email: "lucas@example.com", city: "São Paulo", tier: "bronze" })
db.customers.updateOne({ _id: 2 }, { $set: { email: "priya.sharma@example.com" } })
```

The third sync read 2 change events in 27 seconds. Query as the analyst:

```sql
-- Give an Analyst Read Access: verify
-- Execute in: Snowsight
USE ROLE DATA_ANALYST;
USE WAREHOUSE OLAKE_WH;
SELECT "_id", "name", "email", "city", "tier", "_op_type"
FROM OLAKE_DEMO."mongodb_to_snowflake_shop"."customers"
WHERE "_op_type" <> 'd'
ORDER BY "_id";
```

The analyst sees 9 live customers, including Lucas Silva and Priya's new email, with no new grant: OLake Go's commits add snapshots to the same table, so grants on it stay in place.

![Snowsight as DATA_ANALYST after the third sync](assets/08-analyst-after-third-sync.jpg)


<!-- ------------------------ -->
## Query the Same Tables from DuckDB or Spark

Duration: 5

This step is optional. It is the reason to write Iceberg instead of loading Snowflake tables: nothing is exported, copied or refreshed, and both engines read the files OLake Go wrote through the same Horizon endpoint, with storage credentials vended by Snowflake.

### DuckDB

DuckDB attaches Horizon as an Iceberg REST catalog. It wants a bearer token rather than the raw PAT, so exchange the PAT first with the `curl` from Set Up Snowflake, Step 3, then attach.

```sql
-- Query from DuckDB (1.5.5 in the run behind this guide)
INSTALL iceberg; LOAD iceberg;
INSTALL httpfs;  LOAD httpfs;

CREATE SECRET horizon_secret (TYPE iceberg, TOKEN '<access_token from /v1/oauth/tokens>');

ATTACH 'OLAKE_DEMO' AS horizon (
  TYPE iceberg,
  ENDPOINT 'https://<account_identifier>.snowflakecomputing.com/polaris/api/catalog',
  SECRET horizon_secret,
  ACCESS_DELEGATION_MODE 'vended_credentials'
);

SELECT _id, name, city, tier, _op_type FROM horizon.mongodb_to_snowflake_shop.customers ORDER BY _id;
```

### Spark

```bash
# Query from Spark (3.5.6 with Iceberg 1.10.0 in the run behind this guide)
export AWS_REGION=<region of the Snowflake account, for example ap-south-1>
spark-sql \
  --packages org.apache.iceberg:iceberg-spark-runtime-3.5_2.12:1.10.0,org.apache.iceberg:iceberg-aws-bundle:1.10.0 \
  --conf spark.sql.extensions=org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions \
  --conf spark.sql.catalog.horizon=org.apache.iceberg.spark.SparkCatalog \
  --conf spark.sql.catalog.horizon.type=rest \
  --conf spark.sql.catalog.horizon.uri=https://<account_identifier>.snowflakecomputing.com/polaris/api/catalog \
  --conf spark.sql.catalog.horizon.warehouse=OLAKE_DEMO \
  --conf spark.sql.catalog.horizon.credential=<your PAT> \
  --conf spark.sql.catalog.horizon.scope=session:role:OLAKE_ROLE \
  --conf spark.sql.catalog.horizon.header.X-Iceberg-Access-Delegation=vended-credentials
```

```sql
SELECT _id, name, city, tier, _op_type FROM horizon.mongodb_to_snowflake_shop.customers ORDER BY _id;
```

In the run behind this guide, Snowflake, DuckDB and Spark returned the same 10 customer rows, and an `orders` roll-up by status (live rows only) matched MongoDB to the cent in all three: delivered 14 orders for 7,748.59, placed 15 for 10,003.37, shipped 13 for 7,308.34.

<!-- ------------------------ -->
## Cleanup

Duration: 2

In OLake UI, delete the job, then the source and the destination. Then drop the Snowflake objects:

```sql
-- Cleanup
-- Execute in: Snowsight
USE ROLE ACCOUNTADMIN;
ALTER USER OLAKE_SVC REMOVE PROGRAMMATIC ACCESS TOKEN OLAKE_PAT;
DROP USER IF EXISTS OLAKE_SVC;
DROP NETWORK POLICY IF EXISTS olake_network_policy;
DROP DATABASE IF EXISTS OLAKE_DEMO;
DROP ROLE IF EXISTS OLAKE_ROLE;
DROP ROLE IF EXISTS DATA_ANALYST;
DROP WAREHOUSE IF EXISTS OLAKE_WH;
```

In MongoDB, remove the `olake` user with `db.getSiblingDB("admin").dropUser("olake")`, and drop the `shop` database if you created it for this guide.

<!-- ------------------------ -->
## Conclusion and Resources

Duration: 1

### What You Learned

- Prepared a Snowflake account for Iceberg writes through the Horizon catalog with a database set to the Snowflake catalog, a scoped role, a service user, a network policy and a programmatic access token
- Ran OLake Go with Docker and connected a MongoDB change stream, with Normalization on so each field became a column
- Landed a full copy and then change-only syncs as Snowflake-managed Iceberg tables, with positional delete files carrying updates and deletes
- Queried the tables in Snowsight with no registration or refresh, and read `_op_type` to see how each row arrived, including delete markers
- Gave an analyst role read access that held across later syncs, and read the same tables from DuckDB and Spark through the same endpoint

### Key Capabilities Demonstrated

| Snowflake | OLake Go |
|---|---|
| Horizon catalog Iceberg REST API with vended credentials | Iceberg writer with positional deletes picked from the target engines |
| Snowflake-managed Iceberg tables, no external volume | Full copy then CDC from the MongoDB change stream |
| Programmatic access tokens with role restriction | Document fields flattened to columns with Normalization |
| Role-based access on Iceberg tables | Schema evolution applied on the next sync |

### Related Resources

- [OLake Go documentation](https://olake.io/docs/)
- [OLake Go on GitHub](https://github.com/datazip-inc/olake-go)
- [MongoDB to Snowflake with OLake Go](https://olake.io/docs/integrations/mongodb-to-snowflake/)
- [Snowflake Horizon Catalog: access using an external query engine](https://docs.snowflake.com/en/user-guide/tables-iceberg-access-using-external-query-engine-snowflake-horizon)
- [Apache Iceberg tables in Snowflake](https://docs.snowflake.com/en/user-guide/tables-iceberg)
- [Programmatic access tokens](https://docs.snowflake.com/en/user-guide/programmatic-access-tokens)
