# Level 3: Mini Variable Annuity

A complete variable annuity projection in one file: monthly timeline, mortality,
lapse, account value, policy counts, claims, premiums, expenses and discounting.
The base model holds its policies and rates inline; each step then changes one
section of it.

Start with the docstring at the top of `model.py`, which explains every
gaspatchio concept the model uses, then read the model section by section and
run it.

## Steps

| Step | Name | What it adds |
|---|---|---|
| `01-from-files` | From Files | Model points and rates read from parquet files |
| `02-select-mort` | Select Mortality | Select and ultimate mortality, a lookup on several keys, mortality scalars |
| `03-guarantees` | Guarantees | GMDB and GMAB guarantees, surrender charges |
| `04-dynamic-lapse` | Dynamic Lapse | Lapse rates that respond to how far the guarantee is in the money |
| `05-rate-curves` | Rate Curves | Discounting on a risk-free rate curve |
| `06-reconcile` | Reconcile | Four gaps found and fixed by reconciling against lifelib |
| `07-rollforward` | Rollforward | The base model's account value written as a rollforward |

Steps 01 to 06 each start from the one before and have a README of their own.
Step 07 goes back to the base model.

## How to run

Run these from the folder `uv run gspio tutorial init level-3` made. In a checkout of
the repository the level is `tutorial/level-3-mini-va/`, and the base model is one folder
down, in `base/`.

```bash
uv run python model.py
uv run python steps/01-from-files/model.py
uv run python steps/02-select-mort/model.py
uv run python steps/03-guarantees/model.py
uv run python steps/04-dynamic-lapse/model.py
uv run python steps/05-rate-curves/model.py
uv run python steps/06-reconcile/reconcile.py --model gaps
uv run python steps/06-reconcile/reconcile.py --model fixed
uv run python steps/07-rollforward/model.py
```

Step 06 with `--model gaps` is meant to report a failed reconciliation: finding
the four gaps is the exercise.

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

## Next steps

**Level 4** is the production version of this model, reconciled against
lifelib's IntegratedLife: `uv run gspio tutorial init level-4`.
