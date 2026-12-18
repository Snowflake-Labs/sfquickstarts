---
author: Akhil Ramasagaram
id: explain-graph-ml-predictions-with-nvidia-kumo-engine
summary: Read why a Kumo.Engine model made a prediction, from column gradients, value cohorts, and one customer's sampled neighborhood
categories: snowflake-site:taxonomy/solution-center/certification/quickstart, snowflake-site:taxonomy/product/ai, snowflake-site:taxonomy/snowflake-feature/snowpark-container-services, snowflake-site:taxonomy/snowflake-feature/model-development
environments: web
language: en
status: Hidden
feedback link: https://github.com/Snowflake-Labs/sfguides/issues
---

# Explain Graph ML Predictions with NVIDIA Kumo.Engine

## Overview

[Getting Started with NVIDIA Kumo Graph Neural Networks in Snowflake](https://www.snowflake.com/en/developers/guides/getting-started-with-nvidia-kumo-graph-neural-networks-in-snowflake/) trains a graph neural network on relational tables and writes a 30-day reorder prediction for every active customer. A prediction on its own is a number. This guide reads the explanation that Kumo.Engine writes alongside it, so you can say which columns the model responds to, which values of those columns move the prediction, and which of one customer's own records formed the context for their score.

That explanation is a feature of Kumo.Engine. It is the reason to run the model there rather than exporting a feature table and scoring it with a library that explains a flat row. There is no feature row here. The model reads the customer's orders, order lines, and products directly, and the explanation points back at those records.

### What You'll Learn

- Where the explanation is written during a fit, and how to keep it when the job ends
- How to read the gradient ranking, and why the column at the top is not always the one you want
- How to read a column cohort, where the average prediction changes with the value of one column
- How to turn explanations on for a prediction batch, and read one customer's sampled neighborhood
- What the explanation does not cover, and what to hand an agent so it can answer a question about one customer

### What You'll Build

- A fit that keeps its training explanations
- A scored batch with explanations requested for the customers you want to review
- A short answer, grounded in those artifacts, to a question about one customer

### Prerequisites

- The getting-started guide completed through the prediction step, or the same graph, query, and trainer already built. This guide uses that model and does not rebuild it.
- Kumo.Engine 1.2.0 or later. Explanations are produced for classification and regression, and for link prediction with a narrower set of artifacts. The table at the end lists which.
- The same writable schema and stage the getting-started guide uses.

## What one fit explains

A fit writes explanations for its test split unless you set `trainer.model_plan.training_job.disable_explain`. You do not turn them on. The fit already does it. The result is three views of the same test examples.

| View | What it answers | What the number is |
| --- | --- | --- |
| Gradient ranking | Which columns does the model respond to across the test set? | The share of absolute gradient on the positive-class logit, so the scores sum to one. |
| Column cohorts | How does the average prediction change across the values of one column? | The average predicted probability in each bin or category. |
| Sampled subgraph | Which of this customer's records reached the model? | The rows sampled for that example, with a score per feature scaled to the largest one in that example. |

These describe the model's behavior on the examples it was tested on. They are not a reason a customer will or will not reorder, and they do not say what would happen if you changed a value. A customer scored later, on fresh data, is not in this set. Their explanation is a second step.

## Keep the explanations

The explanation files live in the job's scratch directory, under `result.explanations.run_root`. That directory is gone when the job ends. Copy it out before the job returns, the same way you copy the model.

```python
import shutil

result = trainer.fit(training_table, snapshot=snapshot)

archive = "/tmp/kumo/train_explanations.tar.gz"
shutil.make_archive(archive.removesuffix(".tar.gz"), "gztar", result.explanations.run_root)
with connector.source_backend._session(connector) as sp:
    sp.file.put(
        archive, "@NVIDIA.STARTERGUIDES.KUMO_SCORE/explanations/",
        auto_compress=False, overwrite=True,
    )
```

The run root keeps its own layout, and the readers below depend on it. Archive the directory rather than pulling files out of it. `result.explanations.availability` tells you which of the three views were produced and which failed, so a successful fit does not imply a complete explanation. Check it before you rely on a view that is not there.

Read the ranking and the cohorts straight from the result, while the job still has it.

```python
scores = result.explanations.gradient_scores().to_pandas()
scores.head(10)
```

On the AdventureWorks reorder model, the top of that ranking looks like this.

| Table | Column | Score |
| --- | --- | --- |
| SalesOrderDetail | ModifiedDate | 0.170 |
| Customer | ModifiedDate | 0.155 |
| SalesOrderHeader | DueDate | 0.068 |
| SalesOrderHeader | ShipDate | 0.067 |
| SalesOrderHeader | OrderDate | 0.066 |
| SalesOrderHeader | ModifiedDate | 0.062 |
| Customer | TerritoryID | 0.051 |
| SalesOrderDetail | OrderQty | 0.048 |

The largest score is `SalesOrderDetail.ModifiedDate`. In this dataset that column is not when the customer did anything. Every customer row carries the same `ModifiedDate`, `2025-09-11 11:15:07`, which is when the rows were loaded. The model responds to it because it is present, and the ranking is telling you about the data rather than about reordering. Drop `ModifiedDate` from the tables that have it, refit, and read the ranking again. The order's `OrderDate`, `DueDate`, and `ShipDate` are real dates, and they belong. The ranking is the check that tells you which columns to drop before you show the model to anyone.

## Read a cohort

A gradient score says a column matters. It does not say in which direction. The cohort does. List the columns that have cohorts, then take one.

```python
result.explanations.cohort_keys()
key = ("SalesOrderHeader", 1, "COUNT(*)")
result.explanations.cohort(key)
```

The key is the table, the hop from the customer, and the column. `COUNT(*)` is the number of rows at that hop, so hop 1 is how many orders the customer has. The bins and the average predicted probability of reordering in each, from the scored batch's explanation sample, are below.

| Orders in the customer's history | Share of customers | Average predicted reorder probability |
| --- | --- | --- |
| 1 to 2 | 0.745 | 0.024 |
| 2 to 3 | 0.105 | 0.112 |
| 3 to 4 | 0.075 | 0.266 |
| 4 or more | 0.075 | 0.485 |

A customer with four or more orders is predicted to reorder at 0.485. A customer with one or two is predicted at 0.024. That is the model agreeing with the obvious reading of the data, which is what you want to see before you trust it on a less obvious column. The less obvious one is `CreditCardID`. Five cards, 9006, 11334, 10087, 18642, and 13889, average between 0.80 and 0.87, and the remaining 95 percent of rows average 0.06. Each of those cards belongs to a single customer who placed between 16 and 28 orders, so the cohort is the order count showing up again under another name. Check a cohort like that against the source data before you treat the card as a reason of its own.

Both numbers are averages over the customers in the explanation sample, and a cohort at hop 1 is counted over orders rather than over distinct customers. Read the population share before you generalize from a bin.

## Explain the customers you just scored

The training explanation covers the test split. A customer you score tomorrow is not in it, and the fit's explanation does not transfer to them. Ask for explanations on the prediction itself.

```python
from kumo.engine.explain import PredictionExplanationOptions

prediction = trainer.predict(
    snapshot=snapshot,
    prediction_time=datetime(2025, 6, 30),
    binary_classification_threshold=0.5,
    explanations=PredictionExplanationOptions(cohort_rows=200, sample_rows=50),
    output_config=kumo.PredictionOutputConfig(
        connector=connector,
        path="@NVIDIA.STARTERGUIDES.KUMO_SCORE/explained_scores",
    ),
)
```

`explanations=True` turns both on with their defaults. Passing `PredictionExplanationOptions` sets the two budgets separately. `cohort_rows` is how many rows the cohort charts are built from, and `sample_rows` is how many individual neighborhoods are kept. Neither changes which customers get scored, and raising them only adds explanation work. Copy `prediction.explanations.run_root` to the stage the same way as the fit's, because it is removed when the job ends.

Read one kept neighborhood.

```python
samples = prediction.explanations.samples()
reference = next(item for item in samples if item.available)
subgraph = prediction.explanations.sample(reference.artifact_id)
```

`artifact_id` is a collector record, not a customer key. The reference carries the original customer identifier when it was recorded, which is how you find the customer you were asked about. The subgraph is the rows the model sampled for that customer and a score on each feature, scaled so the largest feature in that one customer's graph is 1. A score of 1 for two different customers does not mean the same thing.

On the scored batch, customer `AW00011711` is predicted to reorder at 0.841 and customer `AW00025375` at 0.005. The kept neighborhood for the first is 49 nodes: the customer, 18 orders, and 30 order lines. For the second it is three nodes: the customer, one order, and one line. The source data says the same thing plainly. The first customer placed 27 orders in the year before the prediction date, the last one three days before it. The second placed one order, a week before it. The neighborhood is the explanation you can stand behind, because anyone can count the rows.

## What the explanation will not say

The explanation answers which columns, which values, and which of this customer's records. It does not answer a question about one item in a list of recommendations. A link-prediction model, such as the next product a customer buys, returns gradient scores and sampled subgraphs and does not return column cohorts. The sampled neighborhood explains the customer's list as a whole. The same neighborhood, and the same feature scores, accompany every product in that list, so you cannot say this customer is shown one product because of one earlier purchase. [NVIDIA's explanation of a product recommendation](https://docs.nvidia.com/sdgm/kumo-engine/resources/explainability/explain-a-product-recommendation) reaches the same conclusion from a controlled experiment.

A per-item explanation is not in Kumo.Engine 1.2.0. It is on the roadmap for the first quarter of 2027, and it will land in Kumo.Engine rather than in Kumo SaaS.

The scores are also not signed contributions. A gradient ranking sums to one across columns, and a local feature score is scaled to the largest in that example. Neither tells you that a column pushed the prediction up or down, and neither is comparable to a SHAP value from a model that takes one feature row per customer. There is no such row here.

| Task | Gradient ranking | Column cohorts | Sampled subgraph |
| --- | --- | --- | --- |
| Classification and regression | Yes | Yes | Yes |
| Link prediction | Yes, except two-tower models | No | Yes |
| Forecasting | Yes | No | No |

## Ask CoCo about one customer

The artifacts above are what an agent needs to answer a question about one customer, and it will not produce them itself. CoCo connected to this account can read the stage, the predictions table, and the source tables. It cannot read the explanation unless you put the explanation where it can see it, which is what the copy to the stage does.

Ask it a question that names the customer and the prediction, and point it at the kept neighborhood.

> Customer `AW00011711` is predicted to reorder in the 30 days after 2025-06-30 with probability 0.841, and customer `AW00025375` at 0.005. Using the sampled neighborhoods in `@NVIDIA.STARTERGUIDES.KUMO_SCORE/explanations` and the order history in `SalesOrderHeader`, explain why the model treats them differently. Use only the orders placed before 2025-06-30. Do not use `ModifiedDate`.

The constraint at the end matters. Left on its own, an agent ranks `ModifiedDate` first, because the model did, and reports it as a reason. Telling it to exclude that column makes the answer match the one you would defend. The answer it returns should come back to the order counts and the dates, and it should say which customer it cannot explain well. A customer with a single order has almost no neighborhood to point at, and that is a finding, not a failure of the answer.

## Conclusion And Resources

You kept the explanations a fit already writes, read the gradient ranking and found a column to drop, read a cohort that shows the reorder probability rising with the number of past orders, and kept the sampled neighborhood for the customers you scored. The prediction and the reason for it come from the same run.

### What You Learned

- A fit writes explanations for its test split unless `disable_explain` is set, and the files are deleted with the job unless you copy `run_root` out
- The gradient ranking sums to one and flags the columns the model responds to, including columns that should not be there
- A cohort shows the average prediction per value of one column, and the population share tells you how much of the sample that value covers
- A prediction explains a customer only when you request it, and the sampled neighborhood is the part you can show someone
- A recommendation's explanation covers the customer's list, not one item in it

### Resources

- [Getting Started with NVIDIA Kumo Graph Neural Networks in Snowflake](https://www.snowflake.com/en/developers/guides/getting-started-with-nvidia-kumo-graph-neural-networks-in-snowflake/)
- [Kumo.Engine explainability overview](https://docs.nvidia.com/sdgm/kumo-engine/resources/explainability/overview)
- [Inspect model explanations](https://docs.nvidia.com/sdgm/kumo-engine/user-code-guide/train-a-model/model-explainability)
- [Explanation of a product recommendation](https://docs.nvidia.com/sdgm/kumo-engine/resources/explainability/explain-a-product-recommendation)
- [Gradients and local subgraphs](https://docs.nvidia.com/sdgm/kumo-engine/resources/explainability/gradients-and-local-subgraphs)
- [kumo-engine on PyPI](https://pypi.org/project/kumo-engine/)
