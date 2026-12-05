---
name: gaspatchio-model-building
description: Use when writing or modifying gaspatchio actuarial model code – enforces ActuarialFrame idioms, mandatory doc lookup, three-phase build pattern, and performance rules. Routes to reference files for detailed patterns.
allowed-tools: Bash(uv:*,gspio:*) Read Grep Glob
---

# Building Gaspatchio Models

## Overview

**The formula IS the code.** Gaspatchio models should read like actuarial formulas, not data plumbing.

This skill provides orientation and routing. Detailed patterns live in `references/` files — load them as needed.

## When to use this skill

Use it whenever you create, edit, or debug a `model_*.py` gaspatchio model. It can be used standalone: you do NOT need to have run model-discovery first. Combine with `gaspatchio-model-discovery` for new models and `gaspatchio-model-reconciliation` when matching a gold standard.

## Tutorial reference

Every concept in this skill has a worked example in the tutorial:
- Column arithmetic, when/then → Level 1 (`tutorial/level-1-hello-world/`)
- Table.lookup(), dimensions → Level 2 (`tutorial/level-2-assumptions/`)
- Full VA model with all sections → Level 3 base (`tutorial/level-3-mini-va/base/`)
- Data enrichment, BEF_DECR, **`accumulate()` for recursive calculations** → Level 4 (`tutorial/level-4-lifelib/`)
- Reconciliation gaps including `accumulate()` vs `cum_prod()` → Level 3 Step 06 (`tutorial/level-3-mini-va/steps/06-reconcile/`)
- Scenarios → Level 5 (`tutorial/level-5-scenarios/`)
- Multi-state (`StateGraph`, clock, select tables, DLR/ALR, the grid) → `gspio tutorial init disability-income`

Start from the level closest to your target and adapt: Level 3 base is an 11-section model with inline data, Steps 01-05 each add one feature, and Level 4 is the 860-line production model reconciled to 0.0000% against lifelib.

---

## MANDATORY: Look Up Before You Write

**This is a hard gate, not a suggestion.**

Before using ANY gaspatchio method you haven't verified in this session, run:

```bash
uv run gspio docs "<method or concept>"
```

Read the answer where it prints. Do not redirect `gspio docs` output to a file.

Before using actuarial terminology you're unsure about:

```bash
uv run gspio knowledge "<concept>" -T <tag>
```

Tags name a framework or line of business, not a topic: `ifrs17`, `ifrs`, `gaap`,
`solvency`, `capital`, `naic`, `reserve`, `life`, `health`, `property`, `general`.
Put the topic (CSM, mortality, lapse) in the query. A tag the index does not use
matches nothing, and the command says so and lists the tags that exist.

| Situation | Command |
|-----------|---------|
| About to use a method | `uv run gspio docs "prospective_value"` |
| Need an accessor's methods | `uv run gspio docs "projection accessor" -n 20` |
| Want code examples | `uv run gspio docs "cumulative_survival" -t code_example` |
| Need actuarial concept | `uv run gspio knowledge "CSM calculation" -T ifrs17` |
| Analyzing an assumption file | `uv run gspio describe assumptions/mortality.parquet` |

**Query tips:** Use descriptive phrases, not just method names. Short single-word queries return noise.

| Method | Bad Query (returns noise) | Good Query (finds the method) |
|--------|--------------------------|-------------------------------|
| `accumulate` | `gspio docs "accumulate"` | `gspio docs "accumulate linear recurrence state"` |
| `remaining_sum` | `gspio docs "remaining_sum"` | `gspio docs "remaining_sum backward cumulative"` |
| `previous_period` | `gspio docs "previous_period"` | `gspio docs "previous_period shift prior"` |
| `cum_prod` | `gspio docs "cum_prod"` | `gspio docs "cum_prod cumulative product survival"` |

If a query returns irrelevant results, add 2-3 descriptive words about what the method does.

**Do NOT guess method signatures. Do NOT assume you know how a method works. Look it up.**

**Missing a method?** If the calculation you need does not exist as a built-in method, do not implement it inline with raw Python. Invoke the `gaspatchio-extending` skill to create a proper accessor. This ensures the calculation is reusable, vectorized, and follows the framework's performance patterns.

---

## MANDATORY: Classify the Model Before Writing Code

**This is a hard gate, not a suggestion.**

After examining the source data or specification but BEFORE writing any model code, classify the model:

| Model Class | Key Signal | Gaspatchio Approach | Key Methods to Look Up |
|---|---|---|---|
| **Standard projection** | Per-policy, uniform timeline, decrement-driven (life, annuity, mortgage) | Three-phase pattern (Phase 1 setup → Phase 2 timeline → Phase 3 calculations). This is the default. | `af.projection.set`, `cumulative_survival`, `Table.lookup` |
| **Linear recurrence (closed-form)** | Values at time *t* depend on state at *t-1* via a *single* multiply-and-add — fund balances under deterministic returns, cumulative gains, term-life reserve accumulation — or on *t+1*, a reserve rolled back from the last period (`V[t] = v[t]·V[t+1] + cf[t]`). Charges DO NOT depend on the running balance. | Use `accumulate()` — pre-compute the multiply and add components as list columns, then walk the recurrence in one closed-form pass; `reverse=True` rolls it back from each policy's own last period. Faster + reads as a closed-form. | `accumulate`, `previous_period`, `cum_prod` |
| **Multi-state product** | Rates keyed on state or time in state — DI, LTC. | **`StateGraph`, not the rollforward**: states, moves, clocks, payments; answers from the doors ([references/multi-state.md](references/multi-state.md)). A hand-built Kolmogorov sheet matched cell by cell: per-state `accumulate()` (Pattern 6). | `StateGraph`, `clock`, `time_in`, `held_reserve`, `grid` |
| **State-machine rollforward** | Within-period charges depend on the running balance (COI on net amount at risk, IUL floor/cap, GMDB ratchet). The recurrence ISN'T expressible as a single multiply-and-add. | Use `af.projection.rollforward(states={…})` — a typed state-machine builder. Each `.add` / `.charge` / `.grow` / `.deduct_nar` / `.ratchet` declares a within-period step; `compile_rollforward` produces an inspectable, fingerprinted model. Several balances are fine (a GMDB ratchet reads the fund); probability moving between states is the row above. | `rollforward`, `RollforwardBuilder`, `compile_rollforward`, `CompiledRollforward.expr_for` |
| **Fund / portfolio aggregate** | Per-entity calculations → aggregate → fund-level outputs (NAV, P&L, balance sheet) | Phase 1-3 per-entity using AF, then `group_by` aggregation. Fund-level financials may use sequential operations IF there are cross-line dependencies. | `accumulate`, `group_by`, see [references/aggregate-patterns.md](references/aggregate-patterns.md) |
| **Cash flow waterfall** | Sequential allocation with priority rules (debt service, distributions) | `when/then/otherwise` chains for priority logic + `accumulate` for running balances | `when/then/otherwise`, `accumulate` |

**Also classify the run matrix.** If the source has variant runs — scenario tabs,
sensitivity columns, shock sets — that is a second classification, and it has failed
silently three conversions in a row when skipped:

- **Input-shaped** (same wiring, different assumptions — shocked mortality, stressed
  rates): use `with_scenarios` / `ScenarioRun` with shocked tables, and invoke
  `gaspatchio-model-scenarios` before writing any runner.
- **Wiring-divergent** (the variant tabs carry *different formulas* — hardcodes,
  re-pointed references, event years): scenario becomes a model-point **row axis**,
  divergence expressed as per-variant data columns and documented broadcast constants —
  never `when(scenario == ...)` control flow.

**Choosing between linear-recurrence and state-machine:**

> "Does the within-period charge depend on the running balance?" — Yes → rollforward. No → accumulate.
>
> "Is it probability moving between states, rather than a balance?" → `StateGraph` (a hand-built Kolmogorov sheet: per-state `accumulate`), never the rollforward.

A UL fund grown by an interest rate + reduced by an admin fee on the running balance is a state-machine. The same fund grown by an interest rate + reduced by a flat dollar fee is a linear recurrence. The dollar fee can be pre-computed as a list column; the AV-proportional fee can't.

**State your classification explicitly** before writing code. Example:

> "This is a **linear-recurrence / fund aggregate** model: per-investor projections with cumulative gains (→ accumulate), then fund-level P&L and balance sheet."
>
> "This is a **state-machine** model: UL with COI on net amount at risk + an admin fee that reduces the running balance (→ rollforward)."

**Then look up every method in the "Key Methods" column** using `uv run gspio docs "<method>"`.

If the model doesn't fit any class above, load [references/recursive-patterns.md](references/recursive-patterns.md) and [references/aggregate-patterns.md](references/aggregate-patterns.md) to check for applicable patterns before falling back to raw Python.

---

## Environment

Always use `uv run` for Python commands — the system Python does not have gaspatchio or polars installed:

```bash
uv run gspio run model.py data.parquet                                  # full run
uv run gspio run model.py data.parquet --policies 123                   # single policy, period by period
uv run gspio run model.py data.parquet --policies 123 -o /tmp/r.parquet  # save to parquet
uv run python3 -c "import polars as pl; ..."                            # inline scripts
```

**Agent workflow**: Always use `-o` to save model results as parquet. Read the parquet with `gspio describe --json` or inline Polars for validation. Do NOT parse stdout.

**Portfolio scale — decide by the deliverable.** A total, a per-period vector or a tail metric (BEL, CTE): `run --aggregate aggs.json -o totals.json`, which folds the book in batches and writes no per-policy file (`run_aggregated` in Python). Every policy needed: `-o results.parquet` (`run_to_parquet`). Without `-o`, `run` and `af.collect()` hold the whole result. Details: [references/running-at-scale.md](references/running-at-scale.md).

Model directories (e.g., `my-model/`) are NOT Python packages. To import a model file programmatically from a driver script, use `importlib.util.spec_from_file_location()`. Inside the model, import your own helper modules by name — `import my_helpers` or `from my_helpers import load_tables`, at the top of the model file — never by path: the audit record's `model.modules` lists only what import statements name, so a helper loaded through `importlib`, `runpy` or `exec` is not on the record, and `gspio audit verify --model` reports the modules as "could not be checked".

---

## Model Skeleton

```python
from gaspatchio import ActuarialFrame, when
from gaspatchio.assumptions import Table, TableBuilder
import polars as pl
import datetime

# Phase 1: Assumption loading (module-level or helper functions)
def load_assumptions():
    # Hand Table the file path: the audit file then records where the table was
    # read from, and `gspio audit verify --assumptions` can decide it against that file.
    mort = Table(name="mortality", source="assumptions/mortality.parquet",
                 dimensions={"age": "age"}, value="rate")
    return {"mortality": mort}

# Phase 2 & 3: Model entry point
def main(af: ActuarialFrame, params=None) -> ActuarialFrame:
    tables = load_assumptions()

    # --- PHASE 1: Setup (rename, join, derive per-policy attributes) ---
    af = af.rename({"Issue Age": "issue_age"})
    af = af.materialize()   # freeze the finished setup, keep the frame

    # --- PHASE 2: Projection timeline ---
    af = af.projection.set(
        valuation_date=datetime.date(2025, 1, 1),
        until="term_months",
        until_value="remaining_term_months",  # per-policy column (jagged timeline)
        frequency="monthly",
    )

    # --- PHASE 3: Calculations (lazy — NO .collect() from here) ---
    # Attained age varies by period, so the lookup returns one rate per period.
    af.attained_age = af.issue_age + af.month // 12
    # The table's rates are annual and the timeline is monthly: convert first.
    af.mort_rate_annual = tables["mortality"].lookup(age=af.attained_age)
    af.mort_rate = 1 - (1 - af.mort_rate_annual) ** (1 / 12)
    af.survival = af.mort_rate.projection.cumulative_survival()
    # `month` runs 0..n: n months of cover, then the maturity boundary. No
    # month of cover starts at maturity, so no claim is paid there.
    af.claims = (
        when(af.month < af.remaining_term_months)
        .then(af.sum_assured * af.mort_rate * af.survival)
        .otherwise(0.0)
    )
    # prospective_value discounts at a rate PER PERIOD: 3% a year, monthly.
    af.pv_claims = af.claims.projection.prospective_value(
        discount_rate=1.03 ** (1 / 12) - 1
    )

    return af

# Standalone execution — lets you run `python model.py` directly
if __name__ == "__main__":
    mp = pl.read_parquet("data/model_points.parquet")
    af = ActuarialFrame(mp)
    result = main(af).collect()
    print(result.select(["point_id", "pv_claims"]))
```

`af.materialize()` closes Phase 1 without losing the frame. Where the values genuinely have to leave it — a numpy generator, an enrichment routine that only speaks Polars — come back with `af = ActuarialFrame(values, continue_from=af)` rather than a bare `ActuarialFrame(values)`, and every column the trip did not touch keeps the calculation that made it.

Details: [references/model-phases.md](references/model-phases.md)

---

## Column Rules

- **Attribute notation for assignment**: `af.mortality_rate = ...` — concise, reads naturally on the left-hand side.
- **Bracket notation when reading inside framework calls**: `Table.lookup(age=af["age"])`, `curve.discount_factor(t=af["t"])`, `b["av"].grow(af["rate"])`. The bracket form is the canonical actuary-facing column reference and works at every **gaspatchio** call site — Table.lookup, Curve methods, the rollforward builder, and the accessors all accept `af["col"]` (ColumnProxy) directly via duck-typed `_to_expr()`. Attribute access (`af.age`) returns the same ColumnProxy and is equally valid, but the bracket form makes the column reference more visually distinct from method calls in the same expression.
- **The duck-typing stops at gaspatchio's boundary**: Polars free functions such as `pl.max_horizontal(af["a"], af["b"])` raise on a column proxy (gh#102). Clamp with `.clip()`; take an element-wise max or min of two columns with `when/then` — and mind its null contract, which is not Excel's: [references/conditionals-and-lists.md](references/conditionals-and-lists.md).
- **Bracket notation also required** for column names that aren't valid Python attribute names: `af["Policy Number"]`, `af["class"]`.
- **No underscore-prefixed names**: `af._flag` will raise an error — use `af.flag` instead.
- **snake_case** for calculated columns; raw input columns may need aliases first.

---

## Data enrichment patterns

When model points need parameters from assumption files, join them BEFORE creating the ActuarialFrame:

**Product parameter join:**
```python
mp = mp.join(product_params.select([...]), on=["product_id", "plan_id"], how="left")
```

**Space parameter cross-join:**
```python
gmxb = space_params.filter(pl.col("space") == "GMXB").select(["expense_acq", "expense_maint"])
mp = mp.join(gmxb, how="cross")     # each parameter arrives as a model-point column
```

Keep an assumption an owner changes (a rate, a loading) a model-point column or a one-row
`Table` read: pulled out with `.item()` into a formula it is a bare literal, naming no file
or row, that no `column=` shock can name. Any other fixed number may be a named
module-level constant; `source_sha` and the fingerprint pin it.

**Wide-to-long unpivot:**
```python
long = wide_df.unpivot(index="t", on=["FUND1", "FUND2"], variable_name="fund_index", value_name="return")
```

See Level 4 model.py lines 204-277 for the canonical example.

---

**Product-specific formulas** (one model, several products' formulas): select by a parameter column with `when/then`, never hardcode one — [references/model-phases.md](references/model-phases.md).

---

## Performance Rules (Non-Negotiable)

| Never | Why |
|-------|-----|
| `map_elements` | ~14x slower; defeats vectorization |
| `for row in ...` / Python loops over policies | Breaks performance entirely |
| `.collect()` during projection phase | Breaks lazy execution — only OK in Phase 1 setup |

---

## Gotcha Quick Reference

The mistakes real model-building sessions made most, one line each with the reference that explains it: [references/gotchas.md](references/gotchas.md). **Read it before writing the first calculation**, in its own tool call.

---

## Reference Files

Load these when working in the relevant area:

| Topic | File | When to Load |
|-------|------|-------------|
| **Build phases** | [references/model-phases.md](references/model-phases.md) | Setting up a model, projection timeline, calculation order |
| **Assumptions** | [references/assumptions.md](references/assumptions.md) | Loading tables, TableBuilder, MeltDimension, lookups |
| **Mortality tables** | [references/mortality-tables.md](references/mortality-tables.md) | `MortalityTable` — select/ultimate auto-clamp, age-basis, joint-life; when to use over `Table.lookup` |
| **Conditionals & lists** | [references/conditionals-and-lists.md](references/conditionals-and-lists.md) | `when/then/otherwise`, arithmetic masking, `.list.*` ops |
| **Timing & dates** | [references/timing-and-dates.md](references/timing-and-dates.md) | PV timing, YEARFRAC, proj_year vs year, BOP/EOP |
| **Curves & scheduling** | [references/curves-and-scheduling.md](references/curves-and-scheduling.md) | Term-structure discounting (`Curve`), `Schedule`/`Calendar`/`DayCount`, EIOPA/SII/IFRS 17 yield curves |
| **Scenarios** | [references/scenarios.md](references/scenarios.md) | Stress testing, ScenarioParams, term-structure discounting |
| **Gotchas** | [references/gotchas.md](references/gotchas.md) | Before the first calculation — the commonest mistakes, one line each |
| **Common mistakes** | [references/common-mistakes.md](references/common-mistakes.md) | Troubleshooting — full annotated list of real failures |
| **Recursive patterns** | [references/recursive-patterns.md](references/recursive-patterns.md) | Account value rollforward, cumulative gains, reserve rollforward, running balances |
| **Multi-state** | [references/multi-state.md](references/multi-state.md) | `StateGraph` idioms, DLR and ALR |
| **Aggregate patterns** | [references/aggregate-patterns.md](references/aggregate-patterns.md) | Fund models, per-entity → fund-level P&L, balance sheet, NAV |
| **Running at scale** | [references/running-at-scale.md](references/running-at-scale.md) | `run_aggregated` (fold to aggregates) and `run_to_parquet` (full output) — memory-bounded portfolio execution |

---

## PRE-WRITE GATE: Confirm AF Usage Before Writing Code

**Before writing any model code**, confirm:

1. **Per-entity calculations will use ActuarialFrame operations** (column assignments, `when/then`, accessor methods), NOT Python `for` loops over entities or time periods
2. **Sequential dependencies will use `accumulate()`** (or `StateGraph` for a multi-state product), NOT running state variables in a loop
3. **Aggregation will use `group_by().agg()`**, NOT iterating over groups

If you believe the model genuinely requires Python loops (this should be extremely rare), you MUST:
1. Search `uv run gspio docs` for an alternative (try: "accumulate", "group_by", "previous_period")
2. State explicitly WHY no gaspatchio API covers this case
3. Never loop over entities AND periods. Allowed: an unstable sheet step (references/recursive-patterns.md)

**Red flags that you're about to write anti-pattern code:**
- `for inv in df.iter_rows()` — use AF column operations instead
- `for t in range(n_months)` — use list columns + `accumulate` instead
- `running_total += value` — use `accumulate` or `.cum_sum()` instead
- `results.append({...})` building a list of dicts — use AF column assignments instead
- `dict(zip(col_a, col_b))` for lookups — use `Table.lookup()` or `.join()` instead

---

## Validate Incrementally

- Build in **sections**, not entire models at once.
- After each section: `uv run gspio run model.py data.parquet --policies 1 -o /tmp/result.parquet` and check output for a single policy.
- Only move on when the current section is clearly correct.
- **REQUIRED:** If reconciling against a reference (Excel, lifelib, vendor output), invoke `gaspatchio-model-reconciliation` **before writing any reconciliation code**. Do not write your own diff scripts.
- **REQUIRED:** If running scenarios (stress tests, sensitivities, shocks), invoke `gaspatchio-model-scenarios` **before writing a scenario runner**. Do not write scenarios.py from scratch.
- **Recommended:** When the model is complete, invoke `gaspatchio-model-review`. It is optional: a build that skips it has not failed.

## Red Flags — You Are Skipping a Required Skill

If you catch yourself thinking any of these, STOP:

| Thought | Reality |
|---------|---------|
| "I'll just write a quick reconciliation script" | The reconciliation skill has structured diagnostics. Invoke it. |
| "The model runs, so it's correct" | Running != correct. Check the completion gate below; model-review is recommended. |
| "I can check a few outputs manually" | Spot-checking misses systematic errors. Invoke model-reconciliation. |
| "I'll add scenarios later" | Scenario structure affects model design. Invoke model-scenarios now. |
| "The user didn't ask for reconciliation" | If there is a reference to match against, reconciliation is implied. |
| "I already know how to write a scenarios runner" | Your runner won't follow the two-script pattern or use shock composables. Invoke the skill. |
| "This model type doesn't fit gaspatchio's pattern" | Classify the model first. Recursive → accumulate. Multi-state → StateGraph. Aggregate → group_by. Check references. |
| "I'll just use a for loop, it's simpler" | Loops defeat vectorization. Look up accumulate, previous_period, when/then first. |
| "There are only N entities, loops won't be slow" | Correctness matters more than speed. AF patterns are also more readable and auditable. |

---

## Integration

**Called after:**
- `gaspatchio-model-discovery` — spec must exist before building
- `gaspatchio-quickstart` — for new users getting oriented

**REQUIRED next steps (invoke these, do not skip):**
- `gaspatchio-model-reconciliation` — when a reference model exists (Excel, lifelib, vendor)
- `gaspatchio-model-scenarios` — when stress tests, sensitivities, or what-if analysis is needed

**Recommended next step (optional):**
- `gaspatchio-model-review` — when the model is complete

**Use when needed:**
- `gaspatchio-extending` — when a needed calculation doesn't exist as a built-in method

---

## Post-build checklist (completion gate)

Before claiming the model is complete, verify ALL of these:
- [ ] No `map_elements` or `apply` calls anywhere in model code
- [ ] No Python for-loops over rows (no `for row in df.iter_rows()`)
- [ ] All sections have header comments (SECTION 1, SECTION 2, etc.)
- [ ] All `Table.lookup()` calls verified with `uv run gspio docs "Table.lookup"`
- [ ] Model runs without errors: `uv run gspio run model.py data.parquet --policies 1 -o /tmp/result.parquet`
- [ ] Key outputs have expected signs (claims positive, net_cf can be negative)
- [ ] All assumption Tables created with correct dimensions
- [ ] No bare literal assumptions: an owner-changed rate is a Table or model-point column

This checklist is the completion gate for this skill.
