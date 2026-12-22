# Level 5: Scenarios

Level 4's reconciled variable annuity, run under scenarios. The model is the
same one throughout; each step declares a set of scenarios and compares the
results against BASE.

| Folder | Name | What it shows |
|---|---|---|
| `run_scenarios.py` | Interest rate scenarios | BASE, UP and DOWN risk-free curves as one `ScenarioRun` plan |
| `steps/01-parameter-shocks` | Parameter shocks | Shocks that each name one table, ranked by their effect |
| `steps/02-conditional-shocks` | Conditional shocks | Shocks limited by product, age or time |
| `steps/03-sensitivity` | Sensitivity | One driver swept over a range, then two together |
| `steps/04-scenario-comparison` | Scenario comparison | Named regulatory scenarios and a stress test report |
| `steps/05-stochastic` | Stochastic | Seeded random scenarios, with quantiles and CTE |

## How to run

Run these from the folder `uv run gspio tutorial init level-5` made. In a checkout of
the repository the level is `tutorial/level-5-scenarios/`, and the base model is one folder
down, in `base/`.

```bash
uv run python model.py
uv run python run_scenarios.py
uv run python steps/01-parameter-shocks/run_scenarios.py
uv run python steps/02-conditional-shocks/run_scenarios.py
uv run python steps/03-sensitivity/run_scenarios.py
uv run python steps/04-scenario-comparison/run_scenarios.py
uv run python steps/05-stochastic/run_scenarios.py
```

## Export the audit file

```bash
uv run gspio audit export model.py model_points.parquet -o model.audit.json --html model.html
```

Add `--scenarios run_scenarios.py` to carry the interest rate scenarios in it.
