# Recursive & Path-Dependent Patterns

Values at time *t* depend on accumulated state at *t-1*. Two primitives cover this in gaspatchio — pick by asking one question:

**"Do the within-period charges depend on the running balance?"**

- **No** — the recurrence collapses to a single multiply-and-add. Use **`accumulate()`** (this page).
- **Yes** — the running balance is needed *during* the period to compute later steps within the same period. Use the **rollforward kernel** (`af.projection.rollforward(states={…})`). See the Rollforward page under Concepts in the documentation for the concept and `gspio tutorial init rollforward-patterns` for runnable patterns.

| Product mechanic | Primitive |
|---|---|
| Fund grown by a list-column return + flat-dollar fee deduction | `accumulate` |
| Survival probability cumulative product, discount factor power | `cum_prod`, list arithmetic |
| Term-life reserve roll, deterministic interest | `accumulate` |
| Reserve rolled back from the last period, `V[t] = v[t]·V[t+1] + cf[t]` | `accumulate(reverse=True)` (Pattern 5) |
| Multi-state product — rates keyed on state or time in state (DI, LTC) | `StateGraph` — **not** the rollforward |
| A hand-built Kolmogorov sheet matched column by column | one `accumulate` per state on the fixed-step axis (Pattern 6) |
| A sheet row in another order, `(V + CF) / (1 + i) * p` | `accumulate(order=..., divisor=...)` (below) |
| Backward recursion with a floor, `V[t] = max(floor, a[t] + b[t]·V[t+1])` | `accumulate(floor=..., reverse=True)` (Pattern 7) |
| UL fund with COI on net amount at risk | rollforward kernel |
| IUL fund with floor/cap on the period's index credit | rollforward kernel |
| VA + GMDB anniversary ratchet to the AV high-water mark | rollforward kernel (two balances: the ratchet reads the fund) |
| GMWB run-off with lapse stop on fund exhaustion | rollforward kernel (`lapse_when_all_non_positive`) |

The rest of this page documents the `accumulate()` primitive — the linear-recurrence half — and the recipes built from it. For the state-machine half, the rollforward concept doc + tutorial scripts are the canonical reference.

## Core Primitive: `accumulate()`

```
state[t] = state[t-1] * multiplier[t] + addend[t]
```

This is a linear recurrence. Many recursive actuarial calculations can be rewritten into this form; the ones that can't need rollforward.

**Always look up before using:** `uv run gspio docs "accumulate" -t code_example`

**What position `t` holds.** Position `t` of a forward `accumulate` is the state *after*
step `t`: `state[0] = initial * multiplier[0] + addend[0]`, and the opening value is not in
the list. Read a workbook column that starts at its opening value against
`[initial, after 0, after 1, …]`, which is one shift away:
`.projection.previous_period(fill_value=initial)` — the same shift Patterns 1 and 6 use.
Compared without it, every period sits one step out.

Under `reverse=True` the recurrence runs from each policy's own last period back:
`state[t] = state[t+1] * multiplier[t] + addend[t]`, and `initial` is the value *after* the
last period (Pattern 5).

**Matching a workbook bit for bit: the sheet's own step order.** Each period applies the
operations `order` names to the running value, in that order, each one IEEE operation with no
fused multiply-add and no reciprocal; the default is `state * multiplier + addend`. A row in
another order is written in that order and matches the sheet bit for bit:

```python
# The sheet's row: V[t] = (V[t+1] + CF[t]) / (1 + i[t]) * p[t], V = 0 after the last period.
af.v = af.cf.projection.accumulate(
    initial=0.0, reverse=True, order=("add", "divide", "multiply"),
    addend=af.cf, divisor=1.0 + af.i, multiplier=af.p,
)
```

Each of `"multiply"`, `"add"` and `"divide"` appears at most once; an operation named needs its
operand (`multiplier`, `addend`, `divisor`), and an operand given needs its operation named. A
divide is one IEEE division, so a zero divisor gives infinity or NaN. Refactoring such a row
into one multiplier and one addend instead rounds differently: last-bit differences in about
three periods in four, up to about a dozen ulp after 60 steps, both orders about equally close
to the exact value. While every multiplier is at most 1 in size, as it is for survival and
discounting, those differences die away: a refactored row is compared with an ulp or relative
tolerance (1e-12 relative passes with a wide margin), never `==`. Look up the contract with
`uv run gspio docs "accumulate"`.

Where a multiplier exceeds 1 in size, the differences a refactoring makes grow instead. An explicit Euler step
`x + h * (c - mu * x)` is the usual case: once `h * mu` passes 2, as a multi-state sheet's does
at extreme ages, the multiplier `1 - h * mu` is below -1 and each rounding difference grows by
its size every period. One room's late rows were 16% apart. Reproduce the sheet's order first,
with the sweep below. If a NO remains, the grade's NO on those values stands: do not pass it,
drop the values or explain it away. Report the NO with its cause, the
variable and the period from which the step's multiplier passes -1
(`gaspatchio-model-reconciliation`, "An unstable step").

To reproduce such a sheet on the policies you reconcile, keep the sheet's order and sweep the
step over the whole timeline once per period. After `k` sweeps the first `k` periods are exact,
and `af.materialize()` every 8 sweeps keeps the plan small. Each sweep writes `x` over, and a
frame keeps every earlier version of a per-period column it writes over, in memory, for the
audit file; from 1.1.0 it warns when it holds ten. Call `af.materialize()` between passes, which
releases them, or build the frame with `ActuarialFrame(..., retain_superseded=False)` when the
audit file needs only the formulas:

```python
af.x = when(af.month == 0).then(af.x0).otherwise(0.0)
for sweep in range(n_periods):
    prior = af.x.projection.previous_period()
    af.x = when(af.month == 0).then(af.x0).otherwise(prior + af.h * (af.c_prev - af.mu_prev * prior))
    if (sweep + 1) % 8 == 0:
        af.materialize()
```

`c_prev` and `mu_prev` are the inputs read one period back (`projection.previous_period()`), as
the sheet's row reads them. This matched a plain loop in every cell: one policy at 975 periods
took 4 s and 0.18 GB with the checkpoints (18 s and 1.1 GB without), and 100 policies at 2,947
periods took 32 s and 0.44 GB. It reconciles a sheet; it is not a way to run a book, and the
loop that builds the sweeps is a Python loop a review will count.

`StateGraph` cannot stand in for the sweep. Its step works in per-period probabilities, not
`x + h * (c - mu * x)`, and it refuses a period whose exits from a state sum above 1, as they
do once `h * mu` passes 1: a stay below 0 is not a probability.

Unroll only a short run, a few dozen periods. Writing the steps out one column per period in
the sheet's order matches it bit for bit, but every period is a column of its own and memory
grows with the square of the period count: four states on one policy took 0.3 GB at 120
periods, 1.7 GB at 480 and 5.8 GB at 960, and a room's 2,947-period model was killed at 12 GB.
Past a few dozen periods, use `accumulate` and the tolerance.

---

## Pattern 1: Account Value Rollforward (linear case)

A specific *linear* case. Account value grows by investment return and receives premium deposits — the within-period charge is a flat rate, not a charge on the running balance:

```
av[t] = av[t-1] * (1 - fee/12) * (1 + return[t]) + premium[t]
```

This collapses to a single multiply-and-add because the fee rate doesn't depend on AV. If your AV has COI on net amount at risk, an IUL floor/cap, or any other within-period charge that needs to see the running balance, this pattern doesn't fit — escalate to the rollforward kernel (see L3 step 07 for the migration recipe).

Gaspatchio approach:

```python
# Pre-compute the multiplicative growth factor
af.growth = (1.0 - af.fee_rate / 12.0) * (1.0 + af.inv_return)

# Shift growth: multiplier[t] = growth[t-1] (we grow by PRIOR period's rate)
af.shifted_growth = af.growth.projection.previous_period(fill_value=1.0)

# Premium: deposited at entry only
af.prem_to_av = when(af.duration_mth_t == 0).then(af.premium).otherwise(0.0)

# Accumulate!
af.account_value = af.shifted_growth.projection.accumulate(
    initial=af.opening_av,
    multiplier=af.shifted_growth,
    addend=af.prem_to_av,
)
```

See: Level 4 model.py SECTION 5, Level 3 Step 06 FIX 1.

---

## Pattern 2: Cumulative Gains with Feedback

Values where the gain at time t depends on cumulative prior gains. Example: unrealised capital gain on a property portfolio where the gain base includes prior gains.

```
base[t] = cumsum(interest + fees)[t] + cumsum(gain[1:t-1])
gain[t] = base[t] * appreciation_rate[t]
```

This looks non-linear because gain appears on both sides. But expand it:

```
cum_gain[t] = cum_gain[t-1] + (cum_fixed[t] + cum_gain[t-1]) * rate[t]
            = cum_gain[t-1] * (1 + rate[t]) + cum_fixed[t] * rate[t]
```

This IS a linear recurrence: `multiplier = (1 + rate)`, `addend = cum_fixed * rate`.

```python
# Fixed component: cumulative interest + fees (no feedback)
af.cum_fixed = (af.interest + af.fees).cum_sum()

# Appreciation rate per period
af.rate = af.hpi_pct  # from assumption table

# Linear recurrence on cumulative gain
af.cum_gain = af.rate.projection.accumulate(
    initial=0.0,                          # no gain at t=0
    multiplier=(1.0 + af.rate),           # prior gains also appreciate
    addend=af.cum_fixed * af.rate,        # new base appreciates
)

# Per-period gain is the difference
af.gain = af.cum_gain - af.cum_gain.projection.previous_period(fill_value=0.0)
```

---

## Pattern 3: Reserve Rollforward

Reserve at time t depends on reserve at t-1, decrements, and cashflows:

```
reserve[t] = (reserve[t-1] + premium[t]) * (1+i) - claims[t] - expenses[t]
```

Rearrange into linear recurrence form:

```python
af.growth = 1.0 + af.interest_rate
af.net_flow = af.premium * af.growth - af.claims - af.expenses

af.reserve = af.growth.projection.accumulate(
    initial=af.opening_reserve,
    multiplier=af.growth,
    addend=af.net_flow,
)
```

---

## Pattern 4: Running Balance with Variable Flows

Cash balance with irregular deposits and withdrawals:

```
cash[t] = cash[t-1] + inflows[t] - outflows[t]
```

With no growth on the balance this is not a recursion at all — the closed
form is a cumulative sum (*Closed-form by default*), and `cum_sum()` applies
within each policy's list:

```python
af.net_flow = af.inflows - af.outflows

af.cash_balance = af.opening_cash + af.net_flow.cum_sum()
```

Reach for `accumulate()` only when the balance genuinely grows (`multiplier`
≠ 1). Its `multiplier` takes a list (one factor per period) or a scalar —
a bare `multiplier=1.02` broadcasts to each policy's own timeline. A
growth-free `multiplier=1` still reads better as the `cum_sum()` closed form above.

---

## Pattern 5: Rolling a Reserve Back from the Last Period

A workbook column whose row reads the row *below* it, `V[t] = v[t]·V[t+1] + cf[t]`, is one
line — `accumulate(initial=…, multiplier=v, addend=cf, reverse=True)`, rolled back from each
policy's own last period — and `list.reverse()` is a declared operation:

```python
af.reserve = af.cf.projection.accumulate(
    initial=0.0,              # the value after the last period
    multiplier=af.v,
    addend=af.cf,
    reverse=True,
)
af.cf_rev = af.cf.list.reverse()    # declared: portable, recorded as itself
```

With `cf = [1, 2, 3]` and `v = 0.9` this gives `reserve = [5.23, 4.7, 3.0]`: `V[2] = 3`,
`V[1] = 0.9·3 + 2`, `V[0] = 0.9·4.7 + 1`. A policy with a shorter timeline rolls back from its
own last period. `prospective_value()` is the special case of pure discounting; reach for
`reverse=True` when the recursion carries anything else.

---

## Pattern 6: Multi-State Occupancy (Probability Moving Between States)

A multi-state product — rates keyed on the state a life is in or its time there — is a
`StateGraph` (`gaspatchio.multistate`, `gspio tutorial init disability-income`): start there,
with or without an absorbing state. This pattern is for porting a hand-built Kolmogorov sheet
cell for cell, and it is not a rollforward either. Write one
`accumulate()` per state on the fixed-step axis, ordered so each state's inflow reads only states already computed; with recovery, repeat
those calls in sweeps until a sweep changes nothing. The rollforward is for running balances
(one account, or several, as a GMDB ratchet reads the fund) whose within-period charges depend
on the balance.

The rollforward is not multi-state occupancy: a rollforward
step that adds a share of another state (`p0@bop * mu01`) is refused, because the kernel
fetches named columns and computes no arithmetic of its own.

**No recovery** (healthy → sick → dead, healthy → dead): order the states so each reads only
those before it. An Euler step of `h` years on the fixed-step axis (see
[model-phases.md](model-phases.md)):

```python
H, N = 0.1, 200                       # steps of 0.1 years, 20 years
af = ActuarialFrame(pl.DataFrame({"policy_id": ["A", "B"], "x": [40.0, 55.0]}))
af = af.projection.set(n_periods=N, step_years=H)
af.age = af.x + af.projection.t_years()
af.mu01 = 0.0004 * (0.08 * af.age).exp()      # healthy -> sick
af.mu02 = 0.0002 * (0.09 * af.age).exp()      # healthy -> dead
af.mu12 = 0.0010 * (0.08 * af.age).exp()      # sick -> dead

# healthy reads no other state: a running product, opened at 1.0
af.p0 = (1 - H * (af.mu01 + af.mu02)).projection.previous_period(fill_value=1.0).cum_prod()
# sick reads healthy: p1[k+1] = p1[k] * (1 - h*mu12[k]) + h*mu01[k]*p0[k]
af.p1_after = af.mu12.projection.accumulate(
    initial=0.0, multiplier=(1 - H * af.mu12), addend=H * af.mu01 * af.p0
)
af.p1 = af.p1_after.projection.previous_period(fill_value=0.0)   # open at 0.0
af.p2 = 1 - af.p0 - af.p1                                         # dead
```

Each state holds one value per boundary, `0..N`, and every line records as a core operation.
The values are bit-equal to a hand-written Euler loop only when the loop is written in the
same arrangement, `x·(1 − hΣμ) + hΣμ·y`. A sheet usually writes the step as
`x − h·(x·μ₁ + x·μ₂ − y·μ₃ …)`; against that form most cells differ in the last bits, with a
relative difference around 1e-15, so reconcile to a tolerance rather than bit-for-bit. The intensities come from
wherever the basis keeps them — a `Table.lookup` keyed on `af.step` or the attained age works
the same.

**With recovery** (healthy ⇄ sick, both → dead) no order reads only computed states, so
iterate: start from a guess for one state and recompute both in sweeps. The Python loop runs
when the model is *built* — it writes the expression, it does not touch rows:

```python
H, N = 0.1, 50
mu01, mu02, mu10, mu12 = 0.05, 0.01, 0.30, 0.20     # constant here; columns work the same
af = ActuarialFrame(pl.DataFrame({"policy_id": ["A"]}))
af = af.projection.set(n_periods=N, step_years=H)
af.zero = af.projection.t_years() * 0.0
af.p1 = af.zero                                       # first guess: nobody sick
for sweep in range(SWEEPS):
    af.p0_after = af.zero.projection.accumulate(
        initial=1.0, multiplier=(1 - H * (mu01 + mu02)), addend=H * mu10 * af.p1
    )
    af.p0 = af.p0_after.projection.previous_period(fill_value=1.0)
    af.p1_after = af.zero.projection.accumulate(
        initial=0.0, multiplier=(1 - H * (mu10 + mu12)), addend=H * mu01 * af.p0
    )
    af.p1 = af.p1_after.projection.previous_period(fill_value=0.0)
    if (sweep + 1) % 2 == 0:   # releases the earlier versions each sweep writes over
        af.materialize()
```

**Precision, stated.** Sweep `k` is exact at least through step `k`. On this example, 5
sweeps are bit-exact through step 13 of 50 (largest error 2.8e-10) and 10 sweeps are bit-exact
at every step; more sweeps change nothing. Check convergence on your own basis — build with
`k` and `k + 1` sweeps and compare — because the sweep count is a convergence setting for the
basis, not a property of the product. Every sweep leaves a superseded definition per state on
the record (`af.graph.versions("p0")` lists them), and the frame holds each earlier version's
values for the audit file until `af.materialize()` releases them, which the loop does every two
sweeps to stay under the ten 1.1.0 warns at.

---

## Pattern 7: Backward Recursion with a Floor

A floor or a cap on each period's state is part of `accumulate`: `floor=` and `cap=` bound
the state after each period's steps, and the bounded value is what the next period reads. Under
`reverse=True` that is a sheet's floored rollback, `MAX(floor, …R[1]C…)`, in one line:

```python
# The sheet's row: V[t] = MAX(0, (V[t+1] + cf[t]) / (1 + i[t])), V = 0 after the last period.
af.reserve = af.cf.projection.accumulate(
    initial=0.0, reverse=True, floor=0.0,
    addend=af.cf, divisor=1.0 + af.i, order=("add", "divide"),
)

# A floor that varies by policy or period: V[t] = MAX(fl[t], a[t] + b[t] * V[t+1]).
af.v = af.a.projection.accumulate(
    initial=0.0, reverse=True, floor=af.fl, multiplier=af.b, addend=af.a,
)
```

Both match a plain loop bit for bit: the steps run in the sheet's order and the floor is a
comparison, not a maximum. A floor or a cap is a number, a scalar column (one per policy) or a
list column (one per period); `cap` is applied after `floor`. A NaN step stays NaN, a NaN bound
leaves the value alone, `-0.0` against a floor of `0.0` keeps its sign, and a null bound loses
that period and every later one, as a null step does. A floor above its cap is refused: at the
call when both are numbers, when the plan runs when either is data. Forward, `cap=` holds an
account value under a ceiling the same way. A non-zero value after the last period is
`initial`. Look up the contract with `uv run gspio docs "accumulate"`.

---

## When `accumulate` Doesn't Fit

Some recurrences can't be expressed as `state[t] = state[t-1] * multiplier[t] + addend[t]`:

- **Charges that depend on the running balance** (COI on net amount at risk, IUL floor/cap on the in-period credit, AV-banded fees, GMDB ratchets) — use the rollforward kernel (`af.projection.rollforward`).
- **Probability moving between states** (disability, levels of care) — not the rollforward: `StateGraph`; one `accumulate` per state (Pattern 6) only to match a hand-built Kolmogorov sheet.
- **Newton-Raphson or solver-based calculations** (IRR, implied volatility) — iterative solvers, not projection patterns.
- **Discrete-state staging transitions** (IFRS 9 stage 1→2→3) — `when/then/otherwise` chains, not `accumulate`.
- **Nested stochastic** (outer × inner scenarios) — framework-level feature, not model-level.

If you're not sure: try to write the recurrence as `state[t] = state[t-1] * f(inputs[t]) + g(inputs[t])`. If `f` and `g` truly don't depend on `state`, it's linear → `accumulate`. If either depends on the running balance (even via a max/min/clip inside the period), it's a state-machine → rollforward kernel. A floor or a cap on the state itself, after the period's steps, is still `accumulate`: `floor=`/`cap=` (Pattern 7).
