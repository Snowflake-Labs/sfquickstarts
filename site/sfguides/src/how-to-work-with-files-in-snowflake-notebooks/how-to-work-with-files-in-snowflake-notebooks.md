author: Snowflake Developer Relations
id: how-to-work-with-files-in-snowflake-notebooks
summary: Snowflake simplifies working with both permanent and temporary files for seamless data management. Users can upload, download, preview, and query files directly within the platform, supporting a range of data formats.
categories: snowflake-site:taxonomy/solution-center/certification/certified-solution
environments: web
language: en
status: Published
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
heroButtonOverrideLabel: View Notebook
heroButtonOverrideLink: https://www.snowflake.com/notebooks/?staticAppId=Working_with_Files

# How to work with files in Snowflake Notebooks
<!-- ------------------------ -->
## Overview

Snowflake simplifies working with both permanent and temporary files for seamless data management. Users can upload, download, preview, and query files directly within the platform, supporting a range of data formats. Built-in support for SQL and Python streamline data ingestion and transformation.  This functionality is ideal for data engineers, analysts, and developers looking to simplify data ingestion and transformation in the Snowflake Data Cloud.

<!-- ------------------------ -->
## Code Example

### How to work with files in Snowflake Notebooks 🗄️

In this example, we will show you how you can work with files in notebooks and how to save them permanently to a stage.

#### Working with Temporary Files

Any files you write from the notebook are temporarily stored in the local stage associated with your notebook.

**Note that you will no longer have access to these files as soon as you exit out of the notebook session.**

Let's take a look at an example of how this works by creating a simple file.

```python
import os
os.mkdir("myfolder/")
os.chdir("myfolder/")
```

```python
with open("myfile.txt",'w') as f:
    f.write("abc")
f.close()
```

Taking a look at what's the files on my stage. Note that `notebook_app.ipynb` and `environment.yml` are files automatically created as part of Snowflake notebook. You can see the new file we created `myfile.txt`.

```python
import os
os.listdir()
```

Now let's disconnect the notebook from the session. You can do this by closing/refreshing the browser page or clicking on the `Active` button on the top right corner and press `End session`.

Now if you rerun the notebook starting from this cell, the file you created during your previous notebook session `myfile.txt` will be lost.

```python
import os
os.listdir()
```

#### Working with Permanent Files

What if you want to save the file to a permanent location that you can access again when you come back to the session? For example, you may trained a model and want to save your model for use later, or you may want to store the results of your analysis. Since files created during the notebook session is temporary by default, we show you how you can do save files permanently by moving your files to a permanent Snowflake stage.

First, let's create a stage called `PERMANENT_STAGE`:

```sql
CREATE OR REPLACE STAGE PERMANENT_STAGE;
```

Now let's write `myfile.txt` to the temporary local stage again

```python
with open("myfile.txt",'w') as f:
    f.write("abc")
f.close()
```

Now let's use Snowpark to upload the local file we created to the stage location. In Notebooks, we can use `get_active_session` method to get the [session](https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/api/snowflake.snowpark.Session#snowflake.snowpark.Session) context variable to work with Snowpark as follows:

```python
from snowflake.snowpark.context import get_active_session
session = get_active_session()
```

Let's use the [session.file.put](https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/api/snowflake.snowpark.FileOperation.put) command in Snowpark to move `myfile.txt` to the stage location `@PERMANENT_STAGE`

```python
put_result = session.file.put("myfile.txt","@PERMANENT_STAGE", auto_compress= False)
put_result[0].status
```

The file has now been uploaded to the permanent stage.

```sql
LS @PERMANENT_STAGE;
```

Now if you disconnect the notebook session, you will see that the file still persist in the permanent stage.

```sql
LS @PERMANENT_STAGE;
```

```python
from snowflake.snowpark.context import get_active_session
session = get_active_session()

f = session.file.get_stream("@PERMANENT_STAGE/myfile.txt")
print(f.readline())
f.close()
```

Alternatively, if you prefer to download the file locally first before reading it, you can using the [session.file.get](https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/api/snowflake.snowpark.FileOperation.get) command:

```python
# Download the file from stage to current local path
get_status = session.file.get("@PERMANENT_STAGE/myfile.txt","./")
get_status[0].status
```

```python
import os
os.listdir()
```

```python
# Open the file locally
with open("myfile.txt",'r') as f:
    print(f.readline())
f.close()
```

#### Bonus: Working with data files from stage

Stage is common location for storing data file before it is loaded into Snowflake. In the previous section, we saw how you can read and write a generic file to a Snowflake stage. Here, we show a few common examples of how you can work with tabular data files stored in stage.

```python
from snowflake.snowpark.context import get_active_session
session = get_active_session()
```

We have an example dataset recording the amount of snowfall at different ski resort locations across different days.

```python
# Create a Snowpark DataFrame with sample data
df = session.create_dataframe([[1, 'Big Bear', 8],[2, 'Big Bear', 10],[3, 'Big Bear', 5],
                               [1, 'Tahoe', 3],[2, 'Tahoe', 20],[3, 'Tahoe', 13]], 
                              schema=["DAY", "LOCATION", "SNOWFALL"])
df
```

This is how we can write a Snowpark dataframe to a CSV file on stage:

```python
df.write.copy_into_location("@PERMANENT_STAGE/snowfall.csv",file_format_type="csv",header=True)
```

To access the file on stage, read a CSV file from stage location back to a Snowpark dataframe:

```python
df = session.read.options({"infer_schema":True}).csv('@PERMANENT_STAGE/snowfall.csv')
```

To learn more about how you can work with data files in notebooks, check out our tutorial on how to [work with CSV files from an external S3 stage](https://github.com/Snowflake-Labs/snowflake-demo-notebooks/blob/main/Load%20CSV%20from%20S3/Load%20CSV%20from%20S3.ipynb) and [load data from a public endpoint to a Snowflake table](https://github.com/Snowflake-Labs/snowflake-demo-notebooks/blob/main/Ingest%20Public%20JSON/Ingest%20Public%20JSON.ipynb).

```sql
-- Teardown stage created as part of this tutorial
DROP STAGE PERMANENT_STAGE;
```

#### Conclusion

In this tutorial, we showed how you can upload local files from your notebook to a permanent Snowflake stage to persist results across notebook sessions. We used Snowpark's file operation commands (e.g., [file.get](https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/api/snowflake.snowpark.FileOperation.get), [file.put](https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/api/snowflake.snowpark.FileOperation.put)) to move files between your local file path and the stage location. You can learn more about working with files with Snowpark [here](https://docs.snowflake.com/en/developer-guide/snowpark/reference/python/latest/io).

<!-- ------------------------ -->
## Get Started

- [view notebook](https://www.snowflake.com/notebooks/?staticAppId=Working_with_Files)
- [fork repo](https://github.com/Snowflake-Labs/snowflake-demo-notebooks/tree/main/Working%20with%20Files)
