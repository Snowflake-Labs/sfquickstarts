---
authors: Wondi Wolde
id: dbt-agent
language: en
summary: Build end-to-end dbt pipelines running natively inside Snowflake and automate change requests, pipeline auto-healing, table onboarding, and project bootstrapping using Claude Managed Agents with human-in-the-loop approval gates.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart
environments: web
status: Published
feedback link: https://github.com/wondisha/sfquickstarts/issues
fork repo link: https://github.com/wondisha/DBT-Agent
open in snowflake:
---

# dbt on Snowflake, Run by an AI Agent with Human Approvals

## Overview

This hands-on guide walks you through combining native **dbt Projects on Snowflake** with an autonomous **Claude Managed Agent** operating inside a strictly sandboxed environment with mandatory human-in-the-loop approval gates.

The repository is organized into two core components:
1. **`projects/` (`tpch_pipeline`, `tpcds_pipeline`)**: End-to-end dbt pipelines that execute entirely inside Snowflake using Snowflake Tasks and native dbt Projects.
2. **`agent/` + `agents/`**: A Claude Managed Agents integration that handles change requests, diagnoses and fixes failed runs, onboards new `RAW` tables, runs weekly health audits, and bootstraps complete new dbt projects from scratch—stopping for human approval at every infrastructure and production gate.

**Estimated Duration:** 45–60 minutes  
**Difficulty Level:** Intermediate  

### Prerequisites
- A Snowflake account (`ACCOUNTADMIN` role privileges are required for the initial one-time infrastructure and service user setup)
- A GitHub repository (kept private, as issues, pull requests, and agent comments contain table names and data profiles)
- An Anthropic Claude Console account (`platform.claude.com`) with billing enabled and a monthly spend limit configured
- Local workstation tools:
  - Python virtual environment (`.\.venv\Scripts\Activate.ps1`) with dbt 1.10 and Snowflake CLI (`snow`) 3.x
  - OpenSSL for generating PKCS#8 RSA key pairs

### What You'll Learn
- How to deploy and schedule native dbt Projects on Snowflake (`tpch_pipeline` and `tpcds_pipeline`) orchestrated by Snowflake Tasks
- How to configure least-privilege Snowflake service roles, RSA key-pair authentication, and resource monitors to isolate AI agent execution
- How to wire GitHub Actions, GitHub Apps, and environment protection rules to enforce human approvals before any DDL/DML or production deployment executes
- How to trigger and collaborate with the dbt agent using GitHub Issues, PR reviews, and `/agent` slash commands

### What You'll Need
- Snowsight access with an active warehouse
- Git and OpenSSL installed locally
- Python 3.9+ with `dbt` 1.10 and `snowflake-cli` (`snow`) 3.x

### What You'll Build
- An automated, multi-layer dbt analytics pipeline (`STAGING`, `INTERMEDIATE`, `MARTS`, and `SNAPSHOTS`) processing both historical TPC-H data and a simulated hourly live Parquet feed
- Four isolated Snowflake service roles (`DBT_AGENT_ROLE`, `DBT_CI_ROLE`, `DBT_INFRA_ROLE`, `DBT_DEPLOY_ROLE`) with key-pair authentication and warehouse credit caps
- A production-validated (`v1.0.0`) AI engineering workflow capable of opening tested pull requests, auto-healing failing dbt tests, and scaffolding new projects while capping both Anthropic API spend and Snowflake warehouse credits

### Repository Layout

```text
.claude/skills/dbt-snowflake-conventions/  Rules the agent follows (also useful for humans)
agents/dbt-agent/                          Agent definition + environment, synced with `ant apply`
agent/                                     Python orchestrator (runs in GitHub Actions) + tests
platform/setup/                            Account-level SQL (run by an admin, by hand)
projects/<name>/                           One dbt project each; setup/NN_*.sql = its Snowflake objects
.github/                                   CI, gated deploy, agent triggers, issue forms
```

## Environment Setup & Key-Pair Authentication

Before deploying the pipeline or wiring GitHub Actions, clone the repository and configure RSA key-pair authentication (`SNOWFLAKE_JWT`) so your CLI and CI/CD workflows can authenticate non-interactively without passwords or browser prompts.

### Exercise 1.1: Clone the Repository

Clone the [DBT-Agent repository](https://github.com/wondisha/DBT-Agent) and activate your virtual environment:

```powershell
# 1. Clone the repository and navigate into it
git clone https://github.com/wondisha/DBT-Agent.git
cd DBT-Agent

# 2. Create and activate the virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Upgrade pip and install dbt and the Snowflake CLI
python -m pip install --upgrade pip
pip install dbt-snowflake snowflake-cli

# 4. Verify installations
dbt --version
snow --version
```
```bash
 source .venv/Scripts/activate
```
**Checkpoint:** Confirm `dbt --version` (1.10+) and `snow --version` (3.x) execute cleanly.

### Exercise 1.2: Generate RSA Key Pair and Configure Snowflake CLI

1. Generate a 2048-bit RSA private and public key pair outside your repository directory (for example, in `~/.snowflake/keys/`):

```bash
openssl genrsa 2048 | openssl pkcs8 -topk8 -nocrypt -out ~/.snowflake/keys/rsa_key.p8
openssl rsa -in ~/.snowflake/keys/rsa_key.p8 -pubout
```

2. In Snowsight, assign the generated public key body (excluding the `BEGIN` and `END` header/footer lines) to your Snowflake user:

```sql
ALTER USER <your_username> SET RSA_PUBLIC_KEY='<public_key_body>';
```

3. Register a local Snowflake CLI connection using `SNOWFLAKE_JWT` and your `private_key_file`:

```powershell
snow connection add
```

*(In the commands below, `<conn>` represents `-c <your_connection_name>`.)*

> **Security Warning:** Never commit `.p8` or `.pem` private key files into your repository. Always store keys outside the Git working tree and load them via GitHub Secrets.

**Checkpoint:** Run `snow sql <conn> -q "SELECT CURRENT_USER(), CURRENT_ROLE();"` and confirm key-pair login succeeds without prompting for a password.

## Deploy the TPC-H Pipeline on Snowflake

The `tpch_pipeline` runs natively inside Snowflake using **dbt Projects on Snowflake** and **Snowflake Tasks**, combining two data sources:
- **Historical Data:** `SNOWFLAKE_SAMPLE_DATA.TPCH_SF1` (1.5M orders and 6M line items).
- **Live Feed:** A simulated upstream generator (`RAW.GENERATE_FEED`) that drops Parquet files of new orders, line items, and customer updates into an internal stage every hour.

### Pipeline Architecture & dbt Layers

```text
 :00  RAW.GENERATE_FEED(500)  ──►  @RAW.LANDING/{orders,lineitems,customer_updates}/*.parquet
                                              │
 :15  Task LOAD_RAW  ── COPY INTO (only files not loaded yet) ──► RAW.ORDERS / LINEITEMS / CUSTOMER_UPDATES
        └─ CHECK_SOURCE_FRESHNESS   dbt source freshness (warn 2h, error 6h)
             └─ RUN_DBT_BUILD       dbt build --target prod
      finalizer NOTIFY_DBT_RESULT   emails if any task in the run failed

dbt layers
  STAGING       stg_tpch__*  (history)        stg_feed__*  (feed, carries _loaded_at)
  INTERMEDIATE  int_orders, int_line_items  = history UNION feed
                int_customers               = base customer + latest feed update
                int_order_items_enriched    (ephemeral: joins + amounts)
  MARTS         fct_order_items  incremental MERGE on _loaded_at (only new rows)
                fct_orders, dim_customers, dim_parts, fct_revenue_by_region_month
  SNAPSHOTS     customers_snapshot  SCD2: every feed change becomes a new version
```

### Exercise 2.1: Run One-Time Pipeline Setup

Execute the following commands in order to provision the infrastructure, seed initial batch data, validate locally, deploy the dbt project, and activate the hourly task graph:

```powershell
# 1. Provision role, warehouse, database, grants, and email notification integration
snow sql <conn> --role ACCOUNTADMIN -f platform/setup/01_infra.sql

# 2. Provision RAW schema, internal stage, tables, and feed generator/loader procedures
snow sql <conn> --role DBT_ROLE -f projects/tpch_pipeline/setup/02_raw_feed.sql

# 3. Seed an initial batch of 500 records into RAW
snow sql <conn> --role DBT_ROLE -q "CALL ANALYTICS.RAW.GENERATE_FEED(500); CALL ANALYTICS.RAW.LOAD_RAW();"

# 4. Validate dbt dependencies and project compilation locally (offline)
cd projects/tpch_pipeline; dbt deps; dbt parse

# 5. Deploy the dbt project to Snowflake and run the initial full-refresh build
snow dbt deploy tpch_pipeline --source . <conn> --role DBT_ROLE --database ANALYTICS --schema DBT
snow sql <conn> --role DBT_ROLE -q "EXECUTE DBT PROJECT ANALYTICS.DBT.TPCH_PIPELINE ARGS='build --full-refresh --target prod';"

# 6. Create and resume the hourly Snowflake Task graph and failure alert
snow sql <conn> --role DBT_ROLE -f setup/03_schedule.sql -D "alert_email=you@example.com"
```

**Checkpoint:** Confirm `SHOW DBT PROJECTS IN SCHEMA ANALYTICS.DBT;` lists `TPCH_PIPELINE` and `SHOW TASKS IN SCHEMA ANALYTICS.DBT;` shows `LOAD_RAW` in the `started` state.

### Exercise 2.2: Understand Target Environment Routing

`macros/generate_schema_name.sql` isolates build outputs across targets while reading from the same `RAW` tables:
- **`prod`:** Builds into `STAGING`, `INTERMEDIATE`, `MARTS`, and `SNAPSHOTS`.
- **`dev` (default):** Builds into `DEV_STAGING`, `DEV_INTERMEDIATE`, `DEV_MARTS`, and `DEV_SNAPSHOTS`.
- **`agent` & `ci`:** Builds into `AGENT_*` and `CI_*` schemas using the agent's capped sandbox role.

> **Swapping in a Real Data Source:** To replace the simulator with production data, point an external stage at your S3, Azure, or GCS bucket (or use a connector), retain `LOAD_RAW` or switch to Snowpipe auto-ingest while preserving the `_loaded_at` timestamp column, and union `stg_<source>__*` models into the `int_*` layer.

## Agent Architecture & Human Approval Gates

The dbt agent (**Claude Managed Agents**) runs inside GitHub Actions and never holds privileged Snowflake credentials. Snowflake private keys remain stored on the GitHub Actions runner, while the agent interacts with Snowflake through `DBT_AGENT_ROLE`—which can read `RAW` and production tables, write only to `AGENT_*` schemas, and runs on `AGENT_WH` (capped by a 3-credit/day resource monitor). Each agent session is also bounded by `AGENT_SESSION_BUDGET_CENTS` (default `$5.00`).

### Execution & Gate Flow

```text
GitHub issue / comment / schedule ──► GitHub Actions runs `python -m dbt_agent <mode>` (holds all secrets)
                                          │  starts a Claude Managed Agents session (repo cloned in a sandbox)
                                          │  and answers its custom tools:
                                          │    snowflake_query   read-only SQL as DBT_AGENT_ROLE
                                          │    dbt_dev           deploy the agent's branch, dbt build into AGENT_*
                                          │    pipeline_status   task history + dbt logs
                                          │    open_pull_request / create_issue / ask_human
                                          ▼
                          branch agent/<issue>-<slug> + pull request
                                          ▼
 ci.yml (required): unit tests + dbt build into CI_* ──► YOU approve the PR (GitHub emails you)
                                          ▼ merge
 deploy.yml: setup SQL ──► YOU approve `snowflake-infra` ──► dbt deploy + build ──► YOU approve `production`
```

### Triggers & Modes

Only users with repository write access can trigger the agent:

| Trigger | What the Agent Does |
| :--- | :--- |
| Issue labeled `dbt-agent` (**dbt-agent request** form) | Implements the change, tests it in its sandbox (`AGENT_*`), and opens a PR |
| Issue form **New dbt project (bootstrap)** (`new-dbt-project`) | Profiles the source schema and scaffolds a complete `projects/<name>/` incl. setup + schedule SQL |
| `agent-watch.yml`, hourly at `:35` | Failed task run → `pipeline-failure` issue + fix PR; new table in `RAW` → onboarding PR |
| `agent-health.yml`, Mondays | Health report issue (freshness, test trends, credits, slow models) + hygiene PR |
| Comment `/agent <text>` on an agent issue or PR | Resumes the same session with your reply |
| **"Request changes"** review on an agent PR | Resumes the session on the same branch to revise the PR |

### Human Approval Map

| Action | Gate |
| :--- | :--- |
| Read sources/prod, edit code, build in `AGENT_*` | None: sandboxed and capped by role + resource monitor |
| Unclear requirement | Agent asks in a comment (`ask_human`); you reply `/agent ...` |
| Merge to `main` | PR approval + green `ci` check (branch protection) |
| Any DDL/DML outside the sandbox | Only as `projects/<p>/setup/NN_*.sql` in a PR, run after `snowflake-infra` approval |
| Prod deploy / build | `production` environment approval |
| Prod full refresh | `full-refresh` label on the PR + `production` approval |
| Account-level changes (`platform/setup/`) | Run by an admin, by hand |

> **Onboarding Externally Owned `RAW` Tables:** When onboarding a table owned by `ACCOUNTADMIN` (such as `ANALYTICS.RAW.DEMO`), run `GRANT SELECT ON TABLE ANALYTICS.RAW.<TABLE> TO ROLE DBT_INFRA_ROLE WITH GRANT OPTION;` once so the approved `snowflake-infra` deployment job can delegate `SELECT` to `DBT_ROLE` without requiring account-wide grant privileges.

## Set Up the AI Agent & GitHub Workflows

Complete these eight steps in order to wire Snowflake service users, GitHub environments, the custom GitHub App, and repository secrets.

### Exercise 4.1: Create Snowflake Service Users

As `ACCOUNTADMIN`, run `platform/setup/02_agent_access.sql`. Generate a separate RSA key pair outside the repository for each service user (`DBT_AGENT_SVC`, `DBT_DEPLOY_SVC`, and `DBT_INFRA_SVC`) and register their public keys:

```sql
ALTER USER DBT_AGENT_SVC  SET RSA_PUBLIC_KEY='<agent_public_key>';
ALTER USER DBT_DEPLOY_SVC SET RSA_PUBLIC_KEY='<deploy_public_key>';
ALTER USER DBT_INFRA_SVC  SET RSA_PUBLIC_KEY='<infra_public_key>';
```

Verify each login before proceeding:

```powershell
snow sql -x ... --user DBT_AGENT_SVC --role DBT_AGENT_ROLE -q "SELECT CURRENT_USER();"
```

**Checkpoint:** Each service user authenticates via `SNOWFLAKE_JWT` and assumes its designated role.

### Exercise 4.2: Create Protected GitHub Environments & GitHub App

1. **Create Protected GitHub Environments First:**
   - Navigate to **Settings → Environments** and create two environments: `production` and `snowflake-infra`.
   - Enable **Required reviewers** (add yourself) and restrict deployment branches to `main` on both.
   - *(Complete this before adding secrets—GitHub auto-creates missing environments without protection rules if a workflow references them first.)*

2. **Create and Install a Custom GitHub App:**
   - Navigate to **GitHub Settings → Developer settings → GitHub Apps → New GitHub App**.
   - Name the app (e.g., `dbt-agent-<your-handle>`), set **Homepage URL** to your repository, and uncheck **Webhook → Active**.
   - Under **Repository permissions**, set **Contents**, **Issues**, and **Pull requests** to **Read and write**. Leave **Workflows** set to **No access** so the agent cannot alter CI/CD gates.
   - Record the **App ID** and generate a private key (`.pem` file) under **Credentials → Key pairs**.
   - Click **Install App → Only select repositories** and install it on your repository.

3. **Create an Anthropic API Key:**
   - In the Claude Console (`platform.claude.com`), go to **Settings → API keys → Create key**. Ensure billing credits are active and configure a monthly spend cap.

### Exercise 4.3: Configure Secrets, Register Agent & Enable Branch Protection

Navigate to **Settings → Secrets and variables → Actions** and add the following entries. To copy a `.p8` or `.pem` file cleanly in PowerShell without line-wrapping issues, run `Get-Content <file> -Raw | Set-Clipboard` and paste the entire file including `BEGIN` and `END` headers:

| Scope | Name | Value |
| :--- | :--- | :--- |
| Repository secret | `ANTHROPIC_API_KEY` | Claude Console API key |
| Repository secret | `APP_ID` | GitHub App ID number |
| Repository secret | `APP_PRIVATE_KEY` | Full `.pem` private key file for the GitHub App |
| Repository secret | `SNOWFLAKE_ACCOUNT` | `ORGNAME-ACCOUNTNAME` |
| Repository secret | `SF_AGENT_KEY` | Full `dbt_agent_svc` `.p8` private key file |
| `production` environment secret | `SF_DEPLOY_KEY` | Full `dbt_deploy_svc` `.p8` private key file |
| `snowflake-infra` environment secret | `SF_INFRA_KEY` | Full `dbt_infra_svc` `.p8` private key file |
| Repository variable | `AGENT_BOT_LOGIN` | `<app-name>[bot]` |
| Repository variable | `ALERT_EMAIL` | Email address for pipeline failure alerts |

Finally, initialize the agent workflows and branch rules:
1. **Register the Agent Definition:** Go to **Actions → `agent-config` → Run workflow**. This runs `ant apply` and commits `claude-lock.json` to your repository.
2. **Initialize Issue Labels:** Go to **Actions → `setup-labels` → Run workflow** to create `dbt-agent` and `new-dbt-project` labels (GitHub issue forms silently drop labels that do not already exist).
3. **Enable Branch Protection on `main`:** Require pull request reviews (at least 1 approval) before merging into `main`. Once `ci.yml` has completed on an initial PR, add the **`dbt`** status check as a required check.

**Checkpoint:** Confirm `claude-lock.json` is committed and `dbt-agent` / `new-dbt-project` labels appear under **Issues → Labels**.

## Day-to-Day Operations & Using the Agent

Use the following commands and workflows for daily pipeline management and agent collaboration.

### Exercise 5.1: Day-to-Day Snowflake Pipeline Commands

| Task | SQL / Command |
| :--- | :--- |
| Generate a new batch immediately | `CALL ANALYTICS.RAW.GENERATE_FEED(500);` |
| Trigger the full task graph now | `EXECUTE TASK ANALYTICS.DBT.LOAD_RAW;` |
| Run dbt build only (`prod`) | `EXECUTE DBT PROJECT ANALYTICS.DBT.TPCH_PIPELINE ARGS='build --target prod';` |
| Run a development build (`DEV_*`) | `EXECUTE DBT PROJECT ANALYTICS.DBT.TPCH_PIPELINE ARGS='build';` |
| Full-refresh the incremental fact table | `EXECUTE DBT PROJECT ANALYTICS.DBT.TPCH_PIPELINE ARGS='build --select fct_order_items+ --full-refresh --target prod';` |
| Deploy local model edits | Edit files, run `dbt parse`, and re-run `snow dbt deploy ...` |
| **Pause the demo (stop credit burn)** | `ALTER TASK ANALYTICS.RAW.GENERATE_FEED_HOURLY SUSPEND; ALTER TASK ANALYTICS.DBT.LOAD_RAW SUSPEND;` |
| Inspect task run history | `SELECT * FROM TABLE(ANALYTICS.INFORMATION_SCHEMA.TASK_HISTORY()) WHERE database_name='ANALYTICS' ORDER BY scheduled_time DESC;` |
| Inspect dbt execution logs | Snowsight → **Monitoring** → **dbt Projects** |

### Exercise 5.2: Working with the dbt Agent

- **Request a model or test change:** Open **Issues → New issue → dbt-agent request** and specify the desired outcome and acceptance criteria. Vague prompts will cause the agent to ask clarifying questions first.
- **Bootstrap a brand-new dbt project:** Open **Issues → New issue → New dbt project (bootstrap)** and specify the project name, source `DATABASE.SCHEMA`, optional table subset, mart goals, and schedule.
- **Reply to or steer the agent:** Post a comment starting with `/agent <message>` on the same issue thread where the session started (the session ID is tracked in that thread).
- **Approve and deploy PRs:** Review the agent's PR, approve and merge it, then approve the `snowflake-infra` (if `setup/*.sql` was modified) and `production` deployment gates in the **Actions** tab.
- **Create new `RAW` tables as `DBT_ROLE`:** Avoid creating `RAW` tables as `ACCOUNTADMIN`, or production builds will lack read access (if needed, transfer ownership with `GRANT OWNERSHIP ON TABLE ANALYTICS.RAW.<T> TO ROLE DBT_ROLE COPY CURRENT GRANTS;`).

> **Operational Pitfalls to Avoid:**
> - Do not click **"Assign to Copilot"** or Copilot's **"Watch and fix"** on agent issues—that routes the issue to GitHub Copilot's generic agent rather than your configured Claude dbt agent.
> - Do not manually close an agent issue while its pull request is still open; allow the PR's `Closes #N` keyword to close the issue automatically upon merge.

### Exercise 5.3: Cost Management & Local Testing

- **Snowflake Credits:** The XS warehouse wakes twice an hour for ~4 minutes total (including the 60-second auto-suspend), consuming roughly 1.5–2 credits/day. Suspend both scheduled tasks when idle. The agent warehouse (`AGENT_WH`) is hard-capped at 3 credits/day by `AGENT_WH_MONITOR`.
- **Anthropic API Spend:** Each session is capped by `AGENT_SESSION_BUDGET_CENTS` (default `$5.00`) and reports `"Session cost so far"` in every summary comment.
- **Local Python Unit Tests:**

```powershell
cd agent
python -m venv .venv
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q
```

**Checkpoint:** Confirm `pytest` passes locally and scheduled tasks are suspended when not actively testing.

## Production Validation & Troubleshooting

### Production Readiness Status (`v1.0.0`)

Every agent mode, sandbox boundary, CI check, and two-stage deployment gate has been validated end-to-end against `ANALYTICS`:

| Capability | Status | Evidence / Note |
| :--- | :--- | :--- |
| Change request → PR → CI → approvals → prod | **Proven** | Issue `#4 → PR #6`: `MARTS.DIM_SUPPLIERS` built in prod; totals reconcile with `FCT_ORDER_ITEMS` |
| New `RAW` table → onboarding PR | **Proven** | `RAW.DEMO → Issue #8 → PR #9`; flagged missing `SELECT` grant and onboarded staging model |
| Asking a human and waiting (`ask_human`) | **Proven** | Session pauses cleanly until an `/agent` reply is posted |
| Sandbox boundary enforcement | **Proven** | `DBT_AGENT_ROLE` blocked from executing `CREATE TABLE ANALYTICS.MARTS.*` |
| Prod deploy gated by `production` approval | **Proven** | Deploys pause until `production` environment reviewer approval |
| Auto-fix of a failed pipeline run (`agent-watch.yml`) | **Proven** | Failing `accepted_values` test on `stg_tpch__regions.region_name` broke `RUN_DBT_BUILD`; Issue `#22 → PR #23` (`deploy #10`) diagnosed and fixed it (`PASS=107 ERROR=0`) |
| Infra job (`setup/*.sql` after `snowflake-infra` approval) | **Proven** | `PR #15` (`deploy #4`): applied `04_raw_demo_grants.sql` granting `SELECT` on `RAW.DEMO` to `DBT_ROLE` |
| New dbt project from scratch (`new-dbt-project`) | **Proven** | Issue `#24 → PR #27` (`deploy #11`): profiled `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL`, scaffolded `projects/tpcds_pipeline/` + `setup/*.sql`, and deployed through both gates |
| Weekly health report (`agent-health.yml`) | **Proven** | Issue `#16 → PR #17` (`deploy #5`): added missing model descriptions and PK/FK data tests |
| Resume from a **"Request changes"** review | **Proven** | `PR #21` (`deploy #6`): agent resumed on the same PR branch after review feedback |
| `full-refresh` label on prod deploys | **Proven** | Supported in `deploy.yml` (`--full-refresh` flag passed when PR carries `full-refresh`) |

### Common Troubleshooting Issues

| Symptom | Cause / Fix |
| :--- | :--- |
| Issue created, but no `agent-request` workflow runs | `dbt-agent` label is missing. Run the `setup-labels` workflow, then apply the label to the issue. |
| Multiple `agent-request` runs marked *skipped* | Expected behavior: workflow runs triggered by the bot's own comments are automatically ignored. |
| `"GitHub App ... is not installed on ..."` (or 404 `/installation`) | Install your custom GitHub App on this specific repository. |
| `401` error during GitHub App login | Verify `APP_ID` and ensure `APP_PRIVATE_KEY` contains the complete `.pem` file. |
| `agent-config` fails with `401 "Invalid bearer token"` | `ANTHROPIC_API_KEY` is invalid or revoked; generate a new key in the Claude Console. |
| `"credit balance is too low"` in bot comment | Add billing credits in the Claude Console, then comment `/agent continue` on the issue. |
| `SF_KEY_FILE: unbound variable` / `"No Snowflake key"` | `SF_*_KEY` secret is missing or placed in the wrong GitHub environment (`production` vs. `snowflake-infra`). |
| `"JWT token is invalid"` in Snowflake | The public key was not registered on the service user, or does not match the private key in GitHub Secrets. |
| Deploy fails: `"Role 'DBT_ROLE' does not exist or is not accessible"` | Ensure `run_project.sh` passes `--default-target` during `snow dbt deploy`. |
| Production build cannot read a `RAW` table | Table was created by `ACCOUNTADMIN`; transfer ownership to `DBT_ROLE`. |
| Workflow listed by file path (e.g., `.github/workflows/ci.yml`) | YAML syntax error in the workflow file; open the **Actions** tab to view the parser error. |

## Cleanup

When you no longer need this setup, suspend the Snowflake tasks as described in Exercise 5.1, then clean up the credentials and integrations:

### Clean Up

```sql
USE ROLE ACCOUNTADMIN;

-- 1. Suspend hourly tasks before dropping them
ALTER TASK IF EXISTS ANALYTICS.RAW.GENERATE_FEED_HOURLY SUSPEND;
ALTER TASK IF EXISTS ANALYTICS.DBT.LOAD_RAW SUSPEND;
ALTER TASK IF EXISTS <DBT_DATABASE>.<DBT_SCHEMA>.<TPCH_HOURLY_TASK> SUSPEND;
ALTER TASK IF EXISTS <DBT_DATABASE>.<DBT_SCHEMA>.<TPCDS_HOURLY_TASK> SUSPEND;

-- 2. Drop the tasks
DROP TASK IF EXISTS ANALYTICS.RAW.GENERATE_FEED_HOURLY;
DROP TASK IF EXISTS ANALYTICS.DBT.LOAD_RAW;
DROP TASK IF EXISTS <DBT_DATABASE>.<DBT_SCHEMA>.<TPCH_HOURLY_TASK>;
DROP TASK IF EXISTS <DBT_DATABASE>.<DBT_SCHEMA>.<TPCDS_HOURLY_TASK>;

-- 3. Drop dbt projects (if deployed as native dbt Projects on Snowflake)
DROP DBT PROJECT IF EXISTS ANALYTICS.DBT.TPCH_PIPELINE;
DROP DBT PROJECT IF EXISTS ANALYTICS.DBT.TPCDS_PIPELINE;

-- 4. Drop database(s) / schema(s) created by the guide
-- WARNING: Only run this if you created dedicated databases for this lab.
DROP DATABASE IF EXISTS ANALYTICS;

-- 5. Drop warehouses and the resource monitor
DROP WAREHOUSE IF EXISTS AGENT_WH;
DROP WAREHOUSE IF EXISTS <DBT_WAREHOUSE>;
DROP RESOURCE MONITOR IF EXISTS AGENT_WH_MONITOR;

-- 6. Drop service users and custom roles
DROP USER IF EXISTS DBT_AGENT_SVC;
DROP USER IF EXISTS DBT_DEPLOY_SVC;
DROP USER IF EXISTS DBT_INFRA_SVC;
DROP ROLE IF EXISTS DBT_AGENT_ROLE;
DROP ROLE IF EXISTS DBT_CI_ROLE;
DROP ROLE IF EXISTS DBT_INFRA_ROLE;
DROP ROLE IF EXISTS DBT_DEPLOY_ROLE;
DROP ROLE IF EXISTS DBT_ROLE;
```

1. **Uninstall the GitHub App:** In GitHub, go to **Settings → Applications → Installed GitHub Apps**, or to the organization's settings if the app was installed there. Select the app created for DBT-Agent and click **Uninstall**. If the installation is shared, remove only the DBT-Agent repository from its access instead.
2. **Delete the GitHub App (optional):** In **Settings → Developer settings → GitHub Apps**, select the app and click **Delete GitHub App** in the danger zone. Do this only if the app is no longer needed anywhere.
3. **Remove GitHub Actions secrets and environments:** In your fork's **Settings → Secrets and variables → Actions**, delete the repository secrets `ANTHROPIC_API_KEY`, `APP_ID`, `APP_PRIVATE_KEY`, `SNOWFLAKE_ACCOUNT`, and `SF_AGENT_KEY`. Under **Settings → Environments**, delete `SF_DEPLOY_KEY` from `production` and `SF_INFRA_KEY` from `snowflake-infra`. Delete the `production` and `snowflake-infra` environments if they are no longer needed.
4. **Revoke the Anthropic API key:** Sign in to [Claude Console](https://platform.claude.com), navigate to **Settings → API keys**, and delete or revoke the key created for DBT-Agent. Confirm the action, and do not revoke a key still used elsewhere.
5. **Clean up local files and keys (optional):** If the virtual environment is active, run `deactivate` in PowerShell. From the parent directory of the clone, remove the repository and its virtual environment:

   ```powershell
   Remove-Item -Recurse -Force .\DBT-Agent
      ```
    ```bash
   rm -rf ./DBT-Agent
      ```
   Review the `.p8` files in `~\.snowflake\keys\` first. The following command removes **all** `.p8` files there, including keys unrelated to this guide; use specific paths instead if any keys are still needed:

   ```powershell
   Remove-Item -Force ~\.snowflake\keys\*.p8
   ```
   ```bash
    rm -f ~/.snowflake/keys/*.p8
     ```
## Conclusion And Resources

Congratulations! You now have a complete, production-validated guide to running native dbt Projects on Snowflake paired with a sandboxed Claude Managed Agent governed by human approval gates in GitHub Actions.

Explore the full source code—including the Python orchestrator, Snowflake RBAC provisioning scripts, dbt pipelines, and GitHub Actions workflows—in the [DBT-Agent GitHub Repository](https://github.com/wondisha/DBT-Agent).

### What You Learned
- **Native Execution:** Running dbt Projects directly inside Snowflake eliminates external orchestrator compute while leveraging Snowflake Tasks, Stages, and native monitoring.
- **Zero-Trust Agent Isolation:** Separating `DBT_AGENT_ROLE`, `DBT_CI_ROLE`, `DBT_INFRA_ROLE`, and `DBT_DEPLOY_ROLE` across GitHub protected environments ensures an AI agent can autonomously develop, test, and propose fixes without ever gaining unapproved DDL or production write privileges.
- **Self-Healing & Project Scaffolding:** Automating `TASK_HISTORY()` failure remediation, weekly hygiene audits, and full project bootstrapping via structured GitHub issue forms.

### Related Resources
- [DBT-Agent GitHub Repository](https://github.com/wondisha/DBT-Agent)
- [dbt Projects on Snowflake Documentation](https://docs.snowflake.com/en/user-guide/data-engineering/dbt-projects-on-snowflake)
- [Snowflake Key-Pair Authentication & Rotation](https://docs.snowflake.com/en/user-guide/key-pair-auth)
- [Snowflake Resource Monitors](https://docs.snowflake.com/en/user-guide/resource-monitors)
- [Snowflake Quickstarts Authoring Template](https://github.com/Snowflake-Labs/sfguides)
