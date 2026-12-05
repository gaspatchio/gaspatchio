# Gaspatchio Model Anti-Patterns

This reference lists the 10 most common anti-patterns found in gaspatchio model code, with wrong and right examples for each. Use this during Layer 1 (Code Quality) of a model review.

---

## 1. `map_elements` / `apply` in model code (High)

Using `map_elements` or `apply` defeats Polars' vectorized execution engine and causes ~14x slowdowns. There is almost never a valid reason to use these in model code. High: fix it, but it does not block a pass on the numbers.

**Wrong:**
```python
af.annual_rate = af.col.map_elements(lambda x: min(x * 1.1, 0.5), return_dtype=pl.Float64)
```

**Right:**
```python
af.annual_rate = (af.base_rate * 1.1).clip(upper_bound=0.5)
```

**Wrong:**
```python
af.status = af.col.map_elements(lambda x: "lapsed" if x > 10 else "active", return_dtype=pl.Utf8)
```

**Right:**
```python
af.status = when(af.duration > 10).then(pl.lit("lapsed")).otherwise(pl.lit("active"))
```

---

## 2. Python for-loops over data rows (High)

Iterating over rows in Python bypasses Polars entirely. The model will be 50-1000x slower and will not scale to production workloads. High: fix it, but it does not block a pass on the numbers.

**Wrong:**
```python
results = []
for row in df.iter_rows(named=True):
    rate = lookup_mortality(row["age"], row["sex"])
    results.append(rate)
df = df.with_columns(pl.Series("mort_rate", results))
```

**Right:**
```python
af.mort_rate = tables["mortality"].lookup(age=af.age, sex=af.sex)
```

**Wrong:**
```python
for i in range(len(df)):
    df[i, "survival"] = df[i-1, "survival"] * (1 - df[i, "mort_rate"])
```

**Right:**
```python
af.survival = af.mort_rate.projection.cumulative_survival()
```

**Wrong** — Python loop building UL account-value period-by-period (state-machine recurrence):
```python
for t in range(n_periods):
    coi_charge[t] = coi_rate[t] * max(0.0, sum_assured - av[t-1])
    av[t] = av[t-1] + premium[t] - coi_charge[t] - admin_fee[t]
    av[t] *= (1 + interest_rate[t])
```

**Right** — declare the within-period state machine to the rollforward kernel:
```python
b = af.projection.rollforward(states={"av": af["av_init"]})
b["av"].add(af["premium"], label="Premium")
b["av"].deduct_nar(af["coi_rate"], death_benefit=af["sum_assured"], label="COI")
b["av"].subtract(af["admin_fee"], label="Admin")
b["av"].grow(af["interest_rate"], label="Interest")
b["av"].floor(value=0.0)
compiled = compile_rollforward(b)
af.av = compiled.expr_for("av")
```

The rollforward kernel handles the within-period balance dependency the loop was working around — COI sees the running AV at the moment it's charged, the kernel runs across every policy in parallel, the chain has an inspectable fingerprint. See `tutorial/patterns/rollforward-patterns/` for runnable examples.

---

## 3. Reaching into a list column with scalar APIs (Critical)

Gaspatchio columns in projection phase are list-typed (one list per policy, one element per time step). Mixing list and scalar branches inside a conditional is fine — gaspatchio routes those correctly via `list_conditional`. The real anti-pattern is reaching for scalar APIs (`.item()`, `.to_list()[0]`, `int(af.col)`) and silently dropping the time dimension.

**Wrong:**
```python
# Using .item() or .to_list()[0] on a projection column
rate = af.mort_rate.to_list()[0]  # Extracts a single value, loses time dimension
```

**Right:**
```python
# Keep the column as-is; operate on it vectorially
af.death_cost = af.mort_rate * af.sum_assured
```

For mixed list/scalar branches in a conditional, just write it directly:

```python
# Works — gaspatchio routes the scalar branch through list_conditional
af.benefit = when(af.age > 65).then(1000.0).otherwise(af.account_value)
```

---

## 4. Inline Polars instead of `Table.lookup()` (Important)

Raw Polars joins and filters bypass gaspatchio's assumption handling, which manages dimension alignment, broadcasting, and error reporting. Use `Table.lookup()` for all assumption lookups.

**Wrong:**
```python
mort_df = pl.read_parquet("assumptions/mortality.parquet")
af_df = af.collect()
af_df = af_df.join(mort_df, left_on="age", right_on="attained_age", how="left")
af = ActuarialFrame(af_df)
```

**Right:**
```python
mort = Table(name="mortality", source="assumptions/mortality.parquet",
             dimensions={"age": "attained_age"}, value="rate")
af.mort_rate = mort.lookup(age=af.age)
```

Prefer the path when the table is a file: `gspio audit verify --assumptions` then
holds the table to that file. A frame (`source=df`) is fine when the table is built in
code — a grid computed in setup: its content is in the graph fingerprint, but it names
no file for `verify` to check. Neither is wrong; the finding is the join.

---

## 5. Guessed API signatures (Important)

LLM agents get gaspatchio method signatures wrong approximately 70% of the time when guessing. Always verify with `gspio docs` before using any method.

**Wrong:**
```python
# Invented method — does not exist
af.pv = af.cashflows.discounted_value(rate=0.03, method="continuous")
```

**Right:**
```bash
# First, look it up
uv run gspio docs "prospective_value"
```
```python
# Then use the verified signature
af.pv = af.cashflows.projection.prospective_value(discount_rate=0.03)
```

**Wrong:**
```python
# Wrong parameter name — the actual parameter is discount_rate, not rate
af.pv = af.cashflows.projection.prospective_value(rate=0.03)
```

**Right:**
```python
af.pv = af.cashflows.projection.prospective_value(discount_rate=0.03)
```

---

## 6. Missing `-o` validation (Important)

Parsing stdout for model validation is fragile and loses type information. Always write results to parquet and inspect with `gspio describe`.

**Wrong:**
```bash
uv run gspio run model.py data.parquet --policies 1
# Then eyeball the terminal output
```

**Right:**
```bash
uv run gspio run model.py data.parquet --policies 1 -o /tmp/result.parquet
uv run gspio describe --json /tmp/result.parquet
```

---

## 7. Wrong projection accessor (Important)

Gaspatchio provides specialized accessors (`.projection.*`) for actuarial operations on list-typed columns. Using raw Polars list operations instead misses actuarial semantics (timing, decrement ordering).

**Wrong:**
```python
# Raw list operation — no actuarial timing awareness
af.survival = (1 - af.mort_rate).polars_native().list.eval(pl.element().cum_prod())
```

**Right:**
```python
af.survival = af.mort_rate.projection.cumulative_survival()
```

**Wrong** (when the model needs a value at every period — a reserve at each duration):
```python
# One time-0 sum where a value at each t is needed
af.reserve = (af.cashflows * af.discount_factors).list.sum()
```

**Right:**
```python
af.reserve = af.cashflows.projection.prospective_value(discount_rate=0.03)
```

**Not a finding:** a single present value at the valuation date, from discount
factors the model built — `curve.discount_factor(af.projection.t_years())` — is
`(af.net_cf * af.discount_factor).list.sum()`. That line records as a `sum` over the
multiplication, and it is the route model-building's `curves-and-scheduling.md`
teaches. `prospective_value` answers a
different question: the value at each period t. Check only that the factors carry the
timing the model means — built on `t_years()`, `discount_factor[0]` is 1.0, so the
position-0 cashflow is not discounted.

---

## 8. Hardcoded assumptions (magic numbers) (Important)

A bare literal assumption in a formula — `0.015` with nothing saying what it is — is hard to audit, hard to change, and invisible to assumption governance. The finding is the bare, unexplained literal, and any assumption an owner changes — a rate, a loading — held in code, named or not: it belongs in a `Table` or a model-point column, where it changes, and is shocked, without an edit to the code. A named constant that is not such an assumption is not a finding, and neither is a statutory or fixed constant: `source_sha` and the graph fingerprint pin each one, so an edit to it shows.

**Wrong:**
```python
af.lapse_charge = when(af.duration <= 7).then(af.account_value * 0.015).otherwise(0)
```

**Right:**
```python
af.lapse_charge_rate = tables["surrender_charges"].lookup(duration=af.duration)
af.lapse_charge = af.account_value * af.lapse_charge_rate
```

**Wrong:**
```python
af.expense = 250.0 + af.premium * 0.02
```

**Right** — the expense basis joined on as model-point columns in setup:
```python
af.expense = af.expense_per_policy + af.premium * af.expense_premium_rate
```

**Not a finding** — a fixed number, named once at module level:
```python
MONTHS_PER_YEAR = 12
af.duration_years = af.month // MONTHS_PER_YEAR
```

---

## 9. Missing `when/then/otherwise` for conditionals (Minor)

Boolean masking (`value * (condition)`) works but is harder to read and audit than explicit `when/then/otherwise`. For simple cases it's acceptable; for complex branching logic it's a code smell.

**Wrong:**
```python
# Boolean mask — unclear intent for complex conditions
af.death_benefit = af.sum_assured * (af.in_force) + af.account_value * (1 - af.in_force) * (af.duration > 0)
```

**Right:**
```python
af.death_benefit = (
    when(af.in_force)
    .then(af.sum_assured)
    .when(af.duration > 0)
    .then(af.account_value)
    .otherwise(0)
)
```

---

## 10. No section header comments (Minor)

Models without section headers are difficult to navigate, review, and maintain. Use numbered section comments to divide the model into logical blocks.

**Wrong:**
```python
af.mort_rate = tables["mortality"].lookup(age=af.age)
af.lapse_rate = tables["lapse"].lookup(duration=af.duration)
af.survival = af.mort_rate.projection.cumulative_survival()
af.premium_income = af.premium * af.survival
af.claims = af.sum_assured * af.mort_rate
af.pv_profit = af.net_cashflow.projection.prospective_value(discount_rate=0.03)
```

**Right:**
```python
# ── SECTION 1: MORTALITY AND LAPSE RATES ──────────────────────────────
af.mort_rate = tables["mortality"].lookup(age=af.age)
af.lapse_rate = tables["lapse"].lookup(duration=af.duration)

# ── SECTION 2: SURVIVAL AND PERSISTENCY ───────────────────────────────
af.survival = af.mort_rate.projection.cumulative_survival()

# ── SECTION 3: CASHFLOWS ──────────────────────────────────────────────
af.premium_income = af.premium * af.survival
af.claims = af.sum_assured * af.mort_rate

# ── SECTION 4: PRESENT VALUES ─────────────────────────────────────────
af.pv_profit = af.net_cashflow.projection.prospective_value(discount_rate=0.03)
```
