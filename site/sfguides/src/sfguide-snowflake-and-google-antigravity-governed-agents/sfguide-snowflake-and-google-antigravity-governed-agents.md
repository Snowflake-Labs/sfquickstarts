id: sfguide-snowflake-and-google-antigravity-governed-agents
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/ai
language: en
summary: Connect Google Antigravity agents to governed Snowflake data with MCP, caller's rights, a read-only guardrail and Cortex AI, all in one serverless Snowflake App.
environments: web
status: Published
feedback link: <https://github.com/Snowflake-Labs/sfquickstarts/issues>
authors: Dash Desai

# Build Governed Agents with Snowflake and Google Antigravity
<!-- ------------------------ -->
## Overview

Many developers already build agents in Google Antigravity. Many companies already keep their governed data in Snowflake, with the roles, masking, semantic definitions and audit that go with it. This guide connects the two: an Antigravity agent team answers business questions from governed Snowflake data, every query runs as the signed-in user, writes are blocked and audited, and the agents use Snowflake Cortex AI with no API keys. Developers keep the agent framework they chose, and the data keeps the governance it already has.

Agent frameworks make it easy to give a model a SQL tool. That is also the problem:

- **Identity drifts.** Agents usually connect with a service account or a shared key, so they see more than the person who asked.
- **Definitions drift.** Every agent writes its own SQL for "return rate", and two agents give two different answers.
- **Actions drift.** A helpful agent that "fixes" the data with an `UPDATE` is one prompt away.
- **Keys sprawl.** Each agent runtime needs its own model API key, stored somewhere, rotated by someone.

This demo answers it at the data layer: identity, definitions, enforcement and audit stay with the governed data, so they apply the same way whichever agent framework, or person, is asking.

### The Example

A user signed in to Snowflake opens the app and asks: *"Why did West region returns spike last quarter?"* The Antigravity SDK starts an agent team inside the Snowflake App:
- The **Analyst** reads the governed semantic view (`RETAIL_RETURNS_SV`) and finds the spike.
- The **Researcher** uses Cortex Search over support tickets (`TICKET_SEARCH`) and finds the cause: customers say the TrailRunner X "runs a full size small".
- The **Orchestrator** combines both into one finding.
- The **Data Steward** certifies it with a governance receipt: who the team ran as, which policies applied, and what was blocked.

When an agent tries `UPDATE ... SET RETURN_REASON = 'Changed mind'`, the guardrail blocks it and writes an audit row. Switch the persona to a restricted role and the same agents see customer emails as `***MASKED***`.

The data is synthetic: an outdoor retailer with orders, returns and tickets, and one planted story to find.

![Architecture: Snowflake + Google Antigravity](assets/sfguide-snowflake-and-google-antigravity-governed-agents-architecture.png)

### Prerequisites
- A Snowflake account with Snowflake App Runtime and Cortex AI, including a Claude model on the Cortex REST API, available in your region
- `ACCOUNTADMIN`, or an equivalent role, for the one-time setup
- Familiarity with SQL and Python

### What You'll Learn
- How to serve governed Snowflake tools to agents over MCP, with live MCP App cards
- How to make agents act as the signed-in user with caller's rights
- How to block and audit agent writes with one shared guardrail
- How to run Antigravity SDK agents on Snowflake Cortex AI without API keys

### What You'll Need
- The project code: [sfguide-snowflake-and-google-antigravity-governed-agents-code.zip](https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/sfguide-snowflake-and-google-antigravity-governed-agents/assets/sfguide-snowflake-and-google-antigravity-governed-agents-code.zip) (the app, MCP server, agent team and SQL scripts)
- [Snowflake CLI](https://docs.snowflake.com/en/developer-guide/snowflake-cli/index) with a connection to your account
- Python 3.11+ (only to run anything locally)
- Optional: the Google Antigravity app, to connect from a laptop
- Optional: a Gemini API key, only to use Gemini instead of Cortex

### What You'll Build
- A serverless Snowflake App, `AGY_GOVERNED_AGENTS`, with a browser demo, an MCP endpoint and an Antigravity SDK agent team
- Synthetic retail data with a semantic view, a Cortex Search service, a masking policy and an audit table
- Optionally, a nightly run of the same agent team on Snowpark Container Services

<!-- ------------------------ -->
## Architecture

| Layer | Component | What it does |
| --- | --- | --- |
| Clients | **Browser** (signed in to Snowflake) | Guided steps and the "Ask the agent team" box. Picks a persona role. |
| | **Antigravity App** (optional) | Connects to the same MCP endpoint and renders the same live cards. |
| | **Nightly job** (optional, SPCS) | Runs the same team on a schedule, as its own least-privilege role. |
| Snowflake App `AGY_GOVERNED_AGENTS` (serverless, caller's rights) | **Browser demo** `/`, `/api/ask`, `/api/tool` | FastAPI routes for the page, the agent team and single tool calls. |
| | **MCP endpoint** `/api/mcp` | Streamable HTTP MCP server: governed tools plus MCP App cards. |
| | **Antigravity SDK agents** | Analyst and Researcher in parallel, then Orchestrator and Steward. |
| | **Governed MCP tools** | `returns_trend`, `return_reasons`, `search_tickets`, `run_sql`, `governance_receipt`. |
| | **Guardrail** | Read-only SQL policy, shared by the MCP server, the SDK hook and the Antigravity hook. |
| | **Cortex bridge** `/_llm` | An OpenAI-compatible loopback endpoint that adds the user's token and forwards to Cortex. |
| Snowflake (governed) | **Cortex AI** | Claude on Cortex through the OpenAI-compatible REST API. No API keys. |
| | **Semantic view** `RETAIL_RETURNS_SV` | One definition of orders, returns and revenue. |
| | **Cortex Search** `TICKET_SEARCH` | Semantic search over support tickets, filterable by region and product. |
| | **Masking + RBAC** `MASK_PII` | Masks names and emails unless the session's role is allowed to see them. |
| | **Audit table** `AGENT_ACTIONS` | One row per tool call: surface, agent, tool, ALLOWED or BLOCKED, reason, query ID, role. |

The rule that holds it together: **every call runs as the signed-in user.** The app has no fallback to its own identity. If there is no caller token, the request fails instead of running as the app.


### How a Question Flows

1. The browser calls `POST /api/ask`. The Snowflake App ingress has already authenticated the user and adds `sf-context-current-user-token`.
2. The app creates a run, mints a per-run bridge key mapped to the viewer's token, and starts the Antigravity SDK team.
3. Each agent launches the Snowflake MCP server as a stdio subprocess (`mcp_server/server.py --stdio`), passing the viewer's token and persona. Tools therefore open Snowflake sessions as the viewer.
4. The Analyst calls `returns_trend` and `return_reasons`, which run semantic view queries. The Researcher calls `search_tickets`, which runs `SNOWFLAKE.CORTEX.SEARCH_PREVIEW` with a region filter. Each call writes an `ALLOWED` audit row with its query ID.
5. Model calls go to `http://127.0.0.1:<port>/_llm/<key>/v1/chat/completions`, then to Cortex with the viewer's token.
6. If any agent tries a write through `run_sql`, the SDK hook denies it, a `BLOCKED` row is audited, and the agent is told to use the semantic view tools.
7. The Orchestrator writes the finding. The Steward's `governance_receipt` confirms the user, the role, masking and blocked actions. The run is saved to `AGENT_FINDINGS` if the role may write there.
8. The browser polls `GET /api/runs/<id>` and shows the agent trail next to the enforcement ledger.


### Project Layout

```
sfguide-snowflake-and-google-antigravity-governed-agents/
├── app.yml                    # Snowflake App manifest (serverless, caller's rights)
├── requirements.txt           # fastapi, uvicorn, mcp==2.3.0, snowflake-connector-python, google-antigravity==0.1.24, httpx
├── app/main.py                # FastAPI: /, /api/ask, /api/tool, /api/runs, /_llm bridge, /api/mcp mount
├── app/static/index.html      # the browser demo (guided steps, persona switch, agent trail, ledger)
├── mcp_server/server.py       # MCP tools + ui:// cards; caller's-rights connection logic
├── mcp_server/ui/*.html       # trend, reasons, receipt cards + the MCP Apps bridge
├── sdk_agent/agent.py         # Antigravity SDK agent team, hooks, Cortex/Gemini backend switch
├── shared/guardrail.py        # read-only SQL policy + audit writer (used everywhere)
├── shared/cortex_bridge.py    # OpenAI -> Cortex request shaping and a stdlib loopback server
├── snowflake/01_setup.sql     # data, roles, masking, audit, Cortex Search, semantic view, grants
├── snowflake/02_sar_app.sql   # app owner role, caller grants, build EAI, optional Gemini secret
├── .agents/                   # Antigravity App: hooks.json, subagents, workflow
├── hooks/snowflake_guard.py   # Antigravity PreToolUse/PostToolUse guardrail hook
├── scripts/configure_antigravity.py  # writes .agents/mcp_config.json for your endpoint
└── optional/nightly-spcs/     # optional scheduled run on SPCS
```

<!-- ------------------------ -->
## What You Get

Each capability below is described three ways: the **value** (why it matters to the business), the **benefit** (what changes for the people using it) and the **feature** (what makes it work).

### Agents answer from governed data, not from guesses

- **Value:** Agent answers you can put in front of a leader, because they come from the same definitions as your dashboards.
- **Benefit:** No agent invents its own "return rate". The Analyst and a BI dashboard get the same number from the same metric.
- **Feature:** MCP tools query a **semantic view** through `SEMANTIC_VIEW(...)`, and the "why" comes from **Cortex Search** over real tickets. The server's MCP instructions tell agents to prefer the semantic view tools over raw SQL.

```python
@mcp.tool(meta=_ui("trend"), description="Quarterly orders, returns and return rate for a region, from the governed semantic view.")
def returns_trend(ctx: Context, region: str = "West", agent: str = "analyst") -> CallToolResult:
    with _connect(ctx) as conn, conn.cursor() as cur:
        rows, qid = _query(cur, f"""
            SELECT order_quarter::DATE::STRING AS quarter, order_count, return_count,
                   ROUND(return_count / NULLIF(order_count, 0) * 100, 1) AS return_rate_pct
            FROM SEMANTIC_VIEW({SV} DIMENSIONS customers.region, orders.order_quarter
                               METRICS orders.order_count, returns.return_count)
            WHERE region = %s ORDER BY quarter""", (region,))
```

### Agents act as the user, never as the app

- **Value:** You don't need a separate permission model for AI. The governance you already have covers agents on day one.
- **Benefit:** An analyst's agents see what the analyst can see. A restricted user's agents get masked data, with no extra code.
- **Feature:** The Snowflake App runs with **caller's rights**. Each request carries the viewer's token in the `sf-context-current-user-token` header, and the app opens its Snowflake session with that token. A persona switch only *asks* Snowflake for a role. If the user doesn't hold it, the connection fails.

```python
if ON_SAR:
    token = caller_token or os.getenv("AGY_CALLER_TOKEN")
    if not token:
        raise PermissionError("No signed-in user on this request; refusing to run as the app.")
    role = (headers.get("x-agy-role") or os.getenv("AGY_CALLER_ROLE") or "").upper()
    persona = {"role": role} if role in PERSONA_ROLES else {}
    return snowflake.connector.connect(host=..., account=..., authenticator="oauth", token=token, **persona, ...)
```

The app owner gets only **caller grants**, the ceiling of what the app may do on a user's behalf. The user's own grants still apply underneath:

```sql
GRANT INHERITED CALLER SELECT ON ALL TABLES IN DATABASE AGY_DEMO TO ROLE AGY_APP_OWNER;
GRANT CALLER SELECT ON SEMANTIC VIEW AGY_DEMO.RETAIL.RETAIL_RETURNS_SV TO ROLE AGY_APP_OWNER;
GRANT CALLER USAGE ON CORTEX SEARCH SERVICE AGY_DEMO.RETAIL.TICKET_SEARCH TO ROLE AGY_APP_OWNER;
GRANT CALLER DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE AGY_APP_OWNER;
```

### Agents can read. They can't rewrite.

- **Value:** You can safely give agents a SQL tool, which is what makes them useful for open-ended questions.
- **Benefit:** A wrong-headed "fix" never reaches the data, and you can show exactly what was attempted, by whom and as which role.
- **Feature:** One **guardrail policy** (`shared/guardrail.py`) allows only a single read-only statement. It strips comments and string literals before checking for keywords. It is enforced in three places:
  - in the MCP server's `run_sql` tool, for every client;
  - as an Antigravity SDK `@hooks.pre_tool_call_decide` hook, so the call is denied before it is made;
  - as an Antigravity App `PreToolUse` hook (`.agents/hooks.json`), for agents running on a laptop.

  Every decision lands in `AGY_DEMO.AUDIT.AGENT_ACTIONS`, written as the caller.

```python
@hooks.pre_tool_call_decide
def snowflake_guardrail(call: types.ToolCall) -> types.HookResult:
    if call.server_name == "snowflake" and str(call.name).endswith("run_sql"):
        ok, why = check_sql(str((call.args or {}).get("sql", "")))
        if not ok:
            _audit_blocked("run_sql", why, sql)
            return types.HookResult(allow=False, message=f"Snowflake guardrail: {why} Use the semantic view tools.")
    return types.HookResult(allow=True)
```

Snowflake is still the backstop. Even if a hook were bypassed, the caller grants include no `UPDATE` on the retail tables.

### Masking follows the user into the agent

- **Value:** PII protection that doesn't depend on prompts, so you can approve agent access the same way you approve human access.
- **Benefit:** The same agents, asked the same question, return masked customer data for a restricted role. The Data Steward checks that no masked value leaks into the final answer.
- **Feature:** A **masking policy** is evaluated on the agent's session role. `governance_receipt` reports the user, the role, whether PII was masked, the policies on `CUSTOMERS` and the recent audited actions.

```sql
CREATE OR REPLACE MASKING POLICY AGY_DEMO.RETAIL.MASK_PII AS (val STRING) RETURNS STRING ->
  CASE WHEN CURRENT_ROLE() IN ('AGY_ANALYST_ROLE', 'ACCOUNTADMIN') THEN val ELSE '***MASKED***' END;
```

> `CURRENT_ROLE()` rather than `IS_ROLE_IN_SESSION()`: with secondary roles enabled, `IS_ROLE_IN_SESSION` would unmask the restricted persona.

### Keyless models: agents think with Cortex AI on the user's token

- **Value:** No model API keys to procure, store, rotate or leak. Model use is governed, billed and audited in Snowflake, per user.
- **Benefit:** The agent team works out of the box. You can still switch it to Gemini by setting one secret.
- **Feature:** The Antigravity SDK's `LocalOpenAIAgentConfig(model, base_url)` speaks the OpenAI protocol but has no auth setting. The app gives each run a **loopback bridge** at `/_llm/<per-run key>/v1`. The bridge:
  - attaches the viewer's own token and forwards to Cortex's OpenAI-compatible endpoint, `https://<account host>/api/v2/cortex/v1/chat/completions`;
  - reshapes the few request details Cortex rejects;
  - is reachable only from inside the container.

```python
if backend() == "cortex":
    return LocalOpenAIAgentConfig(model=CORTEX_MODEL, base_url=CORTEX_BASE_URL.get(), **common)
return LocalAgentConfig(api_key=gemini_key(), **common)
```

What `prepare_body()` fixes, so the SDK's requests are accepted:

| SDK sends | Cortex wants | Bridge does |
| --- | --- | --- |
| Any `model` name | One governed model | Forces `AGY_CORTEX_MODEL` (default `claude-sonnet-4-6`) |
| `max_tokens` above the model limit | Capped output | Maps to `max_completion_tokens` and caps it at 16000 |
| Parallel tool calls in history | One call per assistant turn | Rewrites them as sequential call/result pairs and sets `parallel_tool_calls=false` |
| `stream_options`, `store`, `metadata` and similar | Not supported | Drops them |
| `response_schema` | Not honored on this path | The prompt asks for JSON, with a parse fallback |

The headers are a standard OAuth bearer token:

```python
{"Authorization": f"Bearer {token}", "X-Snowflake-Authorization-Token-Type": "OAUTH"}
```

### A team, not a single agent, with a steward who signs off

- **Value:** Answers come with evidence and a certification, which is what makes them shareable.
- **Benefit:** The work runs in parallel, the answer cites query IDs, and a reviewer can see who certified it and how.
- **Feature:** **Antigravity SDK agents** with narrowed tool sets. The Analyst only has the semantic view tools, and the Researcher only has `search_tickets`. Each is wired to the Snowflake MCP server with the user's identity, and the built-in shell and file tools are disabled. The Orchestrator returns a structured `Finding` and calls `governance_receipt`. The same roles exist as Antigravity App subagents in `.agents/agents/*.md`.

```python
a, r = await asyncio.gather(ask(analyst, question), ask(researcher, question))   # fan out
final = await ask(orchestrator, f"Question: {question}\n\nAnalyst notes:\n{...}\n\nResearcher notes:\n{...}")
```

### Live cards in Antigravity, same tools everywhere

- **Value:** One integration serves every surface. You don't build a separate app for each client.
- **Benefit:** In the Antigravity App, results render as interactive cards (trend, reasons, receipt) instead of text tables. In the browser, the same cards appear.
- **Feature:** **MCP Apps.** A tool declares `_meta.ui.resourceUri = "ui://snow/<card>.html"`, and the server serves that resource as `text/html;profile=mcp-app`. The card receives the tool result through the MCP Apps `postMessage` bridge. The browser demo hosts the same card HTML in a `srcdoc` iframe.

### One serverless Snowflake App, plus an optional nightly run

- **Value:** Nothing to host and no data copied out. The integration lives where the data lives.
- **Benefit:** One `snow app deploy`. Personas, audit and model calls are all visible in Snowflake.
- **Feature:** **Snowflake App Runtime** (`app.yml` v2, `compute_resource: SERVERLESS`, `runtime: python`) runs FastAPI plus the MCP server. For runs with nobody signed in, the optional add-on in `optional/nightly-spcs/` runs the same agent team as an **SPCS job** on a suspended **task**, as its own role `AGY_AGENT_RUNNER`, which has no PII entitlement. It writes its finding to `AGY_DEMO.APP.AGENT_FINDINGS`.


<!-- ------------------------ -->
## Download the Code

Download [sfguide-snowflake-and-google-antigravity-governed-agents-code.zip](https://github.com/Snowflake-Labs/sfquickstarts/raw/master/site/sfguides/src/sfguide-snowflake-and-google-antigravity-governed-agents/assets/sfguide-snowflake-and-google-antigravity-governed-agents-code.zip) and unzip it. Every command in this guide runs from the `sfguide-snowflake-and-google-antigravity-governed-agents` folder it creates:

```bash
unzip sfguide-snowflake-and-google-antigravity-governed-agents-code.zip
cd sfguide-snowflake-and-google-antigravity-governed-agents
```

The two SQL scripts in the next steps are also in the zip, under `snowflake/`.

<!-- ------------------------ -->
## Set Up Data and Governance

Run `snowflake/01_setup.sql` as `ACCOUNTADMIN`, either pasted into a Snowsight worksheet or with `snow sql -f snowflake/01_setup.sql`. Replace `<your_user>` in the last two lines with your user name.

It creates:
- **Database and warehouse:** `AGY_DEMO` with schemas `RETAIL`, `AUDIT` and `APP`, and warehouse `AGY_DEMO_WH`.
- **Synthetic data:** customers, products, orders, returns and support tickets, with one planted story to find.
- **Personas:** `AGY_ANALYST_ROLE`, which sees customer details, and `AGY_RESTRICTED_ROLE`, which gets them masked.
- **Governance:** the `MASK_PII` masking policy, the `AGENT_ACTIONS` audit table, a readable policy catalog and the findings table.
- **AI objects:** the `TICKET_SEARCH` Cortex Search service and the `RETAIL_RETURNS_SV` semantic view.

```sql
-- Antigravity + Snowflake demo: data, governance, and AI objects.
-- Synthetic retail data with a planted story: West-region returns spike in Q3 2026,
-- driven by sizing complaints on "TrailRunner X".

USE ROLE ACCOUNTADMIN;
CREATE DATABASE IF NOT EXISTS AGY_DEMO;
CREATE SCHEMA IF NOT EXISTS AGY_DEMO.RETAIL;
CREATE SCHEMA IF NOT EXISTS AGY_DEMO.AUDIT;
CREATE SCHEMA IF NOT EXISTS AGY_DEMO.APP;
CREATE WAREHOUSE IF NOT EXISTS AGY_DEMO_WH WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;
USE WAREHOUSE AGY_DEMO_WH;
USE SCHEMA AGY_DEMO.RETAIL;

-- ---------- Data ----------
CREATE OR REPLACE TABLE CUSTOMERS AS
SELECT SEQ4() + 1 AS CUSTOMER_ID,
       'Customer ' || (SEQ4() + 1) AS CUSTOMER_NAME,
       LOWER('customer' || (SEQ4() + 1) || '@example.com') AS EMAIL,
       ARRAY_CONSTRUCT('West','East','Central','South')[UNIFORM(0, 3, RANDOM(11))]::STRING AS REGION
FROM TABLE(GENERATOR(ROWCOUNT => 2000));

CREATE OR REPLACE TABLE PRODUCTS (PRODUCT_ID INT, PRODUCT_NAME STRING, CATEGORY STRING, PRICE NUMBER(10,2));
INSERT INTO PRODUCTS VALUES
  (1,'TrailRunner X','Footwear',139.00),(2,'CloudStep Lite','Footwear',99.00),
  (3,'Summit Shell Jacket','Outerwear',229.00),(4,'Basecamp Fleece','Outerwear',89.00),
  (5,'Ridge Daypack','Gear',79.00),(6,'Hydro Bottle','Gear',29.00);

CREATE OR REPLACE TABLE ORDERS AS
SELECT SEQ4() + 1 AS ORDER_ID,
       UNIFORM(1, 2000, RANDOM(21)) AS CUSTOMER_ID,
       UNIFORM(1, 6, RANDOM(22)) AS PRODUCT_ID,
       DATEADD(day, UNIFORM(0, 364, RANDOM(23)), '2026-01-01'::DATE) AS ORDER_DATE,
       UNIFORM(1, 3, RANDOM(24)) AS QUANTITY
FROM TABLE(GENERATOR(ROWCOUNT => 40000));

-- Denormalize price so the semantic view's revenue metric stays on one table.
ALTER TABLE ORDERS ADD COLUMN UNIT_PRICE NUMBER(10,2);
UPDATE ORDERS o SET UNIT_PRICE = p.PRICE FROM PRODUCTS p WHERE o.PRODUCT_ID = p.PRODUCT_ID;

-- Baseline ~6% return rate; West + TrailRunner X in Q3 jumps to ~35% with sizing reasons.
CREATE OR REPLACE TABLE RETURNS AS
SELECT o.ORDER_ID,
       DATEADD(day, UNIFORM(3, 20, RANDOM(31)), o.ORDER_DATE) AS RETURN_DATE,
       CASE WHEN spike THEN ARRAY_CONSTRUCT('Runs small','Runs small','Wrong size','Defective')[UNIFORM(0,3,RANDOM(32))]::STRING
            ELSE ARRAY_CONSTRUCT('Changed mind','Defective','Wrong size','Late delivery','Not as described')[UNIFORM(0,4,RANDOM(33))]::STRING
       END AS RETURN_REASON
FROM (
  SELECT o.*, (c.REGION = 'West' AND o.PRODUCT_ID = 1 AND o.ORDER_DATE BETWEEN '2026-07-01' AND '2026-09-30') AS spike
  FROM ORDERS o JOIN CUSTOMERS c USING (CUSTOMER_ID)
) o
WHERE UNIFORM(0::FLOAT, 1::FLOAT, RANDOM(34)) < IFF(spike, 0.35, 0.06);

CREATE OR REPLACE TABLE SUPPORT_TICKETS AS
SELECT ROW_NUMBER() OVER (ORDER BY r.ORDER_ID) AS TICKET_ID,
       r.ORDER_ID, o.CUSTOMER_ID, c.REGION, p.PRODUCT_NAME, r.RETURN_DATE AS CREATED_DATE,
       CASE r.RETURN_REASON
         WHEN 'Runs small' THEN ARRAY_CONSTRUCT(
           'The ' || p.PRODUCT_NAME || ' fits a full size smaller than my usual. The new batch toe box feels much narrower.',
           'Ordered my normal size in ' || p.PRODUCT_NAME || ' and it is way too tight. Did the sizing change this summer?',
           'Second pair of ' || p.PRODUCT_NAME || ' that runs small. Previous version fit perfectly.')[UNIFORM(0,2,RANDOM(41))]::STRING
         WHEN 'Wrong size' THEN 'Received the wrong size for ' || p.PRODUCT_NAME || '. Need an exchange.'
         WHEN 'Defective' THEN 'The ' || p.PRODUCT_NAME || ' arrived with a defect: stitching came loose after one use.'
         WHEN 'Late delivery' THEN 'My ' || p.PRODUCT_NAME || ' arrived two weeks late, no longer needed it.'
         ELSE 'Returning ' || p.PRODUCT_NAME || ': ' || LOWER(r.RETURN_REASON) || '.'
       END AS TICKET_TEXT
FROM RETURNS r JOIN ORDERS o USING (ORDER_ID) JOIN CUSTOMERS c USING (CUSTOMER_ID) JOIN PRODUCTS p USING (PRODUCT_ID);

-- ---------- Governance ----------
CREATE ROLE IF NOT EXISTS AGY_ANALYST_ROLE;
CREATE ROLE IF NOT EXISTS AGY_RESTRICTED_ROLE;
GRANT ROLE AGY_ANALYST_ROLE TO ROLE ACCOUNTADMIN;
GRANT ROLE AGY_RESTRICTED_ROLE TO ROLE ACCOUNTADMIN;

CREATE OR REPLACE MASKING POLICY AGY_DEMO.RETAIL.MASK_PII AS (val STRING) RETURNS STRING ->
  -- CURRENT_ROLE (not IS_ROLE_IN_SESSION) so secondary roles don't unmask the restricted demo role.
  CASE WHEN CURRENT_ROLE() IN ('AGY_ANALYST_ROLE', 'ACCOUNTADMIN') THEN val ELSE '***MASKED***' END;
ALTER TABLE CUSTOMERS MODIFY COLUMN EMAIL SET MASKING POLICY MASK_PII;
ALTER TABLE CUSTOMERS MODIFY COLUMN CUSTOMER_NAME SET MASKING POLICY MASK_PII;

-- Agent action audit trail, written by the guardrail hooks.
CREATE OR REPLACE TABLE AGY_DEMO.AUDIT.AGENT_ACTIONS (
  EVENT_TS TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
  SURFACE STRING,          -- browser-sar / sdk-agent-sar (the app), antigravity-app (laptop), sdk-agent-spcs (nightly)
  AGENT STRING,            -- orchestrator / analyst / researcher / steward
  TOOL STRING,
  DECISION STRING,         -- ALLOWED / BLOCKED
  REASON STRING,
  SQL_TEXT STRING,
  QUERY_ID STRING,
  ROLE_NAME STRING
);

-- Readable policy catalog for the governance receipt (POLICY_REFERENCES needs admin privileges).
CREATE OR REPLACE TABLE AGY_DEMO.AUDIT.POLICY_CATALOG AS
SELECT REF_ENTITY_NAME AS TABLE_NAME, REF_COLUMN_NAME AS COLUMN_NAME, POLICY_NAME, POLICY_KIND
FROM TABLE(AGY_DEMO.INFORMATION_SCHEMA.POLICY_REFERENCES(
     REF_ENTITY_NAME => 'AGY_DEMO.RETAIL.CUSTOMERS', REF_ENTITY_DOMAIN => 'table'));

-- Agent team findings, readable by the live cards and Snowsight.
CREATE OR REPLACE TABLE AGY_DEMO.APP.AGENT_FINDINGS (
  RUN_TS TIMESTAMP_LTZ DEFAULT CURRENT_TIMESTAMP(),
  QUESTION STRING,
  ANSWER STRING,
  EVIDENCE VARIANT
);

-- ---------- AI objects ----------
CREATE OR REPLACE CORTEX SEARCH SERVICE AGY_DEMO.RETAIL.TICKET_SEARCH
  ON TICKET_TEXT
  ATTRIBUTES REGION, PRODUCT_NAME
  WAREHOUSE = AGY_DEMO_WH
  TARGET_LAG = '1 day'
  AS SELECT TICKET_ID, TICKET_TEXT, REGION, PRODUCT_NAME, CREATED_DATE FROM SUPPORT_TICKETS;

CREATE OR REPLACE SEMANTIC VIEW AGY_DEMO.RETAIL.RETAIL_RETURNS_SV
  TABLES (
    orders AS AGY_DEMO.RETAIL.ORDERS PRIMARY KEY (ORDER_ID),
    customers AS AGY_DEMO.RETAIL.CUSTOMERS PRIMARY KEY (CUSTOMER_ID),
    products AS AGY_DEMO.RETAIL.PRODUCTS PRIMARY KEY (PRODUCT_ID),
    returns AS AGY_DEMO.RETAIL.RETURNS PRIMARY KEY (ORDER_ID)
  )
  RELATIONSHIPS (
    orders_to_customers AS orders (CUSTOMER_ID) REFERENCES customers,
    orders_to_products AS orders (PRODUCT_ID) REFERENCES products,
    returns_to_orders AS returns (ORDER_ID) REFERENCES orders
  )
  DIMENSIONS (
    customers.region AS customers.REGION,
    products.product_name AS products.PRODUCT_NAME,
    products.category AS products.CATEGORY,
    orders.order_date AS orders.ORDER_DATE,
    orders.order_quarter AS DATE_TRUNC('quarter', orders.ORDER_DATE),
    returns.return_reason AS returns.RETURN_REASON
  )
  METRICS (
    orders.order_count AS COUNT(orders.ORDER_ID),
    returns.return_count AS COUNT(returns.ORDER_ID),
    orders.revenue AS SUM(orders.QUANTITY * orders.UNIT_PRICE)
  )
  COMMENT = 'Retail orders and returns for the Antigravity + Snowflake demo';

-- ---------- Grants ----------
GRANT USAGE ON WAREHOUSE AGY_DEMO_WH TO ROLE AGY_ANALYST_ROLE;
GRANT USAGE ON WAREHOUSE AGY_DEMO_WH TO ROLE AGY_RESTRICTED_ROLE;
GRANT USAGE ON DATABASE AGY_DEMO TO ROLE AGY_ANALYST_ROLE;
GRANT USAGE ON DATABASE AGY_DEMO TO ROLE AGY_RESTRICTED_ROLE;
GRANT USAGE ON ALL SCHEMAS IN DATABASE AGY_DEMO TO ROLE AGY_ANALYST_ROLE;
GRANT USAGE ON ALL SCHEMAS IN DATABASE AGY_DEMO TO ROLE AGY_RESTRICTED_ROLE;
GRANT SELECT ON ALL TABLES IN SCHEMA AGY_DEMO.RETAIL TO ROLE AGY_ANALYST_ROLE;
GRANT SELECT ON ALL TABLES IN SCHEMA AGY_DEMO.RETAIL TO ROLE AGY_RESTRICTED_ROLE;
GRANT SELECT ON SEMANTIC VIEW AGY_DEMO.RETAIL.RETAIL_RETURNS_SV TO ROLE AGY_ANALYST_ROLE;
GRANT SELECT ON SEMANTIC VIEW AGY_DEMO.RETAIL.RETAIL_RETURNS_SV TO ROLE AGY_RESTRICTED_ROLE;
GRANT USAGE ON CORTEX SEARCH SERVICE AGY_DEMO.RETAIL.TICKET_SEARCH TO ROLE AGY_ANALYST_ROLE;
GRANT USAGE ON CORTEX SEARCH SERVICE AGY_DEMO.RETAIL.TICKET_SEARCH TO ROLE AGY_RESTRICTED_ROLE;
GRANT SELECT ON TABLE AGY_DEMO.AUDIT.POLICY_CATALOG TO ROLE AGY_ANALYST_ROLE;
GRANT SELECT ON TABLE AGY_DEMO.AUDIT.POLICY_CATALOG TO ROLE AGY_RESTRICTED_ROLE;
GRANT SELECT, INSERT ON TABLE AGY_DEMO.AUDIT.AGENT_ACTIONS TO ROLE AGY_ANALYST_ROLE;
GRANT SELECT, INSERT ON TABLE AGY_DEMO.AUDIT.AGENT_ACTIONS TO ROLE AGY_RESTRICTED_ROLE;
GRANT SELECT, INSERT ON TABLE AGY_DEMO.APP.AGENT_FINDINGS TO ROLE AGY_ANALYST_ROLE;
GRANT ROLE AGY_ANALYST_ROLE TO USER <your_user>;
GRANT ROLE AGY_RESTRICTED_ROLE TO USER <your_user>;
```

Check the semantic view:

```sql
SELECT region, order_quarter, return_count / order_count AS return_rate
FROM SEMANTIC_VIEW(AGY_DEMO.RETAIL.RETAIL_RETURNS_SV
  DIMENSIONS customers.region, orders.order_quarter METRICS orders.order_count, returns.return_count)
WHERE region = 'West' ORDER BY order_quarter;
```

<!-- ------------------------ -->
## Grant the App Access

This script creates `AGY_APP_OWNER`, a least-privilege role that owns the app. It also grants the **caller grants**, the ceiling of what the app may do on a user's behalf; each user's own grants still apply underneath. It adds a PyPI-only build integration, and the optional Gemini pieces with a `replace-me` placeholder. With the placeholder in place, the agents use Cortex. Replace `<your_user>`, then run it as `ACCOUNTADMIN`.

```sql
-- Core: everything the AGY_GOVERNED_AGENTS Snowflake App (SAR) needs. No SPCS.
-- Run after 01_setup.sql, then deploy from the project root:  snow app deploy --role AGY_APP_OWNER
USE ROLE ACCOUNTADMIN;
USE WAREHOUSE AGY_DEMO_WH;

-- Least-privilege owner for the app (it is a governance demo, after all).
CREATE ROLE IF NOT EXISTS AGY_APP_OWNER;
GRANT ROLE AGY_APP_OWNER TO ROLE ACCOUNTADMIN;
GRANT ROLE AGY_APP_OWNER TO USER <your_user>;  -- lets the deploying user switch to it
GRANT USAGE ON WAREHOUSE AGY_DEMO_WH TO ROLE AGY_APP_OWNER;
GRANT USAGE ON DATABASE AGY_DEMO TO ROLE AGY_APP_OWNER;
GRANT USAGE ON SCHEMA AGY_DEMO.APP TO ROLE AGY_APP_OWNER;
GRANT CREATE APPLICATION SERVICE ON SCHEMA AGY_DEMO.APP TO ROLE AGY_APP_OWNER;
GRANT CREATE ARTIFACT REPOSITORY ON SCHEMA AGY_DEMO.APP TO ROLE AGY_APP_OWNER;
GRANT CREATE STAGE ON SCHEMA AGY_DEMO.APP TO ROLE AGY_APP_OWNER;
-- On accounts created before May 2026, PUBLIC may not hold this; the app's endpoint needs it.
GRANT BIND SERVICE ENDPOINT ON ACCOUNT TO ROLE AGY_APP_OWNER;

-- Caller grants: the app acts for the signed-in viewer only within these privileges, and only
-- as far as the viewer also holds them, so RBAC and masking still apply. Includes Cortex, so the
-- keyless agent team's model calls run as the viewer too.
GRANT CALLER USAGE ON WAREHOUSE AGY_DEMO_WH TO ROLE AGY_APP_OWNER;
GRANT CALLER USAGE ON DATABASE AGY_DEMO TO ROLE AGY_APP_OWNER;
GRANT INHERITED CALLER USAGE ON ALL SCHEMAS IN DATABASE AGY_DEMO TO ROLE AGY_APP_OWNER;
GRANT INHERITED CALLER SELECT ON ALL TABLES IN DATABASE AGY_DEMO TO ROLE AGY_APP_OWNER;
GRANT CALLER INSERT ON TABLE AGY_DEMO.AUDIT.AGENT_ACTIONS TO ROLE AGY_APP_OWNER;
GRANT CALLER INSERT ON TABLE AGY_DEMO.APP.AGENT_FINDINGS TO ROLE AGY_APP_OWNER;
GRANT CALLER SELECT ON SEMANTIC VIEW AGY_DEMO.RETAIL.RETAIL_RETURNS_SV TO ROLE AGY_APP_OWNER;
GRANT CALLER USAGE ON CORTEX SEARCH SERVICE AGY_DEMO.RETAIL.TICKET_SEARCH TO ROLE AGY_APP_OWNER;
GRANT CALLER DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE AGY_APP_OWNER;

-- Build-time egress for the SAR builder: PyPI only.
CREATE OR REPLACE NETWORK RULE AGY_DEMO.APP.PYPI_BUILD_RULE
  MODE = EGRESS TYPE = HOST_PORT VALUE_LIST = ('pypi.org', 'files.pythonhosted.org');
CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION AGY_PYPI_BUILD_EAI
  ALLOWED_NETWORK_RULES = (AGY_DEMO.APP.PYPI_BUILD_RULE) ENABLED = TRUE
  COMMENT = 'Antigravity demo: image and app builds, PyPI only';
GRANT USAGE ON INTEGRATION AGY_PYPI_BUILD_EAI TO ROLE AGY_APP_OWNER;

-- Optional Gemini. With no real key the agent team uses Snowflake Cortex and needs neither of these;
-- app.yml still references both, so they must exist. To switch the team to Gemini:
--   ALTER SECRET AGY_DEMO.APP.GEMINI_API_KEY SET SECRET_STRING = '<your key>';
CREATE NETWORK RULE IF NOT EXISTS AGY_DEMO.APP.GEMINI_API_RULE
  MODE = EGRESS TYPE = HOST_PORT VALUE_LIST = ('generativelanguage.googleapis.com');
CREATE EXTERNAL ACCESS INTEGRATION IF NOT EXISTS AGY_GEMINI_EAI
  ALLOWED_NETWORK_RULES = (AGY_DEMO.APP.GEMINI_API_RULE) ENABLED = TRUE
  COMMENT = 'Antigravity demo: optional Gemini API';
CREATE SECRET IF NOT EXISTS AGY_DEMO.APP.GEMINI_API_KEY TYPE = GENERIC_STRING SECRET_STRING = 'replace-me';
GRANT USAGE ON INTEGRATION AGY_GEMINI_EAI TO ROLE AGY_APP_OWNER;
GRANT READ ON SECRET AGY_DEMO.APP.GEMINI_API_KEY TO ROLE AGY_APP_OWNER;
GRANT USAGE ON SECRET AGY_DEMO.APP.GEMINI_API_KEY TO ROLE AGY_APP_OWNER;

-- After the first deploy: let the demo personas open the app.
-- GRANT USAGE ON APPLICATION SERVICE AGY_DEMO.APP.AGY_GOVERNED_AGENTS TO ROLE AGY_ANALYST_ROLE;
-- GRANT USAGE ON APPLICATION SERVICE AGY_DEMO.APP.AGY_GOVERNED_AGENTS TO ROLE AGY_RESTRICTED_ROLE;
```

<!-- ------------------------ -->
## Deploy the Snowflake App

From the project root:

```bash
snow app deploy --role AGY_APP_OWNER
```

`app.yml` does the rest: it builds the Python environment with `uv`, then runs `uvicorn app.main:app` on serverless compute with `/healthz` as the health check. The `snowflake/` and `optional/` folders are excluded from the upload.

Then let the personas open the app (these are the commented lines at the end of `02_sar_app.sql`):

```sql
GRANT USAGE ON APPLICATION SERVICE AGY_DEMO.APP.AGY_GOVERNED_AGENTS TO ROLE AGY_ANALYST_ROLE;
GRANT USAGE ON APPLICATION SERVICE AGY_DEMO.APP.AGY_GOVERNED_AGENTS TO ROLE AGY_RESTRICTED_ROLE;
```

The deploy output prints the app URL (`https://<id>-apps.<org>-<account>.<region>.snowflake.app`).

<!-- ------------------------ -->
## Run the Demo

Open the app URL and sign in. Then:

1. **Who am I?** The header shows your user, your role and whether PII is masked.
2. **Guided steps** (no model needed): the trend card, the reasons card, the ticket search, then **try a write**. The `UPDATE` is blocked, and a `BLOCKED` row appears in the enforcement ledger.
3. **Ask the agent team:** *"Why did West region returns spike last quarter?"* The agent trail shows the Analyst and Researcher working in parallel, then the Orchestrator and Steward, and a certified finding.
4. **Switch persona** to `AGY_RESTRICTED_ROLE` (persona menu, or `?as=AGY_RESTRICTED_ROLE`) and repeat. Customer data now comes back as `***MASKED***`.

Verify in Snowflake:

```sql
SELECT event_ts, surface, agent, tool, decision, reason, role_name
FROM AGY_DEMO.AUDIT.AGENT_ACTIONS ORDER BY event_ts DESC LIMIT 20;

SELECT run_ts, question, answer FROM AGY_DEMO.APP.AGENT_FINDINGS ORDER BY run_ts DESC;
```

<!-- ------------------------ -->
## Connect Google Antigravity

This step is optional.

Open the project folder as an Antigravity workspace. It already contains:

- `.agents/hooks.json`: the `PreToolUse` and `PostToolUse` guardrail hooks;
- `.agents/agents/`: the `snowflake-analyst`, `snowflake-researcher` and `data-steward` subagents;
- `.agents/workflows/returns-spike-demo.md`: the scripted demo run;
- `AGENTS.md`: the team rules.

Point the workspace at the app's MCP endpoint, using a programmatic access token (PAT) restricted to the persona role:

```bash
python3 scripts/configure_antigravity.py --url https://<your app host>/api --pat-file ~/.snowflake/agy_analyst.pat
```

This writes `.agents/mcp_config.json` (`serverUrl` = `<app>/api/mcp`, plus an `Authorization` header) and `.agents/snowflake.env` for the hook's audit call. Both files are `chmod 600` and gitignored. Restart the MCP server in Antigravity, then run the `returns-spike-demo` workflow. The tool results render as live cards. To show masking, re-run the script with a PAT for `AGY_RESTRICTED_ROLE`.

To try the tools without deploying, run the MCP server locally against your `connections.toml`:

```bash
pip install -r requirements.txt
SNOWFLAKE_CONNECTION=default SNOWFLAKE_ROLE=AGY_ANALYST_ROLE python3 mcp_server/server.py   # http://127.0.0.1:8000/mcp
python3 scripts/configure_antigravity.py --local
python3 scripts/preview_cards.py   # optional: renders the cards with sample data into build/preview/
```

<!-- ------------------------ -->
## Run the Team Nightly

This step is optional. It runs the same agent team on a schedule with nobody signed in.

```bash
snow sql -f optional/nightly-spcs/setup.sql   # pool (auto-suspend 600 s), image repo, AGY_AGENT_RUNNER role, procedure, suspended task
bash optional/nightly-spcs/build_image.sh     # builds the agent image inside Snowflake
```

```sql
CALL AGY_DEMO.APP.RUN_AGENT_TEAM('Why did West region returns spike last quarter?');
ALTER TASK AGY_DEMO.APP.NIGHTLY_AGENT_TEAM RESUME;   -- daily at 06:00 Pacific
```

The job starts the Cortex bridge in-process with its own session token, so it needs no keys either. Its rows are audited as `sdk-agent-spcs`.

To use Gemini instead of Cortex for the agents:

```sql
ALTER SECRET AGY_DEMO.APP.GEMINI_API_KEY SET SECRET_STRING = '<your key>';
```

Redeploy or restart the app. `backend()` switches to Gemini when a real key is mounted, or you can force a backend with the `AGY_MODEL_BACKEND` environment variable (`gemini` or `cortex`).


<!-- ------------------------ -->
## Troubleshooting

| Symptom | Cause | Fix (already in the code) |
| --- | --- | --- |
| Restricted persona still sees PII | `IS_ROLE_IN_SESSION` is true through secondary roles | Mask on `CURRENT_ROLE()` |
| Semantic view metric fails to create | Metric referenced another table's column | Denormalize `UNIT_PRICE` onto `ORDERS` |
| `snow app deploy` rejects the manifest | `environment_variables` given as a map; lowercase secret name | Use a list of `name`/`value` pairs; uppercase secret names (`GEMINI`) |
| Every MCP call is rejected behind the app ingress | MCP SDK's localhost-only DNS-rebinding check | `TransportSecuritySettings(enable_dns_rebinding_protection=False)`; the ingress already authenticates |
| Cards blank in the deployed browser demo | The page could not frame the card URLs | Host the card HTML via `srcdoc` |
| Cortex 400: `max_tokens` too large | The SDK asks for more than the model allows | Cap `max_completion_tokens` at 16000 |
| Cortex 400 on the second agent turn | Parallel tool calls in the message history | Rewrite as sequential pairs; `parallel_tool_calls=false` |
| Finding is free text, not JSON | `response_schema` ignored on the OpenAI path | Ask for JSON in the prompt, with a parse fallback |
| Streaming replies hang through the bridge | The stdlib HTTP server defaults to HTTP/1.0 | `protocol_version = "HTTP/1.1"`, plus `Content-Length` for non-stream replies |
| Region filter misses results | Models write "west", "the West", "West region" | Normalize to the attribute's exact value (`West`) |
| App build can't reach PyPI | The build needs its own egress | `build_eai: AGY_PYPI_BUILD_EAI` (PyPI hosts only) |

<!-- ------------------------ -->
## Cleanup

```sql
USE ROLE ACCOUNTADMIN;
-- Optional add-on first, if you installed it (see optional/nightly-spcs/README.md for the full list):
ALTER TASK IF EXISTS AGY_DEMO.APP.NIGHTLY_AGENT_TEAM SUSPEND;
DROP COMPUTE POOL IF EXISTS AGY_DEMO_POOL;
DROP INTEGRATION IF EXISTS AGY_DOCKER_HUB_EAI;
DROP ROLE IF EXISTS AGY_AGENT_RUNNER;
-- Core demo: the database holds the app, data, policies and AI objects.
DROP DATABASE IF EXISTS AGY_DEMO;
DROP INTEGRATION IF EXISTS AGY_PYPI_BUILD_EAI;
DROP INTEGRATION IF EXISTS AGY_GEMINI_EAI;
DROP WAREHOUSE IF EXISTS AGY_DEMO_WH;
DROP ROLE IF EXISTS AGY_APP_OWNER;
DROP ROLE IF EXISTS AGY_ANALYST_ROLE;
DROP ROLE IF EXISTS AGY_RESTRICTED_ROLE;
```

`snow app deploy` also leaves its finished build job in your personal database. Replace `<your_user>`, find the job, then drop it by name:

```sql
SHOW SERVICES LIKE 'SPCS_APP_BUILDER_JOB_%' IN SCHEMA USER$<your_user>.PUBLIC;
DROP SERVICE IF EXISTS USER$<your_user>.PUBLIC.<job name from SHOW SERVICES>;
```

<!-- ------------------------ -->
## Conclusion And Resources

You connected Google Antigravity agents to governed Snowflake data. The agents answered from a semantic view and Cortex Search, ran as the signed-in user, were stopped from rewriting data, saw masked data under a restricted role and used Cortex AI without API keys, all from one serverless Snowflake App.

### What You Learned
- Serving governed Snowflake tools and live MCP App cards to agents over MCP
- Running agents as the signed-in user with caller's rights in a Snowflake App
- Enforcing and auditing a read-only guardrail across every agent surface
- Using Cortex AI as a keyless model backend for the Antigravity SDK

### Related Resources
- [Snowflake App Runtime: security and caller's rights](https://docs.snowflake.com/en/developer-guide/snowflake-app-runtime/security)
- [Semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/overview)
- [Cortex Search](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-search/cortex-search-overview)
- [Column-level security and masking policies](https://docs.snowflake.com/en/user-guide/security-column-intro)
- [Cortex REST API](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-rest-api)
