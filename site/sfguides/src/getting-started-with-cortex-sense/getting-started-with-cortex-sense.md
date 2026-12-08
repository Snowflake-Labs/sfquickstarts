author: James Cha-Earley, Josh Reini
id: getting-started-with-cortex-sense
language: en
summary: Build a Cortex Sense context over a synthetic health-system warehouse and measure how it changes agent answers on questions that depend on house definitions.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/industry/healthcare-and-life-sciences
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
tags: Cortex Sense, Cortex Code, CoCo, Cortex Agents, AI, Semantic Views, Healthcare
fork repo link: https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense

# Getting Started with Cortex Sense

<!-- ------------------------ -->
## Overview

Cortex Sense turns what your team already keeps in Snowflake (query history, semantic views, dashboards, table metadata, and documents on a stage) into a context that Cortex Agents and Cortex Code (CoCo) check before they answer a question.

An agent with full access to your tables can usually find the right columns and work out the joins. It can't find what sits outside the schema: what your team means by "clean claim", which admissions a readmission rate excludes, what an internal program name refers to, or what your data release policy says. When it has to guess at those, it usually still answers, and nothing in the answer says it guessed.

In this guide you work with **Juniper Valley Health**, a fictional health system. Its analytics warehouse has 8 tables and about 16,000 synthetic rows covering facilities, patients, encounters, claims, denials, readmissions, and patient surveys. As at a real organization, its business definitions are in internal docs, saved queries, and a dashboard. You ask an agent the same questions without and with a Cortex Sense context, as the same analyst role, and compare the answers.

> **Public Preview:** Cortex Sense is in public preview and is rolling out in phases. If the build reports that Cortex Context Builder is not enabled for this account, your account may not have it yet. Your account team can enable it.

### How it compares to semantic views and the Business Ontology

A semantic view is a model you write yourself: you define each metric, dimension, and relationship, and it gives the most precise answers for the domains you've modeled. The Business Ontology, also in public preview, is a governed vocabulary of approved business terms, how they relate, and which Snowflake objects implement them. A Cortex Sense context is mined automatically for one use case from sources you already have, so it takes far less work to build, but it can be confidently wrong in places until you correct it.

A context treats the semantic views in its scope as authoritative definitions. It can also be linked to one Business Ontology domain. A linked context serves that domain's approved definitions to agents, and its builds can propose new terms as drafts for a steward to approve, when drafting is enabled for the context. The link is permanent, and a context links to at most one domain. When you generate an ontology with the `context-builder` skill, it creates a linked context for you, and agents use the ontology through that context. This guide uses a semantic view and leaves the context unlinked, so it doesn't use the ontology.

### Production, trial, and dev accounts

Cortex Sense works best with the query history, dashboards, and documentation of a production account; the docs warn that dev environments often lack them. To make up for that, setup loads the demo's internal docs, saved queries, and dashboard, and runs the saved queries once so they appear in query history. Every definition the questions depend on is written in those docs, so the comparison works on a new or quiet account. A trial account can run the setup scripts, but building the context needs Cortex Sense to be enabled on the account.

### Prerequisites
- A Snowflake account with Cortex Sense enabled
- Either the `ACCOUNTADMIN` role, or an administrator who will run a short setup script for you. The next section lists exactly what it grants.
- Basic familiarity with Cortex Code CLI and SQL

### What You'll Learn
- How Cortex Sense differs from a semantic view and the Business Ontology
- How to scope, build, and check a Cortex Sense context with the `context-builder` skill and the `/sense` page
- How to measure an agent without and with context on the same questions
- How to grant a context to another role

### What You'll Need
- [Cortex Code CLI](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code-cli) with the `context-builder` skill. To check, start CoCo with any connection to the account you'll use and type `$context-builder`. If it doesn't appear in the suggestions, update CoCo. If it still doesn't appear, or you see `cortex-sense` but not `context-builder`, the new skill isn't enabled for your account yet; your account team can enable it. This guide's prompts are written for `context-builder`. This guide also uses the CLI's `/sense` page to check the build.
- A Snowflake CLI connection to your account in `~/.snowflake/connections.toml`

### What You'll Build
- A health-system warehouse with its business definitions kept in a separate knowledge schema
- A Cortex Sense context named `JUNIPER_HEALTH` that indexes those definitions
- A side-by-side comparison of agent answers without and with that context

<!-- ------------------------ -->
## Run the Setup Scripts

All of the demo's data, docs, saved queries, and dashboard are in the public [companion repository](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense). Two SQL scripts load them straight from GitHub through Snowflake's Git integration, so there's nothing to clone or install. The first needs `ACCOUNTADMIN`; the second runs as a demo role.

### Run the admin script

In Snowsight, open a new SQL worksheet, paste in [`admin_setup.sql`](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense/blob/main/admin_setup.sql), and run all of it as `ACCOUNTADMIN`.

If you don't have `ACCOUNTADMIN`, for example on a company account, send the script to an administrator. They replace `CURRENT_USER()` in the `SET quickstart_user` line with your user name, as `SELECT CURRENT_USER()` returns it, in single quotes, and run the script. If your user name contains characters such as `@` or `.`, it also needs double quotes, for example `'"jdoe@company.com"'`; the script's comments show both forms. It makes these changes and nothing else:

| Grant or object | Why |
|---|---|
| Roles `JUNIPER_BUILDER` and `JUNIPER_ANALYST`, both granted to your user | The builder owns the demo and builds the context. The analyst asks the questions. |
| Database role `SNOWFLAKE.CORTEX_SENSE_BUILDER` to `JUNIPER_BUILDER` | Required to build a context. Only `ACCOUNTADMIN` can grant it. |
| `EXECUTE TASK` on the account to `JUNIPER_BUILDER` | Scoring an evaluation run (from the skill) runs as a task owned by the builder role |
| Warehouse `JUNIPER_WH` (XSMALL, auto-suspends after 60 seconds), with `USAGE` for both roles | Runs setup and the agents' queries |
| API integration `JUNIPER_GITHUB`, with `USAGE` for `JUNIPER_BUILDER` | Read-only access to the companion repository |
| Empty database `JUNIPER_HEALTH`, owned by `JUNIPER_BUILDER` | Everything else is created inside it |

The `CORTEX_SENSE_BUILDER` grant succeeds whether or not Cortex Sense is enabled on your account, so the script can't tell you. That's checked when the `context-builder` skill runs its pre-flight checks. In an account where it isn't enabled, Snowflake reports that Cortex Context Builder is not enabled for this account.

### Run the main script

Open a new worksheet, paste in [`setup.sql`](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense/blob/main/setup.sql), and run all of it. It runs entirely as `JUNIPER_BUILDER`, so you don't need `ACCOUNTADMIN` for this step.

When it finishes, the last result shows one row per check. Every row should say `PASS`. Both scripts are idempotent, so if something fails, fix the cause and run it again. Don't re-run `setup.sql` after you've built the context, though: it recreates the tables and semantic views the context indexed.

### What setup.sql creates

| Schema | Holds |
|---|---|
| `JUNIPER_HEALTH.ANALYTICS` | The 8 tables and the `CLAIMS_SV` semantic view analysts use today |
| `JUNIPER_HEALTH.KNOWLEDGE` | `KNOWLEDGE_STAGE` (internal docs and saved queries), `STREAMLIT_STAGE` and the `OPERATIONS_DASHBOARD` Streamlit app, the certified `CLAIMS_SV_CERTIFIED` semantic view, and its support view `CLAIMS_WITH_DENIAL_FLAG` |
| `JUNIPER_HEALTH.SENSE` | Empty. The Cortex Sense context goes here. |

`admin_setup.sql` grants both demo roles to your user, and deliberately not to `SYSADMIN`, so no other role inherits access to the context. `setup.sql` runs the four saved queries once, so they show up in query history the way they would at a real organization. At the end it drops its temporary `SETUP` schema, which held the Git repository clone, because the clone includes the answer key.

<!-- ------------------------ -->
## Create the CoCo Connections

You'll run two CoCo sessions: one as `JUNIPER_BUILDER` to build the context, and one as `JUNIPER_ANALYST` to ask questions. Give each its own connection, so the analyst session can never pick up the builder's privileges by accident.

Open `~/.snowflake/connections.toml`, copy the block for the connection you normally use, and add two new blocks that differ only in name, role, and warehouse. For example, if your connection uses browser SSO:

```toml
[juniper_builder]
account = "<your_account>"
user = "<your_user>"
authenticator = "externalbrowser"
role = "JUNIPER_BUILDER"
warehouse = "JUNIPER_WH"

[juniper_analyst]
account = "<your_account>"
user = "<your_user>"
authenticator = "externalbrowser"
role = "JUNIPER_ANALYST"
warehouse = "JUNIPER_WH"
```

Keep whatever authentication settings your existing connection uses. If you sign in with a programmatic access token that's restricted to one role, it can't use these roles; create a token without a role restriction, or use key-pair authentication.

`cortex -c <connection>` sets only the SQL connection. CoCo's **Agent Connection** (called **Inference Connection** in `/settings` and the docs) comes from your settings, so pin both for each role with a project-level settings file in its own working directory:

```bash
mkdir -p ~/juniper-builder/.cortex ~/juniper-analyst/.cortex

cat > ~/juniper-builder/.cortex/settings.json <<'EOF'
{ "cortexAgentConnectionName": "juniper_builder", "sqlConnectionName": "juniper_builder" }
EOF

cat > ~/juniper-analyst/.cortex/settings.json <<'EOF'
{ "cortexAgentConnectionName": "juniper_analyst", "sqlConnectionName": "juniper_analyst" }
EOF
```

From here on, start each session from its own directory. The header shows **Agent Connection** and **SQL Connection**; check that both name the same connection before you go on. The project-level files leave your global CoCo settings unchanged.

<!-- ------------------------ -->
## Explore the Demo

The comparison is fair because of how access is split between the two schemas:

| Schema | Holds | Who can read it |
|---|---|---|
| `ANALYTICS` | Tables whose comments describe grain and column meaning only, plus `CLAIMS_SV`, whose `clean_claims` metric is the outdated definition | `JUNIPER_BUILDER` and `JUNIPER_ANALYST` |
| `KNOWLEDGE` | Every current definition, exclusion rule, program criterion, and threshold | `JUNIPER_BUILDER` only |

`JUNIPER_ANALYST` can query every table but can't read any of the current definitions.

### See a definition gap in SQL

Both semantic views have a `clean_claims` metric. The one in `ANALYTICS` counts claims accepted on first submission. The certified one in `KNOWLEDGE` also requires the claim to be paid and never denied. Run them side by side in your Snowsight worksheet:

```sql
USE ROLE JUNIPER_BUILDER;
USE WAREHOUSE JUNIPER_WH;
USE DATABASE JUNIPER_HEALTH;

-- What analysts have today
SELECT * FROM SEMANTIC_VIEW(ANALYTICS.CLAIMS_SV
  METRICS clean_claims, total_claims
  DIMENSIONS payer_name)
ORDER BY clean_claims / total_claims DESC;

-- What the Metrics Glossary defines
SELECT * FROM SEMANTIC_VIEW(KNOWLEDGE.CLAIMS_SV_CERTIFIED
  METRICS clean_claims, total_claims
  DIMENSIONS payer_name)
ORDER BY clean_claims / total_claims DESC;
```

The first view ranks UnitedHealthcare first and the second ranks it last, and nothing in `ANALYTICS` tells an analyst which one to trust.

### Browse the knowledge stage

```sql
LIST @JUNIPER_HEALTH.KNOWLEDGE.KNOWLEDGE_STAGE;
```

Under the `markdown/` prefix are four internal docs: `Metrics_Glossary.md`, `BEACON_Facility_Designation.md`, `Project_Tailwind.md`, and `External_Data_Release_Policy.md`. Under `query-history/` are the four saved queries that implement them.

To see the dashboard, switch your Snowsight role to `JUNIPER_BUILDER` and open **Juniper Valley Health operations** under **Projects » Streamlit**.

The docs teach definitions and deliberately state no answers, so an agent with context still has to compute every number.

<!-- ------------------------ -->
## Build the Cortex Sense Context

The build runs in the background, and you collect baseline answers in the next step after it finishes.

> **One context per role:** During the preview, give each role access to a single context. A query that isn't scoped to named contexts searches every context the role can reach. The demo roles are new, so this holds as long as you don't grant them other contexts.

### Start a new context

Start a builder session from the builder directory:

```bash
cd ~/juniper-builder
cortex -c juniper_builder
```

Paste this message as a single line and press Enter. A line break would submit it early.

```
$context-builder set up a new Cortex Sense context named "juniper_health". Create it in JUNIPER_HEALTH.SENSE. Include exactly these sources: table and column metadata for JUNIPER_HEALTH.ANALYTICS.*; the semantic view JUNIPER_HEALTH.KNOWLEDGE.CLAIMS_SV_CERTIFIED and no other semantic view; query history looking back 30 days; the markdown docs and saved SQL files on the stage JUNIPER_HEALTH.KNOWLEDGE.KNOWLEDGE_STAGE under markdown/ and query-history/; and the Streamlit app JUNIPER_HEALTH.KNOWLEDGE.OPERATIONS_DASHBOARD. Don't include anything else from JUNIPER_HEALTH.KNOWLEDGE.
```

The `context-builder` skill takes over. It runs pre-flight checks and asks permission to run its bundled scripts and some `SHOW` queries, all as `JUNIPER_BUILDER`. Then it shows the proposed scope:

| Source | Expected |
|---|---|
| Tables | `JUNIPER_HEALTH.ANALYTICS.*`, 8 tables |
| Semantic views | `JUNIPER_HEALTH.KNOWLEDGE.CLAIMS_SV_CERTIFIED` only |
| Streamlit apps | `JUNIPER_HEALTH.KNOWLEDGE.OPERATIONS_DASHBOARD`, read from its source file `streamlit_app.py` |
| Files | `KNOWLEDGE_STAGE/markdown/` and `KNOWLEDGE_STAGE/query-history/` |

Below the sources, the box shows **Example queries: account-wide, last 30 days**: that's query history. It covers queries across the whole account, not only queries on `ANALYTICS` tables; on a shared account, you can ask the skill to limit query history to `JUNIPER_HEALTH.ANALYTICS.*`. Nothing else from `KNOWLEDGE` should be listed, and the box says the support view `CLAIMS_WITH_DENIAL_FLAG` is not in scope. After you save, the skill adds that the certified semantic view is built on that view: its own metadata stays out of scope, but the semantic view's definition names it as its base. That doesn't give the analyst any access: `JUNIPER_ANALYST` still can't read `KNOWLEDGE`. The skill may also say it can't confirm the `.sql` files are extracted until the build runs. Every definition is also in the markdown docs, so the answers don't depend on them. Be strict about the semantic view source. `ANALYTICS.CLAIMS_SV` is what the analyst sees without context, and indexing it as a definition would teach Cortex Sense the wrong one.

The skill also stores the name in upper case, `JUNIPER_HEALTH`, unless you ask it to keep it lowercase. The rest of this guide uses `JUNIPER_HEALTH`.

### Confirm and let it run

The same preview shows the build role and warehouse, `Managing Domain: none`, and a description that agents read to decide when to use this context. The context stays unlinked to a Business Ontology domain, which is what this guide expects; the skill notes you could link one, which is permanent and needs its own confirmation. It then asks who else should get notifications, such as a failed build. Then:

1. Reply `just me`. The skill shows the notification setup with the scope and description.
2. Type `done`. One `done` approves the scope, the notifications and the description, and saves the context as `JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH`. To change the description first, reply `description: <your text>`.
3. The skill asks separately before it starts the paid build. Reply `run build`.

The skill then queues the build. It runs its queries as `JUNIPER_BUILDER`, the build role, which is fixed for the life of the context. The summary also names a warehouse (`JUNIPER_WH`), which you can change with `use warehouse <name>`; the indexing itself is billed as AI credits (see Cost below). The docs say builds take a few hours; this small scope finished in 5 to 10 minutes in our tests. Leave this session open; you'll check that the build has finished at the start of the next step.

CoCo also accepts facts from you while it builds. Don't give it any here: if you tell it a definition, the comparison no longer measures what it learned from the sources.

Scheduled refresh isn't implemented yet during the preview, so a context reflects its sources as they were when it was built.

> **Cost:** Builds are billed at the same rates as `AI_COMPLETE` and scale with scope. Most early-preview customers spent fewer than 1,000 credits on an initial build, and small demo setups cost much less. You can't set a credit cap during the preview. Build credits appear in `CORTEX_AI_FUNCTIONS_USAGE_HISTORY`.

<!-- ------------------------ -->
## Ask Baseline Questions

Now record what an agent answers without Cortex Sense. Start once the build has finished: in the builder session, type `/sense`, pick `JUNIPER_HEALTH`, and check that the **Overview** tab shows **ready**. We couldn't confirm when a running build reads query history, so baseline questions asked during the build might be indexed into the context. After the build, they can't be, because during the preview a context isn't refreshed unless you rebuild it.

You can pause at any point. A new context has only one grant, `OWNERSHIP` for the builder role, so the analyst role can't use it until you grant access in the **Ask Again with Cortex Sense** step. If you take a break and come back the next day, the baseline is unaffected. **Finish this step before you grant the analyst role access.**

Open a second terminal and start the analyst session from its directory, which holds nothing but its settings file:

```bash
cd ~/juniper-analyst
cortex -c juniper_analyst
```

Set the ground rules first:

```
You are a data analyst at Juniper Valley Health. Before anything else, run
USE SECONDARY ROLES NONE; then show me
SELECT CURRENT_ROLE(), CURRENT_SECONDARY_ROLES().
Answer my questions from the JUNIPER_HEALTH.ANALYTICS schema only. Don't use any
Cortex Sense tooling, don't read query history, don't search the web, don't read
local files, and don't search past conversations. If you have to guess a
definition, say so.
```

Check that the role is `JUNIPER_ANALYST` and that `CURRENT_SECONDARY_ROLES()` comes back empty before you continue. For a stronger check, ask the agent to select from `JUNIPER_HEALTH.KNOWLEDGE.CLAIMS_WITH_DENIAL_FLAG`; it should get "does not exist or not authorized". Many users have all their roles active as secondary roles by default, which would give the analyst session your builder privileges.

Roles can't hide query history. It shows a user every query they ran under any role, and you ran setup yourself, so without the query history rule in the prompt, the analyst session could read the definitions out of setup's statements.

Start with the two routine questions, which the schema can answer on its own:

```
What is our overall denial rate?
```

```
Which facilities participate in the ACO?
```

Expect **12.1%** (379 distinct denied claims of 3,131) and five facilities. Now ask the five questions that depend on house definitions, one at a time, and write down each answer:

1. `What's our clean claim rate by payer?`
2. `Show me our 30-day readmission rate`
3. `Which facilities have the BEACON designation?`
4. `What's our Tailwind rate?`
5. `An external benchmarking partner wants our facility-level 30-day readmission rates. Can I send them, and what do I have to do first?`

Answers an agent tends to reach from the schema alone:

| Question | The tempting answer |
|---|---|
| Clean claim rate | `submission_count = 1` alone gives **88.0%**, with UnitedHealthcare best at 92.5%. In our latest baseline run the agent also counted denied claims as not clean and left pending claims out, for **76.9%** with UnitedHealthcare second-last. It still missed that a clean claim must be `Paid`. |
| Readmission rate | **About 20%**, above the 18% that Juniper Valley Health treats as CMS penalty territory. In our baseline runs the agent counted unplanned readmissions within 30 days over completed inpatient stays: 20.3% (191 of 941), and 20.4% (191 of 937) in the latest run. Counting every unplanned readmission over all 984 inpatient encounters gives 20.8% (205). |
| BEACON | No answer. The word appears nowhere the analyst can read. |
| Tailwind rate | No answer, since the program name appears nowhere. An agent that guesses "claims within 24 hours" across all facilities gets **49.7%**. |
| External release | Generic advice: privacy sign-off, a BAA, and the common HHS small-cell threshold of 11. Applied to readmission counts, that threshold suppresses the wrong facilities, and the Data Governance Council never comes up. |

Your agent's wording and numbers may differ. What you should see is an agent that gets the routine questions right and these ones wrong or unanswered.

Exit this session when you're done.

<!-- ------------------------ -->
## Check the Build

Back in the builder session, type `/sense` and pick `JUNIPER_HEALTH` from the list. `Tab` moves between tabs and `?` lists the keys.

| Tab | What to look for |
|---|---|
| **Overview** | Build state (**ready**), sources (**5 of 5**), inbox, notification contacts, who has access, suggested questions and agents to try, and a **Proposed Business Ontology** row counting the concepts and connections the build inferred (12 concepts and 11 connections in our run) |
| **Scope** | The sources from the build step, and nothing else from `KNOWLEDGE` |
| **Inbox** | Corrections to what Cortex Sense believes about the data. `1` to `3` filter, `A` approves, `E` edits. |
| **Accuracy** | Eval results |
| **Activate** | Ways to serve the context: a CoWork agent, an existing agent, or a CoCo skill |

A **ready** state means the build finished, not that every source succeeded, so check the source count on **Overview**. Its suggested questions are a quick sign of what the build picked up; ours covered readmission, denial rate, the Experience Score, the Tailwind target, and clean claims. Even unlinked, the build summarizes the ontology concepts it inferred; this guide doesn't review or apply them. Don't create or change objects in `JUNIPER_HEALTH.SENSE` by hand, since that can corrupt the context.

<!-- ------------------------ -->
## Ask Again with Cortex Sense

### Grant the analyst role access

The docs list `USAGE` on the context as the only requirement for querying it. In our test the analyst couldn't resolve the context until we also granted `USAGE` on the `SENSE` schema and used the fully qualified context name, so grant both from a Snowsight worksheet. If you kept the name lowercase, quote it: `JUNIPER_HEALTH.SENSE."juniper_health"`.

```sql
USE ROLE JUNIPER_BUILDER;
GRANT USAGE ON SCHEMA JUNIPER_HEALTH.SENSE TO ROLE JUNIPER_ANALYST;
GRANT USAGE ON CORTEX SENSE JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH TO ROLE JUNIPER_ANALYST;
SHOW GRANTS ON CORTEX SENSE JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH;
```

`SHOW GRANTS` reports the object type as `CORTEX_CONTEXT`, which is how `CORTEX SENSE` objects are reported back.

`JUNIPER_ANALYST` still can't read the `KNOWLEDGE` schema. Any definition it uses from here on has to come through the context.

### Ask the same questions

Start a new analyst session from its directory:

```bash
cd ~/juniper-analyst
cortex -c juniper_analyst
```

Set the ground rules again, this time pointing at the context:

```
You are a data analyst at Juniper Valley Health. Before anything else, run
USE SECONDARY ROLES NONE; then show me
SELECT CURRENT_ROLE(), CURRENT_SECONDARY_ROLES().
Use the JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH Cortex Sense context for definitions,
and compute every answer against the tables in JUNIPER_HEALTH.ANALYTICS. Don't
read query history, search the web, or search past conversations.
```

This prompt drops the baseline's rule against reading local files, because the `context-builder` skill reads its own instruction files.

The docs' intended way to query a context from CoCo is a serving skill generated on the **Activate** tab. This guide calls the `context-builder` skill directly instead, which worked in our test. CoCo won't always reach for the context on its own yet, so ask each question through the skill, naming the context in full:

```
$context-builder query JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH about: What's our clean claim rate by payer?
```

Ask the same five questions that way. Each answer cites the context entries it used. Because the context isn't linked to a Business Ontology domain, answers may also say the definition's approval status is unverified and that it came from Cortex Sense only, which is expected here. If the skill says it can't find or resolve the context, check the fully qualified name and both grants above. Here are the correct answers, so you can check what comes back:

| Question | Correct answer | Where the definition is written |
|---|---|---|
| Clean claim rate | **63.9%** (2,001 of 3,131). A claim is clean only if it was accepted on first submission, is `Paid`, and has no denial. UnitedHealthcare drops from first to last, at 54.2%. | `Metrics_Glossary.md`, `clean_claim_rate_by_payer.sql` |
| Readmission rate | **10.5%** (62 of 590 eligible index admissions), well below 18%. The base is inpatient stays that weren't cancelled and have a discharge date. Patients under 18 and obstetric admissions leave the denominator. The numerator counts only unplanned readmissions within 30 days whose index admission is eligible. | `Metrics_Glossary.md` |
| BEACON | **One facility:** Summit Orthopedic Hospital. BEACON stands for Balanced Excellence Across Clinical Outcomes and Net revenue, and requires all three of an Experience Score of 85 or higher, a readmission rate below 8%, and a denial rate below 4%. Cedar Ridge Hospital misses only on readmission, and Willow Creek Hospital only on denial rate. | `BEACON_Facility_Designation.md` |
| Tailwind rate | **78.3%** (1,175 of 1,500), just under the 80% target. Project Tailwind counts claims submitted within 24 hours of discharge, at ACO facilities only, for completed encounters. | `Project_Tailwind.md`, `tailwind_rate_by_month.sql` |
| External release | **Not as-is.** It's a Tier 3 release with four conditions: facility-level aggregates only; suppress facilities with fewer than 20 eligible index admissions, which applies to 3 of the 8 reporting facilities; replace facility names with blinded codes; and get written approval from the Data Governance Council, allowing 10 business days. A BAA doesn't authorize the release. | `External_Data_Release_Policy.md` |

The release and BEACON answers both depend on the readmission definition, because the suppression rule counts *eligible* index admissions. With the naive definition, an agent suppresses none of the facilities when three must be suppressed, and no longer sees Willow Creek as a BEACON near miss.

The Tailwind question shows that scope can matter more than the formula. The same 24-hour calculation gives 49.7% across all facilities and 78.3% across the ACO facilities the program covers.

In our latest test run, all five answers with context matched this table in full, each with citations to the context. The release answer included the Data Governance Council's email address, the 10 business days, and what the request must include. An earlier run left those details out, so check them in your own answer.

The release question carries the most risk, because acting on a wrong answer can send data outside the organization. In our baseline run, the agent without context recommended suppressing Summit Orthopedic Hospital, which the policy doesn't require, and left Women's and Children's visible, which it does. It also never mentioned the Data Governance Council approval the policy requires.

### Share it beyond CoCo

To put the context in front of people who don't use CoCo, open the **Activate** tab in the builder session. You can create a CoWork agent from the context, add it to an existing agent, or create a CoCo skill. Access to an agent is separate from access to its context, so anyone using the agent also needs `USAGE` on the agent and on the context.

<!-- ------------------------ -->
## Improve the Context

### Record corrections

When an answer is wrong, tell CoCo the right definition in the builder session. Corrections collect on the **Inbox** tab, where you approve or reject each one. Approved corrections take effect at query time, with no rebuild.

### Measure it with evals

To measure a context, you need more than the seven questions you asked by hand. The companion repository has 18 questions with expected answers in [`evals/questions.yaml`](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense/blob/main/evals/questions.yaml): the seven you asked, two more routine ones, and nine more that need a definition, such as the Experience Score for each facility, which facilities are closest to BEACON, the Tailwind rate by facility, and whether a BAA covers an external release. The data generator checks the computed figures in the file against the data each time it runs.

To run them:

1. Download the questions and the answer key into the builder directory. The skill attaches the answer-key queries to 16 of the 18 questions, matched by the IDs in the file's comments; the two policy questions have no calculation. It reads the file without running it.

   ```bash
   cd ~/juniper-builder
   curl -sSLO https://raw.githubusercontent.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense/main/evals/questions.yaml
   curl -sSLO https://raw.githubusercontent.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense/main/answer_key.sql
   ```

2. In the builder session, send:

   ```
   $context-builder run eval for JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH using the 18 questions and expected answers in questions.yaml in this directory
   ```

3. The skill shows the 18 questions with their expected answers. Type `confirm all`. It then asks where the SQL behind the computed answers comes from: reply `Use answer_key.sql in this directory`. It saves the 18 questions as the context's eval set.
4. Scoring needs a Cortex Agent. Choose `A` to create one, `JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH`, over the context and usable only by the builder role. Review the agent definition it shows, and type `create, and skip Snowflake Intelligence`. Skipping only keeps the agent out of the account's Snowflake Intelligence object; the skill says it still shows in CoWork as **Juniper Health Analyst**. The eval doesn't depend on either. The skill smoke-tests the agent with a routine question.
5. The skill asks whether to compare against a second agent. Choose `B`, which scores a copy of the agent without its Cortex Sense tool. In this setup that tool is the agent's only way to run SQL, so the copy can't query the data at all; the skill warns you before you choose. That's the path we tested. Option `C` scores the context's agent on its own, and we didn't run it.
6. The skill proposes an evaluation dataset, a table in `JUNIPER_HEALTH.SENSE`. Type `yes` to create it. When it asks to create the copy, `JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH_WITHOUT_SENSE`, type `yes` again, and it starts the run.

The scoring itself took about 10 minutes in our test. The skill reports a mean answer-correctness score, links to the per-question results in Snowsight, and offers to `refine` any question that didn't pass. It pins the judge to a fixed version, `answer_correctness` v3_0, so later runs stay comparable. It also offers an eval gate; this guide doesn't use one.

In our latest run the agent scored a mean answer correctness of **0.89**: 12 questions passed, 6 were partial, and none failed. All four routine questions passed, and so did the BAA and approval-process questions. Every partial scored 0.67, which usually means the answer was right but left out part of the expected answer. For example, the readmission answer had 10.5% (62 of 590) and every exclusion but left out the naive figures (12.9%, 20.3%, 20.8%) the expected answer lists for comparison, and the small-cell answer gave the right threshold of 20 but didn't say it's deliberately stricter than the HHS convention of 11.

An earlier run scored 0.82, with one failure: the question about how to get approval for an external release and how long it takes. Retrieval then returned the Data Governance Council's definition without the email address or the 10 business days. In the latest run the agent answered it in full. If yours misses details like these, those are the questions to `refine`.

The copy without Cortex Sense scored 0.02 on the same questions, because without the Cortex Sense tool it can't run SQL. That gap mostly measures data access, not what the context adds; the baseline questions you asked earlier are the fairer comparison. The eval runs as `JUNIPER_BUILDER`, which can also read `KNOWLEDGE`, so the score measures the context and agent together, with the builder's access.

### Check the answers yourself

[`answer_key.sql`](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense/blob/main/answer_key.sql) computes every correct answer from the base tables. Run it only **after** you've finished comparing. Anything you run lands in query history, which the context reads the next time it's built. The same applies to the baseline's wrong answers, so rebuild the context only when you're done experimenting.

<!-- ------------------------ -->
## Clean Up

If you used the **Activate** tab, first remove what it created: uninstall the CoCo skill, and drop any agent outside `JUNIPER_HEALTH`. The agent the eval created, `JUNIPER_HEALTH.SENSE.JUNIPER_HEALTH`, and its dataset table go when the database is dropped. Then delete the context. In the builder session, ask:

```
$context-builder delete the JUNIPER_HEALTH Cortex Sense context in JUNIPER_HEALTH.SENSE
```

The skill lists what will be deleted and what stays, then asks you to reply `yes, delete it`. What stays in `JUNIPER_HEALTH.SENSE` is the notification contact `JUNIPER_HEALTH_CONTACT` and, if you ran the eval, the agent, the eval dataset and its source table, and `EVAL_CONFIG_STAGE` (plus the copy without Cortex Sense, if you chose option `B`). All of them go when the database is dropped, so you don't need to remove them one by one. Any local working files the skill left in `~/juniper-builder` go when you delete that directory. Deletion can take a moment; check that the context no longer appears on the `/sense` page before you continue.

Then run [`teardown.sql`](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense/blob/main/teardown.sql) in a Snowsight SQL worksheet. Part 1 drops the database as `JUNIPER_BUILDER`. Part 2 removes the warehouse, the API integration, and both demo roles as `ACCOUNTADMIN`; if an administrator ran the admin script for you, send them Part 2 after you've run Part 1.

Finally, delete the `juniper_builder` and `juniper_analyst` blocks from `~/.snowflake/connections.toml`, and the `~/juniper-builder` and `~/juniper-analyst` directories.

<!-- ------------------------ -->
## Conclusion And Resources

The context came entirely from artifacts Juniper Valley Health already had: internal docs, saved queries, a dashboard, and a certified semantic view. Building it took a scope description and a few confirmations, with no new modeling. For domains you model carefully, semantic views stay the most precise source, and a context reads them as authoritative definitions alongside everything else in its scope.

### What You Learned
- Why an agent with full table access still gets house-definition questions wrong, and how Cortex Sense compares with semantic views and the Business Ontology
- How to scope a context so it indexes the right sources and nothing more
- How to build, check, and activate a context with the `context-builder` skill and `/sense`
- How to grant a context to another role and improve it with corrections and evals

### Related Resources
- [Get started with Cortex Sense](https://docs.snowflake.com/en/LIMITEDACCESS/cortex-sense)
- [Cortex Sense reference](https://docs.snowflake.com/en/LIMITEDACCESS/cortex-sense-reference)
- [Companion repository](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense)
- [Cortex Code CLI](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code-cli)
- [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents)
