# Diagnosing a NO

You are here because `gspio grade` answered `NO`. Everything in this file helps you find
**why**. Nothing in it decides whether the model reconciles: only the grade does. When you
think you have the fix, re-grade.

## From a finding to a cause

1. Open `grade.json`. Take the first finding with `"decides": true`. Its `where` names the
   variable, and the policy and period of the largest difference.
2. Read `values`: the values that do not match, largest share first, each with `policy`,
   `variable`, `period`, `expected`, `model` and `class` (`over` or `within`). Look at the
   pattern, not only the largest:
   - every period of one policy out by the same share: a rate or factor (a bias, `N2`);
   - the model equal to the source's next or previous period: a timing shift;
   - the sign flipped: a sign convention;
   - one policy only: a lookup key, a cohort, a boundary;
   - growing along the timeline: a recurrence or compounding error.
3. Find the **first** wrong variable upstream. A wrong `pv_claims` is usually a wrong
   `pols_death` or `mort_rate`. Put the source's intermediate values in the expected table
   too, and the grade names the first one that is over.
4. Fix that one thing. Re-grade.

Finding codes, as the grade's contract gives them:

| Code | What it says | Look at |
|---|---|---|
| N1 | values over tolerance | the variable, policy and period in `where` |
| N2 | a policy's line leans one way in total | a rate, a factor, a missing decrement |
| N3, N10 | the compared policies' total leans | usually the same cause as N1 or N2 |
| N4 | a value the table expects, the model does not give | the timeline is too short, or a policy is missing from the output |
| N8, N9 | a book total over tolerance | the policy data must be the book the total covers |
| N5 | within 1% but not equal to rounding | a timeline one period out (N5 names it when it is the only finding), or a convention: rounding, day count, timing |

A grade that exits 2 gave no answer: the table or the policy data was refused. Its message
names what to fix (a variable the model does not produce, a policy the data does not hold,
a position given twice). Fix the table so it says what the source says, and grade again.

## Match intermediates, not just aggregates

Passing PVs is necessary but not sufficient. A model can give the right PVs for the wrong
reasons: errors that cancel. Compare intermediate variables per period:

- `mort_rate`, `mort_rate_mth`: mortality rates at every period;
- `pols_if`, `pols_death`, `pols_lapse`: policy counts;
- `av_pp_mid_mth`: the account value decomposition;
- `claims_death`, `claims_lapse`: claims at the right account value timing.

Run the model for a single policy and save results to parquet:

```bash
uv run gspio run model.py data.parquet --policies 1 -o /tmp/result.parquet
uv run gspio describe --json /tmp/result.parquet
```

### Which intermediates, in which order, and at which period

The model lists the intermediates behind any variable, in the order to reconcile them, and
says which period each arrow reads. Do not reconstruct either by reading or regexing
formulas:

```bash
uv run gspio audit export model.py data.parquet -o /tmp/audit.json

# Everything behind the variable, each node after everything it reads.
# Each arrow says how it read: t−1 / t+1 for a shift, first…t or t…last for
# a cumulative or remaining window, first…last for a sum, position k for list.get
uv run gspio audit trace /tmp/audit.json pv_claims --depth 3

# The one formula's own operands, and what reads a variable
uv run gspio audit precedents /tmp/audit.json pols_if
uv run gspio audit dependents /tmp/audit.json mort_rate --json
```

On the live frame the same questions are `af.graph.trace("pv_claims", depth=3)`,
`af.graph.precedents("pols_if")` and `af.graph.dependents("mort_rate")`. A column written
twice answers for its live definition; ask `"pols_if@1"` for the earlier one. Reconcile the
trace top to bottom: the first node that does not match is the one to fix, and everything
after it may be fine.

`audit export` writes values for one policy by default (`:1`, the first row of the book).
Export the policy the grade named, by id: `--policies id:<policy id>`. Every value in the
audit file is the full double the run held; only a `trace` step's prose rounds, to six
significant figures, as a reading aid. To lay the policy beside the workbook,
`uv run gspio audit sheet /tmp/audit.json -o specimen.xlsx` writes one Timeline per sampled
policy: a row per period, a column per calculation headed by its formula and tier, every
number the run's own double and no cell a formula. Its Edges sheet lists the periods each
read takes.

### A multi-state reserve against a triangle

A `StateGraph` reserve reconciles cell by cell: `g.grid(af, of=...)` on the column assigned
from `g.held_reserve` lays out lives, rates, values and reserve by
`(period, state, periods_in_state, from_start)`, on a frame of one policy. The triangle's
axes, the join key, which rows sum and how to read a gap:
[multi-state-triangle.md](multi-state-triangle.md). Worked:
`gspio tutorial init disability-income`, step 06.

## Debugging order

When one variable differs, check in this order:

1. **Isolate.** Which variable, which policy, which period (the finding's `where`).
2. **Inputs.** Are the policy data and assumption values identical? Are the indexing
   variables (`age`, `duration`, `policy_year`) aligned?
3. **Formula.** Is the business logic the same, including caps, floors and options?
   `uv run gspio audit precedents /tmp/audit.json <variable>` names what the formula read,
   and which definition of each. A variable reading the pre-decrement `pols_if@1` where the
   source reads the post-decrement value is found here.
4. **Timing.** Beginning or end of period? Mid-month? Effective date or valuation date?
   Read the period of each read off `gspio audit trace` (`t−1`, `first…t`, `t…last`) and
   compare it with the source's cell references.
5. **Rounding.** Where does the source round, and where does the model?
6. **Edges.** Issue, first premium, last premium, maturity, the lapse or death month.
7. **Escalate** to the toolkit below.

**A policy already past its term at the valuation date.** A model written the usual way,
in force only while `month < policy_term * 12`, gives such a policy zero from the first
period: it has matured. Some sources keep it in force. lifelib's term models do, for a
generated policy whose term ended before the valuation date. If every difference belongs
to a policy past its term, the cause is that convention, not a model error. Report the NO
with that cause, and count the policies. Do not change the model to keep a matured policy
in force unless the specification says the source's treatment is the one wanted.

**Last-bit differences in time are expected.** On a calendar grid `t_years()` is a running
sum of year fractions, so a monthly grid differs from `k/12` in the last bits (219 of 241
monthly boundaries, up to 25 ulp, measured). A workbook computing time as `A/12` shows
that. Where the source has no calendar under it, project on the fixed-step axis,
`af.projection.set(n_periods=…, steps_per_year=12)`, whose `t_years()` is `k/12` exactly.

## Diagnostic toolkit

Start at Tier 1. Stop as soon as you find the root cause. The thresholds inside these
techniques flag where to look; they never say the model reconciles.

### Tier 1: direct inspection (every time)

1. **Sign**: is the value positive or negative as expected?
2. **Magnitude**: is it the right order of magnitude?
3. **Single-cell trace**: for one policy and one period, compare every input to the formula.

Details: [technique-quick-checks.md](technique-quick-checks.md)

### Tier 2: pattern detection (if Tier 1 does not explain it)

1. **Scatter**: model value (y) against source value (x) for all policies at one period.
2. **Residual histogram**: the distribution of (model − source) across policies.
3. **Cohort grouping**: mean absolute error by age band, product, duration bucket.

Details: [technique-pattern-detection.md](technique-pattern-detection.md)

### Tier 3: statistical diagnostics (only when Tier 2 shows a systematic pattern)

| What you observe | Technique | What it reveals | Reference |
|---|---|---|---|
| Linear trend, slope ≠ 1 or intercept ≠ 0 | Linear regression | Proportional or additive bias | [technique-linear-regression.md](technique-linear-regression.md) |
| Residuals cluster by age, product or duration | Cohort analysis | A cohort-specific bug (lookup, rate, boundary) | [technique-cohort-analysis.md](technique-cohort-analysis.md) |
| Error grows steadily over time | Time-series residual | Compounding error or timing drift | [technique-timeseries-residual.md](technique-timeseries-residual.md) |
| An aggregate is off, the variables are unclear | Waterfall decomposition | Which variable contributes most | [technique-waterfall.md](technique-waterfall.md) |
| No single pattern; error seems multivariate | PCA on the residual matrix | Which dimensions explain the error | [technique-pca.md](technique-pca.md) |
| Need to see where errors concentrate (policy × time) | Error heatmap | Error clusters | [technique-heatmap.md](technique-heatmap.md) |

Rules:

- **One technique at a time.** Run one, read it, decide the next step.
- **Record each diagnostic** in the build log under the current fix's Investigation.
- **Negative results are evidence.** "Ran regression: slope=1.001, R²=0.999, no
  proportional bias."
- **Do not run Tier 3 speculatively.** Only when Tier 2 points there.

Libraries (already installed): `scipy.stats.linregress` and `scipy.stats` for tests,
`numpy.linalg.svd` for PCA, `altair` for charts (it takes Polars directly). Do NOT add
scikit-learn, statsmodels, matplotlib, seaborn or plotly.

### Acting on a diagnosis

| Finding | Next step |
|---|---|
| The source's formula differs from the model's | Trace the formula chain for that cell in the source |
| A gaspatchio method gives unexpected results | Check its parameters and timing: `uv run gspio docs "<method>"` |
| An actuarial methodology question | `uv run gspio knowledge "<topic>"`; ask the user where the source leaves it open |
| A code change is needed | Make the one change the root cause names, then re-grade |

## Anti-patterns

| Don't | Do |
|---|---|
| Build the whole model, then "see how close" | Grade in small steps, fixing as you go |
| Change several things, then re-grade | Change one thing, so the grade's answer is attributable |
| Only test one policy | Put many policies and edge cases in the table |
| Run every technique speculatively | Escalate through tiers; stop at the root cause |
| Guess the error pattern | Read `values` in `grade.json`, or plot it |
| Diff by hand and call it a match | Re-grade; the grade decides |

## Practising on the tutorials

`tutorial/level-3-mini-va/steps/06-reconcile/` plants four gaps in `model_with_gaps.py`:
`cum_prod` where the account value needs `accumulate()`, the BEF_DECR decrement order, the
DL002 formula choice for GMAB products, and closed-form discount factors. Its
`reconcile.py --model gaps` shows where each point differs; fix one gap at a time.
`tutorial/level-4-lifelib/` reconciles to lifelib across 1,016 model points, with
`reconcile_full.py` comparing 25 intermediate variables per point per period and
`reconciliation_report.md` as a model for working notes. Their own PASS/FAIL lines are the
tutorials' scripts; on your model, the grade decides.
