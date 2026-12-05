# The disabled life reserve on the core, against the prototype

Measured on 7 November 2026 on zen, a shared Linux machine with 4 cores and 31 GB, by the shell
clock in UTC. The core's matrix ran from 21:06:29 to 21:11:19 and the prototype's from 21:11:21 to
21:22:09, one after the other in one session, with nothing else heavy running. The core ran
with extension `025fe3c1d911059e`; the prototype ran from its own branch with extension
`b605f66f7fb6510f`. That is the prototype's Linux build on this
machine; `f16fbacc…` is its macOS build, which cannot load here. Each cell records the machine's
1-minute load average before and after it. Across the cells that ran, the core's ranged from 0.61
to 2.14 and the prototype's from 1.28 to 2.34. A per-minute sample of the load and the top three
processes was kept beside the run [observation, not in either results file]. It shows no other
heavy job, only the matrix itself.

Every table, and every figure in the text, comes from
[`2026-11-07-state-graph-reserve.json`](2026-11-07-state-graph-reserve.json) (the core) or
[`2026-11-07-state-graph-reserve-prototype.json`](2026-11-07-state-graph-reserve-prototype.json)
(the prototype) beside this file, or is computed from them (ratios and percentages). The exceptions
are marked where they appear: chiefly the attribution measurements in *Where the time goes on the
core*, which were separate runs.

The core's results file records `git_dirty: true`. The tree was clean except for the three
benchmark scripts, which the commit adding this file also adds. Each cell records the sha256 of
those scripts as they stood when it ran, and the recorded digests are the digests of the files as
committed with this file (`bench_dlr.py` `e2bf2216…`, `run_matrix.py` `8a6cbd87…`, `numpy_fast.py`
`3d42d5ec…`). A later commit corrected docstrings in `run_matrix.py` that still described the
prototype's harness; no code changed, but its digest has.

These are zen's figures. Do not compare them with the prototype's 20 October run on a laptop
(recorded with the prototype); compare them
with the prototype's run here, which is in the same session on the same machine.

## In short

- **The simple book** (36 issue ages): 1,000 policies in 0.151 s on the core against 0.263 s on the
  prototype; 10,000 in 0.238 s against 0.596 s; 100,000 in 1.11 s against 4.29 s. The core is
  1.7, 2.5 and 3.8 times faster.
- **The rated book** (sex, occupation class and benefit period, up to 856 cohorts): 1,000 policies
  in 1.61 s against 2.46 s; 10,000 in 2.47 s against 3.75 s; 100,000 in 3.29 s against 8.19 s on the
  full grid. Pooled from 60 months: 0.797, 1.24 and 2.09 s against 2.32, 3.56 and 7.79 s.
- **The per-policy key against the prototype's per-policy mode:** both fold every policy alone.
  The simple book at 1,000 policies takes 2.39 s against 2.86 s on the full grid, and 0.377 s
  against 2.40 s pooled from 24. At 10,000 pooled from 24 it takes 3.61 s against 29.9 s. The rated
  book takes 2.64 s against 3.51 s at 1,000 on the full grid, 1.27 s against 3.38 s at 1,000 pooled
  from 60, and 12.2 s against 39.1 s at 10,000 pooled from 60. Per-policy folding on the core is now
  close to the hand-written NumPy loop: 2.39 s against 2.04 s for 1,000 policies on the full grid.
- **Pooling now wins on every book on the core.** On the simple book it saves 40% at 1,000
  policies, 33% at 10,000 and 11% at 100,000. On the rated book pooled from 60 it saves 50%, 50% and
  37%. With the per-policy key it saves 84% on the simple book at 1,000 and 52% on the rated book.
  On the prototype in the same session, pooling did not win on the simple book: 0.263 against
  0.305 s at 1,000, level at 10,000 and 100,000.
- **Peak memory at 100,000 policies is not like for like in this harness.** The process peaks
  are the core's 3.24 GB (simple, full), 3.13 (simple, 24), 2.79 (rated, full) and 2.84 (rated, 60),
  and the prototype's 5.00, 5.05, 4.27 and 5.25. But each prototype process held the results of
  every solve it made, so its peak is four valuations held: its resident memory after each timed
  run on the simple book on the full grid was 2.78, 3.90 and 5.00 GB, where the core's was 3.08,
  2.91 and 2.63. The first-run column (2.44, 2.48, 2.25, 2.29 GB against the prototype's 1.67, 1.62, 1.74, 1.74) does not isolate one valuation either: it is
  the process's peak after four fixed-cost collects and the warm-up, and the core's depends on that
  order. **One valuation alone, each in a fresh process** [separate runs, not in either results
  file: the simple book on the full grid at 100,000], peaks at 1.93 to 2.05 GB on the core and 1.59
  to 1.67 GB on the prototype: about 0.3 to 0.4 GB more on the core, some 20%. About 0.1 GB of it is
  the projection's integer types: the core lays `month` as `List(Int64)` and `num_proj_months` as
  `Int64` where the prototype lays `Int32`. The frame with its projection and no model is 212 MB
  against 108 MB, and the output frame 835 MB against 731 MB. Pooling saves little memory at
  100,000 on the core: 3% on the simple book, and none on the rated book (2.79 to 2.84 GB).
- **Every reserve agrees.** The core's sums of the DLR and the benefit outgo are within 3.8e-16 of
  the prototype's recorded sums on all 18 cells that have one, and within 2.1e-16 (DLR) and 1.9e-16
  (benefit outgo) of the prototype's same-session sums on all 21 cells both ran. The NumPy loop
  agrees with the per-cell reference exactly (largest relative gap 0.0).
- **The core's cohorts are the prototype's basis groups**, on every cohort cell: 36 on the simple
  book, and 597 and 856 on the rated book.

## What was measured

The model is the one the prototype's benchmark times: active, disabled, lapsed, dead and off claim;
disablement, lapse and death by attained age; claim termination select for 24 months by age at
claim and months on claim, and ultimate by attained age after that; the benefit paid at the start
of each month on claim, discounted at 4% a year. The books are those of the prototype's harness and
are unchanged: `simple` (`ip_basis.model_points(n)`, issue ages 25 to 60) and `rated` (each policy
also has a sex scaling claim termination, an occupation class scaling disablement, and a benefit
period of 24 months, 60 months or to expiry, read through the payment's pattern). `--grid full`
keeps every month on claim on its own rung; `--grid K` pools from month K.

The core has no basis and no solve mode. It folds the cohorts that the columns the product reads
tell apart, and it folds a policy alone exactly when a column the product reads differs by policy.
The **per-policy key** stands in for the prototype's per-policy mode. Every policy gets a column,
`inert_key`, which the incidence reads by a factor of exactly 1.0, so every policy is its own cohort
(k = N) and every value is the cohorts' value.

What is timed, after one untimed warm-up and then three times, differs by engine:

- **On the prototype:** the frame and its projection, the declaration, `held_reserve` and
  `cashflow`, each of which solved the graph when assigned, and `af.collect()`.
- **On the core:** the frame and its projection, the declaration, and the two assignments, which
  build the plan and fold nothing. Then `af.collect()`, which folds the cohorts once for both lines.

Compare the model totals, not the phases. The core's phases are its own steps: `build` (the plan
built at the assignments), `fold` (each run of the fold's step inside `af.collect()`) and `slices`
(the slices folded within it). The rest of the collect is Polars: the frame, the grouping and the
join back. The fixed cost beside each cell is `ActuarialFrame(book)`, `projection.set` and
`af.collect()` with no model.

Each cell ran in a fresh process. Peak memory is the child's peak resident memory, read by the
parent when it reaps the child (`wait4`). It covers the whole process: four fixed-cost collects,
the warm-up and three timed runs. The first-run peak is the process's own `ru_maxrss` after the
four fixed-cost collects and the warm-up, so it is not one valuation's peak alone. Resident memory
after each run is read with psutil. The two engines' process peaks measure different things: the
prototype kept every solve's results in the process, so its peak grows with each run, and the
core's does not. The limits were the harness's: skip a cell projected above 10 GB, stop one
above 12 GB, stop a run longer than 15 minutes. No cell reached any of them on either engine.

## Results

### The core

`run_matrix.py --tables` on the core's results. `k` is the number of cohorts the fold's step
received; `basis groups` is the prototype's count of the same book. They agree on every cohort
cell. On a per-policy-key cell, `k` is N by construction.

#### simple

| N | k | basis groups | grid | mode | model median s | model min s | fixed cost s | peak RSS, first run GB | peak RSS, process GB |
|---:|---:|---:|---|---|---:|---:|---:|---:|---:|
| 1,000 | 36 | 36 | full | cohort | 0.151 | 0.15 | 0.00794 | 0.22 | 0.25 |
| 1,000 | 36 | 36 | 24 | cohort | 0.0902 | 0.0755 | 0.00954 | 0.21 | 0.23 |
| 1,000 | 1000 | 36 | full | per_policy_key | 2.39 | 2.3 | 0.00671 | 0.38 | 0.41 |
| 1,000 | 1000 | 36 | 24 | per_policy_key | 0.377 | 0.372 | 0.00659 | 0.29 | 0.33 |
| 10,000 | 36 | 36 | full | cohort | 0.238 | 0.226 | 0.0625 | 0.46 | 0.59 |
| 10,000 | 36 | 36 | 24 | cohort | 0.161 | 0.145 | 0.0718 | 0.45 | 0.59 |
| 10,000 | 10000 | 36 | 24 | per_policy_key | 3.61 | 3.58 | 0.0615 | 0.98 | 1.11 |
| 100,000 | 36 | 36 | full | cohort | 1.11 | 1.09 | 0.575 | 2.44 | 3.24 |
| 100,000 | 36 | 36 | 24 | cohort | 0.992 | 0.971 | 0.588 | 2.48 | 3.13 |

| N | grid | key | cohorts | cells folded (M) | cells checked (M) | assign s | of which build s | af.collect() s | fold s | of which slices s | the rest of collect s |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | full | cohort | 36 | 1.6 | 0.0 | 0.00508 | 0.00275 | 0.144 | 0.132 | 0.0971 | 0.0116 |
| 1,000 | 24 | cohort | 36 | 0.2 | 1.4 | 0.0051 | 0.00274 | 0.0803 | 0.0658 | 0.0427 | 0.0145 |
| 1,000 | full | per_policy_key | 1,000 | 44.8 | 0.0 | 0.00564 | 0.00313 | 2.38 | 2.37 | 2.32 | 0.0181 |
| 1,000 | 24 | per_policy_key | 1,000 | 6.8 | 38.3 | 0.00578 | 0.00324 | 0.368 | 0.355 | 0.327 | 0.0136 |
| 10,000 | full | cohort | 36 | 1.6 | 0.0 | 0.00538 | 0.00289 | 0.23 | 0.137 | 0.101 | 0.0932 |
| 10,000 | 24 | cohort | 36 | 0.2 | 1.4 | 0.00504 | 0.00271 | 0.153 | 0.0594 | 0.0422 | 0.0933 |
| 10,000 | 24 | per_policy_key | 10,000 | 67.9 | 383.0 | 0.00592 | 0.00332 | 3.6 | 3.46 | 3.38 | 0.14 |
| 100,000 | full | cohort | 36 | 1.6 | 0.0 | 0.00546 | 0.00293 | 1.11 | 0.136 | 0.1 | 0.969 |
| 100,000 | 24 | cohort | 36 | 0.2 | 1.4 | 0.00518 | 0.00284 | 0.984 | 0.0607 | 0.0428 | 0.924 |

#### rated

| N | k | basis groups | grid | mode | model median s | model min s | fixed cost s | peak RSS, first run GB | peak RSS, process GB |
|---:|---:|---:|---|---|---:|---:|---:|---:|---:|
| 1,000 | 597 | 597 | full | cohort | 1.61 | 1.54 | 0.00669 | 0.37 | 0.40 |
| 1,000 | | | 24 | cohort | refused: 'disabled' pools every life 24 or more periods into the state on one rung (ultimate_after=24), so the rates and patterns there must be the same however long past 24 periods the life has been in 'disabled' and whenever it entered | | | | |
| 1,000 | 597 | 597 | 60 | cohort | 0.797 | 0.782 | 0.00792 | 0.32 | 0.36 |
| 1,000 | 1000 | 597 | full | per_policy_key | 2.64 | 2.6 | 0.00652 | 0.38 | 0.41 |
| 1,000 | | | 24 | per_policy_key | refused: 'disabled' pools every life 24 or more periods into the state on one rung (ultimate_after=24), so the rates and patterns there must be the same however long past 24 periods the life has been in 'disabled' and whenever it entered | | | | |
| 1,000 | 1000 | 597 | 60 | per_policy_key | 1.27 | 1.27 | 0.00665 | 0.34 | 0.37 |
| 10,000 | 856 | 856 | full | cohort | 2.47 | 2.43 | 0.057 | 0.51 | 0.67 |
| 10,000 | | | 24 | cohort | refused: not run: the solve refused this declaration at N = 1,000, for a reason that does not depend on N | | | | |
| 10,000 | 856 | 856 | 60 | cohort | 1.24 | 1.24 | 0.0582 | 0.51 | 0.62 |
| 10,000 | | | 24 | per_policy_key | refused: not run: the solve refused this declaration at N = 1,000, for a reason that does not depend on N | | | | |
| 10,000 | 10000 | 856 | 60 | per_policy_key | 12.2 | 12.1 | 0.0557 | 0.93 | 1.19 |
| 100,000 | 856 | 856 | full | cohort | 3.29 | 3.27 | 0.614 | 2.25 | 2.79 |
| 100,000 | | | 24 | cohort | refused: not run: the solve refused this declaration at N = 1,000, for a reason that does not depend on N | | | | |
| 100,000 | 856 | 856 | 60 | cohort | 2.09 | 1.97 | 0.582 | 2.29 | 2.84 |

| N | grid | key | cohorts | cells folded (M) | cells checked (M) | assign s | of which build s | af.collect() s | fold s | of which slices s | the rest of collect s |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | full | cohort | 597 | 26.8 | 0.0 | 0.00638 | 0.00376 | 1.59 | 1.58 | 1.54 | 0.0131 |
| 1,000 | 60 | cohort | 597 | 9.9 | 18.0 | 0.00712 | 0.00447 | 0.787 | 0.773 | 0.733 | 0.0138 |
| 1,000 | full | per_policy_key | 1,000 | 44.8 | 0.0 | 0.00672 | 0.00413 | 2.63 | 2.62 | 2.57 | 0.0168 |
| 1,000 | 60 | per_policy_key | 1,000 | 16.5 | 30.1 | 0.00756 | 0.00503 | 1.26 | 1.24 | 1.2 | 0.0144 |
| 10,000 | full | cohort | 856 | 38.3 | 0.0 | 0.0063 | 0.00367 | 2.46 | 2.36 | 2.31 | 0.099 |
| 10,000 | 60 | cohort | 856 | 14.2 | 25.7 | 0.00708 | 0.00428 | 1.23 | 1.14 | 1.09 | 0.0951 |
| 10,000 | 60 | per_policy_key | 10,000 | 165.1 | 300.5 | 0.00731 | 0.00471 | 12.2 | 12 | 11.9 | 0.134 |
| 100,000 | full | cohort | 856 | 38.3 | 0.0 | 0.00632 | 0.00368 | 3.28 | 2.26 | 2.22 | 1.02 |
| 100,000 | 60 | cohort | 856 | 14.2 | 25.7 | 0.007 | 0.00425 | 2.08 | 1.1 | 1.05 | 0.981 |

#### baselines

| engine | N | median s | min s | peak RSS, process GB | sum of DLR |
|---|---:|---:|---:|---:|---:|
| reference | 100 | 2.18 | 2.16 | 0.13 | 1.1220114555e+07 |
| numpy | 1,000 | 2.04 | 1.93 | 0.17 | 1.2150219985e+08 |
| numpy | 10,000 | 17.4 | 15.3 | 0.35 | 1.2264988322e+09 |

On the rated book pooled from 60, the core lays fewer cells than the prototype did: 9.87 million
against 9.90 million at 1,000 policies, 14.17 million against 14.20 million at 10,000 and 100,000,
and 165.1 million against 165.6 million with the per-policy key at 10,000. A cohort whose last
period the pool never reaches lays the full grid, which is smaller there. The prototype's count
pooled every cohort. The reserves agree to 2.1e-16, as stated above.

### The prototype, same session

`run_matrix.py --tables` on the prototype's results, from its own harness. Its `k` is
its basis-group count; in per-policy mode it solved one row per policy, as its `rows solved` column
shows.

#### simple

| N | k | grid | mode | model median s | model min s | fixed cost s | peak RSS, first run GB | peak RSS, process GB |
|---:|---:|---|---|---:|---:|---:|---:|---:|
| 1,000 | 36 | full | cohort | 0.263 | 0.263 | 0.00648 | 0.26 | 0.32 |
| 1,000 | 36 | 24 | cohort | 0.305 | 0.304 | 0.00622 | 0.25 | 0.29 |
| 1,000 | 36 | full | per_policy | 2.86 | 2.84 | 0.00632 | 1.23 | 1.37 |
| 1,000 | 36 | 24 | per_policy | 2.4 | 2.38 | 0.00635 | 0.74 | 0.81 |
| 10,000 | 36 | full | cohort | 0.596 | 0.58 | 0.0551 | 0.55 | 0.87 |
| 10,000 | 36 | 24 | cohort | 0.599 | 0.583 | 0.0557 | 0.49 | 0.86 |
| 10,000 | 36 | 24 | per_policy | 29.9 | 29.8 | 0.0646 | 4.44 | 5.19 |
| 100,000 | 36 | full | cohort | 4.29 | 4.16 | 0.573 | 1.67 | 5.00 |
| 100,000 | 36 | 24 | cohort | 4.22 | 4.2 | 0.573 | 1.62 | 5.05 |

| N | grid | mode | rows solved | cells folded (M) | cells checked (M) | solve s | frame collect s | rates on grid s | ultimate_after check s | fold s | results tables s | other s | af.collect() s |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | full | cohort | 36 | 1.6 | 0.0 | 0.251 | 0.0256 | 0.112 | 0 | 0.0239 | 0.00499 | 0.0851 | 0.0106 |
| 1,000 | 24 | cohort | 36 | 0.2 | 1.4 | 0.296 | 0.0241 | 0.0563 | 0.121 | 0.00732 | 0.0046 | 0.0827 | 0.0102 |
| 1,000 | full | per_policy | 1,000 | 44.8 | 0.0 | 2.84 | 0.0229 | 1.92 | 0 | 0.555 | 0.0917 | 0.243 | 0.0107 |
| 1,000 | 24 | per_policy | 1,000 | 6.8 | 38.3 | 2.37 | 0.023 | 0.294 | 1.68 | 0.106 | 0.0871 | 0.175 | 0.0112 |
| 10,000 | full | cohort | 36 | 1.6 | 0.0 | 0.493 | 0.251 | 0.103 | 0 | 0.0235 | 0.00512 | 0.111 | 0.103 |
| 10,000 | 24 | cohort | 36 | 0.2 | 1.4 | 0.492 | 0.242 | 0.0565 | 0.0791 | 0.00706 | 0.00463 | 0.102 | 0.102 |
| 10,000 | 24 | per_policy | 10,000 | 67.9 | 383.0 | 29.8 | 0.221 | 2.41 | 24.6 | 1.03 | 1.03 | 0.488 | 0.108 |
| 100,000 | full | cohort | 36 | 1.6 | 0.0 | 3.24 | 2.76 | 0.0958 | 0 | 0.023 | 0.00504 | 0.361 | 1.07 |
| 100,000 | 24 | cohort | 36 | 0.2 | 1.4 | 3.14 | 2.62 | 0.0557 | 0.0801 | 0.0071 | 0.00467 | 0.377 | 1.06 |

#### rated

| N | k | grid | mode | model median s | model min s | fixed cost s | peak RSS, first run GB | peak RSS, process GB |
|---:|---:|---|---|---:|---:|---:|---:|---:|
| 1,000 | 597 | full | cohort | 2.46 | 2.46 | 0.00688 | 0.98 | 1.11 |
| 1,000 | | 24 | cohort | refused: g.clock('disabled', ultimate_after=24) pools every life 24 or more months into 'disabled' on one rung, so the rates and patterns there must be the same however long past 24 months the life has been in 'disabled' and whenever it entered | | | | |
| 1,000 | 597 | 60 | cohort | 2.32 | 2.31 | 0.00641 | 0.69 | 0.85 |
| 1,000 | 597 | full | per_policy | 3.51 | 3.49 | 0.00683 | 1.33 | 1.46 |
| 1,000 | | 24 | per_policy | refused: g.clock('disabled', ultimate_after=24) pools every life 24 or more months into 'disabled' on one rung, so the rates and patterns there must be the same however long past 24 months the life has been in 'disabled' and whenever it entered | | | | |
| 1,000 | 597 | 60 | per_policy | 3.38 | 3.37 | 0.0064 | 0.89 | 1.02 |
| 10,000 | 856 | full | cohort | 3.75 | 3.72 | 0.0616 | 1.35 | 1.66 |
| 10,000 | | 24 | cohort | refused: not run: the solve refused this declaration at N = 1,000, for a reason that does not depend on N | | | | |
| 10,000 | 856 | 60 | cohort | 3.56 | 3.53 | 0.0604 | 0.91 | 1.38 |
| 10,000 | | 24 | per_policy | refused: not run: the solve refused this declaration at N = 1,000, for a reason that does not depend on N | | | | |
| 10,000 | 856 | 60 | per_policy | 39.1 | 38.9 | 0.0558 | 6.10 | 7.27 |
| 100,000 | 856 | full | cohort | 8.19 | 7.92 | 0.578 | 1.74 | 4.27 |
| 100,000 | | 24 | cohort | refused: not run: the solve refused this declaration at N = 1,000, for a reason that does not depend on N | | | | |
| 100,000 | 856 | 60 | cohort | 7.79 | 7.74 | 0.587 | 1.74 | 5.25 |

| N | grid | mode | rows solved | cells folded (M) | cells checked (M) | solve s | frame collect s | rates on grid s | ultimate_after check s | fold s | results tables s | other s | af.collect() s |
|---:|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1,000 | full | cohort | 597 | 26.8 | 0.0 | 2.43 | 0.0228 | 1.73 | 0 | 0.33 | 0.16 | 0.193 | 0.023 |
| 1,000 | 60 | cohort | 597 | 9.9 | 18.0 | 2.31 | 0.0236 | 0.558 | 1.23 | 0.128 | 0.165 | 0.204 | 0.0224 |
| 1,000 | full | per_policy | 1,000 | 44.8 | 0.0 | 3.53 | 0.0215 | 2.62 | 0 | 0.549 | 0.0898 | 0.249 | 0.0108 |
| 1,000 | 60 | per_policy | 1,000 | 16.5 | 30.1 | 3.37 | 0.022 | 0.872 | 1.95 | 0.209 | 0.0902 | 0.225 | 0.0112 |
| 10,000 | full | cohort | 856 | 38.3 | 0.0 | 3.55 | 0.256 | 2.34 | 0 | 0.475 | 0.239 | 0.235 | 0.208 |
| 10,000 | 60 | cohort | 856 | 14.2 | 25.7 | 3.37 | 0.243 | 0.794 | 1.67 | 0.178 | 0.238 | 0.241 | 0.189 |
| 10,000 | 60 | per_policy | 10,000 | 165.6 | 300.5 | 39 | 0.23 | 8.5 | 26.7 | 2.04 | 1.03 | 0.504 | 0.109 |
| 100,000 | full | cohort | 856 | 38.3 | 0.0 | 6.28 | 2.7 | 2.4 | 0 | 0.478 | 0.245 | 0.465 | 1.79 |
| 100,000 | 60 | cohort | 856 | 14.2 | 25.7 | 6.1 | 2.7 | 0.789 | 1.68 | 0.176 | 0.235 | 0.516 | 1.74 |

#### baselines

| engine | N | median s | min s | peak RSS, process GB | sum of DLR |
|---|---:|---:|---:|---:|---:|
| reference | 100 | 2.27 | 2.24 | 0.13 | 1.1220114555e+07 |
| numpy | 1,000 | 1.96 | 1.55 | 0.17 | 1.2150219985e+08 |
| numpy | 10,000 | 20 | 15.8 | 0.37 | 1.2264988322e+09 |

## Side by side

Medians of three timed runs. Peak is the process's (`wait4`); first-run peak is the process's
after the four fixed-cost collects and the warm-up model run. Neither memory column compares the
engines like for like: the prototype's process held every solve's results, so its process peak is
four valuations held against the core's one, and the first-run peak depends on what ran before it
in the process. *In short* gives one valuation's peak, measured alone.

| book | N | grid | key (core) / mode (prototype) | prototype model s | core model s | prototype ÷ core | prototype peak GB | core peak GB | prototype first-run peak GB | core first-run peak GB |
|---|---:|---|---|---:|---:|---:|---:|---:|---:|---:|
| simple | 1,000 | full | cohort / cohort | 0.263 | 0.151 | 1.74 | 0.32 | 0.25 | 0.26 | 0.22 |
| simple | 1,000 | 24 | cohort / cohort | 0.305 | 0.0902 | 3.38 | 0.29 | 0.23 | 0.25 | 0.21 |
| simple | 1,000 | full | per_policy_key / per_policy | 2.86 | 2.39 | 1.20 | 1.37 | 0.41 | 1.23 | 0.38 |
| simple | 1,000 | 24 | per_policy_key / per_policy | 2.4 | 0.377 | 6.36 | 0.81 | 0.33 | 0.74 | 0.29 |
| rated | 1,000 | full | cohort / cohort | 2.46 | 1.61 | 1.53 | 1.11 | 0.40 | 0.98 | 0.37 |
| rated | 1,000 | 60 | cohort / cohort | 2.32 | 0.797 | 2.92 | 0.85 | 0.36 | 0.69 | 0.32 |
| rated | 1,000 | full | per_policy_key / per_policy | 3.51 | 2.64 | 1.33 | 1.46 | 0.41 | 1.33 | 0.38 |
| rated | 1,000 | 60 | per_policy_key / per_policy | 3.38 | 1.27 | 2.66 | 1.02 | 0.37 | 0.89 | 0.34 |
| simple | 10,000 | full | cohort / cohort | 0.596 | 0.238 | 2.50 | 0.87 | 0.59 | 0.55 | 0.46 |
| simple | 10,000 | 24 | cohort / cohort | 0.599 | 0.161 | 3.73 | 0.86 | 0.59 | 0.49 | 0.45 |
| simple | 10,000 | 24 | per_policy_key / per_policy | 29.9 | 3.61 | 8.30 | 5.19 | 1.11 | 4.44 | 0.98 |
| rated | 10,000 | full | cohort / cohort | 3.75 | 2.47 | 1.52 | 1.66 | 0.67 | 1.35 | 0.51 |
| rated | 10,000 | 60 | cohort / cohort | 3.56 | 1.24 | 2.87 | 1.38 | 0.62 | 0.91 | 0.51 |
| rated | 10,000 | 60 | per_policy_key / per_policy | 39.1 | 12.2 | 3.21 | 7.27 | 1.19 | 6.10 | 0.93 |
| simple | 100,000 | full | cohort / cohort | 4.29 | 1.11 | 3.85 | 5.00 | 3.24 | 1.67 | 2.44 |
| simple | 100,000 | 24 | cohort / cohort | 4.22 | 0.992 | 4.25 | 5.05 | 3.13 | 1.62 | 2.48 |
| rated | 100,000 | full | cohort / cohort | 8.19 | 3.29 | 2.49 | 4.27 | 2.79 | 1.74 | 2.25 |
| rated | 100,000 | 60 | cohort / cohort | 7.79 | 2.09 | 3.73 | 5.25 | 2.84 | 1.74 | 2.29 |

The baselines ran identically on both sides: the per-cell reference (100 policies) took 2.18 s and
2.27 s, the NumPy loop 2.04 s and 1.96 s at 1,000 policies and 17.4 s and 20.0 s at 10,000.

## Cells not run

Both matrices refused the same cells, for the same reason: the rated book pooled from 24 months.
Its 60-month benefit period reads the months on claim past 24, so the pattern differs on the
pooled rung. The refusal at 1,000 policies, in each engine's words:

- **Core:** "'disabled' pools every life 24 or more periods into the state on one rung
  (ultimate_after=24), so the rates and patterns there must be the same however long past 24
  periods the life has been in 'disabled' and whenever it entered. The pattern of 'benefit' is not:
  at t=61, d=60 it is 0, and at t=61, d=24 -- the pooled rung -- it is 1."
- **Prototype:** the same refusal, with the cohort's values.

At 10,000 and 100,000 the harness did not run the cell, because the refusal does not depend on N:
the cohort cell at 10,000 and 100,000, and the per-policy key (per-policy mode) cell at 10,000. No
cell was skipped for memory or stopped on either engine.

The cohort warning (more cohorts than a quarter of the rows, over at least 5 million rate values)
reached the log of eight core cells:

- the per-policy-key cells: simple at 1,000 on the full grid and pooled from 24, simple at 10,000
  pooled from 24, rated at 1,000 on the full grid and pooled from 60, and rated at 10,000 pooled
  from 60;
- the rated book's cohort cells at 1,000 policies, on the full grid and pooled from 60: 597
  cohorts for 1,000 rows. The warning names `af.benefit_period_months` as the column with the most
  values (37).

On the per-policy-key cells the warning names `af.inert_key` (N values), as it should.

## Where the time goes on the core

**From the results file.** At 1,000 policies the fold is nearly all of the collect: 0.132 of 0.144 s
on the simple book on the full grid, 1.58 of 1.59 s on the rated book. At 10,000 it is not on the
simple book: 0.137 of 0.230 s on the full grid and 0.059 of 0.153 s pooled from 24. On the rated
book it still is, 2.36 of 2.46 s. At 100,000 policies the rest of the collect is 0.92 to 1.02 s.
The fixed cost beside each cell (the frame, its projection, a collect with no model) is 0.58 to
0.61 s; that this much of the rest is the frame and its projection is an inference from the two
figures, not a measurement inside the collect. The fold itself is 0.136 s on the simple
book and 2.26 s on the rated book on the full grid, about what it is at 10,000 (0.137 s and
2.36 s), because the cohorts are the same. The plan's build at the assignments is 3 to 5 ms on
every cell.

**Attribution measurements** [separate runs, not in either results file; zen,
`025fe3c1d911059e`, `POLARS_MAX_THREADS=4`, one process each, 1-minute load average 0.69 to 1.34
at the start of each]:

- **The null-run guard on a per-period `when`'s branches.** The simple book's DLR model at 1,000
  policies, alternated five times with the guard in place and replaced by the identity: 0.145 s
  against 0.126 s at the median, so the guard is **13%** of the model. It is called twice a model.
  The merge-up measured 15 to 35% on its occupancy model.
- **Re-lowered subtrees while the plan is built.** The reading of per-period columns by position
  runs once a model, about 5 µs: 0.003% of the simple book's model and 0.0003% of the rated book's.
  It runs zero times in either build on the wide graph below. It does not show; nothing to fix.
- **The payments' work on an occupancy-only read.** Reading only the lives of a product that
  declares payments now costs little. With the benefit declared, the simple book at 1,000 policies
  folds in 0.118 s against 0.115 s without it, one timed run each after a warm-up. The 3 ms gap,
  about 2 ns a cell over the 1.6 million cells folded, is inside the run-to-run noise. At 10,000
  policies, also one run each, it is 0.132 s against 0.117 s: 10 ns a cell. With four payments
  (two while disabled, two on moves), 1,000 policies, all at 360 months in 11 cohorts, alternated
  seven times: the fold is 0.047 s against 0.034 s (1.37 times; 18 ns a cell over 0.71 million
  cells) and the model 0.065 s against 0.052 s (1.23 times). Peak memory is 0.24 GB with four
  payments and 0.25 GB without.
- **Column amounts.** 100,000 policies, all at 240 months, three streams (two while disabled, one
  on death) read by two held-reserve lines, full collects including the fold. Alternated nine times:
  **1.37 s with column amounts against 1.12 s with number amounts, 22% more**. Column amounts were
  slower in every one of the nine pairs (minimums 1.29 and 1.02 s). Peak memory, one process each:
  3.01 GB against 2.83 GB.
- **The reserve at 100,000 policies, T = 480, 36 cohorts** (the rated declaration, every policy at
  issue age 25 with a 480-month benefit period): the model in **1.94 s**, of which the collect is
  1.91 s and the fold 0.29 s, at a **3.30 GB** process peak (3.20 GB through the first run). The
  laptop budget's estimate was about 6 to 8 s and about 2 GB, with the fields joined back as their
  own columns. That estimate was built from another machine's figures, so the seconds do not
  compare. The bytes do. Each per-period column at this size is 100,000 policies by 481 boundaries
  by 8 bytes, 385 MB. 3.30 GB is about nine of them: the four the output holds (`month`, the
  attained age, the DLR and the benefit outgo) and what the plan holds while it runs, among them
  the fold's fields joined back [the second part is an inference, not measured]. The estimate's
  2 GB is about five.
- **Building the plan on a wide graph**: five states, ten intensities each read from its own table,
  40 policies over 120 months. Three runs each:
  - `g.occupancy(af, state="s1")` builds in 0.080 to 0.082 s and collects in 0.01 to 0.02 s. The
    build makes 1,769 schema collections; the last recorded count, at slice 3b's head, was 940.
  - `g.held_reserve(af, state="s1", discount=0.04)`, with one payment declared while in s1, builds
    in 0.081 to 0.088 s with 1,773 schema collections and collects in 0.02 s.
  - With one table shared by every edge, the occupancy build is the same, 0.081 s and 1,769.

  The seconds are zen's; slice 3b's 0.16 s was measured on another machine. The count of schema
  collections does not depend on the machine. It has nearly doubled, and the cause is known:
  1,767 of the 1,769 are the minimal-frame dtype probe in `gaspatchio/_shape.py`
  (`_resolve_expr_output_dtype`), which builds a small frame and runs a fresh `collect_schema` on it
  each time it is asked an expression's type, with no cache of the answer. The callers most often
  asking, with the calls each made during the occupancy build:
  - the lookup lowering reading a key's type: 310 to read in the table's kind and 310 to refuse a
    key of the other family;
  - the lowering's shape of an expression: 260;
  - arithmetic reading an operand's type: 238, and 185 more to refuse arithmetic Polars refuses;
  - the fold reading whether a value is a number: 80;
  - a `when`'s branches checked for two kinds, and a selection by a comparison per period: 80 each;
  - the IEEE quotient's numeric kind: 60;
  - a comparison's selection answered in doubles: 40.

  Of these, 510 come from call sites that did not exist at slice 3b's head: reading in the table's
  kind (310), the selection by a comparison (80) and answering in doubles (40) came with the
  merge-up, and the fold's number check (80) with this slice.
- **The state graph's own recent fixes**, measured before this run [from the fold's development notes
  on zen, not in either results file]:
  - A pool at or past the horizon now lays the full grid. On the gates book, lives and a reserve,
    best of three: pooled from 6,000 periods it is 0.151 s against 4.368 s pooled before (79.6
    million rate values down to 2.3 million), and pooled from 480 it is 0.160 s against 0.363 s.
  - A state's total force is evaluated once a cell. The collect, including assembly, at 240 months
    and 40 policies with 12 exits is 0.34 s against 4.99 s; with 6 exits 0.20 s against 1.47 s. At
    480 months with 6 exits it is 0.64 s against 4.70 s. At 360 months, 400 policies and 3 exits it
    is 0.20 s against 0.91 s. Peak memory held or fell in all four.

## Environment

The core:

```json
{
 "so": "_internal.cpython-313-x86_64-linux-gnu.so",
 "so_sha256": "025fe3c1d911059efa01b4523742f0f3eb49b3d37483d76827360c151c29fce0",
 "git_sha": "not recorded",
 "git_dirty": true,
 "cpu": "AMD EPYC 9V45 96-Core Processor",
 "memory_gb": 31.335838317871094,
 "logical_cpus": 4,
 "os": "Linux-7.0.0-1017-azure-x86_64-with-glibc2.39",
 "python": "3.13.14",
 "polars": "1.42.1",
 "numpy": "2.5.1"
}
```

The prototype:

```json
{
 "so": "_internal.cpython-313-x86_64-linux-gnu.so",
 "so_sha256": "b605f66f7fb6510f9783a0aaaf5758e5b92b98372a4c5bb63ce08c6cf17c7bd4",
 "git_sha": "not recorded",
 "git_dirty": false,
 "cpu": "AMD EPYC 9V45 96-Core Processor",
 "memory_gb": 31.335838317871094,
 "logical_cpus": 4,
 "os": "Linux-7.0.0-1017-azure-x86_64-with-glibc2.39",
 "python": "3.13.0",
 "polars": "1.42.1",
 "numpy": "2.5.1"
}
```

Python is 3.13.14 for the core's venv and 3.13.0 for the prototype's; Polars 1.42.1 and NumPy 2.5.1
on both. The extension builds differ, as each branch's code does.
