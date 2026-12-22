# Step 02: Cumulative Survival

Adds policy counts over time. After this step, each projection period has a fraction of the original cohort still in force.

## What changes from Step 01

Three new concepts: actuarially correct monthly rates, combined decrements, and cumulative survival.

## Actuarially correct monthly rates

Do NOT divide annual rates by 12. The correct formula is:

```python
q_monthly = 1 - (1 - q_annual) ** (1 / 12)
```

This ensures that applying the monthly rate 12 times gives exactly the annual decrement. For small rates the difference is minor; over a long projection it compounds significantly.

## Combined decrement

When policies can exit by death OR lapse, the combined monthly rate is:

```python
combined = 1 - (1 - mort_mth) * (1 - lapse_mth)
```

NOT `mort_mth + lapse_mth` — that would double-count policies that die and lapse simultaneously (which is impossible).

## Cumulative survival

Apply the monthly decrement again and again and you have the fraction of policies still in force at each month boundary:

```
t=0:  1.000  (start — everyone in force)
t=1:  1 - d
t=2:  (1-d)^2
...
```

This is the vectorised equivalent of an Excel column like `=IF(t=0, 1, prev_cell * (1 - d))`.

## Cumulative survival from a constant rate

When the decrement rate is constant across periods (as here), cumulative survival is the geometric closed form `(1 - d) ** t`. `**` broadcasts the scalar over the list-shaped `af.month`:

```python
af.pols_if = (1.0 - af.combined_decrement) ** af.month
# → [1, (1-d), (1-d)^2, ..., (1-d)^n]
```

Level 2 introduces `.projection.cumulative_survival()` — the general API for time-varying rates produced by `Table.lookup()`.

## Using pols_if

`pols_if` has 13 values, because twelve months have thirteen boundaries. A month starts at each of 0 to 11; boundary 12 only closes the last month. Premiums and claims belong to months, so weight them by the policies that start a month, and put nothing at the closing boundary:

```python
af.pols_start = when(af.month < PROJECTION_MONTHS).then(af.pols_if).otherwise(0.0)

af.premium_income = af.monthly_premium * af.pols_start  # only active policies pay
af.expected_claims = af.sum_assured * af.mort_rate_mth * af.pols_start
```

Weight by `pols_if` itself and `total_premium` adds up thirteen premiums for twelve months. Nothing fails; the total is just too big.

## Next step

Step 03 introduces `.projection.previous_period()` — to put each month's deaths and lapses at the boundary where the month ends.
