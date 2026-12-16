# Multi-state idioms

`gspio tutorial init disability-income` walks all of them, reconciled cell by cell.

- `g.clock("disabled")`, then `d = g.time_in("disabled")`. It counts projection periods — months on claim only on a monthly projection; on another axis convert where it is read (`d * 3` for a table keyed in months).
- `g.at_entry("disabled", af.attained_age, name="age_at_claim")` fixes a value on entry, for select tables keyed on age at claim.
- Select then ultimate: `when(d < K).then(select).otherwise(ultimate)`. Both branches are evaluated in every cell, so cap the select key: `months_on_claim=d.clip(0, K - 1)`.
- Waiting period: a payment pattern, `g.pays(..., pattern=when(d >= W).then(1.0).otherwise(0.0))`.
- Payment timing has no default: `timing="beginning_of_period"` (premiums, benefits in advance), `"end_of_period"` (in arrears; add `lives="staying"` to pay only those still in the state at the period's end), or `"mid_period"` -- the trapezium rule of a DLR or a continuous annuity: the mean of the lives at the start and those staying, discounted half a period by `sqrt(v)`. Half at the start plus half at the end to the stayers gets the same lives but discounts each half from its own end of the period, so it values high by a factor between `(1 + v) / (2 sqrt(v))`, when everyone stays, and `1 / sqrt(v)`, when nobody does: the more lives leave each period, the wider the gap. Use `"mid_period"` to match a trapezium-rule basis rather than the two-stream approximation.
- A claim open at valuation: `given="disabled", time_in=af.months_on_claim, entry={"age_at_claim": af.age_at_claim}`. One line values one starting state: read each answer per starting state, then choose with `when(af.status == ...)`.
- A full clock over `T` periods is `(T+1)(T+2)/2` cells — a trap on a weekly or daily axis. Pool the tail with `g.clock(state, ultimate_after=K)`, choosing `K` at or past the last period any rate, pattern or value at entry reads the clock. An earlier `K` is refused, naming the move and the first cell where the rate differs.
- Doors: `g.occupancy`, `g.cashflow`, `g.held_reserve`, `g.reserve`, `g.grid` (the cells, for reconciliation).
- DLR: `g.held_reserve(af, state="disabled", ...)` once per starting state (from active, and `given="disabled"` with seeds for open claims), chosen by `when(af.status == "disabled")`. ALR: `g.held_reserve(af, state="active", ...)`, 0.0 for an open claim. `g.reserve(af, given=...)` is the value at the start for one starting state.
