# A multi-state reserve against a triangle

A `StateGraph` answer is a sum over cells: lives by state, period and time in
state, each valued at the rates read there. When the reference shows its working
as a triangle (a disabled life reserve by months on claim), `g.grid(af, of=...)` on
the column you assigned from `g.held_reserve` (e.g. `dlr_new`) lays those cells out —
`lives`, `rate__{src}__{dst}`, `value__{stream}`, `reserve` — keyed by `(period, state,
periods_in_state, from_start)`. Ask it for one door's own column, not a
`when` choosing between answers (refused), on a frame of one policy: run the
model on that policy's model point, with a `model` that returns `g` beside the
frame, and before any `select` or `drop` trims the inputs.

- **The triangle's axes.** `period` is the row of a triangle by valuation
  month, `periods_in_state` its column (months on claim).
  `period - periods_in_state` is the claim's first month on claim; the life
  fell ill the month before, so a triangle by incurral (onset) month has row
  `period - periods_in_state - 1`. Check which the reference uses: one row
  off misaligns every cohort and the gap reading then blames a rate.
- **The join key.** Join on `(period, periods_in_state)`, and keep `from_start`
  in the key for a claim open at valuation: its cells are its own cohort, and on
  a pooled rung they share a cell with claims the projection opens.
- **Which rows sum.** Only the rows of the state the reserve is held in sum to
  it (filter `state == "disabled"` for a DLR); other states' `reserve` is the
  same streams' value held there.
- **Reading gaps.** Lives run forward and values backward, so a wrong rate
  shows in the lives gap from the next cell down the diagonal and in the value
  gap back to the claim's first month. A value gap with no lives gap is a
  payment (waiting period, term) or the discount (the valuation rate, or its
  conversion to a period).

Worked: `gspio tutorial init disability-income`, step 06.
