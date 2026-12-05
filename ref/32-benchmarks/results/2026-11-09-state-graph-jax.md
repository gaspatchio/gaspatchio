# The state-graph reserve on the JAX engine

Measured 2026-11-09 by `bench/state_graph_probe.py`. Each step of each row ran in a fresh process on this machine, one row after the other. It asserts no time; the figures are read, not judged.

- **Device** cpu: cpu; float64 on
- **Versions** jax 0.11.2, jaxlib 0.11.2, polars 1.42.1, Python 3.13.14
- **Extension** `025fe3c1d911059e` (engine venv), `025fe3c1d911059e` (core venv, imported from the checkout)
- **CPU** AMD EPYC 9V45 96-Core Processor, `os.cpu_count()` 4
- **XLA_FLAGS** `(unset)`, `XLA_PYTHON_CLIENT_PREALLOCATE` `(unset)`
- **Commit** not recorded; probe `efd184eccc8313b9`

## The matrix

The disabled life reserve of `bench_dlr.py`: the simple book (36 issue ages) pooled from 24 months, the rated book (up to 856 cohorts) pooled from 60, the earliest exact rung; and the full-grid product, the ceiling. *Cold compile* is every program the row builds, over an empty compile cache, and *cached* the same programs loaded back from it, each in a fresh process. *Warm batch* is the median of five runs of one batch of the widest bucket, each ending in `block_until_ready` on every output. *Region* is every batch run and read back, nothing published, the programs loaded from the cache in it set aside. *Region µs/policy* is the region's seconds over the book's policies: settling, every node and read-back, not the fold alone. *run-artifact* is the whole command in a fresh process, with a persistent cache already filled. *JAX host RSS peak* is that process's `ru_maxrss`; *device peak* is the device's `peak_bytes_in_use` over it, where the backend reports one (a dash where it does not). *Polars* is `gspio run-model` through the core's venv in this session, and *Polars fold µs/cohort* its fold phase alone, from `bench_dlr`, over its cohorts. *wall ratio* is JAX's `run-artifact` over Polars' `run-model`; *worst ratio* and *-0.0* are the agreement at 1,000 policies, on this device, against a fresh every-node reference; *-0.0* counts the cells JAX publishes as -0.0 where Polars holds +0.0.

| book | grid | N | cohorts | outcome | buckets | batch | cells per row | programs | cold compile s | cached s | warm batch s | region s | region µs/policy | run-artifact s | JAX host RSS peak MB | device peak MB | Polars s | Polars host RSS peak MB | Polars fold µs/cohort | wall ratio | N/k | worst ratio | -0.0 |
|---|---|---:|---:|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| simple | 24 | 1,000 | 36 | measured | 360,480,240,84,120,180,600 | 280,286,130,51,93,135,25 | 15,025 | 7 | 7.2 | 0.653 | 0.005 | 1.9 | 1,912.0 | 4.2 | 816 | — | 0.802 | 233 | 1,640.4 | 5.3 | 27.8 | 0.00e+00 | 0 |
| simple | 24 | 10,000 | 36 | measured | 360,480,240,84,120,180,600 | 1024,1024,1378,529,865,1341,284 | 15,025 | 11 | 20.2 | 2.9 | 0.131 | 5.6 | 556.4 | 10.3 | 2,089 | — | 1.2 | 565 | 1,697.1 | 8.9 | 277.8 | — | — |
| simple | 24 | 100,000 | 36 | measured | 360,480,240,84,120,180,600 | 1024,1024,4096,4096,4096,4096,1024 | 15,025 | 21 | 38.4 | 5.6 | 0.483 | 32.7 | 327.5 | 43.8 | 3,772 | — | 4.7 | 2,760 | 1,716.6 | 9.4 | 2,777.8 | — | — |
| rated | 60 | 1,000 | 597 | measured | 360,480,240,84,120,180,600 | 280,256,130,51,93,135,25 | 36,661 | 9 | 9.1 | 0.573 | 0.032 | 3.2 | 3,188.0 | 5.4 | 1,149 | — | 1.6 | 437 | 1,305.5 | 3.4 | 1.7 | 5.31e-16 | 0 |
| rated | 60 | 10,000 | 856 | measured | 360,480,240,84,120,180,600 | 1024,256,1024,529,865,1024,256 | 36,661 | 17 | 17.4 | 1.0 | 0.344 | 12.1 | 1,212.9 | 15.8 | 2,275 | — | 2.6 | 626 | 1,277.2 | 6.2 | 11.7 | — | — |
| rated | 60 | 100,000 | 856 | measured | 360,480,240,84,120,180,600 | 1024,256,1024,4096,1024,1024,256 | 36,661 | 21 | 21.7 | 1.3 | 0.330 | 80.0 | 800.5 | 91.0 | 5,378 | — | 8.7 | 2,699 | 1,266.6 | 10.5 | 116.8 | — | — |
| simple | full | 1,000 | 36 | measured | 360,480,240,84,120,180,600 | 256,256,130,51,93,135,25 | 361,201 | 11 | 17.2 | 2.0 | 0.214 | 5.9 | 5,910.0 | 9.6 | 4,390 | — | 0.852 | 258 | 3,307.5 | 11.3 | 27.8 | 0.00e+00 | 0 |
| simple | full | 10,000 | 36 | measured | 360,480,240,84,120,180,600 | 256,256,256,529,865,256,256 | 361,201 | 17 | 27.7 | 4.6 | 2.2 | 34.8 | 3,476.4 | 41.5 | 8,031 | — | 1.2 | 566 | 3,730.1 | 36.0 | 277.8 | — | — |

## What folding per row costs

This engine folds every policy, under `vmap`, never grouping them by identical inputs. Polars folds each cohort once. The claim tested here is that on a book of few cohorts, which is the simple book's 36, the CPU is slower than Polars by about the ratio of policies to cohorts, N/k. Each row reads the region pass, which is settling, every node and read-back, over Polars' fold phase alone, as a multiple of N/k; the claim holds where that multiple is within a factor of two of 1. The last sentence of each row is the walls of the two commands.

**The simple book, pooled from 24 months.**

- **1,000 policies, 36 cohorts (N/k = 27.8):** the region pass takes 1,912 µs a policy, against 1,640 µs a cohort for Polars' fold phase; region over fold is 32.4, which is 1.17 times N/k. The claim holds within a factor of two. The whole run through `run-artifact` is 5.3 times `run-model`.
- **10,000 policies, 36 cohorts (N/k = 277.8):** the region pass takes 556 µs a policy, against 1,697 µs a cohort for Polars' fold phase; region over fold is 91.1, which is 0.33 times N/k. The claim does not hold, the region pass being well below N/k. The whole run through `run-artifact` is 8.9 times `run-model`.
- **100,000 policies, 36 cohorts (N/k = 2,777.8):** the region pass takes 327 µs a policy, against 1,717 µs a cohort for Polars' fold phase; region over fold is 529.9, which is 0.19 times N/k. The claim does not hold, the region pass being well below N/k. The whole run through `run-artifact` is 9.4 times `run-model`.

Across these rows the multiple of N/k runs from 0.19 to 1.17; the claim holds on 1 of 3.

**The rated book, pooled from 60 months.**

- **1,000 policies, 597 cohorts (N/k = 1.7):** the region pass takes 3,188 µs a policy, against 1,305 µs a cohort for Polars' fold phase; region over fold is 4.1, which is 2.44 times N/k. The claim does not hold, the region pass being well above N/k. The whole run through `run-artifact` is 3.4 times `run-model`.
- **10,000 policies, 856 cohorts (N/k = 11.7):** the region pass takes 1,213 µs a policy, against 1,277 µs a cohort for Polars' fold phase; region over fold is 11.1, which is 0.95 times N/k. The claim holds within a factor of two. The whole run through `run-artifact` is 6.2 times `run-model`.
- **100,000 policies, 856 cohorts (N/k = 116.8):** the region pass takes 800 µs a policy, against 1,267 µs a cohort for Polars' fold phase; region over fold is 73.8, which is 0.63 times N/k. The claim holds within a factor of two. The whole run through `run-artifact` is 10.5 times `run-model`.

Across these rows the multiple of N/k runs from 0.63 to 2.44; the claim holds on 2 of 3.

**The simple book, on the full grid.**

- **1,000 policies, 36 cohorts (N/k = 27.8):** the region pass takes 5,910 µs a policy, against 3,308 µs a cohort for Polars' fold phase; region over fold is 49.6, which is 1.79 times N/k. The claim holds within a factor of two. The whole run through `run-artifact` is 11.3 times `run-model`.
- **10,000 policies, 36 cohorts (N/k = 277.8):** the region pass takes 3,476 µs a policy, against 3,730 µs a cohort for Polars' fold phase; region over fold is 258.9, which is 0.93 times N/k. The claim holds within a factor of two. The whole run through `run-artifact` is 36.0 times `run-model`.

Across these rows the multiple of N/k runs from 0.93 to 1.79; the claim holds on 2 of 2.

## The memory of the full grid

The README's arithmetic is one full-grid history at `T_b = 480`: `(480 + 1)^2 * 8` bytes, 1.77 MB. The compiled program reports its own temporaries per policy; the histories it holds are the lives and the values, so temporaries over one history counts them. The bucket a policy lands in is not always its term: a 480-month term has 481 boundaries and rounds up to the 600 bucket. The batch is the size the program's own temporaries chose against the 2 GiB budget.

| row | bucket | group | batch | temporaries MB/policy | one history MB (this bucket) | temporaries / one history | one history MB at T_b = 480 | JAX host RSS peak MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| simple:full:1000 | 360 | 280 | 256 | 8.20 | 0.99 | 8.25 | 1.77 | 4,390 |
| simple:full:1000 | 480 | 286 | 256 | 14.57 | 1.77 | 8.25 | 1.77 | 4,390 |
| simple:full:1000 | 240 | 130 | 130 | 3.21 | 0.44 | 7.24 | 1.77 | 4,390 |
| simple:full:1000 | 84 | 51 | 51 | 0.39 | 0.06 | 7.16 | 1.77 | 4,390 |
| simple:full:1000 | 120 | 93 | 93 | 0.80 | 0.11 | 7.19 | 1.77 | 4,390 |
| simple:full:1000 | 180 | 135 | 135 | 1.81 | 0.25 | 7.22 | 1.77 | 4,390 |
| simple:full:1000 | 600 | 25 | 25 | 20.02 | 2.76 | 7.26 | 1.77 | 4,390 |
| simple:full:10000 | 360 | 2,781 | 256 | 8.20 | 0.99 | 8.25 | 1.77 | 8,031 |
| simple:full:10000 | 480 | 2,822 | 256 | 14.57 | 1.77 | 8.25 | 1.77 | 8,031 |
| simple:full:10000 | 240 | 1,378 | 256 | 3.21 | 0.44 | 7.24 | 1.77 | 8,031 |
| simple:full:10000 | 84 | 529 | 529 | 0.39 | 0.06 | 7.16 | 1.77 | 8,031 |
| simple:full:10000 | 120 | 865 | 865 | 0.80 | 0.11 | 7.19 | 1.77 | 8,031 |
| simple:full:10000 | 180 | 1,341 | 256 | 1.81 | 0.25 | 7.22 | 1.77 | 8,031 |
| simple:full:10000 | 600 | 284 | 256 | 22.76 | 2.76 | 8.26 | 1.77 | 8,031 |

Across the full-grid groups the program's temporaries are 7.2 to 8.3 times one history, so the README's figure is the size of one history and a policy costs that many of them; the batch is sized from the temporaries.

At `T_b = 480` a policy holds 14.6 MB of temporaries, so its batch of 256 is 3.6 GB against the 2 GiB budget: 256 is the narrowest row of the batch grid, and the engine takes it when no row fits. The figure of about 1.8 MB is 1.85 MB in decimal megabytes and 1.77 in the binary megabytes these tables use.

