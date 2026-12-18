# Conditionals and List Operations

## `when().then().otherwise()` is the canonical conditional

Use `when().then().otherwise()` as the **default** for all conditional logic. It reads like English, mirrors Excel's `IF()`, and gaspatchio routes it correctly regardless of whether the branches are scalars, list columns, or a mix:

```python
# All four forms are supported and lower to the same correct result.

# Both scalars
af.commission = when(af.duration == 0).then(af.premium).otherwise(0.0)

# Two list columns
af.rate = when(af.year <= 10).then(af.select_rate).otherwise(af.ultimate_rate)

# Scalar predicate, list `then`, scalar `otherwise` — broadcasts correctly
af.cso_table = when(af.age > 99).then(1.0).otherwise(af.cso_table)

# List predicate, mixed branches — element-wise via list_conditional
af.pols_if = (
    when(af.duration_mth_t < af.maturity_month)
    .then(af.survival_prob * af.policy_count)
    .otherwise(0.0)
)
```

The dispatch refactor (PRs #99 / #100 / #101) eliminated the old "list/scalar mismatch" failure mode. Earlier docs taught arithmetic-masking blends (`original * (1 - flag) + replacement * flag`) and shape-preserving zeros (`.otherwise(af.duration * 0.0)`) as workarounds for limitations that no longer exist. **Do not write those patterns in new code** — they obscure intent and the underlying issue is gone.

### Boolean masking remains a valid optimisation, not a teaching pattern

`value * (predicate)` still works and is occasionally useful in performance-critical paths. It is **not** the recommended style for model code that other actuaries will read or audit:

```python
# PREFERRED — reads like a business rule
af.pols_if = (
    when(af.duration_mth_t < af.maturity_month)
    .then(af.survival_prob * af.policy_count)
    .otherwise(0.0)
)

# AVOID in teaching / audit code — reads like a programmer's trick
af.pols_if = af.survival_prob * af.policy_count * (af.duration_mth_t < af.maturity_month)
```

The two forms produce identical results.

### Stored conditions combine with `&`, `|`, `~`

A condition stored as a column (it is held as 1.0/0.0) combines with `&`, `|` and `~` like the
comparison it came from; a column holding anything other than exactly 0.0 or 1.0 — a
probability, a null — is refused as a condition.

```python
af.old = af.age > 60
af.long = af.term >= 10
af.both = af.old & af.long
af.either = af.old | af.long
af.young = ~af.old
af.pay = when(af.both).then(af.benefit).otherwise(0.0)
```

The refusal comes when the frame is collected, not at the line: `Column 'half' is used as a
condition but holds a value that is neither 0.0 nor 1.0.` A probability is not a condition on
its own — compare it and use the comparison, `when(af.half > 0.5)`; as an operand of `&`, `|`
or `~` the comparison goes in brackets, `(af.half == 1.0) & af.old`.

---

## String-valued conditionals and broadcasting

`when()` branches can be **strings** on the list-broadcast path too — a per-period
numeric code maps to a label directly, no raw-Polars `list.eval` workaround and no
numeric re-encoding of naturally string-keyed dimensions:

```python
# Per-period code -> version label; output is list[str]
af.version = when(af.code_list == 0).then("PP23").otherwise("PP24")

# Branches can be per-policy string COLUMNS or list[str] columns too
af.status = when(af.month < af.term).then(af.active_label).otherwise("lapsed")
```

Both branches must be string-valued (or both numeric) — a conditional column has
one dtype, and mixing them raises a clear error rather than coercing either side.

To feed a per-policy **string attribute** into a per-period lookup, broadcast it
to the projection axis with `broadcast_to_periods()` — it works for every dtype,
unlike the numbers-only `af.scalar + af.list * 0.0` idiom:

```python
# occupation_class stays a string; one value per period for the lookup
af.occ_pp = af.occupation_class.projection.broadcast_to_periods()
af.rate = occ_rates.lookup(occ=af.occ_pp, year=af.year)

# On frames without a projection axis (or jagged ones), name the length source:
af.freq_pp = af.frequency.projection.broadcast_to_periods(like=af.premiums)
```

---

## Year-Varying Rate Pattern

When a rate changes by year (e.g., inflation schedule), chain `when/then`:

```python
def _year_rate(af_year, rates: tuple):
    """Build a year-varying column without loops or map_elements."""
    n = len(rates)
    if all(r == rates[0] for r in rates):
        return rates[0]  # flat — a scalar broadcasts against any list it meets

    # Last rate applies to all subsequent years
    rate = when(af_year >= n).then(rates[n - 1])
    for i in range(n - 1):
        rate = rate.when(af_year == i + 1).then(rates[i])
    return rate.otherwise(0.0)
```

Note: this `for` loop builds an expression tree — it does NOT iterate over data rows. The loop runs once at build time, not per policy.

---

## List Column Operations

After projection, many columns are lists (one element per projection period). Common operations:

### Aggregation

```python
# Sum across all periods (per policy)
af.total_claims = af.claims.list.sum()

# PV of cashflows (sum of discounted values)
af.pv_claims = (af.claims * af.discount_factors).list.sum()
```

**A total over a stretch of each policy's months is a window, then a sum.** The first year, the
last 12 months, the months still to come: take the window with `list.head`, `list.tail` or
`list.slice` (next section), then `.list.sum()` it.

```python
# cashflow is 1.0, 2.0, ... per month: 24 months for policy 1, 6 for policy 2
af.first_year = af.cashflow.list.head(12).list.sum()                      # 78.0, 21.0
af.last_12_months = af.cashflow.list.tail(12).list.sum()                  # 222.0, 21.0
af.months_to_come = af.cashflow.list.slice(af.months_elapsed).list.sum()  # 129.0, 18.0  (elapsed 18, 2)
af.months_7_to_12 = af.cashflow.list.slice(6, 6).list.sum()               # 57.0, 0.0
```

A policy shorter than the window keeps what it has, and a window past its end sums to `0.0`.

### A Window of Each Policy's Periods (`list.slice`, `head`, `tail`)

A sheet that reads a stretch of each policy's timeline — the first policy year, the periods
before maturity, a run-off from each policy's own term — takes a window of its list:

```python
af.first_two = af.cashflow.list.head(2)          # each policy's first 2 periods
af.last_two = af.cashflow.list.tail(2)           # each policy's last 2 periods
af.window = af.cashflow.list.slice(1, 2)         # start at period 1, keep 2
af.run_off = af.cashflow.list.slice(af.term)     # from each policy's own term to the end
af.last_n = af.cashflow.list.slice(-af.n, af.n)  # a tail whose count differs by policy
af.first_year_total = af.cashflow.list.head(12).list.sum()
```

`head(n)` records as `slice(0, n)` and `tail(n)` as `slice(-n, n)`. A negative offset counts
back from each policy's own last period, an omitted length runs to the end, and a policy with
fewer periods keeps what it has; a window past the end is an empty list, not an error. Offsets
and lengths are whole numbers, one integer or a column of integers (`tail` takes one integer
only); a float, a Boolean or a negative length is refused. To keep the timeline at full length
and zero the periods outside a window instead, write the condition on `af.month` with
`when/then/otherwise`. Look up the contract with `uv run gspio docs "list.slice"`.

### Cumulative Operations

```python
# Cumulative survival (from mortality rate)
af.survival = af.mort_rate.projection.cumulative_survival()

# Cumulative sum
af.running_total = af.cashflow.cum_sum()

# Cumulative product along each policy's periods
af.compound_factor = af.growth_rate.cum_prod()
```

### Recursive Accumulation (`accumulate`)

For values that depend on their own prior state — account values, fund balances, cumulative gains:

```python
# Linear recurrence: state[t] = state[t-1] * multiplier[t] + addend[t]
# Example: account value with growth and deposits
af.shifted_growth = af.growth_factor.projection.previous_period(fill_value=1.0)
af.account_value = af.shifted_growth.projection.accumulate(
    initial=af.opening_balance,
    multiplier=af.shifted_growth,
    addend=af.deposits,
)
```

**When to use:** Any time you're tempted to write `for t in range(n): state[t] = f(state[t-1])`.
`accumulate` handles the sequential dependency per policy while Polars parallelises across policies.

Look up before using: `uv run gspio docs "accumulate" -t code_example`

### Period Shifting

```python
af.prev_inforce = af.pols_if.projection.previous_period(fill_value=1.0)
af.next_rate = af.rate.projection.next_period(fill_value=0.0)
af.rate_at_t5 = af.rate.projection.at_period(5)
```

### Modifying Specific Periods

```python
af.adjusted = af.cashflow.projection.with_period(0, 1000.0)       # set t=0
af.adjusted = af.cashflow.projection.with_periods({0: 100, 12: 50})  # set multiple
```

### List Slicing

When slicing list columns with other list columns, first broadcast to a named column:

```python
# WRONG — chaining .list.head() directly on pl.lit() can fail
result = df.with_columns(pl.lit(values).list.head(pl.col("n")).alias("sliced"))

# RIGHT — two-step: broadcast first, then operate
result = df.with_columns(
    pl.lit(values).alias("full_list")
).with_columns(
    pl.col("full_list").list.head(pl.col("n")).alias("sliced")
)
```

---

## Polars free functions, MAX and MIN

**The duck-typing stops at gaspatchio's boundary.** Polars *free functions* do not know the proxy: `pl.max_horizontal(af["a"], af["b"])` raises `cannot create expression literal for value of type ColumnProxy` (gh#102), and the rest of the `*_horizontal` family fails the same way. For Excel's `MAX`/`MIN` against fixed bounds — the clamp — write `.clip()`: `af["age_key"].clip(AGE_MIN, AGE_MAX)`, or `.clip(lower_bound=…)` / `.clip(upper_bound=…)` one-sided. For an element-wise max/min of two *columns*, write the conditional: `when(af.a > af.b).then(af.a).otherwise(af.b)` — it broadcasts on list columns, where the polars horizontal functions would not. **Null contract:** this is not Excel's blank-ignoring `MAX`. A null comparison takes the `otherwise` branch (scalar: `MAX(7, null)` → null, where Excel returns 7), and on list columns a null in *either* operand nulls that element. If an operand can be null, `fill_null()` it first to state explicitly what a blank means.
