author: Eric Tolotti
id: connect-m365-copilot-to-cortex-agents-with-mcp
summary: This is a quickstart for connecting Microsoft 365 Copilot to a Snowflake Cortex Agent through a Snowflake-managed MCP server and the Snowflake connector for Microsoft 365 Copilot
title: Connect Microsoft 365 Copilot to Cortex Agents with MCP
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/ai
environments: web
language: en
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues


# Connect Microsoft 365 Copilot to Cortex Agents with MCP

<!-- ------------------------ -->
## Overview

Most business users already have an AI assistant open all day. For many organizations that assistant is Microsoft 365 Copilot, sitting inside Outlook, Teams, and the Copilot app. The governed data those users need to answer questions about revenue, customers, and orders lives in Snowflake. When the two aren't connected, users copy numbers out of dashboards and paste them into chats, and the answer Copilot gives is only as good as whatever was pasted.

Microsoft 365 Copilot supports federated connectors built on the Model Context Protocol (MCP). A federated connector doesn't copy or index data into Microsoft 365. Copilot calls the MCP server at question time, and the data stays in the source system. Snowflake provides managed MCP servers that can expose a Cortex Agent as a tool, and the Microsoft 365 connectors gallery includes a Snowflake connector built for them. Copilot can hand a question to the agent and get back an answer built on a Snowflake Semantic View.

Every request runs as the signed-in user through Snowflake OAuth, under that user's Snowflake role. Snowflake governance, including role-based access, masking, and row access policies, applies the same way it does in Snowsight. Copilot only sees what that role can see.

This quickstart demonstrates the core workflow on sample data: creating a Cortex Agent and MCP server in Snowflake, adding the Snowflake connector in the Microsoft 365 admin center, connecting to it as a user, and asking Copilot a question that is answered by the agent.


### Prerequisites
- familiarity with [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents) and a Snowflake account
- familiarity with the Microsoft 365 admin center


### What You’ll Learn
- creating a Cortex Agent over a Semantic View and exposing it through a Snowflake-managed MCP server
- creating a Snowflake OAuth security integration for Microsoft 365 Copilot
- adding the Snowflake connector in the Microsoft 365 admin center
- connecting to the Snowflake source in Copilot and asking questions of the agent

### What You’ll Build
- You will build a TPC-H revenue agent in Snowflake and make it available in Microsoft 365 Copilot. You will create a Semantic View, a Cortex Agent, and an MCP server, connect them to Copilot through Snowflake OAuth and the Snowflake connector, and ask Copilot for the top customers by net revenue. The end result is a Copilot data source that answers from governed Snowflake data, as the signed-in user.

### What You’ll Need
- A free [Snowflake Account](https://signup.snowflake.com/?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_cta=developer-guides) with `ACCOUNTADMIN` access
- A Microsoft 365 tenant with a Microsoft 365 Copilot license for the user who will test the connector
- An account in that tenant with permission to manage Copilot connectors in the [Microsoft 365 admin center](https://admin.cloud.microsoft)
- Pop-ups allowed in your browser for the Microsoft 365 admin center and Microsoft 365 Copilot


<!-- ------------------------ -->
## Create Agent and MCP Server

### Create the role and objects
In this step, you create a role for Copilot users, a warehouse, and a database for the agent. `MCP_AGENT_ROLE` is the role every Copilot request will run as.

Snowflake starts each Copilot session in the signed-in user's default role. Grant `MCP_AGENT_ROLE` to each user who will use the connector, including the admin who sets it up, and make it their default role. Users can still switch to other roles in Snowsight. `ACCOUNTADMIN`, `ORGADMIN`, and `SECURITYADMIN` are blocked from Snowflake OAuth by default, so a user whose default role is one of those can't sign in.

The agent reads `SNOWFLAKE_SAMPLE_DATA`, which Snowflake shares with your account and which doesn't use your storage. If it isn't listed under your databases, create it once as `ACCOUNTADMIN` before continuing:

```sql
USE ROLE ACCOUNTADMIN;
CREATE DATABASE SNOWFLAKE_SAMPLE_DATA FROM SHARE SFC_SAMPLES.SAMPLE_DATA;
```

Check your current default role first so you can restore it during clean up (`DESC USER <your_user>;`), then run the setup:

```sql
USE ROLE ACCOUNTADMIN;

CREATE ROLE IF NOT EXISTS MCP_AGENT_ROLE;
GRANT ROLE MCP_AGENT_ROLE TO USER <your_user>;
ALTER USER <your_user> SET DEFAULT_ROLE = MCP_AGENT_ROLE;

CREATE WAREHOUSE IF NOT EXISTS COPILOT_WH
    WAREHOUSE_SIZE = XSMALL AUTO_SUSPEND = 60 AUTO_RESUME = TRUE;
CREATE DATABASE IF NOT EXISTS COPILOT_MCP_DB;
CREATE SCHEMA IF NOT EXISTS COPILOT_MCP_DB.TPCH;

GRANT USAGE ON WAREHOUSE COPILOT_WH TO ROLE MCP_AGENT_ROLE;
GRANT USAGE ON DATABASE COPILOT_MCP_DB TO ROLE MCP_AGENT_ROLE;
GRANT USAGE ON SCHEMA COPILOT_MCP_DB.TPCH TO ROLE MCP_AGENT_ROLE;
GRANT IMPORTED PRIVILEGES ON DATABASE SNOWFLAKE_SAMPLE_DATA TO ROLE MCP_AGENT_ROLE;
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_USER TO ROLE MCP_AGENT_ROLE;
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_AGENT_USER TO ROLE MCP_AGENT_ROLE;
```

### Create the semantic view
The semantic view joins line items to orders, orders to customers, and customers to nations. It defines two metrics: `net_revenue`, which is extended price × (1 − discount), and `order_count`.

```sql
CREATE OR REPLACE SEMANTIC VIEW COPILOT_MCP_DB.TPCH.TPCH_REVENUE
  TABLES (
    customer AS SNOWFLAKE_SAMPLE_DATA.TPCH_SF10.CUSTOMER PRIMARY KEY (c_custkey)
      COMMENT = 'Customers',
    orders AS SNOWFLAKE_SAMPLE_DATA.TPCH_SF10.ORDERS PRIMARY KEY (o_orderkey)
      COMMENT = 'One row per customer order',
    lineitem AS SNOWFLAKE_SAMPLE_DATA.TPCH_SF10.LINEITEM PRIMARY KEY (l_orderkey, l_linenumber)
      COMMENT = 'One row per order line',
    nation AS SNOWFLAKE_SAMPLE_DATA.TPCH_SF10.NATION PRIMARY KEY (n_nationkey)
      COMMENT = 'Countries'
  )
  RELATIONSHIPS (
    lineitem_to_orders AS lineitem (l_orderkey) REFERENCES orders,
    orders_to_customer AS orders (o_custkey) REFERENCES customer,
    customer_to_nation AS customer (c_nationkey) REFERENCES nation
  )
  FACTS (
    lineitem.net_price AS l_extendedprice * (1 - l_discount)
      COMMENT = 'Line revenue after discount'
  )
  DIMENSIONS (
    customer.customer_name AS c_name COMMENT = 'Customer name',
    customer.market_segment AS c_mktsegment COMMENT = 'Market segment',
    nation.nation_name AS n_name COMMENT = 'Customer nation',
    orders.order_date AS o_orderdate COMMENT = 'Date the order was placed',
    orders.order_status AS o_orderstatus COMMENT = 'Order status (F = fulfilled, O = open, P = partial)'
  )
  METRICS (
    lineitem.net_revenue AS SUM(lineitem.net_price)
      COMMENT = 'Sum of extended price x (1 - discount)',
    orders.order_count AS COUNT(orders.o_orderkey)
      COMMENT = 'Number of orders'
  )
  COMMENT = 'TPC-H orders, revenue, and customers';

GRANT SELECT ON SEMANTIC VIEW COPILOT_MCP_DB.TPCH.TPCH_REVENUE TO ROLE MCP_AGENT_ROLE;
```

Confirm it returns data. Keep these results; Copilot should return the same numbers at the end of this quickstart:

```sql
SELECT * FROM SEMANTIC_VIEW(
    COPILOT_MCP_DB.TPCH.TPCH_REVENUE
    DIMENSIONS customer.customer_name
    METRICS lineitem.net_revenue
) ORDER BY net_revenue DESC LIMIT 10;
```

### Create the agent
The agent has one tool, Cortex Analyst over the semantic view, and runs its queries on `COPILOT_WH`.

```sql
CREATE OR REPLACE AGENT COPILOT_MCP_DB.TPCH.TPCH_CORTEX_AGENT
  COMMENT = 'Answers TPC-H questions about orders, revenue, and customers'
  FROM SPECIFICATION
$$
models:
  orchestration: auto
instructions:
  orchestration: "Always use the analyze_tpch_data tool to answer natural-language questions about the dataset."
  response: "You are a supply chain data analyst. Answer questions about orders, revenue, customers, and nations. Present monetary values as currency and explain how each number was calculated."
tools:
  - tool_spec:
      type: cortex_analyst_text_to_sql
      name: analyze_tpch_data
      description: "TPC-H orders, line items, customers, and nations, with net revenue and order counts."
tool_resources:
  analyze_tpch_data:
    semantic_view: COPILOT_MCP_DB.TPCH.TPCH_REVENUE
    execution_environment:
      type: warehouse
      warehouse: COPILOT_WH
$$;

GRANT USAGE ON AGENT COPILOT_MCP_DB.TPCH.TPCH_CORTEX_AGENT TO ROLE MCP_AGENT_ROLE;
```

You can test the agent before connecting anything to it. In Snowsight, select **AI** » **Agent Studio**, open `TPCH_CORTEX_AGENT`, and ask a question on the **Preview** tab.

### Create the MCP server
The MCP server exposes the agent to MCP clients as a `CORTEX_AGENT_RUN` tool. Copilot sends the user's question to this tool, and the agent decides how to answer it.

```sql
CREATE OR REPLACE MCP SERVER COPILOT_MCP_DB.TPCH.TPCH_CORTEX_MCP FROM SPECIFICATION
$$
tools:
  - name: "tpch_cortex_agent"
    identifier: "COPILOT_MCP_DB.TPCH.TPCH_CORTEX_AGENT"
    type: "CORTEX_AGENT_RUN"
    description: "Agent that answers questions about TPC-H orders, revenue, customers, and nations."
    title: "TPC-H Cortex Agent"
$$;

GRANT USAGE ON MCP SERVER COPILOT_MCP_DB.TPCH.TPCH_CORTEX_MCP TO ROLE MCP_AGENT_ROLE;
```

Confirm the server exists and includes the agent tool:

```sql
DESCRIBE MCP SERVER COPILOT_MCP_DB.TPCH.TPCH_CORTEX_MCP;
```

The `server_spec` column lists `tpch_cortex_agent` with type `CORTEX_AGENT_RUN`.


<!-- ------------------------ -->
## Create the Snowflake OAuth Integration

In this section, you create the OAuth client that Microsoft 365 uses to sign users in to Snowflake, then collect the values you'll enter in the Snowflake connector.

### Create the security integration
The redirect URI must be the Microsoft OAuth redirect exactly as shown. Microsoft 365 completes the OAuth flow for Copilot connectors through this endpoint, so Snowflake returns users there after they sign in.

```sql
USE ROLE ACCOUNTADMIN;

CREATE OR REPLACE SECURITY INTEGRATION M365_COPILOT_OAUTH
  TYPE = OAUTH
  OAUTH_CLIENT = CUSTOM
  ENABLED = TRUE
  OAUTH_CLIENT_TYPE = 'CONFIDENTIAL'
  OAUTH_REDIRECT_URI = 'https://teams.microsoft.com/api/platform/v1.0/oAuthRedirect'
  OAUTH_ISSUE_REFRESH_TOKENS = TRUE
  OAUTH_REFRESH_TOKEN_VALIDITY = 86400
  OAUTH_USE_SECONDARY_ROLES = NONE;
```

`OAUTH_REFRESH_TOKEN_VALIDITY = 86400` means users sign in again once a day. Increase it to reduce sign-in prompts, up to the maximum your security team allows.

### Collect the connector values
The Snowflake connector needs three values. Copy each one somewhere you can paste from.

Get the client ID and client secret:

```sql
SELECT PARSE_JSON(SYSTEM$SHOW_OAUTH_CLIENT_SECRETS('M365_COPILOT_OAUTH')):OAUTH_CLIENT_ID::STRING AS client_id,
       PARSE_JSON(SYSTEM$SHOW_OAUTH_CLIENT_SECRETS('M365_COPILOT_OAUTH')):OAUTH_CLIENT_SECRET::STRING AS client_secret;
```

Get the MCP server URL:

```sql
SELECT 'https://' || REPLACE(LOWER(CURRENT_ORGANIZATION_NAME() || '-' || CURRENT_ACCOUNT_NAME()), '_', '-')
    || '.snowflakecomputing.com/api/v2/databases/COPILOT_MCP_DB/schemas/TPCH/mcp-servers/TPCH_CORTEX_MCP'
    AS mcp_url;
```

The Snowflake sign-in page opens on this URL's host, so use this `orgname-accountname` form. Account names with underscores use dashes in the URL, which the `REPLACE` handles.


<!-- ------------------------ -->
## Add the M365 Connector

In this section, an admin adds the Snowflake connector to the tenant and points it at the MCP server. The connector is built by Microsoft and listed in the Copilot connectors gallery, so there is nothing to register or build on the Microsoft side.

### Find the connector
In the [Microsoft 365 admin center](https://admin.cloud.microsoft), select **Copilot** » **Connectors**. On the **Gallery** tab, search for `Snowflake` and select **Add** on the Snowflake connector.

![Snowflake connector in the Microsoft 365 Copilot connectors gallery](assets/snowflake_gallery.png)

### Configure the connector
The help panel on the right summarizes the same three steps this quickstart walks through: configure the MCP server, get its URL, and configure authentication.

- **Display name:** `Snowflake_TPCH_CORTEX_AGENT`. Users see this name in Copilot's source list, so it must be unique in your tenant.
- **Description:** replace the default with what this source answers, such as `TPC-H orders, revenue, and customer data from a Snowflake Cortex Agent`. Copilot uses the description to decide when to call the connector.
- **MCP URL:** your `mcp_url`
- **Authentication type:** OAuth 2.0
- **OAuth Client ID** and **OAuth Client secret:** the values from the previous section

![Snowflake connector configuration form with MCP URL and OAuth fields](assets/snowflake_connector_form.png)

### Authorize the connector
Select **Authorize**. A pop-up opens the Snowflake sign-in page for the `M365_COPILOT_OAUTH` integration. Sign in with a Snowflake user that has `MCP_AGENT_ROLE` as its default role. If your account uses SSO, **Sign in with Entra ID** appears on this page.

![Snowflake OAuth sign-in dialog for M365_COPILOT_OAUTH](assets/snowflake_signin.png)

When the sign-in succeeds, the form shows **Authorization successful** and lists the tools the MCP server exposes. Seeing the tools here confirms that the URL, the OAuth values, and the role's access to the MCP server work. The screenshot below comes from an MCP server that also exposes SQL execution, so your list will differ. Look for the agent tool.

![Authorized Snowflake connector showing exposed MCP tools](assets/snowflake_connector_authorized.png)

By default the connector is visible to everyone in your organization. To limit it to specific users or groups, select the pencil icon next to **This MCP will be visible to everyone in your organization**.

Select the **Notice** checkbox and select **Create**. The admin center confirms the connection is created and linked:

![Connector creation success confirmation in the Microsoft 365 admin center](assets/snowflake_connector_success.png)


<!-- ------------------------ -->
## Ask Copilot

Open [Microsoft 365 Copilot](https://copilot.cloud.microsoft) as a user with a Copilot license and `MCP_AGENT_ROLE` as their default Snowflake role.

### Connect to the source
Each user connects to the source once with their own Snowflake sign-in. In Copilot, open Settings » Sources and search for `Snowflake`. Select **Connect** next to `Snowflake_TPCH_CORTEX_AGENT`.

![Snowflake connector listed in Microsoft 365 Copilot Settings Sources](assets/copilot_sources_connect.png)

Select **Continue to Snowflake_TPCH_CORTEX_AGENT** and sign in to Snowflake in the pop-up. After that, the refresh token keeps the user signed in until it expires.

![Consent dialog to connect Microsoft 365 Copilot to the Snowflake source](assets/copilot_connect_dialog.png)

Once connected, the source page groups the connector's tools. In Copilot Chat, read tools are always allowed, and write and delete tools need the user's approval before each call by default. The user can change that setting here. The tool counts depend on what your MCP server exposes.

![Connected Snowflake source tool approval settings in Copilot](assets/copilot_tool_settings.png)

### Ask a question
In a new chat, ask:

```
What are the top 10 customers by net revenue?
```

Copilot sends the question to the MCP server, the Cortex Agent answers it with Cortex Analyst over the semantic view, and Copilot formats the result. Select **Sources** to confirm the answer cites `Snowflake_TPCH_CORTEX_AGENT`.

![Microsoft 365 Copilot answer showing top 10 customers by net revenue with Snowflake citation](assets/copilot_answer.png)

The numbers should match the semantic view query you ran earlier.

The same source is available in Copilot Cowork. Select **Agents & Plugins** to confirm it is added, then ask a question in a Cowork task.

### Troubleshooting
- **Sign-in fails with a role error.** `ACCOUNTADMIN`, `ORGADMIN`, and `SECURITYADMIN` are blocked from Snowflake OAuth by default. Set the user's default role to `MCP_AGENT_ROLE` with `ALTER USER <user> SET DEFAULT_ROLE = MCP_AGENT_ROLE;`.
- **The sign-in window doesn't open.** The browser blocked the pop-up. Allow pop-ups for the site and select **Authorize** or **Connect** again.
- **The connector doesn't appear in Sources.** Check who the connector is visible to in the admin center. New connectors can take a few minutes to appear in Copilot.
- **Copilot answers without using the connector.** Ask about data the agent covers. Copilot decides when a source is relevant based on the connector's description, so a specific description helps.
- **The agent returns an access error.** Run the semantic view query as `MCP_AGENT_ROLE` to confirm the role's grants. Every object the agent uses must be granted to that role.


<!-- ------------------------ -->
## Clean Up

In the Microsoft 365 admin center, open the connector on the **Your Connections** tab and select **Delete**.

In Snowflake, restore your original default role (or use `ALTER USER <your_user> UNSET DEFAULT_ROLE;` if you didn't have one), then drop the objects this quickstart created. Dropping the database removes the semantic view, agent, and MCP server:

```sql
USE ROLE ACCOUNTADMIN;

ALTER USER <your_user> SET DEFAULT_ROLE = <original_role>;

DROP SECURITY INTEGRATION IF EXISTS M365_COPILOT_OAUTH;
DROP DATABASE IF EXISTS COPILOT_MCP_DB;
DROP WAREHOUSE IF EXISTS COPILOT_WH;
DROP ROLE IF EXISTS MCP_AGENT_ROLE;
```


<!-- ------------------------ -->
## Conclusion and Resources

Congratulations! You've successfully connected Microsoft 365 Copilot to a Snowflake Cortex Agent through a Snowflake-managed MCP server, resulting in a Copilot data source that answers from governed Snowflake data. Each question runs as the signed-in user under a Snowflake role, so the access policies you already maintain in Snowflake decide what Copilot can see. This is the foundation for bringing Snowflake data to Microsoft 365 users in the assistant they already use!

### What You Learned
- creating a Cortex Agent over a Semantic View and exposing it through a Snowflake-managed MCP server
- creating a Snowflake OAuth security integration for Microsoft 365 Copilot
- adding the Snowflake connector in the Microsoft 365 admin center
- connecting to the Snowflake source in Copilot and asking questions of the agent

### Resources
- [Snowflake-managed MCP server](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents-mcp)
- [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents)
- [Snowflake OAuth for custom clients](https://docs.snowflake.com/en/user-guide/oauth-custom)
- [Snowflake Semantic Views](https://docs.snowflake.com/en/user-guide/views-semantic/overview)
- [Microsoft 365 Copilot connectors](https://learn.microsoft.com/en-us/microsoft-365-copilot/extensibility/overview-copilot-connector)

If you have any questions, reach out to your Snowflake account team!
