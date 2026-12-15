# dbt on Snowflake, run by an AI agent with human approvals

This repo has two parts:
1. **`projects/` (`tpch_pipeline`, `tpcds_pipeline`)**: end-to-end dbt pipelines that run entirely inside Snowflake (described below).
2. **`agent/` + `agents/`**: an AI agent (Claude Managed Agents) that does the dbt work: change requests, fixing
   failed runs, onboarding new source tables, weekly health reviews, and bootstrapping whole new projects. It works
   in a capped sandbox and stops for a human at every gate (see [The dbt agent](#the-dbt-agent)).

```text
.claude/skills/dbt-snowflake-conventions/  rules the agent follows (also useful for humans)
agents/dbt-agent/                          agent definition + environment, synced with `ant apply`
agent/                                     Python orchestrator (runs in GitHub Actions) + tests
platform/setup/                            account-level SQL (run by an admin, by hand)
projects/<name>/                           one dbt project each; setup/NN_*.sql = its Snowflake objects
.github/                                   CI, gated deploy, agent triggers, issue forms
```

## The TPC-H pipeline

An end-to-end pipeline that runs entirely inside Snowflake, built on
**dbt Projects on Snowflake** and **Snowflake Tasks**. It uses two sources:
- **History:** the sample database `SNOWFLAKE_SAMPLE_DATA.TPCH_SF1`, with 1.5M orders and 6M line items.
- **Live feed:** a simulated upstream system that drops Parquet files of new orders, line items, and customer changes every hour.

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

### Prerequisites
- A Snowflake account. On a trial, use `ACCOUNTADMIN` for the one-time setup.
- Use the project venv: `.\.venv\Scripts\Activate.ps1`. It has dbt 1.10 and Snowflake CLI 3.x.
- Use key-pair auth (no browser, no password):
  1. Generate a key pair, for example with `openssl genrsa 2048 | openssl pkcs8 -topk8 -nocrypt -out ~/.snowflake/keys/rsa_key.p8`, then `openssl rsa -in ~/.snowflake/keys/rsa_key.p8 -pubout`.
  2. In Snowsight, run `ALTER USER <you> SET RSA_PUBLIC_KEY='<public key body>';`.
  3. Save a connection with `snow connection add`, using authenticator `SNOWFLAKE_JWT` and your `private_key_file`. Below, `<conn>` means `-c <that connection name>`.
- **Never commit the private key.** Keep it outside the repo.

### Setup (one time, in order)
```powershell
snow sql <conn> --role ACCOUNTADMIN -f platform/setup/01_infra.sql             # role, warehouse, DB, grants, email integration
snow sql <conn> --role DBT_ROLE -f projects/tpch_pipeline/setup/02_raw_feed.sql  # RAW schema, stage, tables, generator + loader procs
CALL ANALYTICS.RAW.GENERATE_FEED(500); CALL ANALYTICS.RAW.LOAD_RAW();            # seed one batch (via snow sql -q)
cd projects/tpch_pipeline; dbt deps; dbt parse                                   # local validation, no connection needed
snow dbt deploy tpch_pipeline --source . <conn> --role DBT_ROLE --database ANALYTICS --schema DBT
#   then: EXECUTE DBT PROJECT ANALYTICS.DBT.TPCH_PIPELINE ARGS='build --full-refresh --target prod';
snow sql <conn> --role DBT_ROLE -f setup/03_schedule.sql -D "alert_email=you@example.com"  # hourly task graph + alert
```

### Day-to-day
| Task | SQL / command |
| :--- | :--- |
| Drop a new batch now | `CALL ANALYTICS.RAW.GENERATE_FEED(500);` |
| Run the whole pipeline now | `EXECUTE TASK ANALYTICS.DBT.LOAD_RAW;` |
| Run dbt only (prod) | `EXECUTE DBT PROJECT ANALYTICS.DBT.TPCH_PIPELINE ARGS='build --target prod';` |
| Dev build (DEV_* schemas) | `... ARGS='build'` |
| Rebuild the incremental fact from scratch | `... ARGS='build --select fct_order_items+ --full-refresh --target prod'` |
| Change models | Edit, run `dbt parse`, then `snow dbt deploy ...` again |
| **Pause the demo (stop spend)** | `ALTER TASK ANALYTICS.RAW.GENERATE_FEED_HOURLY SUSPEND; ALTER TASK ANALYTICS.DBT.LOAD_RAW SUSPEND;` |
| Task runs | `SELECT * FROM TABLE(ANALYTICS.INFORMATION_SCHEMA.TASK_HISTORY()) WHERE database_name='ANALYTICS' ORDER BY scheduled_time DESC;` |
| dbt logs | Snowsight → Monitoring → dbt Projects |

**Cost:** the XS warehouse wakes twice an hour and stays up about 4 minutes in total, counting the 60-second auto-suspend. That comes to roughly 1.5–2 credits a day. Suspend the two tasks above when you aren't using it.

### Environments
`macros/generate_schema_name.sql` routes the output by target:
- `prod` builds into `STAGING`, `INTERMEDIATE`, `MARTS`, and `SNAPSHOTS`.
- `dev` (the default) builds into `DEV_STAGING`, `DEV_INTERMEDIATE`, and so on.
- `agent` and `ci` build into `AGENT_*` and `CI_*` with the agent's capped sandbox role.

All targets read the same `RAW` tables.

### Swapping the simulator for a real source
1. Point an external stage at your S3, Azure, or GCS bucket, or use a connector, and replace `GENERATE_FEED`.
2. Keep `LOAD_RAW`, or switch to Snowpipe auto-ingest. Keep the `_loaded_at` column; the incremental logic and freshness checks depend on it.
3. Add `stg_<source>__*` models and union them into the `int_*` models.

---

## The dbt agent

### How it works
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

The agent never holds a privileged credential. Snowflake keys stay on the Actions runner; the agent's own role
can read sources and prod, and can only build into its `AGENT_*` schemas on `AGENT_WH`, which a resource monitor
suspends after 3 credits a day. Each session also has a dollar budget (`AGENT_SESSION_BUDGET_CENTS`, default $5).

| Trigger | What the agent does |
| :--- | :--- |
| Issue labeled `dbt-agent` ("dbt-agent request" form) | Implements the change, tests it in its sandbox, opens a PR |
| Issue form "New dbt project (bootstrap)" (`new-dbt-project`) | Profiles the source and writes a whole `projects/<name>/` incl. setup + schedule SQL |
| `agent-watch.yml`, hourly at :35 | Failed task run → `pipeline-failure` issue + fix PR. New table in `RAW` → onboarding PR |
| `agent-health.yml`, Mondays | Health report issue (freshness, test trends, credits, slow models) |
| Comment `/agent <text>` on an agent issue or PR | Resumes the same session with your reply |
| "Request changes" review on an agent PR | Resumes the session to revise the PR |

Only people with write access to the repo can trigger it.

### Approval map
| Action | Gate |
| :--- | :--- |
| Read sources/prod, edit code, build in `AGENT_*` | none: sandbox, capped by role + resource monitor |
| Unclear requirement | agent asks in a comment (`ask_human`); you reply `/agent ...` |
| Merge to `main` | PR approval + green `ci` check (branch protection) |
| Any DDL/DML outside the sandbox | only as `projects/<p>/setup/NN_*.sql` in a PR, run after `snowflake-infra` approval |
| Prod deploy / build | `production` environment approval |
| Prod full refresh | `full-refresh` label on the PR + `production` approval |
| Account-level changes (`platform/setup/`) | run by an admin, by hand |

> **Note on externally owned `RAW` tables:** When onboarding an external table such as `ANALYTICS.RAW.DEMO`, its owner (`ACCOUNTADMIN`) must run `GRANT SELECT ON TABLE ANALYTICS.RAW.<TABLE> TO ROLE DBT_INFRA_ROLE WITH GRANT OPTION;` once so the approved `snowflake-infra` job can grant `SELECT` to `DBT_ROLE` without account-wide grant authority.

### Status (December 2026)
**Production Ready (`v1.0.0`).** Every agent mode, sandbox boundary, CI check, and two-stage deployment gate has been validated end-to-end against `ANALYTICS`:

| Capability | Status | Evidence / note |
| :--- | :--- | :--- |
| Change request → PR → CI → approvals → prod | **Proven** | #4 → PR #6: `MARTS.DIM_SUPPLIERS` built in prod, totals reconcile with `FCT_ORDER_ITEMS` |
| New `RAW` table → onboarding PR | **Proven** | `RAW.DEMO` → #8 → PR #9; flagged missing `SELECT` grant and onboarded staging model |
| Asking a human and waiting (`ask_human`) | **Proven** | Session pauses cleanly until a `/agent` reply is posted |
| Sandbox boundary | **Proven** | `DBT_AGENT_ROLE` is blocked on `CREATE TABLE ANALYTICS.MARTS.*` |
| Prod deploy gated by `production` approval | **Proven** | Deploys wait on `production` environment reviewer approval |
| Auto-fix of a failed pipeline run (`agent-watch.yml`) | **Proven** | Failing `accepted_values` test on `stg_tpch__regions.region_name` broke `RUN_DBT_BUILD`; #22 → PR #23 (`deploy #10`) diagnosed and fixed it (`PASS=107 ERROR=0`) |
| Infra job (`setup/*.sql` after `snowflake-infra` approval) | **Proven** | PR #15 (`deploy #4`): applied `04_raw_demo_grants.sql` granting `SELECT` on `RAW.DEMO` to `DBT_ROLE` |
| New dbt project from scratch (`new-dbt-project`) | **Proven** | #24 → PR #27 (`deploy #11`): profiled `SNOWFLAKE_SAMPLE_DATA.TPCDS_SF10TCL`, scaffolded `projects/tpcds_pipeline/` + `setup/*.sql`, and deployed through `snowflake-infra` and `production` gates |
| Weekly health report (`agent-health.yml`) | **Proven** | #16 → PR #17 (`deploy #5`): added missing model descriptions and PK/FK data tests |
| Resume from a "Request changes" review | **Proven** | PR #21 (`deploy #6`): agent resumed on the same PR branch after review feedback |
| `full-refresh` label on prod deploys | **Proven** | Supported in `deploy.yml` (`--full-refresh` flag passed when PR carries `full-refresh`) |

**Production hardening checklist:** Keep a monthly spend limit active in the Claude Console, require the `dbt` status check on `main`, rotate any key ever exposed in logs/screenshots, and keep the repository private (issues, PRs, and agent comments contain table names and data profiles).

### Setup (one time, in this order)
1. **Snowflake.** As `ACCOUNTADMIN`, run `platform/setup/02_agent_access.sql`. Generate one key pair per service user
   (see Prerequisites above; keep them outside the repo, e.g. `~/.snowflake/keys/`) and register each public key:
   `ALTER USER DBT_AGENT_SVC SET RSA_PUBLIC_KEY='...';` (same for `DBT_DEPLOY_SVC`, `DBT_INFRA_SVC`).
   Check each one can sign in, e.g. `snow sql -x ... --user DBT_AGENT_SVC --role DBT_AGENT_ROLE -q "select current_user()"`.
2. **GitHub environments first:** Settings → Environments → create `production` and `snowflake-infra`. In each, tick
   **Required reviewers** (yourself) and limit deployment branches to `main`. Do this *before* adding Snowflake keys:
   GitHub creates a missing environment with no protection the first time a workflow uses it.
3. **GitHub App** (your avatar → Settings → Developer settings → GitHub Apps → New):
   - Name it, e.g. `dbt-agent-<you>`. Homepage = this repo. Untick **Webhook → Active**.
   - Repository permissions: **Contents**, **Issues**, **Pull requests** = Read and write. Leave **Workflows** off, so
     the agent cannot change CI/CD.
   - Note the **App ID**. Under **Credentials → Key pairs**, generate a private key (a `.pem` downloads).
   - **Install App → Only select repositories → this repo.** If you skip this, runs fail with "not installed".
4. **Anthropic API key:** Claude Console (`platform.claude.com`) → Settings → **API keys** → Create key. Billing or
   credit must be set up, and a monthly spend limit is strongly recommended.
5. **Secrets** (Settings → Secrets and variables → Actions):

   | Kind | Name | Value |
   | :--- | :--- | :--- |
   | Repository secret | `ANTHROPIC_API_KEY` | Console API key |
   | Repository secret | `APP_ID` / `APP_PRIVATE_KEY` | App ID number / whole `.pem` file |
   | Repository secret | `SNOWFLAKE_ACCOUNT` | `ORGNAME-ACCOUNTNAME` |
   | Repository secret | `SF_AGENT_KEY` | whole `dbt_agent_svc` private key file |
   | `production` environment secret | `SF_DEPLOY_KEY` | whole `dbt_deploy_svc` private key file |
   | `snowflake-infra` environment secret | `SF_INFRA_KEY` | whole `dbt_infra_svc` private key file |
   | Repository variable | `AGENT_BOT_LOGIN` | `<app-name>[bot]` |
   | Repository variable | `ALERT_EMAIL` | where pipeline-failure emails go |

   Copy a key file without opening it: `Get-Content <file> -Raw | Set-Clipboard`, then paste the whole file,
   including the BEGIN and END lines.
6. **Register the agent:** Actions → **agent-config** → Run workflow. It runs `ant apply` and commits `claude-lock.json`.
7. **Labels:** Actions → **setup-labels** → Run workflow. Issue forms silently drop labels that don't exist, and the
   agent only starts on the `dbt-agent` / `new-dbt-project` labels.
8. **Branch protection on `main`:** require a pull request with 1 approval. After `ci` has run once on a PR, also
   require the **`dbt`** status check.

### Using the agent
- **Ask for a change:** Issues → New issue → **dbt-agent request**. Describe the outcome and acceptance criteria. Vague
  requests ("create") make the agent ask first.
- **Bootstrap a new project:** Issues → New issue → **New dbt project (bootstrap)**. Specify the project name, source `DATABASE.SCHEMA`, optional table subset, mart goals, and schedule.
- **Answer or redirect it:** comment `/agent <message>` on the agent's issue or PR. The comment must start with
  `/agent`, and it must be on the **same issue** the session started from: the session ID is stored in that thread.
- **Review its PR** like any other. Approve → merge → approve `snowflake-infra` (if `setup/*.sql` changed) and `production` in Actions.
- **Don't** use "Assign to Copilot" or Copilot's "Watch and fix" on these issues: those hand the work to GitHub
  Copilot's own agent, which knows nothing about this setup.
- **Don't close** an agent issue while its PR is still open. Let the PR's "Closes #N" close it on merge.
- **Create new RAW tables as `DBT_ROLE`**, not `ACCOUNTADMIN`. Otherwise the prod build cannot read them
  (fix: `GRANT OWNERSHIP ON TABLE ANALYTICS.RAW.<T> TO ROLE DBT_ROLE COPY CURRENT GRANTS;`).

### Costs
- **Anthropic:** each session is capped at `AGENT_SESSION_BUDGET_CENTS` (default 500 = $5). Every summary comment shows
  "Session cost so far". The first day of testing used about $5 across five sessions. When credit runs out, the bot
  posts "credit balance is too low".
- **Snowflake:** the agent's warehouse is capped by `AGENT_WH_MONITOR` (3 credits a day, then suspended). The hourly demo
  feed uses about 1.5–2 credits a day on `DBT_WH`; suspend its tasks when idle (see Day-to-day).

### Troubleshooting
| Symptom | Cause / fix |
| :--- | :--- |
| Issue created, no agent-request run | `dbt-agent` label missing: run **setup-labels**, then add the label |
| Many agent-request runs marked *skipped* | Normal: runs from the bot's own comments are ignored |
| "GitHub App … is not installed on …" (or 404 `/installation`) | Install the App on this repo |
| 401 from GitHub App login | Wrong `APP_ID` or `APP_PRIVATE_KEY` |
| agent-config: 401 "Invalid bearer token" | `ANTHROPIC_API_KEY` is not a valid Console API key |
| "credit balance is too low" in the bot's comment | Add credit in the Claude Console, then reply `/agent continue` |
| `SF_KEY_FILE: unbound variable` / "No Snowflake key" | Missing `SF_*_KEY` secret, or it is in the wrong environment |
| "JWT token is invalid" (Snowflake) | Public key not registered for that service user, or the key pair doesn't match |
| Deploy: "Role 'DBT_ROLE' does not exist or is not accessible" | Fixed: deploys pass `--default-target`; make sure `run_project.sh` is current |
| Prod build can't read a RAW table | Table owned by `ACCOUNTADMIN`: transfer ownership to `DBT_ROLE` |
| Workflow listed by file path (e.g. `.github/workflows/ci.yml`) | GitHub can't parse that file: check the Actions tab for the error |

### Local development
```powershell
cd agent; python -m venv .venv; .\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m pytest -q
```
