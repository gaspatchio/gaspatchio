# Disability Income

An individual disability income (income protection) policy, modelled month by
month, and reconciled cell by cell against an independent reference written
in plain numpy from the product statement below.

## The product

This section is the whole product. It is written so that a colleague could
build the same numbers from it and `assumptions.py` alone, without reading any
of the model.

### Notation

For one policy:

- `T` = `term_months`: the months of cover left at valuation. Month `t` runs
  from boundary `t` to boundary `t + 1`; the months of cover are
  `t = 0, 1, ..., T - 1`, and boundary `T` is the end of cover.
- `x_t = age + floor(t / 12)`: the attained age in month `t` (whole years;
  `age` is the age at valuation).
- `B` = `monthly_benefit`, `P` = `monthly_premium`.
- `K` = `SELECT_MONTHS` (24) and `W` = `WAITING_MONTHS` (3), from
  `assumptions.py`.
- `v = (1 + ANNUAL_DISCOUNT) ** (-1 / 12)`, with `ANNUAL_DISCOUNT` = 0.04:
  the discount factor for one month.

Every rate in `assumptions.py` is already a **monthly probability**. Use it as
it stands; do not convert it.

If a basis of your own gives annual **forces** instead, declare them with
`g.intensity(...)` rather than `g.probability(...)`, and StateGraph converts
them on the month. Each state's forces are taken as constant through the month
and a life makes at most one move in a month, so the answer is not the
Kolmogorov solution of the same forces. It differs wherever a life could fall
ill and recover, or fall ill and die, within one month, by an amount that
shrinks with the step: with recovery at 0.2 to 1.2 a year, monthly over 25
years, the lives on claim differ by up to about 1% to 5% of their number, and
ten steps a month cut that tenfold. To come closer, project on a fixed step
finer than a month (`Schedule.fixed_step(n_periods=..., steps_per_year=120)`),
or take the monthly transition probabilities from the matrix exponential of your
generator and declare those with `g.probability`, one exit for every pair of
states a path joins; this graph already declares active to exited directly, so
only the probabilities change. Where no rate depends on time in a state, they
reproduce the Kolmogorov answer at every month end. This tutorial's termination
is select, read on months on claim, and one generator over three states cannot
carry a rate per claim duration, so here the finer fixed step is the way to come
closer.

### States

Three states:

- **active**: in good health, paying premiums;
- **disabled**: on claim;
- **exited**: off the books for good -- dead, lapsed, or claim ended (whether
  by recovery or by death). Nobody leaves `exited`. A life whose claim ends
  does **not** return to active; its cover is over.

A disabled life carries `d`, its **months on claim**: `d = 0` in its first
month on claim, `d = 1` in its second, and so on.

### Moves, month by month

Write `A[t]` for the expected lives active at boundary `t` (the start of
month `t`) and `D[t, d]` for the expected lives on claim at boundary `t` with
`d` months on claim. Every quantity is per policy: each policy is one life at
valuation, and every figure below is an expectation over that one life (none
is divided by the lives still in force).

**Active lives.** During month `t` an active life at the start of the month
dies with probability `q(x_t)`, lapses with probability `w(x_t)`, and falls
ill with probability `i(x_t)` -- the `mortality`, `lapse` and `incidence`
columns of `active_rates()`, read at attained age `x_t`. The three are
dependent probabilities, each of leaving from the lives active at the start
of the month, applied together (not one after another, and not as forces):

    A[t + 1]    = A[t] * (1 - q(x_t) - w(x_t) - i(x_t))
    D[t + 1, 0] = A[t] * i(x_t)

A life that falls ill during month `t` is still active for the whole of month
`t` (it paid that month's premium at its start) and is on claim from the
start of month `t + 1`, where it has `d = 0`. Month `d = 0` is therefore the
first whole month after the month the life fell ill.

**Lives on claim.** During month `t` a life on claim with `d` months on claim
stops claiming (moves to exited) with probability `r(t, d)`, and otherwise
stays on claim one month longer:

    D[t + 1, d + 1] = D[t, d] * (1 - r(t, d))

The termination rate is select for the first `K` months on claim and
ultimate afterwards:

    r(t, d) = termination_select(age_at_claim, d)   if d < K   (d = 0 .. 23)
    r(t, d) = termination_ultimate(x_t)             if d >= K  (d = 24, 25, ...)

where `termination_select` is read on `age_at_claim` and `months_on_claim =
d`, and `termination_ultimate` on attained age `x_t`, the age in the current
month. **Age at claim** is the attained age in the claim's month `d = 0`: for
a claim in cell `(t, d)` that began after valuation it is `x_{t - d} = age +
floor((t - d) / 12)`. For a life already on claim at valuation it is the
`age_at_claim` column of the model point.

Nothing moves out of boundary `T`: the projection ends there.

### Where each life starts

- `status == "active"`: `A[0] = 1` and `D[0, d] = 0` for every `d`.
- `status == "disabled"`: the life is on claim at valuation with `m` =
  `months_on_claim` months already on claim, so `D[0, m] = 1` and `A[t] = 0`
  for every `t`. It moves exactly as any other life on claim: at boundary `t`
  it is at `d = m + t`, its select rates (while `m + t < K`) read the model
  point's `age_at_claim`, and its ultimate rates read `x_t`. Its waiting
  period is judged on the same `d`. It pays no premium.

### Payments

All payments are made at the **start** of a month, and only in months of
cover, `t = 0 .. T - 1`.

- **Premium**: `P` collected at the start of month `t` from each life active
  at boundary `t`. No premium is collected from a life on claim.
- **Benefit**: `B` paid at the start of month `t` to each life on claim at
  boundary `t` whose months on claim `d` is at least `W`. The waiting period
  counts from the claim's month `d = 0`: months on claim `0, 1, 2` pay
  nothing, and the first payment is at the start of month `d = 3` on claim --
  four months after the start of the month in which the life fell ill. A
  claim that ends before reaching `d = W` is paid nothing. No benefit is paid
  in the month the life falls ill.
- **Term**: cover, premium and benefit all stop at boundary `T`. Nothing is
  paid at boundary `T` or after, whatever the state; a claim still running
  at `T` is paid nothing more.
- There is no death benefit, no surrender value and no expense.

### Cashflows

Undiscounted, one value per boundary `t = 0 .. T`, both positive, both 0 at
`t = T`:

    premium_income[t] = P * A[t]                                  (t < T)
    benefit_outgo[t]  = B * sum over d >= W of D[t, d]            (t < T)

and the lives:

    active[t]   = A[t]
    on_claim[t] = sum over all d of D[t, d]                       (t = 0 .. T)

### Values and reserves

Values are at a boundary and **include** the payments made at that boundary:
a payment at the start of month `t` is in the value at boundary `t`, undiscounted;
a payment at the start of month `t + 1` is discounted by one `v`.

The value per life on claim in cell `(t, d)` (benefits only):

    V[T, d] = 0
    V[t, d] = B * [d >= W] + v * (1 - r(t, d)) * V[t + 1, d + 1]      (t < T)

where `[d >= W]` is 1 when `d >= W` and 0 otherwise. A life that stops
claiming contributes nothing further.

The value per active life (benefits it may go on to claim, less premiums):

    VA[T] = 0
    VA[t] = -P + v * ( (1 - q(x_t) - w(x_t) - i(x_t)) * VA[t + 1]
                       + i(x_t) * V[t + 1, 0] )                         (t < T)

The two reserves, per policy (expected over the policy's one life, not per
life in force), at each boundary `t = 0 .. T`:

    dlr[t] = sum over d of D[t, d] * V[t, d]     disabled life reserve
    alr[t] = A[t] * VA[t]                        active life reserve

`dlr[t]` includes the benefit paid at the start of month `t`; `alr[t]`
includes the premium collected at the start of month `t` (with a minus sign)
and the value of every claim the lives active at `t` may go on to make. `alr`
can be negative. Both are 0 at `t = T`. For a life on claim at valuation
`alr` is 0 throughout.

## The reference, and what it returns

`reference_triangle.py` sits beside `assumptions.py`, imports it as
`assumptions` (same directory), and uses numpy and polars only. It never
imports gaspatchio. It computes the statement above with plain loops over
policies, months and months on claim, in float64, and exposes:

```python
def run(mp: pl.DataFrame) -> dict[int, dict[str, np.ndarray]]: ...
```

`mp` is `model_points.parquet` (or any subset of its rows). The result is
keyed by `policy_id`; each value is a dict with exactly these keys:

| key | shape | meaning |
|---|---|---|
| `active` | `(T + 1,)` | `A[t]` |
| `on_claim` | `(T + 1,)` | `sum_d D[t, d]` |
| `premium_income` | `(T + 1,)` | as above, positive, 0 at `T` |
| `benefit_outgo` | `(T + 1,)` | as above, positive, 0 at `T` |
| `dlr` | `(T + 1,)` | disabled life reserve |
| `alr` | `(T + 1,)` | active life reserve |
| `D` | `(T + 1, m + T + 1)` | lives on claim in cell `[t, d]` |
| `V` | `(T + 1, m + T + 1)` | value per life on claim in cell `[t, d]` |
| `rate` | `(T + 1, m + T + 1)` | termination probability `r(t, d)` used in cell `[t, d]` |

`T` is the policy's `term_months`, `m` its `months_on_claim` (0 for an active
life). Row index is the boundary `t`, column index the months on claim `d`.

The cells a life can reach are: for a life active at valuation, `1 <= t <= T`
with `0 <= d <= t - 1`; for a life on claim at valuation, `d = m + t` for
`0 <= t <= T`. In every other cell `D` is 0 and `V` and `rate` are NaN. Row
`T` of `rate` is NaN throughout, since nothing moves out of boundary `T`;
`V[T, d]` is 0 in a reached cell.

## The model, in six steps

Each step is a whole model (`main(af)`) that adds one idea to the step before.
Run any of them on one policy and read the columns it adds:

```bash
gspio run 05_reserves.py model_points.parquet --policies 9 -o out.parquet
```

| File | Adds | Look for |
|---|---|---|
| `01_states_and_rates.py` | three states; incidence, death and lapse by attained age | `active` falls month by month; `on_claim` builds up from 0 |
| `02_clock_and_select.py` | months on claim; select termination by age at claim, then ultimate; open claims started where they stand | policy 21 starts with `on_claim` 1.0 and `active` 0.0 |
| `03_waiting_period_and_term.py` | the benefit, after the waiting period, to the term | policy 20 (1 month on claim) is paid nothing in month 0 or 1, then `monthly_benefit` times the lives on claim from month 2 |
| `04_cashflows.py` | the premium while active | `premium_income` is `monthly_premium` times `active`; 0 for an open claim |
| `05_reserves.py` | `dlr` and `alr` | `alr` starts negative on this basis (premiums outweigh the claims to come); both are 0.0 at the end of cover |
| `06_reconcile_with_the_grid.py` | `g.grid` joined to the reference triangle | `lives_gap`, `value_gap`, `rate_gap` |

Three things to notice in the model:

- **Time in state counts periods, not months.** `g.time_in("disabled")`
  counts projection periods. It is months on claim only because
  `basis.project` lays a monthly projection (`frequency="monthly"`). Four
  things assume that a period is a month: `SELECT_MONTHS`, `WAITING_MONTHS`,
  the `months_on_claim` seed, and the select table's `months_on_claim` key.
  On a quarterly projection each would be read in quarters, silently: the
  wait would become three quarters, and the select table would be read at
  quarters on claim. Convert where the clock is read -- `d * 3` for the
  table's key, `d >= 1` for a three-month wait, the seed divided by 3 -- and
  the monthly rates would need converting to quarterly ones too.

- **Each policy starts where its `status` says.** A policy active at
  valuation and a claim already open start in different states. `given=af.status`
  reads each policy's start off the column and `starts=["active", "disabled"]`
  lists the states a policy may start in: each is valued on its own, and each
  policy reads the answer of its own start. `time_in=` and `entry=` seed the
  claims open at valuation; a policy starting `active` takes no seed. A status
  the list leaves out, or a missing one, is refused with how many policies hold
  it.
- **Both branches of a `when` are evaluated in every cell.** The select
  table has rows for months on claim 0 to 23 only, so its lookup clips months
  on claim to 23; the `when` still takes the ultimate rate from 24 on.

`basis.py` turns `assumptions.py` into lookup tables and lays the monthly
projection, so the steps share one of each.

## Reconciling with the grid

Ask the grid for a door's own column, `dlr_new` (a policy active at
valuation) or `dlr_open` (a claim open at valuation). `dlr` is a
`when(status)` choice between those two answers and has no cells of its own,
so the grid refuses it:

```text
ValidationError: g.grid(af, of='dlr') shows the cells behind a column one of
StateGraph 'disability_income''s doors assigned -- ... -- and af.dlr is not one
```

`g.grid(af, of="dlr_new")` lays out the cells behind a policy's reserve: one
row per month, state and months on claim, with the expected `lives` at the
start of the month, the termination rate the cell used, and the value per
life of each stream. The grid reads a frame of one row, so run the model on
that policy's model point alone, with step 6's `model`, which hands back the
product `g` beside the frame:

```python
mp = pl.read_parquet("model_points.parquet").filter(pl.col("policy_id") == 9)
af, g = model(ActuarialFrame(mp))
cells = g.grid(af, of="dlr_new")
```

(`af.filter(...)` would narrow the frame you call it on, and a filter written
after the model has run still values the whole book first.)

`cells_against_reference(policy_id)` in step 6 joins the disabled cells to
the triangle on `(period, periods_in_state)` and adds the gaps. Read them by
direction. Lives run forward and values run backward, so a wrong rate in cell
`(t, d)` shows in `lives_gap` from cell `(t + 1, d + 1)` on, down the claim's
diagonal, and in `value_gap` from `(t, d)` back to the claim's first month: the
earliest lives gap and the latest value gap both point at the cell. A gap in
`value_gap` with no gap in `lives_gap` anywhere is a payment or the
discount, not a rate of moving between states -- the waiting period, the
term, or the valuation rate and its conversion to a month.

Only the rows of the state a reserve is held in sum to it: step 6 keeps the
`disabled` rows of `dlr_new`, which add up to `dlr_new` month by month. The
`active` rows hold the same streams' value in `active`, and adding them in
gives a different figure, not the DLR.

A claim open at valuation has `from_start` true on its cells: it is its own
cohort, running at its own months on claim. Nothing here is pooled, since the
model keeps every month on claim on its own row.

## The agreement

`tests/examples/test_disability_income_tutorial.py` pins it:

- `active`, `on_claim`, `premium_income`, `benefit_outgo`, `dlr` and `alr`,
  from step 5 and from step 6, agree with the reference for all 23 policies, every month, within `1e-10`
  relative (observed: about `3e-15`, the order of float64 rounding);
- the disabled life reserve's cells -- lives, value per life and termination
  rate -- agree with `D`, `V` and `rate` for policies 9, 20, 21 and 23, in every
  cell the reference reaches and no other, within `1e-10` relative. Lives and
  rates agree exactly; values to about `2e-15` relative.

The reference was written from the product statement above by an author who
never saw the model.

## Files

- `assumptions.py`: the synthetic basis and the model points. Run it to
  rewrite `model_points.parquet`.
- `model_points.parquet`: 23 policies -- 19 active at valuation and 4 on
  claim at 1, 10, 24 and 37 months on claim.
- `basis.py`: the tables and the projection the steps share.
- `01` to `06`: the model, step by step.
- `reference_triangle.py`: the independent numpy reference.
