# Running at Portfolio Scale

**From the command line, decide by the deliverable.** If it is a total, a per-period
vector or a tail metric -- a BEL, a net cashflow by period, a CTE -- fold the book and
write only the totals:

```bash
gspio run model.py model-points.parquet --aggregate aggs.json -o totals.json
```

`aggs.json` lists the aggregators: each one's canonical form beside its alias, and an
optional `over` to split it by a low-cardinality column.

```json
[
  {"kind": "Sum", "alias": "bel", "column": "pv_net_cf"},
  {"kind": "PeriodSum", "alias": "net_cf_by_period", "column": "net_cf"},
  {"kind": "Sum", "alias": "bel_by_product", "column": "pv_net_cf", "over": "product"}
]
```

The book runs in the batches described next, each folded and let go as it finishes, so no
policy's values are written or kept. `totals.json` is a record in the form
`run_aggregated(..., audit=path)` writes: each total under `aggregator_outputs` by its
alias, beside what was folded and the book it was folded from. The book is cut as `-o`
cuts it, so a float total can differ from `run_aggregated`'s in its last bits. A projection laid from each policy's inception is
refused unless `--align duration`, because its period 3 is every policy's third month, not
one calendar month.

**Write the per-policy file only when every policy is needed** -- a reconciliation, an
audit sample, `gspio audit verify`:

```bash
gspio run model.py model-points.parquet -o results.parquet
```

With `-o`, `run` runs the book a batch of policies at a time, sized to this
machine's memory (`--batch-size auto`, the default), or `--batch-size 5000` to fix the
size. The file is the whole book's at any size: the same bytes, the same manifest, the
same `gspio audit verify` verdict. `main()` runs once a batch, on that batch's policies, so a
figure it takes from the rows it is handed -- a count of the policies, a total -- is a
figure of the batch: compute it before the run, as a model-point column the model reads. A
model whose calculation depends on how many rows it is handed, or that reads across rows,
runs the book as one batch and says why on stderr. Without `-o`, `run` shows the
frame, held in memory whole.

In Python, `af.collect()` materialises the full result into memory and lets you inspect
every column — right for small portfolios and interactive development, and an OOM at
portfolio scale (tens of thousands of policies and above). For that case Gaspatchio
provides two memory-bounded scale runners, one to fold the book and one to spill it.

---

## Which runner do you need?

| Deliverable | Runner | Result type |
|---|---|---|
| Totals / per-period aggregates / tail metrics, from the command line | `gspio run --aggregate aggs.json -o totals.json` | the audit record, JSON |
| Totals / per-period aggregates / tail metrics (BEL, CTE, VaR) | `run_aggregated` | `AggregatedResult` |
| Full per-policy cashflows (audit trail, downstream join) | `run_to_parquet` | `SpillResult` + parquet shards |
| Full per-policy results file from the command line | `gspio run ... -o FILE` | parquet with manifest |
| Small portfolio, interactive development | `af.collect()` / `gspio run` | `pl.DataFrame` |

**Rule of thumb:** if your deliverable is a number or a vector — not a policy-by-policy
frame — use `run_aggregated`. The full-frame path (`run_to_parquet`) is for regulatory
audit exports and downstream joins where you genuinely need every policy.

---

## `run_aggregated` — fold to aggregates, never hold the portfolio

`run_aggregated` slices `model_points` into batches, runs `model_fn` on each batch, and
immediately folds the result into per-period accumulators. Peak RSS is approximately one
batch's working set, not the full portfolio.

**A policy's value never depends on its batch.** A read across rows -- a `sum`, `mean`,
`rank`, `cum_sum`, `rolling_*` or `over` written through `.polars_native()` or raw
`pl.col`, or `pl.len()` -- answers from the rows in the frame, which here is the batch.
Both runners refuse such a read, naming it, wherever they cut the book into more than one
batch -- in an assignment, and in a filter's condition (`af.filter(pl.col("sa") >
pl.col("sa").mean())` would keep the policies above the batch's mean). Compute a figure across the book (an expense allocated by share of sum assured)
before the run, as a model-point column the model reads, or run the book in one batch.
A shared projection grid sized from the rows is the same read -- `per_policy=False` over a
maximum age, a term column or a term expression, lays every policy's axis to the youngest life or the longest horizon in the batch -- and is
refused there too. Leave `per_policy` at its default, which runs each policy to its own
horizon, or state the grid's length as a number taken over the book before the run.
So is a frame's own total read inside the model -- `af.max()`, `af.sum()`, `af.count()` --
whatever the model does with the number. A total of a table built before the run, a side
table of loadings, is the same in every batch and stands. **Not seen: values the model takes
out of its frame, by any route** -- `af.collect()`, `af.profile()`.
`af.collect()["term"].max()` in a batch is the batch's maximum, and nothing refuses it. Nor is
a table built before the run judged once the model joins it to, filters it by or fills it from
such values: its total then answers from the batch. Nor is a frame built, or a total
taken, on a thread the model started. In a scenario run the total answers at `batch_size=1`,
where the batch is one scenario's whole book, and is refused where scenarios share a batch.
State the 1: the default, `"auto"`, sizes the batch from the machine's memory and the number of
scenarios, so the same run can answer on one machine and be refused on another, or be refused
once you add a scenario. A book already crossed by `with_scenarios`, or a plan run on one batch
of a book, is refused at any size (so is a frame the model rebuilds there with a column worked out
in Polars), and `gspio audit export` refuses such a plan because it puts
every scenario in one batch. In a scenario run, a figure taken over the
book before the run is the unshocked one: where a scenario shocks its column, use each
policy's own horizon.

**A frame rebuilt from collected values is judged against the batch.** The 0.9 setup step
-- `mp = af.collect()`, a join or a column in plain Polars, `af = ActuarialFrame(mp)` -- does
its work outside the frame's record, where neither runner can read it. Wherever they cut
the book into more than one batch, both refuse a frame the model builds from a DataFrame
(with or without `continue_from=`) holding a column the batch did not hold, a changed batch
column, or other rows; a DataFrame that is the batch's own values passes, and a `LazyFrame`
is judged on its plan, so a per-row `af._df.with_columns(...)` runs. Join a side file with
`af.join(table, on=...)`, compute the column on the book before the run, run the book in one
batch, or fold it with `engine="jax"`, which runs the setup over the whole book first.

A scenario plan (`ScenarioRun.run`, `for_each_scenario`) judges a rebuild the same way
wherever a batch holds more than one scenario: the batch is every scenario's copy of the
book, so whole policies do not excuse it, and `batch_size="auto"` can pack fifty scenarios
into one batch. Its routes are the first two above, or one scenario a batch,
`batch_size=1`, where the frame is that scenario's whole book -- see
[scenarios.md](scenarios.md#phase-1-under-a-plan-keep-the-setup-on-the-frame).

### Imports

```python
from gaspatchio import run_aggregated, AggregatedResult
from gaspatchio.scenarios import Sum, PeriodSum, PeriodQuantile, PeriodMedian, PeriodCTE
```

Both are also importable from `gaspatchio.scenarios` directly.

### Signature

```python
run_aggregated(
    model_fn: Callable[[ActuarialFrame], ActuarialFrame],
    model_points: pl.DataFrame,          # plain Polars DataFrame, NOT an ActuarialFrame
    aggregations: Sequence[Aggregator],  # every aggregator must have .alias(name)
    *,
    batch_size: int | "auto" = "auto",
    align: "calendar" | "duration" | None = None,
    engine: str | None = None,           # "jax" folds on the JAX engine, below
) -> AggregatedResult
```

### Realistic example

```python
import polars as pl
from pathlib import Path
from gaspatchio import run_aggregated
from gaspatchio.scenarios import Sum, PeriodSum, PeriodQuantile

# model_points is a plain pl.DataFrame; model_fn receives an ActuarialFrame per batch
model_points = pl.read_parquet("data/model_points.parquet")

aggregations = [
    Sum("pv_net_cf").alias("pv_net_cf"),             # scalar: one number for the portfolio
    Sum("pv_claims").alias("pv_claims"),
    PeriodSum("net_cf").alias("net_cf"),             # one value per projection boundary
    PeriodQuantile("net_cf", levels=(0.05, 0.95)).alias("net_cf_q"),  # term-structure quantiles
]

res = run_aggregated(model_fn, model_points, aggregations)  # batch_size="auto"
```

`Sum` folds a column holding **one value per policy**. `prospective_value()` gives one value
per period, so a `pv_net_cf` written that way is per-period: fold its valuation-date value,
`af.pv0 = af.pv_net_cf.list.get(0)` and `Sum("pv0")`, or the whole line with `PeriodSum`.
`Sum` over a per-period column is refused, naming `PeriodSum`.

### Reading `AggregatedResult`

`AggregatedResult` is a frozen dataclass. It is **not a DataFrame** — do not call
`.collect()` on it. Read results by attribute.

| Attribute | Type | What it is |
|---|---|---|
| `res.pv_net_cf` | `float` | Scalar aggregate — sum of PV net cashflow across the portfolio |
| `res.net_cf` | `np.ndarray` (masked) | One value per projection boundary — `n_periods + 1` values — summed over every policy the run folded: the portfolio's term structure |
| `res.net_cf_q` | `dict[float, np.ndarray]` | `{level: array}`, one value per boundary, when `PeriodQuantile` with levels (un-partitioned) |
| `res.n_policies` | `int` | Policies the model valued — the rows the totals were folded over, so fewer than the book where the model filters — on every engine |
| `res.n_periods` | `int` | Maximum projection length observed |
| `res.batch_size` | `int` | Resolved batch size (useful when `"auto"`) |
| `res.wall_time_s` | `float` | Wall-clock seconds for the full run |
| `res.peak_rss_mb` | `float \| None` | Peak RSS in MB — reflects ONE batch, not the portfolio |

The alias key (`"pv_net_cf"`) becomes an attribute (`res.pv_net_cf`). This is done via
`__getattr__` — only names present in `res.aggregations` are reachable this way.

```python
# Reading results
print(f"Portfolio PV net cashflow: {res.pv_net_cf:,.0f}")
print(f"Term structure of net CF: {res.net_cf}")
print(f"Run: {res.n_policies} policies, {res.wall_time_s:.1f}s, peak {res.peak_rss_mb:.0f} MB per batch")

# Per-period quantile output is a dict keyed by level; each value is an
# array with one value per projection boundary, NOT a tidy DataFrame.
net_cf_q = res.net_cf_q              # {0.05: np.ndarray, 0.95: np.ndarray}
q05_term_structure = net_cf_q[0.05]  # n_periods + 1 values
```

### Partitioned aggregation with `.over()`

Use `.over(by)` to split a result by a low-cardinality dimension (product line, fund,
scenario id). Scalar aggregators return a `{*by, alias}` DataFrame; `Period*` aggregators
return a long `{*by, period, alias}` DataFrame, one row per group and boundary. Call
`.alias(name)` before `.over(...)` so the output column is named. In a scenario plan the
same holds: a `Period*` aggregator without `.over("scenario_id")` sums across every scenario
together, so name the scenario axis whenever the plan has more than one.

```python
aggregations = [
    Sum("pv_net_cf").alias("pv_net_cf").over("product_line"),   # one row per product_line
    PeriodSum("net_cf").alias("net_cf").over("product_line"),   # tidy: {product_line, period, net_cf}
]
res = run_aggregated(model_fn, model_points, aggregations)

by_product = res.pv_net_cf    # pl.DataFrame: {product_line, pv_net_cf}
by_product_period = res.net_cf  # pl.DataFrame: {product_line, period, net_cf}
```

### Inception-aligned timelines

If your projection uses `from_inception` (per-policy duration origin rather than a shared
calendar grid), period index 0 means "year 1 of this policy's life" — summing across
policies mixes calendar years. Pass `align="duration"` to acknowledge you want
duration-aggregated totals:

```python
res = run_aggregated(model_fn, model_points, aggregations, align="duration")
```

Without this flag, `run_aggregated` raises `ValueError` when it detects an
inception-aligned frame.

### On the JAX engine: `engine="jax"`

For a book too big to hold, or to fold on a GPU: install the engine
(`pip install "gaspatchio[jax]"`) and pass `engine="jax"`. The model is built once, the
engine is handed its executable artifact, and each batch is folded on the device as it
is computed, so only the totals come back. The answer is the same `AggregatedResult`,
agreeing with the default Polars path to 1e-12 of each line's scale (the quantile family
to its sketch's accuracy).

```python
res = run_aggregated(model_fn, model_points, aggregations, engine="jax")
```

`Count`, `ArgMin`, `ArgMax`, `.of()`, `PeriodQuantile`, `PeriodMedian` and `PeriodCTE`
are refused by name before the book is read, as is an operation the engine does not
lower: keep those on `engine=None`. JAX's own configuration picks the device; naming the
engine does not. The same fold from the command line, over an exported artifact and a
JSON list of each aggregator's `canonical_form()` with its `alias`:

```bash
gspio audit export model.py points.parquet --profile executable -o model.json
gspio audit run model.json points.parquet --engine jax --aggregate aggs.json -o totals.json
```

---

## `run_to_parquet` — spill full per-policy output to disk

`run_to_parquet` runs the model in batches and writes each batch immediately to
`output_dir/batch_NNNN.parquet`. The full portfolio is never co-resident in memory.
Use this when you need every policy row — for regulatory audit exports, downstream
portfolio joins, or when `run_aggregated` cannot express the required transformation.

### Imports

```python
from gaspatchio import run_to_parquet, SpillResult
from pathlib import Path
```

### Signature

```python
run_to_parquet(
    model_fn: Callable[[ActuarialFrame], ActuarialFrame],
    model_points: pl.DataFrame,          # plain Polars DataFrame, NOT an ActuarialFrame
    output_dir: Path,                    # directory; batch_NNNN.parquet written here
    *,
    batch_size: int | "auto" = "auto",
    mounts_text: str | None = None,      # injected for tests; leave None in production
) -> SpillResult
```

### Realistic example

```python
import polars as pl
from pathlib import Path
from gaspatchio import run_to_parquet

model_points = pl.read_parquet("data/model_points.parquet")
out = Path("output/projections")

spill = run_to_parquet(model_fn, model_points, output_dir=out)

# SpillResult manifest
print(f"{spill.n_batches} parquet files written to {spill.output_dir}")
print(f"{spill.n_policies} policies, {spill.wall_time_s:.1f}s, peak {spill.peak_rss_mb:.0f} MB per batch")

# Read back the full portfolio lazily — no memory spike
full_df = pl.scan_parquet(out / "*.parquet")

# Filter or aggregate downstream without re-running the model
reserve_by_product = (
    full_df
    .select(["policy_id", "product_line", "reserve"])
    .group_by("product_line")
    .agg(pl.col("reserve").list.sum().sum().alias("total_reserve"))
    .collect()
)
```

### `SpillResult` fields

| Field | Type | What it is |
|---|---|---|
| `spill.output_dir` | `Path` | Directory where `batch_NNNN.parquet` files were written |
| `spill.n_policies` | `int` | Policies the model valued — the rows written, so fewer than the book where the model filters |
| `spill.n_batches` | `int` | Number of parquet files |
| `spill.wall_time_s` | `float` | Wall-clock seconds for the full run |
| `spill.peak_rss_mb` | `float \| None` | Peak RSS per batch in MB |

The parquet files are written atomically (temp → rename) so a partial run never leaves
a corrupt shard. On Linux, `run_to_parquet` rejects RAM-backed filesystems (`tmpfs`,
`ramfs`) — spilling to `/tmp` on a tmpfs re-OOMs the process.

---

## `batch_size="auto"` — how sizing works and where it breaks

Both runners default to `batch_size="auto"`. Auto-sizing:

1. Runs a seed batch (~10% of policies, minimum 1) with RSS measurement.
2. Estimates per-policy memory cost from `max(measured_peak, frame_estimated_size)`.
3. Computes the largest batch that fits the available memory budget.

**Where it breaks — containers and CI.** The sizer reads *host* RAM via `psutil`, not
the cgroup memory limit. In a container or CI runner with a 2 GB memory cap on a 64 GB
host, `batch_size="auto"` will size to ~40 GB worth of policies and OOM.

**Fix: pass an explicit integer in constrained environments.**

```python
# Container / CI: explicit batch_size based on your cgroup limit
res = run_aggregated(model_fn, model_points, aggregations, batch_size=500)
spill = run_to_parquet(model_fn, model_points, out, batch_size=500)
```

A conservative starting point: measure one batch manually with `batch_size=100`,
read `res.peak_rss_mb`, and scale accordingly.

---

## `peak_rss_mb` is per-batch, not portfolio-level

Both result types expose `peak_rss_mb`. This reflects the RSS delta during the highest-RSS
batch — approximately one batch's working set plus model intermediates. It does **not**
represent the peak RSS for the full portfolio run (that would require materialising
everything).

Use `peak_rss_mb` to:
- Verify that one batch fits your memory budget (expected to be much smaller than total
  portfolio RSS).
- Detect memory regressions across model versions by comparing per-batch peaks.

Do not use it to estimate total-run peak — multiply by `ceil(n_policies / batch_size)`
only as a loose upper bound.

---

## Gotchas

### 1. Every aggregator needs `.alias(name)` — no alias raises `ValueError`

```python
# WRONG — run_aggregated raises ValueError: "needs .alias(name)"
aggregations = [Sum("pv_net_cf"), PeriodSum("net_cf")]

# RIGHT
aggregations = [Sum("pv_net_cf").alias("pv_net_cf"), PeriodSum("net_cf").alias("net_cf")]
```

### 2. `AggregatedResult` is not a frame — no `.collect()`

```python
res = run_aggregated(model_fn, mp, aggregations)

# WRONG — AggregatedResult has no .collect() method
df = res.collect()

# RIGHT — read by attribute
pv = res.pv_net_cf          # scalar
cf_vec = res.net_cf         # np.ndarray (Period* aggregator)
```

### 3. `PeriodQuantile.over()` and `Quantile.over()` are not supported

A quantile at several levels has no single-column long form, so `.over(by)` on
`PeriodQuantile` or `Quantile` raises `NotImplementedError` where `.over()` is written:
`PeriodQuantile.over() ('q') is not yet supported; use PeriodMedian or PeriodCTE with .over(),
or PeriodQuantile without .over().` (`Quantile.over()` names `Median`, `CTE` or
`QuantileRank`). Use one of these alternatives:

```python
# Instead of PeriodQuantile(...).alias(...).over("product"):

# Option A: PeriodMedian or PeriodCTE with .over() (both are supported)
PeriodMedian("net_cf").alias("net_cf_med").over("product_line"),
PeriodCTE("net_cf", level=0.95).alias("net_cf_cte").over("product_line"),

# Option B: PeriodQuantile without .over() (portfolio-level term structure)
PeriodQuantile("net_cf", levels=(0.05, 0.95)).alias("net_cf_q"),
```

### 4. `model_points` must be a Polars frame, not an `ActuarialFrame`

`run_aggregated` and `run_to_parquet` both take a plain Polars `DataFrame` for
`model_points`, or the `LazyFrame` `pl.scan_parquet` returns, which they collect first. The
`model_fn` callable receives an `ActuarialFrame` per batch — that is handled internally.

```python
# WRONG — model_points is already an ActuarialFrame
af = ActuarialFrame(pl.read_parquet("data/model_points.parquet"))
res = run_aggregated(model_fn, af, aggregations)

# RIGHT — pass the underlying DataFrame
mp = pl.read_parquet("data/model_points.parquet")
res = run_aggregated(model_fn, mp, aggregations)
```

### 5. `Count`, `ArgMin`, `ArgMax` are not supported on `run_aggregated`

These aggregators require a scenario axis (they count or identify scenarios). They raise
`ValueError` when passed to `run_aggregated`. Use `Sum` or `Period*` aggregators instead.

---

## The aggregator catalogue

The full list of scalar and `Period*` aggregators — with signatures, merge semantics, and
usage examples — lives in the `model-scenarios` skill (aggregators are defined there
because they serve both `for_each_scenario` and `run_aggregated`). Load
`skills/gaspatchio-model-scenarios/SKILL.md` for the complete reference.

---

## Pattern: aggregate, then read back selected columns

A common pattern: aggregate the portfolio with `run_aggregated` for the headline numbers,
then use `run_to_parquet` for a filtered subpopulation that needs individual policy data.

```python
import polars as pl
from pathlib import Path
from gaspatchio import run_aggregated, run_to_parquet
from gaspatchio.scenarios import Sum, PeriodSum

model_points = pl.read_parquet("data/model_points.parquet")

# Step 1: fast aggregate pass for headline numbers
res = run_aggregated(model_fn, model_points, [
    Sum("pv_net_cf").alias("pv_net_cf"),
    PeriodSum("net_cf").alias("net_cf"),
])
print(f"Portfolio BEL: {res.pv_net_cf:,.0f}")

# Step 2: full output only for the high-lapse segment (audit)
high_lapse = model_points.filter(pl.col("lapse_band") == "HIGH")
spill = run_to_parquet(model_fn, high_lapse, Path("output/high_lapse/"))
detail = pl.scan_parquet("output/high_lapse/*.parquet")
```
