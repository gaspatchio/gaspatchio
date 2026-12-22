# Step 03: Time Shifting

Adds per-period death and lapse counts, and computes net cashflow. After this step the model produces a complete monthly profit projection.

## What changes from Step 02

One new method: `.projection.previous_period(fill_value)`. Everything else follows from it.

## What is previous_period?

`.projection.previous_period(fill_value)` shifts a list column right by one period:

```
[v0, v1, v2, v3, ...] → [fill_value, v0, v1, v2, ...]
```

This is gaspatchio's vectorised "look back one period" — equivalent to `=B2` in Excel (the cell above) or `pols_if(t-1)` in lifelib. All periods are computed simultaneously; no recursion.

## Which boundary carries which cashflow?

Twelve months have thirteen boundaries, 0 to 12. Each cashflow sits on the boundary where it is paid:

| Cashflow | Paid | Boundaries |
|----------|------|------------|
| Premiums, expenses | start of the month | 0 to 11 |
| Death claims | end of the month | 1 to 12 |

Both add up twelve months. Put either on all thirteen and the total is a month too big.

## Why use previous_period for deaths?

The month that ends at boundary `t` started at `t-1`. Its deaths come from the policies in force at `t-1`, because `pols_if` at `t` has already had them removed:

```python
af.pols_if_prev = af.pols_if.projection.previous_period(fill_value=0.0)
af.pols_death = af.pols_if_prev * af.mort_rate_mth  # correct
# NOT: af.pols_if * af.mort_rate_mth                 # the wrong month's policies
```

## Why fill_value=0.0?

No month ends at boundary 0, so nobody has died or lapsed by then. The full cohort of 1 policy is already the first element of `pols_if`. `fill_value=1.0` would put a second one in front of it, and the first month's deaths would be counted twice.

## Order of decrements

Deaths are taken first, then lapses from the policies that are left:

```python
pols_death = pols_if_prev * mort_rate_mth
pols_lapse = (pols_if_prev - pols_death) * lapse_rate_mth
```

The order matters: taking lapses first would give slightly more lapses and slightly fewer deaths. It also has to match the combined decrement, so that every policy is accounted for from boundary 1 on:

```python
pols_if == pols_if_prev - pols_death - pols_lapse
```

## Net cashflow

```python
net_cf = premium_income - claims_death - expenses
```

`total_net_cf` is the undiscounted sum over the projection, a first-pass profit figure. Discounting (converting future cashflows to present value) is introduced in Level 3.

## Next steps

This is the foundation for all gaspatchio models. From here:

**Level 2** replaces the hardcoded `mortality_rate` column with a `Table.lookup()` call — the same projection structure, with age-varying mortality from an assumption table.

**Level 3** builds a full variable annuity model on this foundation: investment returns, account values, GMDB/GMAB guarantees, and rate-curve discounting.
