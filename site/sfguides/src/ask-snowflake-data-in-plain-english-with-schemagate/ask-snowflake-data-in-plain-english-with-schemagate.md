author: Ashish Sinha
id: ask-snowflake-data-in-plain-english-with-schemagate
language: en
summary: Install the schemagate Native App, ask questions about your Snowflake data in plain English, check the SQL behind each answer, and limit a table to one group.
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/solution-center/certification/partner-solution, snowflake-site:taxonomy/product/analytics, snowflake-site:taxonomy/product/applications-and-collaboration, snowflake-site:taxonomy/snowflake-feature/native-apps, snowflake-site:taxonomy/snowflake-feature/cortex-llm-functions
environments: web
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
open in snowflake: https://app.snowflake.com/marketplace/listing/GZTYZH1R9OY

# Ask Snowflake Data in Plain English with the schemagate Native App
<!-- ------------------------ -->
## Overview

When an AI model writes SQL for you, two things decide whether you can use it at work: which tables it gets to see, and whether you can check what it did.

schemagate is a Snowflake Native App that handles both. For each question it picks the tables the question needs, and only from the tables that person may read. The AI model gets those tables' names, columns, keys and comments. It gets no stored data unless an admin allows it. Every query is one read-only `SELECT`, and the SQL is always shown next to the answer.

The app runs inside your Snowflake account, uses models through Snowflake Cortex, and makes no outside connections.

In this guide you connect the app to a small copy of Snowflake's sample data, ask it questions, read how it understood them, and limit one table to one group.

### Prerequisites

- Basic SQL, and running statements in a Snowsight SQL worksheet
- Familiarity with Snowflake roles and grants

### What You'll Learn

- How to give a Native App read access to one database
- How to ask questions and follow-up questions in plain English
- How to check an answer from its SQL and from the line that says how the question was read
- How to limit a table to a group, so other people's questions can't use it

### What You'll Need

- A [Snowflake account](https://signup.snowflake.com/?utm_source=snowflake-devrel&utm_medium=developer-guides&utm_cta=developer-guides) that can use Snowflake Cortex. A Snowflake trial account can't call the AI model, so use a paid account.
- The ACCOUNTADMIN role
- Access to `gemini-3.8-flash` or `claude-sonnet-4-5` in Cortex. The app tries the first and changes to the second by itself. If your region has neither, your account needs [cross-region inference](https://docs.snowflake.com/en/user-guide/snowflake-cortex/cross-region-inference).
- The `SNOWFLAKE_SAMPLE_DATA` database
- About 15 minutes

The app has a 15-day free trial. Snowflake bills your account for warehouse and Cortex usage. Our own test of this guide used about a third of a warehouse credit, plus the Cortex calls.

### What You'll Build

- A question-and-answer page over eight sales tables, where one table is open only to a `finance` group

<!-- ------------------------ -->
## Get the App

1. In Snowsight, open the [schemagate listing](https://app.snowflake.com/marketplace/listing/GZTYZH1R9OY), or search for schemagate in **Marketplace**.
2. Start the trial and choose a warehouse for the install.
3. Name the application `SCHEMAGATE_APP`. The SQL in this guide uses that name. If yours is different, `SHOW APPLICATIONS;` lists it.

The app asks for two things: `CREATE WAREHOUSE`, for its own extra-small warehouse that suspends after 60 seconds idle, and the `SNOWFLAKE.CORTEX_USER` database role, to write SQL with a Cortex model.

![The schemagate listing on Snowflake Marketplace](assets/listing.png)

<!-- ------------------------ -->
## Copy the Sample Data

Run this in a SQL worksheet as ACCOUNTADMIN. It copies eight small tables into a database of their own, so your questions never reach the very large tables in the sample database.

```sql
EXECUTE IMMEDIATE $$
BEGIN
  CREATE DATABASE SCHEMAGATE_GUIDE;
  CREATE SCHEMA SCHEMAGATE_GUIDE.SALES;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.REGION   AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.REGION;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.NATION   AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.NATION;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.CUSTOMER AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.CUSTOMER;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.ORDERS   AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.ORDERS;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.LINEITEM AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.LINEITEM;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.PART     AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.PART;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.SUPPLIER AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.SUPPLIER;
  CREATE TABLE SCHEMAGATE_GUIDE.SALES.PARTSUPP AS SELECT * FROM SNOWFLAKE_SAMPLE_DATA.TPCH_SF1.PARTSUPP;
  RETURN 'tables ready';
END;
$$;
```

The result is `tables ready`.

<!-- ------------------------ -->
## Connect Your Data

1. In Snowsight, open **Apps**, then `SCHEMAGATE_APP`. The first start can take up to a minute.
2. Under **Your database**, type `SCHEMAGATE_GUIDE` and press Enter.
3. The app writes one statement. Copy it, run it in a SQL worksheet as ACCOUNTADMIN, and go back to the app.

![The setup page with the database name filled in and the access statement below it](assets/connect_your_data.png)

The statement creates a database role, `SCHEMAGATE_READ`, that can only read this database, and grants it to the app. Leave the box about stored values unticked for now.

The page connects by itself within a few seconds. The panel on the left then says **You may read 8 of 8 tables and views**.

<!-- ------------------------ -->
## Ask Questions

Type this question:

> What was the total order value per year?

The answer has seven rows, from 1992 to 1998. The value for 1997 is 34,373,633,413.04. Below the table you see how long it took, how many AI calls it made and how many tokens it sent, and then the SQL that ran.

![Total order value per year, with the SQL that ran below the table](assets/order_value_per_year.png)

Now ask a follow-up:

> Only for customers in Germany

The app shows **Understood as: What was the total order value per year for customers in Germany?** The new query joins orders to customers and nations, and the value for 1997 is 1,345,237,270.95.

Open **How it got there** under an answer to see which tables the AI model was shown.

> NOTE: An AI model writes the SQL, so yours can look different from the pictures here.

<!-- ------------------------ -->
## Check How It Was Read

Some questions don't match the data exactly. Ask:

> How many employees do we have?

These tables have no list of employees. In our test the app counted the clerks on the orders, and said so: **I read this as: distinct clerks who have taken at least one order.**

![The answer 1000, with the line that says how the question was read](assets/how_it_was_read.png)

Read that line before you use the number. 1,000 clerks may not be what you mean by employees.

When nothing in the tables fits, the app says what is missing and doesn't answer with something else. Try:

> What was our payroll in 1997?

The app replies **Missing from your data: payroll.**

<!-- ------------------------ -->
## Limit a Table

Ask this first, while every table is open:

> Who are our top 5 customers by total order value?

You get five customers, with `Customer#000143500` first.

Now limit the customer table to a group called `finance`:

```sql
CALL SCHEMAGATE_APP.APP_PUBLIC.RESTRICT_TABLE('sales.customer', 'finance');
```

Reload the app page. The panel on the left says **You may read 7 of 8 tables and views**. Ask the same question again, and the app doesn't answer it:

![The same question, not answered because the customer table is limited](assets/not_answered.png)

The customer table was left out before the AI model was asked, so its name and columns were not in the prompt. A query that names the table is refused as well.

Add yourself to the group, reload the page, and ask once more:

```sql
CALL SCHEMAGATE_APP.APP_PUBLIC.ADD_MEMBER(CURRENT_USER(), 'finance');
```

The five customers are back. To see every group and limit, run:

```sql
CALL SCHEMAGATE_APP.APP_PUBLIC.SHOW_ACCESS();
```

> NOTE: These groups belong to the app. They are not Snowflake roles. They limit whole tables, not rows: use Snowflake row access policies for rows.

<!-- ------------------------ -->
## Let Other People In

Let a role open the app and ask questions. Replace `ANALYST` with one of your roles:

```sql
GRANT APPLICATION ROLE SCHEMAGATE_APP.APP_USER TO ROLE ANALYST;
```

On your own data, people ask for things like "open orders" while the table stores a code such as `O`. An admin can let the AI model see short lists of the values stored in category columns, so it filters with the stored value:

```sql
CALL SCHEMAGATE_APP.APP_PUBLIC.SET_DATA_ACCESS('VALUES');
```

Columns whose names look personal, such as names, emails and phone numbers, are not read for these lists. To turn it off and delete the lists, use `'NONE'`. The app's **SETTINGS** tab has the same choices.

<!-- ------------------------ -->
## Clean Up

Remove the sample tables:

```sql
DROP DATABASE SCHEMAGATE_GUIDE;
```

To remove the app as well, with its warehouse and everything it stored:

```sql
DROP APPLICATION SCHEMAGATE_APP CASCADE;
```

<!-- ------------------------ -->
## Conclusion And Resources

You connected a Native App to one database with read access only, asked questions in plain English, checked the SQL and the reading behind each answer, and limited a table to one group.

To try it on your own data, open the app's **SETTINGS** tab and give it one of your databases. AI-written SQL can be wrong, so check the query before you rely on a number.

### What You Learned

- How to give a Native App read access to one database
- How to ask questions and follow-up questions in plain English
- How to check an answer from its SQL and from the line that says how the question was read
- How to limit a table to a group

### Related Resources

- [schemagate on Snowflake Marketplace](https://app.snowflake.com/marketplace/listing/GZTYZH1R9OY)
- [schemagate for Snowflake: documentation](https://schemagate.app/snowflake)
- [The open-source schemagate library](https://github.com/ashishsinha1602/schemagate)
- [Snowflake Native App Framework](https://docs.snowflake.com/en/developer-guide/native-apps/native-apps-about)
- [TPC-H sample data](https://docs.snowflake.com/en/user-guide/sample-data-tpch)
