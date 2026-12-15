author: Snowflake Developer Relations
id: reference-cells-and-variables-in-snowflake-notebooks
summary: The Reference Cells and Variables notebook in Snowflake showcases how to streamline data workflows by using variables and referencing cells in Python and SQL, within Snowflake.
categories: snowflake-site:taxonomy/solution-center/certification/certified-solution
environments: web
language: en
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
heroButtonOverrideLabel: View Notebook
heroButtonOverrideLink: https://www.snowflake.com/notebooks/?staticAppId=Reference_cells_and_variables

# Reference cells and variables in Snowflake Notebooks
<!-- ------------------------ -->
## Overview

The **Reference Cells and Variables notebook** in Snowflake showcases how to streamline data workflows by using variables and referencing cells in Python and SQL, within Snowflake. It highlights the ease of switching between Python and SQL, enabling users to build dynamic, parameter-driven notebooks without sacrificing flexibility or control. With just a few clicks, users can pass data between languages, reuse code, and create efficient, readable code. Designed for data analysts, engineers, and developers, this feature helps simplify complex data tasks while maximizing productivity in the Snowflake environment.

<!-- ------------------------ -->
## Code Example

### Reference cells and variables in Snowflake Notebooks

You can reference the results of previous cells in a cell in your notebook. This allows you to seamless switch between working in Python and SQL and reuse the results and variables.

#### Referencing SQL output in Python cells

We can access the SQL results directly in Python and convert the results to a Snowpark or pandas dataframe.

The cell reference is based on the cell name. Note that if you change the cell name, you will also need to update the subsequent cell reference accordingly.


#### Example 1: Access SQL results as Snowpark or Pandas Dataframes

```sql
-- assign Query Tag to Session. This helps with performance monitoring and troubleshooting
ALTER SESSION SET query_tag = '{"origin":"sf_sit-is","name":"notebook_demo_pack","version":{"major":1, "minor":0},"attributes":{"is_quickstart":0, "source":"sql", "vignette":"reference_cells"}}';

SELECT 'FRIDAY' as SNOWDAY, 0.2 as CHANCE_OF_SNOW
UNION ALL
SELECT 'SATURDAY',0.5
UNION ALL 
SELECT 'SUNDAY', 0.9;
```

```python
snowpark_df = cell4.to_df()
```

```python
pandas_df = cell4.to_pandas()
```

#### Referencing variables in SQL code

You can use the Jinja syntax `{{..}}` to reference Python variables within your SQL queries as follows.

#### Example 2: Using Python variable value in a SQL query

```sql
-- Create a dataset of countries
CREATE OR REPLACE TABLE countries (
    country_name VARCHAR(100)
);

INSERT INTO countries (country_name) VALUES
    ('USA'),('Canada'),('United Kingdom'),('Germany'),('France'),
    ('Australia'),('Japan'),('China'),('India'),('Brazil');
```

```python
c = "'USA'"
```

```sql
-- Filter to record where country is USA
SELECT * FROM countries WHERE COUNTRY_NAME = {{c}}
```

#### Example 3: Using Python dataframe in a SQL query

```sql
-- Create dataset with columns PRODUCT_ID, RATING, PRICE
SELECT CONCAT('SNOW-',UNIFORM(1000,9999, RANDOM())) AS PRODUCT_ID, 
       ABS(NORMAL(5, 3, RANDOM())) AS RATING, 
       ABS(NORMAL(750, 200::FLOAT, RANDOM())) AS PRICE
FROM TABLE(GENERATOR(ROWCOUNT => 100));
```

```sql
-- Filter to products where price is greater than 500
SELECT * FROM {{cell12}} where PRICE > 500
```

<!-- ------------------------ -->
## Get Started

- [view notebook](https://www.snowflake.com/notebooks/?staticAppId=Reference_cells_and_variables)
- [fork repo](https://github.com/Snowflake-Labs/snowflake-demo-notebooks/tree/main/Reference%20cells%20and%20variables)
