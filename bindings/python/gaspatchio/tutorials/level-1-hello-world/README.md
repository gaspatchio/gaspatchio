# Level 1: Hello World

The entry point for gaspatchio. Three term life insurance policies, no prior Python experience required.

Start with `model.py`. It's about 60 lines and introduces the four things you need to know before building any actuarial model in gaspatchio: ActuarialFrame, column arithmetic, `when/then/otherwise`, and `.collect()`.

## What it teaches

**The base model (`model.py`)** — scalar portfolio, no time dimension
- Creating an ActuarialFrame from a Python dict
- Assigning computed columns with `af.column_name = expression`
- Element-wise arithmetic across all policies at once
- `when(condition).then(value).otherwise(value)` — gaspatchio's `IF()`
- `.collect()` to materialise the lazy frame as a Polars DataFrame

**steps/01-projections/** — add time dimension
- `af.projection.set()` — declare the projection time axis on the frame
- `af.projection.period_dates()` — materialise the per-period date vector as a list column
- How scalar columns combine with list-valued projection accessors to produce list columns
- Month index derivation from projection dates

**steps/02-survival/** — add policy counts over time
- Actuarially correct annual-to-monthly rate conversion
- Combined decrement (death and lapse together)
- `.projection.cumulative_survival()` — fraction of policies in force at each period
- Broadcasting a scalar to a list column

**steps/03-time-shifting/** — add per-period cashflows
- `.projection.previous_period(fill_value)` — look back one period
- Death/lapse ordering (UDD assumption)
- Per-period death claims and net cashflow
- `.list.sum()` to aggregate over the projection

## How to run

Run these from the folder `uv run gspio tutorial init level-1` made. In a checkout of
the repository the level is `tutorial/level-1-hello-world/`, and the base model is one folder
down, in `base/`.

```bash
# Base model — scalar results, no projections
uv run python model.py

# Step 01 — adds list columns (one element per month)
uv run python steps/01-projections/model.py

# Step 02 — adds policies in force
uv run python steps/02-survival/model.py

# Step 03 — adds per-period cashflows and net cashflow
uv run python steps/03-time-shifting/model.py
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

## What to look for in the output

**Base model:** three rows, all scalar columns. POL001 is loss-making (high mortality for its premium), POL002 and POL003 are profitable. The `is_profitable` column shows "Yes"/"No" — this is `when/then/otherwise` at work.

**Step 01:** `month` is a list column — 13 elements, one per month boundary: twelve months have thirteen (0 through 12). `expected_claims_monthly` and `net_premium_monthly` are still scalar because they derive only from scalar inputs. They would broadcast automatically in list arithmetic.

**Step 02:** `pols_if` is a list starting at 1.0 and declining as policies exit by death or lapse. `pols_start` is the same list with zero at the closing boundary, where no month starts. `total_premium` and `total_claims` are the undiscounted sums over 12 months.

**Step 03:** `net_cf` is a list — premiums sit where a month starts, claims where it ends. `total_net_cf` is the undiscounted total over the projection. POL001 is loss-making (sum assured large relative to premium); POL002 and POL003 are profitable.

## Next steps

**Steps 01-03** in this level each add one feature. Work through them in order.

**Level 2** replaces the hardcoded `mortality_rate` column with a `Table` lookup — the same projection as Step 03 but with real actuarial assumption tables.

**Level 3** is a complete variable annuity model with investment returns, account values, guarantees, and discounting. The docstring in its `model.py` explains every gaspatchio concept in detail.
