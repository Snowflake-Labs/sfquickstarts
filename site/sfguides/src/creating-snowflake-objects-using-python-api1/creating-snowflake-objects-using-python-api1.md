author: Snowflake Developer Relations
id: creating-snowflake-objects-using-python-api1
summary: The Snowflake Python API enables developers to manage Snowflake resource objects directly using Python, without relying on SQL or the Snowflake Connector.
categories: snowflake-site:taxonomy/solution-center/certification/certified-solution
environments: web
language: en
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
heroButtonOverrideLabel: View Notebook
heroButtonOverrideLink: https://www.snowflake.com/notebooks/?staticAppId=Creating_Snowflake_Object_using_Python_API

# Creating Snowflake Objects, using Python API
<!-- ------------------------ -->
## Overview

The Snowflake Python API enables developers to manage Snowflake resource objects directly using Python, without relying on SQL or the Snowflake Connector.  It supports creating and managing objects such as tables, schemas, warehouses, users and tasks using Python code. The API also allows interaction with Snowpark Container Services for more advanced use cases. It is designed for users familiar with Python and tools like Jupyter notebooks and  offers a streamlined way to build and automate workflows in Snowflake. This approach simplifies development and enhances productivity within a Python-native environment.

<!-- ------------------------ -->
## Code Example

### Getting Started with the Snowflake Python API

The Snowflake Python API allows you to manage Snowflake using Python. Using the API, you're able to create, delete, and modify tables, schemas, warehouses, tasks, and much more, in many cases without needing to write SQL or use the Snowflake Connector for Python. 

In this tutorial, we show how you can use the Snowflake API to create objects in Snowflake *completely in Python*. Not a single line of SQL required!

This tutorial is based on [this quickstart](https://quickstarts.snowflake.com/guide/getting-started-snowflake-python-api/index.html), which includes more in-depth overview of the Snowflake Python API and additional learning modules not covered in this notebook.

**Requirements:** Please add the `snowflake` package from the package picker on the top right. We will be using this packages in the notebook.

```python
from snowflake.snowpark import Session
from snowflake.core import Root
from snowflake.core.database import Database
from snowflake.core.schema import Schema
from snowflake.core.table import Table, TableColumn, PrimaryKey
from snowflake.core.warehouse import Warehouse
```

With notebooks, you can use the `get_active_session()` command to get a session object to work with. No need to specify any connection parameters!

```python
from snowflake.snowpark.context import get_active_session
session = get_active_session()
# Add a query tag to the session. This helps with troubleshooting and performance monitoring.
session.query_tag = {"origin":"sf_sit-is", 
                     "name":"notebook_demo_pack", 
                     "version":{"major":1, "minor":0},
                     "attributes":{"is_quickstart":1, "source":"notebook", "vignette":"python_api"}}
```

Then, we create a `Root` object to use the API’s types and methods.

```python
api_root = Root(session)
```

#### Create a database, schema, and table
Let's use our `api_root` object to create a database, schema, and table in your Snowflake account.

Create a database and schema by running the following cell in the notebook:

```python
database_ref = api_root.databases.create(Database(name="python_api_demo_database"), mode="orreplace")
```

```python
schema_ref = database_ref.schemas.create(Schema(name="demo_schema"), mode="orreplace")
```

By looking at the queries in your Query History, you can see that this is the corresponding SQL query: 
```sql
CREATE OR REPLACE SCHEMA PYTHON_API_DEMO_DATABASE.DEMO_SCHEMA;
```

Now let's create a demo table with two sample columns.

```python
table_ref = schema_ref.tables.create(
    Table(
        name="demo_table",
        columns=[
            TableColumn(name="c1", datatype="int", nullable=False),
            TableColumn(name="c2", datatype="string"),
        ],
    ),
    mode="orreplace",
)
```

SQL equivalent to the Python command above: 
```sql
CREATE OR REPLACE table PYTHON_API_DEMO_DATABASE.DEMO_SCHEMA.DEMO_TABLE  (C1 int not null ,C2 string );
```

#### Retrieve object data
Let's cover a couple of ways to retrieve metadata about an object in Snowflake. Run the following cell to look at the documentation for this method:

```python
demo_table = table_ref.fetch()
```

```python
demo_table.to_dict()
```

#### Programmatically update a table

Now let's append one additional column to this table declaratively. Then, we use this to update the table.

```python
demo_table.columns.append(TableColumn(name="c3", datatype="int", nullable=False, constraints=[PrimaryKey()]))
```

Now, we see that the C3 column has been added.

```python
demo_table.to_dict()
```

#### Create, suspend, and delete a warehouse

We can also create a small warehouse using the API.

```python
# create a warehouse collection
warehouses = api_root.warehouses
# create a Warehouse instance that used to store the property of a warehouse
warehouse_name = "WH_DEMO"
warehouse_demo = Warehouse(
    name=warehouse_name,
    warehouse_size="SMALL",
    auto_suspend=500,
)
# create a warehouse and retrive its reference
warehouse_ref = warehouses.create(warehouse_demo)
```

```python
# Fetch warehouse details.
warehouse = warehouse_ref.fetch()
warehouse.to_dict()
```

We can search through all the warehouses currently available.

```python
warehouse_list = warehouses.iter(like=warehouse_name)
result = next(warehouse_list)
result.to_dict()
```

We can change the size of the warehouse from `SMALL` to `LARGE`.

```python
# Update the warehouse. Change it's size to LARGE
warehouse_ref.create_or_update(Warehouse(
    name=warehouse_name,
    warehouse_size="LARGE",
    auto_suspend=500,
))
```

We can check the updated warehouse size:

```python
# Check the warehouse 
warehouse_ref.fetch().size
```

Finally, we can delete the warehouse once we are done using it.

```python
# Delete the warehouse
warehouse_ref.delete()
```

#### Conclusion

In this Quickstart, you learned the fundamentals for managing Snowflake objects using the Snowflake Python API. To learn more about the Snowflake Python, see 
[Snowflake Documentation](https://docs.snowflake.com/developer-guide/snowflake-python-api/snowflake-python-overview?_fsi=mOxvauSe&_fsi=mOxvauSe).

<!-- ------------------------ -->
## Get Started

- [view notebook](https://www.snowflake.com/notebooks/?staticAppId=Creating_Snowflake_Object_using_Python_API)
- [fork repo](https://github.com/Snowflake-Labs/snowflake-demo-notebooks/tree/main/Creating%20Snowflake%20Object%20using%20Python%20API)
