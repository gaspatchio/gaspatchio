# Level 2: Assumptions

This level teaches assumption table lookups — the core mechanism for separating
business assumptions from model logic in gaspatchio.

## What you'll learn

| Step | Concept |
|------|---------|
| Base | Single-dimension `Table`, `.lookup()` by age |
| Step 01 | Multi-dimension lookup (age × sex) |
| Step 02 | Load model points and tables from parquet files |
| Step 03 | Second `Table` for lapse rates, combined decrements |
| Step 04 | `when/then/otherwise` on list columns, maturity zeroing |

## The `Table` class

```python
from gaspatchio.assumptions import Table

mort_table = Table(
    name="mortality",
    source=mort_data,  # polars DataFrame or Path to parquet
    dimensions={"age": "age"},  # {dimension_name: column_name_in_source}
    value="qx",  # column to return on lookup
)

af.qx_annual = mort_table.lookup(age=af.attained_age)
```

`Table.lookup()` performs an exact-match join between the table and your
projection. For each (policy, month) cell, it finds the row in `source` where
all dimension columns match the provided arguments and returns the value column.

## Prerequisites

- Level 1 base: ActuarialFrame, column arithmetic, when/then/otherwise
- Level 1 Step 03: time-shifting with `.projection.previous_period()`

## How to run each step

Run these from the folder `uv run gspio tutorial init level-2` made. In a checkout of
the repository the level is `tutorial/level-2-assumptions/`, and the base model is one folder
down, in `base/`.

```bash
uv run python model.py
uv run python steps/01-multi-dimension/model.py
uv run python steps/02-from-files/model.py
uv run python steps/03-lapse/model.py
uv run python steps/04-conditionals/model.py
```

### Export the audit file

`model_points.parquet` holds the policies `model.py` lists in `MODEL_POINTS`, as
the file `gspio` reads. With it you can run the model from the command line and
write its audit file: every column, the formula behind it, and one policy's
values.

```bash
uv run gspio run model.py model_points.parquet -o results.parquet
uv run gspio audit export model.py model_points.parquet -o model.audit.json --html model.html
```

Open `model.html` in a browser to read the model without Python. The audit file
carries the first policy's values unless you add `--policies all`.
