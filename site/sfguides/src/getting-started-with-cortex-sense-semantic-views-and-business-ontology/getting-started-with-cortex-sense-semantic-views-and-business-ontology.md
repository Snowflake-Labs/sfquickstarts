author: Chanin Nantasenamat, James Cha-Earley
id: getting-started-with-cortex-sense-semantic-views-and-business-ontology
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/product/platform
language: en
summary: Give AI agents a shared understanding of your business. Calculate metrics once in a semantic view, use the context-builder skill to have Cortex Sense discover context and propose Business Ontology terms, approve them and add what only people know, then ask CoCo questions in plain English.
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
fork repo link: https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense-semantic-views-and-business-ontology

# Ground Agents in Governed Definitions with Business Ontology, Cortex Sense, and Semantic Views
<!-- ------------------------ -->
## Overview

Ask an AI agent that sees only the raw tables "How many suppliers do we have?" and it counts the rows in the vendor master: 15. Procurement would tell you the answer is 14, because one vendor is on probation and policy says probationary vendors don't count. Ask for the on-time delivery rate and the agent might average what carriers report about themselves (90%) when Procurement measures it from its own receipts (66.67%).

Neither answer is a bug. The knowledge that decides them is spread across code tables, team habits and people's heads. In this guide you bring that knowledge together in Snowflake, with three features that each do one job, and the `/context-builder` skill in CoCo to drive the last two:

| Feature | Its job | In this guide |
|---|---|---|
| **Semantic view** | Calculates each metric once, so every tool gets the same number | `PROCUREMENT_SV` computes the supplier count, delivery rates and spend |
| **Business Ontology** | Records what each business term officially means, how terms relate, which data represents them, and who approved each definition | You approve the terms Cortex Sense proposes for Procurement, and add Logistics' own definition |
| **Cortex Sense** | Discovers context from metadata and from how data is used, and hands it to agents | A context named `PROCUREMENT` reads the tables, the semantic view and a glossary, and proposes terms for your approval |

Then you ask CoCo, the AI coding agent in Snowsight, the same questions in plain English and check that its answers follow the approved definitions.

Every step ends with a check block and the result you should see.

This guide focuses on how the three features work together in a 45-minute lab, including two teams with different definitions of the same metric. For a deeper look at Business Ontology alone, including an A/B benchmark of agents with and without it, see [Getting Started with Business Ontology](https://www.snowflake.com/en/developers/guides/getting-started-with-business-ontology/).

> **Note:** Business Ontology and Cortex Sense are in Preview. CoCo is powered by LLMs and is non-deterministic, so its wording and the SQL it writes will differ from what you see here. The check queries read your data, not CoCo's chat, so they tell you whether an answer is right.

### Prerequisites
- Basic SQL: you can read a `SELECT` with a join and a `GROUP BY`
- Familiarity with Snowsight. No SAP knowledge needed: the guide explains every table it uses.

### What You'll Learn
- How a semantic view calculates key metrics the same way for every tool
- How Cortex Sense discovers context from table metadata, semantic views and documents, and proposes Business Ontology terms from it
- How to review and approve those terms with the `/context-builder` skill, add what only people know, and keep two teams' different definitions side by side
- How to see who approved a definition, and when
- How to ask CoCo business questions in plain English and get answers based on the approved definitions

### What You'll Need
- A Snowflake account where Business Ontology and Cortex Sense are available, with access to CoCo in Snowsight. To check Business Ontology, run `SELECT SYSTEM$GET_ONTOLOGY_SUMMARY();` in a SQL file: an error means it isn't enabled on your account yet. To check Cortex Sense, run `SELECT SYSTEM$CORTEX_AGENT_CORTEX_CONTEXT_BUILDER('{"action":"list-contexts"}');`. To check the skill, type `/context-builder` in CoCo. If it isn't listed, the guide gives a SQL fallback for each step that uses it.
- The `ACCOUNTADMIN` role for setup and cleanup. Setup creates a lab role, `SENSE_ONTOLOGY_ROLE`, that you use for everything after that.
- The companion GitHub repo, which you'll open as a workspace: [sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense-semantic-views-and-business-ontology](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense-semantic-views-and-business-ontology)
- Nothing to install. Everything runs in your browser.

> **Using a trial account?** AI features, including CoCo, are disabled by default on self-service trial accounts. To turn them on, go to **Admin** » **Billing**, open the **Snowflake billing** tab, and add a credit card. Adding a card doesn't upgrade the trial to a paid account or end the trial period.

### What You'll Build
- A semantic view, `PROCUREMENT_SV`, with five metrics: two official metrics, their two look-alikes, and procurement spend
- A Cortex Sense context, `PROCUREMENT`, linked to the Procurement domain, that agents use to find the right tables and the approved definitions. If you use the SQL fallback instead, the context reads both domains but isn't linked to either.
- Two Business Ontology domains: Procurement's terms, proposed by Cortex Sense and approved by you, and Logistics' carrier-reported metric, connected to Procurement's as a variant

```
SAP tables ──► PROCUREMENT_SV ───┐
  (17)         calculates the     │
     │         metrics            ▼
     ├─────────────────────► Cortex Sense ──────► CoCo and agents
     │                       context PROCUREMENT
glossary.md ─────────────────►    │    ▲
                         proposes │    │ approved terms
                           drafts ▼    │
                          Business Ontology
                          you approve and add terms
```

### Run sheet

| Step | What happens | Time |
|------|--------------|------|
| Setup | Open the repo as a workspace and load the data | 5 min |
| 1 | Calculate the metrics in a semantic view | 5 min |
| 2 | Have Cortex Sense propose terms with `/context-builder` | 12 min |
| 3 | Approve the terms and add what only people know | 15 min |
| 4 | Rebuild the context and see what Cortex Sense found | 5 min |
| 5 | Ask CoCo | 8 min |

Steps 2 and 4 each start a Cortex Sense build in the background. In testing, the first build took about 4 minutes; the rebuild in Step 4 waited in a queue for over half an hour, so the lab doesn't wait for it.

<!-- ------------------------ -->
## The Scenario

A manufacturer runs procurement on SAP. SAP tables have short German names, so the data isn't easy to read on its own:

| Table | What it holds | Rows |
|---|---|---|
| `LFA1` | Vendor master: one row per vendor, with its account group `KTOKK` | 15 |
| `T077K` | Vendor account groups: `ZSTR` strategic, `ZSTD` standard, `ZPRB` probationary | 3 |
| `LIKP` | Inbound shipments, with planned (`LFDAT`) and actual (`WADAT`) delivery dates | 20 |
| `LFA2` | Carriers, with the on-time ratio each one reports about itself (`OTRAT`) | 6 |
| `EKPO` | Purchase order lines, with net value `NETWR` | 25 |
| `T320` | Storage locations at each plant | 8 |

The schema `SENSE_ONTOLOGY_QS.SAP` holds 17 tables in all, including materials, plants, contracts, inspections and finance tables.

Two teams use this data, and they disagree:

- Procurement reports the **supplier count** as active vendors only. A probationary vendor (`ZPRB`) doesn't count until it's promoted, so the answer is **14**, not the 15 records in the vendor master.
- Procurement also measures the **on-time delivery rate**, from its own receipts: delivered shipments that arrived on or before the planned date. That's **66.67%**.
- Logistics scores carriers on what they report about themselves. That average is **90%**, and it's a fair number for a carrier scorecard. It isn't delivery performance.

Both teams are right about their own numbers. Your job is to record which definition applies where, so an agent gives the right one.

<!-- ------------------------ -->
## Set Up Your Environment

### Sign in as ACCOUNTADMIN

Sign in to Snowsight. In the user menu in the lower-left corner, switch your role to **ACCOUNTADMIN**. You need it only for setup.

### Create a Git-backed workspace

The companion repo holds every file you'll run in this lab. Open it as a workspace so the files are already in Snowsight.

First, allow Snowflake to clone from the repo's GitHub account. In the navigation menu, select **Projects** » **Workspaces**. In **My Workspace**, select **+ Add new** » **SQL File**, paste the statements below, and select **Run all**:

```sql
USE ROLE ACCOUNTADMIN;

CREATE API INTEGRATION IF NOT EXISTS GITHUB_SENSE_ONTOLOGY_LAB
  API_PROVIDER = GIT_HTTPS_API
  API_ALLOWED_PREFIXES = ('https://github.com/sfc-gh-JCHAEARLEY')
  ENABLED = TRUE;
```

Then create the workspace. Stay in **Projects** » **Workspaces** for this. The **+ Create** button in the navigation menu also offers a Git repository, but that creates a read-only Git repository object in a database, not a workspace.

1. In the **Workspaces** menu, select **From Git repository**.
2. For **Repository URL**, paste the URL below. Don't add anything after it: a trailing period or space makes the clone fail with "Operation 'clone' is not authorized".

   ```
   https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense-semantic-views-and-business-ontology
   ```

3. Optional: rename the workspace, for example to `sense-and-ontology`.
4. In the **API Integration** menu, select `GITHUB_SENSE_ONTOLOGY_LAB`.
5. Select **Public repository**.
6. Select **Create**.

The workspace opens with the repo's files in the file explorer on the left:

| File | What it's for |
|------|---------------|
| `setup.sql` | Creates the lab role, warehouse, database, SAP tables, the two empty domains and the staged glossary |
| `semantic_view.sql` | Step 1: the semantic view |
| `glossary.md` | The Procurement team's definitions, which Cortex Sense reads in Step 2 |
| `explore.sql` | Step 4: what Cortex Sense found, and who approved Supplier Count |
| `checks.sql` | One check block per step, with the expected answers |
| `teardown.sql` | Removes everything the lab created |
| `fallback/` | SQL versions of the skill steps, if you're short on time or don't have `/context-builder` |
| `optional/agents.sql` | Compares two Cortex Agents on the same questions |
| `evals/` | Optional: 18 eval questions and an answer key, for the Cortex Code CLI |

### Run the setup script

Open **`setup.sql`** and select **Run all**. The script:
- creates `SENSE_ONTOLOGY_ROLE` and grants it to you. It gets `SNOWFLAKE.CORTEX_USER` for CoCo and agents, `SNOWFLAKE.CORTEX_SENSE_BUILDER` to build a Cortex Sense context (and `CORTEX_SENSE_USER`, which grants the same access today), `CREATE ONTOLOGY DOMAIN` to create ontology domains, and `EXECUTE TASK` for the optional eval.
- creates `SENSE_ONTOLOGY_WH`, an X-Small warehouse that suspends after 60 seconds
- creates `SENSE_ONTOLOGY_QS` and makes `SENSE_ONTOLOGY_ROLE` its owner
- switches to `SENSE_ONTOLOGY_ROLE` and loads the 17 SAP tables in the `SAP` schema
- creates two empty ontology domains, Procurement and Logistics, one per team. Each description names its steward and carries the marker `[sense-ontology-qs]`, so `teardown.sql` can tell them apart from domains other guides create.
- puts a copy of `glossary.md` on the stage `SENSE_ONTOLOGY_QS.SAP.SENSE_SOURCES`, where Cortex Sense can read it

The data is synthetic and fixed, so everyone gets the same rows. If you need to start over, run `teardown.sql` and then `setup.sql`.

> **Note:** Domains are account-wide, not inside a database. If your account already has a Procurement or Logistics domain that this lab didn't create, `setup.sql` stops with an error at that domain. If another guide created it, for example Getting Started with Business Ontology, run that guide's cleanup first, then run `setup.sql` again.

### Switch to the lab role

In the user menu in the lower-left corner, switch your role to **SENSE_ONTOLOGY_ROLE**. CoCo starts its session with whatever role is active in Snowsight, so it works with the lab role's access. `SENSE_ONTOLOGY_ROLE` is granted only one warehouse, `SENSE_ONTOLOGY_WH`, so use that wherever you're asked to choose a warehouse.

### CHECK 1

Open **`checks.sql`**. You'll run one block from it after each step. Select and run the **CHECK 1** block. Every row should say **PASS**:

| check_name | expected |
|---|---|
| Tables in SENSE_ONTOLOGY_QS.SAP | 17 |
| Vendor master records (LFA1) | 15 |
| Shipments (LIKP) | 20 |
| Lab ontology domains (Procurement, Logistics) | 2 |

The block ends with a `LIST` of the stage. It should show one file, `glossary.md`.

<!-- ------------------------ -->
## Step 1: Calculate the Metrics

A semantic view describes tables in business terms (tables, joins, dimensions and metrics) and calculates each metric the same way for every tool that queries it: SQL, CoCo, a Cortex Agent or a BI tool.

### Run the script

Open **`semantic_view.sql`** and select **Run all**. It creates `PROCUREMENT_SV` over 11 of the 17 tables and then queries it. The metrics that matter in this lab:

| Metric | Definition | Value |
|---|---|---|
| `LFA1.SUPPLIER_COUNT` | Distinct vendors whose account group counts as active | 14 |
| `LFA1.VENDOR_RECORD_COUNT` | Every vendor record, including probationary | 15 |
| `LIKP.ON_TIME_DELIVERY_RATE` | Percent of delivered shipments that arrived on or before the planned date | 66.67 |
| `LFA2.CARRIER_REPORTED_ON_TIME_RATE` | Average of what carriers report about themselves | 90.00 |
| `EKPO.PROCUREMENT_SPEND` | Total net value of purchase order lines | 1,353,690.00 |

Look at how `SUPPLIER_COUNT` decides what "active" means:

```sql
LFA1.IS_ACTIVE_SUPPLIER AS NOT T077K.EXCLUDE_FROM_ACTIVE_COUNT
...
LFA1.SUPPLIER_COUNT AS COUNT(DISTINCT IFF(LFA1.IS_ACTIVE_SUPPLIER, LFA1.LIFNR, NULL))
```

The rule lives in the code table `T077K`, not in a hard-coded list of codes. If Procurement adds a new account group, it adds one row to `T077K` and every tool's supplier count follows.

The view holds both the official metrics and their look-alikes, because some teams rely on the look-alikes. What the view can't say is which one to use when someone asks for "the supplier count". That's the ontology's job.

Six tables are left out of the view on purpose, including `T320` (storage locations). In Step 2, Cortex Sense finds them anyway.

### CHECK 2

Run the **CHECK 2** block in `checks.sql`:

| check_name | expected |
|---|---|
| SUPPLIER_COUNT (official) | 14.00 |
| VENDOR_RECORD_COUNT (look-alike) | 15.00 |
| ON_TIME_DELIVERY_RATE (official) | 66.67 |
| CARRIER_REPORTED_ON_TIME_RATE (look-alike) | 90.00 |

<!-- ------------------------ -->
## Step 2: Generate Terms with Cortex Sense

Cortex Sense discovers context from metadata and from how data is used: table and column names, comments, keys, semantic views, documents and query history. Business Ontology is where teams record what their terms officially mean. You ask the `/context-builder` skill in CoCo to have Cortex Sense read your sources and propose terms for the Procurement domain, as drafts that wait for your approval.

A Cortex Sense context is built from a **scope**, the list of sources it reads. The skill builds the scope from the sources you name:

| Source | What Cortex Sense learns from it |
|---|---|
| The tables in `SENSE_ONTOLOGY_QS.SAP` | Names, columns, comments and keys of all 17 tables |
| `PROCUREMENT_SV` | Its metrics, joins and synonyms |
| `glossary.md` | The Procurement team's definitions, in their own words |

From those sources it writes a document per table, metric and concept, and serves them to agents through one lookup. Because the context is linked to the Procurement domain, it can also propose the concepts it finds as Business Ontology drafts.

The skill reads only the sources you name, so this context doesn't use query history. When Cortex Sense discovers sources across a whole account, it adds query history by default and learns from it which joins and filters people use. This lab's tables are new, so there's little history to learn from.

> **Note:** No `/context-builder` in CoCo, or short on time? Open **`fallback/ontology.sql`** and select **Run all** instead of this step. It drafts, approves and connects all 12 terms in SQL. It approves only its own drafts: any the skill's run proposed stay in the queue for review. Then read Step 3 without sending its prompts, look at the graph in Snowsight, and run CHECK 4.

### Open CoCo

Select the **CoCo** icon in the lower-right corner of the workspace. Check that your role is `SENSE_ONTOLOGY_ROLE`, then start a new conversation.

> **Note:** The Cortex Sense context belongs to the role that's active when the skill builds it. If you build it as `ACCOUNTADMIN`, the lab role can't see it, and the checks and Step 4 won't find it. If CoCo shows `ACCOUNTADMIN`, switch roles in the user menu and start a new conversation.

### Ask the skill to generate

Send this prompt:

```
/context-builder Generate a Business Ontology in the existing Procurement
domain from these sources: the semantic view SENSE_ONTOLOGY_QS.SAP.PROCUREMENT_SV,
the tables in SENSE_ONTOLOGY_QS.SAP, and the file
@SENSE_ONTOLOGY_QS.SAP.SENSE_SOURCES/glossary.md. Keep the Cortex Sense
workspace in SENSE_ONTOLOGY_QS.SAP and name it PROCUREMENT. Use the warehouse
SENSE_ONTOLOGY_WH. Show me the scope first.
```

The skill calls the Cortex Sense context a *Cortex Sense workspace*; it isn't your Snowsight workspace. It checks your access and the sources, then asks four questions, one at a time. Its wording will differ from this; in testing, the replies were:

| The skill asks | Reply |
|---|---|
| Whether to link `PROCUREMENT` to the Procurement domain. The link is permanent: builds of this context propose drafts in that domain. | `yes` |
| Who else should get notifications, such as a failed build | `just me` |
| To approve the scope (the 17 tables, `PROCUREMENT_SV` and `glossary.md`) and the description it wrote for the context | `done` |
| Whether to start the build on `SENSE_ONTOLOGY_WH` | `run build` |

The skill may show the description, which says to type `done`, while it's still asking about notifications. Answer the notifications question first with `just me`, then reply `done` when it asks you to approve the scope. Before you reply `done`, read the scope and the description. The description is what agents read to decide whether to use this context for a question.

> **Note:** The skill asks before each change and approves nothing without your confirmation. A build proposes drafts; it never approves them.

> **Note:** A Cortex Sense build uses AI credits, billed at the same rates as `AI_COMPLETE`, as well as warehouse credits on `SENSE_ONTOLOGY_WH`. This lab's build is small. To see what a build used, query `SNOWFLAKE.ACCOUNT_USAGE.CORTEX_SENSE_USAGE_HISTORY`; [Clean Up](#clean-up) has the query.

### CHECK 3

The build usually takes a few minutes, but can take longer. Run the **CHECK 3** block in `checks.sql` every few minutes until the first row says **PASS**:

| check_name | expected |
|---|---|
| Cortex Sense context in SENSE_ONTOLOGY_QS built | built |
| Drafts the latest build proposed (information only) | any |
| Node drafts waiting in Procurement (information only) | any |
| T320 (storage locations) documented | yes, or not yet |

While the build runs, the first row says `building`. The next two rows count what the build proposed: nodes and relationships in total, and nodes waiting in Procurement. The numbers vary from run to run. The last row checks `T320`, a table outside the semantic view. Its document can show up a few minutes after the build finishes, so `not yet` is fine at this point; the rebuild in Step 4 also picks up any table the first build missed.

If CHECK 3 hasn't passed after 10 minutes, or the build proposed 0 drafts, use the fallback: run `fallback/ontology.sql` as in the note above.

<!-- ------------------------ -->
## Step 3: Approve the Terms and Add What Only People Know

Business Ontology has four building blocks:

| Building block | What it is | Example |
|---|---|---|
| **Domain** | A business area. Its description names the team that owns it | Procurement, Logistics |
| **Node** | A term in a domain: an entity, metric, term or policy | Supplier Count (metric) |
| **Relationship** | A typed link between two nodes | Supplier Count `HAS_VARIANT` Vendor Record Count |
| **Representation** | A link from a node to the data that represents it | Supplier Count, linked to the `PROCUREMENT_SV` metric `LFA1.SUPPLIER_COUNT` |

A draft is a proposal. Only **approved** nodes are served as official definitions. In a real account, each domain's steward approves their own terms; in this lab, you're the steward of both.

### Review the drafts

In the same CoCo conversation, send:

```
/context-builder Review the pending drafts in the Procurement domain.
```

The skill lists every draft with where it came from (`CORTEX_SENSE` for the build) and offers a decision for each type. It calls nodes *terms*. Read the list. In two test runs, the first build proposed 14 and 15 nodes, 14 relationships, and 8 and 9 representations. The names changed between runs; the first run's nodes were:

- metrics: **Supplier Count**, **Vendor Record Count** and **Procurement Spend**
- policies, including **Probationary Vendor Exclusion from Active Supplier Count**. Cortex Sense found this rule in the `EXCLUDE_FROM_ACTIVE_COUNT` column of `T077K`.
- entities and terms such as **Vendor**, **Material**, **Purchase Order** and **Carrier**
- dimensions such as **Vendor Account Group** and **IS ACTIVE SUPPLIER**

In both runs, Cortex Sense held back **On-Time Delivery Rate**, even though the glossary defines it, because the carrier-reported rate has a similar name. You'll add it in the next section.

Your list will differ. A steward would reject a draft that's wrong or belongs to another team; to keep this lab short, approve them all. Reply:

```
approve all terms, relationships and representations
```

The skill shows a preview of what it will approve. In testing it usually held back metrics such as Supplier Count until their grain is stated, and offered `yes` or `yes, including the metrics`. Reply `yes, including the metrics`; a plain `yes` leaves those metrics unapproved and CHECK 4 fails. If the preview holds nothing back, reply `yes`. The skill approves the terms first, then the relationships and representations.

The skill may also offer extras, such as syncing catalog comments or rewording a definition. You can decline them.

### Add what only people know

Cortex Sense proposes what it can read in your sources, and some knowledge isn't in any of them. The glossary is Procurement's, so nothing tells Cortex Sense that Logistics has its own approved on-time metric for carrier scorecards. Add it yourself with the requests below. The skill drafts one item at a time and asks before each draft and each approval, so each request below takes two to four replies of `yes`. Approve a new node before a relationship that uses it.

1. Add **On-Time Delivery Rate**, unless your approved drafts already include it:

   ```
   /context-builder In the Procurement domain, add a metric named On-Time
   Delivery Rate: the percent of delivered shipments (status D) that arrived on
   or before the planned delivery date, measured from our own receipts in LIKP.
   It is the official on-time rate for performance reporting. Link it to the
   semantic view metric LIKP.ON_TIME_DELIVERY_RATE in
   SENSE_ONTOLOGY_QS.SAP.PROCUREMENT_SV.
   ```

2. Add Logistics' metric:

   ```
   /context-builder In the Logistics domain, add a metric named Carrier Reported
   On-Time Rate: the average on-time ratio carriers report about themselves
   (LFA2.OTRAT). Logistics uses it for carrier scorecards; it is not delivery
   performance. Link it to the semantic view metric
   LFA2.CARRIER_REPORTED_ON_TIME_RATE in SENSE_ONTOLOGY_QS.SAP.PROCUREMENT_SV.
   ```

3. Connect the two teams' metrics:

   ```
   /context-builder Add a HAS_VARIANT relationship from Procurement's On-Time
   Delivery Rate to Logistics' Carrier Reported On-Time Rate.
   ```

4. In testing, Cortex Sense proposed the probationary policy itself, with an `APPLIES_TO` relationship to Supplier Count. If your approved drafts don't include one, add it. If the policy exists but has no such relationship, ask only for the relationship.

   ```
   /context-builder In the Procurement domain, add a policy named Probationary
   Vendor Exclusion: vendors in account group ZPRB (probationary) are not counted
   in Supplier Count until they are promoted. Add an APPLIES_TO relationship from
   it to Supplier Count.
   ```

For request 3, the skill will probably suggest a different relationship type, because the two metrics measure different things. Reply `I want HAS_VARIANT`. Afterwards it may offer to add a sentence to each definition that names the other metric; you can decline.

`HAS_VARIANT` is how the ontology leaves room for real differences between teams. Logistics keeps its carrier-reported rate as an approved definition for carrier scorecards, and the ontology records that it's a variant of the delivery rate, not a replacement for it.

### See it in Snowsight

In the navigation menu, select **Catalog** » **Business Ontology**. Filter by the Procurement or Logistics domain, and switch between the **List** and **Graph** views to see the nodes and how they connect.

### CHECK 4

Run the **CHECK 4** block in `checks.sql`. Every row with an expected value of **yes** should say **PASS**:

| check_name | expected |
|---|---|
| Supplier Count approved in Procurement | yes |
| Supplier Count linked to semantic view metric SUPPLIER_COUNT | yes |
| On-Time Delivery Rate approved in Procurement | yes |
| Carrier Reported On-Time Rate approved in Logistics | yes |
| On-Time Delivery Rate HAS_VARIANT Carrier Reported On-Time Rate | yes |
| A policy APPLIES_TO Supplier Count (any name) | yes |
| Drafts still waiting for review (information only) | any |

CHECK 4 matches names without regard to case, spaces or hyphens, and accepts any policy name. If a row fails because Cortex Sense used a different name, for example *Active Supplier Count*, ask the skill to rename the node rather than add a second one. If the node is missing, add it as in the requests above.

### Who approved it

Open **`explore.sql`**, select the last query (the approval record for Supplier Count) and run it:

| CHANGED_AT | CHANGE | BEFORE_VALUE | AFTER_VALUE | CHANGED_BY | CHANGED_BY_ROLE |
|---|---|---|---|---|---|
| `<time>` | CREATED | | `<the proposed definition>` | `<your user>` | SENSE_ONTOLOGY_ROLE |
| `<time>` | STATUS_CHANGED | DRAFT | ACTIVE | `<your user>` | SENSE_ONTOLOGY_ROLE |

The first row is the draft. Cortex Sense builds with the role that owns the context, so its drafts are recorded under your user and `SENSE_ONTOLOGY_ROLE`. The second row is your approval, with the user, role and time. Every approved definition has a record like this.

<!-- ------------------------ -->
## Step 4: See What Cortex Sense Found

Cortex Sense reads the approved terms in the Procurement domain when it builds. You approved them after the first build, so rebuild the context to pick them up. The rebuild also documents any tables the first build missed. The rebuild can wait in a queue for half an hour or more, so start it, then carry on.

### Rebuild the context

> **Note:** Using the fallback? Instead of the prompt below, open **`fallback/sense.sql`** and select **Run all**. If a context already exists, it keeps its scope and starts a new build; otherwise it creates the `PROCUREMENT` context. Then run CHECK 3 as below. If the `T320` row still says `not yet` ten minutes after the build is done, run `fallback/sense.sql` again to rebuild.

Send this in CoCo:

```
/context-builder Rebuild the Cortex Sense context SENSE_ONTOLOGY_QS.SAP.PROCUREMENT
so it picks up the newly approved terms.
```

The skill shows the context, its scope and the warehouse, and says the build uses credits. Reply:

```
run build
```

Don't wait for it. Run `explore.sql` and continue to Step 5; come back to **CHECK 3** at the end. It says `building` until the rebuild finishes, then **PASS**, and `last_build_finished` shows when. The rebuild may propose a few new relationship drafts; review them with the same prompt as in Step 3 if you like.

### Look at what an agent gets

Open **`explore.sql`** and select **Run all**. It's read-only. Its first two queries return the documents an agent gets for a question, and the third returns one full document.

For *"How many suppliers do we have?"* you should see something like this. The order can differ.

| RANK | DOC_TYPE | ENTITY_KEY | PREVIEW, in short |
|---|---|---|---|
| 1 | table_entity | SENSE_ONTOLOGY_QS.SAP.LFA1 | The vendor master, also called suppliers and vendors |
| 2 | table_entity | SENSE_ONTOLOGY_QS.SAP.T077K | The account group code table |
| 3 | ontology_node | `<id>` | Supplier Count |
| 4 | ontology_node | `<id>` | Vendor |
| 5 | datamart | SENSE_ONTOLOGY_QS.SAP.PROCUREMENT_SV | The semantic view |
| 6 | datamart | `<domain key>` | The Procurement domain |

The table documents, the approved terms and the semantic view come back together, and an agent gets all of them in one lookup. Check the `ONTOLOGY_SOURCE` column. A document built from an approved term names its source, for example `Source: business ontology (domain=Procurement, kind=METRIC, ...)`, so an agent can tell an approved definition from one Cortex Sense inferred. Until the rebuild finishes, the `ontology_node` rows may be concepts Cortex Sense inferred, with an empty `ONTOLOGY_SOURCE`; run `explore.sql` again at the end of the lab to see the approved terms.

Logistics' Carrier Reported On-Time Rate isn't in these documents: the context reads only the domain it's linked to, Procurement. CoCo finds Logistics' approved terms in Business Ontology itself, which is why the Step 5 prompt names it.

For *"storage location"*, once `T320` is documented, the first document is `T320`. That table isn't in the semantic view and has no ontology node, but Cortex Sense found it and documented its grain and columns.

The third query shows the full document for `LFA1`. Cortex Sense combined the column metadata, the semantic view's descriptions and its join to `T077K` into one document, and added example questions people are likely to ask of the table.

<!-- ------------------------ -->
## Step 5: Ask CoCo

Now ask business questions in plain English. CoCo can use the Cortex Sense context to find the approved definitions, the semantic view to compute the numbers, and the tables to fill in the rest.

### Open CoCo

Start a new CoCo conversation, so the questions don't build on the skill's work. Check that your role is still `SENSE_ONTOLOGY_ROLE`.

### Prompt 1

```
I'm a procurement analyst. Our data is in SENSE_ONTOLOGY_QS.SAP. The metrics
are in the semantic view SENSE_ONTOLOGY_QS.SAP.PROCUREMENT_SV, the approved
business definitions are in Business Ontology, and the Cortex Sense context
SENSE_ONTOLOGY_QS.SAP.PROCUREMENT knows the tables. Use warehouse
SENSE_ONTOLOGY_WH.

How many suppliers do we have?
```

The first paragraph tells CoCo where to look. New objects can take a while to appear in Snowflake's catalog search, so naming them saves CoCo a search. You only need to say it once per conversation.

### What CoCo should do

1. Look up "supplier" in the context and find the approved **Supplier Count** node in the Procurement domain.
2. Use the semantic view metric the node links to, `LFA1.SUPPLIER_COUNT`, and answer **14**.
3. Explain why it isn't 15: Vendor Record Count includes the probationary vendor, and the approved policy says probationary vendors don't count.

If CoCo answers 15, ask: *"Is there an approved definition of Supplier Count in Business Ontology? Use it."*

### Prompt 2

In the same conversation, send:

```
What's our on-time delivery rate?
```

CoCo should answer **66.67%** from Procurement's **On-Time Delivery Rate**: 10 of the 15 delivered shipments arrived on or before the planned date. It should also mention that Logistics has a different, approved metric, **Carrier Reported On-Time Rate** (90%), which is for carrier scorecards, not delivery performance.

Both numbers are approved, each for its own purpose. Their definitions say which one measures delivery performance, and the `HAS_VARIANT` relationship connects them. CoCo finds Logistics' metric in Business Ontology, which the first prompt points it to.

### Prompt 3

```
How many storage locations does plant PLT-001 have?
```

CoCo should answer **3**: `WH-001` Austin Raw Materials Hub, `WH-002` Austin Finished Goods Depot and `WH-008` Houston Regional Distribution Hub. This answer comes from `T320`, a table that's outside the semantic view and has no approved definition. Cortex Sense found it when it built the context.

There's no approved definition here, so CoCo is making its own judgment. It may point out that a Houston storage location sits under the Austin plant. That's a good question to take to the data owner, and a sign this term might be worth adding to the ontology.

### CHECK 5

Run the **CHECK 5** block in `checks.sql`. It computes the three answers without CoCo, so you can compare them with CoCo's:

| question | expected |
|---|---|
| How many suppliers do we have? | 14 |
| What is our on-time delivery rate? | 66.67% |
| How many storage locations does plant PLT-001 have? | 3 |

<!-- ------------------------ -->
## Optional: Compare Two Agents

`optional/agents.sql` creates two Cortex Agents and asks each one the first two questions:

| Agent | Tools |
|---|---|
| `SV_ONLY_AGENT` | The semantic view only |
| `GOVERNED_AGENT` | The semantic view, Business Ontology search and the Cortex Sense context |

Open **`optional/agents.sql`** and select **Run all**. Part 2 takes a minute or two.

In testing, both agents reached 14 and 66.67%, because the semantic view's metric definitions already encode the right logic. The difference was in how they explained it:
- `GOVERNED_AGENT` named the approved terms, the probationary policy, and the variant it didn't use.
- `SV_ONLY_AGENT` had to infer the reason from the data: one vendor was excluded, "most likely the probationary group."

The semantic view produced the right number. The ontology let the agent say why it's right and which definition it used.

> **Note:** Business Ontology search builds its index from approved terms in the background, and new terms can take a few hours to show up in search. Until then, `GOVERNED_AGENT` still gets the approved terms through the Cortex Sense context.

To chat with the agents, go to **AI & ML** » **Agents** and open `GOVERNED_AGENT`.

<!-- ------------------------ -->
## Clean Up

Ontology domains are account-level objects, so dropping the database doesn't remove them. `teardown.sql` removes everything in the right order.

Optional: before you clean up, see what your Cortex Sense builds used. Run this as `ACCOUNTADMIN`. Like other Account Usage views, it can take a while to show a new build:

```sql
USE ROLE ACCOUNTADMIN;
SELECT build_id, MIN(start_time) AS started, SUM(token_credits) AS ai_credits, SUM(tokens) AS tokens
FROM SNOWFLAKE.ACCOUNT_USAGE.CORTEX_SENSE_USAGE_HISTORY
WHERE cortex_sense_name = 'PROCUREMENT'
GROUP BY build_id
ORDER BY started;
```

In testing, the first build used about 0.4 to 0.5 AI credits and a rebuild about 0.05 to 0.15. The warehouse credits for `SENSE_ONTOLOGY_WH` are billed separately.

1. Open **`teardown.sql`** and select **Run all**. The script:
   - deletes every Cortex Sense context in `SENSE_ONTOLOGY_QS`
   - empties the Procurement and Logistics domains (representations, then relationships, then nodes) and deletes them. It deletes a domain only if its description carries this lab's `[sense-ontology-qs]` marker, and reports any other domain with those names as left in place.
   - switches to `ACCOUNTADMIN` and drops `SENSE_ONTOLOGY_QS` (including the semantic view and any agents), `SENSE_ONTOLOGY_WH`, `SENSE_ONTOLOGY_ROLE`, and the `GITHUB_SENSE_ONTOLOGY_LAB` API integration
2. In **Projects** » **Workspaces**, delete your lab workspace. Then delete the SQL file in **My Workspace** that you used for the API integration.

> **Note:** Run `teardown.sql` once. It drops `SENSE_ONTOLOGY_ROLE` at the end, so a second run stops at its first `USE ROLE` statement. That error means the cleanup already finished.

<!-- ------------------------ -->
## Conclusion and Resources

You started with two teams, 17 tables with cryptic names, and two numbers that each had a plausible look-alike. You calculated the metrics once in a semantic view. Cortex Sense read the tables, the semantic view and a glossary and proposed what the terms mean. You approved them, added the definition only Logistics knew, and recorded how the two relate. CoCo should have answered in plain English with the approved numbers, explained why, and told you when it was relying on its own judgment.

### What You Learned
- A semantic view calculates each metric the same way for every tool
- Cortex Sense discovers context from metadata, semantic views and documents, proposes Business Ontology terms from it, and gives an agent all of it in one lookup
- The `/context-builder` skill drives Cortex Sense and Business Ontology in plain English, and asks before every change
- Business Ontology records what terms officially mean, connects them, keeps different teams' definitions side by side as variants, and links each term to the data that computes it
- Nothing Cortex Sense proposes becomes an approved definition until a steward approves it, and every approval is recorded with the user, role and time
- Approved definitions take precedence, and where none exists, an agent can still find the data but has to use its own judgment

### Related Resources

Code:
- [Companion repo: sfguide-getting-started-with-cortex-sense-semantic-views-and-business-ontology](https://github.com/sfc-gh-JCHAEARLEY/sfguide-getting-started-with-cortex-sense-semantic-views-and-business-ontology)

Guides:
- [Getting Started with Business Ontology](https://www.snowflake.com/en/developers/guides/getting-started-with-business-ontology/)
- [Build a Business Ontology for a Bank, from Definitions to Agent](https://www.snowflake.com/en/developers/guides/build-a-business-ontology-for-a-bank/)

Documentation:
- [Business Ontology](https://docs.snowflake.com/en/LIMITEDACCESS/snowflake-horizon/business-ontology)
- [Horizon Context](https://docs.snowflake.com/en/user-guide/snowflake-horizon/horizon-context)
- [Semantic views](https://docs.snowflake.com/en/user-guide/views-semantic/overview)
- [Cortex Agents](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cortex-agents)
- [CoCo in Snowsight](https://docs.snowflake.com/en/user-guide/cortex-code/cortex-code-snowsight)
